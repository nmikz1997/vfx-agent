"""Failure paths for local render workers. Never use a real process or user media."""

import signal
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import MagicMock, patch

import psycopg

import database
import engine
import jobs


class Worker(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.job = uuid.uuid4()
        self.stage = self.folder / f".deliver-{self.job.hex}.mp4"
        self.final = self.folder / f"edit-{self.job.hex}.mp4"
        self.enterContext(patch.object(engine, "OUT", self.folder))
        manager = self.enterContext(patch.object(jobs, "connection"))
        self.db = manager.return_value.__enter__.return_value
        self.row = self.db.execute.return_value.fetchone
        self.row.return_value = {"profile": "preview", "cancel_requested": False}

    def data(self):
        self.stage.write_bytes(b"video")
        return {
            "file": self.stage.name,
            "sha256": jobs.tl.digest(self.stage),
            "frame_count": 15,
            "duration_us": 1000000,
            "visual_encoder": "libx264",
        }

    def test_expired_worker(self):
        self.row.return_value = None
        self.assertEqual(jobs.finish(self.job, "succeeded", self.data()), "expired")
        self.assertFalse(self.stage.exists() or self.final.exists())

    def test_late_cancel(self):
        self.row.return_value["cancel_requested"] = True
        self.assertEqual(jobs.finish(self.job, "succeeded", self.data()), "cancelled")
        self.assertFalse(self.stage.exists() or self.final.exists())

    def test_changed_bytes(self):
        data = self.data()
        self.stage.write_bytes(b"changed")
        self.assertEqual(jobs.finish(self.job, "succeeded", data), "failed")
        self.assertFalse(self.stage.exists() or self.final.exists())

    def test_register_error(self):
        with (
            patch.object(
                jobs, "register_output", side_effect=RuntimeError("registration failed")
            ),
            self.assertRaises(RuntimeError),
        ):
            jobs.finish(self.job, "succeeded", self.data())
        self.assertFalse(self.stage.exists() or self.final.exists())

    def test_existing_file_preserved(self):
        self.final.write_bytes(b"keep")
        with self.assertRaises(FileExistsError):
            jobs.finish(self.job, "succeeded", self.data())
        self.assertEqual(self.final.read_bytes(), b"keep")
        self.assertFalse(self.stage.exists())

    def test_publish(self):
        result = self.data()
        self.assertEqual(jobs.finish(self.job, "succeeded", result), "succeeded")
        self.assertEqual(self.final.read_bytes(), b"video")
        self.assertEqual(result["outputs"][0]["checksum"], result["sha256"])
        self.assertFalse(self.stage.exists())

    def test_cancel_and_timeout(self):
        for live, expected in [(None, "cancelled"), ({"id": self.job}, "failed")]:
            with self.subTest(expected=expected):
                self.row.return_value = live
                child = MagicMock(pid=435)
                child.poll.return_value = None
                partial = self.folder / f".mux-{self.job.hex}.mp4"
                partial.write_bytes(b"partial")
                with (
                    patch.object(jobs.subprocess, "Popen", return_value=child),
                    patch.object(jobs.os, "killpg") as kill,
                    patch.object(jobs.time, "monotonic", side_effect=[0, 999999]),
                ):
                    status, detail = jobs.supervise(self.job)
                self.assertEqual(status, expected)
                if live:
                    self.assertEqual(detail["code"], "RESOURCE_LIMIT")
                kill.assert_called_once_with(child.pid, signal.SIGKILL)
                child.wait.assert_called_once()
                self.assertFalse(partial.exists())

    def test_connection_redaction(self):
        secret = "postgresql://admin:fixture_secret@localhost/db"
        with (
            patch.object(database, "url", return_value=secret),
            patch.object(
                database.psycopg,
                "connect",
                side_effect=psycopg.OperationalError(secret),
            ),
            self.assertRaisesRegex(RuntimeError, "DB_UNAVAILABLE") as error,
        ):
            database.check()
        self.assertNotIn("fixture_secret", str(error.exception))

    def test_stale_manifest(self):
        self.row.return_value = {
            "project_id": str(uuid.uuid4()),
            "revision": 1,
            "request": {"manifest_hash": "stale"},
        }
        with (
            patch.object(jobs.pj, "snapshot", return_value={"manifest": {}}),
            patch.object(jobs.tl, "export") as render,
            self.assertRaisesRegex(ValueError, "Manifest changed"),
        ):
            jobs.execute(self.job)
        render.assert_not_called()

    def test_local_credentials(self):
        import os

        with (
            patch.object(database, "ROOT", self.folder),
            patch.dict(os.environ, VFX_DATABASE_URL=""),
        ):
            with self.assertRaises(RuntimeError):
                database.url()
            config = self.folder / ".env.vfx"
            config.write_text("VFX_PASSWORD=short")
            with self.assertRaises(RuntimeError):
                database.url()
            config.write_text("VFX_PASSWORD=" + "a" * 48)
            self.assertTrue(database.url().endswith("@127.0.0.1:55432/vfx"))
            with (
                patch.dict(os.environ, VFX_DATABASE_URL="sqlite:///bad"),
                self.assertRaises(ValueError),
            ):
                database.url()
            with patch.dict(os.environ, VFX_DATABASE_URL="postgresql://localhost/test"):
                self.assertEqual(database.url(), "postgresql://localhost/test")

    def test_schema_check(self):
        with patch.object(database, "connection") as connection:
            records = connection.return_value.__enter__.return_value.execute.return_value.fetchall
            records.return_value = [{"version_num": "0001"}]
            with self.assertRaisesRegex(RuntimeError, "Unexpected database schema"):
                database.check()
            records.side_effect = psycopg.errors.UndefinedTable()
            with self.assertRaisesRegex(RuntimeError, "upgrade"):
                database.check()
