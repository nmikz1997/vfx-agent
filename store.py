"""Append-only storage. Revision is a compare-and-swap token for writers."""

import json
import os
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from schema import resolve


@contextmanager
def database():
    url = os.getenv("VFX_DATABASE_URL")
    if url:
        import psycopg

        db = psycopg.connect(url, connect_timeout=5)
    else:
        directory = Path(__file__).resolve().parent / "data"
        directory.mkdir(exist_ok=True)
        db = sqlite3.connect(directory / "presets.sqlite3")
    with closing(db):
        try:
            kind = "JSONB" if url else "TEXT"
            db.execute(f"""CREATE TABLE IF NOT EXISTS vfx_effect_versions (
                name TEXT NOT NULL, revision INTEGER NOT NULL CHECK(revision>0),
                config {kind} NOT NULL, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY(name,revision))""")
            db.commit()
            if not url:
                db.execute("BEGIN IMMEDIATE")

            def query(sql, args=()):
                return db.execute(sql.replace("?", "%s") if url else sql, args)

            yield query, bool(url)
            db.commit()
        except BaseException:
            db.rollback()
            raise


def save(config, expected_revision):
    preset = resolve(config)
    with database() as (q, pg):
        if pg:
            q("SELECT pg_advisory_xact_lock(hashtext(?))", (preset.name,))
        current = q(
            "SELECT COALESCE(MAX(revision),0) FROM vfx_effect_versions WHERE name=?",
            (preset.name,),
        ).fetchone()[0]
        if current != expected_revision:
            raise ValueError(f"Conflict: current revision {current}")
        payload = preset.model_dump_json()
        if pg:
            from psycopg.types.json import Jsonb

            payload = Jsonb(preset.model_dump())
        q(
            "INSERT INTO vfx_effect_versions(name,revision,config) VALUES(?,?,?)",
            (preset.name, current + 1, payload),
        )
    return {"name": preset.name, "revision": current + 1}


def get(name, revision=None):
    with database() as (q, pg):
        sql = "SELECT revision,config FROM vfx_effect_versions WHERE name=?"
        row = q(
            sql
            + (" AND revision=?" if revision is not None else "")
            + " ORDER BY revision DESC LIMIT 1",
            (name, revision) if revision is not None else (name,),
        ).fetchone()
        if not row:
            raise ValueError("Unknown preset or revision")
        return {
            "revision": row[0],
            "config": resolve(row[1] if pg else json.loads(row[1])).model_dump(),
        }


def catalog():
    with database() as (q, _):
        return [
            {"name": n, "revision": v}
            for n, v in q(
                "SELECT name,MAX(revision) FROM vfx_effect_versions GROUP BY name ORDER BY name"
            )
        ]
