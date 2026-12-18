"""Regression checks for the two layers of the cover workflow."""
import tempfile
import unittest
import zipfile
from io import BytesIO
from pathlib import Path
from PIL import Image, ImageDraw
from toolkit.specs import COVER_SIZE, COVER_PENDANT_SIZE, COVER_PENDANT_FORBIDDEN_RECT, BUBBLE_PENDANT_FORBIDDEN_RECT, COVER_SAFE_SUBJECT
from toolkit.validator import validate_asset, _count_forbidden_violations
from toolkit.blueprint_ops import resolve_blueprint
from toolkit.motion_ops import _prepare_ribbon_wave
from toolkit.interaction import dialog


class AuditTests(unittest.TestCase):
    def test_boundaries(self):
        self.assertEqual(COVER_SAFE_SUBJECT.box, (76,468,881,1088))
        for rect, box in [(COVER_PENDANT_FORBIDDEN_RECT,(96,342,957,1650)),
                          (BUBBLE_PENDANT_FORBIDDEN_RECT,(0,96,480,312))]:
            self.assertEqual(rect.box, box)
            im = Image.new("RGBA", (rect.right+1, rect.bottom+1))
            ImageDraw.Draw(im).rectangle(rect.draw_box, fill="white")
            self.assertEqual(_count_forbidden_violations(im, rect), rect.width*rect.height)
            self.assertEqual(im.getchannel("A").getbbox(), box)
            im.paste((0,0,0,0), box)
            im.putpixel((rect.right,rect.bottom-1), (255,255,255,255))
            im.putpixel((rect.x,rect.y), (0,0,0,1))
            self.assertEqual(_count_forbidden_violations(im, rect), 0)
            im.putpixel((rect.right-1,rect.bottom-1), (0,0,0,2))
            self.assertEqual(_count_forbidden_violations(im, rect), 1)

    def test_text_contrast_warning(self):
        from toolkit.preview_ops import render_candidate_board
        with tempfile.TemporaryDirectory() as td:
            d=Path(td)
            paths=[d/"dark.png",d/"light.png"]
            for path, color in zip(paths, ("black", "white")):
                Image.new("RGB",COVER_SIZE,color).save(path)
            warnings=render_candidate_board(paths,d/"comparison.png",main_only=True)
            self.assertIn("方案 2", str(warnings))
            self.assertNotIn("方案 1", str(warnings))

    def test_wrong_encoding(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"cover.jpg"
            Image.new("RGB", COVER_SIZE, "white").save(p, format="PNG")
            self.assertFalse(validate_asset(p,"cover")["passed"])
            p.write_bytes(b"bad")
            self.assertFalse(validate_asset(p,"cover")["passed"])

    def test_sequence_must_be_fully_clear(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"seq.zip"
            im=Image.new("RGBA", COVER_PENDANT_SIZE)
            ImageDraw.Draw(im).ellipse((320,30,680,190), fill="white")
            raw=BytesIO()
            im.save(raw,format="PNG")
            im.putpixel((956,1649),(0,0,0,1))
            bad=BytesIO()
            im.save(bad,format="PNG")
            with zipfile.ZipFile(p,"w") as z:
                for i in range(1,25):
                    z.writestr(f"{i:05}.png", (bad if i==2 else raw).getvalue())
            result=validate_asset(p,"cover_pendant_seq")
            self.assertFalse(result["passed"])
            self.assertIn("禁区",str(result["errors"]))

    def test_user_art_overrides_preset(self):
        for tier in ("light_dynamic","full_dynamic"):
            bp=resolve_blueprint(mascot="山",style_brief="黑白炭笔",aesthetic="guofeng",craft="render_3d",motion_tier=tier)
            self.assertEqual(bp["prompt_style"],"open")
            self.assertEqual(bp["effective"]["pendant_motion"],"plain_wave")
            cmds=str(bp["pipeline_commands"])
            for token in ("warm_gold","gold_sweep","halo_breath","guofeng_lucky"):
                self.assertNotIn(token,cmds)
        im=Image.new("RGBA",COVER_PENDANT_SIZE)
        ImageDraw.Draw(im).ellipse((250,25,780,190),fill="gray")
        frame=_prepare_ribbon_wave(im,114,8,glint=False)(.2)
        self.assertEqual(frame.getchannel("R").tobytes(), frame.getchannel("B").tobytes())

    def test_known_theme_and_style_only_asks_motion(self):
        q,=dialog("direction",["style"],theme="主题")["questions"]
        self.assertEqual([v["label"] for v in q["options"]],["交给 AI","静态","动态"])
