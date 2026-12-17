import json
import unittest
from pathlib import Path

import numpy as np

from composite import compose
from schema import resolve


class Recipes(unittest.TestCase):
    def setUp(self):
        self.cfg = json.loads(Path(__file__).with_name("fireball.json").read_text())

    def test_invalid(self):
        for override in [
            {"components.core.color": "red"},
            {"components.bad.opacity": 0},
            {"components.bolt.delay": 1},
            {"seed": -3},
            {"components.core.type": "magic"},
            {"anchor.side": "invalid"},
            {"duration": float("nan")},
        ]:
            with self.assertRaises(ValueError):
                resolve(self.cfg, override)
        self.cfg["components"][0]["id"] = "bolt"
        with self.assertRaises(ValueError):
            resolve(self.cfg)

    def test_layers(self):
        def paint(recipe):
            image = np.zeros((300, 300, 3), np.uint8)
            compose(recipe)(image, (150, 150), 120, 0.6, 0.4, None)
            return image

        for layer in self.cfg["components"]:
            cfg = resolve({**self.cfg, "components": [layer]})
            frame = paint(cfg)
            self.assertGreater(frame.max(), 0)
            np.testing.assert_array_equal(frame, paint(cfg))


if __name__ == "__main__":
    unittest.main()
