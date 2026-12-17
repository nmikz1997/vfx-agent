"""Local synthetic workload. Report three-run median durations and RSS."""

import json
import resource
import subprocess
import sys
import tempfile
from pathlib import Path
from statistics import median
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def measure(file, engine, vision, draw, cv):
    totals = {"decode": 0.0, "track": 0.0, "compose": 0.0}
    prev = None
    with engine.frames(file, None, 30) as (_, __, frames):
        for index in range(300):
            begin = perf_counter()
            img = next(frames)
            a = perf_counter()
            gray = cv.cvtColor(cv.resize(img, (480, 270)), cv.COLOR_BGR2GRAY)
            if prev is not None:
                vision.motion(prev, gray)
            prev = gray
            b = perf_counter()
            draw(img, (960, 540), 240, index / 30, 10 - index / 30, "amber")
            totals["decode"] += a - begin
            totals["track"] += b - a
            totals["compose"] += perf_counter() - b
    return totals


def encode(file, codec):
    begin = perf_counter()
    try:
        process = subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                str(file),
                "-c:v",
                codec,
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            timeout=180,
        )
    except subprocess.TimeoutExpired:
        return None
    return perf_counter() - begin if process.returncode == 0 else None


def report():
    import cv2 as cv

    import engine
    import timeline
    import vision
    from composite import compose
    from schema import resolve

    draw = compose(resolve(json.loads((engine.ROOT / "fireball.json").read_text())))
    with tempfile.TemporaryDirectory() as tmp:
        engine.ROOT = Path(tmp)
        folder = engine.ROOT / "input"
        folder.mkdir()
        path = folder / "benchmark.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "testsrc2=size=1920x1080:rate=30:d=10",
                "-preset",
                "ultrafast",
                "-c:v",
                "libx264",
                str(path),
            ],
            check=True,
            timeout=180,
        )
        runs = [measure(path.name, engine, vision, draw, cv) for _ in range(3)]
        seconds = {k: median(run[k] for run in runs) for k in runs[0]}
        for codec in ["libx264", "h264_nvenc"]:
            values = [encode(path, codec) for _ in range(3)]
            if all(values):
                seconds["transcode_" + codec] = median(values)
        return {
            "hardware": timeline.check_hardware(),
            "frames": 300,
            "median_seconds": seconds,
            "fps": {k: round(300 / v, 2) for k, v in seconds.items()},
            "python_max_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        }


if __name__ == "__main__":
    sys.stdout.write(json.dumps(report(), indent=2) + "\n")
