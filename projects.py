"""Project metadata, immutable snapshots and optimistic transactions."""

from typing import Literal
from uuid import UUID, uuid4

from psycopg.types.json import Jsonb

from database import connection
from src.vfx_agent.domain.runtime import Fault


def row(db, pid, lock=None, write=False):
    obj = db.execute(
        "SELECT * FROM projects WHERE id=%s" + (" FOR UPDATE" if write else ""),
        (UUID(pid),),
    ).fetchone()
    if not obj:
        raise Fault("NOT_FOUND")
    if lock is not None and obj["lock_version"] != lock:
        raise Fault("CONFLICT", current_lock_version=obj["lock_version"])
    return obj


def active(obj):
    if obj["archived_at"]:
        raise Fault("ARCHIVED")


def validate(name, description):
    if not 1 <= len(name.strip()) <= 150 or len(description) > 2000:
        raise ValueError("Invalid project metadata")
    return name.strip()


def insert(db, name, description):
    pid = uuid4()
    db.execute(
        "INSERT INTO projects(id,name,description) VALUES(%s,%s,%s)",
        (pid, validate(name, description), description),
    )
    return str(pid)


def create_project(name: str, description: str = "") -> dict[str, object]:
    """Create an empty local project. Keep its ID for all edits."""
    with connection() as db:
        return row(db, insert(db, name, description))


def get_project(project_id: str) -> dict[str, object]:
    """Read lock_version, head, publication and linked sources."""
    with connection() as db:
        obj = row(db, project_id)
        obj["assets"] = db.execute(
            "SELECT filename,sha256 FROM project_assets WHERE project_id=%s",
            (project_id,),
        ).fetchall()
        return obj


def list_projects(
    query: str = "",
    status: Literal["active", "archived", "all"] = "active",
    limit: int = 20,
    cursor: str = "",
) -> dict[str, object]:
    """Find projects. Pass the returned cursor for the next page with the same filters."""
    import json

    if not 1 <= limit <= 100:
        raise ValueError("Invalid limit")
    sql = "SELECT * FROM projects WHERE strpos(lower(name),lower(%s))>0"
    args = [query]
    if status != "all":
        sql += (
            " AND archived_at IS NULL"
            if status == "active"
            else " AND archived_at IS NOT NULL"
        )
    if cursor:
        q, s, t, pid = json.loads(cursor)
        if [q, s] != [query, status]:
            raise ValueError("Invalid cursor")
        sql += " AND (updated_at,id)<(%s::timestamptz,%s::uuid)"
        args.extend([t, pid])
    with connection() as db:
        data = db.execute(
            sql + " ORDER BY updated_at DESC,id DESC LIMIT %s", (*args, limit + 1)
        ).fetchall()
    nxt = ""
    if len(data) > limit:
        last = data[limit - 1]
        nxt = json.dumps(
            [query, status, last["updated_at"].isoformat(), str(last["id"])]
        )
    return {"items": data[:limit], "cursor": nxt}


def update_project(
    project_id: str, patch: dict, expected_lock_version: int
) -> dict[str, object]:
    """Change only name/description; do not create a content revision."""
    if (
        not patch
        or patch.keys() - {"name", "description"}
        or not all(isinstance(x, str) for x in patch.values())
    ):
        raise ValueError("Invalid patch")
    with connection() as db:
        obj = row(db, project_id, expected_lock_version, True)
        active(obj)
        obj.update(patch)
        name = validate(obj["name"], obj["description"])
        db.execute(
            "UPDATE projects SET name=%s,description=%s,lock_version=lock_version+1,updated_at=now() WHERE id=%s",
            (name, obj["description"], project_id),
        )
        return row(db, project_id)


def archive(project_id, expected, desired):
    with connection() as db:
        obj = row(db, project_id, expected, True)
        if bool(obj["archived_at"]) != desired:
            db.execute(
                "UPDATE projects SET archived_at=CASE WHEN %s THEN now() ELSE NULL END,lock_version=lock_version+1,updated_at=now() WHERE id=%s",
                (desired, project_id),
            )
        return row(db, project_id)


def archive_project(project_id: str, expected_lock_version: int) -> dict[str, object]:
    """Soft archive; keep all history and media."""
    return archive(project_id, expected_lock_version, True)


def restore_project(project_id: str, expected_lock_version: int) -> dict[str, object]:
    """Unarchive without changing content."""
    return archive(project_id, expected_lock_version, False)


def snapshot(db, pid, revision):
    v = db.execute(
        "SELECT revision,parent_revision,manifest FROM project_versions WHERE project_id=%s AND revision=%s",
        (pid, revision),
    ).fetchone()
    if not v:
        raise Fault("NOT_FOUND")
    return v


def open_project(project_id: str, revision: int | None = None) -> dict[str, object]:
    """Open an immutable edit with all resolved effects."""
    with connection() as db:
        obj = row(db, project_id)
        return snapshot(
            db, project_id, obj["head_revision"] if revision is None else revision
        )


def list_project_versions(
    project_id: str, before_revision: int | None = None, limit: int = 20
) -> list[dict[str, object]]:
    """History, newest first. Use last revision as exclusive pagination boundary."""
    if not 1 <= limit <= 100:
        raise ValueError("Invalid limit")
    with connection() as db:
        return db.execute(
            "SELECT revision,parent_revision,created_at,manifest->>'name' AS source FROM project_versions WHERE project_id=%s AND revision<%s ORDER BY revision DESC LIMIT %s",
            (
                project_id,
                before_revision if before_revision is not None else 2147483647,
                limit,
            ),
        ).fetchall()


def link(db, pid, m):
    db.execute(
        "INSERT INTO assets VALUES(%s,%s) ON CONFLICT DO NOTHING",
        (m["sha256"], m["bytes"]),
    )
    return db.execute(
        "INSERT INTO project_assets VALUES(%s,%s,%s) ON CONFLICT DO NOTHING",
        (pid, m["sha256"], m["name"]),
    ).rowcount


def append(db, pid, manifest, expected, parent=None):
    obj = row(db, pid, write=True)
    active(obj)
    head = obj["head_revision"] or 0
    if expected != head:
        raise Fault("CONFLICT", current_revision=head)
    if parent is not None:
        snapshot(db, pid, parent)
    link(db, pid, manifest)
    db.execute(
        "INSERT INTO project_versions(project_id,revision,parent_revision,manifest) VALUES(%s,%s,%s,%s)",
        (pid, head + 1, parent or head or None, Jsonb(manifest)),
    )
    db.execute(
        "UPDATE projects SET head_revision=%s,lock_version=lock_version+1,updated_at=now() WHERE id=%s",
        (head + 1, pid),
    )
    return row(db, pid)


def restore_project_version(
    project_id: str, revision: int, expected_revision: int
) -> dict[str, object]:
    """Restore by appending, never rewriting prior revisions."""
    with connection() as db:
        return append(
            db,
            project_id,
            snapshot(db, project_id, revision)["manifest"],
            expected_revision,
            revision,
        )


def duplicate_project(
    source_project_id: str, source_revision: int, name: str
) -> dict[str, object]:
    """Create an independent draft sharing the source file."""
    with connection() as db:
        active(row(db, source_project_id, write=True))
        m = snapshot(db, source_project_id, source_revision)["manifest"]
        m["copied_from"] = [source_project_id, source_revision]
        return append(db, insert(db, name, ""), m, 0)


def publish_project_version(
    project_id: str, revision: int, expected_lock_version: int
) -> dict[str, object]:
    """Mark approved locally only when explicitly requested; no upload."""
    with connection() as db:
        active(row(db, project_id, expected_lock_version, True))
        snapshot(db, project_id, revision)
        db.execute(
            "INSERT INTO publications(project_id,revision) VALUES(%s,%s)",
            (project_id, revision),
        )
        db.execute(
            "UPDATE projects SET published_revision=%s,lock_version=lock_version+1,updated_at=now() WHERE id=%s",
            (revision, project_id),
        )
        return row(db, project_id)


def differences(a, b, path=""):
    if a == b:
        return
    if (
        isinstance(a, list)
        and isinstance(b, list)
        and all(isinstance(v, dict) and "id" in v for v in a + b)
    ):
        if [v["id"] for v in a] != [v["id"] for v in b]:
            yield {"path": path, "change": "order or membership"}
        a, b = ({v["id"]: v for v in items} for items in [a, b])
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(a.keys() | b.keys()):
            yield from differences(a.get(k), b.get(k), path + "/" + k)
    else:
        yield {"path": path, "before": str(a)[:120], "after": str(b)[:120]}


def compare_versions(
    project_id: str,
    from_revision: int,
    to_revision: int,
    cursor: int = 0,
    limit: int = 50,
) -> dict[str, object]:
    """Compare two revisions by stable layer ID."""
    if cursor < 0 or not 1 <= limit <= 100:
        raise ValueError("Invalid page")
    a, b = [
        open_project(project_id, v)["manifest"] for v in (from_revision, to_revision)
    ]
    changes = list(differences(a, b))
    return {
        "changes": changes[cursor : cursor + limit],
        "truncated": cursor + limit < len(changes),
    }


TOOLS = [
    create_project,
    get_project,
    list_projects,
    update_project,
    archive_project,
    restore_project,
    open_project,
    list_project_versions,
    restore_project_version,
    duplicate_project,
    publish_project_version,
    compare_versions,
]
