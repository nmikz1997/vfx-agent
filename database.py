import os
from contextlib import contextmanager
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

ROOT = Path(__file__).resolve().parent


def url():
    value = os.getenv("VFX_DATABASE_URL")
    if value:
        if not value.startswith(("postgresql://", "postgres://")):
            raise ValueError("Expected PostgreSQL URL")
        return value
    p = ROOT / ".env.vfx"
    if not p.is_file() or p.is_symlink():
        raise RuntimeError("Run bash install.sh or set VFX_DATABASE_URL")
    secret = p.read_text().strip().removeprefix("VFX_PASSWORD=")
    if len(secret) != 48 or not secret.isalnum():
        raise RuntimeError("Invalid local DB settings")
    return f"postgresql://vfx:{secret}@127.0.0.1:55432/vfx"


@contextmanager
def connection():
    try:
        with psycopg.connect(url(), connect_timeout=5, row_factory=dict_row) as db:
            yield db
    except psycopg.OperationalError:
        raise RuntimeError("DB_UNAVAILABLE: check PostgreSQL service") from None


def check():
    with connection() as db:
        try:
            if db.execute("SELECT version_num FROM alembic_version").fetchall() != [
                {"version_num": "0004"}
            ]:
                raise RuntimeError("Unexpected database schema")
        except psycopg.errors.UndefinedTable:
            raise RuntimeError("Run python manage.py upgrade") from None
