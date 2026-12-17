import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

import plugins


class Registry(unittest.TestCase):
    def test_permissions(self):
        cmd = plugins.sandbox("example", "sha256:test")
        for flag in [
            "--network=none",
            "--read-only",
            "--cap-drop=ALL",
            "--user=65534:65534",
            "--pull=never",
        ]:
            self.assertIn(flag, cmd)
        with self.assertRaises(ValueError):
            plugins.decode([])
        with self.assertRaises(ValueError):
            plugins.Plugin(
                plugin_id="../bad", plugin_version=1, artifact_sha256="0" * 64
            )

    def test_registry(self):
        rgba = np.full((30, 128, 128, 4), 255, np.uint8).tobytes()
        with (
            TemporaryDirectory() as d,
            patch.object(plugins, "ROOT", Path(d)),
            patch.object(plugins, "isolated", return_value=rgba),
        ):
            spec = plugins.stage(1)
            with self.assertRaises(FileNotFoundError):
                plugins.approved(spec)
            plugins.approve(spec)
            with self.assertRaises(FileExistsError):
                plugins.approve(spec)
            img = np.zeros((128, 128, 3), np.uint8)
            plugins.draw_plugin(spec)(img, (64, 64), 50, 0.3, 1, None)
            self.assertEqual(img[64, 64, 0], 255)
            (Path(d) / (spec.artifact_sha256 + ".rgba")).write_bytes(b"x" * len(rgba))
            with self.assertRaises(ValueError):
                plugins.approved(spec)

    @unittest.skipUnless(os.getenv("VFX_TEST_SANDBOX"), "Docker integration")
    def test_blender(self):
        with TemporaryDirectory() as d, patch.object(plugins, "ROOT", Path(d)):
            spec = plugins.stage(1)
            plugins.approve(spec)
            frames = plugins.approved(spec)
            self.assertTrue((frames[:, 0, 0, 3] == 0).all())
            self.assertTrue((frames[:, 64, 64, 3] > 230).all())
            self.assertFalse(np.array_equal(frames[0], frames[7]))
