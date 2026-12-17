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

    def test_particle_seek(self):
        from particles import emitter

        def frame(draw, t):
            canvas = np.zeros((180, 240, 3), np.uint8)
            draw(canvas, (120, 100), 60, t, 2, "amber")
            return canvas

        draw = emitter(10)
        ref = frame(draw, 1.2)
        self.assertTrue(ref.any())
        frame(draw, 2.7)
        np.testing.assert_array_equal(frame(draw, 1.2), ref)
        np.testing.assert_array_equal(frame(emitter(10), 1.2), ref)
        self.assertFalse(np.array_equal(frame(emitter(11), 1.2), ref))

    def test_graph_pixel_parity(self):
        from composite import compose

        cfg = json.loads(Path(__file__).with_name("fireball.json").read_text())
        g = graph.Graph.model_validate(graph.preset_to_graph(cfg))
        for t in [0.1, 0.5, 0.63, 0.85]:
            a = np.full((120, 160, 3), 25, np.uint8)
            b = a.copy()
            compose(graph.resolve(cfg))(a, (80, 60), 60, t, 1 - t, "amber")
            compose(graph.resolve(graph.compile_graph(g)))(
                b, (80, 60), 60, t, 1 - t, "amber"
            )
            np.testing.assert_array_equal(a, b)
