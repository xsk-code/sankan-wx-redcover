import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from toolkit import blueprint_ops, image_ops, validator
from toolkit.specs import BUBBLE_PENDANT_FORBIDDEN_RECT


class QualityDefaults(unittest.TestCase):
    def test_blueprint_uses_originals(self):
        bp = blueprint_ops.resolve_blueprint(mascot="纸船", short_name="测试封面")
        cmds = [x["command"] for x in bp["pipeline_commands"]]
        for cmd in cmds:
            if "quick-video " in cmd or "sync-motion " in cmd:
                self.assertNotIn(".jpg", cmd)
            if " package " in cmd:
                self.assertIn("--hd", cmd)
        self.assertIn("3840", str(bp))

    def test_master_and_alpha(self):
        original = Image.new("RGB", (3000, 4000))
        self.assertIs(image_ops._working_master(original), original)
        self.assertEqual(image_ops._working_master(Image.new("RGB", (30, 40))).size, (2880, 3840))
        layer = Image.new("RGBA", (480, 384))
        layer.putpixel((50, 96), (1, 2, 3, 1))
        self.assertEqual(validator._count_forbidden_violations(layer, BUBBLE_PENDANT_FORBIDDEN_RECT, tolerance=0), 1)

    def test_package_rechecks_bytes_before_delivery(self):
        with tempfile.TemporaryDirectory() as root:
            source = Path(root)
            Image.new("RGB", (957, 1278)).save(source / "my_cover.jpg")
            dist = source / "dist"
            with patch("toolkit.validator.shutil.copy2", side_effect=lambda a,b: b.write_bytes(b"invalid")):
                with self.assertRaisesRegex(ValueError, "复检"):
                    validator.package_submission_kit(source, dist, "测试封面")
            self.assertFalse(list(dist.iterdir()))
            self.assertFalse(list(source.glob(".submission-*")))

    def test_checklist_cannot_replace_asset_or_follow_link(self):
        with tempfile.TemporaryDirectory() as root:
            source = Path(root)
            cover = source / "my_cover.jpg"
            Image.new("RGB", (957, 1278)).save(cover)
            dist = source / "dist"
            before = cover.read_bytes()
            for target in (dist / "extra.md", cover):
                with self.assertRaises(ValueError):
                    validator.package_submission_kit(source, dist, "测试", checklist_out=target)
            link = source / "link.md"
            try:
                link.symlink_to(cover)
            except OSError:
                self.skipTest("Symlinks not supported")
            with self.assertRaises(ValueError):
                validator.package_submission_kit(source, dist, "测试", checklist_out=link)
            self.assertEqual(cover.read_bytes(), before)
