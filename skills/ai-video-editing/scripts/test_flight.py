"""Regression checks using only the bundled cues and generated media."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import campus_look
import flight_grid

ROOT = Path(__file__).resolve().parents[1]
FF = shutil.which(os.environ.get("FF", "ffmpeg"))


class FlightTests(unittest.TestCase):
    def test_first_color_frame(self):
        spec = json.loads((ROOT / "assets/flight-example.json").read_text(encoding="utf-8"))
        rows = list(flight_grid.grid(spec))
        reveal, = [r for r in rows if r[-1] == "reveal"]
        self.assertEqual(reveal[1:7], [120, 121, "", "5.000000", 240000, 0])

    def test_lut_identity_and_order(self):
        for look in campus_look.LOOKS:
            rows = list(campus_look.cube(look, 3, 0))[2:]
            self.assertEqual(len(rows), 27)
            self.assertEqual([float(x) for x in rows[1].split()], [0.5, 0.0, 0.0])

    @unittest.skipUnless(FF and importlib.util.find_spec("numpy"), "Requires FFmpeg and NumPy")
    def test_grading_preserves_fractional_timing_and_audio(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get("AI_VIDEO_TEST_TEMP")) as folder:
            def encode(*args):
                subprocess.run([FF, "-nostdin", "-loglevel", "error", "-n", *args],
                               cwd=folder, check=True)

            def compare(*args):
                return subprocess.run([sys.executable, str(ROOT / "scripts/check_look.py"),
                                       "a.mp4", *args, "--fps", "30000/1001"],
                                      cwd=folder, text=True, capture_output=True)

            encode("-f", "lavfi", "-i", "testsrc2=s=160x90:r=30000/1001:d=0.3",
                   "-f", "lavfi", "-i", "sine=sample_rate=48000:d=0.3",
                   "-vf", "setparams=range=limited:color_primaries=bt709:color_trc=bt709:colorspace=bt709",
                   "-c:v", "libx264", "-c:a", "aac", "a.mp4")
            versions = []
            for look in campus_look.LOOKS:
                (Path(folder) / (look + ".cube")).write_text(
                    "".join(campus_look.cube(look, 17, 1.0)), encoding="ascii")
                versions.append(look + ".mp4")
                encode("-i", "a.mp4", "-vf", campus_look.ff_filter(look),
                       "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "copy", versions[-1])
            passed = compare(*versions)
            self.assertEqual(passed.returncode, 0, passed.stderr)
            report = json.loads(passed.stdout)
            self.assertEqual(report["frames"], 9)
            self.assertGreater(report["audio_packets"], 0)
            encode("-i", versions[0], "-c:v", "copy", "-af", "volume=0", "-c:a", "aac", "muted.mp4")
            changed = compare("muted.mp4")
            self.assertNotEqual(changed.returncode, 0)
            self.assertIn("audio timing or packet content changed", changed.stderr)
