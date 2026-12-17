"""Back up bundled Compose installation and rehearse a restore without overwrites."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

from database import ROOT, check, connection

FOLDERS = ("input", "output", "data/plugins", "models")


def checksum(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def copy_assets(src, dst):
    hashes = {}
    for name in FOLDERS:
        folder = src / name
        if folder.is_symlink() or folder.parent.is_symlink():
            raise ValueError("Unsafe media root")
        (dst / name).mkdir(parents=True, exist_ok=True)
        for path in folder.glob("*"):
            if path.is_symlink():
                raise ValueError("Backup requires regular files")
            if not path.is_file() or (
                name == "output"
                and (path.name.startswith("cache-") or path.name.startswith("."))
            ):
                continue
            target = dst / name / path.name
            shutil.copyfile(path, target)
            hashes[str(target.relative_to(dst))] = checksum(target)
    return hashes


def pg(*args, **opts):
    return subprocess.run(
        ["docker", "compose", "--env-file", ".env.vfx", "exec", "-T", "db", *args],
        cwd=ROOT,
        check=True,
        **opts,
    )


def backup():
    dest = ROOT / "data/backups"
    dest.mkdir(mode=0o700, parents=True, exist_ok=True)
    if dest.is_symlink() or dest.parent.is_symlink():
        raise ValueError("Unsafe destination")
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        folder = Path(tmp)
        with (folder / "db.dump").open("xb") as out:
            pg("pg_dump", "-U", "vfx", "-Fc", "vfx", stdout=out)
        hashes = copy_assets(ROOT, folder)
        hashes["db.dump"] = checksum(folder / "db.dump")
        rev = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip()
        (folder / "manifest.json").write_text(
            json.dumps({"code": rev, "files": hashes}, sort_keys=True)
        )
        new = dest / uuid.uuid4().hex
        folder.rename(new)
        return str(new)


def replay(folder):
    import engine
    import masks
    import plugins
    import timeline

    check()
    with connection() as db:
        record = db.execute(
            "SELECT project_id,revision,manifest FROM project_versions ORDER BY created_at DESC LIMIT 1"
        ).fetchone()
    if not record:
        return {"database": "ready", "rendered": False}
    engine.ROOT = folder
    engine.OUT = folder / "output"
    plugins.ROOT = folder / "data/plugins"
    masks.ROOT = folder
    m = record["manifest"]
    result = timeline.export(m, True, "libx264", 0, min(m["duration"], 2))
    return {
        "database": "ready",
        "rendered": True,
        "project": str(record["project_id"]),
        "revision": record["revision"],
        "checksum": result["sha256"],
    }


def verify(src):
    manifest = json.loads((src / "manifest.json").read_text())
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        files = copy_assets(src, folder)
        dump = src / "db.dump"
        if dump.is_symlink():
            raise ValueError("Invalid dump")
        files["db.dump"] = checksum(dump)
        if manifest["files"] != files:
            raise ValueError("Backup checksum mismatch")
        db = "vfx_rehearsal_" + uuid.uuid4().hex
        pg("createdb", "-U", "vfx", db)
        try:
            with dump.open("rb") as f:
                pg(
                    "pg_restore",
                    "--exit-on-error",
                    "--no-owner",
                    "-U",
                    "vfx",
                    "-d",
                    db,
                    stdin=f,
                )
            password = (
                (ROOT / ".env.vfx").read_text().strip().removeprefix("VFX_PASSWORD=")
            )
            os.environ["VFX_DATABASE_URL"] = (
                f"postgresql://vfx:{password}@127.0.0.1:55432/{db}"
            )
            return replay(folder)
        finally:
            pg("dropdb", "-U", "vfx", db)


if __name__ == "__main__":
    os.umask(0o077)
    if os.getenv("VFX_DATABASE_URL") or not (ROOT / ".env.vfx").is_file():
        sys.exit("Bundled database only")
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify", type=Path)
    args = parser.parse_args()
    if args.verify:
        sys.stdout.write(json.dumps(verify(args.verify)) + "\n")
    else:
        sys.stdout.write(backup() + "\n")
