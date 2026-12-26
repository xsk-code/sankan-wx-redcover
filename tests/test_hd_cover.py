"""HD export, upload budget and retry regression tests."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw

from toolkit import motion_ops as motion
from toolkit import validator
from toolkit.specs import HD_COVER_SAFE_BPS, HD_SAFE_BYTES, COVER_PENDANT_SIZE


class HDCoverTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.video = self.root / "my_cover_video.mp4"

    def probe(self, bps=HD_COVER_SAFE_BPS, **changes):
        stream = dict(codec_type="video", codec_name="h264", pix_fmt="yuv420p", width=1440,
                      height=1920, avg_frame_rate="30/1", r_frame_rate="30/1", nb_frames="30", duration="1")
        stream.update(changes)
        info = dict(streams=[stream], format=dict(duration="1", bit_rate=bps, format_name="mov,mp4"))
        with patch("shutil.which", return_value="ffprobe"), patch("subprocess.run") as run:
            run.return_value = subprocess.CompletedProcess([], 0, json.dumps(info))
            return validator.validate_asset(self.video, "cover_video", require_hd=True)

    def test_exact_limits_unrounded_and_invalid_metadata(self):
        self.video.write_bytes(b"x" * 100)
        self.assertTrue(self.probe()["passed"])
        self.assertTrue(self.probe(HD_COVER_SAFE_BPS + 1)["meta"]["over_budget"])
        for change in (dict(width=1080), dict(codec_name="hevc"), dict(pix_fmt="yuv444p"),
                       dict(avg_frame_rate="30001/1000"), dict(nb_frames="31"), dict(duration="1.1")):
            with self.subTest(change=change):
                self.assertFalse(self.probe(**change)["passed"])
        with patch.dict(HD_SAFE_BYTES, cover_video=100):
            self.assertTrue(self.probe()["passed"])
            self.video.write_bytes(b"x" * 101)
            self.assertTrue(self.probe()["meta"]["over_budget"])
        self.video.write_bytes(b"x" * (HD_COVER_SAFE_BPS // 8 + 1))
        self.assertTrue(self.probe(1)["meta"]["over_budget"])

    def test_retries_from_source_and_no_publish_on_failure(self):
        cmd = ["ffmpeg", "-i", "original", "-b:v", "", "-maxrate", "", "-bufsize", "",
               "-x264-params", "", str(self.video)]
        rates = []

        def encode(args, **kwargs):
            self.assertEqual(args[2], "original")
            rates.append(args[args.index("-b:v") + 1])
            Path(args[-1]).write_bytes(b"new")
            return subprocess.CompletedProcess(args, 0)

        bad = dict(passed=False, errors=["超过预算"], meta={"over_budget": True})
        self.video.write_bytes(b"previous")
        with patch("subprocess.run", side_effect=encode), patch.object(validator, "validate_asset", return_value=bad) as validate:
            with self.assertRaisesRegex(ValueError, "未写入成品"):
                motion._encode_hd(cmd, self.video)
            self.assertEqual(self.video.read_bytes(), b"previous")
            self.assertEqual(rates, ["2900k", "2600k", "2200k", "1800k"])
            validate.side_effect = [bad, dict(passed=True)]
            motion._encode_hd(cmd, self.video)
            self.assertEqual(self.video.read_bytes(), b"new")
            self.assertEqual(rates[-2:], ["2900k", "2600k"])

    def test_hd_package_blocks_missing_or_invalid_video(self):
        for force in (True, False):
            with self.assertRaises(ValueError):
                validator.package_submission_kit(self.root, self.root / "dist", "测试封面", require_hd=True, force=force)
            self.assertFalse((self.root / "dist").exists())
            self.video.write_bytes(b"invalid")

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "requires ffmpeg")
    def test_hd_sync_then_transcode_and_living(self):
        cover = self.root / "base.png"
        Image.new("RGB", (240, 320), "#263049").save(cover)
        pendant = self.root / "layer.png"
        layer = Image.new("RGBA", COVER_PENDANT_SIZE)
        ImageDraw.Draw(layer).ellipse((240, 32, 810, 165), fill="gold")
        layer.save(pendant)
        result = motion.generate_synced_cover_and_pendant(
            cover, pendant, self.video, self.root / "pendant.zip", duration_sec=1.01, hd=True,
            cover_preset="firework_glow")
        self.assertEqual((result["frames"], result["cover_frames"]), (24, 30))
        trans = self.root / "converted.mp4"
        motion.transcode_video_for_wechat(self.video, trans, hd=True, duration_sec=1.0)
        living = self.root / "living.mp4"
        motion.render_living_subject_video(cover, pendant, living, hd=True, duration_sec=1.0, bg_mode="keep")
        for path in (self.video, trans, living):
            result = validator.validate_asset(path, "cover_video", require_hd=True)
            self.assertTrue(result["passed"], result)
        for args in (dict(mode="story"), dict(fps=24), dict(keep_audio=True)):
            with self.assertRaisesRegex(ValueError, "--hd"):
                motion.transcode_video_for_wechat(self.video, trans, hd=True, **args)
        with self.assertRaisesRegex(ValueError, "--hd"):
            motion.render_quick_loop_video_from_static(cover, trans, hd=True, mode="story")
