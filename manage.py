import argparse
import json
import sqlite3
from datetime import datetime
from pathlib import Path

from alembic import command
from alembic.config import Config
from psycopg.types.json import Jsonb

from database import ROOT, check, connection
from schema import resolve


def upgrade():
    config = Config()
    config.set_main_option("script_location", str(ROOT / "migrations"))
    command.upgrade(config, "head")


def transfer(path, apply=False):
    old = sqlite3.connect(path.resolve(strict=True).as_uri() + "?mode=ro", uri=True)
    try:
        rows = old.execute(
            "SELECT name,revision,config,created_at FROM vfx_effect_versions ORDER BY name,revision"
        ).fetchall()
    finally:
        old.close()
    pending = []
    with connection() as db:
        if apply:
            db.execute("LOCK TABLE vfx_effect_versions IN SHARE ROW EXCLUSIVE MODE")
        for name, rev, raw, created in rows:
            data = json.loads(raw)
            if resolve(data).name != name or rev < 1:
                raise ValueError("Invalid source preset")
            values = (name, rev, Jsonb(data), datetime.fromisoformat(created))
            row = db.execute(
                "SELECT config,created_at FROM vfx_effect_versions WHERE name=%s AND revision=%s",
                values[:2],
            ).fetchone()
            if not row:
                pending.append(values)
            elif row["config"] != data or row["created_at"] != values[3]:
                raise ValueError(f"Conflict: {name}@{rev}")
        if apply:
            for values in pending:
                db.execute(
                    "INSERT INTO vfx_effect_versions(name,revision,config,created_at) VALUES(%s,%s,%s,%s)",
                    values,
                )
    return {"read": len(rows), "new": len(pending), "applied": apply}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["upgrade", "doctor", "import"])
    parser.add_argument("--source", type=Path, default=ROOT / "data/presets.sqlite3")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if args.action == "upgrade":
        upgrade()
    check()
    result = (
        transfer(args.source, args.apply)
        if args.action == "import"
        else {"database": "ready"}
    )
    import sys

    sys.stdout.write(json.dumps(result) + "\n")
