"""Real FFmpeg regression tests with synthetic stereo cue, no user files."""

import subprocess
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

import numpy as np

import engine as e
import timeline as tl


class Media(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        for name, where in [("ROOT", root), ("OUT", root / "output")]:
            override = patch.object(e, name, where)
            override.start()
            self.addCleanup(override.stop)
        src = root / "input"
        src.mkdir()
        e.OUT.mkdir()
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "testsrc2=size=320x240:rate=30000/1001:duration=2",
                "-f",
                "lavfi",
                "-i",
                "anullsrc=r=48000:cl=stereo:d=2",
                "-c:v",
                "libx264",
                "-c:a",
                "aac",
                str(src / "src.mp4"),
            ],
            check=True,
        )
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=600:sample_rate=48000:duration=0.25",
                str(src / "tone.wav"),
            ],
            check=True,
        )
        mix = tl.Mix(
            sounds=[tl.Sound(name="tone.wav", start=1.5, duration=0.25, fade=0)]
        )
        self.m = {
            **tl.asset("src.mp4"),
            "layers": [],
            "duration": 2,
            "audio_source": True,
            "audio": mix.model_dump(),
            "renderer": "studio-1",
            "sound_hashes": tl.sound_hashes(mix, 2),
        }

    def test_sync_and_cache(self):
        result = tl.export(self.m, True, "libx264")
        audio = subprocess.check_output(
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                str(e.OUT / result["file"]),
                "-vn",
                "-ac",
                "1",
                "-ar",
                "48000",
                "-f",
                "f32le",
                "-",
            ]
        )
        first = np.flatnonzero(np.abs(np.frombuffer(audio, np.float32)) > 0.01)[0]
        self.assertAlmostEqual(first / 48000, 1.5, delta=1 / 30)
        self.m["audio"]["sounds"][0]["gain_db"] = -6
        changed = tl.export(self.m, True, "libx264")
        self.assertTrue(changed["visual_cache_hit"])
        self.assertFalse(changed["audio_cache_hit"])
        again = tl.export(self.m, True, "libx264")
        self.assertTrue(again["mux_cache_hit"] and again["audio_cache_hit"])
        self.assertNotEqual(changed["file"], again["file"])
        self.assertEqual(changed["sha256"], again["sha256"])
        self.assertEqual(tl.asset("src.mp4")["sha256"], self.m["sha256"])

    def test_trim(self):
        result = tl.export(self.m, True, "libx264", 0.2, 0.8)
        self.assertAlmostEqual(result["seconds"], 0.6, delta=0.04)
        with e.frames("src.mp4", 480, 15) as (_, __, images):
            full = list(images)
        with e.frames("src.mp4", 480, 15, (0.2, 0.8)) as (_, __, images):
            np.testing.assert_array_equal(list(images), full[3:12])

    def test_auto(self):
        with (
            patch.object(tl, "probe_nvenc", return_value=True),
            patch.object(
                tl, "visuals", side_effect=[BrokenPipeError(), (Path("cpu"), False)]
            ) as render,
            patch.object(
                tl, "assemble", return_value=(e.source("src.mp4"), {"seconds": 2})
            ),
        ):
            result = tl.export(self.m, True, "auto", job_id=uuid.uuid4())
            self.assertTrue(result["fallback"])
            self.assertEqual(
                [v.args[2] for v in render.call_args_list], ["h264_nvenc", "libx264"]
            )
        with (
            patch.object(tl, "visuals", side_effect=BrokenPipeError()),
            self.assertRaises(BrokenPipeError),
        ):
            tl.export(self.m, True, "h264_nvenc")

    def test_changed_source(self):
        e.source("src.mp4").write_bytes(b"source replaced")
        with (
            self.assertRaisesRegex(ValueError, "ASSET_CHANGED"),
            patch.object(tl, "visuals") as draw,
        ):
            tl.export(self.m, True, "libx264")
        draw.assert_not_called()

    def test_changed_sound(self):
        tl.audio_path("tone.wav").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "ASSET_CHANGED"):
            tl.sound_inputs(self.m)

    def test_corrupt_audio_cache(self):
        first = tl.export(self.m, True, "libx264")
        next(e.OUT.glob("cache-*.m4a")).write_bytes(b"broken")
        second = tl.export(self.m, True, "libx264")
        self.assertFalse(second["audio_cache_hit"])
        self.assertTrue(second["visual_cache_hit"])
        self.assertEqual(first["sha256"], second["sha256"])

    def test_invalid_ranges(self):
        for start, end in [(-1, 1), (1, 1), (2, 1), (0, 3), (0, float("nan"))]:
            with (
                self.subTest(start=start, end=end),
                self.assertRaisesRegex(ValueError, "Invalid range"),
            ):
                tl.export(self.m, True, "libx264", start, end)

    def test_path_boundary(self):
        folder = e.ROOT / "input"
        (folder / "alias.wav").symlink_to(folder / "tone.wav")
        (folder / "alias.mp4").symlink_to(folder / "src.mp4")
        for name in ("alias.wav", "../tone.wav", "src.mp4", str(folder / "tone.wav")):
            with self.subTest(name=name), self.assertRaises(ValueError):
                tl.audio_path(name)
        with self.assertRaises(FileNotFoundError):
            e.source("alias.mp4")

    def test_low_disk(self):
        with patch("engine.shutil.disk_usage") as usage:
            usage.return_value.free = 0
            with self.assertRaisesRegex(ValueError, "RESOURCE_LIMIT"):
                tl.export(self.m, True, "libx264")
        self.assertFalse(list(e.OUT.glob("*.mp4")))
