import json
import unittest
from pathlib import Path

import cv2 as cv
import numpy as np

import graph
from timeline import validate_points
from vision import motion


class Studio(unittest.TestCase):
    def test_graph(self):
        config = json.loads(Path(__file__).with_name("fireball.json").read_text())
        data = graph.preset_to_graph(config)
        result = graph.validate_graph(graph.Graph.model_validate(data))
        self.assertEqual(result, graph.resolve(config).model_dump())
        data["nodes"][-1]["inputs"] = ["out"]
        with self.assertRaises(ValueError):
            graph.validate_graph(graph.Graph.model_validate(data))

    def test_motion(self):
        img = np.random.default_rng(5).integers(0, 256, (300, 300), np.uint8)
        shifted = cv.warpAffine(img, np.float32([[1, 0, 5], [0, 1, 2]]), (300, 300))
        np.testing.assert_allclose(motion(img, shifted)[:, 2], [5, 2], atol=0.5)

    def test_paths(self):
        for pts in [[], [[0, 0, 1], [0, 0, 1]], [[0, 1, 2]], [[0, float("nan"), 0.5]]]:
            with self.assertRaises(ValueError):
                validate_points(pts)
