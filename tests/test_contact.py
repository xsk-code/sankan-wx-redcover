import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from PIL import Image, ImageDraw

from toolkit.image_ops import bubble_visibility, check_pendant_contact, prepare_pendant_from_raw
from toolkit.specs import BUBBLE_PENDANT_SIZE, COVER_PENDANT_SIZE
from toolkit.validator import validate_asset


class ContactTests(unittest.TestCase):
    def test_thread_cannot_support_body_or_hide_second_gap(self):
        layer = Image.new("RGBA", BUBBLE_PENDANT_SIZE)
        draw = ImageDraw.Draw(layer)
        draw.rectangle((320, 20, 420, 57), fill="white")
        draw.rectangle((370, 56, 373, 84), fill="white")
        draw.rectangle((100, 20, 200, 70), fill="white")
        self.assertFalse(check_pendant_contact(layer, "bubble")["passed"])
        draw.rectangle((320, 56, 420, 66), fill="white")
        self.assertTrue(check_pendant_contact(layer, "bubble")["passed"])
        draw.rectangle((310, 325, 400, 350), fill="white")
        self.assertIn("底部", check_pendant_contact(layer, "bubble")["error"])

    def test_all_cover_edges(self):
        for box in [(350, 40, 600, 112), (10, 400, 46, 720),
                    (1006, 430, 1040, 720), (330, 1699, 640, 1730)]:
            layer = Image.new("RGBA", COVER_PENDANT_SIZE)
            ImageDraw.Draw(layer).rectangle(box, fill="white")
            self.assertFalse(check_pendant_contact(layer, "cover")["passed"], box)

    def test_dynamic_gap_identified_by_frame(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "seq.zip"
            with ZipFile(path, "w") as z:
                for i in range(1, 25):
                    layer = Image.new("RGBA", COVER_PENDANT_SIZE)
                    ImageDraw.Draw(layer).rectangle((350, 40, 600, 112 if i == 8 else 180), fill="white")
                    data = BytesIO()
                    layer.save(data, format="PNG")
                    z.writestr(f"{i:05}.png", data.getvalue())
            errors = validate_asset(path, "cover_pendant_seq")["errors"]
            self.assertEqual([e.split()[1] for e in errors if "悬空" in e], ["00008.png"])

    def test_contrast_and_right_priority(self):
        layer = Image.new("RGBA", BUBBLE_PENDANT_SIZE)
        ImageDraw.Draw(layer).rectangle((430, 25, 465, 75), fill="white")
        base = Image.new("RGBA", (750, 384), "white")
        self.assertFalse(bubble_visibility(layer, base, 64)["passed"])
        ImageDraw.Draw(base).rectangle((0, 0, 680, 383), fill="black")
        check = bubble_visibility(layer, base, 64)
        self.assertTrue(check["passed"])
        self.assertGreater(check["shift_left"], 0)
        base.paste("black", (0, 0, 750, 384))
        self.assertEqual(bubble_visibility(layer, base, 64)["shift_left"], 0)

    def test_default_right_seating_preserves_tail(self):
        with TemporaryDirectory() as tmp:
            raw, out = Path(tmp)/"raw.png", Path(tmp)/"out.png"
            layer = Image.new("RGBA", (200, 200))
            d = ImageDraw.Draw(layer)
            d.ellipse((30, 30, 170, 98), fill="white")
            d.rectangle((98, 90, 102, 160), fill="white")
            layer.save(raw)
            result = prepare_pendant_from_raw(raw, out, pendant_type="bubble", bg_mode="keep", layout="bubble_top")
            self.assertTrue(result["passed"], result)
            with Image.open(out) as im:
                bbox = im.convert("RGBA").getbbox()
                self.assertGreaterEqual(bbox[2], 460)
                self.assertLessEqual(bbox[3], 92)
