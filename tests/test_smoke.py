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
    def test_preview_only_includes_supplied_assets(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            cover = _make_raw_cover(d / "cover.png")
            args = ["preview", "--cover", str(cover), "--out", str(d / "board.png")]
            _, result = _run_cli(args)
            self.assertNotIn("story_scene", result)
            self.assertNotIn("story_fold_compare", result)
            self.assertFalse(list(d.glob("*故事*")))
            for option in ("--story", "--cover-pendant", "--bubble-pendant", "--story-video"):
                with self.subTest(option=option), self.assertRaises((FileNotFoundError, ValueError)):
                    _run_cli(args + [option, str(d / "missing")])

    @unittest.skipUnless(shutil.which("ffmpeg"), "requires ffmpeg")
    def test_flow_does_not_reuse_cover_for_absent_story(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            cover, video = d / "cover.png", d / "flow.mp4"
            Image.new("RGB", COVER_SIZE, "lime").save(cover)
            _, result = _run_cli(["preview-flow", "--cover", str(cover), "--height", "640",
                                  "--out", str(video)])
            self.assertFalse(result["has_story"])
            frame = subprocess.check_output(["ffmpeg", "-v", "error", "-sseof", "-0.4", "-i", str(video),
                                             "-frames:v", "1", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"])
            rgb = np.frombuffer(frame, np.uint8).reshape(-1, 3)
            self.assertGreater(len(rgb), 0)
            self.assertLess(((rgb[:, 1] > 200) & (rgb[:, 2] < 40)).mean(), 0.01)

    @unittest.skipUnless(shutil.which("ffmpeg"), "requires ffmpeg")
    def test_video_story_board_uses_delivered_frame(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            still, video = d / "blue.png", d / "green.mp4"
            Image.new("RGB", STORY_IMAGE_SIZE, "blue").save(still)
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                            "color=c=lime:s=300x500:r=24:d=1", str(video)], check=True)
            args = ["preview", "--cover", str(still), "--story-video", str(video),
                    "--out", str(d / "board.png")]
            for extra in ([], ["--story", str(still)]):
                _, result = _run_cli(args + extra)
                for name in ("story_scene", "story_fold_compare", "board"):
                    with Image.open(result[name]) as image:
                        rgb = np.asarray(image.convert("RGB"))
                        green = (rgb[:, :, 1] > 200) & (rgb[:, :, 2] < 40)
                        self.assertGreater(green.mean(), 0.03, name)

    def test_bubble_check(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            art = _make_raw_cover(d / "cover.png")
            top = _make_clean_bubble_pendant(d / "bubble.png")
            args = ["bubble-check", str(art), str(top), "--out", str(d / "check.png")]
            _, result = _run_cli(args)
            self.assertTrue(result["visual_review_required"])
            with Image.open(d/"check.png") as board:
                self.assertEqual(board.size, (1350,560))
            with self.assertRaisesRegex(ValueError, "顶边和底边"):
                _run_cli(args + ["--pair"])

    def test_main_selection_and_still_continuity(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            a = _make_raw_cover(d/"a.png")
            b = d/"b.png"
            Image.new("RGB", COVER_SIZE, "white").save(b)
            out = d/"board.png"
            _run_cli(["compare", str(a), str(b), "--main-only", "--out", str(out)])
            with Image.open(out) as im:
                self.assertEqual(im.size, (720, 590))
            for still in (a, b):
                _, data = _run_cli(["continuity", str(a), str(still), "--out", str(out)])
                self.assertEqual(bool(data["warnings"]), still == b)
                self.assertTrue(data["visual_review_required"])

    @unittest.skipUnless(shutil.which("ffmpeg"), "requires ffmpeg")
    def test_video_check_uses_real_frames(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            a = _make_raw_cover(d/"a.png")
            video = d/"frozen.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                            "color=c=black:s=360x480:r=12:d=1", str(video)], check=True)
            _, data = _run_cli(["continuity", str(a), str(a), "--video", str(video),
                                "--out", str(d/"board.png")])
            self.assertIn("视频首帧", str(data["warnings"]))
            self.assertIn("变化很小", str(data["warnings"]))
            with Image.open(d/"board.png") as im:
                self.assertEqual(im.size, (1500, 930))

    @unittest.skipUnless(shutil.which("ffmpeg"), "requires ffmpeg")
    def test_aligned_layer_keeps_offset_and_size(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            Image.new("RGB", (540,720), "black").save(d/"bg.png")
            layer = Image.new("RGBA", (540,720))
            ImageDraw.Draw(layer).rectangle((50,80,210,570), fill="white")
            layer.save(d/"layer.png")
            _run_cli(["living-cover", "--bg", str(d/"bg.png"), "--subject", str(d/"layer.png"),
                      "--aligned", "--lighting", "none", "--duration", "1", "--fps", "12",
                      "--out", str(d/"clip.mp4"), "--static-out", str(d/"frame.jpg")])
            with Image.open(d/"frame.jpg") as frame:
                box = frame.convert("L").point(lambda x: 255 if x>128 else 0).getbbox()
                for actual, expected in zip(box, (89,142,374,1014)):
                    self.assertAlmostEqual(actual, expected, delta=4)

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
            (build_bubble_ui_layer(), (750, 384)),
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
            self.assertEqual(len(res["generated_guides"]), 4)
            with Image.open(tmp / "guides" / "guide_cover_957x1278.png") as im:
                self.assertEqual(im.size, COVER_SIZE)
            with Image.open(tmp / "guides" / "guide_cover_pendant_1053x1746.png") as im:
                self.assertEqual(im.size, COVER_PENDANT_SIZE)
            with Image.open(tmp / "guides" / "guide_bubble_pendant_480x384.png") as im:
                self.assertEqual(im.size, BUBBLE_PENDANT_SIZE)
            with Image.open(tmp / "guides" / "guide_story_750x1250.png") as im:
                self.assertEqual(im.size, STORY_IMAGE_SIZE)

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
                self.assertGreaterEqual(len(prompts), 5)
                cov_key = next(k for k in prompts.keys() if k.startswith("1_"))
                self.assertNotIn("黄金透出窗", prompts[cov_key])
                self.assertNotIn("气泡", prompts["A1_主封面完整效果图"])
                story_key = next(k for k in prompts.keys() if k.startswith("4_"))
                self.assertNotIn("灵动岛", prompts[story_key])
                for forbidden_kw in ("截屏", "鼠标手", "播放按钮", "指引箭头", "二维码"):
                    self.assertIn(forbidden_kw, prompts[story_key])
                self.assertIn("6_按蓝图制作与验收", prompts)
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
            c_prev, res_prev = _run_cli(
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
            with Image.open(preview_dir / "suite_board.png") as sb_im:
                self.assertEqual(sb_im.size, (1680, 1740))
                sb_arr = np.asarray(sb_im.convert("RGB"))
                for cy, cx in ((10, 10), (10, 1669), (1729, 10), (1729, 1669)):
                    self.assertGreaterEqual(int(sb_arr[cy, cx].min()), 250)
            self.assertTrue((preview_dir / "suite_board_封面故事页.png").is_file())
            self.assertTrue((preview_dir / "suite_board_封面故事_折叠对比.png").is_file())
            self.assertIn("story_fold_compare", res_prev)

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
            checklist_p = Path(res_pkg["checklist"])
            self.assertTrue(checklist_p.is_file())
            self.assertEqual(checklist_p.parent, tmp)
            self.assertFalse((dist_dir / "提审操作清单.md").exists())
            self.assertEqual(
                sorted(p.name for p in dist_dir.iterdir()),
                sorted(res_pkg["uploaded_files"]),
            )
            self.assertIn("02_封面挂件动态序列帧_ZIP.zip", res_pkg["uploaded_files"])
            self.assertNotIn("02_封面挂件_1053x1746.png", res_pkg["uploaded_files"])
            self.assertIn("test_cover_pendant.png", res_pkg["skipped_superseded_files"])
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
            c_48, r_48 = _run_cli(["validate", str(story_48), "--type", "story_video"])
            self.assertEqual(c_48, 1)
            self.assertFalse(r_48["passed"])
            self.assertTrue(any("44100" in e for e in r_48["errors"]))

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

            # 3. Verify `preview --flow-mp4-out --flow-frame iphone` shortcut works (previewing from build/)
            out_board = tmp / "board.png"
            out_shortcut = tmp / "shortcut_flow_iphone.mp4"
            c3, r3 = _run_cli(
                [
                    "preview",
                    "--cover",
                    str(suite_build / "demo_cover.jpg"),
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

    def test_pendant_zero_edge_clipping_and_detection(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            # 1. Clean thin-border 3-sided cloud frame (~8% side width, top band seated across y=114)
            raw_clouds = Image.new("RGB", (1040, 1600), (0, 0, 0))
            d = ImageDraw.Draw(raw_clouds)
            for cx in range(110, 940, 68):
                d.ellipse((cx - 56, 56, cx + 56, 200), fill=(215, 70, 42), outline=(245, 200, 105), width=4)
            for cy in range(160, 1460, 72):
                d.ellipse((32, cy - 42, 108, cy + 42), fill=(215, 70, 42), outline=(245, 200, 105), width=4)
                d.ellipse((932, cy - 42, 1008, cy + 42), fill=(215, 70, 42), outline=(245, 200, 105), width=4)
            raw_path = tmp / "raw_clouds.png"
            raw_clouds.save(raw_path)

            for layout in ("three_sided", "wings_wrap"):
                out_p = tmp / f"pendant_{layout}.png"
                code, res = _run_cli(
                    [
                        "prep-pendant",
                        str(raw_path),
                        str(out_p),
                        "--type",
                        "cover",
                        "--bg-mode",
                        "black",
                        "--layout",
                        layout,
                    ]
                )
                self.assertEqual(code, 0, f"{layout} failed: {res}")
                self.assertTrue(res["hollow_frame_fitted"])
                self.assertEqual(res["cleared_forbidden_pixels"], 0)
                self.assertTrue(res["clipping_check"]["passed"], f"{layout} clipping check failed: {res}")
                with Image.open(out_p) as im:
                    alpha = np.asarray(im.convert("RGBA"), dtype=np.uint8)[:, :, 3]
                    self.assertEqual(int(np.count_nonzero(alpha[:, 0] > 0)), 0)
                    self.assertEqual(int(np.count_nonzero(alpha[:, -1] > 0)), 0)
                    self.assertEqual(int(np.count_nonzero(alpha[0, :] > 0)), 0)
                    self.assertEqual(int(np.count_nonzero(alpha[-1, :] > 0)), 0)

                c_v, r_v = _run_cli(["validate", str(out_p), "--type", "cover_pendant"])
                self.assertEqual(c_v, 0, f"{layout} validate failed: {r_v}")
                self.assertTrue(r_v["passed"])
                self.assertEqual(r_v["warnings"], [])

            # 1a. Wide-bordered hollow 3-sided frame (15% side width) MUST BE REJECTED instead of squished!
            wide_hollow = Image.new("RGB", (900, 1350), (0, 0, 0))
            dw = ImageDraw.Draw(wide_hollow)
            for cx in range(110, 800, 70):
                dw.ellipse((cx - 58, 55, cx + 58, 195), fill=(215, 70, 42), outline=(245, 200, 105), width=4)
            for cy in range(150, 1220, 82):
                dw.ellipse((45, cy - 55, 180, cy + 55), fill=(215, 70, 42), outline=(245, 200, 105), width=4)
                dw.ellipse((720, cy - 55, 855, cy + 55), fill=(215, 70, 42), outline=(245, 200, 105), width=4)
            wide_hollow_path = tmp / "wide_hollow.png"
            wide_hollow.save(wide_hollow_path)
            wide_out = tmp / "wide_hollow_out.png"
            c_wh, r_wh = _run_cli(
                [
                    "prep-pendant",
                    str(wide_hollow_path),
                    str(wide_out),
                    "--type",
                    "cover",
                    "--bg-mode",
                    "black",
                    "--layout",
                    "three_sided",
                ]
            )
            self.assertEqual(c_wh, 1)
            self.assertFalse(r_wh["passed"])
            self.assertEqual(r_wh["geometry_error"]["code"], "HOLLOW_FRAME_SIDE_TOO_WIDE")

            # 1b. Reusing a wide 3-sided cover pendant for bubble_top MUST BE REJECTED (no flat sliver crop!)
            bubble_from_3s = tmp / "bubble_from_3sided.png"
            c_b3, r_b3 = _run_cli(
                [
                    "prep-pendant",
                    str(tmp / "pendant_three_sided.png"),
                    str(bubble_from_3s),
                    "--type",
                    "bubble",
                    "--bg-mode",
                    "auto",
                    "--layout",
                    "bubble_top",
                ]
            )
            self.assertEqual(c_b3, 1)
            self.assertFalse(r_b3["passed"])
            self.assertEqual(r_b3["geometry_error"]["code"], "BUBBLE_FROM_WIDE_FRAME")

            # 2a. Clipped 3-sided pendant hitting canvas outer edges (x=0 & x=1052) must be rejected
            clipped_outer = Image.new("RGBA", COVER_PENDANT_SIZE, (0, 0, 0, 0))
            dc = ImageDraw.Draw(clipped_outer)
            dc.ellipse((40, 40, 1013, 210), fill=(225, 80, 45, 255))
            dc.rectangle((0, 140, 88, 1620), fill=(225, 80, 45, 255))
            dc.rectangle((965, 140, 1053, 1620), fill=(225, 80, 45, 255))
            clipped_outer_path = tmp / "clipped_outer.png"
            clipped_outer.save(clipped_outer_path)

            c_bad1, r_bad1 = _run_cli(["validate", str(clipped_outer_path), "--type", "cover_pendant"])
            self.assertEqual(c_bad1, 1)
            self.assertFalse(r_bad1["passed"])
            self.assertTrue(any("硬裁切" in e for e in r_bad1["errors"]))

            c_diag, r_diag = _run_cli(
                [
                    "diagnose-pendant",
                    "--type",
                    "cover",
                    "--diag-out",
                    str(tmp / "diag_clipped.png"),
                    str(clipped_outer_path),
                ]
            )
            self.assertEqual(c_diag, 1)
            self.assertFalse(r_diag["passed"])
            self.assertTrue((tmp / "diag_clipped.png").is_file())

            # 2b. Pre-clipped AI raw pendant inset at x=12 & x=1040 (flat vertical cliffs) must also be rejected
            clipped_inset = Image.new("RGBA", COVER_PENDANT_SIZE, (0, 0, 0, 0))
            di = ImageDraw.Draw(clipped_inset)
            di.ellipse((30, 35, 1023, 210), fill=(225, 80, 45, 255))
            di.rectangle((12, 160, 88, 1600), fill=(225, 80, 45, 255))
            di.rectangle((965, 160, 1041, 1600), fill=(225, 80, 45, 255))
            clipped_inset_path = tmp / "clipped_inset.png"
            clipped_inset.save(clipped_inset_path)

            c_bad2, r_bad2 = _run_cli(["validate", str(clipped_inset_path), "--type", "cover_pendant"])
            self.assertEqual(c_bad2, 1)
            self.assertFalse(r_bad2["passed"])
            self.assertTrue(any("平直硬切断面" in e for e in r_bad2["errors"]))

            # 3. export-pendant on non-1053x1746 transparent canvas preserves outer details without cropping
            sq_pend = Image.new("RGBA", (1200, 1200), (0, 0, 0, 0))
            ds = ImageDraw.Draw(sq_pend)
            ds.ellipse((30, 50, 260, 260), fill=(245, 200, 90, 255))
            ds.ellipse((940, 50, 1170, 260), fill=(245, 200, 90, 255))
            ds.ellipse((200, 30, 1000, 220), fill=(255, 220, 130, 255))
            sq_path = tmp / "sq_pend.png"
            sq_pend.save(sq_path)
            out_ep = tmp / "exported_sq_pend.png"
            c_ep, r_ep = _run_cli(["export-pendant", "--type", "cover", str(sq_path), str(out_ep)])
            self.assertEqual(c_ep, 0)
            self.assertTrue(r_ep["clipping_check"]["passed"])
            with Image.open(out_ep) as im:
                self.assertEqual(im.size, COVER_PENDANT_SIZE)
                alpha = np.asarray(im.convert("RGBA"), dtype=np.uint8)[:, :, 3]
                self.assertEqual(int(np.count_nonzero(alpha[:, 0] > 0)), 0)
                self.assertEqual(int(np.count_nonzero(alpha[:, -1] > 0)), 0)

            # 4. split-shaped handles oversized foreground without overflow or clipping
            oversized_fg = Image.new("RGBA", (1400, 2000), (0, 0, 0, 0))
            dof = ImageDraw.Draw(oversized_fg)
            dof.ellipse((80, 40, 1320, 320), fill=(245, 200, 90, 255))
            dof_path = tmp / "oversized_fg.png"
            oversized_fg.save(dof_path)
            raw_bg = _make_raw_cover(tmp / "raw_bg.png")
            c_sp, r_sp = _run_cli(
                [
                    "split-shaped",
                    "--bg",
                    str(raw_bg),
                    "--fg",
                    str(dof_path),
                    "--out-dir",
                    str(tmp / "split_out"),
                    "--prefix",
                    "sp",
                ]
            )
            self.assertEqual(c_sp, 0)
            self.assertTrue(r_sp["cover_pendant"]["clipping_check"]["passed"])
            c_sv, r_sv = _run_cli(["validate", str(tmp / "split_out")])
            self.assertEqual(c_sv, 0, f"split-shaped validate failed: {r_sv}")

    def test_cover_and_story_fit_mode_and_edge_clipping(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)

            # 1. 1:1 artwork with distinct side clouds -> export-cover auto switches to extend
            sq_art = Image.new("RGB", (1024, 1024), (156, 26, 30))
            d1 = ImageDraw.Draw(sq_art)
            d1.ellipse((340, 340, 684, 684), fill=(245, 210, 130))
            d1.ellipse((32, 420, 150, 560), fill=(252, 224, 145))
            d1.ellipse((874, 420, 992, 560), fill=(252, 224, 145))
            sq_path = tmp / "sq_art.png"
            sq_art.save(sq_path)

            cov_auto = tmp / "cov_auto.jpg"
            c_a, r_a = _run_cli(["export-cover", str(sq_path), str(cov_auto)])
            self.assertEqual(c_a, 0)
            self.assertEqual(r_a["fit_mode_used"], "auto->extend")
            self.assertTrue(r_a["crop_prevented"])
            c_va, r_va = _run_cli(["validate", str(cov_auto), "--type", "cover"])
            self.assertEqual(c_va, 0, f"Extended cover validate failed: {r_va}")
            self.assertTrue(r_va["passed"])

            cov_crop = tmp / "cov_crop.jpg"
            c_c, r_c = _run_cli(["export-cover", str(sq_path), str(cov_crop), "--fit-mode", "crop"])
            self.assertEqual(c_c, 0)
            self.assertEqual(r_c["fit_mode_used"], "crop")
            self.assertGreater(r_c["crop_x_pct"], 20.0)
            self.assertIsNotNone(r_c["crop_warning"])

            # 2. 3:4 artwork with side motifs -> export-story auto switches to extend
            cov_art = Image.new("RGB", COVER_SIZE, (148, 24, 28))
            d2 = ImageDraw.Draw(cov_art)
            d2.ellipse((240, 420, 717, 900), fill=(240, 196, 110))
            d2.ellipse((18, 520, 118, 680), fill=(252, 224, 145))
            d2.ellipse((839, 520, 939, 680), fill=(252, 224, 145))
            cov_art_path = tmp / "cov_art.png"
            cov_art.save(cov_art_path)

            story_auto = tmp / "story_auto.jpg"
            c_sa, r_sa = _run_cli(["export-story", str(cov_art_path), str(story_auto)])
            self.assertEqual(c_sa, 0)
            self.assertEqual(r_sa["fit_mode_used"], "auto->extend")
            self.assertTrue(r_sa["crop_prevented"])
            c_vs, r_vs = _run_cli(["validate", str(story_auto), "--type", "story_image"])
            self.assertEqual(c_vs, 0, f"Extended story validate failed: {r_vs}")
            self.assertTrue(r_vs["passed"])

            # 3. White-corner defect on cover must fail validation
            bad_corner_cov = Image.new("RGB", COVER_SIZE, (150, 28, 32))
            dc = ImageDraw.Draw(bad_corner_cov)
            dc.rectangle((0, 0, 14, 14), fill=(255, 255, 255))
            bad_corner_path = tmp / "bad_corner_cover.jpg"
            bad_corner_cov.save(bad_corner_path, quality=95)
            c_bc, r_bc = _run_cli(["validate", str(bad_corner_path), "--type", "cover"])
            self.assertEqual(c_bc, 1)
            self.assertFalse(r_bc["passed"])
            self.assertTrue(any("白角" in e for e in r_bc["errors"]))

            # 4. High-contrast motif sliced at left/right edge triggers advisory warning
            sliced_cov = Image.new("RGB", COVER_SIZE, (145, 24, 28))
            ds = ImageDraw.Draw(sliced_cov)
            for y_pos in range(240, 1020, 64):
                ds.ellipse((-24, y_pos, 32, y_pos + 38), fill=(255, 226, 130))
                ds.ellipse((925, y_pos, 981, y_pos + 38), fill=(255, 226, 130))
            sliced_path = tmp / "sliced_cover.jpg"
            sliced_cov.save(sliced_path, quality=95)
            c_sl, r_sl = _run_cli(["validate", str(sliced_path), "--type", "cover"])
            self.assertEqual(c_sl, 0)
            self.assertTrue(len(r_sl["warnings"]) > 0)

    def test_animated_pendant_zero_frame_clipping(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            # Clean thin-border wing/cloud pendant strictly inside safe outer margins
            raw_clouds = Image.new("RGB", (1040, 1600), (0, 0, 0))
            d = ImageDraw.Draw(raw_clouds)
            for cx in range(110, 940, 68):
                d.ellipse((cx - 56, 56, cx + 56, 200), fill=(240, 195, 85), outline=(255, 235, 160), width=4)
            for cy in range(160, 1460, 72):
                d.ellipse((32, cy - 42, 108, cy + 42), fill=(240, 195, 85), outline=(255, 235, 160), width=4)
                d.ellipse((932, cy - 42, 1008, cy + 42), fill=(240, 195, 85), outline=(255, 235, 160), width=4)
            raw_path = tmp / "raw_wings.png"
            raw_clouds.save(raw_path)
            pend_png = tmp / "pend_wings.png"
            c_pw, r_pw = _run_cli(
                [
                    "prep-pendant",
                    str(raw_path),
                    str(pend_png),
                    "--type",
                    "cover",
                    "--bg-mode",
                    "black",
                    "--layout",
                    "wings_wrap",
                ]
            )
            self.assertEqual(c_pw, 0, f"prep-pendant wings_wrap failed: {r_pw}")

            for motion in ("wing_flap", "swing", "gold_explosion"):
                zpath = tmp / f"anim_{motion}.zip"
                c_a, _ = _run_cli(
                    [
                        "animate-pendant",
                        str(pend_png),
                        str(zpath),
                        "--motion",
                        motion,
                        "--frames",
                        "24",
                    ]
                )
                self.assertEqual(c_a, 0)
                c_v, r_v = _run_cli(["validate", str(zpath), "--type", "cover_pendant_seq"])
                self.assertEqual(c_v, 0, f"{motion} sequence validation failed: {r_v}")
                self.assertTrue(r_v["passed"])

            fw_zip = tmp / "anim_firework.zip"
            c_fw, _ = _run_cli(
                [
                    "animate-pendant",
                    "none",
                    str(fw_zip),
                    "--motion",
                    "firework_burst",
                    "--frames",
                    "24",
                ]
            )
            self.assertEqual(c_fw, 0)
            c_fwv, r_fwv = _run_cli(["validate", str(fw_zip), "--type", "cover_pendant_seq"])
            self.assertEqual(c_fwv, 0, f"firework_burst sequence validation failed: {r_fwv}")
            self.assertTrue(r_fwv["passed"])

            ffmpeg_bin = shutil.which("ffmpeg")
            if ffmpeg_bin:
                wide_mp4 = tmp / "wide_16_9.mp4"
                subprocess.run(
                    [
                        ffmpeg_bin,
                        "-y",
                        "-f",
                        "lavfi",
                        "-i",
                        "color=c=#9A2228:s=1280x720:r=24:d=1.5",
                        "-c:v",
                        "libx264",
                        "-pix_fmt",
                        "yuv420p",
                        str(wide_mp4),
                    ],
                    capture_output=True,
                    check=True,
                )
                out_vid = tmp / "cover_extended.mp4"
                c_tv, r_tv = _run_cli(
                    [
                        "transcode-video",
                        str(wide_mp4),
                        str(out_vid),
                        "--mode",
                        "cover",
                        "--fit-mode",
                        "auto",
                    ]
                )
                self.assertEqual(c_tv, 0)
                self.assertEqual(r_tv["fit_mode_used"], "auto->extend")
                c_tvv, r_tvv = _run_cli(["validate", str(out_vid), "--type", "cover_video"])
                self.assertEqual(c_tvv, 0, f"Extended cover video validation failed: {r_tvv}")
                self.assertTrue(r_tvv["passed"])

    def test_assemble_modular_pendant_and_guardrails(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)

            # 1. Modular 1:1 components on pure black background with generous outer margins
            top_im = Image.new("RGB", (960, 260), (0, 0, 0))
            dt = ImageDraw.Draw(top_im)
            for cx in range(120, 860, 80):
                dt.ellipse((cx - 72, 48, cx + 72, 208), fill=(210, 48, 36), outline=(248, 205, 96), width=5)
            top_p = tmp / "mod_top.png"
            top_im.save(top_p)

            corner_im = Image.new("RGB", (400, 400), (0, 0, 0))
            dc = ImageDraw.Draw(corner_im)
            dc.ellipse((45, 45, 240, 230), fill=(210, 48, 36), outline=(248, 205, 96), width=5)
            dc.ellipse((150, 45, 340, 175), fill=(210, 48, 36), outline=(248, 205, 96), width=5)
            dc.ellipse((45, 150, 175, 340), fill=(210, 48, 36), outline=(248, 205, 96), width=5)
            corner_p = tmp / "mod_corner.png"
            corner_im.save(corner_p)

            side_a = Image.new("RGB", (300, 400), (0, 0, 0))
            dsa = ImageDraw.Draw(side_a)
            dsa.ellipse((65, 50, 235, 350), fill=(210, 48, 36), outline=(248, 205, 96), width=5)
            side_a_p = tmp / "mod_side_a.png"
            side_a.save(side_a_p)

            side_b = Image.new("RGB", (300, 380), (0, 0, 0))
            dsb = ImageDraw.Draw(side_b)
            dsb.ellipse((70, 50, 230, 330), fill=(224, 64, 42), outline=(252, 214, 110), width=5)
            side_b_p = tmp / "mod_side_b.png"
            side_b.save(side_b_p)

            bubble_em = Image.new("RGB", (420, 420), (0, 0, 0))
            dbe = ImageDraw.Draw(bubble_em)
            dbe.ellipse((70, 110, 350, 340), fill=(210, 48, 36), outline=(248, 205, 96), width=6)
            dbe.ellipse((145, 70, 275, 175), fill=(248, 205, 96), outline=(255, 240, 180), width=4)
            bubble_em_p = tmp / "mod_bubble.png"
            bubble_em.save(bubble_em_p)

            cov_out = tmp / "asm_cover_pendant.png"
            bub_out = tmp / "asm_bubble_pendant.png"
            c_asm, r_asm = _run_cli(
                [
                    "assemble-pendant",
                    "--top",
                    str(top_p),
                    "--corner",
                    str(corner_p),
                    "--side",
                    str(side_a_p),
                    "--side",
                    str(side_b_p),
                    "--bubble-src",
                    str(bubble_em_p),
                    "--out",
                    str(cov_out),
                    "--bubble-out",
                    str(bub_out),
                    "--bg-mode",
                    "black",
                ]
            )
            self.assertEqual(c_asm, 0, f"assemble-pendant failed: {r_asm}")
            self.assertTrue(r_asm["passed"])
            self.assertEqual(r_asm["aspect_distortion_max"], 1.0)
            self.assertEqual(r_asm["cleared_forbidden_pixels"], 0)
            self.assertEqual(r_asm["top_seating_check"]["floating_pct"], 0.0)
            self.assertGreaterEqual(r_asm["corner_check"]["left_corner_pct"], 50.0)
            self.assertGreaterEqual(r_asm["corner_check"]["right_corner_pct"], 50.0)

            c_vc, r_vc = _run_cli(["validate", str(cov_out), "--type", "cover_pendant", "--require-three-sides"])
            self.assertEqual(c_vc, 0, f"assembled cover pendant validate failed: {r_vc}")
            self.assertTrue(r_vc["passed"])
            self.assertEqual(r_vc["warnings"], [])

            c_vb, r_vb = _run_cli(["validate", str(bub_out), "--type", "bubble_pendant"])
            self.assertEqual(c_vb, 0, f"assembled bubble pendant validate failed: {r_vb}")
            self.assertTrue(r_vb["passed"])
            self.assertEqual(r_vb["warnings"], [])

            # Animated sequence from modular cover pendant passes with zero clipping
            asm_zip = tmp / "asm_anim.zip"
            c_az, _ = _run_cli(["animate-pendant", str(cov_out), str(asm_zip), "--motion", "sparkle_breathe", "--frames", "24"])
            self.assertEqual(c_az, 0)
            c_vz, r_vz = _run_cli(["validate", str(asm_zip), "--type", "cover_pendant_seq", "--require-three-sides"])
            self.assertEqual(c_vz, 0, f"modular animated zip failed: {r_vz}")
            self.assertTrue(r_vz["passed"])

            with Image.open(cov_out) as art:
                one_side = art.convert("RGBA")
            one_side.paste((0, 0, 0, 0), (1005, 342, 1053, 1650))
            broken = tmp / "missing_right.png"
            one_side.save(broken)
            code, report = _run_cli(["validate", str(broken), "--type", "cover_pendant", "--require-three-sides"])
            self.assertEqual(code, 1)
            self.assertIn("缺少可见破框：右侧", str(report["errors"]))
            with zipfile.ZipFile(asm_zip) as src, zipfile.ZipFile(tmp / "broken.zip", "w") as dst:
                for name in src.namelist():
                    dst.writestr(name, broken.read_bytes() if name == "00002.png" else src.read(name))
            code, report = _run_cli(["validate", str(tmp / "broken.zip"), "--type", "cover_pendant_seq",
                                     "--require-three-sides"])
            self.assertEqual(code, 1)
            self.assertIn("挂件帧 00002.png 缺少可见破框：右侧", str(report["errors"]))

            # 2. Floating top band above y=114 must be rejected by validate
            floating_cov = Image.new("RGBA", COVER_PENDANT_SIZE, (0, 0, 0, 0))
            df = ImageDraw.Draw(floating_cov)
            df.rounded_rectangle((60, 10, 993, 96), radius=24, fill=(215, 65, 42, 255))
            df.rounded_rectangle((14, 18, 90, 1620), radius=24, fill=(215, 65, 42, 255))
            df.rounded_rectangle((963, 18, 1039, 1620), radius=24, fill=(215, 65, 42, 255))
            floating_p = tmp / "floating_top.png"
            floating_cov.save(floating_p)
            c_fl, r_fl = _run_cli(["validate", str(floating_p), "--type", "cover_pendant"])
            self.assertEqual(c_fl, 1)
            self.assertFalse(r_fl["passed"])
            self.assertTrue(any("y=114" in e for e in r_fl["errors"]))

            # 3. Flat-sliver bubble pendant (232x32) must be rejected by validate
            sliver_bub = Image.new("RGBA", BUBBLE_PENDANT_SIZE, (0, 0, 0, 0))
            dsb2 = ImageDraw.Draw(sliver_bub)
            dsb2.rounded_rectangle((180, 62, 412, 94), radius=10, fill=(215, 65, 42, 255))
            sliver_p = tmp / "sliver_bubble.png"
            sliver_bub.save(sliver_p)
            c_sb, r_sb = _run_cli(["validate", str(sliver_p), "--type", "bubble_pendant"])
            self.assertEqual(c_sb, 1)
            self.assertFalse(r_sb["passed"])
            self.assertTrue(any("扁" in e for e in r_sb["errors"]))

    def test_story_compliance_validation_and_package_checklist(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            build_dir = tmp / "build"
            dist_dir = tmp / "dist"
            build_dir.mkdir()
            raw_cover = _make_raw_cover(tmp / "raw_cover.png")

            _run_cli(["export-cover", str(raw_cover), str(build_dir / "demo_cover.jpg")])
            _run_cli(["export-story", str(raw_cover), str(build_dir / "demo_story_1.jpg")])

            # 1. Valid story description passes without inducement warning
            c_ok, r_ok = _run_cli(
                [
                    "validate",
                    str(build_dir),
                    "--short-name",
                    "测试封面",
                    "--story-desc",
                    "讲述原创国潮插画创作灵感",
                ]
            )
            self.assertEqual(c_ok, 0, f"Valid story validation failed: {r_ok}")
            self.assertTrue(r_ok["all_passed"])
            desc_item = next(r for r in r_ok["results"] if r["meta"]["asset_type"] == "story_description")
            self.assertEqual(desc_item["warnings"], [])

            # 2. Inducement keywords in story description trigger hard block and block packaging
            c_blk, r_blk = _run_cli(
                [
                    "validate",
                    str(build_dir),
                    "--short-name",
                    "测试封面",
                    "--story-desc",
                    "点击下方关注领取更多福利",
                ]
            )
            self.assertEqual(c_blk, 1)
            self.assertFalse(r_blk["all_passed"])
            desc_blk_item = next(r for r in r_blk["results"] if r["meta"]["asset_type"] == "story_description")
            self.assertFalse(desc_blk_item["passed"])
            self.assertTrue(any("诱导" in e for e in desc_blk_item["errors"]))
            with self.assertRaises(ValueError):
                _run_cli(
                    [
                        "package",
                        "--source-dir",
                        str(build_dir),
                        "--out-dir",
                        str(dist_dir),
                        "--account",
                        "测试封面",
                        "--story-desc",
                        "点击下方关注领取更多福利",
                    ]
                )

            # 3. Over-length (>40 chars) story description fails validation
            c_long, r_long = _run_cli(
                [
                    "validate",
                    str(build_dir),
                    "--short-name",
                    "测试封面",
                    "--story-desc",
                    "一" * 41,
                ]
            )
            self.assertEqual(c_long, 1)
            self.assertFalse(r_long["all_passed"])

            # 4. Package skips synthetic validation entries and embeds compliance checklist
            c_pkg, res_pkg = _run_cli(
                [
                    "package",
                    "--source-dir",
                    str(build_dir),
                    "--out-dir",
                    str(dist_dir),
                    "--account",
                    "测试封面",
                    "--story-desc",
                    "原创国潮新年祝福",
                ]
            )
            self.assertEqual(c_pkg, 0, f"Package failed: {res_pkg}")
            self.assertFalse((dist_dir / "提审操作清单.md").exists())
            checklist_text = Path(res_pkg["checklist"]).read_text(encoding="utf-8")
            for kw in ("鼠标手", "播放按钮", "指引箭头", "审核通过即锁定", "个人定制", "原创国潮新年祝福"):
                self.assertIn(kw, checklist_text)

            # 5. More than 5 story items fails validation with story_item_count error
            for idx in range(2, 7):
                shutil.copy2(build_dir / "demo_story_1.jpg", build_dir / f"demo_story_{idx}.jpg")
            c_cnt, r_cnt = _run_cli(["validate", str(build_dir), "--short-name", "测试封面"])
            self.assertEqual(c_cnt, 1)
            self.assertFalse(r_cnt["all_passed"])
            self.assertTrue(any(r["meta"]["asset_type"] == "story_item_count" and not r["passed"] for r in r_cnt["results"]))

    def test_video_required_for_dynamic_delivery(self) -> None:
        from toolkit.preview_ops import _load_dynamic_sources
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src = root / "build"
            src.mkdir()
            cover = src / "demo_cover.jpg"
            _run_cli(["export-cover", str(_make_raw_cover(root / "raw.png")), str(cover)])
            for kind in ("cover_pendant", "cover_pendant_seq", "bubble_pendant"):
                with self.assertRaisesRegex(ValueError, "缺少蓝图要求的合格挂件"):
                    _run_cli(["package", "--source-dir", str(src), "--out-dir", str(root / "dist"),
                              "--account", "三看", "--require-asset", kind])
            with self.assertRaisesRegex(ValueError, "主封面 MP4"):
                _run_cli(["package", "--source-dir", str(src), "--out-dir", str(root / "dist"),
                          "--account", "三看", "--require-cover-video"])
            with self.assertRaisesRegex(ValueError, "找不到主封面视频"):
                _load_dynamic_sources(root, cover, src / "missing.mp4", None, None, 48)

    def test_package_dist_upload_only_six_slots_and_dedup(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            build_dir = tmp / "build"
            dist_dir = tmp / "dist"
            dist_static = tmp / "dist_static"
            build_dir.mkdir()

            raw_cover = _make_raw_cover(tmp / "raw_cover.png")
            raw_bp = _make_clean_bubble_pendant(tmp / "raw_bp.png")

            _run_cli(["export-cover", str(raw_cover), str(build_dir / "demo_cover.jpg")])
            _run_cli(["export-pendant", "--type", "bubble", str(raw_bp), str(build_dir / "demo_bubble_pendant.png")])
            _run_cli(["export-story", str(raw_cover), str(build_dir / "demo_story_1.jpg")])
            _run_cli(["export-story", str(raw_cover), str(build_dir / "demo_story_2.jpg")])

            # Logo (200x200 PNG)
            logo_im = Image.new("RGBA", (180, 180), (200, 42, 42, 255))
            logo_im.save(build_dir / "demo_logo.png", format="PNG")

            # Valid PSD proof file (outside build first, then also test auto-discovery inside build)
            ext_psd = tmp / "demo_source.psd"
            ext_psd.write_bytes(b"8BPS\x00\x01" + b"\x00" * 32)

            # Invalid PSD header must fail validation and block package
            bad_psd = tmp / "bad.psd"
            bad_psd.write_bytes(b"NOT_A_PSD_HEADER")
            c_bad, r_bad = _run_cli(["validate", str(bad_psd), "--type", "proof"])
            self.assertEqual(c_bad, 1)
            self.assertFalse(r_bad["passed"])
            with self.assertRaises(ValueError):
                _run_cli(
                    [
                        "package",
                        "--source-dir",
                        str(build_dir),
                        "--out-dir",
                        str(dist_dir),
                        "--account",
                        "测试封面",
                        "--proof",
                        str(bad_psd),
                    ]
                )

            # Stage 1: static-only pendant first -> package puts static 02_封面挂件_1053x1746.png into dist/
            raw_cp = _make_clean_cover_pendant(tmp / "raw_cp.png")
            _run_cli(["export-pendant", "--type", "cover", str(raw_cp), str(build_dir / "demo_cover_pendant.png")])
            c_st1, _ = _run_cli(
                [
                    "package",
                    "--source-dir",
                    str(build_dir),
                    "--out-dir",
                    str(dist_dir),
                    "--account",
                    "测试封面",
                ]
            )
            self.assertEqual(c_st1, 0)
            self.assertTrue((dist_dir / "02_封面挂件_1053x1746.png").is_file())

            # Stage 2: add dynamic cover seq ZIP + dynamic pendant seq ZIP + PSD inside build/
            cover_seq_zip = build_dir / "demo_cover_seq.zip"
            frame_buf = io.BytesIO()
            Image.new("RGB", COVER_SIZE, (158, 28, 32)).save(frame_buf, format="PNG")
            frame_bytes = frame_buf.getvalue()
            with zipfile.ZipFile(cover_seq_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                for i in range(1, 25):
                    zf.writestr(f"{i:05d}.png", frame_bytes)

            _run_cli(
                [
                    "animate-pendant",
                    "none",
                    str(build_dir / "demo_pendant_seq.zip"),
                    "--motion",
                    "firework_burst",
                    "--frames",
                    "24",
                    "--static-out",
                    str(build_dir / "demo_cover_pendant.png"),
                ]
            )

            # Re-package into the SAME dist_dir with external --proof: stale static files must be purged
            c_dyn, r_dyn = _run_cli(
                [
                    "package",
                    "--source-dir",
                    str(build_dir),
                    "--out-dir",
                    str(dist_dir),
                    "--account",
                    "测试封面",
                    "--proof",
                    str(ext_psd),
                ]
            )
            self.assertEqual(c_dyn, 0, f"Dynamic package failed: {r_dyn}")
            self.assertFalse((dist_dir / "提审操作清单.md").exists())
            self.assertTrue(Path(r_dyn["checklist"]).is_file())

            dist_names = sorted(p.name for p in dist_dir.iterdir())
            expected_dyn = sorted(
                [
                    "01_主封面序列帧_ZIP.zip",
                    "02_封面挂件动态序列帧_ZIP.zip",
                    "03_气泡挂件_480x384.png",
                    "04_封面故事_01_750x1250.jpg",
                    "04_封面故事_02_750x1250.jpg",
                    "05_品牌Logo.png",
                    "06_证明材料_demo_source.psd",
                ]
            )
            self.assertEqual(dist_names, expected_dyn)
            self.assertIn("demo_cover.jpg", r_dyn["skipped_superseded_files"])
            self.assertIn("demo_cover_pendant.png", r_dyn["skipped_superseded_files"])

            # Round-trip validation on dist/ must check cover_seq, cover_pendant_seq, and proof
            c_rt, r_rt = _run_cli(["validate", str(dist_dir), "--short-name", "测试封面"])
            self.assertEqual(c_rt, 0, f"dist/ round-trip validate failed: {r_rt}")
            self.assertTrue(r_rt["all_passed"])
            rt_types = {r["meta"]["asset_type"] for r in r_rt["results"]}
            self.assertTrue({"cover_seq", "cover_pendant_seq", "bubble_pendant", "story_image", "logo", "proof"}.issubset(rt_types))

            # Verify --prefer static selects static cover & static pendant instead of dynamic ones
            shutil.copy2(ext_psd, build_dir / "demo_source.psd")
            c_ps, r_ps = _run_cli(
                [
                    "package",
                    "--source-dir",
                    str(build_dir),
                    "--out-dir",
                    str(dist_static),
                    "--account",
                    "测试封面",
                    "--prefer",
                    "static",
                ]
            )
            self.assertEqual(c_ps, 0)
            static_names = sorted(p.name for p in dist_static.iterdir())
            self.assertIn("01_主封面_957x1278.jpg", static_names)
            self.assertIn("02_封面挂件_1053x1746.png", static_names)
            self.assertIn("06_证明材料_demo_source.psd", static_names)
            self.assertNotIn("01_主封面序列帧_ZIP.zip", static_names)
            self.assertNotIn("02_封面挂件动态序列帧_ZIP.zip", static_names)
            self.assertTrue(Path(r_ps["checklist"]).is_file())

            # If ffmpeg is present, verify story_video + story_image yields exact 6 files in dist/
            ffmpeg_bin = shutil.which("ffmpeg")
            if ffmpeg_bin:
                story_mp4 = build_dir / "demo_story_video.mp4"
                subprocess.run(
                    [
                        ffmpeg_bin,
                        "-y",
                        "-f",
                        "lavfi",
                        "-i",
                        "color=c=#7A1820:s=750x1250:r=24:d=2.0",
                        "-c:v",
                        "libx264",
                        "-pix_fmt",
                        "yuv420p",
                        "-b:v",
                        "700k",
                        str(story_mp4),
                    ],
                    capture_output=True,
                    check=True,
                )
                c_six, r_six = _run_cli(
                    [
                        "package",
                        "--source-dir",
                        str(build_dir),
                        "--out-dir",
                        str(dist_dir),
                        "--account",
                        "测试封面",
                    ]
                )
                self.assertEqual(c_six, 0, f"6-slot dynamic package failed: {r_six}")
                six_names = sorted(p.name for p in dist_dir.iterdir())
                self.assertEqual(
                    six_names,
                    [
                        "01_主封面序列帧_ZIP.zip",
                        "02_封面挂件动态序列帧_ZIP.zip",
                        "03_气泡挂件_480x384.png",
                        "04_封面故事视频_MP4.mp4",
                        "05_品牌Logo.png",
                        "06_证明材料_demo_source.psd",
                    ],
                )
                self.assertEqual(len(six_names), 6)

                # --story-mode all keeps both story video and story images
                dist_mixed = tmp / "dist_mixed"
                c_mix, _ = _run_cli(
                    [
                        "package",
                        "--source-dir",
                        str(build_dir),
                        "--out-dir",
                        str(dist_mixed),
                        "--account",
                        "测试封面",
                        "--story-mode",
                        "all",
                    ]
                )
                self.assertEqual(c_mix, 0)
                mix_names = sorted(p.name for p in dist_mixed.iterdir())
                self.assertIn("04_封面故事视频_MP4.mp4", mix_names)
                self.assertIn("04_封面故事_01_750x1250.jpg", mix_names)
                self.assertIn("04_封面故事_02_750x1250.jpg", mix_names)

    def test_package_does_not_unlink_managed_symlink(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            build_dir = tmp / "build"
            dist_dir = tmp / "dist"
            outside_target = tmp / "outside_logo.png"
            build_dir.mkdir()
            dist_dir.mkdir()

            raw_cover = _make_raw_cover(tmp / "raw_cover.png")
            _run_cli(["export-cover", str(raw_cover), str(build_dir / "demo_cover.jpg")])

            Image.new("RGBA", (120, 120), (180, 30, 30, 255)).save(outside_target, format="PNG")
            outside_bytes = outside_target.read_bytes()

            symlink_path = dist_dir / "05_品牌Logo_link.png"
            try:
                symlink_path.symlink_to(outside_target)
            except OSError:
                self.skipTest("Platform does not permit creating symlinks")

            code, payload = _run_cli(
                [
                    "package",
                    "--source-dir",
                    str(build_dir),
                    "--out-dir",
                    str(dist_dir),
                    "--account",
                    "测试封面",
                ]
            )
            self.assertEqual(code, 0, f"Package failed: {payload}")
            self.assertTrue(symlink_path.is_symlink())
            self.assertEqual(symlink_path.resolve(), outside_target.resolve())
            self.assertEqual(outside_target.read_bytes(), outside_bytes)

    def test_bubble_left_solid_right_transparent_gradient(self) -> None:
        from toolkit.ui_procedural import build_bubble_composite_canvas, build_bubble_ui_layer

        ui_arr = np.asarray(build_bubble_ui_layer(greeting="恭喜发财", short_name="三看"))
        self.assertEqual(ui_arr.shape, (384, 750, 4))
        # Left x in [0%, 22%] (avoiding icon at y=91..225 and "红包" at y=256..288): alpha > 240
        left_alpha = ui_arr[68:88, 12:165, 3]
        self.assertGreater(int(left_alpha.min()), 240)
        # No white divider line at y=258 in left solid strip
        self.assertLess(int(ui_arr[258, 16, 2]), 70)

        # Far-right x in [88%, 99%] (avoiding bottom text): 2D diagonal scrim alpha in ~58..105
        right_alpha = ui_arr[135:235, 675:742, 3]
        self.assertGreaterEqual(int(right_alpha.min()), 55)
        self.assertLessEqual(int(right_alpha.max()), 108)

        # 97.7%-width right cover bleed-through vs 3.4% solid #FA9D3B left strip
        blue_cover = Image.new("RGB", COVER_SIZE, (20, 80, 240))
        comp = np.asarray(build_bubble_composite_canvas(blue_cover, greeting="恭喜发财"))
        self.assertEqual(comp.shape, (384, 750, 4))
        # Left pure orange strip (x=14, y=230): #FA9D3B
        self.assertGreater(int(comp[230, 14, 0]), 240)
        self.assertLess(int(comp[230, 14, 2]), 70)
        # Right cover bleed-through area (x=640, y=215): blue channel strongly shines through
        self.assertGreater(int(comp[215, 640, 2]), 130)

    def test_story_fold_compare_scene_and_repo_guides(self) -> None:
        from toolkit.preview_ops import render_story_fold_compare_scene

        story = Image.new("RGB", STORY_IMAGE_SIZE, (220, 40, 40))
        sd = ImageDraw.Draw(story)
        # Top 0%..19.7% (y=0..246) green -> hidden on left collapsed phone, visible on right expanded phone
        sd.rectangle((0, 0, STORY_IMAGE_SIZE[0], 246), fill=(40, 220, 60))
        cmp_img = render_story_fold_compare_scene(
            story,
            sender_name="三看测试",
            greeting="恭喜发财，大吉大利",
            short_name="三看封面",
        )
        self.assertEqual(cmp_img.mode, "RGBA")
        self.assertEqual(cmp_img.size, (1242, 1344))

        arr = np.asarray(cmp_img)
        # Left phone (x=58..594) top story area (~y=230..290) shows RED (19.7% top green scrolled past top)
        left_top_px = arr[240:280, 180:280, :3].mean(axis=(0, 1))
        self.assertGreater(float(left_top_px[0]), float(left_top_px[1]) + 80.0)
        # Right phone (x=648..1184) top story area (~y=230..255) shows GREEN (y=0% top revealed)
        right_top_px = arr[230:250, 770:870, :3].mean(axis=(0, 1))
        self.assertGreater(float(right_top_px[1]), float(right_top_px[0]) + 80.0)
        # Top-center notch/island zone (y=158..180, x=860..970 on right, x=270..380 on left) has NO black pill
        right_island_px = arr[158:180, 860:970, :3].mean(axis=(0, 1))
        self.assertGreater(float(right_island_px[1]), float(right_island_px[0]) + 80.0)
        left_island_px = arr[158:180, 270:380, :3].mean(axis=(0, 1))
        self.assertGreater(float(left_island_px[0]), float(left_island_px[1]) + 80.0)
        # Both phones lower detail area shows bright white detail card
        left_lower_rgb = arr[900:1100, 120:200, :3].mean()
        right_lower_rgb = arr[1080:1200, 720:900, :3].mean()
        self.assertGreater(float(left_lower_rgb), 220.0)
        self.assertGreater(float(right_lower_rgb), 200.0)

        # Verify repo assets/guides contains all 4 updated guide PNGs
        guides_dir = ROOT_DIR / "assets" / "guides"
        with Image.open(guides_dir / "guide_cover_957x1278.png") as im:
            self.assertEqual(im.size, COVER_SIZE)
        with Image.open(guides_dir / "guide_story_750x1250.png") as im:
            self.assertEqual(im.size, STORY_IMAGE_SIZE)

    def test_bubble_link_guide_and_bubble_linked_pendant(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            cover_p = tmp / "cover.jpg"
            cov = Image.new("RGB", COVER_SIZE, (235, 195, 210))
            dc = ImageDraw.Draw(cov)
            dc.ellipse((460, 480, 880, 840), fill=(215, 70, 85))
            cov.save(cover_p, quality=92)

            code_g, res_g = _run_cli([
                "bubble-link-guide",
                str(cover_p),
                "--out-dir",
                str(tmp / "guides"),
                "--prefix",
                "demo",
                "--short-name",
                "三看测试",
            ])
            self.assertEqual(code_g, 0, res_g)
            with Image.open(res_g["canvas_480x384"]) as im:
                self.assertEqual(im.size, BUBBLE_PENDANT_SIZE)
            with Image.open(res_g["preview_750x384"]) as im:
                self.assertEqual(im.size, (750, 384))

            # 5:4 HD canvas (960x768) with deliberate left-shifted top motif (x=120..300 -> 480 scale x=60..150)
            # and middle cover pixels inside y=192..624 (which would touch edges before forbidden-zone clearing)
            raw_linked = Image.new("RGBA", (960, 768), (0, 0, 0, 0))
            dr = ImageDraw.Draw(raw_linked)
            dr.ellipse((120, 24, 300, 184), fill=(230, 75, 95, 255))    # y=12..92 in 480x384
            dr.ellipse((560, 628, 760, 752), fill=(65, 175, 95, 255))  # y=314..376 in 480x384
            dr.rectangle((0, 220, 960, 600), fill=(210, 120, 140, 255))  # middle forbidden zone reference
            raw_p = tmp / "linked_raw.png"
            raw_linked.save(raw_p)

            out_p = tmp / "bubble_linked.png"
            code_p, res_p = _run_cli([
                "prep-pendant",
                str(raw_p),
                str(out_p),
                "--type",
                "bubble",
                "--bg-mode",
                "keep",
                "--layout",
                "bubble_linked",
                "--cover",
                str(cover_p),
            ])
            self.assertEqual(code_p, 0, res_p)
            self.assertTrue(res_p["passed"], res_p)
            self.assertEqual(res_p["bubble_layout"], "bubble_linked")
            self.assertTrue(res_p["dual_breakout"])
            self.assertEqual(res_p["linked_cover"]["cover_path"], str(cover_p))

            with Image.open(out_p) as bp:
                self.assertEqual(bp.size, BUBBLE_PENDANT_SIZE)
                arr = np.asarray(bp.convert("RGBA"))
                # Forbidden zone y=96..312 must be completely transparent
                self.assertEqual(int(arr[96:312, :, 3].max()), 0)
                # Top motif must preserve its canvas X alignment (left-shifted around x=60..150, not centered at 278)
                top_xs = np.where(arr[:60, :, 3] > 128)[1]
                self.assertLess(int(top_xs.mean()), 140)

            code_v, res_v = _run_cli(["validate", str(out_p), "--type", "bubble_pendant"])
            self.assertEqual(code_v, 0, res_v)

    def test_bubble_breakout_direct_continuation(self) -> None:
        from toolkit.validator import validate_asset

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            # Construct a 1053x1746 aligned foreground with rounded silhouette inside right golden window
            # (cover x=60%..90%, y=31%..69% -> pendant x=622..909, y=510..996)
            fg = Image.new("RGBA", COVER_PENDANT_SIZE, (0, 0, 0, 0))
            df = ImageDraw.Draw(fg)
            df.ellipse((620, 505, 890, 965), fill=(235, 165, 45, 255), outline=(45, 20, 15, 255), width=6)
            # Rounded cluster of golden beads along bottom protrusion (cover y=65%..69% -> bubble y=332..365)
            for idx in range(6):
                bx = 640 + idx * 42
                df.ellipse((bx, 938, bx + 48, 986), fill=(215, 55, 45, 255), outline=(45, 20, 15, 255), width=3)
            fg_p = tmp / "fg_master_1053x1746.png"
            fg.save(fg_p)

            cov = Image.new("RGB", COVER_SIZE, (230, 80, 65))
            cov.paste(fg.crop((48, 114, 48 + COVER_SIZE[0], 114 + COVER_SIZE[1])), (0, 0), fg.crop((48, 114, 48 + COVER_SIZE[0], 114 + COVER_SIZE[1])))
            cov_p = tmp / "cover.jpg"
            cov.save(cov_p, quality=92)

            out_p = tmp / "bubble_breakout.png"
            code_b, res_b = _run_cli([
                "bubble-breakout",
                str(fg_p),
                str(out_p),
                "--bg-mode",
                "keep",
                "--cover",
                str(cov_p),
                "--short-name",
                "三看测试",
            ])
            self.assertEqual(code_b, 0, res_b)
            self.assertTrue(res_b["passed"], res_b)
            self.assertEqual(res_b["layout"], "bubble_breakout")
            self.assertTrue(res_b["dual_breakout"], res_b)
            self.assertTrue(Path(res_b["preview_750x384"]).is_file())
            self.assertLessEqual(out_p.stat().st_size, 300 * 1024)

            with Image.open(out_p) as bp:
                self.assertEqual(bp.size, BUBBLE_PENDANT_SIZE)
                arr = np.asarray(bp.convert("RGBA"))
                self.assertEqual(int(arr[96:312, :, 3].max()), 0)

            val_res = validate_asset(out_p, "bubble_pendant")
            self.assertTrue(val_res["passed"], val_res)
            self.assertTrue(val_res["meta"]["breakout_check"]["dual_breakout"])


if __name__ == "__main__":
    unittest.main()
