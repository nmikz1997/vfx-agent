"""Offline approval of rendered RGBA plugins. No foreign Python in MCP."""

import argparse
import base64
import hashlib
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path
from typing import Literal

import cv2 as cv
import numpy as np
from pydantic import Field

from schema import Key, Model

ROOT = Path(__file__).resolve().parent / "data" / "plugins"


class Plugin(Model):
    plugin_id: Key
    plugin_version: int = Field(ge=1, le=999999)
    engine_api_version: Literal["1"] = "1"
    artifact_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    inputs: Literal["time"] = "time"
    outputs: Literal["rgba"] = "rgba"
    capabilities: Literal["pixels"] = "pixels"
    params_schema: Literal["transform-v1"] = "transform-v1"
    color_space: Literal["sRGB"] = "sRGB"
    alpha: Literal["straight"] = "straight"
    fps: Literal[30] = 30


def sandbox(name, image):
    return [
        "docker",
        "run",
        "--name",
        name,
        "--pull=never",
        "--rm",
        "--network=none",
        "--user=65534:65534",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--tmpfs=/tmp:rw,noexec,nosuid,size=128m",
        "--pids-limit=128",
        "--memory=2g",
        "--cpus=2",
        "--ulimit",
        "fsize=16777216",
        image,
    ]


def isolated():
    image = subprocess.check_output(
        ["docker", "image", "inspect", "--format={{.Id}}", "vfx-crystal:local"],
        text=True,
        timeout=10,
    ).strip()
    if not image.startswith("sha256:") or len(image) != 71:
        raise ValueError("Invalid local image")
    name = "vfx-" + uuid.uuid4().hex
    # The image runs the single built-in template, never project content.
    with tempfile.TemporaryFile() as output:
        try:
            subprocess.run(sandbox(name, image), stdout=output, timeout=180, check=True)
            if output.tell() > 16 * 1024**2:
                raise ValueError("Oversized output")
            output.seek(0)
            return decode(output)
        finally:
            subprocess.run(
                ["docker", "rm", "-f", name], capture_output=True, timeout=10
            )


def decode(lines):
    frames = []
    for line in lines:
        if not line.startswith(b"VFXPNG "):
            continue
        png = base64.b64decode(line[7:].strip(), validate=True)
        if (
            len(png) > 100000
            or png[:8] != b"\x89PNG\r\n\x1a\n"
            or png[16:24] != bytes.fromhex("0000008000000080")
        ):
            raise ValueError("Unexpected frame")
        frame = cv.imdecode(np.frombuffer(png, np.uint8), cv.IMREAD_UNCHANGED)
        if (
            frame is None
            or frame.shape != (128, 128, 4)
            or frame.dtype != np.uint8
            or frame[:, :, 3].max() == 0
        ):
            raise ValueError("Expected BGRA")
        frames.append(frame[:, :, [2, 1, 0, 3]])
    if len(frames) != 30:
        raise ValueError("Expected 30 frames")
    return np.stack(frames).tobytes()


def location(key, version):
    if ROOT.is_symlink() or ROOT.parent.is_symlink():
        raise ValueError("Unsafe registry")
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    return ROOT / f"{key}-{version}.json"


def approved(plugin: Plugin):
    path = location(plugin.plugin_id, plugin.plugin_version)
    if path.is_symlink() or Plugin.model_validate_json(path.read_bytes()) != plugin:
        raise ValueError("Unapproved plugin")
    artifact = ROOT / (plugin.artifact_sha256 + ".rgba")
    if artifact.is_symlink() or artifact.stat().st_size != 30 * 128 * 128 * 4:
        raise ValueError("Invalid plugin size")
    pixels = artifact.read_bytes()
    if hashlib.sha256(pixels).hexdigest() != plugin.artifact_sha256:
        raise ValueError("Checksum mismatch")
    return np.frombuffer(pixels, np.uint8).reshape(30, 128, 128, 4)


def draw_plugin(plugin):
    frames = approved(plugin)

    def draw(img, center, r, t, left, color):
        rgba = frames[int(t * 30) % 30].astype(np.float32)
        rgba[:, :, :3] *= rgba[:, :, 3:] / 255
        x, y = center
        h, w = img.shape[:2]
        d = max(1, round(r))
        x0, y0 = max(0, x - d), max(0, y - d)
        roi = img[y0 : min(y + d, h), x0 : min(x + d, w)]
        if not roi.size:
            return
        matrix = np.float32([[d / 64, 0, x - d - x0], [0, d / 64, y - d - y0]])
        fg = cv.warpAffine(rgba, matrix, (roi.shape[1], roi.shape[0]))
        roi[:] = np.clip(fg[:, :, 2::-1] + roi * (1 - fg[:, :, 3:] / 255), 0, 255)

    return draw


def list_plugins() -> list[dict[str, object]]:
    """List approved immutable pixel sequences available for project layers."""
    location("check", 1)
    return [
        Plugin.model_validate_json(p.read_bytes()).model_dump()
        for p in ROOT.glob("*.json")
        if not p.is_symlink()
    ]


def stage(version):
    data = isolated()
    digest = hashlib.sha256(data).hexdigest()
    plugin = Plugin(plugin_id="crystal", plugin_version=version, artifact_sha256=digest)
    if location("crystal", version).exists():
        raise ValueError("Choose a new version")
    pixels = ROOT / (digest + ".rgba")
    if pixels.is_symlink():
        raise ValueError("Unsafe artifact")
    if not pixels.exists():
        with pixels.open("xb") as f:
            f.write(data)
    frames = np.frombuffer(data, np.uint8).reshape(30, 128, 128, 4)
    preview = ROOT / (digest + ".png")
    if not preview.exists():
        with preview.open("xb") as dest:
            dest.write(
                cv.imencode(".png", np.hstack(frames[::5])[:, :, [2, 1, 0, 3]])[
                    1
                ].tobytes()
            )
    return plugin


def approve(plugin):
    path = location(plugin.plugin_id, plugin.plugin_version)
    p = ROOT / (plugin.artifact_sha256 + ".rgba")
    if (
        p.is_symlink()
        or p.stat().st_size != 1966080
        or hashlib.sha256(p.read_bytes()).hexdigest() != plugin.artifact_sha256
    ):
        raise ValueError("Unverified pixels")
    with path.open("x") as f:
        f.write(plugin.model_dump_json())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["stage", "approve"])
    parser.add_argument("--version", type=int, default=1)
    parser.add_argument("--sha256")
    args = parser.parse_args()
    if args.action == "stage":
        sys.stdout.write(stage(args.version).model_dump_json() + "\n")
    else:
        approve(
            Plugin(
                plugin_id="crystal",
                plugin_version=args.version,
                artifact_sha256=args.sha256,
            )
        )
