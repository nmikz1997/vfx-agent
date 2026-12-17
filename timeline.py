"""One source, ordered layers, cached visuals and independent audio."""

import contextlib
import hashlib
import json
import os
import platform
import shutil
import subprocess as sp
import uuid
from pathlib import Path
from typing import Literal

import cv2 as cv
import numpy as np
from pydantic import Field

import cache_control
import engine as e
import masks
import particles
import plugins
from composite import compose
from schema import Model, resolve


class Clip(Model):
    id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,48}$")
    effect: Literal["magic_circle", "orange", "preset", "particles", "plugin"]
    plugin: plugins.Plugin | None = None
    seed: int = Field(default=42, ge=0, le=4294967295)
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    z: int = 0
    size: float = Field(default=0.28, ge=0.02, le=1)
    color: Literal["amber", "blue", "purple"] = "amber"
    track_id: str = ""
    points: list[list[float]] = Field(default_factory=list, max_length=50000)
    offset_x: float = Field(default=0, ge=-1, le=1)
    offset_y: float = Field(default=0, ge=-1, le=1)
    preset: str = ""
    graph_name: str = ""
    revision: int | None = None
    overrides: dict = Field(default_factory=dict)
    occlude: list[list[float]] = Field(default_factory=list, max_length=64)
    holdout: masks.Holdout | None = None
    cue: Literal["pop", "cast", "none"] = "none"


class Sound(Model):
    name: str
    start: float = Field(ge=0, le=86400)
    duration: float = Field(gt=0, le=86400)
    gain_db: float = Field(default=0, ge=-80, le=12)
    fade: float = Field(default=0.03, ge=0, le=5)


def audio_path(name):
    folder = e.ROOT / "input"
    p = folder / name
    if (
        folder.is_symlink()
        or p.name != name
        or p.suffix.lower() not in {".wav", ".mp3", ".flac", ".m4a", ".ogg"}
        or p.is_symlink()
        or not p.is_file()
    ):
        raise ValueError("Use local sound filename in input/")
    return p


class Mix(Model):
    sounds: list[Sound] = Field(default_factory=list, max_length=8)
    volume: float = Field(default=1, ge=0, le=2)
    gain: float = Field(default=0.25, ge=0, le=0.8)


def sound_hashes(mix, duration):
    result = {}
    for sound in mix.sounds:
        if sound.start >= duration:
            raise ValueError("Audio starts after video")
        result[sound.name] = digest(audio_path(sound.name))
    return result


def sound_inputs(m):
    mix = Mix.model_validate(m["audio"])
    if sound_hashes(mix, m["duration"]) != m.get("sound_hashes", {}):
        raise ValueError("ASSET_CHANGED: audio")
    return [
        item for sound in mix.sounds for item in ["-i", str(audio_path(sound.name))]
    ]


def digest(path: Path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def asset(name):
    p = e.source(name)
    return {"name": name, "sha256": digest(p), "bytes": p.stat().st_size}


def validate_points(points):
    a = np.array(points, float)
    if (
        not points
        or a.ndim != 2
        or a.shape[1] != 3
        or not np.isfinite(a).all()
        or (np.diff(a[:, 0]) <= 0).any()
        or a[0, 0] < 0
        or (a[:, 1:] < 0).any()
        or (a[:, 1:] > 1).any()
    ):
        raise ValueError(
            "Expected increasing [seconds,x,y] with normalized coordinates"
        )


def painter(layer):
    c = Clip.model_validate(layer["clip"])
    xs = np.array(layer["points"])
    times, x, y = xs.T
    draw = (
        compose(resolve(layer["config"]))
        if c.effect == "preset"
        else particles.emitter(c.seed)
        if c.effect == "particles"
        else plugins.draw_plugin(c.plugin)
        if c.effect == "plugin"
        else e.EFFECTS[c.effect]
    )

    matte = masks.Matte(c.holdout) if c.holdout else None

    def paint(img, t, original):
        if not c.start <= t < c.end:
            return
        j = times.searchsorted(t)
        if (
            c.track_id
            and min(
                abs(t - times[max(j - 1, 0)]), abs(t - times[min(j, len(times) - 1)])
            )
            > 0.14
        ):
            return
        h, w = img.shape[:2]
        center = (round(w * np.interp(t, times, x)), round(h * np.interp(t, times, y)))
        saved = img.copy() if c.occlude or matte else None
        draw(img, center, c.size * min(h, w) / 2, t - c.start, c.end - t, c.color)

        if matte:
            masks.restore(img, saved, matte(original))
        if c.occlude:
            poly = np.rint(np.array(c.occlude) * [w, h]).astype(np.int32)
            mask = np.zeros((h, w), np.uint8)
            cv.fillPoly(mask, [poly], 255)
            cv.copyTo(saved, mask, img)

    return paint


def probe_nvenc():
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-f",
        "lavfi",
        "-i",
        "color=s=320x240:r=1:d=1",
        "-c:v",
        "h264_nvenc",
        "-f",
        "null",
        "-",
    ]
    try:
        return sp.run(cmd, capture_output=True, timeout=15).returncode == 0
    except (OSError, sp.TimeoutExpired):
        return False


def check_hardware() -> dict[str, object]:
    """Run a real NVENC probe; does not enable GPU processing of pixels."""
    gpu = []
    if shutil.which("nvidia-smi"):
        with contextlib.suppress(OSError, sp.SubprocessError):
            gpu = sp.check_output(
                [
                    "nvidia-smi",
                    "--query-gpu=name,driver_version,memory.total,memory.free",
                    "--format=csv,noheader",
                ],
                text=True,
                timeout=5,
                stderr=sp.DEVNULL,
            ).splitlines()
    return {
        "os": platform.platform(),
        "cpu": platform.processor(),
        "ram_bytes": os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE"),
        "gpu_driver_total_free": gpu,
        "nvenc": probe_nvenc(),
        "cpu_threads": os.cpu_count(),
        "ffmpeg": sp.check_output(["ffmpeg", "-version"], text=True).splitlines()[0],
    }


def visuals(m, preview, encoder, start, end, job_id):
    if e.OUT.is_symlink():
        raise ValueError("Unsafe output")
    fields = {k: m[k] for k in ["sha256", "renderer", "layers"]}
    fields["layers"] = [
        {**layer, "clip": {k: v for k, v in layer["clip"].items() if k != "cue"}}
        for layer in fields["layers"]
        if layer["clip"]["end"] > start and layer["clip"]["start"] < end
    ]
    payload = json.dumps(
        [
            "range-v3",
            os.getenv("VFX_BLEND", "cpu"),
            fields,
            preview,
            encoder,
            start,
            end,
        ],
        sort_keys=True,
    )
    key = hashlib.sha256(payload.encode()).hexdigest()
    cache = e.OUT / ("cache-" + key + ".mp4")
    checksum = cache.with_suffix(".sha256")
    if cache.is_symlink() or checksum.is_symlink():
        raise ValueError("Invalid cache path")
    if cache.is_file() and checksum.is_file() and digest(cache) == checksum.read_text():
        return cache, True
    layers = [painter(item) for item in fields["layers"]]
    uses_masks = any(item["clip"].get("holdout") for item in fields["layers"])

    def draw(img, center, r, t, left, color):
        original = img.copy() if uses_masks else img
        for paint in layers:
            paint(img, t, original)

    data = e.render(
        m["name"],
        "timeline",
        [[0, 0.5, 0.5]],
        0,
        m["duration"],
        preview=preview,
        sound=False,
        encoder=encoder,
        renderer=draw,
        window=(start, end),
        temporary_id=job_id,
    )
    temp = e.OUT / data["file"]
    temp.replace(cache)
    side = temp.with_suffix(".sha256")
    side.write_text(digest(cache))
    side.replace(checksum)
    return cache, False


def audio(m, start, end):
    mix = Mix.model_validate(m["audio"])
    filters = [
        "[0:a:0]aresample=48000,apad,volume=" + str(mix.volume) + "[base]"
        if m["audio_source"]
        else "anullsrc=r=48000:cl=stereo[base]"
    ]
    pads = ["[base]"]
    for j, sound in enumerate(mix.sounds):
        fade = min(sound.duration / 2, sound.fade)
        fades = (
            f"afade=t=in:d={fade},afade=t=out:st={sound.duration - fade}:d={fade},"
            if fade
            else ""
        )
        filters.append(
            f"[{j + 1}:a:0]aresample=48000,atrim=duration={sound.duration},asetpts=PTS-STARTPTS,volume={sound.gain_db}dB,{fades}adelay={round(sound.start * 48000)}S:all=1[s{j}]"
        )
        pads.append(f"[s{j}]")
    for i, layer in enumerate(m["layers"]):
        c = Clip.model_validate(layer["clip"])
        if c.cue == "none":
            continue
        hz = "180+1200*t" if c.cue == "pop" else "78+160*exp(-14*t)"
        filters.append(
            f"aevalsrc={mix.gain}*sin(2*PI*({hz})*t)*exp(-8*t):s=48000:d=0.7,adelay={round(c.start * 48000)}S:all=1[a{i}]"
        )
        pads.append(f"[a{i}]")
    filters.append(
        "".join(pads)
        + f"amix=inputs={len(pads)}:normalize=0:duration=first,atrim=start={start}:end={end},asetpts=PTS-STARTPTS,alimiter=level=0:latency=1[mix]"
    )
    return ";".join(filters)


def cached_media(kind, parts, cmd, job_id):
    key = hashlib.sha256(json.dumps([kind, parts], sort_keys=True).encode()).hexdigest()
    ext = "m4a" if kind == "sound" else "mp4"
    path = e.OUT / f"cache-{key}.{ext}"
    receipt = path.with_suffix(".sha256")
    if path.is_symlink() or receipt.is_symlink():
        raise ValueError("Unsafe cache")
    if path.is_file() and receipt.is_file() and digest(path) == receipt.read_text():
        return path, True
    suffix = uuid.UUID(str(job_id)).hex if job_id else uuid.uuid4().hex
    stage = e.OUT / f".{kind}-{suffix}.{ext}"
    side = stage.with_suffix(".sha256")
    if stage.exists() or stage.is_symlink() or side.is_symlink():
        raise ValueError("Unsafe staging")
    try:
        sp.run(
            ["ffmpeg", "-v", "error", "-nostdin", "-n", *cmd, str(stage)],
            check=True,
            timeout=600,
        )
        side.write_text(digest(stage))
        stage.replace(path)
        side.replace(receipt)
    finally:
        stage.unlink(missing_ok=True)
        side.unlink(missing_ok=True)
    return path, False


def assemble(m, source, start, end, job_id):
    filters = audio(m, start, end)
    sound, a_hit = cached_media(
        "sound",
        [m["sha256"], filters, m.get("sound_hashes", {}), m["audio"]],
        [
            "-i",
            str(e.source(m["name"])),
            *sound_inputs(m),
            "-filter_complex",
            filters,
            "-map",
            "[mix]",
            "-ar",
            "48000",
            "-c:a",
            "aac",
        ],
        job_id,
    )
    video, m_hit = cached_media(
        "mux",
        [digest(source), digest(sound)],
        [
            "-i",
            str(source),
            "-i",
            str(sound),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c",
            "copy",
            "-movflags",
            "+faststart",
        ],
        job_id,
    )
    meta = e.info(video.name)
    if not meta["audio"] or abs(meta["seconds"] - (end - start)) > 0.16:
        raise RuntimeError("Invalid mux result")
    token = uuid.UUID(str(job_id)).hex if job_id else uuid.uuid4().hex
    temp = e.OUT / f".deliver-{token}.mp4"
    if temp.exists() or temp.is_symlink():
        raise ValueError("Staging collision")
    try:
        with temp.open("xb") as out, video.open("rb") as src:
            shutil.copyfileobj(src, out)
        if not job_id:
            result = e.OUT / f"edit-{token}.mp4"
            temp.replace(result)
        else:
            result = temp
    except BaseException:
        temp.unlink(missing_ok=True)
        raise
    return result, {"audio_cache_hit": a_hit, "mux_cache_hit": m_hit, **meta}


def export(m, preview, encoder, start=0, end=None, job_id=None):
    with cache_control.lease():
        return export_locked(m, preview, encoder, start, end, job_id)


def export_locked(m, preview, encoder, start, end, job_id):
    if m["renderer"] != "studio-1":
        raise ValueError("DEPENDENCY_MISSING")
    if asset(m["name"])["sha256"] != m["sha256"]:
        raise ValueError("ASSET_CHANGED")
    end = m["duration"] if end is None else end
    if not 0 <= start < end <= m["duration"]:
        raise ValueError("Invalid range")
    auto = encoder == "auto"
    if auto:
        encoder = "h264_nvenc" if probe_nvenc() else "libx264"
    try:
        source, hit = visuals(m, preview, encoder, start, end, job_id)
    except (RuntimeError, BrokenPipeError, sp.SubprocessError):
        if not auto or encoder != "h264_nvenc":
            raise
        encoder = "libx264"
        source, hit = visuals(m, preview, encoder, start, end, job_id)
    out, meta = assemble(m, source, start, end, job_id)
    return {
        "file": out.name,
        "sha256": digest(out),
        "visual_cache_hit": hit,
        "offset": start,
        "visual_encoder": encoder,
        "duration_us": round(meta["seconds"] * 1e6),
        "fallback": auto and encoder == "libx264",
        **meta,
    }


def sheet(name, seconds):
    if not 1 <= len(seconds) <= 8:
        raise ValueError("1-8 timestamps required")
    frames = []
    for s in seconds:
        if not 0 <= s < e.info(name)["seconds"]:
            raise ValueError("Invalid timestamp")
        data = sp.check_output(
            [
                "ffmpeg",
                "-v",
                "error",
                "-ss",
                str(s),
                "-i",
                str(e.source(name)),
                "-frames:v",
                "1",
                "-vf",
                "scale=300:340:force_original_aspect_ratio=decrease,pad=300:340:(ow-iw)/2:(oh-ih)/2",
                "-f",
                "image2pipe",
                "-vcodec",
                "mjpeg",
                "-",
            ],
            timeout=30,
        )
        if not data:
            raise ValueError("Try an earlier timestamp")
        frame = cv.imdecode(np.frombuffer(data, np.uint8), 1)
        cv.rectangle(frame, (0, 310), (300, 340), (0, 0, 0), -1)
        cv.putText(
            frame, f"{s:.3f}s", (10, 332), 0, 0.6, (255, 255, 255), 1, cv.LINE_AA
        )
        frames.append(frame)
    while len(frames) % min(4, len(seconds)):
        frames.append(np.zeros_like(frames[0]))
    return np.vstack([np.hstack(frames[i : i + 4]) for i in range(0, len(frames), 4)])
