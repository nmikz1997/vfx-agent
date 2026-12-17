import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import cv2 as cv
import numpy as np
from pydantic import ValidationError

import cache_control
import engine
import masks
from src.vfx_agent.domain.contracts import (
    Interval,
    Sample,
    micros,
    samples,
    timeline_view,
)


class Contracts(unittest.TestCase):
    def test_time(self):
        self.assertEqual(micros(0.0000005), 1)
        with self.assertRaises(ValueError):
            micros(-0.2)
        with self.assertRaises(ValueError):
            Interval(start_us=2, end_us=2)
        m = {
            "duration": 4,
            "sha256": "a",
            "layers": [{"id": "fx", "clip": {"z": 0, "start": 0, "end": 1}}],
            "audio": {},
        }
        self.assertEqual(timeline_view(m, "x", 1)["layers"][1]["end_us"], 1000000)
        with self.assertRaises(ValueError):
            timeline_view({**m, "schema_version": "2.0"}, "x", 1)

    def test_gap(self):
        with self.assertRaises(ValidationError):
            Sample(t_us=1, state="lost", x=1, y=0)
        self.assertEqual(samples([[0, 0.5, 0.5], [1, 0.4, 0.5]], 15)[1].state, "lost")
        with self.assertRaises(ValueError):
            samples([[0, 0.1, 0.2], [0, 0.1, 0.2]], 15)

    def test_box(self):
        img = np.zeros((100, 100, 3), np.uint8)
        cv.circle(img, (50, 50), 25, (0, 120, 255), -1)
        mask = masks.Matte(masks.Holdout(mode="box", box=[0.2, 0.2, 0.6, 0.6]))(img)
        actual = mask[:, :, 0] > 0.5
        expected = img[:, :, 2] > 0
        self.assertGreater((actual & expected).sum() / (actual | expected).sum(), 0.98)
        with self.assertRaises(ValueError):
            masks.rectangle([0, 0, 1, 1], 100, 100)

    def test_prune(self):
        with TemporaryDirectory() as tmp, patch.object(engine, "OUT", Path(tmp)):
            p = Path(tmp) / ("cache-" + "a" * 64 + ".mp4")
            p.write_bytes(b"cache")
            edit = Path(tmp) / "edit.mp4"
            edit.write_bytes(b"output")
            self.assertEqual(cache_control.prune_cache(0)["selected"], 1)
            self.assertTrue(p.exists())
            with cache_control.lease(), self.assertRaises(BlockingIOError):
                cache_control.prune_cache(0, True)
            cache_control.prune_cache(0, True)
            self.assertFalse(p.exists())
            self.assertTrue(edit.is_file())

    def test_limits_and_error(self):
        from src.vfx_agent.domain.runtime import Fault, Settings

        with patch.dict("os.environ", VFX_MAX_BYTES="3000"):
            self.assertEqual(Settings.load().max_bytes, 3000)
            with self.assertRaises(Fault) as err:
                Settings.load(max_bytes=2000).validate_source(2001, 2000, 1.0)
            self.assertEqual(err.exception.error.code, "RESOURCE_LIMIT")
            self.assertNotIn("VFX_MAX_BYTES", str(err.exception))

    def test_enroll(self):
        import model_registry as registry

        with (
            TemporaryDirectory() as d,
            patch.object(registry, "ROOT", Path(d) / "models"),
        ):
            source = Path(d) / "test"
            source.write_bytes(b"weights")
            with self.assertRaises(ValueError):
                registry.enroll("depth", source, "bad")
            self.assertFalse(registry.list_models())
            registry.enroll("depth", source, registry.digest(source))
            with registry.locked("depth"), self.assertRaises(BlockingIOError):
                registry.remove("depth", True)
            registry.remove("depth", False)
            self.assertTrue(registry.list_models())
            registry.remove("depth", True)
            self.assertFalse(registry.list_models())

    def test_render_contracts(self):
        from src.vfx_agent.domain.contracts import (
            EditManifest,
            LayerRef,
            RenderOutput,
            RenderRequest,
        )

        request = RenderRequest(
            start_us=0,
            end_us=100000,
            project_id="id",
            revision=1,
            profile="preview",
            encoder="auto",
            manifest_hash="a" * 64,
        )
        self.assertEqual(
            request, RenderRequest.model_validate_json(request.model_dump_json())
        )
        with self.assertRaises(ValidationError):
            RenderRequest.model_validate(
                {**request.model_dump(), "schema_version": "2"}
            )
        with self.assertRaises(ValidationError):
            LayerRef(
                id="x",
                kind="audio",
                video_ref="clip",
                z_index=0,
                start_us=0,
                end_us=1,
                source_in_us=0,
            )
        with self.assertRaises(ValidationError):
            RenderOutput(
                asset_id="x",
                checksum="a" * 64,
                duration_us=1000,
                frame_count=0,
                actual_backend="libx264",
            )
        with self.assertRaises(ValidationError):
            EditManifest.model_validate({"name": "../x", "duration": float("nan")})
