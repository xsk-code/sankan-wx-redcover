"""
Local simulation of WeChat red packet views:
1. Open-Packet Scene (`拆红包页`, 1242x2688): Procedural UI + optional 1053x1746 Cover Pendant
2. Chat Bubble Scene (`聊天消息气泡页`, 1242x2688): Light or Dark mode + optional 480x384 Bubble Pendant
3. Cover Story Scene (`红包详情封面故事页`, 1242x2688)
4. Suite Overview Board (`四景合一设计看板`, high-res presentation sheet)
5. Live Animated GIF Preview (`动态异形/视频拆红包实机动态 GIF`)
6. High-Definition 1080p MP4 Preview (`高清 1:1 实机拆红包动态视频 MP4`)
"""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import tempfile
from typing import Literal, Optional

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

from .flow_preview import (
    ARC_FULL_RATIO,
    ARC_HALF_RATIO,
    ARC_SAG_RATIO,
    FLOW_FRAME_CHOICES,
    FLOW_PRESET_CHOICES,
    PHONE_H,
    PHONE_W,
    STORY_FOLD_TOP_OFFSET_RATIO,
    _build_arc_mask_and_rim,
    _build_detail_lower_card,
    _composite_with_alpha,
    _draw_home_indicator,
    _make_hud_icon_pack,
    _make_wechat_badge,
    discover_bundle_assets,
    render_full_flow_preview_mp4,
)
from .image_ops import bubble_visibility, load_font, load_rgba
from .specs import (
    BUBBLE_PENDANT_SIZE,
    COVER_PENDANT_SIZE,
    COVER_SIZE,
    STORY_IMAGE_SIZE,
)
from .ui_procedural import (
    BUBBLE_CANVAS_SIZE,
    BUBBLE_CORNER_RADIUS,
    BUBBLE_COVER_DEFAULT_CROP_Y,
    BUBBLE_ORANGE_RGB,
    BUBBLE_PENDANT_POS,
    build_bubble_composite_canvas,
    build_open_bg_layer,
    build_open_packet_ui_layer,
)
from .zip_safety import safe_extract_zip


def _rounded_mask(size: tuple[int, int], radius: int) -> Image.Image:
    mask = Image.new("L", size, 0)
    draw = ImageDraw.Draw(mask)
    draw.rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), radius=radius, fill=255)
    return mask


def _alpha_drop_shadow(rgba_img: Image.Image, opacity: int = 30, blur_radius: int = 16) -> Image.Image:
    """Create a soft neutral ambient drop-shadow layer from any transparent cutout's alpha channel."""
    alpha = rgba_img.convert("RGBA").split()[3]
    arr = (np.asarray(alpha, dtype=np.float32) * (float(opacity) / 255.0)).clip(0, 255).astype(np.uint8)
    sh = Image.new("RGBA", rgba_img.size, (22, 18, 16, 0))
    sh.putalpha(Image.fromarray(arr))
    return sh.filter(ImageFilter.GaussianBlur(radius=blur_radius))


def _compose_open_packet_card(
    cover_img: Image.Image,
    cover_pendant_img: Optional[Image.Image] = None,
    sender_name: Optional[str] = None,
    greeting: Optional[str] = None,
) -> Image.Image:
    """Compose crisp 1053x1746 transparent open-packet card (rounded cover + 1:1 UI + breakout pendant)."""
    sub = Image.new("RGBA", COVER_PENDANT_SIZE, (0, 0, 0, 0))

    cover_fitted = ImageOps.fit(cover_img.convert("RGBA"), COVER_SIZE, method=Image.Resampling.LANCZOS)
    rmask = _rounded_mask(COVER_SIZE, 22)
    cover_masked = Image.new("RGBA", COVER_SIZE, (0, 0, 0, 0))
    cover_masked.paste(cover_fitted, (0, 0), mask=rmask)
    sub.alpha_composite(cover_masked, dest=(48, 114))

    ui_layer = build_open_packet_ui_layer(sender_name=sender_name, greeting=greeting)
    sub.alpha_composite(ui_layer, dest=(0, 0))

    if cover_pendant_img is not None:
        pend = cover_pendant_img.convert("RGBA")
        if pend.size != COVER_PENDANT_SIZE:
            pend = pend.resize(COVER_PENDANT_SIZE, Image.Resampling.LANCZOS)
        sub.alpha_composite(pend, dest=(0, 0))

    return sub


def _bubble_messages(greeting: str) -> tuple[str, str]:
    """Stress-test short and long text while retaining the commission's preview copy."""
    text = greeting.strip() or "恭喜发财，大吉大利"
    return ("送给你", text) if len(text) > 5 else (text, "愿你每天都有好心情")


def render_bubble_check(cover: Path, pendant: Path, output: Path, short_name: str = "",
                        pair: bool = False, greeting: str = "") -> dict:
    """Compare the same final crop with and without each independent ornament."""
    art, layer = load_rgba(cover), load_rgba(pendant)
    if layer.size != BUBBLE_PENDANT_SIZE:
        raise ValueError("需要 480×384 的气泡挂件")
    a = np.asarray(layer.getchannel("A")) >= 64
    if not a[:60].any() or not a[60:96].any() or (pair and (not a[312:324].any() or not a[324:].any())):
        raise ValueError("挂件未跨过指定边缘，请检查独立顶饰和所选底饰")
    board = Image.new("RGB", (1350, 560), "#f4f3ef")
    draw = ImageDraw.Draw(board)
    for col, title in enumerate(("原气泡", "仅挂件", "合成效果")):
        draw.text((225 + col*450, 24), title, font=load_font(20), fill="#422b24", anchor="mm")
    for row, message in enumerate(_bubble_messages(greeting)):
        base = build_bubble_composite_canvas(art, greeting=message, short_name=short_name, dark=bool(row))
        visibility = bubble_visibility(layer, base)
        if not visibility["passed"]:
            raise ValueError(visibility["error"])
        isolated = Image.new("RGBA", base.size)
        isolated.alpha_composite(layer, dest=BUBBLE_PENDANT_POS)
        for col, scene in enumerate((base, isolated, Image.alpha_composite(base, isolated))):
            bg = Image.new("RGBA", base.size, "#202020" if row else "#e3e2df")
            bg.alpha_composite(scene)
            board.paste(bg.resize((440, 225), Image.Resampling.LANCZOS), (5 + col*450, 50 + row*250))
    output.parent.mkdir(parents=True, exist_ok=True)
    board.save(output)
    return {"board": str(output), "visual_review_required": True,
            "check": "单层是否完整，靠右合成后有无细缝、同色隐没、错接或遮挡。若失败仅重做挂件。"}


def render_candidate_board(
    covers: list[Path], output: Path, short_name: str = "",
    bubble_pendant: Optional[Path] = None,
    cover_pendant: Optional[Path] = None,
    *, main_only: bool = False, greeting: str = "",
) -> list[str]:
    """Compare the same artwork under the opening UI and two chat text lengths."""
    if not 1 <= len(covers) <= 4:
        raise ValueError("每张对照板支持 1 至 4 个方案")
    board = Image.new("RGB", (360 * len(covers), 590 if main_only else 938), "#f2f1ee")
    draw = ImageDraw.Draw(board)
    pendant = load_rgba(bubble_pendant) if bubble_pendant else None
    if pendant and pendant.size != BUBBLE_PENDANT_SIZE:
        raise ValueError("请使用 480×384 气泡挂件")
    topper = load_rgba(cover_pendant) if cover_pendant else None
    if topper and topper.size != COVER_PENDANT_SIZE:
        raise ValueError("请使用 1053×1746 封面挂件")
    # Use the actual simulated glyphs, not the brightness of the entire upper third.
    ui = build_open_packet_ui_layer(sender_name=short_name or "好友", greeting=greeting)
    warnings = []
    for i, path in enumerate(covers):
        cover = load_rgba(path)
        fitted = ImageOps.fit(cover, COVER_SIZE, method=Image.Resampling.LANCZOS).convert("L")
        for label, y0, y1 in (("发送者", 320, 414), ("系统文字", 450, 558)):
            box = (48, y0, 48 + COVER_SIZE[0], y1)
            region = np.asarray(ui.crop(box))
            letters = (region[:, :, 3] > 220) & (region[:, :, :3].min(axis=2) > 205)
            backdrop = np.asarray(fitted.crop((0, y0-114, COVER_SIZE[0], y1-114)))
            if letters.any() and (backdrop[letters] > 170).mean() > 0.20:
                warnings.append(f"方案 {i+1} 的{label}下方偏亮，复核白字可读性，优先调整局部明暗")
            if topper and np.any(letters & (np.asarray(topper.crop(box).getchannel("A")) > 64)):
                warnings.append(f"方案 {i+1} 的挂件与{label}重叠，检查遮挡")
        x = 360 * i
        draw.text((x + 180, 30), f"方案 {i + 1}", font=load_font(20), fill="#422b24", anchor="mm")
        card = _compose_open_packet_card(cover, topper, sender_name=short_name or "好友", greeting=greeting)
        card = card.resize((330, 547), Image.Resampling.LANCZOS)
        board.paste(card, (x + 15, 42), card)
        if main_only:
            continue
        for j, message in enumerate(_bubble_messages(greeting)):
            bubble = build_bubble_composite_canvas(cover, greeting=message, short_name=short_name)
            if pendant:
                bubble.alpha_composite(pendant, dest=BUBBLE_PENDANT_POS)
            bubble = bubble.resize((316, 162), Image.Resampling.LANCZOS)
            board.paste(bubble, (x + 22, 594 + 164 * j), bubble)
    output.parent.mkdir(parents=True, exist_ok=True)
    board.save(output)
    return warnings


def render_open_packet_scene(
    cover_img: Image.Image,
    cover_pendant_img: Optional[Image.Image] = None,
    sender_name: Optional[str] = None,
    greeting: Optional[str] = None,
) -> Image.Image:
    """Composite 1242x2688 WeChat Open-Packet preview on authentic soft frosted light backdrop."""
    scene = build_open_bg_layer()
    sub = _compose_open_packet_card(
        cover_img,
        cover_pendant_img=cover_pendant_img,
        sender_name=sender_name,
        greeting=greeting,
    )
    shadow = _alpha_drop_shadow(sub, opacity=34, blur_radius=18)
    scene.alpha_composite(shadow, dest=(94, 481))
    scene.alpha_composite(sub, dest=(94, 471))
    return scene


def render_chat_bubble_scene(
    cover_img: Image.Image,
    bubble_pendant_img: Optional[Image.Image] = None,
    bubble_crop_y_ratio: float = BUBBLE_COVER_DEFAULT_CROP_Y,
    short_name: Optional[str] = None,
    dark_mode: bool = False,
    greeting: Optional[str] = None,
) -> Image.Image:
    """Composite 1242x2688 WeChat Chat Bubble preview (1:1 iOS geometry, Light/Dark mode) + 480x384 Bubble Pendant."""

    bg_col = (17, 17, 19, 255) if dark_mode else (237, 237, 237, 255)
    nav_col = (24, 24, 27, 255) if dark_mode else (237, 237, 237, 255)
    div_col = (46, 46, 50, 255) if dark_mode else (218, 218, 218, 255)
    bar_col = (28, 28, 32, 255) if dark_mode else (247, 247, 247, 255)
    inp_col = (44, 44, 48, 255) if dark_mode else (255, 255, 255, 255)
    nav_txt = (238, 238, 242, 255) if dark_mode else (25, 25, 25, 255)
    time_txt = (156, 156, 162, 255) if dark_mode else (130, 130, 136, 255)
    pill_bg = (255, 255, 255, 22) if dark_mode else (0, 0, 0, 16)

    scene = Image.new("RGBA", (1242, 2688), bg_col)
    s_draw = ImageDraw.Draw(scene)
    s_draw.rectangle((0, 0, 1242, 240), fill=nav_col)
    s_draw.line([(0, 240), (1242, 240)], fill=div_col, width=2)
    s_draw.rectangle((0, 2460, 1242, 2688), fill=bar_col)
    s_draw.line([(0, 2460), (1242, 2460)], fill=div_col, width=2)
    s_draw.rounded_rectangle((180, 2492, 980, 2596), radius=16, fill=inp_col)

    f_nav = load_font(46)
    mode_tag = "深色模式" if dark_mode else "浅色模式"
    s_draw.text((621, 175), f"春节亲友群 · {mode_tag}", font=f_nav, fill=nav_txt, anchor="mm")

    # Centered timestamp pill above bubble (kept clean above loupe crop top y=308)
    pill = Image.new("RGBA", (134, 44), (0, 0, 0, 0))
    ImageDraw.Draw(pill).rounded_rectangle((0, 0, 133, 43), radius=10, fill=pill_bg)
    scene.alpha_composite(pill, dest=(621 - 67, 258))
    s_draw.text((621, 280), "12:35", font=load_font(26), fill=time_txt, anchor="mm")

    # 1:1 iOS layout: bubble canvas (750x384) at (204, 320) -> body x=204..954, y=380..644
    bub_x, bub_canvas_y = 204, 320
    bub_body_y = bub_canvas_y + 60  # 380

    # Left avatar 126x126 at x=38..164, y=381..507 (gap=40px to bubble left edge)
    badge = _make_wechat_badge(126)
    scene.alpha_composite(badge, dest=(38, bub_body_y + 1))

    # Subtle bubble drop shadow
    bshadow = Image.new("RGBA", (1242, 420), (0, 0, 0, 0))
    ImageDraw.Draw(bshadow).rounded_rectangle(
        (bub_x, 70, bub_x + BUBBLE_CANVAS_SIZE[0], 70 + 264),
        radius=BUBBLE_CORNER_RADIUS,
        fill=(0, 0, 0, 22),
    )
    bshadow = bshadow.filter(ImageFilter.GaussianBlur(radius=7))
    scene.alpha_composite(bshadow, dest=(0, bub_body_y - 70))

    # Tail pointer matching real iOS geometry (tip dx=-16, dy=58, base dy=40..81)
    s_draw.polygon(
        [
            (bub_x - 16, bub_body_y + 58),
            (bub_x + 2, bub_body_y + 40),
            (bub_x + 2, bub_body_y + 81),
        ],
        fill=(*BUBBLE_ORANGE_RGB, 255),
    )

    sub = build_bubble_composite_canvas(
        cover_img=cover_img,
        bubble_crop_y_ratio=bubble_crop_y_ratio,
        greeting=(greeting or "恭喜发财，大吉大利").strip(),
        short_name=short_name,
        dark=dark_mode,
    )

    if bubble_pendant_img is not None:
        bp = bubble_pendant_img.convert("RGBA")
        if bp.size != BUBBLE_PENDANT_SIZE:
            bp = bp.resize(BUBBLE_PENDANT_SIZE, Image.Resampling.LANCZOS)
        sub.alpha_composite(bp, dest=BUBBLE_PENDANT_POS)

    scene.alpha_composite(sub, dest=(bub_x, bub_canvas_y))

    # Full-span magnified bubble-pendant inspection loupe covering tail + 750x384 canvas + top/bottom breakout
    if bubble_pendant_img is not None:
        crop_box = (bub_x - 24, bub_canvas_y - 12, bub_x + BUBBLE_CANVAS_SIZE[0] + 16, bub_canvas_y + BUBBLE_CANVAS_SIZE[1] + 12)
        loupe_src = scene.crop(crop_box)
        lw = 1060
        lh = int(round(loupe_src.height * (lw / float(loupe_src.width))))
        loupe_zoom = loupe_src.resize((lw, lh), Image.Resampling.LANCZOS)
        box_x, box_y = (1242 - lw) // 2, 920
        card_fill = (32, 32, 36, 255) if dark_mode else (250, 250, 252, 255)
        border_col = (82, 82, 92, 220) if dark_mode else (200, 202, 210, 235)
        cap_col = (210, 214, 224, 255) if dark_mode else (75, 78, 86, 255)
        s_draw.rounded_rectangle(
            (box_x - 20, box_y - 76, box_x + lw + 20, box_y + lh + 26),
            radius=24,
            fill=card_fill,
            outline=border_col,
            width=3,
        )
        s_draw.text(
            (621, box_y - 38),
            f"气泡挂件全景特写（含上下破框）· 核验完整无切边与边缘去背（{mode_tag}）",
            font=load_font(30),
            fill=cap_col,
            anchor="mm",
        )
        scene.alpha_composite(loupe_zoom, dest=(box_x, box_y))

    return scene


def render_story_scene(
    story_img: Image.Image,
    short_name: Optional[str] = None,
    story_caption: Optional[str] = None,
    sender_name: Optional[str] = None,
    greeting: Optional[str] = None,
    amount: str = "8.88",
    lower_alpha: float = 0.90,
) -> Image.Image:
    """Composite 1242x2688 clean full-bleed Cover Story detail page (white gold-rimmed arc, zero Dynamic Island)."""
    del story_caption
    fitted = ImageOps.fit(story_img.convert("RGBA"), STORY_IMAGE_SIZE, method=Image.Resampling.LANCZOS)
    scaled_story = fitted.resize((PHONE_W, 2070), Image.Resampling.LANCZOS)
    story_np = np.array(scaled_story, dtype=np.float32)

    full_story_np = np.zeros((PHONE_H, PHONE_W, 4), dtype=np.float32)
    full_story_np[:2070, :, :] = story_np

    white_bg = np.full((PHONE_H, PHONE_W, 3), 255.0, dtype=np.float32)
    gold_rim_rgb = np.array([232.0, 200.0, 140.0], dtype=np.float32)
    arc_full_y = PHONE_H * ARC_FULL_RATIO
    sag_px = PHONE_H * ARC_SAG_RATIO
    r_mask, r_rim = _build_arc_mask_and_rim(PHONE_W, PHONE_H, arc_full_y, sag_px, 2.2)
    ra3, rr3 = r_mask[:, :, None], r_rim[:, :, None] * 0.78
    comp_rgb = full_story_np[:, :, :3] * ra3 + white_bg * (1.0 - ra3)
    comp_rgb = comp_rgb * (1.0 - rr3) + gold_rim_rgb[None, None, :] * rr3
    scene = Image.fromarray(np.clip(comp_rgb, 0, 255).astype(np.uint8)).convert("RGBA")

    clean_sender = sender_name.strip() if sender_name and sender_name.strip() else None
    clean_short = short_name.strip()[:8] if short_name and short_name.strip() else None
    disp_greet = (greeting or "恭喜发财，大吉大利").strip() or "恭喜发财，大吉大利"
    sender_initial = (clean_sender or clean_short or "福")[0]

    arc_full_px = int(round(arc_full_y))
    if clean_short:
        draw = ImageDraw.Draw(scene)
        f_sn = load_font(34)
        draw.text((PHONE_W // 2, arc_full_px - 106), clean_short, font=f_sn, fill=(0, 0, 0, 75), anchor="mm")
        draw.text((PHONE_W // 2, arc_full_px - 108), clean_short, font=f_sn, fill=(255, 255, 255, 248), anchor="mm")

    if lower_alpha > 0.02:
        lower_card = _build_detail_lower_card(
            sender_label="预览红包封面",
            greeting=disp_greet,
            amount=amount,
            footer_hint="此界面仅用于预览红包封面",
            preset="review",
            sender_initial=sender_initial,
        )
        _composite_with_alpha(scene, lower_card, dest=(0, arc_full_px + 34), alpha=float(lower_alpha))

    return scene


def render_story_fold_compare_scene(
    story_img: Image.Image,
    sender_name: Optional[str] = None,
    greeting: Optional[str] = None,
    short_name: Optional[str] = None,
    story_caption: Optional[str] = None,
    amount: str = "8.88",
) -> Image.Image:
    """
    Generate a 1242x1344 side-by-side Cover Story inspection image (zero Dynamic Island, light gallery backdrop):
    - Left phone: half-collapsed default detail view (top 19.7% scrolled off, ARC_HALF_RATIO=0.454, gold rim, '⌄')
    - Right phone: full pull-down expanded story view (top from y=0% full-bleed, ARC_FULL_RATIO=0.761, speaker + short_name)
    """
    del story_caption
    fitted = ImageOps.fit(story_img.convert("RGBA"), STORY_IMAGE_SIZE, method=Image.Resampling.LANCZOS)
    scaled_story = fitted.resize((PHONE_W, 2070), Image.Resampling.LANCZOS)
    full_story_np = np.array(scaled_story, dtype=np.float32)

    white_bg = np.full((PHONE_H, PHONE_W, 3), 255.0, dtype=np.float32)
    gold_rim_rgb = np.array([232.0, 200.0, 140.0], dtype=np.float32)
    hud = _make_hud_icon_pack(1.0)
    chev = hud["chevron"]
    cap = hud["capsule"]
    spk = hud["spk_on"]

    clean_sender = sender_name.strip() if sender_name and sender_name.strip() else None
    clean_short = short_name.strip()[:8] if short_name and short_name.strip() else None
    disp_greet = (greeting or "恭喜发财，大吉大利").strip()
    sender_initial = (clean_sender or clean_short or "福")[0]

    lower_card_review = _build_detail_lower_card(
        sender_label="预览红包封面",
        greeting=disp_greet,
        amount=amount,
        footer_hint="此界面仅用于预览红包封面",
        preset="review",
        sender_initial=sender_initial,
    )

    # --- Left phone: true iOS half-collapsed state (top 19.7% cropped up, arc_bottom = 45.4%, zero Dynamic Island) ---
    shift_y = int(round(2070 * STORY_FOLD_TOP_OFFSET_RATIO))
    left_story_np = np.zeros((PHONE_H, PHONE_W, 4), dtype=np.float32)
    vis_slice = full_story_np[shift_y:, :, :]
    copy_h = min(PHONE_H, vis_slice.shape[0])
    left_story_np[:copy_h, :, :] = vis_slice[:copy_h, :, :]

    arc_half_y = PHONE_H * ARC_HALF_RATIO
    sag_px = PHONE_H * ARC_SAG_RATIO
    l_mask, l_rim = _build_arc_mask_and_rim(PHONE_W, PHONE_H, arc_half_y, sag_px, 2.2)
    la3, lr3 = l_mask[:, :, None], l_rim[:, :, None] * 0.78
    l_rgb = left_story_np[:, :, :3] * la3 + white_bg * (1.0 - la3)
    l_rgb = l_rgb * (1.0 - lr3) + gold_rim_rgb[None, None, :] * lr3
    left_phone = Image.fromarray(np.clip(l_rgb, 0, 255).astype(np.uint8)).convert("RGBA")

    arc_half_px = int(round(arc_half_y))
    left_phone.alpha_composite(chev, dest=(38, 128 - chev.height // 2))
    left_phone.alpha_composite(cap, dest=(PHONE_W // 2 - cap.width // 2, arc_half_px - 52 - cap.height // 2))

    ldraw = ImageDraw.Draw(left_phone)
    attr_txt = f"封面来自 视频号 · {clean_short}" if clean_short else "封面来自 微信红包封面"
    ldraw.text(
        (PHONE_W // 2, arc_half_px + 54),
        attr_txt,
        font=load_font(30),
        fill=(136, 138, 144, 255),
        anchor="mm",
    )
    left_phone.alpha_composite(lower_card_review, dest=(0, arc_half_px + 108))
    _draw_home_indicator(left_phone, 1.0, dark_indicator=True)

    # --- Right phone: true iOS expanded state (y=0% top full-bleed, arc_bottom = 76.1%, zero Dynamic Island) ---
    right_story_np = np.zeros((PHONE_H, PHONE_W, 4), dtype=np.float32)
    right_story_np[:2070, :, :] = full_story_np

    arc_full_y = PHONE_H * ARC_FULL_RATIO
    r_mask, r_rim = _build_arc_mask_and_rim(PHONE_W, PHONE_H, arc_full_y, sag_px, 2.2)
    ra3, rr3 = r_mask[:, :, None], r_rim[:, :, None] * 0.78
    r_rgb = right_story_np[:, :, :3] * ra3 + white_bg * (1.0 - ra3)
    r_rgb = r_rgb * (1.0 - rr3) + gold_rim_rgb[None, None, :] * rr3
    right_phone = Image.fromarray(np.clip(r_rgb, 0, 255).astype(np.uint8)).convert("RGBA")

    arc_full_px = int(round(arc_full_y))
    right_phone.alpha_composite(chev, dest=(38, 128 - chev.height // 2))
    right_phone.alpha_composite(spk, dest=(1148 - spk.width // 2, 128 - spk.height // 2))
    if clean_short:
        rdraw = ImageDraw.Draw(right_phone)
        f_sn = load_font(34)
        rdraw.text((PHONE_W // 2, arc_full_px - 106), clean_short, font=f_sn, fill=(0, 0, 0, 75), anchor="mm")
        rdraw.text((PHONE_W // 2, arc_full_px - 108), clean_short, font=f_sn, fill=(255, 255, 255, 248), anchor="mm")
    _composite_with_alpha(right_phone, lower_card_review, dest=(0, arc_full_px + 42), alpha=0.45)
    _draw_home_indicator(right_phone, 1.0, dark_indicator=True)

    board_w, board_h = 1242, 1344
    board = Image.new("RGBA", (board_w, board_h), (246, 246, 248, 255))
    draw = ImageDraw.Draw(board)
    draw.text(
        (board_w // 2, 46),
        "封面故事 · 未下拉折叠态 vs 下拉完整态 自检",
        font=load_font(32),
        fill=(38, 38, 44, 255),
        anchor="mm",
    )

    card_w, card_h = 536, 1160
    margin_x, gap, top_y = 58, 54, 142
    cards = [
        ("未下拉首屏（默认可见）", left_phone),
        ("下拉全屏（完整故事）", right_phone),
    ]
    f_label = load_font(24)
    for idx, (label, phone_img) in enumerate(cards):
        x = margin_x + idx * (card_w + gap)
        # Soft drop shadow
        sh = Image.new("RGBA", (card_w + 40, card_h + 40), (0, 0, 0, 0))
        ImageDraw.Draw(sh).rounded_rectangle((20, 20, card_w + 19, card_h + 19), radius=28, fill=(0, 0, 0, 26))
        sh = sh.filter(ImageFilter.GaussianBlur(radius=14))
        board.alpha_composite(sh, dest=(x - 20, top_y - 14))

        thumb = phone_img.resize((card_w, card_h), Image.Resampling.LANCZOS)
        rmask = _rounded_mask((card_w, card_h), 28)
        card = Image.new("RGBA", (card_w, card_h), (0, 0, 0, 0))
        card.paste(thumb, (0, 0), mask=rmask)
        board.alpha_composite(card, dest=(x, top_y))
        draw.rounded_rectangle((x, top_y, x + card_w, top_y + card_h), radius=28, outline=(206, 209, 216, 255), width=2)
        draw.text((x + card_w // 2, top_y - 26), label, font=f_label, fill=(72, 74, 82, 255), anchor="mm")

    return board


def _build_silver_phone_with_screen(screen_img: Image.Image, outer_w: int = 566, outer_h: int = 1208) -> Image.Image:
    """Build sleek metallic silver bezel-less smartphone frame (zero Dynamic Island) containing `screen_img`."""
    pad = 24
    cw, ch = outer_w + pad * 2, outer_h + pad * 2
    comp = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))

    # Soft studio elevation shadow
    sh = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle((pad, pad, pad + outer_w - 1, pad + outer_h - 1), radius=66, fill=(0, 0, 0, 30))
    sh = sh.filter(ImageFilter.GaussianBlur(radius=16))
    comp.alpha_composite(sh, dest=(0, 8))

    # Subtle vertical silver gradient body (#DFE1E6 -> #C8CCD4)
    yy = np.linspace(0.0, 1.0, outer_h, dtype=np.float32)[:, None]
    r_g = (223.0 - 23.0 * yy).clip(0, 255).astype(np.uint8)
    g_g = (225.0 - 21.0 * yy).clip(0, 255).astype(np.uint8)
    b_g = (230.0 - 18.0 * yy).clip(0, 255).astype(np.uint8)
    shell_rgb = np.dstack([
        np.repeat(r_g, outer_w, axis=1),
        np.repeat(g_g, outer_w, axis=1),
        np.repeat(b_g, outer_w, axis=1),
        np.full((outer_h, outer_w), 255, dtype=np.uint8),
    ])
    shell_mask = _rounded_mask((outer_w, outer_h), 66)
    shell = Image.new("RGBA", (outer_w, outer_h), (0, 0, 0, 0))
    shell.paste(Image.fromarray(shell_rgb), (0, 0), mask=shell_mask)

    sdraw = ImageDraw.Draw(shell)
    # Crisp inner white specular highlight + fine inner bezel
    sdraw.rounded_rectangle((4, 4, outer_w - 5, outer_h - 5), radius=62, outline=(255, 255, 255, 165), width=2)
    sdraw.rounded_rectangle((9, 9, outer_w - 10, outer_h - 10), radius=57, fill=(233, 235, 239, 255))

    inner_x, inner_y = 11, 11
    scr_w, scr_h = outer_w - 22, outer_h - 22  # 544 x 1186
    scr_res = screen_img.convert("RGBA").resize((scr_w, scr_h), Image.Resampling.LANCZOS)
    scr_mask = _rounded_mask((scr_w, scr_h), 55)
    scr_masked = Image.new("RGBA", (scr_w, scr_h), (0, 0, 0, 0))
    scr_masked.paste(scr_res, (0, 0), mask=scr_mask)
    shell.alpha_composite(scr_masked, dest=(inner_x, inner_y))

    comp.alpha_composite(shell, dest=(pad, pad))
    return comp


def _story_video_still(path: Path | str) -> Image.Image:
    """Use the opening frame of the actual story, including externally supplied videos."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise ValueError("预览故事视频需要 ffmpeg")
    if not Path(path).is_file():
        raise ValueError(f"找不到故事视频：{path}")
    w, h = STORY_IMAGE_SIZE
    result = subprocess.run(
        [ffmpeg, "-v", "error", "-i", str(path), "-map", "0:V:0", "-frames:v", "1",
         "-vf", f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}",
         "-pix_fmt", "rgba", "-f", "rawvideo", "-"], capture_output=True,
    )
    if result.returncode or len(result.stdout) != w * h * 4:
        raise ValueError(f"无法读取故事视频首帧：{path}")
    return Image.frombytes("RGBA", (w, h), result.stdout)


def generate_suite_preview_board(
    cover_path: Path | str,
    out_board_path: Path | str,
    cover_pendant_path: Optional[Path | str] = None,
    bubble_pendant_path: Optional[Path | str] = None,
    story_path: Optional[Path | str] = None,
    sender_name: Optional[str] = None,
    greeting: Optional[str] = None,
    short_name: Optional[str] = None,
    chat_theme: Literal["light", "dark", "both"] = "both",
    bubble_crop_y_ratio: float = BUBBLE_COVER_DEFAULT_CROP_Y,
    story_video_path: Optional[Path | str] = None,
) -> dict:
    """Show the opening and chat views, plus a story only when supplied."""
    cover_im = load_rgba(cover_path)
    cp_im = load_rgba(cover_pendant_path) if cover_pendant_path else None
    bp_im = load_rgba(bubble_pendant_path) if bubble_pendant_path else None
    if story_video_path:
        st_im = _story_video_still(story_video_path)
    else:
        st_im = load_rgba(story_path) if story_path else None

    s_open = render_open_packet_scene(cover_im, cp_im, sender_name=sender_name, greeting=greeting)
    s_chat_light = render_chat_bubble_scene(
        cover_im,
        bp_im,
        bubble_crop_y_ratio=bubble_crop_y_ratio,
        short_name=short_name,
        dark_mode=False,
        greeting=greeting,
    )
    s_chat_dark = render_chat_bubble_scene(
        cover_im,
        bp_im,
        bubble_crop_y_ratio=bubble_crop_y_ratio,
        short_name=short_name,
        dark_mode=True,
        greeting=greeting,
    )
    out_board = Path(out_board_path)
    out_board.parent.mkdir(parents=True, exist_ok=True)
    stem = out_board.stem

    open_file = out_board.parent / f"{stem}_拆红包页.png"
    chat_file = out_board.parent / f"{stem}_聊天气泡页.png"
    chat_dark_file = out_board.parent / f"{stem}_聊天气泡深色页.png"
    story_file = out_board.parent / f"{stem}_封面故事页.png"
    story_compare_file = out_board.parent / f"{stem}_封面故事_折叠对比.png"

    s_open.resize((621, 1344), Image.Resampling.LANCZOS).convert("RGB").save(open_file, optimize=True)
    s_chat_light.resize((621, 1344), Image.Resampling.LANCZOS).convert("RGB").save(chat_file, optimize=True)
    if chat_theme in ("dark", "both"):
        s_chat_dark.resize((621, 1344), Image.Resampling.LANCZOS).convert("RGB").save(chat_dark_file, optimize=True)
    phone_scene = s_chat_light if chat_theme == "light" else s_chat_dark
    if st_im is not None:
        phone_scene = render_story_scene(st_im, short_name=short_name, sender_name=sender_name, greeting=greeting)
        phone_scene.resize((621, 1344), Image.Resampling.LANCZOS).convert("RGB").save(story_file, optimize=True)
        compare = render_story_fold_compare_scene(st_im, sender_name=sender_name, greeting=greeting, short_name=short_name)
        compare.convert("RGB").save(story_compare_file, optimize=True)

    # --- Hero 3-in-1 Pure-White Commercial Poster (1680 x 1740) ---
    board_w, board_h = 1680, 1740
    board = Image.new("RGBA", (board_w, board_h), (255, 255, 255, 255))

    # 1. Left Hero Open-Packet Card (1053x1746 * 0.90 -> 948x1572 at (48, 84))
    open_card_raw = _compose_open_packet_card(cover_im, cp_im, sender_name=sender_name, greeting=greeting)
    open_card = open_card_raw.resize((948, 1572), Image.Resampling.LANCZOS)
    open_sh = _alpha_drop_shadow(open_card, opacity=28, blur_radius=18)
    board.alpha_composite(open_sh, dest=(48, 94))
    board.alpha_composite(open_card, dest=(48, 84))

    # 2. Top-Right Floating Bubble + Tail + Pendant (774x384 -> 604x300 at (1030, 102))
    bub_comp = Image.new("RGBA", (BUBBLE_CANVAS_SIZE[0] + 24, BUBBLE_CANVAS_SIZE[1]), (0, 0, 0, 0))
    bdraw = ImageDraw.Draw(bub_comp)
    bdraw.polygon([(8, 118), (26, 100), (26, 141)], fill=(*BUBBLE_ORANGE_RGB, 255))
    bub_body = build_bubble_composite_canvas(
        cover_img=cover_im,
        bubble_crop_y_ratio=bubble_crop_y_ratio,
        greeting=(greeting or "恭喜发财，大吉大利").strip(),
        short_name=short_name,
        dark=False,
    )
    bub_comp.alpha_composite(bub_body, dest=(24, 0))
    if bp_im is not None:
        bp_norm = bp_im.convert("RGBA")
        if bp_norm.size != BUBBLE_PENDANT_SIZE:
            bp_norm = bp_norm.resize(BUBBLE_PENDANT_SIZE, Image.Resampling.LANCZOS)
        bub_comp.alpha_composite(bp_norm, dest=(24 + BUBBLE_PENDANT_POS[0], BUBBLE_PENDANT_POS[1]))
    bub_scaled = bub_comp.resize((604, 300), Image.Resampling.LANCZOS)
    bub_sh = _alpha_drop_shadow(bub_scaled, opacity=26, blur_radius=12)
    board.alpha_composite(bub_sh, dest=(1030, 108))
    board.alpha_composite(bub_scaled, dest=(1030, 102))

    # 3. Bottom-Right Sleek Silver Full-Screen Phone (566x1208 at (1054, 448), bottom-aligned y=1656)
    phone_comp = _build_silver_phone_with_screen(phone_scene, outer_w=566, outer_h=1208)
    board.alpha_composite(phone_comp, dest=(1054 - 24, 448 - 24))

    board.convert("RGB").save(out_board, format="PNG", optimize=True)
    res = {
        "board": str(out_board),
        "open_scene": str(open_file),
        "chat_scene_light": str(chat_file),
    }
    if st_im is not None:
        res["story_scene"] = str(story_file)
        res["story_fold_compare"] = str(story_compare_file)
        res["story_source"] = str(story_video_path or story_path)
    if chat_theme in ("dark", "both"):
        res["chat_scene_dark"] = str(chat_dark_file)
    return res


def _load_dynamic_sources(
    tmp: Path,
    cover_path: Optional[Path | str],
    cover_video_path: Optional[Path | str],
    pendant_zip_path: Optional[Path | str],
    static_pendant_path: Optional[Path | str],
    max_frames: int,
    fps: int = 24,
) -> tuple[list[Image.Image], list[Image.Image]]:
    """Load cover frames (from MP4 or static image) and pendant frames (from ZIP or static PNG)."""
    ffmpeg_bin = shutil.which("ffmpeg")
    cover_frames: list[Image.Image] = []
    pendant_frames: list[Image.Image] = []

    if cover_video_path:
        if not Path(cover_video_path).is_file():
            raise ValueError("找不到主封面视频，不能以静帧代替动态预览。")
        if not ffmpeg_bin:
            raise ValueError("动态主封面预览需要 ffmpeg。")
        v_dir = tmp / "vframes"
        v_dir.mkdir(exist_ok=True)
        subprocess.run(
            [
                ffmpeg_bin,
                "-y",
                "-i",
                str(cover_video_path),
                "-vf",
                f"fps={fps},scale={COVER_SIZE[0]}:{COVER_SIZE[1]}:force_original_aspect_ratio=increase,crop={COVER_SIZE[0]}:{COVER_SIZE[1]}",
                "-vframes",
                str(max_frames),
                str(v_dir / "%05d.png"),
            ],
            capture_output=True,
            check=True,
        )
        cover_frames = [load_rgba(p) for p in sorted(v_dir.glob("*.png"))]
        if len(cover_frames) < 2:
            raise ValueError("主封面视频未解出足够帧，无法核验动态。")
    elif cover_path and Path(cover_path).exists():
        cover_frames = [load_rgba(cover_path)]
    else:
        raise ValueError("必须提供 cover_path 或 cover_video_path 之一。")

    if pendant_zip_path:
        if not Path(pendant_zip_path).is_file():
            raise ValueError("缺少动态封面挂件 ZIP，不能省略挂件预览。")
        p_dir = tmp / "pframes"
        extracted_pngs = safe_extract_zip(pendant_zip_path, p_dir, allowed_suffixes=(".png",))
        if len(extracted_pngs) < 2:
            raise ValueError("动态封面挂件缺少序列帧")
        pendant_frames = [load_rgba(p) for p in extracted_pngs[:max_frames]]
    elif static_pendant_path and Path(static_pendant_path).exists():
        pendant_frames = [load_rgba(static_pendant_path)]

    return cover_frames, pendant_frames


def render_continuity(original: Path, still: Path, output: Path, video: Optional[Path] = None) -> dict:
    """Compare actual cover media without hanging ornaments or bubble crops."""
    panels = [("原画", load_rgba(original)), ("交付静帧", load_rgba(still))]
    alerts = []

    def sample(im):
        return np.asarray(ImageOps.fit(im.convert("RGB"), (120, 160)), dtype=np.float32)

    def changed(a, b):
        # Ignore compression noise. Large differences call for inspection, not rejection.
        return float(np.mean(np.max(np.abs(a - b), axis=2) > 32))

    first = sample(panels[1][1])
    if video:
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            raise ValueError("核对实际主图视频需要 ffmpeg")
        # Preserve native timestamps/order and include the last frame up to 3s at 30fps.
        data = subprocess.check_output([
            ffmpeg, "-v", "error", "-i", str(video), "-an", "-vf", "scale=360:480",
            "-vsync", "0", "-frames:v", "91", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"
        ])
        frames = np.frombuffer(data, np.uint8).reshape(-1, 480, 360, 3)
        if not 2 <= len(frames) <= 90:
            raise ValueError("请核对视频时长与帧率后重新导出")
        first = sample(Image.fromarray(frames[0]))
        if changed(first, sample(panels[1][1])) > 0.03:
            alerts.append("视频首帧与交付静帧差异明显，复核气泡与开场衔接")
        differences = [np.abs(sample(Image.fromarray(frame)) - first).mean() for frame in frames]
        if max(differences) < 0.5:
            alerts.append("主图视频变化很小，核对动作是否可见，挂件变化不计入主图")
        peak = int(np.argmax(differences))
        for label, idx in [("视频首帧", 0), ("变化最大", peak), ("末帧", len(frames)-1)]:
            panels.append((f"{label} · {idx+1}", Image.fromarray(frames[idx])))
    if changed(sample(panels[0][1]), first) > 0.12:
        alerts.append("原画与成片差异明显，复核主体位置、比例、光色和环境保留情况")

    board = Image.new("RGB", (300 * len(panels), 930), "#f2f1ee")
    draw = ImageDraw.Draw(board)
    for i, (label, im) in enumerate(panels):
        x = i * 300
        draw.text((x + 150, 24), label, font=load_font(18), anchor="mm", fill="#422b24")
        board.paste(ImageOps.fit(im.convert("RGB"), (276, 368)), (x + 12, 48))
        card = _compose_open_packet_card(im).resize((294, 488), Image.Resampling.LANCZOS)
        board.paste(card, (x + 3, 426), card)
    output.parent.mkdir(parents=True, exist_ok=True)
    board.save(output)
    return {"board": str(output), "warnings": alerts, "visual_review_required": True}


def render_animated_open_preview_gif(
    out_gif_path: Path | str,
    cover_path: Optional[Path | str] = None,
    cover_video_path: Optional[Path | str] = None,
    pendant_zip_path: Optional[Path | str] = None,
    static_pendant_path: Optional[Path | str] = None,
    sender_name: Optional[str] = None,
    greeting: Optional[str] = None,
    max_frames: int = 72,
) -> dict:
    """Generate an animated GIF preview showing dynamic video cover + 24fps pendant in genuine WeChat UI."""
    out_gif = Path(out_gif_path)
    out_gif.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        cover_frames, pendant_frames = _load_dynamic_sources(
            tmp,
            cover_path=cover_path,
            cover_video_path=cover_video_path,
            pendant_zip_path=pendant_zip_path,
            static_pendant_path=static_pendant_path,
            max_frames=max_frames,
            fps=24,
        )

        n_total = min(max_frames, max(len(cover_frames), len(pendant_frames), 1))
        rendered_gif_frames: list[Image.Image] = []
        for i in range(n_total):
            c_im = cover_frames[i % len(cover_frames)]
            p_im = pendant_frames[i % len(pendant_frames)] if pendant_frames else None
            scene = render_open_packet_scene(c_im, p_im, sender_name=sender_name, greeting=greeting)
            cropped = scene.crop((60, 380, 1182, 2260))
            small = cropped.resize((420, 704), Image.Resampling.LANCZOS).convert("RGB")
            rendered_gif_frames.append(small.quantize(colors=192, method=Image.Quantize.MEDIANCUT))

        rendered_gif_frames[0].save(
            out_gif,
            save_all=True,
            append_images=rendered_gif_frames[1:],
            duration=int(1000 / 24),
            loop=0,
            optimize=True,
        )

    return {
        "path": str(out_gif),
        "frames": len(rendered_gif_frames),
        "bytes": out_gif.stat().st_size,
        "size_kb": round(out_gif.stat().st_size / 1024, 1),
    }


def render_animated_open_preview_mp4(
    out_mp4_path: Path | str,
    cover_path: Optional[Path | str] = None,
    cover_video_path: Optional[Path | str] = None,
    pendant_zip_path: Optional[Path | str] = None,
    static_pendant_path: Optional[Path | str] = None,
    sender_name: Optional[str] = None,
    greeting: Optional[str] = None,
    max_frames: int = 72,
    loops: int = 2,
    fps: int = 24,
    height: int = 1920,
) -> dict:
    """
    Generate a crisp HD vertical MP4 preview (default 1080x1920, H.264 yuv420p) showing
    dynamic video cover + 24fps broken-frame pendant inside genuine 1:1 WeChat UI.
    Suitable for client review, mobile playback, and clean social sharing.
    """
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        raise RuntimeError("未找到 ffmpeg，请先安装后再导出高清 MP4 实机预览。")

    # Exact 9:16 crop from 1242x2688 open-packet screen (1134x2016) capturing full top pendant + bottom margin
    crop_box = (54, 348, 1188, 2364)
    out_h = max(640, height - (height % 2))
    out_w = int(round(out_h * (9.0 / 16.0)))
    out_w -= out_w % 2
    loops = max(1, min(6, int(loops)))

    out_mp4 = Path(out_mp4_path)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        cover_frames, pendant_frames = _load_dynamic_sources(
            tmp,
            cover_path=cover_path,
            cover_video_path=cover_video_path,
            pendant_zip_path=pendant_zip_path,
            static_pendant_path=static_pendant_path,
            max_frames=max_frames,
            fps=fps,
        )

        n_cycle = min(max_frames, max(len(cover_frames), len(pendant_frames), 1))
        out_frames_dir = tmp / "mp4_frames"
        out_frames_dir.mkdir()

        for i in range(n_cycle):
            c_im = cover_frames[i % len(cover_frames)]
            p_im = pendant_frames[i % len(pendant_frames)] if pendant_frames else None
            scene = render_open_packet_scene(c_im, p_im, sender_name=sender_name, greeting=greeting)
            cropped = scene.crop(crop_box)
            hd = cropped.resize((out_w, out_h), Image.Resampling.LANCZOS).convert("RGB")
            hd.save(out_frames_dir / f"{i + 1:05d}.png", format="PNG")

        cmd = [
            ffmpeg_bin,
            "-y",
            "-stream_loop",
            str(loops - 1),
            "-framerate",
            str(fps),
            "-i",
            str(out_frames_dir / "%05d.png"),
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "17",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(out_mp4),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0:
            raise RuntimeError(f"FFmpeg 渲染高清预览 MP4 失败:\n{proc.stderr[-800:]}")

    total_frames = n_cycle * loops
    return {
        "path": str(out_mp4),
        "resolution": f"{out_w}x{out_h}",
        "fps": fps,
        "cycle_frames": n_cycle,
        "loops": loops,
        "duration_sec": round(total_frames / float(fps), 2),
        "bytes": out_mp4.stat().st_size,
        "size_kb": round(out_mp4.stat().st_size / 1024, 1),
    }
