"""Check Git-indexed paths and static layer boundaries without app dependencies."""

import ast
import subprocess
import sys
from pathlib import Path

BLOCKED_IMPORTS = {
    "schema": {"engine", "server", "store", "composite", "effects", "cv2", "psycopg"},
    "store": {"engine", "server", "composite", "effects", "cv2"},
    "engine": {"store", "server", "psycopg", "sqlite3", "mcp"},
    "composite": {"store", "server", "engine", "psycopg", "sqlite3", "mcp"},
    "effects": {"store", "server", "engine", "psycopg", "sqlite3", "mcp"},
}
PRIVATE_DIRS = {"data", "models", "input", "output", ".venv", "__pycache__"}
PRIVATE_SUFFIXES = {
    ".mp4",
    ".mov",
    ".mkv",
    ".webm",
    ".wav",
    ".task",
    ".onnx",
    ".pt",
    ".npz",
    ".sqlite3",
    ".sqlite",
    ".db",
    ".pem",
    ".key",
}


def violations(path: Path):
    name = path.name.lower()
    if (
        set(path.parts) & PRIVATE_DIRS
        or path.suffix.lower() in PRIVATE_SUFFIXES
        or (name.startswith(".env") and name != ".env.example")
    ):
        yield f"{path}: do not commit private assets, credentials or runtime data"
        return
    if path.suffix != ".py" or not path.is_file() or path.is_symlink():
        return
    banned = BLOCKED_IMPORTS.get(path.stem, set())
    if "domain" in path.parts:
        banned = banned | {
            "infrastructure",
            "engine",
            "application",
            "adapters",
            "plugins",
            "server",
            "database",
            "store",
            "psycopg",
            "mcp",
            "cv2",
        }
    if path.name != "manage.py" and not path.name.startswith("test_"):
        banned = banned | {"sqlite3"}
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [node.module] if node.module else []
            if not node.module or node.module.endswith("vfx_agent"):
                names.extend(a.name for a in node.names)
        else:
            continue
        for module in names:
            if set(module.split(".")) & banned:
                yield f"{path}:{node.lineno}: {path.stem} must not import {module}"


def main():
    paths = subprocess.check_output(["git", "ls-files", "-z"]).decode().split("\0")
    errors = [issue for path in paths if path for issue in violations(Path(path))]
    for error in errors:
        sys.stderr.write(error + "\n")
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
