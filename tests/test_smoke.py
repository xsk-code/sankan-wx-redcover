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
    STORY_IMAGE_SIZE,
)

def _make_raw_cover(path: Path) -> Path:
    im = Image.new("RGB", COVER_SIZE, (158, 28, 32))
    d = ImageDraw.Draw(im)
    d.ellipse((198, 420, 759, 980), fill=(214, 52, 46), outline=(245, 205, 112), width=10)
    d.ellipse((328, 550, 629, 850), fill=(248, 212, 128))
    im.save(path, format="PNG")
    return path


def _make_clean_cover_pendant(path: Path) -> Path:
    im = Image.new("RGBA", COVER_PENDANT_SIZE, (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    # Wraps both top corners (48,115) & (1005,115) cleanly while staying strictly above y=342
    d.ellipse((18, 48, 260, 220), fill=(248, 205, 108, 255))
    d.ellipse((793, 48, 1035, 220), fill=(248, 205, 108, 255))
    d.ellipse((200, 32, 853, 210), fill=(255, 224, 145, 255))
    im.save(path, format="PNG")
    return path


def _make_violating_cover_pendant(path: Path) -> Path:
    im = Image.new("RGBA", COVER_PENDANT_SIZE, (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rectangle((200, 500, 600, 900), fill=(255, 180, 50, 255))
    im.save(path, format="PNG")
    return path


def _make_clean_bubble_pendant(path: Path) -> Path:
    im = Image.new("RGBA", BUBBLE_PENDANT_SIZE, (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    # Strictly inside top editable band (y=12..86) with rounded edges
    d.ellipse((110, 12, 370, 86), fill=(252, 210, 118, 255))
    d.ellipse((170, 20, 310, 78), fill=(255, 236, 175, 255))
    im.save(path, format="PNG")
    return path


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

    def test_procedural_ui_layers_render(self) -> None:
        from toolkit.ui_procedural import (
            build_bubble_ui_layer,
            build_open_bg_layer,
            build_open_packet_ui_layer,
            build_story_ui_layer,
        )

        self.assertFalse((ROOT_DIR / "assets" / "masks").exists())
        layers = [
            (build_open_bg_layer(), (1242, 2688)),
            (build_open_packet_ui_layer(), (1053, 1746)),
            (build_bubble_ui_layer(), (720, 384)),
            (build_story_ui_layer(), (1242, 2688)),
        ]
        for img, expected_size in layers:
            self.assertEqual(img.mode, "RGBA")
            self.assertEqual(img.size, expected_size)
            self.assertGreater(img.getextrema()[3][1], 0)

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
            clean_p = _make_clean_cover_pendant(tmp / "clean_cover_pendant.png")
            bad_p = _make_violating_cover_pendant(tmp / "violating_cover_pendant.png")

            code_ok, res_ok = _run_cli(
                [
                    "diagnose-pendant",
                    "--type",
                    "cover",
                    "--diag-out",
                    str(tmp / "diag_clean.png"),
                    str(clean_p),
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
                    str(bad_p),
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

            raw_cover = _make_raw_cover(tmp / "raw_cover.png")
            raw_bubble = _make_clean_bubble_pendant(tmp / "raw_bubble.png")

            # 1. Cover, story, and pendants
            c_cover, _ = _run_cli(
                [
                    "export-cover",
                    str(raw_cover),
                    str(build_dir / "test_cover.jpg"),
                ]
            )
            self.assertEqual(c_cover, 0)
            with Image.open(build_dir / "test_cover.jpg") as im:
                self.assertEqual(im.size, COVER_SIZE)

            c_story, _ = _run_cli(
                [
                    "export-story",
                    str(raw_cover),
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
                    str(raw_bubble),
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

    def test_validate_packaged_dist_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            build_dir = tmp / "build"
            dist_dir = tmp / "dist"
            build_dir.mkdir()
            raw_cover = _make_raw_cover(tmp / "raw_cover.png")
            raw_cp = _make_clean_cover_pendant(tmp / "raw_cp.png")
            raw_bp = _make_clean_bubble_pendant(tmp / "raw_bp.png")

            _run_cli(["export-cover", str(raw_cover), str(build_dir / "demo_cover.jpg")])
            _run_cli(["export-pendant", "--type", "cover", str(raw_cp), str(build_dir / "demo_cover_pendant.png")])
            _run_cli(["export-pendant", "--type", "bubble", str(raw_bp), str(build_dir / "demo_bubble_pendant.png")])
            _run_cli(["export-story", str(raw_cover), str(build_dir / "demo_story.jpg")])

            c_pkg, _ = _run_cli(
                [
                    "package",
                    "--source-dir",
                    str(build_dir),
                    "--out-dir",
                    str(dist_dir),
                    "--account",
                    "三看玩点AI",
                ]
            )
            self.assertEqual(c_pkg, 0)

            code, res = _run_cli(["validate", str(dist_dir), "--short-name", "三看玩点AI"])
            self.assertEqual(code, 0, f"Packaged dist failed validation: {res}")
            self.assertTrue(res["all_passed"])

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
    def test_quick_video_ffmpeg_pipeline(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            raw_cover = _make_raw_cover(tmp / "raw_cover.png")
            cover_jpg = tmp / "cover.jpg"
            video_mp4 = tmp / "cover_video.mp4"
            _run_cli(["export-cover", str(raw_cover), str(cover_jpg)])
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

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
    def test_full_flow_preview_mp4(self) -> None:
        ffmpeg_bin = shutil.which("ffmpeg")
        ffprobe_bin = shutil.which("ffprobe")
        assert ffmpeg_bin is not None

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            suite_build = tmp / "suite_build"
            suite_dist = tmp / "suite_dist"
            suite_build.mkdir()

            raw_cover = _make_raw_cover(tmp / "raw_cover.png")
            raw_bp = _make_clean_bubble_pendant(tmp / "raw_bp.png")
            _run_cli(["export-cover", str(raw_cover), str(suite_build / "demo_cover.jpg")])
            _run_cli(
                [
                    "quick-video",
                    str(suite_build / "demo_cover.jpg"),
                    str(suite_build / "demo_cover_video.mp4"),
                    "--preset",
                    "gold_bokeh",
                    "--duration",
                    "1.2",
                    "--fps",
                    "24",
                ]
            )
            _run_cli(
                [
                    "animate-pendant",
                    "none",
                    str(suite_build / "demo_pendant_seq.zip"),
                    "--motion",
                    "firework_burst",
                    "--frames",
                    "24",
                    "--static-out",
                    str(suite_build / "demo_cover_pendant.png"),
                ]
            )
            _run_cli(["export-pendant", "--type", "bubble", str(raw_bp), str(suite_build / "demo_bubble_pendant.png")])
            _run_cli(["export-story", str(raw_cover), str(suite_build / "demo_story.jpg")])
            _run_cli(
                [
                    "package",
                    "--source-dir",
                    str(suite_build),
                    "--out-dir",
                    str(suite_dist),
                    "--account",
                    "测试封面",
                ]
            )

            # 1. Auto-discover packaged dist/ (static story image, no audio)
            out_static = tmp / "flow_static.mp4"
            c1, r1 = _run_cli(
                [
                    "preview-flow",
                    "--source-dir",
                    str(suite_dist),
                    "--out",
                    str(out_static),
                    "--height",
                    "960",
                    "--fps",
                    "24",
                ]
            )
            self.assertEqual(c1, 0)
            self.assertTrue(out_static.is_file())
            self.assertTrue(r1["has_cover_video"])
            self.assertTrue(r1["has_pendant_zip"])
            self.assertTrue(r1["has_bubble_pendant"])
            self.assertTrue(r1["has_story"])
            self.assertFalse(r1["has_audio"])
            self.assertEqual(r1["resolution"], "444x960")
            self.assertGreater(r1["duration_sec"], 8.0)

            # 2. Synthesize a 2.4s story MP4 with 44.1kHz audio via story-audio and verify synced unmute
            silent_story = tmp / "silent_story.mp4"
            subprocess.run(
                [
                    ffmpeg_bin,
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    "color=c=#7A1820:s=750x1250:r=24:d=2.4",
                    "-c:v",
                    "libx264",
                    "-pix_fmt",
                    "yuv420p",
                    "-b:v",
                    "700k",
                    str(silent_story),
                ],
                capture_output=True,
                check=True,
            )
            story_with_audio = tmp / "story_audio.mp4"
            c_sa, _ = _run_cli(
                [
                    "story-audio",
                    str(silent_story),
                    str(story_with_audio),
                    "--style",
                    "guofeng_lucky",
                    "--beats-every-frames",
                    "7",
                ]
            )
            self.assertEqual(c_sa, 0)

            out_audio = tmp / "flow_audio.mp4"
            c2, r2 = _run_cli(
                [
                    "preview-flow",
                    "--source-dir",
                    str(suite_dist),
                    "--story-video",
                    str(story_with_audio),
                    "--short-name",
                    "测试封面",
                    "--preset",
                    "showcase",
                    "--out",
                    str(out_audio),
                    "--height",
                    "960",
                    "--fps",
                    "24",
                ]
            )
            self.assertEqual(c2, 0)
            self.assertTrue(out_audio.is_file())
            self.assertTrue(r2["has_story_video"])
            self.assertTrue(r2["has_audio"])
            self.assertIsNotNone(r2["t_unmute_sec"])

            if ffprobe_bin:
                probe = subprocess.run(
                    [
                        ffprobe_bin,
                        "-v",
                        "error",
                        "-show_entries",
                        "stream=codec_type,codec_name,pix_fmt,height,sample_rate",
                        "-of",
                        "json",
                        str(out_audio),
                    ],
                    capture_output=True,
                    text=True,
                    check=True,
                )
                streams = json.loads(probe.stdout).get("streams", [])
                v_st = [s for s in streams if s.get("codec_type") == "video"]
                a_st = [s for s in streams if s.get("codec_type") == "audio"]
                self.assertEqual(len(v_st), 1)
                self.assertEqual(v_st[0]["codec_name"], "h264")
                self.assertEqual(v_st[0]["pix_fmt"], "yuv420p")
                self.assertEqual(int(v_st[0]["height"]), 960)
                self.assertEqual(len(a_st), 1)
                self.assertEqual(a_st[0]["codec_name"], "aac")
                self.assertEqual(int(a_st[0]["sample_rate"]), 44100)

            # Verify audio is silent before t_unmute and active after t_unmute
            wav_bytes = subprocess.check_output(
                [ffmpeg_bin, "-v", "error", "-i", str(out_audio), "-f", "wav", "-ar", "16000", "-ac", "1", "-"]
            )
            with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
                sr = wf.getframerate()
                samples = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
            t_unmute = float(r2["t_unmute_sec"])
            pre_samples = samples[: int((t_unmute - 0.3) * sr)]
            post_samples = samples[int((t_unmute + 0.3) * sr) : int((t_unmute + 1.8) * sr)]
            self.assertLess(float(np.max(np.abs(pre_samples))), 0.005)
            self.assertGreater(float(np.sqrt(np.mean(post_samples ** 2))), 0.02)

            # 3. Verify `preview --flow-mp4-out --flow-frame iphone` shortcut works
            out_board = tmp / "board.png"
            out_shortcut = tmp / "shortcut_flow_iphone.mp4"
            c3, r3 = _run_cli(
                [
                    "preview",
                    "--cover",
                    str(suite_dist / "01_主封面_957x1278.jpg"),
                    "--out",
                    str(out_board),
                    "--mp4-height",
                    "960",
                    "--flow-frame",
                    "iphone",
                    "--flow-mp4-out",
                    str(out_shortcut),
                ]
            )
            self.assertEqual(c3, 0)
            self.assertTrue(out_board.is_file())
            self.assertTrue(out_shortcut.is_file())
            self.assertIn("flow_mp4", r3)
            self.assertEqual(r3["flow_mp4"]["frame"], "iphone")
            self.assertEqual(r3["flow_mp4"]["resolution"], "540x960")

    def test_safe_extract_zip_rejects_malicious_archives(self) -> None:
        import stat
        from toolkit.flow_preview import render_full_flow_preview_mp4
        from toolkit.preview_ops import render_animated_open_preview_gif
        from toolkit.validator import validate_asset
        from toolkit.zip_safety import safe_extract_zip

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            sample_png_bytes = io.BytesIO()
            Image.new("RGBA", (32, 32), (255, 0, 0, 255)).save(sample_png_bytes, format="PNG")
            png_payload = sample_png_bytes.getvalue()

            def _make_bad_zip(path: Path, entry_name: str, data: bytes, external_attr: int = 0) -> Path:
                with zipfile.ZipFile(path, "w") as zf:
                    info = zipfile.ZipInfo(entry_name)
                    if external_attr:
                        info.external_attr = external_attr
                    zf.writestr(info, data)
                return path

            # 1. Absolute path entry
            abs_zip = _make_bad_zip(tmp / "abs.zip", "/tmp/escaped.png", png_payload)
            with self.assertRaises(ValueError):
                safe_extract_zip(abs_zip, tmp / "out_abs", allowed_suffixes=(".png",))

            # 2. Parent traversal (..) entry
            trav_zip = _make_bad_zip(tmp / "trav.zip", "../../escaped.png", png_payload)
            with self.assertRaises(ValueError):
                safe_extract_zip(trav_zip, tmp / "out_trav", allowed_suffixes=(".png",))
            self.assertFalse((tmp / "escaped.png").exists())

            # 3. Windows backslash traversal entry
            win_zip = _make_bad_zip(tmp / "win.zip", "..\\..\\escaped.png", png_payload)
            with self.assertRaises(ValueError):
                safe_extract_zip(win_zip, tmp / "out_win", allowed_suffixes=(".png",))

            # 4. Symbolic link entry
            symlink_zip = _make_bad_zip(
                tmp / "symlink.zip",
                "00001.png",
                b"/etc/passwd",
                external_attr=(stat.S_IFLNK | 0o777) << 16,
            )
            out_sym = tmp / "out_sym"
            with self.assertRaises(ValueError):
                safe_extract_zip(symlink_zip, out_sym, allowed_suffixes=(".png",))
            self.assertFalse((out_sym / "00001.png").exists())

            # 5. End-to-end rejection in preview_ops, flow_preview, and validator
            cover = _make_raw_cover(tmp / "cover.png")
            with self.assertRaises(ValueError):
                render_animated_open_preview_gif(
                    out_gif_path=tmp / "bad.gif",
                    cover_path=cover,
                    pendant_zip_path=trav_zip,
                )
            with self.assertRaises(ValueError):
                render_full_flow_preview_mp4(
                    out_mp4_path=tmp / "bad.mp4",
                    cover_path=cover,
                    pendant_zip_path=symlink_zip,
                )
            v_res = validate_asset(trav_zip, "cover_pendant_seq")
            self.assertFalse(v_res["passed"])
            self.assertTrue(any("安全风险" in err for err in v_res["errors"]))

            # 6. Positive case: valid nested & flat PNG entries extract cleanly inside dest_dir
            good_zip = tmp / "good.zip"
            with zipfile.ZipFile(good_zip, "w") as zf:
                zf.writestr("00001.png", png_payload)
                zf.writestr("frames/00002.png", png_payload)
            out_good = tmp / "out_good"
            extracted = safe_extract_zip(good_zip, out_good, allowed_suffixes=(".png",))
            self.assertEqual(len(extracted), 2)
            self.assertTrue((out_good / "00001.png").is_file())
            self.assertTrue((out_good / "frames" / "00002.png").is_file())


if __name__ == "__main__":
    unittest.main()
