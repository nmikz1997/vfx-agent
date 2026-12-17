"""End-to-end smoke test using a temporary synthetic source, no private assets."""

import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def run():
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        shutil.copytree(Path(__file__).parent / "src", root / "src")
        for module in [
            "server.py",
            "engine.py",
            "effects.py",
            "store.py",
            "database.py",
            "projects.py",
            "timeline.py",
            "jobs.py",
            "masks.py",
            "model_registry.py",
            "plugins.py",
            "gpu_blend.py",
            "cache_control.py",
            "particles.py",
            "graph.py",
            "vision.py",
            "schema.py",
            "composite.py",
        ]:
            shutil.copy(Path(__file__).with_name(module), root)
        (root / "input").mkdir()
        await asyncio.to_thread(
            subprocess.run,
            [
                "ffmpeg",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "testsrc2=size=320x240:duration=1:rate=30",
                str(root / "input/test.mp4"),
            ],
            check=True,
        )
        params = StdioServerParameters(
            command=sys.executable,
            env={"VFX_DATABASE_URL": os.environ["VFX_TEST_DATABASE_URL"]},
            args=[str(root / "server.py")],
        )
        async with stdio_client(params) as streams, ClientSession(*streams) as session:
            await session.initialize()

            async def call(tool, **kwargs):
                res = await session.call_tool(tool, kwargs)
                assert not res.isError, res.content
                return res

            assert len((await session.list_tools()).tools) >= 12
            assert (
                await session.call_tool("inspect_video", {"name": "../test.mp4"})
            ).isError
            frames = await call("extract_frames", name="test.mp4", seconds=[0.1, 0.5])
            assert len(frames.content) == 2 and frames.content[0].type == "image"
            import uuid

            cfg = json.loads(Path(__file__).with_name("fireball.json").read_text())
            cfg["name"] = "fx_" + uuid.uuid4().hex
            graph_data = (await call("preset_to_graph", config=cfg)).structuredContent
            await call("save_graph", graph_data=graph_data, expected_revision=0)
            reopened = (
                await call("get_graph", name=cfg["name"], revision=1)
            ).structuredContent
            assert reopened["graph"] == graph_data
            await call("render_graph", name="test.mp4", graph_data=reopened["graph"])
            graph_data["nodes"][-1]["inputs"] = ["out"]
            before = set((root / "output").iterdir())
            assert (
                await session.call_tool(
                    "render_graph", {"name": "test.mp4", "graph_data": graph_data}
                )
            ).isError
            assert before == set((root / "output").iterdir())
            await call("preset_schema")
            await call("validate_preset", config=cfg)
            await call("save_preset", config=cfg, expected_revision=0)
            assert (
                await session.call_tool(
                    "save_preset", {"config": cfg, "expected_revision": 0}
                )
            ).isError
            cfg["size"] = 0.7
            await call("save_preset", config=cfg, expected_revision=1)
            await call("list_presets")
            assert (
                await call("get_preset", preset=cfg["name"], revision=1)
            ).structuredContent["config"]["size"] == 0.44
            obj = await call(
                "render_preset",
                name="test.mp4",
                preset=cfg["name"],
                start=0,
                revision=1,
                overrides={"components.core.color": "#0099FF"},
            )
            assert obj.structuredContent["painted_frames"] == 15
            assert (
                await call("get_preset", preset=cfg["name"], revision=1)
            ).structuredContent["config"]["components"][2]["params"][
                "color"
            ] == "#FF5600"
            for effect in ["orange", "magic_circle"]:
                obj = await call(
                    "render_video",
                    name="test.mp4",
                    effect=effect,
                    points=[[0, 0.45, 0.5]],
                    start=0,
                    end=1,
                    preview=effect == "orange",
                )
                data = obj.structuredContent
                assert (
                    data["audio"]
                    and abs(data["seconds"] - 1) < 0.15
                    and data["painted_frames"] >= 15
                ), data
                assert (root / "output" / data["file"]).exists()

            pid = await check_projects(session, call, cfg, root)
        async with stdio_client(params) as streams, ClientSession(*streams) as session:
            await session.initialize()
            await check_restart(call, pid, cfg)
        print("MCP smoke test passed")


async def check_review_budget(session, call, pid, job):
    args = {"project_id": pid, "job_id": job, "seconds": [0.2]}
    assert (await session.call_tool("review_preview", args)).isError
    args["allow_frames"] = True
    assert (
        await session.call_tool(
            "review_preview", {**args, "seconds": [0.1, 0.2, 0.3, 0.4, 0.5]}
        )
    ).isError
    for _ in range(3):
        response = await call("review_preview", **args)
        assert response.content[0].type == "image"
    exhausted = await session.call_tool("review_preview", args)
    assert exhausted.isError and "RESOURCE_LIMIT" in exhausted.content[0].text


async def check_restart(call, pid, cfg):
    project = (await call("get_project", project_id=pid)).structuredContent
    assert project["published_revision"] == 1 and project["head_revision"] == 3
    await call("render_project_version", project_id=pid, revision=1)
    restored = (await call("get_graph", name=cfg["name"], revision=1)).structuredContent
    assert restored["compiled"]["size"] == 0.44
    await call(
        "remix_project",
        project_id=pid,
        base_revision=1,
        expected_revision=3,
        layer_id="b",
        overrides={"components.core.color": "#0099FF"},
    )
    updated = (await call("get_project", project_id=pid)).structuredContent
    assert updated["head_revision"] == 4 and updated["published_revision"] == 1
    await call("render_project_version", project_id=pid, revision=4)


async def check_projects(session, call, cfg, root):
    async def result(tool, **kwargs):
        return (await call(tool, **kwargs)).structuredContent

    project = await result("create_project", name="Smoke")
    pid = project["id"]
    v = await result(
        "save_project_version",
        project_id=pid,
        name="test.mp4",
        expected_revision=0,
        layers=[
            {
                "id": "a",
                "effect": "orange",
                "start": 0,
                "end": 1,
                "points": [[0, 0.5, 0.5]],
                "cue": "pop",
            },
            {
                "id": "b",
                "effect": "preset",
                "start": 0,
                "end": 1,
                "preset": cfg["name"],
            },
        ],
    )
    assert v["head_revision"] == 1
    pending = await result("enqueue_render", project_id=pid, revision=1)
    assert (await result("cancel_render", job_id=pending["job_id"]))[
        "status"
    ] == "cancelled"
    await result(
        "enqueue_render",
        project_id=pid,
        revision=1,
        start=0.2,
        end=0.8,
        encoder="libx264",
    )
    await asyncio.to_thread(
        subprocess.run,
        [sys.executable, str(root / "jobs.py"), "once"],
        env={**os.environ, "VFX_DATABASE_URL": os.environ["VFX_TEST_DATABASE_URL"]},
        check=True,
        timeout=60,
    )
    rows = (await call("list_render_jobs", project_id=pid)).structuredContent["result"]
    assert rows[0]["status"] == "succeeded", rows
    assert abs(rows[0]["result"]["seconds"] - 0.6) < 0.1
    one = await result("render_project_version", project_id=pid, revision=1)
    assert one["audio"]
    assert one["outputs"][0]["frame_count"] == 15
    await call("inspect_timeline", project_id=pid, revision=1)
    await check_review_budget(session, call, pid, one["job_id"])
    await call(
        "remix_project",
        project_id=pid,
        expected_revision=1,
        base_revision=1,
        audio={"gain": 0.1},
    )
    two = await result("render_project_version", project_id=pid, revision=2)
    assert two["visual_cache_hit"]
    await call(
        "contact_sheet",
        name="test.mp4",
        seconds=[0.25],
        compare_with=two["file"],
    )
    branch = await result(
        "duplicate_project",
        source_project_id=pid,
        source_revision=1,
        name="copy",
    )
    assert branch["id"] != pid
    restored = await result(
        "restore_project_version",
        project_id=pid,
        revision=1,
        expected_revision=2,
    )
    assert restored["head_revision"] == 3
    assert (
        await session.call_tool(
            "restore_project_version",
            {"project_id": pid, "revision": 1, "expected_revision": 2},
        )
    ).isError
    published = await result(
        "publish_project_version",
        project_id=pid,
        revision=1,
        expected_lock_version=restored["lock_version"],
    )
    archived = await result(
        "archive_project",
        project_id=pid,
        expected_lock_version=published["lock_version"],
    )
    assert archived["archived_at"]
    await call(
        "restore_project",
        project_id=pid,
        expected_lock_version=archived["lock_version"],
    )

    return pid


if __name__ == "__main__":
    asyncio.run(run())
