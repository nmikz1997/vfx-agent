from psycopg.types.json import Jsonb

from database import connection
from schema import resolve
from src.vfx_agent.domain.runtime import Fault


def save(config, expected_revision):
    preset = resolve(config)
    with connection() as db:
        db.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (preset.name,))
        current = db.execute(
            "SELECT COALESCE(MAX(revision),0) AS n FROM vfx_effect_versions WHERE name=%s",
            (preset.name,),
        ).fetchone()["n"]
        if current != expected_revision:
            raise Fault("CONFLICT", current_revision=current)
        db.execute(
            "INSERT INTO vfx_effect_versions(name,revision,config) VALUES(%s,%s,%s)",
            (preset.name, current + 1, Jsonb(preset.model_dump())),
        )
    return {"name": preset.name, "revision": current + 1}


def get(name, revision=None):
    with connection() as db:
        row = db.execute(
            "SELECT revision,config FROM vfx_effect_versions WHERE name=%s AND (%s::int IS NULL OR revision=%s) ORDER BY revision DESC LIMIT 1",
            (name, revision, revision),
        ).fetchone()
        if not row:
            raise ValueError("Unknown preset or revision")
        return {
            "revision": row["revision"],
            "config": resolve(row["config"]).model_dump(),
        }


def catalog():
    with connection() as db:
        return db.execute(
            "SELECT name,MAX(revision) AS revision FROM vfx_effect_versions GROUP BY name ORDER BY name"
        ).fetchall()
