"""
100% Original Procedural 1:1 Offline Preview UI Layer Renderers.

Generates clean, geometry-calibrated preview overlays (open-packet backdrop,
curved red flap, golden "開" coin, chat bubble overlay, and story scrim)
purely from Pillow + NumPy math, without bundling any third-party image assets.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from .image_ops import find_chinese_font, load_font
from .specs import (
    BUBBLE_BODY_IN_CANVAS,
    BUBBLE_CANVAS_SIZE,
    BUBBLE_PENDANT_FORBIDDEN_RECT,
    BUBBLE_PENDANT_IN_CANVAS,
    BUBBLE_PENDANT_OUTER_MARGIN_BOTTOM,
    BUBBLE_PENDANT_OUTER_MARGIN_TOP,
    BUBBLE_PENDANT_OUTER_MARGIN_X,
    BUBBLE_PENDANT_SIZE,
    COVER_OPEN_BUTTON_CENTER,
    COVER_PENDANT_SIZE,
    COVER_SIZE,
)

# Single-source-of-truth chat bubble constants (calibrated 1:1 against iPhone WeChat real renders)
BUBBLE_BODY_RECT = (
    BUBBLE_BODY_IN_CANVAS.x,
    BUBBLE_BODY_IN_CANVAS.y,
    BUBBLE_BODY_IN_CANVAS.right,
    BUBBLE_BODY_IN_CANVAS.bottom,
)  # (0, 60, 750, 324)
BUBBLE_CORNER_RADIUS = 10
BUBBLE_PENDANT_POS = (BUBBLE_PENDANT_IN_CANVAS.x, BUBBLE_PENDANT_IN_CANVAS.y)  # (258, 0)
BUBBLE_COVER_WIDTH_RATIO = 0.977
BUBBLE_COVER_LEFT_RATIO = 0.034
BUBBLE_COVER_DEFAULT_CROP_Y = 0.503
BUBBLE_ORANGE_RGB = (250, 157, 59)

# Open-packet canvas (1053x1746) coin center matching COVER_IN_PENDANT_RECT (48, 114)
_COIN_CX = 48 + COVER_OPEN_BUTTON_CENTER[0] + 0.5  # 526.5
_COIN_CY = 114 + COVER_OPEN_BUTTON_CENTER[1] + 0.5  # 1372.5


def _make_wechat_badge_ui(size: int) -> Image.Image:
    """Render 4x supersampled authentic WeChat green (#07C160) rounded-square double-bubble icon."""
    ss = 4
    s = max(32, size * ss)
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    d.rounded_rectangle((0, 0, s - 1, s - 1), radius=max(2, int(round(s * 0.18))), fill=(7, 193, 96, 255))

    l_cx, l_cy = s * 0.41, s * 0.44
    l_rx, l_ry = s * 0.24, s * 0.19
    d.ellipse((l_cx - l_rx, l_cy - l_ry, l_cx + l_rx, l_cy + l_ry), fill=(255, 255, 255, 255))
    d.polygon(
        [
            (l_cx - l_rx * 0.55, l_cy + l_ry * 0.72),
            (l_cx - l_rx * 0.75, l_cy + l_ry * 1.28),
            (l_cx - l_rx * 0.12, l_cy + l_ry * 0.92),
        ],
        fill=(255, 255, 255, 255),
    )
    er1 = max(2.0, s * 0.029)
    for ex in (l_cx - l_rx * 0.36, l_cx + l_rx * 0.36):
        ey = l_cy - l_ry * 0.12
        d.ellipse((ex - er1, ey - er1, ex + er1, ey + er1), fill=(7, 193, 96, 255))

    r_cx, r_cy = s * 0.64, s * 0.58
    r_rx, r_ry = s * 0.195, s * 0.155
    sep = s * 0.025
    d.ellipse(
        (r_cx - r_rx - sep, r_cy - r_ry - sep, r_cx + r_rx + sep, r_cy + r_ry + sep),
        fill=(7, 193, 96, 255),
    )
    d.ellipse((r_cx - r_rx, r_cy - r_ry, r_cx + r_rx, r_cy + r_ry), fill=(255, 255, 255, 255))
    d.polygon(
        [
            (r_cx + r_rx * 0.15, r_cy + r_ry * 0.90),
            (r_cx + r_rx * 0.72, r_cy + r_ry * 1.28),
            (r_cx + r_rx * 0.52, r_cy + r_ry * 0.70),
        ],
        fill=(255, 255, 255, 255),
    )
    er2 = max(1.8, s * 0.023)
    for ex in (r_cx - r_rx * 0.36, r_cx + r_rx * 0.36):
        ey = r_cy - r_ry * 0.10
        d.ellipse((ex - er2, ey - er2, ex + er2, ey + er2), fill=(7, 193, 96, 255))

    return im.resize((size, size), Image.Resampling.LANCZOS)


def build_open_bg_layer(backdrop_img: Optional[Image.Image] = None) -> Image.Image:
    """
    Build 1242x2688 open-packet backdrop with champagne-gold bottom close-circle indicator.
    Defaults to clean authentic iOS WeChat light frosted backdrop (244, 244, 246).
    """
    w, h = 1242, 2688
    if backdrop_img is not None:
        bg = ImageOps.fit(backdrop_img.convert("RGBA"), (w, h), method=Image.Resampling.LANCZOS)
        bg = bg.filter(ImageFilter.GaussianBlur(radius=12))
        veil = Image.new("RGBA", (w, h), (245, 245, 247, 215))
        bg.alpha_composite(veil)
    else:
        bg = Image.new("RGBA", (w, h), (244, 244, 246, 255))

    draw = ImageDraw.Draw(bg)
    cx, cy, r = w // 2, 2318, 46
    gold = (217, 182, 117, 235)
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=gold, width=4)
    d = 15
    draw.line([(cx - d, cy - d), (cx + d, cy + d)], fill=gold, width=4)
    draw.line([(cx - d, cy + d), (cx + d, cy - d)], fill=gold, width=4)
    return bg


def build_open_packet_flap_layer() -> Image.Image:
    """Build 1053x1746 mathematical curved coral-red (#F35543) bottom flap for the open-packet card."""
    w_p, h_p = COVER_PENDANT_SIZE
    yy, xx = np.mgrid[0:h_p, 0:w_p].astype(np.float32)

    arc_y = 314.33 + np.sqrt(np.maximum(0.0, 1082.16 ** 2 - (xx - _COIN_CX) ** 2))
    arc_alpha = np.clip(yy - arc_y + 0.5, 0.0, 1.0)

    flap_rect = Image.new("L", COVER_PENDANT_SIZE, 0)
    ImageDraw.Draw(flap_rect).rounded_rectangle((48, 1264, 1004, 1697), radius=22, fill=255)
    rect_arr = np.array(flap_rect, dtype=np.float32)

    grad_t = np.clip((yy - 1264.0) / 433.0, 0.0, 1.0)
    soft_seam = np.exp(-((yy - arc_y - 0.8) ** 2) / 1.1) * 0.25

    flap_arr = np.zeros((h_p, w_p, 4), dtype=np.uint8)
    r_ch = 243.0 - 6.0 * grad_t + 3.0 * soft_seam
    g_ch = 85.0 - 6.0 * grad_t + 4.0 * soft_seam
    b_ch = 67.0 - 5.0 * grad_t + 3.0 * soft_seam
    flap_arr[:, :, 0] = np.clip(r_ch, 0, 255).astype(np.uint8)
    flap_arr[:, :, 1] = np.clip(g_ch, 0, 255).astype(np.uint8)
    flap_arr[:, :, 2] = np.clip(b_ch, 0, 255).astype(np.uint8)
    flap_arr[:, :, 3] = np.clip(rect_arr * arc_alpha, 0.0, 255.0).astype(np.uint8)
    return Image.fromarray(flap_arr)


def build_open_coin_front_layer(coin_size: int = 306) -> Image.Image:
    """Build crisp 2x supersampled clean matte champagne-gold (#EBCD9A) circular '開' coin."""
    hi = coin_size * 2
    coin_hi = Image.new("RGBA", (hi, hi), (0, 0, 0, 0))
    draw = ImageDraw.Draw(coin_hi)

    draw.ellipse((4, 4, hi - 5, hi - 5), fill=(235, 205, 154, 255))
    draw.text((hi // 2, hi // 2), "開", font=load_font(int(round(hi * 0.43))), fill=(56, 51, 46, 255), anchor="mm")
    return coin_hi.resize((coin_size, coin_size), Image.Resampling.LANCZOS)


def build_open_packet_ui_layer(
    sender_name: Optional[str] = None,
    greeting: Optional[str] = None,
) -> Image.Image:
    """Build complete 1053x1746 procedural open-packet UI overlay calibrated 1:1 to iOS WeChat."""
    layer = build_open_packet_flap_layer()

    coin_size = 306
    coin_x = int(round(_COIN_CX - coin_size / 2.0))
    coin_y = int(round(_COIN_CY - coin_size / 2.0))
    coin_shadow = Image.new("RGBA", COVER_PENDANT_SIZE, (0, 0, 0, 0))
    ImageDraw.Draw(coin_shadow).ellipse(
        (coin_x, coin_y, coin_x + coin_size - 1, coin_y + coin_size - 1),
        fill=(0, 0, 0, 58),
    )
    coin_shadow = coin_shadow.filter(ImageFilter.GaussianBlur(radius=10))
    layer.alpha_composite(coin_shadow, dest=(0, 7))
    layer.alpha_composite(build_open_coin_front_layer(coin_size), dest=(coin_x, coin_y))

    shadow = Image.new("RGBA", COVER_PENDANT_SIZE, (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    text_layer = Image.new("RGBA", COVER_PENDANT_SIZE, (0, 0, 0, 0))
    td = ImageDraw.Draw(text_layer)

    f_name = _load_medium_font(48)
    f_greet = _load_medium_font(64)
    cx = COVER_PENDANT_SIZE[0] // 2
    raw_sender = (sender_name or "三看玩点AI").strip() or "三看玩点AI"
    disp_name = raw_sender if raw_sender.endswith(("红包", "封面")) else f"{raw_sender}的红包"
    disp_greet = (greeting or "恭喜发财，大吉大利").strip() or "恭喜发财，大吉大利"

    bbox = td.textbbox((0, 0), disp_name, font=f_name)
    tw = bbox[2] - bbox[0]
    badge_sz = 68
    gap = 14
    group_w = badge_sz + gap + tw
    x0 = cx - group_w // 2
    badge_cx = x0 + badge_sz // 2
    badge_cy = 366
    text_x = x0 + badge_sz + gap

    sd.rounded_rectangle(
        (badge_cx - badge_sz // 2, badge_cy - badge_sz // 2, badge_cx + badge_sz // 2, badge_cy + badge_sz // 2),
        radius=max(4, int(round(badge_sz * 0.18))),
        fill=(0, 0, 0, 95),
    )
    sd.text((text_x, badge_cy), disp_name, font=f_name, fill=(0, 0, 0, 115), anchor="lm")
    sd.text((cx, 502), disp_greet, font=f_greet, fill=(0, 0, 0, 115), anchor="mm")
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=5))
    layer.alpha_composite(shadow, dest=(0, 3))

    text_layer.alpha_composite(_make_wechat_badge_ui(badge_sz), dest=(badge_cx - badge_sz // 2, badge_cy - badge_sz // 2))
    td.text((text_x, badge_cy), disp_name, font=f_name, fill=(255, 246, 229, 255), anchor="lm")
    td.text((cx, 502), disp_greet, font=f_greet, fill=(255, 246, 229, 255), anchor="mm")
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


def build_bubble_ui_layer(
    greeting: str = "恭喜发财，大吉大利",
    short_name: Optional[str] = None,
    dark: bool = False,
) -> Image.Image:
    """
    Build 750x384 procedural chat-bubble overlay (active body y=60..324), calibrated 1:1 to real iOS WeChat:
    - Smooth 2D diagonal orange scrim (#FA9D3B = RGB(250, 157, 59)):
      * alpha_f = clip(1.27 - 0.98 * nx - 0.10 * ny, 0.23, 1.00)
      * Left x <= 25% nearly 100% solid orange; smoothly tapers down to ~23%-31% on right edge
      * No horizontal divider line (authentic modern WeChat layout)
    - Left red-packet icon (114x134 at body x=40..154, y=31..165 -> canvas y=91..225)
    - Crisp greeting text, bottom-left "红包" label, and optional bottom-right short_name.
    """
    del dark  # Bubble surface stays official warm orange in both light and dark WeChat themes
    w, h = BUBBLE_CANVAS_SIZE  # 750 x 384
    bx0, by0, bx1, by1 = BUBBLE_BODY_RECT
    body_h = by1 - by0  # 264
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)

    arr = np.zeros((h, w, 4), dtype=np.uint8)
    body_mask = (yy >= float(by0)) & (yy < float(by1))
    nx = xx / float(max(1, w - 1))
    ny = np.clip((yy - float(by0)) / float(max(1, body_h - 1)), 0.0, 1.0)

    op = np.clip(1.27 - 0.98 * nx - 0.10 * ny, 0.23, 1.00)
    r_val, g_val, b_val = BUBBLE_ORANGE_RGB
    arr[body_mask, 0] = r_val
    arr[body_mask, 1] = g_val
    arr[body_mask, 2] = b_val
    arr[body_mask, 3] = np.clip(op[body_mask] * 255.0, 0.0, 255.0).astype(np.uint8)

    layer = Image.fromarray(arr)
    ui_shadow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(ui_shadow)
    ui_fg = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(ui_fg)

    # 1. Mini red-packet icon on the left: body (40, 31) -> (154, 165), canvas y=91..225 (114 x 134)
    ix0, iy0 = 40, by0 + 31
    iw, ih = 114, 134
    ss = 2
    iw_s, ih_s = iw * ss, ih * ss
    icon_hi = Image.new("RGBA", (iw_s, ih_s), (0, 0, 0, 0))
    idraw = ImageDraw.Draw(icon_hi)
    # Lower body crimson-red
    idraw.rectangle((0, 0, iw_s, ih_s), fill=(216, 60, 30, 255))
    # Upper flap bright red with smooth curved bottom arc reaching near coin center
    flap_yy, flap_xx = np.mgrid[0:ih_s, 0:iw_s].astype(np.float32)
    fcx = iw_s * 0.5
    f_arc_r = 126.0 * ss
    f_arc_cy = 52.0 * ss - f_arc_r
    f_bound = f_arc_cy + np.sqrt(np.maximum(0.0, f_arc_r ** 2 - (flap_xx - fcx) ** 2))
    flap_mask_arr = np.clip(f_bound - flap_yy + 0.5, 0.0, 1.0)
    flap_img = Image.new("RGBA", (iw_s, ih_s), (240, 76, 45, 255))
    # Subtle flap edge shade just below the curved flap
    shade_band = np.exp(-((flap_yy - f_bound - 1.5 * ss) ** 2) / (2.0 * (1.5 * ss) ** 2)) * (flap_yy >= f_bound)
    shade_arr = np.zeros((ih_s, iw_s, 4), dtype=np.uint8)
    shade_arr[:, :, 3] = np.clip(shade_band * 36.0, 0, 255).astype(np.uint8)
    icon_hi.alpha_composite(Image.fromarray(shade_arr))
    icon_hi.paste(flap_img, (0, 0), mask=Image.fromarray(np.clip(flap_mask_arr * 255.0, 0, 255).astype(np.uint8)))

    # Clip icon to 8px rounded rectangle
    icon_mask = Image.new("L", (iw_s, ih_s), 0)
    ImageDraw.Draw(icon_mask).rounded_rectangle((0, 0, iw_s - 1, ih_s - 1), radius=8 * ss, fill=255)
    icon_clipped = Image.new("RGBA", (iw_s, ih_s), (0, 0, 0, 0))
    icon_clipped.paste(icon_hi, (0, 0), mask=icon_mask)

    # Golden coin circle (diameter 39px at local center (57, 56)) + crisp ¥ symbol
    cdraw = ImageDraw.Draw(icon_clipped)
    cx_hi, cy_hi = 57.0 * ss, 56.0 * ss
    cr_hi = 19.5 * ss
    cdraw.ellipse((cx_hi - cr_hi, cy_hi - cr_hi, cx_hi + cr_hi, cy_hi + cr_hi), fill=(246, 212, 154, 255))
    cdraw.text((cx_hi, cy_hi), "¥", font=_load_medium_font(int(round(23 * ss))), fill=(214, 72, 34, 255), anchor="mm")
    ui_fg.alpha_composite(icon_clipped.resize((iw, ih), Image.Resampling.LANCZOS), dest=(ix0, iy0))

    # 2. Greeting text (white Medium ~46px at canvas (192, by0 + 100), soft subtle shadow for bright covers)
    greet_txt = greeting[:12]
    f_greet = _load_medium_font(46)
    sdraw.text((192, by0 + 100), greet_txt, font=f_greet, fill=(0, 0, 0, 42), anchor="lm")
    draw.text((192, by0 + 100), greet_txt, font=f_greet, fill=(255, 255, 255, 252), anchor="lm")

    # 3. Bottom row (no divider line): left "红包" & right short_name
    f_bot = load_font(32)
    draw.text((32, by0 + 212), "红包", font=f_bot, fill=(255, 240, 224, 218), anchor="lm")
    if short_name:
        sn = short_name[:8]
        f_sn = load_font(31)
        sdraw.text((w - 37, by0 + 212), sn, font=f_sn, fill=(0, 0, 0, 62), anchor="rm")
        draw.text((w - 37, by0 + 212), sn, font=f_sn, fill=(255, 255, 255, 246), anchor="rm")

    ui_shadow = ui_shadow.filter(ImageFilter.GaussianBlur(radius=2.0))
    layer.alpha_composite(ui_shadow, dest=(0, 1))
    layer.alpha_composite(ui_fg)
    return layer


def build_bubble_composite_canvas(
    cover_img: Image.Image,
    bubble_crop_y_ratio: float = BUBBLE_COVER_DEFAULT_CROP_Y,
    greeting: str = "恭喜发财，大吉大利",
    short_name: Optional[str] = None,
    dark: bool = False,
) -> Image.Image:
    """
    Build the 750x384 chat bubble canvas (with active body rounded-rect at (0, 60, 750, 324)):
    1. Solid official orange base #FA9D3B (250, 157, 59);
    2. Main cover scaled to ~97.7% bubble width (733x979), placed at x=3.4% (~26px),
       cropped vertically around y~36.8%-63.7% by default (bubble_crop_y_ratio=0.503);
    3. 2D diagonal left-solid / right-transparent orange scrim + crisp UI composited above;
    4. Clipped cleanly to 10px rounded corners.
    """
    w, _ = BUBBLE_CANVAS_SIZE
    bx0, by0, _, by1 = BUBBLE_BODY_RECT
    body_h = by1 - by0  # 264
    sub = Image.new("RGBA", BUBBLE_CANVAS_SIZE, (0, 0, 0, 0))

    cover_rgba = ImageOps.fit(cover_img.convert("RGBA"), COVER_SIZE, method=Image.Resampling.LANCZOS)
    scaled_w = int(round(w * BUBBLE_COVER_WIDTH_RATIO))  # 733 px
    scaled_h = int(round(COVER_SIZE[1] * (scaled_w / float(COVER_SIZE[0]))))  # 979 px
    cover_scaled = cover_rgba.resize((scaled_w, scaled_h), Image.Resampling.LANCZOS)
    max_y = max(0, scaled_h - body_h)
    crop_y = int(round(max_y * max(0.0, min(1.0, bubble_crop_y_ratio))))
    bubble_art = cover_scaled.crop((0, crop_y, scaled_w, crop_y + body_h))

    bubble_body = Image.new("RGBA", (w, body_h), (*BUBBLE_ORANGE_RGB, 255))
    cover_left = int(round(w * BUBBLE_COVER_LEFT_RATIO))  # 26 px
    bubble_body.alpha_composite(bubble_art, dest=(cover_left, 0))

    b_ui = build_bubble_ui_layer(greeting=greeting, short_name=short_name, dark=dark)
    b_ui_body = b_ui.crop((0, by0, w, by1))
    bubble_body.alpha_composite(b_ui_body, dest=(0, 0))

    bmask = Image.new("L", (w, body_h), 0)
    ImageDraw.Draw(bmask).rounded_rectangle((0, 0, w - 1, body_h - 1), radius=BUBBLE_CORNER_RADIUS, fill=255)
    body_masked = Image.new("RGBA", (w, body_h), (0, 0, 0, 0))
    body_masked.paste(bubble_body, (0, 0), mask=bmask)
    sub.alpha_composite(body_masked, dest=(bx0, by0))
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


def _draw_dashed_line_xy(
    draw: ImageDraw.ImageDraw,
    p0: tuple[int, int],
    p1: tuple[int, int],
    fill: tuple[int, int, int, int],
    width: int = 2,
    dash: int = 10,
    gap: int = 8,
) -> None:
    x0, y0 = p0
    x1, y1 = p1
    dx, dy = x1 - x0, y1 - y0
    dist = float((dx * dx + dy * dy) ** 0.5)
    if dist < 1.0:
        return
    ux, uy = dx / dist, dy / dist
    pos = 0.0
    while pos < dist:
        end = min(dist, pos + dash)
        draw.line(
            [(x0 + ux * pos, y0 + uy * pos), (x0 + ux * end, y0 + uy * end)],
            fill=fill,
            width=width,
        )
        pos += dash + gap


def build_bubble_link_guide(
    cover_path: Path | str,
    out_dir: Path | str,
    prefix: str = "bubble",
    bubble_crop_y_ratio: float = BUBBLE_COVER_DEFAULT_CROP_Y,
    greeting: str = "恭喜发财，大吉大利",
    short_name: str = "",
) -> dict:
    """
    Export pixel-exact alignment canvas & 1:1 preview reference for linked bubble pendants:
    1. `{prefix}_bubble_link_canvas_480x384.png`: 480x384 pendant coordinate canvas filled with
       the exact underlying main-cover region (x=258..738, y=0..384 in 750x384 bubble space)
       plus subtle hairline guides for top breakout (0..96), forbidden band (96..312), and bottom (312..384).
    2. `{prefix}_bubble_link_preview_750x384.png`: 1:1 simulated 750x384 WeChat bubble with dashed
       overlays showing where the 480x384 pendant sits and which parts break out top/bottom.
    """
    out_p = Path(out_dir)
    out_p.mkdir(parents=True, exist_ok=True)
    clean_prefix = (prefix or "bubble").strip() or "bubble"

    with Image.open(cover_path) as raw_im:
        cover_rgba = ImageOps.fit(raw_im.convert("RGBA"), COVER_SIZE, method=Image.Resampling.LANCZOS)

    bw, bh = BUBBLE_CANVAS_SIZE  # 750 x 384
    pw, ph = BUBBLE_PENDANT_SIZE  # 480 x 384
    px_off, py_off = BUBBLE_PENDANT_POS  # (258, 0)
    _, by0, _, by1 = BUBBLE_BODY_RECT  # (0, 60, 750, 324)
    body_h = by1 - by0  # 264

    scaled_w = int(round(bw * BUBBLE_COVER_WIDTH_RATIO))  # 733
    scaled_h = int(round(COVER_SIZE[1] * (scaled_w / float(COVER_SIZE[0]))))  # 979
    cover_scaled = cover_rgba.resize((scaled_w, scaled_h), Image.Resampling.LANCZOS)
    max_y = max(0, scaled_h - body_h)
    clamped_ratio = max(0.0, min(1.0, float(bubble_crop_y_ratio)))
    crop_y = int(round(max_y * clamped_ratio))
    cover_left = int(round(bw * BUBBLE_COVER_LEFT_RATIO))  # 26

    # Map cover_scaled into 750x384 bubble space at (cover_left, by0 - crop_y), then extract 480x384 at (px_off, 0)
    full_ref = Image.new("RGBA", (bw, bh), (255, 255, 255, 0))
    cover_top_in_canvas = by0 - crop_y
    src_y0 = max(0, -cover_top_in_canvas)
    src_y1 = min(scaled_h, bh - cover_top_in_canvas)
    dst_y0 = max(0, cover_top_in_canvas)
    if src_y1 > src_y0:
        slice_cov = cover_scaled.crop((0, src_y0, scaled_w, src_y1))
        full_ref.paste(slice_cov, (cover_left, dst_y0))

    canvas_480 = full_ref.crop((px_off, py_off, px_off + pw, py_off + ph)).convert("RGBA")
    guide_overlay = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
    gd = ImageDraw.Draw(guide_overlay)
    f_g = load_font(14)

    # Outer safe margins (x=14..466, y=4..380)
    mx, mt, mb = BUBBLE_PENDANT_OUTER_MARGIN_X, BUBBLE_PENDANT_OUTER_MARGIN_TOP, BUBBLE_PENDANT_OUTER_MARGIN_BOTTOM
    gd.rectangle((mx, mt, pw - 1 - mx, ph - 1 - mb), outline=(25, 190, 120, 125), width=2)
    # Bubble body edges y=60 & y=324
    _draw_dashed_line_xy(gd, (0, by0), (pw - 1, by0), fill=(255, 165, 45, 165), width=2, dash=10, gap=6)
    _draw_dashed_line_xy(gd, (0, by1), (pw - 1, by1), fill=(255, 165, 45, 165), width=2, dash=10, gap=6)
    # Official forbidden zone y=96..312
    fy0, fy1 = BUBBLE_PENDANT_FORBIDDEN_RECT.y, BUBBLE_PENDANT_FORBIDDEN_RECT.bottom
    _draw_dashed_line_xy(gd, (0, fy0), (pw - 1, fy0), fill=(235, 65, 45, 145), width=2, dash=8, gap=6)
    _draw_dashed_line_xy(gd, (0, fy1), (pw - 1, fy1), fill=(235, 65, 45, 145), width=2, dash=8, gap=6)
    gd.text((240, 16), "顶部破框延伸区 y=4..96 (y=60气泡顶边)", font=f_g, fill=(20, 140, 90, 210), anchor="mm")
    gd.text((240, 204), "中段 y=96..312 仅作坐标锚点参考（导出时自动掏空）", font=f_g, fill=(220, 55, 35, 190), anchor="mm")
    gd.text((240, 364), "底部破框延伸区 y=312..380 (y=324气泡底边)", font=f_g, fill=(20, 140, 90, 210), anchor="mm")
    canvas_480.alpha_composite(guide_overlay)

    canvas_path = out_p / f"{clean_prefix}_bubble_link_canvas_480x384.png"
    canvas_480.save(canvas_path, format="PNG")

    # 2. 1:1 750x384 bubble preview with pendant placement & zone markers
    preview_750 = build_bubble_composite_canvas(
        cover_rgba,
        bubble_crop_y_ratio=clamped_ratio,
        greeting=greeting,
        short_name=short_name or None,
    )
    p_over = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    pd = ImageDraw.Draw(p_over)
    _draw_dashed_line_xy(pd, (px_off, 0), (px_off + pw, 0), fill=(25, 190, 120, 190), width=2)
    _draw_dashed_line_xy(pd, (px_off, bh - 1), (px_off + pw, bh - 1), fill=(25, 190, 120, 190), width=2)
    _draw_dashed_line_xy(pd, (px_off, 0), (px_off, bh - 1), fill=(25, 190, 120, 190), width=2)
    _draw_dashed_line_xy(pd, (px_off + pw, 0), (px_off + pw, bh - 1), fill=(25, 190, 120, 190), width=2)
    _draw_dashed_line_xy(pd, (px_off, fy0), (px_off + pw, fy0), fill=(235, 65, 45, 175), width=2, dash=8, gap=6)
    _draw_dashed_line_xy(pd, (px_off, fy1), (px_off + pw, fy1), fill=(235, 65, 45, 175), width=2, dash=8, gap=6)
    pd.text((px_off + pw // 2, 26), "顶破框区 y=0..96（跨y=60）", font=load_font(15), fill=(15, 130, 80, 230), anchor="mm")
    pd.text((px_off + pw // 2, 356), "底破框区 y=312..384（跨y=324）", font=load_font(15), fill=(15, 130, 80, 230), anchor="mm")
    preview_750.alpha_composite(p_over)

    preview_path = out_p / f"{clean_prefix}_bubble_link_preview_750x384.png"
    preview_750.save(preview_path, format="PNG")

    # Compute exact percentage bounds in 957x1278 main cover coordinates
    cov_x0 = max(0, px_off - cover_left)
    cov_x1 = min(scaled_w, px_off + pw - cover_left)
    cov_y_body0 = max(0, crop_y)
    cov_y_body1 = min(scaled_h, crop_y + body_h)
    cov_y_ext0 = max(0, crop_y - by0)
    cov_y_ext1 = min(scaled_h, crop_y + body_h + (bh - by1))

    return {
        "canvas_480x384": str(canvas_path),
        "preview_750x384": str(preview_path),
        "bubble_crop_y_ratio": round(clamped_ratio, 4),
        "cover_in_bubble_body_pct": {
            "y_range": [round(cov_y_body0 / scaled_h * 100.0, 1), round(cov_y_body1 / scaled_h * 100.0, 1)],
        },
        "pendant_mapped_cover_pct": {
            "x_range": [round(cov_x0 / scaled_w * 100.0, 1), round(cov_x1 / scaled_w * 100.0, 1)],
            "y_range": [round(cov_y_ext0 / scaled_h * 100.0, 1), round(cov_y_ext1 / scaled_h * 100.0, 1)],
        },
    }
