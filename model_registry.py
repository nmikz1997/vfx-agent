"""Explicit local model enrollment. Never fetch URLs from a project."""

import argparse
import fcntl
import hashlib
import json
import os
import shutil
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "models"
HAND_HASH = "fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1"
NAMES = {"depth": "depth-small.onnx", "hand": "hand.task"}


def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


@contextmanager
def locked(kind, exclusive=False):
    path = ROOT / ("." + kind + ".lock")
    if ROOT.is_symlink() or path.is_symlink() or (ROOT / NAMES[kind]).is_symlink():
        raise ValueError("Unsafe model path")
    ROOT.mkdir(mode=0o700, exist_ok=True)
    with path.open("a") as f:
        fcntl.flock(f, (fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH) | fcntl.LOCK_NB)
        yield ROOT / NAMES[kind]


def list_models() -> list[dict[str, object]]:
    """Report hashes and sizes of local optional weights."""
    result = []
    for key in NAMES:
        with locked(key) as path:
            if path.is_file():
                result.append(
                    {"id": key, "sha256": digest(path), "bytes": path.stat().st_size}
                )
    return result


def enroll(kind, source, expected):
    with locked(kind, True) as path:
        if kind == "hand" and expected != HAND_HASH:
            raise ValueError("Invalid hand version")
        if (
            not source.is_file()
            or source.is_symlink()
            or not 0 < source.stat().st_size <= 1024**3
        ):
            raise ValueError("Invalid local weights")
        with tempfile.TemporaryDirectory(dir=ROOT) as d:
            tmp = Path(d) / "weights"
            shutil.copyfile(source, tmp)
            if digest(tmp) != expected:
                raise ValueError("Checksum mismatch")
            os.replace(tmp, path)


def remove(kind, apply):
    with locked(kind, True) as path:
        result = {"id": kind, "bytes": path.stat().st_size, "apply": apply}
        if apply:
            path.unlink()
        return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["list", "enroll", "remove"])
    parser.add_argument("--id", choices=list(NAMES))
    parser.add_argument("--source", type=Path)
    parser.add_argument("--sha256")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if args.action == "enroll":
        if not (args.id and args.source and args.sha256):
            parser.error("Need --id --source --sha256")
        enroll(args.id, args.source, args.sha256)
    if args.action == "remove" and not args.id:
        parser.error("Need --id")
    result = remove(args.id, args.apply) if args.action == "remove" else list_models()
    sys.stdout.write(json.dumps(result) + "\n")
