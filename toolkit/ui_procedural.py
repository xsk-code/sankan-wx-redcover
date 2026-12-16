"""
100% Original Procedural 1:1 Offline Preview UI Layer Renderers.

Generates clean, geometry-calibrated preview overlays (open-packet backdrop,
curved red flap, golden "開" coin, chat bubble overlay, and story scrim)
purely from Pillow + NumPy math, without bundling any third-party image assets.
"""

from __future__ import annotations

from typing import Optional

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from .image_ops import find_chinese_font, load_font
from .specs import (
    BUBBLE_BODY_IN_CANVAS,
    BUBBLE_CANVAS_SIZE,
    COVER_OPEN_BUTTON_CENTER,
    COVER_PENDANT_SIZE,
    COVER_SIZE,
)

# Open-packet canvas (1053x1746) coin center matching COVER_IN_PENDANT_RECT (48, 114)
_COIN_CX = 48 + COVER_OPEN_BUTTON_CENTER[0] + 0.5  # 526.5
_COIN_CY = 114 + COVER_OPEN_BUTTON_CENTER[1] + 0.5  # 1372.5


def build_open_bg_layer() -> Image.Image:
    """Build 1242x2688 dark backdrop with subtle bottom close-circle indicator."""
    w, h = 1242, 2688
    bg = Image.new("RGBA", (w, h), (22, 22, 26, 255))
    draw = ImageDraw.Draw(bg)
    cx, cy, r = w // 2, 2320, 44
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(255, 255, 255, 110), width=3)
    d = 15
    draw.line([(cx - d, cy - d), (cx + d, cy + d)], fill=(255, 255, 255, 130), width=4)
    draw.line([(cx - d, cy + d), (cx + d, cy - d)], fill=(255, 255, 255, 130), width=4)
    return bg


def build_open_packet_flap_layer() -> Image.Image:
    """Build 1053x1746 mathematical curved red bottom flap for the open-packet card."""
    w_p, h_p = COVER_PENDANT_SIZE
    yy, xx = np.mgrid[0:h_p, 0:w_p].astype(np.float32)

    arc_y = 314.33 + np.sqrt(np.maximum(0.0, 1082.16 ** 2 - (xx - _COIN_CX) ** 2))
    arc_alpha = np.clip(yy - arc_y + 0.5, 0.0, 1.0)

    flap_rect = Image.new("L", COVER_PENDANT_SIZE, 0)
    ImageDraw.Draw(flap_rect).rounded_rectangle((48, 1264, 1004, 1697), radius=26, fill=255)
    rect_arr = np.array(flap_rect, dtype=np.float32)

    grad_t = np.clip((yy - 1264.0) / 433.0, 0.0, 1.0)
    rim_band = np.exp(-((yy - arc_y - 1.2) ** 2) / 1.8)

    flap_arr = np.zeros((h_p, w_p, 4), dtype=np.uint8)
    r_ch = 243.0 - 11.0 * grad_t + 12.0 * rim_band
    g_ch = 85.0 - 11.0 * grad_t + 26.0 * rim_band
    b_ch = 67.0 - 9.0 * grad_t + 18.0 * rim_band
    flap_arr[:, :, 0] = np.clip(r_ch, 0, 255).astype(np.uint8)
    flap_arr[:, :, 1] = np.clip(g_ch, 0, 255).astype(np.uint8)
    flap_arr[:, :, 2] = np.clip(b_ch, 0, 255).astype(np.uint8)
    flap_arr[:, :, 3] = np.clip(rect_arr * arc_alpha, 0.0, 255.0).astype(np.uint8)
    return Image.fromarray(flap_arr)


def build_open_coin_front_layer(coin_size: int = 300) -> Image.Image:
    """Build crisp 2x supersampled golden circular '開' coin."""
    hi = coin_size * 2
    coin_hi = Image.new("RGBA", (hi, hi), (0, 0, 0, 0))
    draw = ImageDraw.Draw(coin_hi)

    draw.ellipse((4, 4, hi - 5, hi - 5), fill=(235, 205, 154, 255), outline=(248, 228, 188, 255), width=6)
    draw.ellipse((24, 24, hi - 25, hi - 25), outline=(212, 178, 122, 180), width=4)
    draw.text((hi // 2, hi // 2), "開", font=load_font(int(round(hi * 0.40))), fill=(58, 52, 46, 255), anchor="mm")
    return coin_hi.resize((coin_size, coin_size), Image.Resampling.LANCZOS)


def build_open_packet_ui_layer(
    sender_name: Optional[str] = None,
    greeting: Optional[str] = None,
) -> Image.Image:
    """Build complete 1053x1746 procedural open-packet UI overlay (flap + coin + header)."""
    layer = build_open_packet_flap_layer()

    coin_size = 300
    coin = build_open_coin_front_layer(coin_size)
    coin_x = int(round(_COIN_CX - coin_size / 2.0))
    coin_y = int(round(_COIN_CY - coin_size / 2.0))
    layer.alpha_composite(coin, dest=(coin_x, coin_y))

    shadow = Image.new("RGBA", COVER_PENDANT_SIZE, (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    text_layer = Image.new("RGBA", COVER_PENDANT_SIZE, (0, 0, 0, 0))
    td = ImageDraw.Draw(text_layer)

    f_name = load_font(38)
    f_greet = load_font(52)
    cx = COVER_PENDANT_SIZE[0] // 2
    disp_name = f"{sender_name or '三看玩点AI'}的红包"
    disp_greet = greeting or "恭喜发财，大吉大利"

    bbox = td.textbbox((0, 0), disp_name, font=f_name)
    tw = bbox[2] - bbox[0]
    badge_sz = 56
    gap = 14
    group_w = badge_sz + gap + tw
    x0 = cx - group_w // 2
    badge_cx = x0 + badge_sz // 2
    badge_cy = 390
    text_x = x0 + badge_sz + gap

    sd.rounded_rectangle(
        (badge_cx - badge_sz // 2, badge_cy - badge_sz // 2, badge_cx + badge_sz // 2, badge_cy + badge_sz // 2),
        radius=10,
        fill=(0, 0, 0, 110),
    )
    sd.text((text_x, badge_cy), disp_name, font=f_name, fill=(0, 0, 0, 120), anchor="lm")
    sd.text((cx, 505), disp_greet, font=f_greet, fill=(0, 0, 0, 130), anchor="mm")
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=4))
    layer.alpha_composite(shadow, dest=(0, 3))

    td.rounded_rectangle(
        (badge_cx - badge_sz // 2, badge_cy - badge_sz // 2, badge_cx + badge_sz // 2, badge_cy + badge_sz // 2),
        radius=10,
        fill=(245, 222, 179, 255),
    )
    td.text(
        (badge_cx, badge_cy),
        (sender_name or "福")[0],
        font=load_font(30),
        fill=(186, 52, 42, 255),
        anchor="mm",
    )
    td.text((text_x, badge_cy), disp_name, font=f_name, fill=(255, 232, 182, 255), anchor="lm")
    td.text((cx, 505), disp_greet, font=f_greet, fill=(255, 232, 182, 255), anchor="mm")
    layer.alpha_composite(text_layer, dest=(0, 0))
    return layer


def _load_medium_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Load Medium-weight Chinese UI font (PingFang SC Medium / fallback) for crisp bubble text."""
    fp = find_chinese_font()
    if fp:
        if fp.endswith("PingFang.ttc"):
            try:
                return ImageFont.truetype(fp, size, index=7)
            except Exception:
                pass
        for bold_cand in ("/System/Library/Fonts/STHeiti Medium.ttc", "C:/Windows/Fonts/msyhbd.ttc"):
            try:
                return ImageFont.truetype(bold_cand, size)
            except Exception:
                pass
    return load_font(size)


def _smoothstep(edge0: float, edge1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - edge0) / (edge1 - edge0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def build_bubble_ui_layer(
    greeting: str = "恭喜发财，大吉大利",
    short_name: Optional[str] = None,
) -> Image.Image:
    """
    Build 720x384 procedural chat-bubble overlay (active body y=60..324):
    - Left-solid / right-transparent diagonal orange scrim (#FA9D3B base with warm bottom taper):
      * x in [0%, 25%]: 95%~100% opacity (alpha > 240) protecting icon & "微信红包"
      * x in [25%, 60%]: smooth transition from ~95% to ~52% (+8%~12% deeper at y=60..190 for greeting)
      * x in [60%, 100%]: ~30%~38% opacity (alpha ~75..105) letting right-aligned cover shine through
    - Crisp red-packet icon, white greeting, bottom divider, "微信红包" and optional short_name on top.
    """
    w, h = BUBBLE_CANVAS_SIZE
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)

    arr = np.zeros((h, w, 4), dtype=np.uint8)
    body_mask = (yy >= 60.0) & (yy < 324.0)
    nx = xx / float(w - 1)
    ny = np.clip((yy - 60.0) / 263.0, 0.0, 1.0)

    # Slight top-left -> bottom-right diagonal tilt
    nx_eff = nx + 0.045 * (ny - 0.5)
    s1 = _smoothstep(0.14, 0.27, nx_eff)
    s2 = _smoothstep(0.27, 0.57, nx_eff)
    s3 = _smoothstep(0.57, 0.65, nx_eff)

    # Right side (x >= ~60%) tapers smoothly to ~30%..37% opacity (alpha ~76..95)
    right_target = 0.365 - 0.055 * ny - 0.015 * np.clip((nx - 0.65) / 0.35, 0.0, 1.0)
    op = 1.0 - 0.045 * s1 - 0.435 * s2 - (0.52 - right_target) * s3

    # Upper greeting readability boost (+8%~10% deeper orange around y=60..190 in mid zone)
    greet_y_band = 1.0 - _smoothstep(0.32, 0.60, ny)
    greet_x_band = _smoothstep(0.20, 0.30, nx) * (1.0 - _smoothstep(0.50, 0.63, nx))
    op = np.clip(op + 0.10 * greet_y_band * greet_x_band, 0.0, 1.0)

    r_ch = 250.0 - 6.0 * ny
    g_ch = 157.0 - 11.0 * ny
    b_ch = 59.0 - 7.0 * ny
    a_ch = op * 255.0

    arr[body_mask, 0] = np.clip(r_ch[body_mask], 0, 255).astype(np.uint8)
    arr[body_mask, 1] = np.clip(g_ch[body_mask], 0, 255).astype(np.uint8)
    arr[body_mask, 2] = np.clip(b_ch[body_mask], 0, 255).astype(np.uint8)
    arr[body_mask, 3] = np.clip(a_ch[body_mask], 0, 255).astype(np.uint8)

    layer = Image.fromarray(arr)
    ui_fg = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(ui_fg)

    # Mini red-packet icon on the left (38, 108) -> (122, 212), 2x supersampled & clipped to rounded rect
    ix0, iy0, ix1, iy1 = 38, 108, 122, 212
    iw, ih = ix1 - ix0, iy1 - iy0  # 84 x 104
    ss = 2
    icon_hi = Image.new("RGBA", (iw * ss, ih * ss), (0, 0, 0, 0))
    idraw = ImageDraw.Draw(icon_hi)
    idraw.rounded_rectangle((0, 0, iw * ss - 1, ih * ss - 1), radius=10 * ss, fill=(224, 72, 54, 250))
    idraw.arc((-6 * ss, -16 * ss, (iw + 6) * ss, 40 * ss), start=15, end=165, fill=(246, 188, 108, 255), width=3 * ss)
    icon_mask = Image.new("L", (iw * ss, ih * ss), 0)
    ImageDraw.Draw(icon_mask).rounded_rectangle((0, 0, iw * ss - 1, ih * ss - 1), radius=10 * ss, fill=255)
    icon_clipped = Image.new("RGBA", (iw * ss, ih * ss), (0, 0, 0, 0))
    icon_clipped.paste(icon_hi, (0, 0), mask=icon_mask)
    cdraw = ImageDraw.Draw(icon_clipped)
    cx_hi, cy_hi, cr_hi = (80 - ix0) * ss, (143 - iy0) * ss, 12 * ss
    cdraw.ellipse((cx_hi - cr_hi, cy_hi - cr_hi, cx_hi + cr_hi, cy_hi + cr_hi), fill=(248, 214, 146, 255))
    cdraw.text((cx_hi, cy_hi), "¥", font=_load_medium_font(15 * ss), fill=(217, 68, 54, 255), anchor="mm")
    ui_fg.alpha_composite(icon_clipped.resize((iw, ih), Image.Resampling.LANCZOS), dest=(ix0, iy0))

    # Greeting text (Medium weight for legibility over sky/cloud areas)
    draw.text((146, 160), greeting[:12], font=_load_medium_font(40), fill=(255, 255, 255, 252), anchor="lm")

    # Bottom divider & label strip (y=260..324) composited cleanly without punching alpha holes
    draw.line([(36, 258), (684, 258)], fill=(255, 255, 255, 70), width=2)
    draw.text((38, 291), "微信红包", font=load_font(25), fill=(255, 248, 236, 235), anchor="lm")
    if short_name:
        draw.text((688, 291), short_name[:8], font=load_font(25), fill=(255, 248, 236, 235), anchor="rm")
    layer.alpha_composite(ui_fg)
    return layer


def build_bubble_composite_canvas(
    cover_img: Image.Image,
    bubble_crop_y_ratio: float = 0.48,
    greeting: str = "恭喜发财，大吉大利",
    short_name: Optional[str] = None,
) -> Image.Image:
    """
    Build the 720x384 chat bubble canvas (with active body rounded-rect at (0, 60, 720, 324)):
    1. Solid official orange base #FA9D3B (250, 157, 59);
    2. Main cover scaled proportionally to ~83% bubble width (598x799), right-aligned (x=122..720),
       cropped vertically around y~32%-64% by default (adjustable via bubble_crop_y_ratio);
    3. Left-solid / right-transparent orange scrim + crisp UI elements composited above.
    """
    w, h = BUBBLE_CANVAS_SIZE
    body_h = BUBBLE_BODY_IN_CANVAS.height
    sub = Image.new("RGBA", BUBBLE_CANVAS_SIZE, (0, 0, 0, 0))

    cover_rgba = ImageOps.fit(cover_img.convert("RGBA"), COVER_SIZE, method=Image.Resampling.LANCZOS)
    scaled_w = int(round(w * 0.83))  # 598 px (~83% of 720px, leaving 122px / ~17% solid orange on left)
    scaled_h = int(round(COVER_SIZE[1] * (scaled_w / float(COVER_SIZE[0]))))  # 799 px
    cover_scaled = cover_rgba.resize((scaled_w, scaled_h), Image.Resampling.LANCZOS)
    max_y = max(0, scaled_h - body_h)
    crop_y = int(round(max_y * max(0.0, min(1.0, bubble_crop_y_ratio))))
    bubble_art = cover_scaled.crop((0, crop_y, scaled_w, crop_y + body_h))

    bubble_body = Image.new("RGBA", (w, body_h), (250, 157, 59, 255))
    bubble_body.alpha_composite(bubble_art, dest=(w - scaled_w, 0))

    b_ui = build_bubble_ui_layer(greeting=greeting, short_name=short_name)
    b_ui_body = b_ui.crop((0, BUBBLE_BODY_IN_CANVAS.y, w, BUBBLE_BODY_IN_CANVAS.bottom))
    bubble_body.alpha_composite(b_ui_body, dest=(0, 0))

    bmask = Image.new("L", (w, body_h), 0)
    ImageDraw.Draw(bmask).rounded_rectangle((0, 0, w - 1, body_h - 1), radius=14, fill=255)
    body_masked = Image.new("RGBA", (w, body_h), (0, 0, 0, 0))
    body_masked.paste(bubble_body, (0, 0), mask=bmask)
    sub.alpha_composite(body_masked, dest=(BUBBLE_BODY_IN_CANVAS.x, BUBBLE_BODY_IN_CANVAS.y))
    return sub


def build_story_ui_layer() -> Image.Image:
    """Build 1242x2688 procedural cover-story bottom scrim & top-left back chevron."""
    w, h = 1242, 2688
    yy, _ = np.mgrid[0:h, 0:w].astype(np.float32)

    arr = np.zeros((h, w, 4), dtype=np.uint8)
    arr[:, :, 0] = 24
    arr[:, :, 1] = 24
    arr[:, :, 2] = 28

    scrim = np.clip((yy - 1580.0) / (2070.0 - 1580.0), 0.0, 1.0) ** 1.4
    alpha = np.where(yy >= 2070.0, 255.0, scrim * 235.0)
    arr[:, :, 3] = np.clip(alpha, 0, 255).astype(np.uint8)

    layer = Image.fromarray(arr)
    draw = ImageDraw.Draw(layer)
    draw.line([(74, 154), (48, 180), (74, 206)], fill=(255, 255, 255, 225), width=6, joint="curve")
    return layer
