"""Generate an entirely local demo, without Codex, an account or a running database."""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def run(root, engine, tl, freeze):
    with tempfile.TemporaryDirectory() as folder:
        f = Path(folder)
        engine.ROOT = f
        engine.OUT = f / "output"
        engine.OUT.mkdir()
        (f / "input").mkdir()
        name = "example.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "color=c=0x0d1521:size=720x1280:rate=30:duration=4",
                "-c:v",
                "libx264",
                str(f / "input" / name),
            ],
            check=True,
        )
        manifest = {
            **tl.asset(name),
            "duration": 4,
            "audio_source": False,
            "audio": {},
            "renderer": "studio-1",
            "layers": [],
        }
        for index, (effect, begin, end, cue) in enumerate(
            [
                ("orange", 0.2, 1.4, "pop"),
                ("magic_circle", 1.4, 3.8, "cast"),
                ("particles", 1.4, 3.8, "none"),
            ]
        ):
            clip = tl.Clip(
                id="layer" + str(index),
                effect=effect,
                start=begin,
                end=end,
                cue=cue,
                size=0.66 if index else 0.36,
                points=[[begin, 0.42, 0.58], [end, 0.55, 0.42]],
            )
            manifest["layers"].append(freeze(name, clip, 4))
        result = tl.export(manifest, False, "libx264")
        out = root / "output" / result["file"]
        if out.parent.is_symlink():
            raise ValueError("Unexpected output path")
        with out.open("xb") as dest, (engine.OUT / result["file"]).open("rb") as src:
            shutil.copyfileobj(src, dest)
        sys.stdout.write(json.dumps(result) + "\n")


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    import engine
    import timeline
    from server import freeze

    run(root, engine, timeline, freeze)
