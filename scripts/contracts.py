"""Print schemas or compare their canonical digest with the committed fingerprint."""

import hashlib
import json
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))


def schemas():
    from graph import Graph
    from plugins import Plugin
    from schema import Preset
    from src.vfx_agent.domain.contracts import (
        EditManifest,
        Interval,
        ProjectTimeline,
        RenderOutput,
        RenderRequest,
        Sample,
    )
    from src.vfx_agent.domain.runtime import Error, Settings
    from timeline import Clip, Mix

    types = (
        RenderRequest,
        RenderOutput,
        ProjectTimeline,
        EditManifest,
        Preset,
        Graph,
        Interval,
        Sample,
        Clip,
        Mix,
        Plugin,
        Error,
        Settings,
    )
    return (
        json.dumps(
            {cls.__name__: cls.model_json_schema() for cls in types},
            sort_keys=True,
            indent=2,
        )
        + "\n"
    )


if __name__ == "__main__":
    data = schemas()
    digest = hashlib.sha256(data.encode()).hexdigest() + "\n"
    path = root / "contracts.sha256"
    if sys.argv[1:] == ["--update"]:
        path.write_text(digest)
    elif sys.argv[1:] == ["--check"]:
        if path.read_text() != digest:
            sys.exit(
                "Contract drift. Review scripts/contracts.py output and use --update after review."
            )
    else:
        sys.stdout.write(data)
