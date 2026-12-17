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

    def test_depth_validation(self):
        from unittest.mock import Mock

        net = Mock()
        frame = np.zeros((16, 16, 3), np.uint8)
        for invalid in [np.zeros(4), np.full((3, 3), np.nan), np.zeros((2, 3, 4))]:
            net.forward.return_value = invalid
            with self.assertRaisesRegex(ValueError, "Invalid depth"):
                masks.depth(net, frame)
        net.forward.return_value = np.ones((8, 8), np.float32)
        self.assertFalse(masks.depth(net, frame).any())
        self.assertEqual(net.setInput.call_args.args[0].shape, (1, 3, 518, 518))

    def test_depth_model_hash(self):
        with TemporaryDirectory() as d, patch.object(masks, "ROOT", Path(d)):
            model = Path(d) / "models/depth-small.onnx"
            model.parent.mkdir()
            with self.assertRaisesRegex(ValueError, "DEPENDENCY_MISSING"):
                masks.model_path(masks.Holdout(mode="depth"))
            model.write_bytes(b"fixture")
            with self.assertRaisesRegex(ValueError, "Supply approved"):
                masks.model_path(masks.Holdout(mode="depth"))
            with self.assertRaisesRegex(ValueError, "ASSET_CHANGED"):
                masks.model_path(masks.Holdout(mode="depth", model_sha256="0" * 64))

    def test_scene_reset(self):
        matte = masks.Matte(
            masks.Holdout(mode="box", box=[0.1, 0.1, 0.8, 0.8], invert=True)
        )
        frame = np.zeros((20, 20, 3), np.uint8)
        zeros = np.zeros((20, 20), np.float32)
        with patch.object(masks, "object_mask", side_effect=[zeros + 1, zeros, zeros]):
            self.assertFalse(matte(frame).any())
            matte(frame)
            np.testing.assert_allclose(matte.last, 0.25)
            self.assertTrue(matte(frame + 255).all())
            self.assertFalse(matte.last.any())

    def test_full_occlusion(self):
        img = np.full((4, 4, 3), 200, np.uint8)
        original = np.zeros_like(img)
        alpha = np.zeros((4, 4, 1))
        alpha[:2] = 1
        masks.restore(img, original, alpha)
        self.assertFalse(img[:2].any())
        self.assertTrue((img[2:] == 200).all())
