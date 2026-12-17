"""Regression coverage for pendant motion, seamless video and synchronized exports."""

from __future__ import annotations

from fractions import Fraction
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import numpy as np
from PIL import Image, ImageDraw

from toolkit import audio_ops, motion_ops
from toolkit.specs import COVER_IN_PENDANT_RECT, COVER_PENDANT_FORBIDDEN_RECT, COVER_PENDANT_SIZE, SEQ_FPS
from toolkit.validator import validate_asset


def _make_pendant(path: Path) -> np.ndarray:
    pendant = Image.new("RGBA", COVER_PENDANT_SIZE)
    draw = ImageDraw.Draw(pendant)
    draw.ellipse((12, 13, 470, 156), fill=(223, 46, 92, 255))
    draw.ellipse((584, 13, 1040, 156), fill=(230, 148, 55, 255))
    draw.ellipse((295, 60, 759, 160), fill=(252, 208, 127, 255))
    draw.ellipse((19, 105, 87, 556), fill=(223, 46, 92, 255))
    draw.ellipse((965, 105, 1033, 556), fill=(230, 148, 55, 255))
    pendant.save(path)
    return np.array(pendant.getchannel("A"))


class _ExportTestCase(unittest.TestCase):
    def setUp(self) -> None:
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)

    def assert_valid(self, path: Path, asset_type: str) -> dict:
        validation = validate_asset(path, asset_type)
        self.assertTrue(validation["passed"], validation)
        return validation


class MotionVideoSyncTest(_ExportTestCase):
    def test_ribbon_and_halo_keep_breakout_and_animate(self) -> None:
        source = self.root / "pendant.png"
        original_alpha = _make_pendant(source)
        anchor_y = COVER_IN_PENDANT_RECT.y
        forbidden = COVER_PENDANT_FORBIDDEN_RECT
        original_area = original_alpha[:anchor_y].sum(dtype=np.int64)
        original_top = np.flatnonzero(original_alpha.any(axis=1))[0]
        for motion in ("ribbon_wave", "halo_breath"):
            with self.subTest(motion=motion):
                output = self.root / f"{motion}.zip"
                result = motion_ops.generate_animated_pendant_zip(source, output, frames=24, motion=motion)
                self.assertEqual((result["frames"], result["fps"], result["duration_sec"]), (24, SEQ_FPS, 1.0))
                self.assert_valid(output, "cover_pendant_seq")
                with zipfile.ZipFile(output) as archive:
                    samples = []
                    for i, name in enumerate(archive.namelist()):
                        with archive.open(name) as png, Image.open(png) as frame:
                            rgba = np.array(frame.convert("RGBA"))
                        alpha = rgba[:, :, 3]
                        self.assertFalse(alpha[forbidden.y:forbidden.bottom, forbidden.x:forbidden.right].any())
                        self.assertFalse(alpha[[0, -1], :].any() or alpha[:, [0, -1]].any())
                        self.assertLessEqual(np.flatnonzero((alpha > 45).any(axis=1))[0], original_top)
                        self.assertGreaterEqual(alpha[:anchor_y].sum(dtype=np.int64), original_area * 0.995)
                        if motion == "ribbon_wave":
                            np.testing.assert_array_equal(alpha[anchor_y:], original_alpha[anchor_y:])
                        else:
                            self.assertTrue((alpha[original_alpha == 255] == 255).all())
                        if i in (0, 6, 23):
                            samples.append(rgba[:anchor_y])
                    middle_delta = np.abs(samples[1].astype(np.int16) - samples[0]).mean()
                    seam_delta = np.abs(samples[2].astype(np.int16) - samples[0]).mean()
                    self.assertGreater(middle_delta, 0.25)
                    self.assertLess(seam_delta, middle_delta)

    def test_rigid_motion_limits_amplitude_without_prescaling(self) -> None:
        source = self.root / "pendant.png"
        original = _make_pendant(source)
        output = self.root / "swing.zip"
        motion_ops.generate_animated_pendant_zip(source, output, frames=24, motion="swing", swing_deg=30.0)
        self.assert_valid(output, "cover_pendant_seq")
        with zipfile.ZipFile(output) as archive, archive.open("00001.png") as png, Image.open(png) as frame:
            alpha = np.array(frame.convert("RGBA").getchannel("A"))
            np.testing.assert_array_equal(alpha > 127, original > 127)

    def test_feathers_only_at_the_forbidden_top_edge(self) -> None:
        rect = COVER_PENDANT_FORBIDDEN_RECT
        frame = Image.new("RGBA", COVER_PENDANT_SIZE)
        ImageDraw.Draw(frame).rectangle((rect.x - 10, rect.y - 12, rect.x + 40, rect.y + 5), fill="white")
        motion_ops._feather_pendant_overflow(frame)
        center_x = rect.x + 18
        alpha = np.asarray(frame.getchannel("A"))
        self.assertEqual(alpha[rect.y - 10, center_x], 255)
        self.assertGreater(alpha[rect.y - 6, center_x], alpha[rect.y - 3, center_x])
        self.assertEqual(alpha[rect.y - 1, center_x], 0)
        self.assertEqual(alpha[rect.y - 1, rect.x - 5], 255)

    def test_pack_external_sequence_retries_lower_color_budgets(self) -> None:
        source = self.root / "source"
        source.mkdir()
        rng = np.random.default_rng(27)
        texture = Image.fromarray(rng.integers(0, 256, (100, 420, 3), dtype=np.uint8))
        pendant = Image.new("RGBA", COVER_PENDANT_SIZE)
        mask = Image.new("L", texture.size)
        ImageDraw.Draw(mask).ellipse((0, 0, texture.width - 1, texture.height - 1), fill=255)
        pendant.paste(texture, (308, 40), mask)
        rect = COVER_PENDANT_FORBIDDEN_RECT
        ImageDraw.Draw(pendant).rectangle((rect.x, rect.y, rect.x + 19, rect.y + 19), fill="white")
        original = source / "frame1.png"
        pendant.save(original)
        for i in range(2, 25):
            os.link(original, source / f"frame{i}.png")

        normal = self.root / "normal.zip"
        initial = motion_ops.pack_external_sequence_frames(source, normal)
        self.assertEqual(initial["quantize_colors"], 224)
        self.assert_valid(normal, "cover_pendant_seq")
        limit = int(initial["zip_bytes"] * 0.97)
        reduced_path = self.root / "reduced.zip"
        with patch.object(motion_ops, "COVER_PENDANT_SEQ_MAX_ZIP_BYTES", limit):
            reduced = motion_ops.pack_external_sequence_frames(source, reduced_path)
        self.assertIn(reduced["quantize_colors"], (192, 128, 96, 64))
        self.assertLessEqual(reduced_path.stat().st_size, limit)
        self.assert_valid(reduced_path, "cover_pendant_seq")
        with zipfile.ZipFile(reduced_path) as archive:
            self.assertEqual(archive.namelist(), [f"{i:05d}.png" for i in range(1, 25)])
            with archive.open("00024.png") as png, Image.open(png) as frame:
                self.assertIsNone(frame.crop(rect.box).convert("RGBA").getchannel("A").getbbox())


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg/ffprobe are required")
class VideoExportTest(_ExportTestCase):
    def make_ramp(self, path: Path, frames: int = 120, fps: str = "30", flat: bool = False) -> None:
        image = np.empty((frames, 128, 96, 3), dtype=np.uint8)
        ramp = 16 + np.arange(frames, dtype=np.uint16) * 2
        image[:] = 70 if flat else ramp[:, None, None, None]
        subprocess.run(
            ["ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "96x128", "-r", fps,
             "-i", "pipe:0", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)],
            input=image.tobytes(), capture_output=True, check=True,
        )

    def decode(self, path: Path) -> np.ndarray:
        proc = subprocess.run(
            ["ffmpeg", "-v", "error", "-i", str(path), "-vf", "scale=96:128:flags=area",
             "-f", "rawvideo", "-pix_fmt", "rgb24", "-threads", "1", "pipe:1"],
            capture_output=True, check=True,
        )
        return np.frombuffer(proc.stdout, dtype=np.uint8).reshape(-1, 128, 96, 3).astype(np.int16)

    def test_transcode_pingpong_and_crossfade_preserve_30fps_and_close_the_seam(self) -> None:
        source = self.root / "ramp.mp4"
        self.make_ramp(source)
        seam = {}
        for mode in ("cut", "pingpong", "crossfade"):
            with self.subTest(mode=mode):
                dst = self.root / f"{mode}.mp4"
                result = motion_ops.transcode_video_for_wechat(source, dst, loop_mode=mode)
                self.assertEqual(result["effective_loop_mode"], mode)
                self.assertEqual(result["effective_fps"], 30.0)
                self.assert_valid(dst, "cover_video")
                frames = self.decode(dst)
                self.assertEqual(len(frames), 90)
                seam[mode] = float(np.abs(frames[0] - frames[-1]).mean())
                if mode == "pingpong":
                    self.assertLessEqual(float(np.abs(frames - frames[::-1]).mean()), 1.0)
                elif mode == "crossfade":
                    self.assertLess(float(np.abs(np.diff(frames, axis=0)).mean(axis=(1, 2, 3)).max()), 25.0)
        self.assertLess(seam["pingpong"], seam["cut"] * 0.03)
        self.assertLess(seam["crossfade"], seam["cut"] * 0.10)

    def test_auto_selects_cut_crossfade_or_pingpong_and_supports_fps_override(self) -> None:
        for label, count, source_fps, flat, requested_fps, effective_fps, expected_mode, expected_frames in (
            ("flat", 120, "30", True, 25, 25.0, "cut", 75),
            ("long", 120, "30000/1001", False, None, 30000 / 1001, "crossfade", 89),
            ("short", 30, "60", False, None, 30.0, "pingpong", 90),
        ):
            with self.subTest(label=label):
                src = self.root / f"{label}_source.mp4"
                dst = self.root / f"{label}_auto.mp4"
                self.make_ramp(src, frames=count, fps=source_fps, flat=flat)
                result = motion_ops.transcode_video_for_wechat(src, dst, fps=requested_fps, loop_mode="auto")
                self.assertEqual(result["effective_loop_mode"], expected_mode)
                self.assertAlmostEqual(result["effective_fps"], effective_fps)
                self.assertEqual(len(self.decode(dst)), expected_frames)
                self.assert_valid(dst, "cover_video")

    def test_quick_video_protects_text_band_including_foil(self) -> None:
        cover = self.root / "cover.png"
        Image.new("RGB", (96, 128), (36, 36, 36)).save(cover)
        for preset in ("gold_sweep", "burst_gold"):
            with self.subTest(preset=preset):
                protected = self.root / f"{preset}_protected.mp4"
                open_fx = self.root / f"{preset}_unprotected.mp4"
                motion_ops.render_quick_loop_video_from_static(cover, protected, 1.0, 12, preset)
                motion_ops.render_quick_loop_video_from_static(cover, open_fx, 1.0, 12, preset, protect_top_text=False)
                with_mask, without_mask = self.decode(protected), self.decode(open_fx)
                top = np.s_[:, 24:46, 13:83, :]
                lower = np.s_[:, 72:, :, :]
                protected_energy = np.maximum(with_mask[top] - 36, 0).mean()
                unprotected_energy = np.maximum(without_mask[top] - 36, 0).mean()
                self.assertGreater(unprotected_energy, 2.0)
                self.assertLess(protected_energy, unprotected_energy * 0.60)
                self.assertLess(float(np.abs(with_mask[lower] - without_mask[lower]).mean()), 2.0)
                self.assert_valid(protected, "cover_video")

    def test_synced_cover_and_pendant_share_exact_frame_count_and_period(self) -> None:
        cover = self.root / "cover.png"
        Image.new("RGB", (96, 128), (96, 45, 36)).save(cover)
        pendant = self.root / "pendant.png"
        _make_pendant(pendant)
        video, sequence = self.root / "synced.mp4", self.root / "synced.zip"
        result = motion_ops.generate_synced_cover_and_pendant(cover, pendant, video, sequence, duration_sec=1.19)
        self.assertTrue(result["phase_synced"])
        self.assertEqual((result["cover_video"], result["pendant_zip"]), (str(video), str(sequence)))
        video_meta = self.assert_valid(video, "cover_video")["meta"]
        zip_meta = self.assert_valid(sequence, "cover_pendant_seq")["meta"]
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
             "stream=nb_frames,time_base,duration_ts,r_frame_rate", "-of", "json", str(video)],
            capture_output=True, text=True, check=True,
        )
        stream = json.loads(probe.stdout)["streams"][0]
        frames = result["frames"]
        self.assertEqual(frames, 29)
        self.assertEqual(frames, int(stream["nb_frames"]))
        self.assertEqual(frames, zip_meta["frame_count"])
        self.assertEqual(Fraction(stream["r_frame_rate"]), result["fps"])
        self.assertEqual(int(stream["duration_ts"]) * Fraction(stream["time_base"]), Fraction(frames, SEQ_FPS))
        self.assertEqual(result["duration_sec"], frames / SEQ_FPS)
        self.assertFalse(video_meta["has_audio"])
        with self.assertRaisesRegex(ValueError, "24fps"):
            motion_ops.generate_synced_cover_and_pendant(cover, pendant, video, sequence, fps=30)

    def test_quick_video_story_mode_keeps_3_to_5_and_passes_story_audio_mux(self) -> None:
        story = self.root / "story_3x5.jpg"
        yy, xx = np.mgrid[0:1250, 0:750]
        arr = np.stack(
            [
                ((xx * 255) // 750).astype(np.uint8),
                ((yy * 255) // 1250).astype(np.uint8),
                (((xx + yy) * 180) // 2000).astype(np.uint8),
            ],
            axis=-1,
        )
        img = Image.fromarray(arr)
        draw = ImageDraw.Draw(img)
        for step in range(40, 720, 60):
            draw.ellipse((step, 180, step + 48, 228), outline=(255, 220, 120), width=4)
        img.save(story, quality=94)

        for preset in ("gold_sweep", "firework_blast"):
            with self.subTest(preset=preset):
                out_mp4 = self.root / f"story_{preset}.mp4"
                out_mux = self.root / f"story_{preset}_audio.mp4"
                res = motion_ops.render_quick_loop_video_from_static(
                    story,
                    out_mp4,
                    duration_sec=2.0,
                    fps=24,
                    preset=preset,
                    mode="story",
                )
                self.assertEqual(res["mode"], "story")
                self.assertEqual(res["resolution"], [750, 1250])
                raw_val = self.assert_valid(out_mp4, "story_video")
                self.assertEqual(raw_val["meta"]["dimensions"], "750x1250")

                mux_res = audio_ops.generate_story_audio(
                    out_mp4,
                    out_mux,
                    style="guofeng_lucky",
                )
                self.assertEqual(mux_res["audio_codec"], "aac_low")
                self.assertEqual(mux_res["sample_rate"], 44100)
                self.assertLessEqual(mux_res["total_bitrate_kbps"], 1600.0)
                mux_val = self.assert_valid(out_mux, "story_video")
                self.assertEqual(mux_val["meta"]["dimensions"], "750x1250")
                self.assertTrue(mux_val["meta"]["has_audio"])
                self.assertEqual(mux_val["meta"]["audio_codec"], "aac")
                self.assertEqual(mux_val["meta"]["audio_sample_rate"], 44100)
                self.assertLessEqual(mux_val["meta"]["bitrate_kbps"], 1600.0)

    def test_quick_video_story_mode_bounds(self) -> None:
        story = self.root / "story_small.png"
        Image.new("RGB", (75, 125), (48, 24, 32)).save(story)
        out = self.root / "bad.mp4"
        with self.assertRaisesRegex(ValueError, "模式"):
            motion_ops.render_quick_loop_video_from_static(story, out, duration_sec=2.0, fps=12, mode="invalid")  # type: ignore[arg-type]
        with self.assertRaisesRegex(ValueError, "1.0~3.0"):
            motion_ops.render_quick_loop_video_from_static(story, out, duration_sec=4.0, fps=12, mode="cover")
        with self.assertRaisesRegex(ValueError, "1.0~15"):
            motion_ops.render_quick_loop_video_from_static(story, out, duration_sec=16.0, fps=12, mode="story")


if __name__ == "__main__":
    unittest.main()
