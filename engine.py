"""Local file boundary, hand tracking and CFR video pipeline."""

import json
import math
import shutil
import subprocess as sp
import uuid
from contextlib import contextmanager
from pathlib import Path

import cv2 as cv
import numpy as np

import model_registry
from effects import EFFECTS
from src.vfx_agent.domain.runtime import Fault, Settings

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "output"
OUT.mkdir(exist_ok=True)
cv.setNumThreads(2)
SETTINGS = Settings.load()


def source(name):
    if Path(name).name != name or Path(name).suffix.lower() not in {
        ".mov",
        ".mp4",
        ".mkv",
        ".webm",
    }:
        raise ValueError("Use a video filename only")
    for folder in (ROOT / "input", OUT):
        path = folder / name
        if path.is_file() and not path.is_symlink() and not folder.is_symlink():
            return path
    raise FileNotFoundError(name)


def info(name):
    p = source(name)
    obj = json.loads(
        sp.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_streams",
                "-show_format",
                "-of",
                "json",
                str(p),
            ],
            timeout=20,
        )
    )
    stream = next(s for s in obj["streams"] if s["codec_type"] == "video")
    w, h = stream["width"], stream["height"]
    if any(s.get("rotation", 0) % 180 for s in stream.get("side_data_list", [])):
        w, h = h, w
    SETTINGS.validate_source(p.stat().st_size, w * h, float(obj["format"]["duration"]))
    return {
        "width": w,
        "height": h,
        "seconds": float(obj["format"]["duration"]),
        "audio": any(s["codec_type"] == "audio" for s in obj["streams"]),
        "fps": stream["avg_frame_rate"],
        "frame_count": int(stream["nb_frames"])
        if stream.get("nb_frames", "").isdigit()
        else None,
    }


@contextmanager
def frames(name, limit, fps, window=None):
    meta = info(name)
    w, h = meta["width"], meta["height"]
    ratio = min(1, limit / min(w, h)) if limit else 1
    w, h = [2 * round(x * ratio / 2) for x in (w, h)]
    if min(w, h) < 2 or w * h > SETTINGS.max_pixels:
        raise ValueError("Unsupported frame size")
    trim = (
        f"trim=start={window[0]}:end={window[1]},setpts=PTS-STARTPTS," if window else ""
    )
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-nostdin",
        "-i",
        str(source(name)),
        "-an",
        "-vf",
        f"fps={fps},{trim}scale={w}:{h}",
        "-vsync",
        "0",
        "-pix_fmt",
        "bgr24",
        "-f",
        "rawvideo",
        "-",
    ]
    with sp.Popen(cmd, stdout=sp.PIPE) as proc:

        def read():
            while data := proc.stdout.read(w * h * 3):
                yield np.frombuffer(data, np.uint8).reshape(h, w, 3).copy()
            if proc.wait():
                raise RuntimeError("Video decode failed")

        try:
            yield w, h, read()
        finally:
            if proc.poll() is None:
                proc.terminate()


def track(name, anchor="palm", side="Any", start=0):
    with model_registry.locked("hand") as path:
        if (
            not path.is_file()
            or model_registry.digest(path) != model_registry.HAND_HASH
        ):
            raise ValueError("Install verified hand weights with bash setup.sh --hands")
        return hand_points(name, anchor, side, start)


def hand_points(name, anchor, side, start):
    model = ROOT / "models/hand.task"
    if not model.is_file():
        raise RuntimeError("Run bash setup.sh --hands")
    import mediapipe as mp

    vision = mp.tasks.vision
    opts = vision.HandLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=str(model)),
        running_mode=vision.RunningMode.VIDEO,
        num_hands=2,
    )
    pts = []
    last = None
    with (
        vision.HandLandmarker.create_from_options(opts) as detector,
        frames(name, 480, 15) as (_, __, images),
    ):
        for i, img in enumerate(images):
            if i / 15 < start:
                continue
            rgb = mp.Image(
                image_format=mp.ImageFormat.SRGB,
                data=cv.cvtColor(img, cv.COLOR_BGR2RGB),
            )
            result = detector.detect_for_video(rgb, round(i * 1000 / 15))
            candidates = []
            for lm, label in zip(result.hand_landmarks, result.handedness, strict=True):
                if side != "Any" and label[0].category_name != side:
                    continue
                coords = np.array([(p.x, p.y) for p in lm])
                point = (
                    coords[8]
                    if anchor == "index"
                    else coords[[0, 5, 9, 13, 17]].mean(0)
                )
                score = np.linalg.norm(coords[0] - coords[9])
                if last is not None and i - last[0] < 6:
                    score -= 0.8 * np.linalg.norm(point - last[1])
                candidates.append((score, point, label[0].category_name))
            if candidates:
                _, point, side = max(candidates, key=lambda x: x[0])
                last = i, point
                pts.append([round(i / 15, 4), *np.clip(point, 0, 1).round(5).tolist()])
    if not pts:
        raise ValueError("No matching hand. Try Any or manual keyframes.")
    return pts


def render_path(effect, preview, temporary_id):
    out = (
        OUT
        / f"{effect}-{'preview' if preview else 'final'}-{uuid.uuid4().hex[:10]}.mp4"
    )
    if temporary_id:
        out = OUT / f".render-{uuid.UUID(str(temporary_id)).hex}.mp4"
    if OUT.is_symlink():
        raise ValueError("Invalid output folder")
    if shutil.disk_usage(OUT).free < SETTINGS.min_free_mb * 1024**2:
        raise Fault("RESOURCE_LIMIT")
    return out


def render(
    name,
    effect,
    points,
    start,
    end,
    size=0.24,
    preview=True,
    color="amber",
    auto=False,
    sound=True,
    encoder="libx264",
    renderer=None,
    window=None,
    temporary_id=None,
):
    if not 0 <= start < end <= info(name)["seconds"] + 0.1 or not 0.02 <= size <= 1:
        raise ValueError("Invalid seconds or size")
    if (
        not points
        or len(points) > 50000
        or any(
            len(p) != 3
            or not all(map(math.isfinite, p))
            or not (0 <= p[1] <= 1 and 0 <= p[2] <= 1)
            for p in points
        )
    ):
        raise ValueError(
            "Expected [[seconds,x,y],...] in normalized display coordinates"
        )
    ts, x, y = np.array(points).T
    if np.any(np.diff(ts) <= 0):
        raise ValueError("Times must increase strictly")
    fps = 15 if preview else 30
    out = render_path(effect, preview, temporary_id)
    with frames(name, 480 if preview else None, fps, window) as (w, h, images):
        cmd = [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-n",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "bgr24",
            "-s",
            f"{w}x{h}",
            "-r",
            str(fps),
            "-i",
            "-",
            "-i",
            str(source(name)),
            "-map",
            "0:v",
        ]
        if sound:
            freq = "190+1200*t" if effect == "orange" else "80+120*exp(-12*t)"
            tone = f"aevalsrc=0.32*sin(2*PI*({freq})*t)*exp(-7*t):s=48000:d=0.65,adelay={int(start * 1000)}:all=1,apad[s]"
            if info(name)["audio"]:
                tone += ";[1:a][s]amix=inputs=2:duration=first:normalize=0,alimiter=level=0[a]"
            cmd += [
                "-filter_complex",
                tone,
                "-map",
                "[a]" if tone.endswith("[a]") else "[s]",
                "-shortest",
            ]
        else:
            cmd += ["-an"] if window else ["-map", "1:a:0?"]
        cmd += [
            "-c:v",
            encoder,
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-movflags",
            "+faststart",
        ]
        cmd += (
            ["-preset", "veryfast", "-crf", "18"]
            if encoder == "libx264"
            else ["-cq", "19"]
        )
        painted = 0
        try:
            with sp.Popen(cmd + [str(out)], stdin=sp.PIPE) as proc:
                for i, img in enumerate(images):
                    t = (i + (math.ceil(window[0] * fps - 1e-8) if window else 0)) / fps
                    if start <= t < end:
                        j = np.searchsorted(ts, t)
                        if (
                            not auto
                            or min(
                                abs(t - ts[max(0, j - 1)]),
                                abs(t - ts[min(len(ts) - 1, j)]),
                            )
                            < 0.14
                        ):
                            center = (
                                round(w * np.interp(t, ts, x)),
                                round(h * np.interp(t, ts, y)),
                            )
                            (renderer or EFFECTS[effect])(
                                img,
                                center,
                                size * min(w, h) / 2,
                                t - start,
                                end - t,
                                color,
                            )
                            painted += 1
                    proc.stdin.write(img.tobytes())
                proc.stdin.close()
                if proc.wait() or not painted:
                    raise RuntimeError("Encode failed or no tracked frames in interval")
        except BaseException:
            out.unlink(missing_ok=True)
            raise
    return dict(file=out.name, painted_frames=painted, **info(out.name))


def follow(name, target, box=None, start=0):
    """Largest frontal face or a user-selected ROI tracked from start."""
    pts = []
    if target == "object":
        if not box or len(box) != 4:
            raise ValueError("Expected [left,top,width,height]")
        x, y, w, h = box
        if not (0 <= x < x + w <= 1 and 0 <= y < y + h <= 1):
            raise ValueError("Invalid normalized rectangle")
        tracker = None
    else:
        detector = cv.CascadeClassifier(
            cv.data.haarcascades + "haarcascade_frontalface_default.xml"
        )
    with frames(name, 480, 15) as (width, height, images):
        for i, img in enumerate(images):
            if i / 15 < start:
                continue
            if target == "object":
                if tracker is None:
                    tracker = cv.TrackerCSRT_create()
                    rect = tuple(
                        int(v * d)
                        for v, d in zip(
                            box, [width, height, width, height], strict=True
                        )
                    )
                    if min(rect[2:]) < 8:
                        raise ValueError("Rectangle too small")
                    tracker.init(img, rect)
                else:
                    ok, rect = tracker.update(img)
                    if not ok:
                        break
            else:
                if i % 3:
                    continue
                faces = detector.detectMultiScale(
                    cv.cvtColor(img, cv.COLOR_BGR2GRAY), 1.1, 5, minSize=(36, 36)
                )
                if not len(faces):
                    continue
                rect = max(faces, key=lambda b: b[2] * b[3])
            x, y, w, h = map(float, rect)
            pts.append(
                [
                    round(i / 15, 4),
                    min(1, max(0, (x + w * 0.5) / width)),
                    min(
                        1,
                        max(
                            0,
                            (y + h * (0.19 if target == "forehead" else 0.5)) / height,
                        ),
                    ),
                ]
            )
    if not pts:
        raise ValueError("No target detected")
    return pts
