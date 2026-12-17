"""End-to-end smoke test using a temporary synthetic source, no private assets."""

import asyncio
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
        for module in ["server.py", "engine.py", "effects.py"]:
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
            command=sys.executable, args=[str(root / "server.py")]
        )
        async with stdio_client(params) as streams, ClientSession(*streams) as session:
            await session.initialize()

            async def call(tool, **kwargs):
                res = await session.call_tool(tool, kwargs)
                assert not res.isError, res.content
                return res

            assert len((await session.list_tools()).tools) >= 6
            assert (
                await session.call_tool("inspect_video", {"name": "../test.mp4"})
            ).isError
            frames = await call("extract_frames", name="test.mp4", seconds=[0.1, 0.5])
            assert len(frames.content) == 2 and frames.content[0].type == "image"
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
        print("MCP smoke test passed")


if __name__ == "__main__":
    asyncio.run(run())
