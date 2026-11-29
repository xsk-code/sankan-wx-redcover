"""End-to-end smoke tests for sankan-wx-redcover CLI & core toolkit."""

from __future__ import annotations

import io
import json
from contextlib import redirect_stdout
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave
import zipfile

import numpy as np
from PIL import Image, ImageDraw

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import toolkit  # noqa: E402
from toolkit.cli import main as cli_main  # noqa: E402
from toolkit.image_ops import PROMPT_STYLE_CHOICES, cutout_solid_background  # noqa: E402
from toolkit.specs import (  # noqa: E402
    BUBBLE_PENDANT_FORBIDDEN_RECT,
    BUBBLE_PENDANT_SIZE,
    COVER_PENDANT_FORBIDDEN_RECT,
    COVER_PENDANT_SIZE,
    COVER_SIZE,
    MASKS_DIR,
    STORY_IMAGE_SIZE,
)

DEMO_DIR = ROOT_DIR / "examples" / "demo-spring-2027"
DEMO_INPUT = DEMO_DIR / "input"
DEMO_DIST = DEMO_DIR / "dist"


def _run_cli(argv: list[str]) -> tuple[int, dict]:
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = cli_main(argv)
    out = buf.getvalue().strip()
    payload = json.loads(out) if out else {}
    return code, payload


class SmokeTestSuite(unittest.TestCase):
    def test_version_sync_and_cli_flag(self) -> None:
        manifest = json.loads((ROOT_DIR / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(toolkit.__version__, manifest["version"])

        proc = subprocess.run(
            [sys.executable, str(ROOT_DIR / "scripts" / "hb.py"), "--version"],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn(toolkit.__version__, proc.stdout + proc.stderr)

    def test_official_masks_present(self) -> None:
        expected = [
            "official_bubble_spec_overlay_720x384.png",
            "official_bubble_ui_720x384.png",
            "official_chat_bg_1242x2688.png",
            "official_cover_clip_mask_1053x1746.png",
            "official_cover_pendant_spec_overlay.png",
            "official_open_bg_1242x2688.png",
            "official_open_packet_ui_1053x1746.png",
            "official_story_ui_1242x2688.png",
        ]
        for fname in expected:
            self.assertTrue((MASKS_DIR / fname).is_file(), f"Missing mask: {fname}")

    def test_guides_and_prompts_cli(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            code, res = _run_cli(["guides", "--out-dir", str(tmp / "guides")])
            self.assertEqual(code, 0)
            self.assertEqual(len(res["generated_guides"]), 3)
            with Image.open(tmp / "guides" / "guide_cover_957x1278.png") as im:
                self.assertEqual(im.size, COVER_SIZE)
            with Image.open(tmp / "guides" / "guide_cover_pendant_1053x1746.png") as im:
                self.assertEqual(im.size, COVER_PENDANT_SIZE)
            with Image.open(tmp / "guides" / "guide_bubble_pendant_480x384.png") as im:
                self.assertEqual(im.size, BUBBLE_PENDANT_SIZE)

            for style in PROMPT_STYLE_CHOICES:
                md_path = tmp / f"prompts_{style}.md"
                code, prompts = _run_cli(
                    [
                        "prompts",
                        "--mascot",
                        "金色招财小柴犬",
                        "--theme",
                        "新春开运",
                        "--style",
                        style,
                        "--save",
                        str(md_path),
                    ]
                )
                self.assertEqual(code, 0)
                self.assertTrue(md_path.is_file())
                self.assertGreaterEqual(len(prompts), 4)
                if style in ("studio_3d", "dreamy_3d"):
                    self.assertTrue(any("1b_" in k for k in prompts.keys()))

    def test_diagnose_pendant_clean_and_violating(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            code_ok, res_ok = _run_cli(
                [
                    "diagnose-pendant",
                    "--type",
                    "cover",
                    "--diag-out",
                    str(tmp / "diag_clean.png"),
                    str(DEMO_DIST / "02_封面挂件_1053x1746.png"),
                ]
            )
            self.assertEqual(code_ok, 0)
            self.assertTrue(res_ok["passed"])
            self.assertEqual(res_ok["violation_pixels"], 0)
            self.assertTrue((tmp / "diag_clean.png").is_file())

            code_bad, res_bad = _run_cli(
                [
                    "diagnose-pendant",
                    "--type",
                    "cover",
                    "--diag-out",
                    str(tmp / "diag_bad.png"),
                    str(DEMO_INPUT / "cover_pendant_violating_demo.png"),
                ]
            )
            self.assertEqual(code_bad, 1)
            self.assertFalse(res_bad["passed"])
            self.assertGreater(res_bad["violation_pixels"], 0)
            self.assertTrue((tmp / "diag_bad.png").is_file())

    def test_prep_pendant_cutout_and_forbidden_zone_safety(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            # Synthesize a bright golden topper on pure black background
            raw_black = Image.new("RGB", (900, 600), (0, 0, 0))
            draw = ImageDraw.Draw(raw_black)
            draw.ellipse((80, 90, 820, 480), fill=(255, 200, 60))
            draw.ellipse((240, 60, 660, 360), fill=(255, 240, 160))
            raw_path = tmp / "raw_topper.jpg"
            raw_black.save(raw_path, quality=95)

            out_cover = tmp / "pendant_cover.png"
            code, res = _run_cli(
                [
                    "prep-pendant",
                    str(raw_path),
                    str(out_cover),
                    "--type",
                    "cover",
                    "--bg-mode",
                    "black",
                    "--layout",
                    "wings_wrap",
                ]
            )
            self.assertEqual(code, 0)
            self.assertTrue(out_cover.is_file())
            with Image.open(out_cover) as im:
                self.assertEqual(im.size, COVER_PENDANT_SIZE)
                arr = np.array(im.convert("RGBA"))
                r = COVER_PENDANT_FORBIDDEN_RECT
                self.assertEqual(int(np.count_nonzero(arr[r.y : r.bottom, r.x : r.right, 3] > 1)), 0)

            code_v, res_v = _run_cli(["validate", str(out_cover), "--type", "cover_pendant"])
            self.assertEqual(code_v, 0)
            self.assertTrue(res_v["passed"])

            out_bubble = tmp / "pendant_bubble.png"
            code_b, _ = _run_cli(
                [
                    "prep-pendant",
                    str(out_cover),
                    str(out_bubble),
                    "--type",
                    "bubble",
                    "--bg-mode",
                    "auto",
                    "--layout",
                    "bubble_top",
                ]
            )
            self.assertEqual(code_b, 0)
            with Image.open(out_bubble) as im:
                self.assertEqual(im.size, BUBBLE_PENDANT_SIZE)
                arr = np.array(im.convert("RGBA"))
                r = BUBBLE_PENDANT_FORBIDDEN_RECT
                self.assertEqual(int(np.count_nonzero(arr[r.y : r.bottom, r.x : r.right, 3] > 1)), 0)

            code_vb, res_vb = _run_cli(["validate", str(out_bubble), "--type", "bubble_pendant"])
            self.assertEqual(code_vb, 0)
            self.assertTrue(res_vb["passed"])

    def test_end_to_end_export_preview_animate_validate_and_package(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            build_dir = tmp / "build"
            preview_dir = tmp / "preview"
            dist_dir = tmp / "dist"
            build_dir.mkdir()
            preview_dir.mkdir()

            # 1. Cover, story, and pendants
            c_cover, _ = _run_cli(
                [
                    "export-cover",
                    str(DEMO_INPUT / "raw_spring_cover.png"),
                    str(build_dir / "test_cover.jpg"),
                ]
            )
            self.assertEqual(c_cover, 0)
            with Image.open(build_dir / "test_cover.jpg") as im:
                self.assertEqual(im.size, COVER_SIZE)

            c_story, _ = _run_cli(
                [
                    "export-story",
                    str(DEMO_INPUT / "raw_spring_cover.png"),
                    str(build_dir / "test_story.jpg"),
                ]
            )
            self.assertEqual(c_story, 0)
            with Image.open(build_dir / "test_story.jpg") as im:
                self.assertEqual(im.size, STORY_IMAGE_SIZE)

            c_bp, _ = _run_cli(
                [
                    "export-pendant",
                    "--type",
                    "bubble",
                    str(DEMO_INPUT / "bubble_pendant_clean.png"),
                    str(build_dir / "test_bubble_pendant.png"),
                ]
            )
            self.assertEqual(c_bp, 0)

            # 2. Procedural 24-frame firework burst ZIP + static fallback cover pendant
            c_anim, _ = _run_cli(
                [
                    "animate-pendant",
                    "none",
                    str(build_dir / "test_pendant_seq.zip"),
                    "--motion",
                    "firework_burst",
                    "--frames",
                    "24",
                    "--static-out",
                    str(build_dir / "test_cover_pendant.png"),
                ]
            )
            self.assertEqual(c_anim, 0)
            with zipfile.ZipFile(build_dir / "test_pendant_seq.zip") as zf:
                names = sorted(zf.namelist())
                self.assertEqual(len(names), 24)
                self.assertEqual(names[0], "00001.png")
                self.assertEqual(names[-1], "00024.png")

            # 3. 1:1 official UI 4-in-1 preview board
            c_prev, _ = _run_cli(
                [
                    "preview",
                    "--cover",
                    str(build_dir / "test_cover.jpg"),
                    "--cover-pendant",
                    str(build_dir / "test_cover_pendant.png"),
                    "--bubble-pendant",
                    str(build_dir / "test_bubble_pendant.png"),
                    "--story",
                    str(build_dir / "test_story.jpg"),
                    "--sender",
                    "测试用户",
                    "--greeting",
                    "恭喜发财，大吉大利",
                    "--short-name",
                    "测试封面",
                    "--chat-theme",
                    "both",
                    "--out",
                    str(preview_dir / "suite_board.png"),
                ]
            )
            self.assertEqual(c_prev, 0)
            self.assertTrue((preview_dir / "suite_board.png").is_file())

            # 4. Directory preflight validation
            report_md = preview_dir / "preflight_report.md"
            c_val, res_val = _run_cli(
                [
                    "validate",
                    str(build_dir),
                    "--short-name",
                    "测试封面",
                    "--report-out",
                    str(report_md),
                ]
            )
            self.assertEqual(c_val, 0, f"Validation failed: {res_val}")
            self.assertTrue(res_val["all_passed"])
            self.assertTrue(report_md.is_file())

            # 5. Clean submission kit packaging
            c_pkg, res_pkg = _run_cli(
                [
                    "package",
                    "--source-dir",
                    str(build_dir),
                    "--out-dir",
                    str(dist_dir),
                    "--account",
                    "测试封面",
                    "--title",
                    "冒烟测试样例",
                ]
            )
            self.assertEqual(c_pkg, 0)
            self.assertTrue((dist_dir / "提审操作清单.md").is_file())
            self.assertEqual(
                sorted(p.name for p in dist_dir.iterdir()),
                sorted(res_pkg["uploaded_files"] + ["提审操作清单.md"]),
            )
            self.assertGreaterEqual(len(res_pkg["uploaded_files"]), 4)

    def test_validate_bundled_demo_dist(self) -> None:
        code, res = _run_cli(["validate", str(DEMO_DIST), "--short-name", "三看玩点AI"])
        self.assertEqual(code, 0, f"Bundled demo dist failed validation: {res}")
        self.assertTrue(res["all_passed"])

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
    def test_quick_video_ffmpeg_pipeline(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            cover_jpg = tmp / "cover.jpg"
            video_mp4 = tmp / "cover_video.mp4"
            _run_cli(["export-cover", str(DEMO_INPUT / "raw_spring_cover.png"), str(cover_jpg)])
            code, res = _run_cli(
                [
                    "quick-video",
                    str(cover_jpg),
                    str(video_mp4),
                    "--preset",
                    "gold_bokeh",
                    "--duration",
                    "1.2",
                    "--fps",
                    "24",
                ]
            )
            self.assertEqual(code, 0)
            self.assertTrue(video_mp4.is_file())
            self.assertGreater(video_mp4.stat().st_size, 0)

            code_v, res_v = _run_cli(["validate", str(video_mp4), "--type", "cover_video"])
            self.assertEqual(code_v, 0, f"Video validation failed: {res_v}")
            self.assertTrue(res_v["passed"])

            video_3d_mp4 = tmp / "cover_3d_sweep.mp4"
            c3, r3 = _run_cli(
                [
                    "quick-video",
                    str(cover_jpg),
                    str(video_3d_mp4),
                    "--preset",
                    "studio_3d_sweep",
                    "--duration",
                    "1.2",
                    "--fps",
                    "24",
                ]
            )
            self.assertEqual(c3, 0)
            self.assertEqual(r3["preset"], "studio_3d_sweep")
            cv3, rv3 = _run_cli(["validate", str(video_3d_mp4), "--type", "cover_video"])
            self.assertEqual(cv3, 0, f"studio_3d_sweep validation failed: {rv3}")
            self.assertTrue(rv3["passed"])

    def test_chroma_blue_cutout_and_living_cover(self) -> None:
        # 1. Pure chroma-blue cutout preserves warm 3D interior & clears corners cleanly
        chroma_img = Image.new("RGB", (320, 320), (0, 56, 255))
        draw = ImageDraw.Draw(chroma_img)
        draw.rounded_rectangle((70, 55, 250, 265), radius=32, fill=(215, 58, 46), outline=(245, 205, 110), width=10)
        draw.ellipse((110, 95, 210, 195), fill=(252, 232, 165))

        cut, mode_tag = cutout_solid_background(chroma_img, bg_mode="auto")
        self.assertEqual(mode_tag, "auto->chroma_blue")
        arr = np.asarray(cut, dtype=np.uint8)
        self.assertEqual(int(arr[0, 0, 3]), 0)
        self.assertEqual(int(arr[0, -1, 3]), 0)
        self.assertEqual(int(arr[-1, 0, 3]), 0)
        self.assertEqual(int(arr[-1, -1, 3]), 0)
        self.assertEqual(int(arr[160, 160, 3]), 255)
        self.assertGreater(int(arr[160, 160, 0]), 230)

        if not shutil.which("ffmpeg"):
            return

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            bg_path = tmp / "bg.jpg"
            sub_path = tmp / "subject_blue.png"
            out_mp4 = tmp / "living_cover.mp4"
            out_jpg = tmp / "living_cover.jpg"

            bg = Image.new("RGB", (540, 720), (145, 28, 36))
            bg.save(bg_path, quality=92)
            chroma_img.save(sub_path)

            code, res = _run_cli(
                [
                    "living-cover",
                    "--bg",
                    str(bg_path),
                    "--subject",
                    str(sub_path),
                    "--out",
                    str(out_mp4),
                    "--static-out",
                    str(out_jpg),
                    "--motion",
                    "wiggle_bounce",
                    "--lighting",
                    "cyber_neon",
                    "--duration",
                    "1.2",
                    "--fps",
                    "24",
                ]
            )
            self.assertEqual(code, 0)
            self.assertEqual(res["bg_mode_resolved"], "auto->chroma_blue")
            self.assertEqual(res["lighting"], "cyber_neon")
            self.assertTrue(res["parallax"])
            self.assertTrue(out_mp4.is_file())
            self.assertTrue(out_jpg.is_file())

            c_cov, r_cov = _run_cli(["validate", str(out_jpg), "--type", "cover"])
            self.assertEqual(c_cov, 0, f"Living static cover validation failed: {r_cov}")
            c_vid, r_vid = _run_cli(["validate", str(out_mp4), "--type", "cover_video"])
            self.assertEqual(c_vid, 0, f"Living video validation failed: {r_vid}")
            self.assertFalse(r_vid["meta"].get("has_audio", False))

    def test_story_audio_synth_mux_and_validate(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            # 1. Zero-dependency standalone WAV synthesis
            wav_44 = tmp / "story_44k.wav"
            c_wav, r_wav = _run_cli(
                [
                    "story-audio",
                    "none",
                    str(wav_44),
                    "--style",
                    "guofeng_lucky",
                    "--duration",
                    "2.5",
                    "--beats-every-frames",
                    "7",
                    "--pop-at",
                    "0.6",
                ]
            )
            self.assertEqual(c_wav, 0)
            self.assertTrue(wav_44.is_file())
            self.assertGreater(r_wav["beat_count"], 0)
            with wave.open(str(wav_44), "rb") as wf:
                self.assertEqual(wf.getnchannels(), 2)
                self.assertEqual(wf.getframerate(), 44100)
                self.assertGreater(wf.getnframes(), 44100 * 2)

            ffmpeg_bin = shutil.which("ffmpeg")
            if not ffmpeg_bin:
                return

            # 2. Synthesize silent 2.5s 750x1250 story MP4, then run story-audio mux + validate
            silent_story = tmp / "silent_story.mp4"
            subprocess.run(
                [
                    ffmpeg_bin,
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    "color=c=#8A1C24:s=750x1250:r=24:d=2.5",
                    "-c:v",
                    "libx264",
                    "-pix_fmt",
                    "yuv420p",
                    "-b:v",
                    "900k",
                    str(silent_story),
                ],
                capture_output=True,
                check=True,
            )

            muxed_story = tmp / "muxed_story.mp4"
            preview_m4a = tmp / "preview.m4a"
            c_sa, r_sa = _run_cli(
                [
                    "story-audio",
                    str(silent_story),
                    str(muxed_story),
                    "--style",
                    "festive_pop",
                    "--beats-every-frames",
                    "7",
                    "--pop-at",
                    "0.5",
                    "--audio-out",
                    str(preview_m4a),
                ]
            )
            self.assertEqual(c_sa, 0)
            self.assertTrue(muxed_story.is_file())
            self.assertTrue(preview_m4a.is_file())

            c_val, r_val = _run_cli(["validate", str(muxed_story), "--type", "story_video"])
            self.assertEqual(c_val, 0, f"Story video validation failed: {r_val}")
            self.assertTrue(r_val["passed"])
            self.assertEqual(r_val["warnings"], [])
            self.assertTrue(r_val["meta"]["has_audio"])
            self.assertEqual(r_val["meta"]["audio_codec"], "aac")
            self.assertEqual(r_val["meta"]["audio_sample_rate"], 44100)
            self.assertLessEqual(r_val["meta"]["bitrate_kbps"], 1600)

            # 3. Verify mux-audio resamples 48kHz audio cleanly to 44.1kHz
            wav_48 = tmp / "tone_48k.wav"
            subprocess.run(
                [
                    ffmpeg_bin,
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    "sine=frequency=523.25:sample_rate=48000:duration=2.5",
                    "-ac",
                    "2",
                    str(wav_48),
                ],
                capture_output=True,
                check=True,
            )
            remux_44 = tmp / "remux_44.mp4"
            c_mx, _ = _run_cli(
                [
                    "mux-audio",
                    "--video",
                    str(silent_story),
                    "--audio",
                    str(wav_48),
                    "--out",
                    str(remux_44),
                ]
            )
            self.assertEqual(c_mx, 0)
            _, r_mxv = _run_cli(["validate", str(remux_44), "--type", "story_video"])
            self.assertEqual(r_mxv["meta"]["audio_sample_rate"], 44100)
            self.assertEqual(r_mxv["warnings"], [])

            # 4. Verify 48kHz story_video triggers compatibility warning, and cover_video with audio triggers warning
            story_48 = tmp / "story_48k.mp4"
            subprocess.run(
                [
                    ffmpeg_bin,
                    "-y",
                    "-i",
                    str(silent_story),
                    "-i",
                    str(wav_48),
                    "-c:v",
                    "copy",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "96k",
                    "-ar",
                    "48000",
                    "-shortest",
                    str(story_48),
                ],
                capture_output=True,
                check=True,
            )
            _, r_48 = _run_cli(["validate", str(story_48), "--type", "story_video"])
            self.assertTrue(r_48["passed"])
            self.assertTrue(any("44100" in w for w in r_48["warnings"]))

            cover_with_audio = tmp / "cover_audio.mp4"
            subprocess.run(
                [
                    ffmpeg_bin,
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    "color=c=#8A1C24:s=1080x1440:r=24:d=1.5",
                    "-f",
                    "lavfi",
                    "-i",
                    "sine=frequency=440:sample_rate=44100:duration=1.5",
                    "-c:v",
                    "libx264",
                    "-pix_fmt",
                    "yuv420p",
                    "-b:v",
                    "900k",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "96k",
                    "-shortest",
                    str(cover_with_audio),
                ],
                capture_output=True,
                check=True,
            )
            _, r_ca = _run_cli(["validate", str(cover_with_audio), "--type", "cover_video"])
            self.assertTrue(r_ca["passed"])
            self.assertTrue(any("强制静音" in w for w in r_ca["warnings"]))


if __name__ == "__main__":
    unittest.main()
