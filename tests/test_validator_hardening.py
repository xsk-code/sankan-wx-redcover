"""Regression tests for validator physical/compliance hardening & self-auth guidance."""

from __future__ import annotations

import io
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from PIL import Image, ImageCms, ImageDraw

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from toolkit.specs import COVER_PENDANT_SIZE, COVER_SIZE, STORY_IMAGE_SIZE  # noqa: E402
from toolkit.validator import (  # noqa: E402
    package_submission_kit,
    render_validation_markdown,
    validate_asset,
    validate_directory,
)


def _make_clean_cover(path: Path) -> Path:
    im = Image.new("RGB", COVER_SIZE, (158, 28, 32))
    d = ImageDraw.Draw(im)
    d.ellipse((210, 440, 747, 980), fill=(224, 62, 48))
    im.save(path, format="JPEG", quality=92)
    return path


class ValidatorHardeningTests(unittest.TestCase):
    def test_delivery_requires_exact_modules(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "src"
            src.mkdir()
            _make_clean_cover(src / "my_cover.jpg")
            for asset in ("story_video", "story_image", "cover_video", "bubble_pendant", "cover_pendant_seq"):
                self.assertFalse(validate_directory(src, exact_assets=["cover", asset])["all_passed"])
            with self.assertRaises(ValueError):
                package_submission_kit(src, Path(td)/"out", "测试", required_assets=["cover", "story_image"], exact_assets=True)
            Image.new("RGB", STORY_IMAGE_SIZE, "white").save(src / "my_story.jpg")
            self.assertTrue(validate_directory(src, exact_assets=["cover", "story_image"])["all_passed"])
            package_submission_kit(src, Path(td)/"out", "测试", required_assets=["cover"], exact_assets=True)
            self.assertEqual(len(list((Path(td)/"out").iterdir())), 1)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "video tools required")
    def test_delivery_motion_and_audio(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td)
            def make(kind, source, audio):
                cmd = ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", source]
                if audio:
                    cmd.extend(["-f", "lavfi", "-i", "sine=d=1:r=44100", "-c:a", "aac"])
                subprocess.run(cmd + ["-c:v", "libx264", "-pix_fmt", "yuv420p",
                                      str(src / f"my_{kind}_video.mp4")], check=True)
            make("cover", "color=s=720x960:r=24:d=1", False)
            self.assertIn("未检测到主封面画面变化", str(validate_directory(src, exact_assets=["cover_video"])))
            make("cover", "testsrc2=s=720x960:r=24:d=1", True)
            self.assertIn("必须移除音轨", str(validate_directory(src, exact_assets=["cover_video"])))
            make("cover", "testsrc2=s=720x960:r=24:d=1", False)
            for audio in (False, True):
                make("story", "color=s=750x1250:r=24:d=1", audio)
                for choice in ("required", "silent"):
                    result = validate_directory(src, exact_assets=["cover_video", "story_video"], story_audio=choice)
                    self.assertEqual(result["all_passed"], audio == (choice=="required"), result)

    def test_sensitive_keywords_hard_block_all_categories(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            build_dir = tmp / "build"
            dist_dir = tmp / "dist"
            build_dir.mkdir()
            _make_clean_cover(build_dir / "demo_cover.jpg")

            blocked_samples = [
                ("诱导引流", "扫码关注领好礼"),
                ("广告绝对化", "销量第一限时抢购"),
                ("金融借贷", "高收益网贷理财"),
                ("医疗医美", "热玛吉玻尿酸微整"),
                ("烟酒营销", "电子烟茅台代购"),
                ("涉赌货币", "人民币图样筹码赌博"),
                ("封建迷信", "算命占卜开光转运符"),
            ]
            for cat, text in blocked_samples:
                with self.subTest(cat=cat, text=text):
                    res = validate_directory(build_dir, short_name="三看封面", story_desc=text)
                    self.assertFalse(res["all_passed"], res)
                    desc_res = next(r for r in res["results"] if r["meta"]["asset_type"] == "story_description")
                    self.assertFalse(desc_res["passed"])
                    self.assertTrue(len(desc_res["errors"]) >= 1)

                    with self.assertRaises(ValueError):
                        package_submission_kit(
                            source_dir=build_dir,
                            out_dir=dist_dir,
                            account_name="三看封面",
                            story_desc=text,
                        )

            short_bad = validate_directory(build_dir, short_name="全网最低")
            self.assertFalse(short_bad["all_passed"])
            short_item = next(r for r in short_bad["results"] if r["meta"]["asset_type"] == "brand_short_name")
            self.assertFalse(short_item["passed"])

    def test_normal_festive_and_borderline_words_no_false_block(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            build_dir = tmp / "build"
            build_dir.mkdir()
            _make_clean_cover(build_dir / "demo_cover.jpg")

            for clean_text in ("财神送福招财进宝", "新年元宝福气满满"):
                res = validate_directory(build_dir, short_name="招财元宝", story_desc=clean_text)
                self.assertTrue(res["all_passed"], res)
                for r in res["results"]:
                    self.assertEqual(r["errors"], [])
                    self.assertEqual(r["warnings"], [])

            for warn_text in ("新年第一份福气", "团圆夜微醺白酒礼"):
                with self.subTest(warn_text=warn_text):
                    res = validate_directory(build_dir, short_name="三看封面", story_desc=warn_text)
                    self.assertTrue(res["all_passed"], res)
                    desc_item = next(r for r in res["results"] if r["meta"]["asset_type"] == "story_description")
                    self.assertEqual(desc_item["errors"], [])
                    self.assertTrue(any("临界复核词" in w for w in desc_item["warnings"]))

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg/ffprobe required")
    def test_cover_video_aspect_ratio_3_4_enforced(self) -> None:
        ffmpeg_bin = shutil.which("ffmpeg")
        assert ffmpeg_bin is not None
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            wide_mp4 = tmp / "wide_16_9.mp4"
            good_mp4 = tmp / "good_3_4.mp4"
            for out_p, size_str in ((wide_mp4, "640x360"), (good_mp4, "720x960")):
                subprocess.run(
                    [
                        ffmpeg_bin,
                        "-y",
                        "-f",
                        "lavfi",
                        "-i",
                        f"color=c=#8A1C24:s={size_str}:r=24:d=2.0",
                        "-c:v",
                        "libx264",
                        "-pix_fmt",
                        "yuv420p",
                        "-b:v",
                        "600k",
                        str(out_p),
                    ],
                    capture_output=True,
                    check=True,
                )

            r_wide = validate_asset(wide_mp4, "cover_video")
            self.assertFalse(r_wide["passed"])
            self.assertTrue(any("3:4" in e for e in r_wide["errors"]))

            r_good = validate_asset(good_mp4, "cover_video")
            self.assertTrue(r_good["passed"], r_good)

    def test_story_image_and_logo_suffix_and_srgb_enforced(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            # Unsupported suffix
            bad_story = tmp / "story.webp"
            Image.new("RGB", STORY_IMAGE_SIZE, (158, 28, 32)).save(bad_story, format="WEBP")
            r_sb = validate_asset(bad_story, "story_image")
            self.assertFalse(r_sb["passed"])
            self.assertTrue(any("PNG/JPG/JPEG" in e for e in r_sb["errors"]))

            bad_logo = tmp / "logo.webp"
            Image.new("RGB", (180, 180), (158, 28, 32)).save(bad_logo, format="WEBP")
            r_lb = validate_asset(bad_logo, "logo")
            self.assertFalse(r_lb["passed"])
            self.assertTrue(any("PNG/JPG/JPEG" in e for e in r_lb["errors"]))

            # Non-sRGB (CMYK)
            cmyk_story = tmp / "story_cmyk.jpg"
            Image.new("CMYK", STORY_IMAGE_SIZE, (10, 90, 80, 0)).save(cmyk_story, format="JPEG")
            r_sc = validate_asset(cmyk_story, "story_image")
            self.assertFalse(r_sc["passed"])
            self.assertTrue(any("sRGB" in e for e in r_sc["errors"]))

            cmyk_logo = tmp / "logo_cmyk.jpg"
            Image.new("CMYK", (180, 180), (10, 90, 80, 0)).save(cmyk_logo, format="JPEG")
            r_lc = validate_asset(cmyk_logo, "logo")
            self.assertFalse(r_lc["passed"])
            self.assertTrue(any("sRGB" in e for e in r_lc["errors"]))

            # Explicit sRGB profile passes cleanly
            srgb_bytes = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
            good_story = tmp / "story_srgb.jpg"
            st_im = Image.new("RGB", STORY_IMAGE_SIZE, (158, 28, 32))
            ImageDraw.Draw(st_im).ellipse((150, 320, 600, 900), fill=(240, 190, 90))
            st_im.save(good_story, format="JPEG", icc_profile=srgb_bytes)
            r_sg = validate_asset(good_story, "story_image")
            self.assertTrue(r_sg["passed"], r_sg)

    def test_wide_bare_corner_pendant_and_seq_hard_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)

            # 1. Full-width arch spanning x=20..1033 (crossing x=48 & x=1005) while leaving card corners (48,114) & (1005,114) bare
            bare_full_im = Image.new("RGBA", COVER_PENDANT_SIZE, (0, 0, 0, 0))
            df0 = ImageDraw.Draw(bare_full_im)
            df0.ellipse((20, 30, 1033, 98), fill=(248, 200, 95, 255))
            bare_full_png = tmp / "bare_full_pendant.png"
            bare_full_im.save(bare_full_png, format="PNG")
            r_bare_full = validate_asset(bare_full_png, "cover_pendant")
            self.assertFalse(r_bare_full["passed"])
            self.assertTrue(any("顶角覆盖稀疏" in e for e in r_bare_full["errors"]))

            # 2. Three-sided frame with side strips yet bare top corners (48,114) & (1005,114)
            bare_frame_im = Image.new("RGBA", COVER_PENDANT_SIZE, (0, 0, 0, 0))
            df = ImageDraw.Draw(bare_frame_im)
            df.ellipse((160, 40, 893, 128), fill=(248, 200, 95, 255))
            df.ellipse((16, 350, 76, 900), fill=(248, 200, 95, 255))
            df.ellipse((977, 350, 1037, 900), fill=(248, 200, 95, 255))
            bare_frame_png = tmp / "bare_frame_pendant.png"
            bare_frame_im.save(bare_frame_png, format="PNG")
            r_bare_frame = validate_asset(bare_frame_png, "cover_pendant")
            self.assertFalse(r_bare_frame["passed"])
            self.assertTrue(any("顶角覆盖稀疏" in e for e in r_bare_frame["errors"]))

            # 3. Same bare-corner 3-sided frame inside a 24-frame dynamic ZIP
            buf = io.BytesIO()
            bare_frame_im.save(buf, format="PNG")
            frame_bytes = buf.getvalue()
            bare_zip = tmp / "bare_seq.zip"
            with zipfile.ZipFile(bare_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                for i in range(1, 25):
                    zf.writestr(f"{i:05d}.png", frame_bytes)
            r_seq = validate_asset(bare_zip, "cover_pendant_seq")
            self.assertFalse(r_seq["passed"])
            self.assertTrue(any("顶角覆盖稀疏" in e for e in r_seq["errors"]))

            # 4. Centered wide top_center banner (x=150..900, no sides, not reaching corners) passes with advisory warning
            centered_banner = Image.new("RGBA", COVER_PENDANT_SIZE, (0, 0, 0, 0))
            ImageDraw.Draw(centered_banner).ellipse((150, 45, 900, 165), fill=(248, 200, 95, 255))
            banner_png = tmp / "centered_banner.png"
            centered_banner.save(banner_png, format="PNG")
            r_banner = validate_asset(banner_png, "cover_pendant")
            self.assertTrue(r_banner["passed"], r_banner)
            self.assertTrue(any("居中宽顶饰" in w for w in r_banner["warnings"]))

            # 5. Narrow top-center ornament (span_w=333 <= 530) seated cleanly on y=114 passes cleanly
            narrow_im = Image.new("RGBA", COVER_PENDANT_SIZE, (0, 0, 0, 0))
            ImageDraw.Draw(narrow_im).ellipse((360, 45, 693, 175), fill=(248, 200, 95, 255))
            narrow_png = tmp / "narrow_top_center.png"
            narrow_im.save(narrow_png, format="PNG")
            r_narrow = validate_asset(narrow_png, "cover_pendant")
            self.assertTrue(r_narrow["passed"], r_narrow)

    def test_missing_or_corrupt_ffprobe_blocks_video_validation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            fake_mp4 = tmp / "dummy.mp4"
            fake_mp4.write_bytes(b"corrupt_mp4_bytes_not_valid")
            cover_jpg = _make_clean_cover(tmp / "cover.jpg")

            with patch("toolkit.validator.shutil.which", return_value=None):
                r_cv = validate_asset(fake_mp4, "cover_video")
                self.assertFalse(r_cv["passed"])
                self.assertTrue(any("ffprobe" in e for e in r_cv["errors"]))

                r_sv = validate_asset(fake_mp4, "story_video")
                self.assertFalse(r_sv["passed"])
                self.assertTrue(any("ffprobe" in e for e in r_sv["errors"]))

                # Static cover validation continues working without ffprobe
                r_static = validate_asset(cover_jpg, "cover")
                self.assertTrue(r_static["passed"], r_static)

            if shutil.which("ffprobe"):
                r_corrupt = validate_asset(fake_mp4, "cover_video")
                self.assertFalse(r_corrupt["passed"])
                self.assertTrue(any("ffprobe" in e for e in r_corrupt["errors"]))

    def test_psd_proof_warning_and_checklist_guidance(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            build_dir = tmp / "build"
            dist_dir = tmp / "dist"
            build_dir.mkdir()
            _make_clean_cover(build_dir / "demo_cover.jpg")

            psd_file = tmp / "original_layers.psd"
            psd_file.write_bytes(b"8BPS\x00\x01" + b"\x00" * 32)
            r_psd = validate_asset(psd_file, "proof")
            self.assertTrue(r_psd["passed"], r_psd)
            self.assertTrue(any(".psd" in w and "PDF" in w for w in r_psd["warnings"]))

            rep = validate_directory(build_dir, short_name="三看封面")
            md_rep = render_validation_markdown(rep)
            self.assertIn("机检边界与人工终检提示", md_rep)

            pkg = package_submission_kit(
                source_dir=build_dir,
                out_dir=dist_dir,
                account_name="三看封面",
                proof_files=[psd_file],
            )
            checklist_txt = Path(pkg["checklist"]).read_text(encoding="utf-8")
            for kw in ("本人授本人", "个人原创声明", "防伪水印", ".psd", "机检边界"):
                self.assertIn(kw, checklist_txt)
            self.assertNotIn("\u5c0f\u7ea2\u4e66", checklist_txt)


if __name__ == "__main__":
    unittest.main()
