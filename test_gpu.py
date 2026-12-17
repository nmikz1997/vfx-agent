import json
import os
import unittest
from unittest.mock import patch

import numpy as np

from composite import compose
from schema import resolve


@unittest.skipUnless(os.getenv("VFX_TEST_EGL"), "optional EGL")
class GPU(unittest.TestCase):
    def test_parity(self):
        from gpu_blend import blend

        rng = np.random.default_rng(5)
        for mode in ["normal", "screen", "add"]:
            for opacity in [0, 0.5, 1]:
                dst = rng.integers(0, 256, (75, 95, 3), dtype=np.uint8)
                rgba = rng.random((75, 95, 4), dtype=np.float32)
                rgba[:, :, :3] *= 255
                rgb = rgba[:, :, :3]
                if mode == "normal":
                    rgb = rgb - dst
                elif mode == "screen":
                    rgb = rgb * (1 - dst / 255.0)
                expected = np.clip(dst + rgb * rgba[:, :, 3:] * opacity, 0, 255)
                blend(dst, rgba, opacity, mode)
                self.assertLessEqual(np.abs(dst - expected).max(), 1)

    def test_glow(self):
        with open("fireball.json") as f:
            cfg = json.load(f)
        for color in ["#0000ff", "#ff0000", "#00ff00"]:
            for part in cfg["components"]:
                part.setdefault("params", {})["color"] = color
            draw = compose(resolve(cfg))
            frames = []
            for backend in ["cpu", "egl"]:
                img = np.full((120, 300, 3), 50, np.uint8)
                with patch.dict(os.environ, VFX_BLEND=backend):
                    draw(img, (10, 70), 60, 0.5, 1, "amber")
                frames.append(img)
            delta = np.abs(frames[0].astype(float) - frames[1])
            self.assertLessEqual(np.percentile(delta[frames[0] != 50], 95), 3)
