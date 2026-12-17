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

    def test_upgrade_existing_schema(self):
        import psycopg
        from alembic import command
        from alembic.config import Config
        from sqlalchemy.engine import make_url

        from database import connection

        schema = "test_" + uuid.uuid4().hex
        url = os.environ["VFX_TEST_DATABASE_URL"]
        with connection() as db:
            db.execute(
                psycopg.sql.SQL("CREATE SCHEMA {}").format(
                    psycopg.sql.Identifier(schema)
                )
            )
        try:
            config = Config()
            config.set_main_option(
                "script_location", str(Path(__file__).parent / "migrations")
            )
            isolated = (
                make_url(url)
                .update_query_dict({"options": "-csearch_path=" + schema})
                .render_as_string(hide_password=False)
            )
            with patch.dict(os.environ, VFX_DATABASE_URL=isolated):
                command.upgrade(config, "0001")
                store.save(self.cfg, 0)
                upgrade()
                self.assertEqual(store.get(self.cfg["name"])["revision"], 1)
                self.assertEqual(store.save(self.cfg, 1)["revision"], 2)
        finally:
            with connection() as db:
                db.execute(
                    psycopg.sql.SQL("DROP SCHEMA {} CASCADE").format(
                        psycopg.sql.Identifier(schema)
                    )
                )

    def project(self):
        import projects as pj
        from database import connection

        pid = str(pj.create_project(self.cfg["name"])["id"])
        manifest = {
            "name": "sample.mp4",
            "sha256": uuid.uuid4().hex * 2,
            "bytes": 111,
            "duration": 2,
        }
        with connection() as db:
            pj.append(db, pid, manifest, 0)
        return pid

    def test_revision_race(self):
        import projects as pj
        from src.vfx_agent.domain.runtime import Fault

        pid = self.project()

        def restore(_):
            try:
                return pj.restore_project_version(pid, 1, 1)["head_revision"]
            except Fault as err:
                self.assertEqual(err.error.code, "CONFLICT")
                self.assertEqual(err.error.details["current_revision"], 2)
                return 0

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sorted(pool.map(restore, range(2))), [0, 2])
        self.assertEqual(pj.compare_versions(pid, 1, 2)["changes"], [])

    def test_metadata_and_archive(self):
        import projects as pj

        pid = self.project()
        lock = pj.get_project(pid)["lock_version"]
        changed = pj.update_project(pid, {"name": "Renamed"}, lock)
        self.assertEqual(changed["head_revision"], 1)
        with self.assertRaisesRegex(ValueError, "CONFLICT"):
            pj.archive_project(pid, lock)
        archived = pj.archive_project(pid, changed["lock_version"])
        with self.assertRaisesRegex(ValueError, "ARCHIVED"):
            pj.restore_project_version(pid, 1, 1)
        self.assertEqual(
            pj.restore_project(pid, archived["lock_version"])["head_revision"], 1
        )

    def test_duplicate_isolation(self):
        import projects as pj

        pid = self.project()
        other = str(pj.duplicate_project(pid, 1, "copy")["id"])
        pj.restore_project_version(pid, 1, 1)
        with self.assertRaisesRegex(ValueError, "NOT_FOUND"):
            pj.restore_project_version(other, 2, 1)
        self.assertIsNone(pj.get_project(other)["published_revision"])
        self.assertEqual(pj.get_project(other)["head_revision"], 1)
        self.assertEqual(pj.get_project(other)["assets"], pj.get_project(pid)["assets"])

    def test_cursor_and_duplicate_names(self):
        import projects as pj

        name = self.cfg["name"]
        ids = {self.project(), self.project()}
        first = pj.list_projects(name, limit=1)
        second = pj.list_projects(name, limit=1, cursor=first["cursor"])
        self.assertEqual({str(x["items"][0]["id"]) for x in (first, second)}, ids)
        self.assertFalse(second["cursor"])
        with self.assertRaisesRegex(ValueError, "Invalid cursor"):
            pj.list_projects("different", cursor=first["cursor"])

    def test_expired_lease(self):
        import jobs
        import projects as pj
        from database import connection

        pid = self.project()
        job = jobs.enqueue_render(pid, 1)["job_id"]
        self.assertEqual(str(jobs.claim()["id"]), job)
        with connection() as db:
            db.execute(
                "UPDATE render_jobs SET heartbeat=now()-interval '2 minutes' WHERE id=%s",
                (job,),
            )
        self.assertIsNone(jobs.claim())
        with connection() as db:
            row = db.execute(
                "SELECT status,result FROM render_jobs WHERE id=%s", (job,)
            ).fetchone()
        self.assertEqual(row["status"], "failed")
        self.assertEqual(row["result"]["code"], "LEASE_EXPIRED")
        self.assertEqual(pj.get_project(pid)["head_revision"], 1)
        with self.assertRaises(ValueError):
            jobs.cancel_render(job)
