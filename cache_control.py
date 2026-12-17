"""Only generated visual cache pairs are eligible. Hold a lease through mux."""

import fcntl
import re
from contextlib import contextmanager

import engine as e


@contextmanager
def lease(exclusive=False):
    p = e.OUT / ".render.lock"
    if e.OUT.is_symlink() or p.is_symlink():
        raise ValueError("Unsafe cache path")
    with p.open("a") as f:
        fcntl.flock(f, (fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH) | fcntl.LOCK_NB)
        yield


def prune_cache(keep_mb: int = 4096, apply: bool = False) -> dict[str, object]:
    """Preview oldest cached video eviction by default. Never touches final edits or tracks."""
    if keep_mb < 0:
        raise ValueError("Negative quota")
    with lease(True):
        files = [
            p
            for p in e.OUT.glob("cache-*")
            if re.fullmatch(r"cache-[0-9a-f]{64}\.(mp4|m4a)", p.name)
            and not p.is_symlink()
            and p.is_file()
        ]
        size = sum(p.stat().st_size for p in files)
        remaining = size
        count = 0
        for p in sorted(files, key=lambda p: p.stat().st_mtime_ns):
            if remaining <= keep_mb * 1024**2:
                break
            remaining -= p.stat().st_size
            count += 1
            if apply:
                p.unlink()
                p.with_suffix(".sha256").unlink(missing_ok=True)
        return {
            "bytes": size,
            "selected": count,
            "freed_if_applied": size - remaining,
            "applied": apply,
        }
