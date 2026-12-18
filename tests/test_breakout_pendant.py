import io
from pathlib import Path
import tempfile
import unittest
import zipfile

import numpy as np
from PIL import Image, ImageDraw

from toolkit.image_ops import (
    assemble_modular_pendant,
    check_pendant_breakout_effect,
    check_pendant_clipping_defect,
    export_bubble_pendant,
    export_cover_pendant,
    prepare_pendant_from_raw,
    split_layered_shaped_master,
)
from toolkit.preview_ops import render_chat_bubble_scene
from toolkit.specs import BUBBLE_PENDANT_FORBIDDEN_RECT, BUBBLE_PENDANT_SIZE, COVER_PENDANT_SIZE, COVER_SIZE
from toolkit.validator import validate_asset


class BreakoutPendantTests(unittest.TestCase):
    def setUp(self) -> None:
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.root = Path(temp_dir.name)

    def save(self, image: Image.Image, name: str) -> Path:
        path = self.root / name
        image.save(path)
        return path

    def assert_crosses_top(self, path: Path, asset_type: str, min_depth: int, min_bottom: int) -> dict:
        result = validate_asset(path, asset_type)
        self.assertTrue(result["passed"], result)
        check = result["meta"]["breakout_check"]
        self.assertGreaterEqual(check["top_protrude_px"], min_depth)
        with Image.open(path) as image:
            bbox = image.convert("RGBA").getchannel("A").point(lambda a: 255 if a > 45 else 0).getbbox()
        self.assertGreaterEqual(bbox[3], min_bottom)
        return check

    def test_flat_cover_ornament_crosses_top_after_prep(self) -> None:
        ornament = Image.new("RGBA", (630, 180))
        draw = ImageDraw.Draw(ornament)
        for x in range(0, 630, 90):
            draw.ellipse((x, 0, x + 89, 66), fill="#ffe2b4")
            draw.polygon([(x, 33), (x + 89, 33), (x + 45, 179)], fill="#ffe2b4")

        fake = Image.new("RGBA", COVER_PENDANT_SIZE)
        fake.alpha_composite(ornament, (211, 150))
        result = validate_asset(self.save(fake, "inside_card.png"), "cover_pendant")
        self.assertFalse(result["passed"])
        self.assertTrue(any("假破框" in error and "prep-pendant" in error for error in result["errors"]))
        self.assertEqual(result["meta"]["breakout_check"]["outside_card_pct"], 0)

        out = self.root / "seated.png"
        raw = Image.new("RGBA", (670, 220))
        raw.alpha_composite(ornament, (20, 20))
        prep = prepare_pendant_from_raw(self.save(raw, "flags.png"), out, bg_mode="keep", layout="top_center")
        self.assertTrue(prep["passed"], prep)
        check = self.assert_crosses_top(out, "cover_pendant", min_depth=30, min_bottom=124)
        self.assertGreaterEqual(check["outside_card_pct"], 20)

    def test_flat_bubble_ornament_crosses_top_after_prep(self) -> None:
        badge = Image.new("RGBA", (112, 32))
        ImageDraw.Draw(badge).ellipse((0, 0, 111, 31), fill="#d7412a")
        fake = Image.new("RGBA", BUBBLE_PENDANT_SIZE)
        fake.alpha_composite(badge, (248, 62))
        result = validate_asset(self.save(fake, "inside_bubble.png"), "bubble_pendant")
        self.assertFalse(result["passed"])
        self.assertTrue(any("假破框" in error and "bubble_top" in error for error in result["errors"]))

        out = self.root / "bubble.png"
        prep = prepare_pendant_from_raw(
            self.save(badge, "badge.png"), out, pendant_type="bubble", bg_mode="keep", layout="bubble_top",
        )
        self.assertTrue(prep["passed"], prep)
        self.assert_crosses_top(out, "bubble_pendant", min_depth=14, min_bottom=66)

        # Slightly tall 4:5 icon (e.g. cupcake/pet ears) must stay intact instead of getting flat-chopped
        cupcake = Image.new("RGBA", (240, 240))
        cd = ImageDraw.Draw(cupcake)
        cd.ellipse((48, 36, 192, 152), fill="#ffe2dc")
        cd.polygon([(66, 130), (174, 130), (156, 204), (84, 204)], fill="#eb8492")
        out_cup = self.root / "bubble_cupcake.png"
        prep_cup = prepare_pendant_from_raw(
            self.save(cupcake, "cupcake.png"), out_cup, pendant_type="bubble", bg_mode="keep", layout="bubble_top",
        )
        self.assertTrue(prep_cup["passed"], prep_cup)
        self.assert_crosses_top(out_cup, "bubble_pendant", min_depth=30, min_bottom=72)
        with Image.open(out_cup) as cup_im:
            # Lower cupcake cup must still be visible inside y=66..92 (not chopped off at mid-height)
            cup_arr = cup_im.convert("RGBA")
            self.assertGreater(cup_arr.getchannel("A").crop((380, 74, 466, 92)).getextrema()[1], 200)

    def test_very_thin_cover_ornament_can_be_nudged_down(self) -> None:
        ornament = Image.new("RGBA", (900, 53))
        ImageDraw.Draw(ornament).ellipse((10, 10, 889, 42), fill="#ffe2b4")
        src = self.save(ornament, "thin.png")
        base, nudged = self.root / "base.png", self.root / "nudged.png"
        for out, dy in ((base, 0), (nudged, 3)):
            result = prepare_pendant_from_raw(src, out, bg_mode="keep", layout="top_center", dy=dy)
            self.assertTrue(result["passed"], result)
        base_check = self.assert_crosses_top(base, "cover_pendant", min_depth=24, min_bottom=115)
        moved_check = self.assert_crosses_top(nudged, "cover_pendant", min_depth=24, min_bottom=115)
        self.assertEqual(base_check["top_protrude_px"] - moved_check["top_protrude_px"], 3)

    def test_compact_floating_cover_fails_seating_check(self) -> None:
        image = Image.new("RGBA", COVER_PENDANT_SIZE)
        ImageDraw.Draw(image).ellipse((424, 24, 624, 111), fill="#ffe2b4")
        result = validate_asset(self.save(image, "floating.png"), "cover_pendant")
        self.assertTrue(result["meta"]["breakout_check"]["passed"])
        self.assertFalse(result["passed"])
        self.assertTrue(any("悬空" in error and "y=114" in error for error in result["errors"]))

    def test_thin_crown_assembly_crosses_top(self) -> None:
        crown = Image.new("RGBA", (800, 55))
        ImageDraw.Draw(crown).ellipse((0, 0, 799, 54), fill="#ffe2b4")
        out = self.root / "assembled.png"
        result = assemble_modular_pendant(out, top_path=self.save(crown, "crown.png"), bg_mode="keep")
        self.assertTrue(result["passed"], result)
        self.assertGreaterEqual(result["placed"]["top_mid_bottom_y"], 126)
        self.assert_crosses_top(out, "cover_pendant", min_depth=40, min_bottom=126)

    def test_split_short_foreground_stays_joined_to_cover(self) -> None:
        fg = Image.new("RGBA", (280, 75))
        ImageDraw.Draw(fg).ellipse((0, 0, 279, 74), fill="#ffe2b4")
        bg = self.save(Image.new("RGB", COVER_SIZE, "#83172a"), "bg.png")
        split_layered_shaped_master(bg, self.save(fg, "fg.png"), self.root)
        self.assert_crosses_top(self.root / "shaped_cover_pendant.png", "cover_pendant", min_depth=36, min_bottom=138)
        with Image.open(self.root / "shaped_cover.jpg") as cover:
            r, g, b = cover.getpixel((COVER_SIZE[0] // 2, 12))
            self.assertGreater(min(r, g, b), 100)

    def test_export_off_size_artwork_and_reject_empty_input(self) -> None:
        ornament = Image.new("RGBA", (560, 400))
        ImageDraw.Draw(ornament).ellipse((60, 150, 499, 249), fill="#ffe2b4")
        src = self.save(ornament, "off_size.png")
        cover = self.root / "export_cover.png"
        self.assertTrue(export_cover_pendant(src, cover)["passed"])
        self.assert_crosses_top(cover, "cover_pendant", min_depth=36, min_bottom=132)

        icon = Image.new("RGBA", (120, 120))
        ImageDraw.Draw(icon).ellipse((18, 18, 101, 101), fill="#ffe2b4")
        bubble = self.root / "export_bubble.png"
        self.assertTrue(export_bubble_pendant(self.save(icon, "icon.png"), bubble)["passed"])
        self.assert_crosses_top(bubble, "bubble_pendant", min_depth=14, min_bottom=66)

        empty = self.root / "empty_output.png"
        result = export_cover_pendant(self.save(Image.new("RGBA", (100, 100)), "empty.png"), empty)
        self.assertFalse(result["passed"])
        self.assertIn("没有可见像素", result["geometry_error"]["message"])
        self.assertFalse(empty.exists())

    def test_static_gate_uses_visible_pixel_fraction_and_distance(self) -> None:
        cover = Image.new("RGBA", COVER_PENDANT_SIZE)
        draw = ImageDraw.Draw(cover)
        draw.rectangle((200, 97, 299, 196), fill=(255, 0, 0, 255))
        draw.rectangle((200, 0, 299, 70), fill=(255, 0, 0, 45))
        check = check_pendant_breakout_effect(cover)
        self.assertEqual(check["outside_card_pct"], 17)
        self.assertEqual(check["max_protrude_px"], 17)
        self.assertFalse(check["passed"])
        draw.line((200, 96, 299, 96), fill=(255, 0, 0, 255))
        check = check_pendant_breakout_effect(cover)
        self.assertTrue(check["passed"])
        self.assertIn("偏弱", check["warning"])

        cover = Image.new("RGBA", COVER_PENDANT_SIZE)
        draw = ImageDraw.Draw(cover)
        draw.rectangle((200, 114, 299, 213), fill="#ffe2b4")
        draw.line((200, 78, 299, 78), fill="#ffe2b4")
        check = check_pendant_breakout_effect(cover)
        self.assertEqual(check["max_protrude_px"], 36)
        self.assertLess(check["outside_card_pct"], 8)
        self.assertFalse(check["passed"])

    def test_dynamic_gate_blocks_only_when_all_sampled_frames_fail(self) -> None:
        fake = Image.new("RGBA", COVER_PENDANT_SIZE)
        ImageDraw.Draw(fake).ellipse((280, 150, 772, 299), fill="#ffe2b4")
        real = Image.new("RGBA", COVER_PENDANT_SIZE)
        real.alpha_composite(fake.crop((280, 150, 773, 300)), (280, 45))

        with io.BytesIO() as fake_png, io.BytesIO() as real_png:
            fake.save(fake_png, format="PNG")
            real.save(real_png, format="PNG")
            for has_real_frame in (False, True):
                with self.subTest(has_real_frame=has_real_frame):
                    path = self.root / f"seq_{has_real_frame}.zip"
                    with zipfile.ZipFile(path, "w") as archive:
                        for index in range(1, 25):
                            frame = real_png if has_real_frame and index == 1 else fake_png
                            archive.writestr(f"{index:05d}.png", frame.getvalue())
                    result = validate_asset(path, "cover_pendant_seq")
                    check = result["meta"]["breakout_check"]
                    self.assertEqual(len(check["sampled_frames"]), 12)
                    self.assertEqual(len(check["failed_frames"]), 11 if has_real_frame else 12)
                    self.assertEqual(result["passed"], has_real_frame, result)
                    messages = result["warnings"] if has_real_frame else result["errors"]
                    self.assertTrue(any("假破框" in message for message in messages))

    def test_bottom_guillotine_cut_rejected_by_validator(self) -> None:
        # Simulate multiple separate top shapes (left cloud, center cake, right cloud) sliced flat at y=217
        cover = Image.new("RGBA", COVER_PENDANT_SIZE, (0, 0, 0, 0))
        draw = ImageDraw.Draw(cover)
        # Left cloud, swirl, center cake, right swirl, right cloud — all flat-cut at y=217
        for box in (
            (130, 120, 260, 217),
            (295, 135, 340, 217),
            (400, 60, 650, 217),
            (700, 135, 745, 217),
            (780, 120, 910, 217),
        ):
            draw.ellipse((box[0], box[1] - 40, box[2], box[3] + 60), fill=(215, 65, 42, 255))
        # Guillotine everything below y=217 in the top band
        draw.rectangle((120, 218, 933, 340), fill=(0, 0, 0, 0))
        # Add side bars to mimic modular 3-sided frame
        draw.rounded_rectangle((14, 340, 88, 1600), radius=18, fill=(215, 65, 42, 255))
        draw.rounded_rectangle((965, 340, 1039, 1600), radius=18, fill=(215, 65, 42, 255))

        path = self.save(cover, "guillotined_cover.png")
        result = validate_asset(path, "cover_pendant")
        self.assertFalse(result["passed"], result)
        self.assertTrue(any("水平一刀切" in e for e in result["errors"]), result["errors"])

    def test_raw_input_bottom_clipped_blocked_by_assemble_and_prep(self) -> None:
        # Simulate a manually im.crop()'d top band whose foreground slams into the bottom edge y=h-1
        cropped_raw = Image.new("RGB", (900, 260), (0, 0, 0))
        draw = ImageDraw.Draw(cropped_raw)
        draw.ellipse((240, 50, 660, 360), fill=(220, 72, 48))
        draw.ellipse((40, 120, 210, 330), fill=(210, 60, 40))
        draw.ellipse((690, 120, 860, 330), fill=(210, 60, 40))
        raw_p = self.save(cropped_raw, "cropped_raw_top.png")

        asm_res = assemble_modular_pendant(self.root / "asm_bad.png", top_path=raw_p, bg_mode="black")
        self.assertFalse(asm_res["passed"], asm_res)
        self.assertTrue(asm_res.get("raw_input_clipped_errors"), asm_res)
        self.assertIn("底部(", asm_res["raw_input_clipped_errors"][0])

        prep_res = prepare_pendant_from_raw(raw_p, self.root / "prep_bad.png", bg_mode="black", layout="top_center")
        self.assertFalse(prep_res["passed"], prep_res)
        self.assertIn("底部(", prep_res.get("raw_input_clipped_error", ""))

    def test_modular_tall_crown_and_l_corners_anchor_to_card_corner_without_false_floating(self) -> None:
        # Tall centered 3-tier crown (1:1) + thin L-corner + side unit
        crown = Image.new("RGB", (400, 400), (0, 0, 0))
        dc = ImageDraw.Draw(crown)
        dc.ellipse((95, 210, 305, 360), fill=(210, 55, 42))
        dc.ellipse((125, 130, 275, 240), fill=(230, 185, 85))
        dc.ellipse((155, 50, 245, 150), fill=(245, 210, 110))

        corner = Image.new("RGB", (400, 400), (0, 0, 0))
        dl = ImageDraw.Draw(corner)
        dl.rounded_rectangle((40, 40, 340, 125), radius=32, fill=(210, 55, 42))
        dl.rounded_rectangle((40, 40, 125, 350), radius=32, fill=(210, 55, 42))

        side = Image.new("RGB", (300, 400), (0, 0, 0))
        ImageDraw.Draw(side).ellipse((70, 50, 230, 350), fill=(210, 55, 42))

        out = self.root / "modular_tall_crown.png"
        res = assemble_modular_pendant(
            out,
            top_path=self.save(crown, "tall_crown.png"),
            corner_path=self.save(corner, "l_corner.png"),
            side_paths=[self.save(side, "side_unit.png")],
            bg_mode="black",
        )
        self.assertTrue(res["passed"], res)
        self.assertIsNone(res["top_seating_check"]["error"])
        self.assertEqual(res["top_seating_check"]["floating_pct"], 0.0)
        # L-corner must sit over (48, 114) rather than floating at y=8
        self.assertGreaterEqual(res["placed"]["corner_left_bbox"][1], 50)
        self.assertGreaterEqual(res["corner_check"]["left_corner_pct"], 40.0)
        self.assertTrue(validate_asset(out, "cover_pendant")["passed"])

    def test_bubble_bottom_guillotine_rejected_by_validator(self) -> None:
        bubble = Image.new("RGBA", BUBBLE_PENDANT_SIZE, (0, 0, 0, 0))
        draw = ImageDraw.Draw(bubble)
        draw.ellipse((230, 14, 378, 120), fill=(215, 65, 42, 255))
        # Guillotine cut right through the middle at y=72
        draw.rectangle((0, 73, BUBBLE_PENDANT_SIZE[0], BUBBLE_PENDANT_SIZE[1]), fill=(0, 0, 0, 0))
        path = self.save(bubble, "guillotined_bubble.png")
        result = validate_asset(path, "bubble_pendant")
        self.assertFalse(result["passed"], result)
        self.assertTrue(any("底部水平齐切" in e for e in result["errors"]), result["errors"])

    def test_split_shaped_half_pendant_half_cover_relay_seamless_and_passes_validate(self) -> None:
        # Tall 3-tier cake on pure black background -> split half in pendant, half seamlessly onto cover
        cake = Image.new("RGB", (500, 620), (0, 0, 0))
        dc = ImageDraw.Draw(cake)
        dc.ellipse((90, 320, 410, 540), fill=(210, 55, 42))
        dc.ellipse((130, 200, 370, 360), fill=(232, 188, 92))
        dc.ellipse((175, 95, 325, 220), fill=(246, 214, 128))
        dc.rectangle((242, 42, 258, 108), fill=(255, 232, 140))

        corner = Image.new("RGB", (360, 360), (0, 0, 0))
        dl = ImageDraw.Draw(corner)
        dl.rounded_rectangle((36, 36, 310, 120), radius=30, fill=(210, 55, 42))
        dl.rounded_rectangle((36, 36, 120, 316), radius=30, fill=(210, 55, 42))

        side = Image.new("RGB", (260, 340), (0, 0, 0))
        ImageDraw.Draw(side).ellipse((60, 44, 200, 296), fill=(210, 55, 42))

        bg = self.save(Image.new("RGB", COVER_SIZE, "#5e0e18"), "relay_bg.png")
        out_dir = self.root / "relay_out"
        res = split_layered_shaped_master(
            bg,
            self.save(cake, "relay_cake.png"),
            out_dir,
            prefix="cake",
            bg_mode="auto",
            protrude_ratio=0.25,
            seam_feather_px=36,
            corner_path=self.save(corner, "relay_corner.png"),
            side_paths=[self.save(side, "relay_side.png")],
        )
        self.assertTrue(res["passed"], res)
        self.assertTrue(res["relay"]["crossed_forbidden_relay"])
        self.assertEqual(res["relay"]["seam_feather_px"], 36)
        self.assertGreaterEqual(res["relay"]["protrude_above_card_px"], 90)
        self.assertGreaterEqual(res["relay"]["continue_into_cover_px"], 250)
        self.assertIn("animation_hint", res["relay"])
        self.assertGreaterEqual(res["cover_pendant"]["corner_check"]["left_corner_pct"], 40.0)
        # Cover itself must carry the lower cake pixels below cover y=230 (pendant y=344, inside forbidden rect!)
        with Image.open(out_dir / "cake_cover.jpg") as cover:
            r, g, b = cover.getpixel((COVER_SIZE[0] // 2, 240))
            self.assertGreater(r, 150)
        # Pendant must pass strict validate (zero forbidden violation, zero bottom guillotine cliff!)
        val_res = validate_asset(out_dir / "cake_cover_pendant.png", "cover_pendant")
        self.assertTrue(val_res["passed"], val_res)
        self.assertEqual(val_res["errors"], [])

    def test_split_shaped_full_wrap_side_linkage_safe_feather_and_bundle_validate(self) -> None:
        # Wide 3-sided clouds/wings foreground wrapping top + left + right across x=48 / x=1005 into cover
        fg = Image.new("RGB", (1000, 1100), (0, 0, 0))
        d = ImageDraw.Draw(fg)
        # Top arch spanning full width
        for cx in range(140, 880, 90):
            d.ellipse((cx - 85, 50, cx + 85, 250), fill=(224, 72, 46))
        # Left & right thick cloud wings crossing from outer breakout (x=40..180) deep into card interior
        for cy in range(220, 920, 120):
            d.ellipse((40, cy - 75, 240, cy + 75), fill=(232, 185, 86))
            d.ellipse((760, cy - 75, 960, cy + 75), fill=(232, 185, 86))

        bubble_icon = Image.new("RGB", (320, 320), (0, 0, 0))
        ImageDraw.Draw(bubble_icon).ellipse((65, 65, 255, 255), fill=(232, 185, 86))

        bg = self.save(Image.new("RGB", COVER_SIZE, "#4d0b14"), "wrap_bg.png")
        out_dir = self.root / "wrap_out"
        res = split_layered_shaped_master(
            bg,
            self.save(fg, "wrap_fg.png"),
            out_dir,
            prefix="wrap",
            bg_mode="auto",
            layout="full_wrap",
            seam_feather_px=60,  # deliberately larger than 48px card margin; side feather must clamp <=32px!
            bubble_src=self.save(bubble_icon, "wrap_bub_src.png"),
            bubble_out=out_dir / "wrap_bubble_pendant.png",
        )
        self.assertTrue(res["passed"], res)
        self.assertTrue(res["relay"]["side_linked_left"])
        self.assertTrue(res["relay"]["side_linked_right"])
        self.assertEqual(res["relay"]["seam_feather_side_px"], 32)
        self.assertTrue(res["bubble_pendant"]["passed"])

        # Side breakout outside card (x=36 < 48) must stay 100% opaque (never dimmed by seam_feather_px=60!)
        with Image.open(out_dir / "wrap_cover_pendant.png") as pend:
            pa = np.asarray(pend.convert("RGBA"))[:, :, 3]
            self.assertGreaterEqual(int(pa[500, 36]), 240)
            self.assertGreaterEqual(int(pa[500, 1016]), 240)

        # validate_directory must pass and recognize intentional side linkage (no false edge-clipping warning!)
        from toolkit.validator import validate_directory

        bundle = validate_directory(out_dir, short_name="三看联动")
        self.assertTrue(bundle["all_passed"], bundle)
        cover_entry = next(r for r in bundle["results"] if r["meta"]["asset_type"] == "cover")
        self.assertEqual(cover_entry["warnings"], [], cover_entry)

    def test_split_shaped_warns_when_relay_enters_lower_red_flap_zone(self) -> None:
        # Full-height foreground extending down into y>=1202 red flap zone across forbidden center
        fg = Image.new("RGBA", COVER_PENDANT_SIZE, (0, 0, 0, 0))
        d = ImageDraw.Draw(fg)
        d.ellipse((240, 30, 810, 260), fill=(230, 180, 80, 255))
        # Wide lower side clouds crossing x=96 inside y=1220..1500 (behind WeChat's red bottom flap!)
        d.ellipse((20, 1220, 220, 1480), fill=(230, 180, 80, 255))
        d.ellipse((833, 1220, 1033, 1480), fill=(230, 180, 80, 255))

        bg = self.save(Image.new("RGB", COVER_SIZE, "#5e0e18"), "flap_bg.png")
        res = split_layered_shaped_master(bg, self.save(fg, "flap_fg.png"), self.root / "flap_out", prefix="flap")
        self.assertIn("lower_flap_relay_warning", res["relay"])
        self.assertIn("红盖", res["relay"]["lower_flap_relay_warning"])

    def test_bubble_through_dual_breakout_passes_validator(self) -> None:
        # 600x600 circular plate of oranges on white background
        plate = Image.new("RGB", (600, 600), (255, 255, 255))
        dp = ImageDraw.Draw(plate)
        dp.ellipse((60, 70, 540, 550), fill=(242, 236, 224), outline=(190, 145, 95), width=6)
        dp.ellipse((145, 95, 345, 295), fill=(248, 128, 22))
        dp.ellipse((260, 110, 455, 305), fill=(245, 118, 18))
        dp.ellipse((185, 260, 425, 495), fill=(250, 140, 28))
        dp.polygon([(290, 60), (355, 95), (275, 125)], fill=(72, 158, 56))

        out = self.root / "bubble_through.png"
        res = prepare_pendant_from_raw(
            self.save(plate, "plate_white.png"),
            out,
            pendant_type="bubble",
            bg_mode="white",
            layout="bubble_through",
        )
        self.assertTrue(res["passed"], res)
        self.assertTrue(res["dual_breakout"], res)
        self.assertEqual(res["bubble_layout"], "bubble_through")

        val = validate_asset(out, "bubble_pendant")
        self.assertTrue(val["passed"], val)
        self.assertEqual(val["errors"], [], val["errors"])
        self.assertFalse(any("悬空" in w for w in val["warnings"]), val["warnings"])
        bc = val["meta"]["breakout_check"]
        self.assertGreaterEqual(bc["top_protrude_px"], 14)
        self.assertGreaterEqual(bc["bottom_protrude_px"], 14)
        self.assertTrue(bc["dual_breakout"])

        with Image.open(out) as im:
            arr = np.asarray(im.convert("RGBA"))
            fb = BUBBLE_PENDANT_FORBIDDEN_RECT
            forbidden_alpha = arr[fb.y : fb.bottom, fb.x : fb.right, 3]
            self.assertEqual(int(np.count_nonzero(forbidden_alpha > 1)), 0)

    def test_bubble_through_rejects_overly_wide_subject(self) -> None:
        wide = Image.new("RGBA", (900, 300), (0, 0, 0, 0))
        ImageDraw.Draw(wide).ellipse((30, 30, 870, 270), fill=(235, 110, 40, 255))
        out = self.root / "bubble_through_wide.png"
        res = prepare_pendant_from_raw(
            self.save(wide, "wide_banner.png"),
            out,
            pendant_type="bubble",
            bg_mode="keep",
            layout="bubble_through",
        )
        self.assertFalse(res["passed"], res)
        self.assertEqual(res["geometry_error"]["code"], "BUBBLE_THROUGH_TOO_WIDE")
        self.assertFalse(out.exists())

    def test_bubble_wrap_paired_top_and_bottom_ornaments(self) -> None:
        top_orn = Image.new("RGBA", (300, 300), (0, 0, 0, 0))
        ImageDraw.Draw(top_orn).ellipse((50, 50, 250, 250), fill=(242, 96, 48, 255))
        bot_orn = Image.new("RGBA", (300, 300), (0, 0, 0, 0))
        ImageDraw.Draw(bot_orn).ellipse((60, 60, 240, 240), fill=(246, 178, 62, 255))

        out = self.root / "bubble_wrap.png"
        res = prepare_pendant_from_raw(
            self.save(top_orn, "wrap_top.png"),
            out,
            pendant_type="bubble",
            bg_mode="keep",
            layout="bubble_wrap",
            bottom_src_path=self.save(bot_orn, "wrap_bot.png"),
        )
        self.assertTrue(res["passed"], res)
        self.assertTrue(res["dual_breakout"], res)

        with self.assertRaisesRegex(ValueError, "完整底饰"):
            prepare_pendant_from_raw(self.root / "wrap_top.png", self.root / "bad.png",
                                      pendant_type="bubble", bg_mode="keep", layout="bubble_wrap")
        val = validate_asset(out, "bubble_pendant", require_bubble_pair=True)
        self.assertTrue(val["passed"], val)
        self.assertEqual(val["errors"], [], val["errors"])
        self.assertFalse(any("悬空" in w for w in val["warnings"]), val["warnings"])
        bc = val["meta"]["breakout_check"]
        self.assertGreaterEqual(bc["top_protrude_px"], 14)
        self.assertGreaterEqual(bc["bottom_protrude_px"], 14)
        self.assertTrue(bc["dual_breakout"])

    def test_bubble_bottom_band_floating_warning_uses_canvas_y(self) -> None:
        # Seated bottom ornament straddling y=324 (y=314..360 -> local by1=48 < 58; must NOT falsely warn y=60!)
        seated = Image.new("RGBA", BUBBLE_PENDANT_SIZE, (0, 0, 0, 0))
        ImageDraw.Draw(seated).ellipse((180, 314, 300, 360), fill=(240, 120, 42, 255))
        chk_ok = check_pendant_clipping_defect(seated, pendant_type="bubble")
        self.assertTrue(chk_ok["passed"], chk_ok)
        self.assertIsNone(chk_ok["warning"])

        # Floating bottom ornament below y=324 (y=332..378 -> abs_y0=332 > 326) MUST emit bottom-floating warning
        floating = Image.new("RGBA", BUBBLE_PENDANT_SIZE, (0, 0, 0, 0))
        ImageDraw.Draw(floating).ellipse((180, 332, 300, 378), fill=(240, 120, 42, 255))
        chk_warn = check_pendant_clipping_defect(floating, pendant_type="bubble")
        self.assertTrue(chk_warn["passed"], chk_warn)
        self.assertIsNotNone(chk_warn["warning"])
        self.assertIn("y=324", chk_warn["warning"])

    def test_chat_bubble_preview_loupe_shows_bottom_breakout(self) -> None:
        cover = Image.new("RGB", COVER_SIZE, "#7b121c")
        pendant = Image.new("RGBA", BUBBLE_PENDANT_SIZE, (0, 0, 0, 0))
        pd = ImageDraw.Draw(pendant)
        pd.ellipse((180, 14, 300, 88), fill=(245, 130, 35, 255))
        pd.ellipse((180, 314, 300, 376), fill=(30, 235, 60, 255))  # bright green bottom breakout

        scene = render_chat_bubble_scene(cover, pendant, dark_mode=False)
        # Loupe is placed at (81, 920) sized 1080x606; lower half (y=1300..1526) holds the bottom breakout
        loupe_lower = np.asarray(scene.crop((81, 1300, 81 + 1080, 920 + 606)).convert("RGBA"))
        green_hits = int(
            np.count_nonzero((loupe_lower[:, :, 1] > 190) & (loupe_lower[:, :, 0] < 90) & (loupe_lower[:, :, 2] < 110))
        )
        self.assertGreater(green_hits, 200)


if __name__ == "__main__":
    unittest.main()
