import hashlib
import json
import subprocess
from typing import Literal

from mcp.server.fastmcp import FastMCP, Image

import engine as e
import store
from composite import compose
from schema import Preset, resolve

mcp = FastMCP("vfx")


@mcp.tool()
def list_videos() -> list[str]:
    """List source videos in input/."""
    return sorted(
        p.name
        for p in (e.ROOT / "input").glob("*")
        if p.is_file()
        and not p.is_symlink()
        and p.suffix.lower() in (".mp4", ".mov", ".mkv", ".webm")
    )


@mcp.tool()
def inspect_video(name: str) -> dict[str, object]:
    """Get display dimensions, source fps, audio and duration for an input or output."""
    return e.info(name)


@mcp.tool()
def extract_frames(name: str, seconds: list[float]):
    """Return up to eight small frames to the client in timestamp order supplied."""
    duration = e.info(name)["seconds"]
    if not 1 <= len(seconds) <= 8 or not all(0 <= s < duration for s in seconds):
        raise ValueError("Use 1-8 timestamps inside this clip")
    result = []
    for sec in seconds:
        jpg = subprocess.check_output(
            [
                "ffmpeg",
                "-v",
                "error",
                "-nostdin",
                "-ss",
                str(sec),
                "-i",
                str(e.source(name)),
                "-frames:v",
                "1",
                "-vf",
                "scale=640:640:force_original_aspect_ratio=decrease",
                "-f",
                "image2pipe",
                "-vcodec",
                "mjpeg",
                "-",
            ],
            timeout=30,
        )
        if not jpg:
            raise ValueError("Try an earlier timestamp")
        result.append(Image(data=jpg, format="jpeg"))
    return result


@mcp.tool()
def list_effects() -> list[str]:
    """List reusable effect plugins."""
    return sorted(e.EFFECTS)


def fingerprint(name):
    p = e.source(name)
    return [name, p.stat().st_size, p.stat().st_mtime_ns]


@mcp.tool()
def track_target(
    name: str,
    target: Literal["index", "palm", "face", "forehead", "object"],
    start: float = 0,
    side: Literal["Any", "Left", "Right"] = "Any",
    box: list[float] | None = None,
) -> dict[str, object]:
    """Track one hand, largest frontal face, or object. For object provide normalized [left,top,width,height] at start. Returns cached track_id and samples [sec,x,y]."""
    if not 0 <= start < e.info(name)["seconds"]:
        raise ValueError("Invalid start")
    sig = fingerprint(name)
    ident = hashlib.sha256(
        json.dumps([2, sig, target, start, side, box]).encode()
    ).hexdigest()[:24]
    if e.OUT.is_symlink():
        raise ValueError("Invalid output folder")
    path = e.OUT / (ident + ".json")
    if path.is_symlink():
        raise ValueError("Invalid track")
    if path.exists():
        pts = json.loads(path.read_text())["points"]
    else:
        pts = (
            e.track(name, target, side, start)
            if target in ("index", "palm")
            else e.follow(name, target, box, start)
        )
        path.write_text(json.dumps({"source": sig, "points": pts}))
    return {
        "track_id": ident,
        "count": len(pts),
        "samples": pts[:: max(1, (len(pts) + 9) // 10)],
        "last": pts[-1],
    }


@mcp.tool()
def render_video(
    name: str,
    effect: str,
    start: float,
    end: float,
    track_id: str = "",
    points: list[list[float]] | None = None,
    offset_x: float = 0,
    offset_y: float = 0,
    size: float = 0.25,
    color: Literal["amber", "purple", "blue"] = "amber",
    preview: bool = True,
    sound: bool = True,
    encoder: Literal["libx264", "h264_nvenc"] = "libx264",
) -> dict[str, object]:
    """Render preview (15 fps) or final (preview=false, 30 fps). Choose track_id OR manual [[seconds,x,y],...]. XY and offsets are fractions of image axes, size is diameter / short edge. Color affects magic_circle only. Sound adds a synthesized cue."""
    if effect not in e.EFFECTS:
        raise ValueError("Check list_effects")
    shifted = coordinates(name, points, track_id, offset_x, offset_y)
    return e.render(
        name,
        effect,
        shifted,
        start,
        end,
        size,
        preview,
        color,
        bool(track_id),
        sound,
        encoder,
    )


def coordinates(name, points, track_id, offset_x, offset_y):
    if bool(points) == bool(track_id):
        raise ValueError("Use either points or track_id")
    if track_id:
        if len(track_id) != 24 or not all(c in "0123456789abcdef" for c in track_id):
            raise ValueError("Invalid ID")
        path = e.OUT / (track_id + ".json")
        if path.is_symlink() or e.OUT.is_symlink():
            raise ValueError("Invalid path")
        data = json.loads(path.read_text())
        if data["source"] != fingerprint(name):
            raise ValueError("Source changed, track again")
        points = data["points"]
    if not (-1 <= offset_x <= 1 and -1 <= offset_y <= 1):
        raise ValueError("Invalid offset")
    shifted = [
        [t, max(0, min(1, x + offset_x)), max(0, min(1, y + offset_y))]
        for t, x, y in points
    ]
    return shifted


@mcp.tool()
def preset_schema() -> dict[str, object]:
    """Get JSON Schema for a version 1.0 recipe with ordered layers."""
    return Preset.model_json_schema()


@mcp.tool()
def validate_preset(config: dict, overrides: dict | None = None) -> dict[str, object]:
    """Validate, expand defaults and apply temporary patches without writing."""
    return resolve(config, overrides).model_dump()


@mcp.tool()
def save_preset(config: dict, expected_revision: int) -> dict[str, object]:
    """Append a revision. Use 0 for a new name or the exact current revision to update."""
    return store.save(config, expected_revision)


@mcp.tool()
def list_presets() -> list[dict[str, object]]:
    """List names and current revisions."""
    return store.catalog()


@mcp.tool()
def get_preset(preset: str, revision: int | None = None) -> dict[str, object]:
    """Read an immutable revision. Omit revision for latest."""
    return store.get(preset, revision)


@mcp.tool()
def render_preset(
    name: str,
    preset: str,
    start: float,
    revision: int | None = None,
    overrides: dict | None = None,
    track_id: str = "",
    preview: bool = True,
    sound: bool = False,
    encoder: Literal["libx264", "h264_nvenc"] = "libx264",
) -> dict[str, object]:
    """Apply stored layers. Overrides include components.<id>.color, anchor.type or duration. Explicit track_id wins and is required for objects."""
    entry = store.get(preset, revision)
    cfg = resolve(entry["config"], overrides)
    a = cfg.anchor
    if not track_id and a.type != "fixed":
        if a.type == "object":
            raise ValueError("Call track_target with box first")
        target = a.landmark if a.type == "hand" else a.type
        track_id = track_target(name, target, start, a.side.title())["track_id"]
    pts = coordinates(
        name,
        None if track_id else [[start, a.x, a.y]],
        track_id,
        a.offset_x,
        a.offset_y,
    )
    result = e.render(
        name,
        cfg.name,
        pts,
        start,
        start + cfg.duration,
        cfg.size,
        preview,
        auto=bool(track_id),
        sound=sound,
        encoder=encoder,
        renderer=compose(cfg),
    )
    return {
        **result,
        "preset": preset,
        "revision": entry["revision"],
        "track_id": track_id,
    }


if __name__ == "__main__":
    from database import check

    check()
    mcp.run(transport="stdio")
