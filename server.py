import hashlib
import json
import subprocess
import uuid
from typing import Literal

import cv2 as cv
import numpy as np
from mcp.server.fastmcp import FastMCP, Image
from psycopg.types.json import Jsonb

import cache_control
import engine as e
import graph
import jobs
import masks
import model_registry
import plugins
import projects as pj
import store
import timeline as tl
import vision
from composite import compose
from database import connection
from schema import Preset, resolve
from src.vfx_agent.domain.contracts import (
    EditManifest,
    ProjectTimeline,
    samples,
    timeline_view,
)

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
    return [name, tl.digest(p)]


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
    model = e.ROOT / "models/hand.task"
    model_hash = (
        tl.digest(model) if target in ("index", "palm") and model.is_file() else None
    )
    ident = hashlib.sha256(
        json.dumps(
            [3, sig, target, start, side, box, model_hash, cv.__version__]
        ).encode()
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
        tmp = path.with_suffix("." + uuid.uuid4().hex + ".tmp")
        tmp.write_text(
            json.dumps(
                {
                    "source": sig,
                    "points": pts,
                    "model_hash": model_hash,
                    "target_id": target,
                    "sampling_hz": 5 if target in ("face", "forehead") else 15,
                }
            )
        )
        tmp.replace(path)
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


for tool in [
    *pj.TOOLS,
    cache_control.prune_cache,
    plugins.list_plugins,
    store.save_graph,
    store.get_graph,
    model_registry.list_models,
    jobs.enqueue_render,
    jobs.cancel_render,
    tl.check_hardware,
]:
    mcp.tool()(tool)


@mcp.tool()
def attach_asset(
    project_id: str, name: str, expected_lock_version: int
) -> dict[str, object]:
    """Link a local video by hash and name; media stays on disk."""
    asset = tl.asset(name)
    with connection() as db:
        pj.active(pj.row(db, project_id, expected_lock_version, True))
        if pj.link(db, project_id, asset):
            db.execute(
                "UPDATE projects SET lock_version=lock_version+1,updated_at=now() WHERE id=%s",
                (project_id,),
            )
        return pj.row(db, project_id)


def effect_entry(c):
    if c.graph_name:
        if c.preset or not c.revision:
            raise ValueError("Choose one graph with a pinned revision")
        row = store.get_graph(c.graph_name, c.revision)
        return {
            "revision": c.revision,
            "config": row["compiled"],
            "graph": row["graph"],
        }
    return store.get(c.preset, c.revision)


def freeze(name, c, duration):
    offsets = c.offset_x, c.offset_y
    c = c.model_copy(deep=True)
    if (c.effect == "plugin") != (c.plugin is not None):
        raise ValueError("Plugin metadata required only for plugin effects")
    if c.plugin:
        plugins.approved(c.plugin)
    if c.holdout:
        masks.model_path(c.holdout)
        if c.holdout.mode == "box":
            masks.rectangle(c.holdout.box, 480, 480)
    if not c.start < c.end <= duration + 0.001:
        raise ValueError("Layer outside source")
    if c.occlude and (
        len(c.occlude) < 3
        or any(len(p) != 2 or not all(0 <= v <= 1 for v in p) for p in c.occlude)
    ):
        raise ValueError("occlude must be normalized polygon vertices")
    config = None
    if c.effect == "preset":
        entry = effect_entry(c)
        cfg = resolve(entry["config"], c.overrides)
        c.revision = entry["revision"]
        config = cfg.model_dump()
        c.size = cfg.size
        a = cfg.anchor
        if not c.track_id and not c.points:
            if a.type == "fixed":
                c.points = [[c.start, a.x, a.y]]
            elif a.type == "object":
                raise ValueError("Supply track_id or points")
            else:
                c.track_id = track_target(
                    name,
                    a.landmark if a.type == "hand" else a.type,
                    c.start,
                    a.side.title(),
                )["track_id"]
        c.offset_x = max(-1, min(1, c.offset_x + a.offset_x))
        c.offset_y = max(-1, min(1, c.offset_y + a.offset_y))
    if c.points:
        tl.validate_points(c.points)
    pts = coordinates(name, c.points, c.track_id, c.offset_x, c.offset_y)
    tl.validate_points(pts)
    c.offset_x, c.offset_y = offsets
    return {
        "id": c.id,
        "clip": c.model_dump(),
        "config": config,
        "points": pts,
        "graph": entry.get("graph") if c.effect == "preset" else None,
    }


@mcp.tool()
def save_project_version(
    project_id: str,
    name: str,
    layers: list[tl.Clip],
    expected_revision: int,
    audio: tl.Mix | None = None,
    base_revision: int | None = None,
) -> dict[str, object]:
    """Save complete edit for one video. Use unique layer IDs, times in seconds, points [[sec,x,y]] or track_id. First expected_revision=0."""
    if not 1 <= len(layers) <= 16 or len({c.id for c in layers}) != len(layers):
        raise ValueError("Use 1-16 unique layer IDs")
    meta = e.info(name)
    m = {
        **tl.asset(name),
        "renderer": "studio-1",
        "schema_version": "1.0",
        "duration": meta["seconds"],
        "audio_source": meta["audio"],
        "audio": (audio or tl.Mix()).model_dump(),
    }
    m["sound_hashes"] = tl.sound_hashes(audio or tl.Mix(), meta["seconds"])
    m["layers"] = [
        freeze(name, c, meta["seconds"])
        for c in sorted(layers, key=lambda c: (c.z, c.id))
    ]
    EditManifest.model_validate(m)
    ProjectTimeline.model_validate(timeline_view(m, project_id, expected_revision + 1))
    with connection() as db:
        return pj.append(db, project_id, m, expected_revision, base_revision)


@mcp.tool()
def remix_project(
    project_id: str,
    base_revision: int,
    expected_revision: int,
    audio: tl.Mix | None = None,
    layer_id: str = "",
    overrides: dict | None = None,
) -> dict[str, object]:
    """Save a new revision with different audio or preset component overrides. Preserve frozen tracks."""
    data = pj.open_project(project_id, base_revision)["manifest"]
    if audio:
        data["audio"] = audio.model_dump()
        data["sound_hashes"] = tl.sound_hashes(audio, data["duration"])
    if overrides:
        layer = next((x for x in data["layers"] if x["id"] == layer_id), None)
        if (
            not layer
            or not layer["config"]
            or not all(k.startswith("components.") for k in overrides)
        ):
            raise ValueError("Use preset layer with components.ID.property overrides")
        layer["config"] = resolve(layer["config"], overrides).model_dump()
        layer["clip"]["overrides"].update(overrides)
    if not (audio or overrides):
        raise ValueError("Empty remix")
    with connection() as db:
        return pj.append(db, project_id, data, expected_revision, base_revision)


@mcp.tool()
def render_project_version(
    project_id: str,
    revision: int,
    profile: Literal["preview", "final"] = "preview",
    encoder: Literal["libx264", "h264_nvenc", "auto"] = "libx264",
    start: float = 0,
    end: float | None = None,
) -> dict[str, object]:
    """Render a pinned snapshot, optionally trim output to [start,end) in seconds."""
    job = uuid.uuid4()
    with connection() as db:
        pj.active(pj.row(db, project_id, write=True))
        manifest = pj.snapshot(db, project_id, revision)["manifest"]
        db.execute(
            "INSERT INTO render_jobs(id,project_id,revision,status,profile) VALUES(%s,%s,%s,'running',%s)",
            (job, project_id, revision, profile),
        )
    try:
        result = tl.export(manifest, profile == "preview", encoder, start, end)
    except BaseException:
        with connection() as db:
            db.execute(
                "UPDATE render_jobs SET status='failed',finished_at=now() WHERE id=%s",
                (job,),
            )
        raise
    with connection() as db:
        jobs.register_output(db, job, profile, result)
        db.execute(
            "UPDATE render_jobs SET status='succeeded',finished_at=now(),result=%s WHERE id=%s",
            (Jsonb(result), job),
        )
    return {"job_id": str(job), "revision": revision, **result}


@mcp.tool()
def list_render_jobs(project_id: str) -> list[dict[str, object]]:
    """Show last 30 render jobs for a project."""
    with connection() as db:
        return db.execute(
            "SELECT * FROM render_jobs WHERE project_id=%s ORDER BY created_at DESC LIMIT 30",
            (project_id,),
        ).fetchall()


@mcp.tool()
def contact_sheet(name: str, seconds: list[float], compare_with: str = "") -> Image:
    """Review up to 8 frames. Optional second video appears below, at same timestamps."""
    img = tl.sheet(name, seconds)
    if compare_with:
        img = np.vstack([img, tl.sheet(compare_with, seconds)])
    return Image(data=cv.imencode(".jpg", img)[1].tobytes(), format="jpeg")


@mcp.tool()
def correct_track(
    name: str, track_id: str, points: list[list[float]]
) -> dict[str, object]:
    """Replace samples within the supplied time interval with manual normalized keyframes."""
    tl.validate_points(points)
    old = coordinates(name, None, track_id, 0, 0)
    ts = np.array(points)

    def corrected(t):
        return [t, *[float(np.interp(t, ts[:, 0], k)) for k in ts.T[1:]]]

    values = {p[0]: p for p in old if not points[0][0] <= p[0] <= points[-1][0]}
    values.update(
        {t: corrected(t) for t in np.arange(points[0][0], points[-1][0], 1 / 15)}
    )
    values.update({p[0]: p for p in points})
    result = [values[k] for k in sorted(values)]
    tl.validate_points(result)
    new_id = uuid.uuid4().hex[:24]
    with (e.OUT / (new_id + ".json")).open("x") as out:
        json.dump({"source": fingerprint(name), "points": result}, out)
    return {"track_id": new_id, "count": len(result)}


for graph_tool in [graph.preset_to_graph, graph.validate_graph, graph.explain_graph]:
    mcp.tool()(graph_tool)


@mcp.tool()
def render_graph(
    name: str,
    graph_data: graph.Graph,
    start: float = 0,
    preview: bool = True,
    track_id: str = "",
) -> dict[str, object]:
    """Render a validated data-only graph without running user scripts. Supply track_id for nonfixed anchors."""
    cfg = resolve(graph.compile_graph(graph_data))
    a = cfg.anchor
    if not track_id and a.type != "fixed":
        raise ValueError("Supply track_id")
    pts = coordinates(
        name,
        None if track_id else [[start, a.x, a.y]],
        track_id,
        a.offset_x,
        a.offset_y,
    )
    return e.render(
        name,
        cfg.name,
        pts,
        start,
        start + cfg.duration,
        cfg.size,
        preview,
        auto=bool(track_id),
        sound=False,
        renderer=compose(cfg),
    )


@mcp.tool()
def track_camera(name: str, x: float, y: float, start: float = 0) -> dict[str, object]:
    """Anchor an effect to background motion from normalized x,y. Stops on unreliable motion."""
    if not (0 <= x <= 1 and 0 <= y <= 1 and start >= 0) or e.OUT.is_symlink():
        raise ValueError("Invalid point or root")
    pts = vision.camera(name, start, x, y)
    track_id = uuid.uuid4().hex[:24]
    with (e.OUT / (track_id + ".json")).open("x") as f:
        json.dump({"source": fingerprint(name), "points": pts}, f)
    return {"track_id": track_id, "count": len(pts), "last": pts[-1]}


@mcp.tool()
def visualize_tracking(name: str, track_id: str, seconds: list[float]) -> Image:
    """Check normalized tracking coordinates before rendering."""
    meta = e.info(name)
    pts = coordinates(name, None, track_id, 0, 0)
    img = tl.sheet(name, seconds)
    for i, t in enumerate(seconds):
        y, x = (i // 4) * 340, (i % 4) * 300
        vision.overlay(
            img[y : y + 340, x : x + 300], pts, t, meta["width"] / meta["height"]
        )
    return Image(data=cv.imencode(".jpg", img)[1].tobytes(), format="jpeg")


@mcp.tool()
def inspect_timeline(project_id: str, revision: int) -> dict[str, object]:
    """Read the versioned timeline as half-open microsecond intervals."""
    with connection() as db:
        m = pj.snapshot(db, project_id, revision)["manifest"]
    return ProjectTimeline.model_validate(
        timeline_view(m, project_id, revision)
    ).model_dump(exclude_none=True)


class Target(tl.Model):
    id: str
    target: Literal["index", "palm", "face", "forehead", "object"]
    start: float = 0
    side: Literal["Any", "Left", "Right"] = "Any"
    box: list[float] | None = None


@mcp.tool()
def track_targets(name: str, targets: list[Target]) -> dict[str, object]:
    """Track up to eight explicit targets independently. Use distinct hand sides or object boxes."""
    if (
        not 1 <= len(targets) <= 8
        or len({t.id for t in targets}) != len(targets)
        or any(not 1 <= len(t.id) <= 48 for t in targets)
    ):
        raise ValueError("Use 1–8 unique target IDs")
    return {t.id: track_target(name, t.target, t.start, t.side, t.box) for t in targets}


@mcp.tool()
def tracking_snapshot(
    name: str, track_id: str, offset: int = 0, limit: int = 500
) -> dict[str, object]:
    """Read track evidence with explicit loss markers. No interpolation over long gaps."""
    if offset < 0 or not 1 <= limit <= 1000:
        raise ValueError("Invalid page")
    pts = coordinates(name, None, track_id, 0, 0)
    data = json.loads((e.OUT / (track_id + ".json")).read_text())
    hz = data.get("sampling_hz", 15)
    entries = samples(pts, hz)
    return {
        "track_id": track_id,
        "source_sha256": data["source"][1],
        "orientation": "display",
        "tracker_version": "3",
        "model_hash": data.get("model_hash"),
        "sampling_hz": hz,
        "target_id": data.get("target_id", track_id),
        "samples": [v.model_dump() for v in entries[offset : offset + limit]],
        "total": len(entries),
    }


@mcp.tool()
def review_preview(
    project_id: str, job_id: str, seconds: list[float], allow_frames: bool = False
) -> Image:
    """Return source/preview comparison. Require permission, max four pairs and three rounds per revision. Times relative to preview."""
    if not allow_frames or not 1 <= len(seconds) <= 4:
        raise ValueError("Require permission and 1–4 frame pairs")
    with connection() as db:
        pj.active(pj.row(db, project_id, write=True))
        row = db.execute(
            "SELECT revision,result FROM render_jobs WHERE id=%s AND project_id=%s AND status='succeeded' AND profile='preview'",
            (job_id, project_id),
        ).fetchone()
        if not row:
            raise ValueError("No successful preview")
        rev = row["revision"]
        result = row["result"]
        m = pj.snapshot(db, project_id, rev)["manifest"]
        if (
            tl.asset(m["name"])["sha256"] != m["sha256"]
            or tl.asset(result["file"])["sha256"] != result["sha256"]
        ):
            raise ValueError("ASSET_CHANGED")
        accepted = db.execute(
            """INSERT INTO review_sessions(project_id,revision,rounds,frames)
        VALUES(%s,%s,1,%s) ON CONFLICT(project_id,revision) DO UPDATE SET rounds=review_sessions.rounds+1,
        frames=review_sessions.frames+excluded.frames WHERE review_sessions.rounds<3 RETURNING rounds""",
            (project_id, rev, 2 * len(seconds)),
        ).fetchone()
        if not accepted:
            raise ValueError("RESOURCE_LIMIT")
        source = tl.sheet(m["name"], [t + result["offset"] for t in seconds])
        preview = tl.sheet(result["file"], seconds)
        return Image(
            data=cv.imencode(".jpg", np.vstack([source, preview]))[1].tobytes(),
            format="jpeg",
        )


if __name__ == "__main__":
    from database import check

    check()
    mcp.run(transport="stdio")
