import unittest
from graphlib import CycleError
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.guard import violations
from scripts.roadmap import check


class Quality(unittest.TestCase):
    def test_relative(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp) / "domain"
            folder.mkdir()
            p = folder / "fixture.py"
            for code in [
                "from ..engine import render",
                "import src.vfx_agent.infrastructure.db",
                "from src.vfx_agent import adapters",
            ]:
                p.write_text(code)
                self.assertTrue(list(violations(p)))

    def test_cycle(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            ids = [f"F{i:02}" for i in range(40)]
            tasks = "\n".join(f"- [ ] **{k} — task**" for k in ids)
            chain = " -> ".join([ids[-1], *ids])
            (folder / "README.md").write_text(tasks + "\n```text\n" + chain + "\n```")
            with self.assertRaises(CycleError):
                check(folder)
