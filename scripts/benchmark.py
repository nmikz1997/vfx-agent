"""Compare local H.264 encoders on identical synthetic frames. No user media."""

import json
import subprocess
import sys
import time


def measure(codec):
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-nostdin",
        "-f",
        "lavfi",
        "-i",
        "testsrc2=size=1920x1080:rate=30:duration=4",
        "-c:v",
        codec,
        "-f",
        "null",
        "-",
    ]
    start = time.monotonic()
    try:
        result = subprocess.run(cmd, capture_output=True, timeout=90)
    except subprocess.TimeoutExpired:
        return {"status": "timeout"}
    seconds = time.monotonic() - start
    if result.returncode:
        return {
            "status": "unavailable",
            "detail": result.stderr.decode(errors="replace")[-300:],
        }
    return {
        "status": "ok",
        "seconds": round(seconds, 3),
        "fps": round(120 / seconds, 1),
    }


if __name__ == "__main__":
    report = {codec: measure(codec) for codec in ["libx264", "h264_nvenc"]}
    sys.stdout.write(json.dumps(report) + "\n")
    sys.exit(int(report["libx264"]["status"] != "ok"))
