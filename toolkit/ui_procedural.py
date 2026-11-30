"""
100% Original Procedural 1:1 Offline Preview UI Layer Renderers.

Generates clean, geometry-calibrated preview overlays (open-packet backdrop,
curved red flap, golden "開" coin, chat bubble overlay, and story scrim)
purely from Pillow + NumPy math, without bundling any third-party image assets.
"""

from __future__ import annotations

from typing import Optional

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from .image_ops import load_font
from .specs import (
    BUBBLE_CANVAS_SIZE,
    COVER_OPEN_BUTTON_CENTER,
    COVER_PENDANT_SIZE,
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
    return Image.fromarray(flap_arr, "RGBA")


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


def build_bubble_ui_layer(
    greeting: str = "恭喜发财，大吉大利",
    short_name: Optional[str] = None,
) -> Image.Image:
    """Build 720x384 procedural chat-bubble overlay (active body y=60..324)."""
    w, h = BUBBLE_CANVAS_SIZE
    yy, _ = np.mgrid[0:h, 0:w].astype(np.float32)

    arr = np.zeros((h, w, 4), dtype=np.uint8)
    body_mask = (yy >= 60.0) & (yy < 324.0)
    t = np.clip((yy - 60.0) / 264.0, 0.0, 1.0)

    r_ch = 247.0 - 11.0 * t
    g_ch = 154.0 - 16.0 * t
    b_ch = 57.0 - 11.0 * t
    a_ch = 178.0 + 30.0 * t

    arr[body_mask, 0] = np.clip(r_ch[body_mask], 0, 255).astype(np.uint8)
    arr[body_mask, 1] = np.clip(g_ch[body_mask], 0, 255).astype(np.uint8)
    arr[body_mask, 2] = np.clip(b_ch[body_mask], 0, 255).astype(np.uint8)
    arr[body_mask, 3] = np.clip(a_ch[body_mask], 0, 255).astype(np.uint8)

    layer = Image.fromarray(arr, "RGBA")
    draw = ImageDraw.Draw(layer)

    # Mini red-packet icon on the left
    ix0, iy0, ix1, iy1 = 38, 108, 122, 212
    draw.rounded_rectangle((ix0, iy0, ix1, iy1), radius=10, fill=(224, 72, 54, 245))
    draw.arc((ix0 - 10, iy0 - 18, ix1 + 10, iy0 + 46), start=15, end=165, fill=(246, 188, 108, 255), width=3)
    draw.ellipse((71, 134, 89, 152), fill=(248, 214, 146, 255))

    # Greeting text
    draw.text((146, 160), greeting[:12], font=load_font(40), fill=(255, 255, 255, 250), anchor="lm")

    # Bottom divider & label strip (y=260..324)
    draw.line([(36, 258), (684, 258)], fill=(255, 255, 255, 70), width=2)
    draw.text((38, 291), "微信红包", font=load_font(25), fill=(255, 248, 236, 230), anchor="lm")
    if short_name:
        draw.text((688, 291), short_name[:8], font=load_font(25), fill=(255, 248, 236, 235), anchor="rm")
    return layer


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

    layer = Image.fromarray(arr, "RGBA")
    draw = ImageDraw.Draw(layer)
    draw.line([(74, 154), (48, 180), (74, 206)], fill=(255, 255, 255, 225), width=6, joint="curve")
    return layer
