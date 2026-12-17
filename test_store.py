import json
import os
import sqlite3
import tempfile
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import store
from manage import transfer, upgrade


@unittest.skipUnless(os.getenv("VFX_TEST_DATABASE_URL"), "isolated PostgreSQL required")
class Storage(unittest.TestCase):
    def setUp(self):
        env = patch.dict(
            os.environ, VFX_DATABASE_URL=os.environ["VFX_TEST_DATABASE_URL"]
        )
        env.start()
        self.addCleanup(env.stop)
        upgrade()
        self.cfg = json.loads(Path(__file__).with_name("fireball.json").read_text())
        self.cfg["name"] = "fx_" + uuid.uuid4().hex

    def test_race(self):
        def save(_):
            try:
                return store.save(self.cfg, 0)["revision"]
            except ValueError:
                return 0

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sorted(pool.map(save, range(2))), [0, 1])

    def test_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "legacy.db"
            old = sqlite3.connect(src)
            with old:
                old.execute(
                    "CREATE TABLE vfx_effect_versions(name,revision,config,created_at)"
                )
                old.execute(
                    "INSERT INTO vfx_effect_versions VALUES(?,1,?,CURRENT_TIMESTAMP)",
                    (self.cfg["name"], json.dumps(self.cfg)),
                )
            old.close()
            self.assertFalse(transfer(src)["applied"])
            self.assertEqual(transfer(src, True)["new"], 1)
            self.assertEqual(transfer(src, True)["new"], 0)
