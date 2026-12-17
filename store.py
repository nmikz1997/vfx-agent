from psycopg.types.json import Jsonb

from database import connection
from graph import Graph, compile_graph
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


def save_graph(graph_data: Graph, expected_revision: int) -> dict[str, object]:
    """Append an immutable graph version using settings.name as its key."""
    compiled = compile_graph(graph_data)
    name = compiled["name"]
    with connection() as db:
        db.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", ("graph:" + name,))
        current = db.execute(
            "SELECT coalesce(max(revision),0) AS n FROM graph_versions WHERE name=%s",
            (name,),
        ).fetchone()["n"]
        if current != expected_revision:
            raise Fault("CONFLICT", current_revision=current)
        db.execute(
            "INSERT INTO graph_versions(name,revision,graph,compiled) VALUES (%s,%s,%s,%s)",
            (name, current + 1, Jsonb(graph_data.model_dump()), Jsonb(compiled)),
        )
    return {"name": name, "revision": current + 1}


def get_graph(name: str, revision: int) -> dict[str, object]:
    """Open a graph and its frozen preset by exact revision."""
    with connection() as db:
        row = db.execute(
            "SELECT name,revision,graph,compiled FROM graph_versions WHERE name=%s AND revision=%s",
            (name, revision),
        ).fetchone()
        if not row:
            raise Fault("NOT_FOUND")
        if compile_graph(Graph.model_validate(row["graph"])) != row["compiled"]:
            raise Fault("UNSUPPORTED_VERSION")
        return row
