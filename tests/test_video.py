"""Integration tests: real ffmpeg fixture, no mocks.

Fixture: 2 s of silence + a loud 1 s beep starting at t=1000 ms
(plus a 640x360 video stream so frame extraction works).
Skipped cleanly when ffmpeg is absent.
"""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from video_watch import watch  # noqa: E402
from video_watch import audio_forensics as af  # noqa: E402
from video_watch import scout  # noqa: E402

FFMPEG = shutil.which("ffmpeg")


def make_fixture(path: Path) -> None:
    # Silence then a 1 kHz beep from 1.0s to 2.0s; video colour bar stream.
    cmd = [
        FFMPEG, "-v", "error", "-f", "lavfi",
        "-i", "sine=frequency=1000:duration=1:sample_rate=16000",
        "-f", "lavfi", "-i", "color=c=black:s=640x360:d=2:r=30",
        "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono",
        "-filter_complex",
        "[2:a]atrim=0:1[a0];[0:a]atrim=0:1[a1];[a0][a1]concat=n=2:v=0:a=1[aout]",
        "-map", "1:v", "-map", "[aout]", "-c:a", "pcm_s16le", "-t", "2",
        "-y", str(path),
    ]
    subprocess.run(cmd, capture_output=True, timeout=60, check=True)


@unittest.skipUnless(FFMPEG, "ffmpeg not available")
class VideoIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.fixture = Path(cls._tmp.name) / "fixture.mp4"
        make_fixture(cls.fixture)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_transient_onsets_ms_near_one_second(self):
        onsets = af.transient_onsets_ms(self.fixture)
        self.assertTrue(onsets, "expected at least one onset")
        self.assertTrue(any(900 <= ms <= 1100 for ms in onsets),
                        f"no onset near 1000 ms, got {onsets}")

    def test_spectrogram_png_is_valid_image(self):
        out = Path(self._tmp.name) / "spec.png"
        result = af.spectrogram_png(self.fixture, out, size="640x360")
        self.assertEqual(result, out)
        self.assertGreater(out.stat().st_size, 0)
        self.assertEqual(out.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")

    def test_extract_frame_and_crop(self):
        out = Path(self._tmp.name) / "frame.png"
        result = watch.extract_frame(self.fixture, out, at_ms=1500, fps=30.0)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["frame"], 45)
        self.assertGreater(out.stat().st_size, 0)

        cropped = Path(self._tmp.name) / "crop.png"
        result = watch.extract_frame(self.fixture, cropped, at_ms=1500, crop="320x240+160+60")
        self.assertEqual(result["crop"], "320x240+160+60")
        self.assertGreater(cropped.stat().st_size, 0)

        zoomed = Path(self._tmp.name) / "zoom.png"
        result = watch.extract_frame(self.fixture, zoomed, at_ms=1500, zoom=2)
        self.assertEqual(result["zoom"], 2)
        self.assertGreater(zoomed.stat().st_size, 0)

    def test_cli_json_output(self):
        out = Path(self._tmp.name) / "cli.png"
        proc = subprocess.run(
            [sys.executable, "-m", "video_watch.watch", str(self.fixture),
             "--at", "1500", "--out", str(out)],
            capture_output=True, text=True, timeout=60,
            cwd=str(Path(__file__).resolve().parents[1]),
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(json.loads(proc.stdout)["status"], "ok")
        self.assertTrue(out.is_file())

    def test_urls_and_missing_files_rejected(self):
        with self.assertRaises(ValueError):
            af.require_local_file("https://example.com/clip.mp4")
        with self.assertRaises(FileNotFoundError):
            af.require_local_file(Path(self._tmp.name) / "nope.mp4")

    def test_output_refuses_remote(self):
        with self.assertRaises(ValueError):
            af.png_destination("https://example.com/out.png")

    def test_probe(self):
        from video_watch.media import probe
        self.assertTrue(probe(self.fixture)["streams"])

    def test_bad_crop_rejected(self):
        with self.assertRaises(ValueError):
            watch.parse_crop("wide")

    def test_scout_detects_scene_changes_and_extracts_pngs(self):
        # 6s fixture: 2s black -> 2s red -> 2s green (two clean scene transitions at 2s and 4s)
        multi = Path(self._tmp.name) / "scenes.mp4"
        cmd = [
            FFMPEG, "-v", "error",
            "-f", "lavfi", "-i", "color=c=black:s=640x360:d=2:r=10",
            "-f", "lavfi", "-i", "color=c=red:s=640x360:d=2:r=10",
            "-f", "lavfi", "-i", "color=c=green:s=640x360:d=2:r=10",
            "-filter_complex", "[0:v][1:v][2:v]concat=n=3:v=1:a=0[v]",
            "-map", "[v]", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-y", str(multi),
        ]
        subprocess.run(cmd, capture_output=True, timeout=60, check=True)
        out_dir = Path(self._tmp.name) / "kfs"
        res = scout.scout_video(multi, backend="grid", fps=2.0, max_frames=4, min_gap_s=1.0, out_dir=out_dir, max_side=320)
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["backend"], "grid")
        ts = [k["t_s"] for k in res["keyframes"]]
        self.assertTrue(any(1.5 <= t <= 2.5 for t in ts), f"missed 2s cut: {ts}")
        self.assertTrue(any(3.5 <= t <= 4.5 for t in ts), f"missed 4s cut: {ts}")
        for kf in res["keyframes"]:
            p = Path(kf["output"])
            self.assertTrue(p.is_file() and p.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n")

    def test_scout_dedup_suppresses_repeated_state(self):
        e_a = [1.0, 0.0, 0.0]
        e_b = [0.0, 1.0, 0.0]
        e_c = [0.0, 0.0, 1.0]
        picked = scout.select_peaks(
            [0.1, 0.9, 0.85, 0.8],
            [0.0, 5.0, 15.0, 25.0],
            max_frames=4, min_gap_s=2.0, z_thresh=0.0,
            embeddings=[e_a, e_b, e_b, e_c], dedup_cos=0.985,
        )
        self.assertEqual([p["t_s"] for p in picked], [0.0, 5.0, 25.0])

    def test_scout_cli_and_url_rejection(self):
        proc = subprocess.run(
            [sys.executable, "-m", "video_watch.scout", str(self.fixture), "--backend", "grid", "--max-frames", "2"],
            capture_output=True, text=True, timeout=60,
            cwd=str(Path(__file__).resolve().parents[1]),
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "ok")
        self.assertEqual(data["backend"], "grid")
        with self.assertRaises(ValueError):
            scout.scout_video("https://example.com/clip.mp4", backend="grid")


if __name__ == "__main__":
    unittest.main()
