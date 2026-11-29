"""
Full-Journey WeChat Red Packet Cover Phone-Screen Preview Video Renderer (`preview-flow`).

Renders an Apple/WeChat native studio-grade 6-act phone preview MP4 (with optional Titanium iPhone frame):
  Act 1: Clean WeChat chat screen with red-packet bubble + optional 480x384 bubble pendant
  Trans 1: iOS frosted blur veil + champagne-gold close button + spring pop-in of red-packet card
  Act 2: Open-packet preview (static/video cover + static/24fps pendant + ambient card elevation shadow)
  Act 3a: 3D Y-axis spinning golden "開" coin (metallic specular sheen + square-hole bronze coin back)
  Act 3b: Upper card + curved red flap split apart to reveal detail page
  Act 4: Detail page half-collapsed view (top ~42.5% convex dome with champagne-gold hairline rim + "⌄" + DIN amount)
  Trans 3 + Act 5: Smooth pull-down expansion to ~82.5% full-screen story with frame-accurate audio
  Act 6: Smooth collapse back to half-collapsed detail view

Zero new Python dependencies: pure Pillow + NumPy + FFmpeg.
"""

from __future__ import annotations

import glob
import json
import math
from pathlib import Path
import shutil
import subprocess
import tempfile
from typing import Literal, Optional
import wave
import zipfile

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from .image_ops import load_rgba
from .specs import (
    BUBBLE_BODY_IN_CANVAS,
    BUBBLE_CANVAS_SIZE,
    BUBBLE_PENDANT_IN_CANVAS,
    BUBBLE_PENDANT_SIZE,
    COVER_PENDANT_SIZE,
    COVER_SIZE,
    MASKS_DIR,
    STORY_IMAGE_SIZE,
)

FLOW_PRESET_CHOICES: tuple[str, ...] = ("review", "showcase")
FLOW_FRAME_CHOICES: tuple[str, ...] = ("screen", "iphone")

# Virtual 1242x2688 phone reference dimensions (matches official WeChat masks)
PHONE_W = 1242
PHONE_H = 2688

# Open-packet card geometry inside 1242x2688
OPEN_CARD_DEST = (94, 471)
COIN_CENTER_IN_PENDANT = (526.5, 1372.5)
COIN_RADIUS_IN_PENDANT = 149.5
COIN_CENTER_PHONE = (
    OPEN_CARD_DEST[0] + COIN_CENTER_IN_PENDANT[0],
    OPEN_CARD_DEST[1] + COIN_CENTER_IN_PENDANT[1],
)

# Story dome arc geometry (fraction of PHONE_H)
ARC_HALF_RATIO = 0.425
ARC_FULL_RATIO = 0.825
ARC_SAG_RATIO = 0.042

# Module-level font discovery cache
_PINGFANG_CACHE: Optional[str] = None
_PINGFANG_CHECKED = False


def _find_pingfang_path() -> Optional[str]:
    global _PINGFANG_CACHE, _PINGFANG_CHECKED
    if _PINGFANG_CHECKED:
        return _PINGFANG_CACHE
    _PINGFANG_CHECKED = True
    direct = Path("/System/Library/Fonts/PingFang.ttc")
    if direct.is_file():
        _PINGFANG_CACHE = str(direct)
        return _PINGFANG_CACHE
    matches = sorted(glob.glob("/System/Library/AssetsV2/**/PingFang.ttc", recursive=True))
    if matches:
        _PINGFANG_CACHE = matches[0]
    return _PINGFANG_CACHE


def _load_ui_font(
    size: int,
    role: Literal["regular", "medium", "semibold", "time", "amount"] = "regular",
) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Load authentic iOS font weights (PingFang SC Regular/Medium/Semibold, Helvetica Neue, DIN Alternate)."""
    size = max(8, int(size))
    pf = _find_pingfang_path()
    candidates: list[tuple[str, int]] = []

    if role == "amount":
        candidates.extend([
            ("/System/Library/Fonts/Supplemental/DIN Alternate Bold.ttf", 0),
            ("/System/Library/Fonts/Avenir Next.ttc", 0),
            ("/System/Library/Fonts/HelveticaNeue.ttc", 1),
        ])
    elif role == "time":
        candidates.extend([
            ("/System/Library/Fonts/HelveticaNeue.ttc", 1),
            ("/System/Library/Fonts/Avenir Next.ttc", 2),
        ])

    if pf:
        if role in ("semibold", "time", "amount"):
            candidates.append((pf, 11))  # PingFang SC Semibold
        elif role == "medium":
            candidates.append((pf, 7))   # PingFang SC Medium
        else:
            candidates.append((pf, 3))   # PingFang SC Regular

    if role in ("medium", "semibold", "time", "amount"):
        candidates.extend([
            ("/System/Library/Fonts/Hiragino Sans GB.ttc", 2),
            ("/System/Library/Fonts/STHeiti Medium.ttc", 1),
            ("C:/Windows/Fonts/msyhbd.ttc", 0),
            ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", 0),
        ])
    else:
        candidates.extend([
            ("/System/Library/Fonts/Hiragino Sans GB.ttc", 0),
            ("/System/Library/Fonts/STHeiti Light.ttc", 1),
            ("C:/Windows/Fonts/msyh.ttc", 0),
            ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 0),
            ("/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc", 0),
            ("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc", 0),
        ])

    for path_str, idx in candidates:
        if Path(path_str).is_file():
            try:
                return ImageFont.truetype(path_str, size, index=idx)
            except Exception:
                continue
    return ImageFont.load_default()


def _ease_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3


def _ease_in_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t ** 3


def _ease_in_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    if t < 0.5:
        return 4.0 * (t ** 3)
    return 1.0 - ((-2.0 * t + 2.0) ** 3) / 2.0


def _ease_out_back(t: float, s: float = 1.45) -> float:
    t = max(0.0, min(1.0, t))
    u = t - 1.0
    return 1.0 + (s + 1.0) * (u ** 3) + s * (u ** 2)


def _rounded_mask(size: tuple[int, int], radius: int) -> Image.Image:
    mask = Image.new("L", size, 0)
    draw = ImageDraw.Draw(mask)
    draw.rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), radius=radius, fill=255)
    return mask


def discover_bundle_assets(source_dir: Path | str) -> dict[str, Optional[Path]]:
    """
    Auto-discover standard red-packet cover assets in a build/ or dist/ directory
    using the same naming conventions as `toolkit/validator.py`, ignoring preview/diag outputs.
    """
    bdir = Path(source_dir)
    if not bdir.is_dir():
        raise FileNotFoundError(f"素材目录不存在: {bdir}")

    patterns: list[tuple[str, tuple[str, ...]]] = [
        ("cover", ("*cover.jpg", "*cover.jpeg", "*cover.png", "*主封面*.jpg", "*主封面*.png")),
        ("cover_video", ("*cover_video*.mp4", "*封面视频*.mp4")),
        ("cover_pendant", ("*cover_pendant.png", "*封面挂件*.png")),
        ("pendant_zip", ("*pendant_seq*.zip", "*挂件*序列帧*.zip")),
        ("bubble_pendant", ("*bubble_pendant.png", "*气泡挂件*.png")),
        ("story", ("*story*.jpg", "*story*.png", "*封面故事*.jpg", "*封面故事*.png")),
        ("story_video", ("*story_video*.mp4", "*封面故事视频*.mp4")),
        ("logo", ("*logo*.png", "*Logo*.png")),
    ]

    found: dict[str, Optional[Path]] = {k: None for k, _ in patterns}
    for key, globs in patterns:
        for pat in globs:
            for p in sorted(bdir.glob(pat)):
                low = p.name.lower()
                if "preview" in low or "diag" in low or "suite_board" in low:
                    continue
                if key == "cover" and ("pendant" in low or "挂件" in p.name):
                    continue
                if key == "story" and p.suffix.lower() == ".mp4":
                    continue
                if p.is_file():
                    found[key] = p
                    break
            if found[key] is not None:
                break
    return found


def _probe_video_info(video_path: Path) -> dict:
    ffprobe_bin = shutil.which("ffprobe")
    if not ffprobe_bin:
        return {"duration": 3.0, "has_audio": False, "width": 0, "height": 0}
    proc = subprocess.run(
        [
            ffprobe_bin,
            "-v",
            "error",
            "-show_entries",
            "stream=codec_type,width,height:format=duration",
            "-of",
            "json",
            str(video_path),
        ],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        return {"duration": 3.0, "has_audio": False, "width": 0, "height": 0}
    info = json.loads(proc.stdout)
    streams = info.get("streams", [])
    v_streams = [s for s in streams if s.get("codec_type") == "video"]
    a_streams = [s for s in streams if s.get("codec_type") == "audio"]
    dur = float(info.get("format", {}).get("duration") or 3.0)
    w = int(v_streams[0].get("width", 0)) if v_streams else 0
    h = int(v_streams[0].get("height", 0)) if v_streams else 0
    return {"duration": max(0.5, dur), "has_audio": len(a_streams) > 0, "width": w, "height": h}


def _extract_video_frames_scaled(
    ffmpeg_bin: str,
    video_path: Path,
    out_dir: Path,
    target_size: tuple[int, int],
    fps: int,
    max_frames: int,
) -> list[Image.Image]:
    out_dir.mkdir(parents=True, exist_ok=True)
    tw, th = target_size
    tw = max(2, tw - (tw % 2))
    th = max(2, th - (th % 2))
    vf = f"fps={fps},scale={tw}:{th}:force_original_aspect_ratio=increase,crop={tw}:{th}"
    subprocess.run(
        [
            ffmpeg_bin,
            "-y",
            "-v",
            "error",
            "-i",
            str(video_path),
            "-vf",
            vf,
            "-vframes",
            str(max_frames),
            str(out_dir / "%05d.png"),
        ],
        capture_output=True,
        check=True,
    )
    return [load_rgba(p) for p in sorted(out_dir.glob("*.png"))]


def _extract_audio_pcm_stereo_44k(ffmpeg_bin: str, video_path: Path, wav_path: Path) -> Optional[np.ndarray]:
    subprocess.run(
        [
            ffmpeg_bin,
            "-y",
            "-v",
            "error",
            "-i",
            str(video_path),
            "-vn",
            "-acodec",
            "pcm_s16le",
            "-ar",
            "44100",
            "-ac",
            "2",
            str(wav_path),
        ],
        capture_output=True,
        check=True,
    )
    if not wav_path.is_file():
        return None
    with wave.open(str(wav_path), "rb") as wf:
        raw = wf.readframes(wf.getnframes())
    if not raw:
        return None
    arr = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    return arr.reshape(-1, 2)


def _make_wechat_badge(size_px: int) -> Image.Image:
    """Render a 4x supersampled authentic WeChat green squircle icon with overlapping speech bubbles & eyes."""
    ss = 4
    s = max(32, size_px * ss)
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    # Squircle base (#07C160)
    d.rounded_rectangle((0, 0, s - 1, s - 1), radius=int(round(s * 0.22)), fill=(7, 193, 96, 255))

    # Larger left bubble + tail
    l_cx, l_cy = s * 0.41, s * 0.44
    l_rx, l_ry = s * 0.24, s * 0.19
    d.ellipse((l_cx - l_rx, l_cy - l_ry, l_cx + l_rx, l_cy + l_ry), fill=(255, 255, 255, 255))
    d.polygon([
        (l_cx - l_rx * 0.55, l_cy + l_ry * 0.72),
        (l_cx - l_rx * 0.75, l_cy + l_ry * 1.28),
        (l_cx - l_rx * 0.12, l_cy + l_ry * 0.92),
    ], fill=(255, 255, 255, 255))
    er1 = max(2.0, s * 0.029)
    for ex in (l_cx - l_rx * 0.36, l_cx + l_rx * 0.36):
        ey = l_cy - l_ry * 0.12
        d.ellipse((ex - er1, ey - er1, ex + er1, ey + er1), fill=(7, 193, 96, 255))

    # Smaller right bubble with green separation outline + tail
    r_cx, r_cy = s * 0.64, s * 0.58
    r_rx, r_ry = s * 0.195, s * 0.155
    sep = s * 0.025
    d.ellipse(
        (r_cx - r_rx - sep, r_cy - r_ry - sep, r_cx + r_rx + sep, r_cy + r_ry + sep),
        fill=(7, 193, 96, 255),
    )
    d.ellipse((r_cx - r_rx, r_cy - r_ry, r_cx + r_rx, r_cy + r_ry), fill=(255, 255, 255, 255))
    d.polygon([
        (r_cx + r_rx * 0.15, r_cy + r_ry * 0.90),
        (r_cx + r_rx * 0.72, r_cy + r_ry * 1.28),
        (r_cx + r_rx * 0.52, r_cy + r_ry * 0.70),
    ], fill=(255, 255, 255, 255))
    er2 = max(1.8, s * 0.023)
    for ex in (r_cx - r_rx * 0.36, r_cx + r_rx * 0.36):
        ey = r_cy - r_ry * 0.10
        d.ellipse((ex - er2, ey - er2, ex + er2, ey + er2), fill=(7, 193, 96, 255))

    return im.resize((size_px, size_px), Image.Resampling.LANCZOS)


def _make_red_packet_avatar(size_px: int, initial: str) -> Image.Image:
    """Render a 2x supersampled clean crimson-gold avatar tile for showcase mode."""
    ss = 2
    s = max(24, size_px * ss)
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, s - 1, s - 1), radius=int(round(s * 0.22)), fill=(214, 54, 48, 255))
    f = _load_ui_font(int(round(s * 0.52)), role="medium")
    d.text((s // 2, s // 2), initial, font=f, fill=(255, 236, 188, 255), anchor="mm")
    return im.resize((size_px, size_px), Image.Resampling.LANCZOS)


def _make_showcase_chat_toolbar(dark_mode: bool) -> Image.Image:
    """Render 2x supersampled WeChat chat input toolbar (1242x236) for showcase mode."""
    ss = 2
    w, h = PHONE_W * ss, 236 * ss
    bar_col = (28, 28, 32, 255) if dark_mode else (246, 246, 248, 255)
    div_col = (46, 46, 50, 255) if dark_mode else (218, 218, 222, 255)
    inp_col = (44, 44, 48, 255) if dark_mode else (255, 255, 255, 255)
    inp_border = (58, 58, 64, 255) if dark_mode else (228, 228, 232, 255)
    icon_col = (218, 218, 224, 255) if dark_mode else (44, 44, 48, 255)

    bar = Image.new("RGBA", (w, h), bar_col)
    d = ImageDraw.Draw(bar)
    d.line([(0, 0), (w, 0)], fill=div_col, width=2 * ss)

    cy = 88 * ss
    r = 34 * ss
    lw = 4 * ss

    # 1. Left voice icon (circle + sound arcs)
    vx = 76 * ss
    d.ellipse((vx - r, cy - r, vx + r, cy + r), outline=icon_col, width=lw)
    d.ellipse((vx - 11 * ss, cy - 3 * ss, vx - 5 * ss, cy + 3 * ss), fill=icon_col)
    d.arc((vx - 20 * ss, cy - 13 * ss, vx + 4 * ss, cy + 13 * ss), start=-50, end=50, fill=icon_col, width=lw)
    d.arc((vx - 24 * ss, cy - 20 * ss, vx + 14 * ss, cy + 20 * ss), start=-50, end=50, fill=icon_col, width=lw)

    # 2. Text input pill
    d.rounded_rectangle(
        (142 * ss, 36 * ss, 984 * ss, 140 * ss),
        radius=16 * ss,
        fill=inp_col,
        outline=inp_border,
        width=2 * ss,
    )

    # 3. Smiley emoji icon
    ex = 1048 * ss
    d.ellipse((ex - r, cy - r, ex + r, cy + r), outline=icon_col, width=lw)
    er = 4 * ss
    d.ellipse((ex - 14 * ss - er, cy - 9 * ss - er, ex - 14 * ss + er, cy - 9 * ss + er), fill=icon_col)
    d.ellipse((ex + 14 * ss - er, cy - 9 * ss - er, ex + 14 * ss + er, cy - 9 * ss + er), fill=icon_col)
    d.arc((ex - 18 * ss, cy - 8 * ss, ex + 18 * ss, cy + 20 * ss), start=20, end=160, fill=icon_col, width=lw)

    # 4. Plus "+" circle icon
    px = 1158 * ss
    d.ellipse((px - r, cy - r, px + r, cy + r), outline=icon_col, width=lw)
    d.line([(px - 17 * ss, cy), (px + 17 * ss, cy)], fill=icon_col, width=lw)
    d.line([(px, cy - 17 * ss), (px, cy + 17 * ss)], fill=icon_col, width=lw)

    return bar.resize((PHONE_W, 236), Image.Resampling.LANCZOS)


def _clean_bubble_ui_corner(b_ui: Image.Image) -> Image.Image:
    """
    Seamlessly remove the baked-in bottom-right corner mark in `official_bubble_ui_720x384.png`
    by extending the adjacent clean gradient horizontally with smooth right-edge alpha falloff.
    """
    arr = np.array(b_ui.convert("RGBA"), dtype=np.float32)
    # Clean sample column around x=532..540 in rows y=264..322
    src_col = np.mean(arr[264:324, 528:540, :], axis=1, keepdims=True)  # (60, 1, 4)
    w_patch = 720 - 544
    t = np.linspace(0.0, 1.0, w_patch, dtype=np.float32)[None, :, None]
    patch = np.repeat(src_col, w_patch, axis=1)
    # Gently taper gradient brightness/alpha toward right edge to match official fade
    t2 = t[:, :, 0]
    patch[:, :, :3] = np.clip(patch[:, :, :3] * (1.0 + 0.04 * t), 0.0, 255.0)
    patch[:, :, 3] = np.clip(patch[:, :, 3] * (1.0 - 0.12 * t2), 0.0, 255.0)
    arr[264:324, 544:720, :] = patch
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGBA")


def _render_clean_chat_scene(
    cover_im: Image.Image,
    bubble_pendant_im: Optional[Image.Image],
    nav_title: str,
    short_name: Optional[str],
    greeting: str,
    dark_mode: bool,
    preset: str,
    sender_initial: str,
) -> Image.Image:
    """Render studio-grade 1242x2688 WeChat chat screen (no notifications, no loupe, no personal wallpaper)."""
    bubble_ui_path = MASKS_DIR / "official_bubble_ui_720x384.png"

    bg_col = (17, 17, 19, 255) if dark_mode else (237, 237, 237, 255)
    nav_col = (24, 24, 27, 255) if dark_mode else (237, 237, 237, 255)
    div_col = (44, 44, 48, 255) if dark_mode else (218, 218, 222, 255)
    nav_txt = (238, 238, 242, 255) if dark_mode else (22, 22, 26, 255)
    time_txt = (156, 156, 162, 255) if dark_mode else (130, 130, 136, 255)
    pill_bg = (255, 255, 255, 20) if dark_mode else (0, 0, 0, 14)

    scene = Image.new("RGBA", (PHONE_W, PHONE_H), bg_col)
    draw = ImageDraw.Draw(scene)

    # Top nav bar (y=112..246)
    draw.rectangle((0, 0, PHONE_W, 246), fill=nav_col)
    draw.line([(0, 246), (PHONE_W, 246)], fill=div_col, width=2)

    # Left back chevron "<" (2x supersampled crisp stroke)
    chev = Image.new("RGBA", (88, 88), (0, 0, 0, 0))
    cd = ImageDraw.Draw(chev)
    cd.line([(56, 20), (30, 44), (56, 68)], fill=nav_txt, width=7, joint="curve")
    scene.alpha_composite(chev.resize((44, 44), Image.Resampling.LANCZOS), dest=(40, 158))

    # Right "..." dots only in showcase chat mode (official workbench preview shows clean header)
    if preset == "showcase":
        for dx in (-18, 0, 18):
            draw.ellipse((1166 + dx - 4, 176, 1166 + dx + 4, 184), fill=nav_txt)

    draw.text((PHONE_W // 2, 180), nav_title, font=_load_ui_font(48, role="medium"), fill=nav_txt, anchor="mm")

    # Subtle timestamp pill above bubble (composited cleanly over RGBA background)
    pill_overlay = Image.new("RGBA", (128, 46), (0, 0, 0, 0))
    ImageDraw.Draw(pill_overlay).rounded_rectangle((0, 0, 127, 45), radius=10, fill=pill_bg)
    scene.alpha_composite(pill_overlay, dest=(PHONE_W // 2 - 64, 281))
    draw.text((PHONE_W // 2, 304), "09:41", font=_load_ui_font(28, role="regular"), fill=time_txt, anchor="mm")

    # Sender avatar at left of bubble (4x supersampled WeChat green badge or crimson avatar)
    badge = _make_wechat_badge(108) if preset == "review" else _make_red_packet_avatar(108, sender_initial)
    scene.alpha_composite(badge, dest=(64, 388))

    # Bubble drop shadow layer for subtle card lift
    bshadow = Image.new("RGBA", (PHONE_W, 420), (0, 0, 0, 0))
    bsd = ImageDraw.Draw(bshadow)
    bsd.rounded_rectangle((212, 74, 932, 338), radius=14, fill=(0, 0, 0, 26))
    bshadow = bshadow.filter(ImageFilter.GaussianBlur(radius=8))
    scene.alpha_composite(bshadow, dest=(0, 316))

    # Bubble pointer triangle (matching official warm orange #F79A39)
    draw.polygon([(192, 442), (214, 424), (214, 460)], fill=(247, 154, 57, 255))

    # Official 720x384 bubble canvas placed at (212, 326) -> body at y=386..650
    sub = Image.new("RGBA", BUBBLE_CANVAS_SIZE, (0, 0, 0, 0))
    cover_rgba = ImageOps.fit(cover_im.convert("RGBA"), COVER_SIZE, method=Image.Resampling.LANCZOS)
    scaled_h = int(round(COVER_SIZE[1] * (720.0 / COVER_SIZE[0])))
    cover_720 = cover_rgba.resize((720, scaled_h), Image.Resampling.LANCZOS)
    crop_y = int(round(max(0, scaled_h - 264) * 0.28))
    bubble_art = cover_720.crop((0, crop_y, 720, crop_y + 264))

    bmask = _rounded_mask((720, 264), radius=14)
    bubble_body = Image.new("RGBA", (720, 264), (0, 0, 0, 0))
    bubble_body.paste(bubble_art, (0, 0), mask=bmask)
    sub.alpha_composite(bubble_body, dest=(BUBBLE_BODY_IN_CANVAS.x, BUBBLE_BODY_IN_CANVAS.y))

    if bubble_ui_path.exists():
        b_ui = _clean_bubble_ui_corner(load_rgba(bubble_ui_path))
        bd = ImageDraw.Draw(b_ui)
        if greeting != "恭喜发财，大吉大利":
            bd.rectangle((180, 115, 690, 215), fill=(247, 159, 64, 215))
            bd.text(
                (195, 165),
                greeting[:12],
                font=_load_ui_font(40, role="medium"),
                fill=(255, 255, 255, 250),
                anchor="lm",
            )
        if short_name:
            bd.text(
                (692, 293),
                short_name[:8],
                font=_load_ui_font(26, role="regular"),
                fill=(255, 248, 236, 240),
                anchor="rm",
            )
        b_ui_body = b_ui.crop((0, 60, 720, 324))
        b_ui_masked = Image.new("RGBA", (720, 264), (0, 0, 0, 0))
        b_ui_masked.paste(b_ui_body, (0, 0), mask=bmask)
        sub.alpha_composite(b_ui_masked, dest=(0, 60))

    if bubble_pendant_im is not None:
        bp = bubble_pendant_im.convert("RGBA")
        if bp.size != BUBBLE_PENDANT_SIZE:
            bp = bp.resize(BUBBLE_PENDANT_SIZE, Image.Resampling.LANCZOS)
        sub.alpha_composite(bp, dest=(BUBBLE_PENDANT_IN_CANVAS.x, BUBBLE_PENDANT_IN_CANVAS.y))

    scene.alpha_composite(sub, dest=(212, 326))

    # Bottom safe-area strip (clean workbench footer in review mode; crisp WeChat toolbar in showcase mode)
    if preset == "showcase":
        scene.alpha_composite(_make_showcase_chat_toolbar(dark_mode), dest=(0, 2452))
    else:
        foot_col = (26, 26, 30, 255) if dark_mode else (228, 228, 230, 255)
        draw.rectangle((0, 2588, PHONE_W, PHONE_H), fill=foot_col)

    return scene


def _build_red_flap_and_coin_layers() -> tuple[Image.Image, Image.Image, Image.Image]:
    """
    Build pixel-exact 1053x1746 coin-free red bottom flap (preserving official curved top arc & bottom corners),
    plus 300x300 front ("開") and back (square-hole bronze) coins.
    """
    ui_path = MASKS_DIR / "official_open_packet_ui_1053x1746.png"

    cx, cy = COIN_CENTER_IN_PENDANT
    h_p, w_p = COVER_PENDANT_SIZE[1], COVER_PENDANT_SIZE[0]
    yy, xx = np.mgrid[0:h_p, 0:w_p].astype(np.float32)
    arc_y = 314.33 + np.sqrt(np.maximum(0.0, 1082.16 ** 2 - (xx - cx) ** 2))
    arc_alpha = np.clip(yy - arc_y + 0.5, 0.0, 1.0)

    if ui_path.exists():
        ui_im = load_rgba(ui_path)
        flap_arr = np.array(ui_im, dtype=np.uint8)
        flap_arr[:1220, :, :] = 0
        dist_coin = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
        coin_zone = dist_coin <= 156.0
        flap_arr[coin_zone, 0] = 243
        flap_arr[coin_zone, 1] = 85
        flap_arr[coin_zone, 2] = 67
        flap_arr[coin_zone, 3] = np.clip(arc_alpha[coin_zone] * 255.0, 0.0, 255.0).astype(np.uint8)
        flap = Image.fromarray(flap_arr, "RGBA")
    else:
        flap_rect = Image.new("L", COVER_PENDANT_SIZE, 0)
        ImageDraw.Draw(flap_rect).rounded_rectangle((48, 1264, 1004, 1697), radius=26, fill=255)
        rect_arr = np.array(flap_rect, dtype=np.float32)
        flap_arr = np.zeros((h_p, w_p, 4), dtype=np.uint8)
        flap_arr[:, :, 0] = 243
        flap_arr[:, :, 1] = 85
        flap_arr[:, :, 2] = 67
        flap_arr[:, :, 3] = np.clip(rect_arr * arc_alpha, 0.0, 255.0).astype(np.uint8)
        flap = Image.fromarray(flap_arr, "RGBA")

    coin_size = 300
    r_crop = 148
    front_coin = Image.new("RGBA", (coin_size, coin_size), (0, 0, 0, 0))
    if ui_path.exists():
        ui_im = load_rgba(ui_path)
        x0 = int(round(cx - coin_size / 2))
        y0 = int(round(cy - coin_size / 2))
        patch = ui_im.crop((x0, y0, x0 + coin_size, y0 + coin_size))
        yy_c, xx_c = np.mgrid[0:coin_size, 0:coin_size]
        dist = np.sqrt((xx_c - (coin_size - 1) / 2.0) ** 2 + (yy_c - (coin_size - 1) / 2.0) ** 2)
        cmask = np.clip((r_crop + 1.0 - dist) * 1.4, 0.0, 1.0)
        parr = np.array(patch, dtype=np.float32)
        parr[:, :, 3] *= cmask
        front_coin = Image.fromarray(np.clip(parr, 0, 255).astype(np.uint8), "RGBA")
    else:
        fd = ImageDraw.Draw(front_coin)
        fd.ellipse((2, 2, coin_size - 3, coin_size - 3), fill=(235, 205, 154, 255))
        fd.text((150, 150), "開", font=_load_ui_font(120, role="medium"), fill=(58, 52, 46, 255), anchor="mm")

    back_coin = Image.new("RGBA", (coin_size, coin_size), (0, 0, 0, 0))
    bd = ImageDraw.Draw(back_coin)
    bd.ellipse((2, 2, coin_size - 3, coin_size - 3), fill=(232, 200, 148, 255), outline=(248, 228, 188, 255), width=4)
    bd.ellipse((18, 18, coin_size - 19, coin_size - 19), outline=(198, 162, 108, 210), width=4)
    hole_half = 30
    bd.rounded_rectangle(
        (150 - hole_half - 6, 150 - hole_half - 6, 150 + hole_half + 6, 150 + hole_half + 6),
        radius=6,
        fill=(198, 162, 108, 235),
    )
    back_arr = np.array(back_coin, dtype=np.uint8)
    back_arr[150 - hole_half : 150 + hole_half, 150 - hole_half : 150 + hole_half, 3] = 0
    back_coin = Image.fromarray(back_arr, "RGBA")

    return flap, front_coin, back_coin


def _build_open_text_overlay(
    sender_label: str,
    greeting: str,
    preset: str,
    sender_initial: str,
) -> Image.Image:
    """Build transparent 1053x1746 top text overlay with PingFang Medium typography & soft warm shadow."""
    overlay = Image.new("RGBA", COVER_PENDANT_SIZE, (0, 0, 0, 0))
    shadow = Image.new("RGBA", COVER_PENDANT_SIZE, (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    od = ImageDraw.Draw(overlay)

    f_name = _load_ui_font(44, role="medium")
    f_greet = _load_ui_font(58, role="medium")
    cx = COVER_PENDANT_SIZE[0] // 2

    bbox = od.textbbox((0, 0), sender_label, font=f_name)
    tw = bbox[2] - bbox[0]
    badge_sz = 56
    gap = 16
    group_w = badge_sz + gap + tw
    group_x0 = cx - group_w // 2
    badge_cx = group_x0 + badge_sz // 2
    badge_cy = 392
    text_x = group_x0 + badge_sz + gap

    sd.rounded_rectangle(
        (badge_cx - badge_sz // 2, badge_cy - badge_sz // 2, badge_cx + badge_sz // 2, badge_cy + badge_sz // 2),
        radius=12,
        fill=(0, 0, 0, 125),
    )
    sd.text((text_x, badge_cy), sender_label, font=f_name, fill=(0, 0, 0, 135), anchor="lm")
    sd.text((cx, 508), greeting[:14], font=f_greet, fill=(0, 0, 0, 145), anchor="mm")
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=7))

    badge = _make_wechat_badge(badge_sz) if preset == "review" else _make_red_packet_avatar(badge_sz, sender_initial)
    overlay.alpha_composite(badge, dest=(badge_cx - badge_sz // 2, badge_cy - badge_sz // 2))

    od.text((text_x, badge_cy), sender_label, font=f_name, fill=(255, 236, 192, 255), anchor="lm")
    od.text((cx, 508), greeting[:14], font=f_greet, fill=(255, 244, 212, 255), anchor="mm")

    shadow.alpha_composite(overlay)
    return shadow


def _build_detail_lower_card(
    sender_label: str,
    greeting: str,
    amount: str,
    footer_hint: str,
    preset: str,
    sender_initial: str,
) -> Image.Image:
    """Build transparent RGBA lower detail block (PingFang SC + DIN Alternate Bold amount)."""
    block_h = 680
    card = Image.new("RGBA", (PHONE_W, block_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(card)
    cx = PHONE_W // 2

    f_name = _load_ui_font(48, role="medium")
    f_greet = _load_ui_font(36, role="regular")
    f_amt = _load_ui_font(150, role="amount")
    f_yuan = _load_ui_font(38, role="regular")
    f_foot = _load_ui_font(32, role="regular")

    bbox = draw.textbbox((0, 0), sender_label, font=f_name)
    tw = bbox[2] - bbox[0]
    badge_sz = 58
    gap = 18
    group_x0 = cx - (badge_sz + gap + tw) // 2
    badge_cx = group_x0 + badge_sz // 2
    badge_cy = 74
    badge = _make_wechat_badge(badge_sz) if preset == "review" else _make_red_packet_avatar(badge_sz, sender_initial)
    card.alpha_composite(badge, dest=(badge_cx - badge_sz // 2, badge_cy - badge_sz // 2))
    draw.text((group_x0 + badge_sz + gap, badge_cy), sender_label, font=f_name, fill=(26, 26, 30, 255), anchor="lm")

    draw.text((cx, 156), greeting[:16], font=f_greet, fill=(142, 142, 148, 255), anchor="mm")

    amt_str = (amount or "8.88").strip()
    ab = draw.textbbox((0, 0), amt_str, font=f_amt)
    yb = draw.textbbox((0, 0), "元", font=f_yuan)
    aw = ab[2] - ab[0]
    yw = yb[2] - yb[0]
    total_w = aw + 12 + yw
    ax0 = cx - total_w // 2
    gold_col = (198, 157, 94, 255)
    # Baseline-aligned amount + "元"
    draw.text((ax0 - ab[0], 350), amt_str, font=f_amt, fill=gold_col, anchor="ls")
    draw.text((ax0 + aw + 12 - yb[0], 348), "元", font=f_yuan, fill=gold_col, anchor="ls")

    foot_col = (184, 160, 122, 255) if preset == "review" else (142, 142, 148, 255)
    draw.text((cx, 446), footer_hint, font=f_foot, fill=foot_col, anchor="mm")
    return card


def _make_status_bar_overlay(out_w: int, out_h: int, scale_xy: float, dark_icons: bool) -> Image.Image:
    """Pre-render 2x supersampled crisp iOS Dynamic Island + status bar overlay."""
    ss = 2
    w_s = out_w * ss
    bar_h = max(48, int(round(118 * scale_xy))) * ss
    im = Image.new("RGBA", (w_s, bar_h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    s = scale_xy * ss
    fg = (255, 255, 255, 248) if dark_icons else (20, 20, 24, 248)

    # Time "9:41"
    f_time = _load_ui_font(max(16, int(round(44 * s))), role="time")
    d.text((int(round(138 * s)), int(round(62 * s))), "9:41", font=f_time, fill=fg, anchor="mm")

    # Sleek Dynamic Island pill with subtle lens reflection dot
    ix0, iy0 = int(round(448 * s)), int(round(27 * s))
    ix1, iy1 = int(round(794 * s)), int(round(97 * s))
    d.rounded_rectangle((ix0, iy0, ix1, iy1), radius=max(10, (iy1 - iy0) // 2), fill=(8, 8, 10, 255))
    lens_cx, lens_cy = int(round(744 * s)), int(round(62 * s))
    lr = max(3, int(round(11 * s)))
    d.ellipse((lens_cx - lr, lens_cy - lr, lens_cx + lr, lens_cy + lr), fill=(18, 22, 34, 255))
    lr_in = max(1, int(round(5 * s)))
    d.ellipse((lens_cx - lr_in, lens_cy - lr_in, lens_cx + lr_in, lens_cy + lr_in), fill=(32, 48, 78, 210))

    # Signal bars (4 rounded bars)
    bx0 = int(round(1010 * s))
    by_base = int(round(76 * s))
    bw = max(2, int(round(7.5 * s)))
    bgap = max(3, int(round(12 * s)))
    for idx, bh_ratio in enumerate((0.38, 0.56, 0.78, 1.0)):
        bh = max(4, int(round(28 * bh_ratio * s)))
        x = bx0 + idx * bgap
        d.rounded_rectangle((x, by_base - bh, x + bw, by_base), radius=max(1, bw // 2), fill=fg)

    # Apple-style Wi-Fi icon (3 clean arcs + dot)
    wx, wy = int(round(1084 * s)), int(round(74 * s))
    w_lw = max(2, int(round(4.4 * s)))
    for rad in (27, 17.5):
        r = max(4, int(round(rad * s)))
        d.arc((wx - r, wy - r, wx + r, wy + r), start=226, end=314, fill=fg, width=w_lw)
    dr = max(2, int(round(4.0 * s)))
    d.ellipse((wx - dr, wy - dr, wx + dr, wy + dr), fill=fg)

    # Sleek Apple battery pill with crisp green fill
    bat_x0, bat_y0 = int(round(1122 * s)), int(round(46 * s))
    bat_x1, bat_y1 = int(round(1188 * s)), int(round(78 * s))
    bat_border = (255, 255, 255, 130) if dark_icons else (20, 20, 24, 105)
    d.rounded_rectangle(
        (bat_x0, bat_y0, bat_x1, bat_y1),
        radius=max(4, int(round(9 * s))),
        outline=bat_border,
        width=max(2, int(round(3.0 * s))),
    )
    pad = max(2, int(round(4.2 * s)))
    d.rounded_rectangle(
        (bat_x0 + pad, bat_y0 + pad, bat_x1 - pad, bat_y1 - pad),
        radius=max(2, int(round(5 * s))),
        fill=(52, 199, 89, 255),
    )
    d.rounded_rectangle(
        (bat_x1 + max(2, int(round(3 * s))), int(round(55 * s)), bat_x1 + max(4, int(round(7 * s))), int(round(69 * s))),
        radius=2,
        fill=bat_border,
    )

    return im.resize((out_w, bar_h // ss), Image.Resampling.LANCZOS)


def _draw_home_indicator(canvas: Image.Image, scale_xy: float, dark_indicator: bool) -> None:
    w, _ = canvas.size
    draw = ImageDraw.Draw(canvas)
    ind_col = (20, 20, 24, 210) if dark_indicator else (245, 245, 248, 220)
    hw = int(round(434 * scale_xy))
    hh = max(4, int(round(13 * scale_xy)))
    hx0 = (w - hw) // 2
    hy0 = int(round(2644 * scale_xy))
    draw.rounded_rectangle((hx0, hy0, hx0 + hw, hy0 + hh), radius=hh // 2, fill=ind_col)


def _make_hud_icon_pack(scale_xy: float) -> dict[str, Image.Image]:
    """Pre-render 4x supersampled crisp HUD icons: back chevron, downward capsule, speaker on/off."""
    ss = 4
    s = scale_xy * ss

    # 1. Back chevron "<" with subtle halo
    cw = max(20, int(round(52 * scale_xy)))
    ch = max(20, int(round(52 * scale_xy)))
    chev = Image.new("RGBA", (cw * ss, ch * ss), (0, 0, 0, 0))
    cd = ImageDraw.Draw(chev)
    cx, cy = cw * ss // 2, ch * ss // 2
    sz = int(round(18 * s))
    cd.line([(cx + sz // 2, cy - sz), (cx - sz // 2, cy), (cx + sz // 2, cy + sz)], fill=(255, 255, 255, 245), width=max(4, int(round(6.5 * s))), joint="curve")
    chev_out = chev.resize((cw, ch), Image.Resampling.LANCZOS)

    # 2. Frosted translucent downward capsule "⌄"
    cap_w = max(40, int(round(134 * scale_xy)))
    cap_h = max(18, int(round(50 * scale_xy)))
    cap = Image.new("RGBA", (cap_w * ss, cap_h * ss), (0, 0, 0, 0))
    cpd = ImageDraw.Draw(cap)
    cpd.rounded_rectangle(
        (0, 0, cap_w * ss - 1, cap_h * ss - 1),
        radius=(cap_h * ss) // 2,
        fill=(18, 14, 12, 118),
        outline=(255, 255, 255, 42),
        width=max(2, int(round(2.0 * s))),
    )
    ccx, ccy = (cap_w * ss) // 2, (cap_h * ss) // 2
    cs = int(round(13 * s))
    cpd.line(
        [(ccx - cs, ccy - int(cs * 0.35)), (ccx, ccy + int(cs * 0.48)), (ccx + cs, ccy - int(cs * 0.35))],
        fill=(255, 255, 255, 238),
        width=max(4, int(round(5.0 * s))),
        joint="curve",
    )
    cap_out = cap.resize((cap_w, cap_h), Image.Resampling.LANCZOS)

    # 3. Speaker ON / OFF icons inside subtle frosted circle
    sw = max(24, int(round(76 * scale_xy)))
    def _make_spk(sound_on: bool) -> Image.Image:
        sp = Image.new("RGBA", (sw * ss, sw * ss), (0, 0, 0, 0))
        spd = ImageDraw.Draw(sp)
        spd.ellipse((2, 2, sw * ss - 3, sw * ss - 3), fill=(0, 0, 0, 68))
        scx, scy = (sw * ss) // 2, (sw * ss) // 2
        u = 10.5 * s
        col = (255, 255, 255, 245)
        spd.polygon([
            (scx - int(1.65 * u), scy - int(0.62 * u)),
            (scx - int(0.62 * u), scy - int(0.62 * u)),
            (scx + int(0.45 * u), scy - int(1.45 * u)),
            (scx + int(0.45 * u), scy + int(1.45 * u)),
            (scx - int(0.62 * u), scy + int(0.62 * u)),
            (scx - int(1.65 * u), scy + int(0.62 * u)),
        ], fill=col)
        lw = max(3, int(round(4.0 * s)))
        if sound_on:
            for mul in (1.18, 1.95):
                rr = int(round(u * mul))
                spd.arc((scx - int(0.4 * rr), scy - rr, scx + int(1.3 * rr), scy + rr), start=310, end=50, fill=col, width=lw)
        else:
            spd.line([(scx + int(0.95 * u), scy - int(0.85 * u)), (scx + int(1.95 * u), scy + int(0.85 * u))], fill=col, width=lw)
            spd.line([(scx + int(0.95 * u), scy + int(0.85 * u)), (scx + int(1.95 * u), scy - int(0.85 * u))], fill=col, width=lw)
        return sp.resize((sw, sw), Image.Resampling.LANCZOS)

    # 4. Champagne-gold close button "×"
    xw = max(32, int(round(98 * scale_xy)))
    xbtn = Image.new("RGBA", (xw * ss, xw * ss), (0, 0, 0, 0))
    xd = ImageDraw.Draw(xbtn)
    gold = (207, 169, 114, 238)
    pad = int(round(6 * s))
    xd.ellipse((pad, pad, xw * ss - pad, xw * ss - pad), outline=gold, width=max(3, int(round(4.5 * s))))
    xc = (xw * ss) // 2
    xr = int(round(16 * s))
    xlw = max(3, int(round(4.5 * s)))
    xd.line([(xc - xr, xc - xr), (xc + xr, xc + xr)], fill=gold, width=xlw)
    xd.line([(xc - xr, xc + xr), (xc + xr, xc - xr)], fill=gold, width=xlw)
    xbtn_out = xbtn.resize((xw, xw), Image.Resampling.LANCZOS)

    return {
        "chevron": chev_out,
        "capsule": cap_out,
        "spk_on": _make_spk(True),
        "spk_off": _make_spk(False),
        "close_x": xbtn_out,
    }


def _make_card_elevation_shadow(out_w: int, out_h: int, scale_xy: float) -> Image.Image:
    """Pre-render a soft ambient shadow behind the floating open-packet card."""
    sh = Image.new("RGBA", (out_w, out_h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    x0 = int(round((OPEN_CARD_DEST[0] + 48) * scale_xy))
    y0 = int(round((OPEN_CARD_DEST[1] + 115 + 14) * scale_xy))
    x1 = int(round((OPEN_CARD_DEST[0] + 1004) * scale_xy))
    y1 = int(round((OPEN_CARD_DEST[1] + 1697 + 14) * scale_xy))
    sd.rounded_rectangle((x0, y0, x1, y1), radius=max(8, int(round(28 * scale_xy))), fill=(0, 0, 0, 58))
    return sh.filter(ImageFilter.GaussianBlur(radius=max(4.0, 24.0 * scale_xy)))


def _make_iphone_studio_frame(
    screen_w: int,
    screen_h: int,
    out_h: int,
) -> tuple[Image.Image, tuple[int, int], Image.Image]:
    """
    Pre-render sleek Titanium Black iPhone 16 Pro hardware frame on a dark obsidian-slate studio backdrop.
    Returns (studio_canvas_rgba, (screen_x, screen_y), screen_corner_mask_L).
    """
    out_w = int(round(out_h * (9.0 / 16.0)))
    out_w -= out_w % 2
    out_w = max(out_w, screen_w + 48)

    # Dark obsidian-slate radial studio backdrop
    yy, xx = np.mgrid[0:out_h, 0:out_w].astype(np.float32)
    nx = (xx - out_w * 0.5) / (out_w * 0.55)
    ny = (yy - out_h * 0.42) / (out_h * 0.50)
    r2 = nx ** 2 + ny ** 2
    glow = np.exp(-1.5 * r2)
    bg = np.zeros((out_h, out_w, 4), dtype=np.uint8)
    bg[:, :, 0] = np.clip(14.0 + 24.0 * glow, 0, 255).astype(np.uint8)
    bg[:, :, 1] = np.clip(16.0 + 26.0 * glow, 0, 255).astype(np.uint8)
    bg[:, :, 2] = np.clip(22.0 + 34.0 * glow, 0, 255).astype(np.uint8)
    bg[:, :, 3] = 255
    canvas = Image.fromarray(bg, "RGBA")

    # Fit screen comfortably inside 9:16 canvas with balanced bezel & studio margin
    sx = (out_w - screen_w) // 2
    sy = (out_h - screen_h) // 2
    bezel = max(10, int(round(screen_w * 0.028)))
    rim = max(3, int(round(screen_w * 0.008)))
    scr_r = max(16, int(round(screen_w * 0.115)))

    bx0, by0 = sx - bezel, sy - bezel
    bx1, by1 = sx + screen_w + bezel, sy + screen_h + bezel
    ox0, oy0 = bx0 - rim, by0 - rim
    ox1, oy1 = bx1 + rim, by1 + rim
    outer_r = scr_r + bezel + rim
    bezel_r = scr_r + bezel

    # Soft studio floor & ambient device drop shadow
    sh = Image.new("RGBA", (out_w, out_h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    sd.rounded_rectangle(
        (ox0 - 6, oy0 + 18, ox1 + 6, oy1 + 30),
        radius=outer_r,
        fill=(0, 0, 0, 175),
    )
    sh = sh.filter(ImageFilter.GaussianBlur(radius=max(10, int(round(out_w * 0.032)))))
    canvas.alpha_composite(sh)

    # Side hardware buttons (silent/volume left, power right)
    d = ImageDraw.Draw(canvas)
    btn_w = max(2, int(round(rim * 1.15)))
    # Left action + volume up/down
    for top_frac, h_frac in ((0.18, 0.032), (0.245, 0.068), (0.335, 0.068)):
        by_a = int(round(oy0 + (oy1 - oy0) * top_frac))
        by_b = int(round(by_a + (oy1 - oy0) * h_frac))
        d.rounded_rectangle((ox0 - btn_w, by_a, ox0 + 2, by_b), radius=2, fill=(72, 74, 80, 255))
    # Right power button
    py_a = int(round(oy0 + (oy1 - oy0) * 0.27))
    py_b = int(round(py_a + (oy1 - oy0) * 0.095))
    d.rounded_rectangle((ox1 - 2, py_a, ox1 + btn_w, py_b), radius=2, fill=(72, 74, 80, 255))

    # Outer Titanium Metallic chassis + subtle specular rim
    d.rounded_rectangle(
        (ox0, oy0, ox1, oy1),
        radius=outer_r,
        fill=(62, 64, 70, 255),
        outline=(118, 120, 128, 220),
        width=max(1, rim // 2),
    )
    # Inner matte black glass bezel
    d.rounded_rectangle((bx0, by0, bx1, by1), radius=bezel_r, fill=(10, 10, 12, 255))

    # Screen rounded corner mask
    screen_mask = _rounded_mask((screen_w, screen_h), scr_r)
    return canvas, (sx, sy), screen_mask


def _draw_touch_ripple(canvas: Image.Image, cx: int, cy: int, progress: float, scale_xy: float) -> None:
    """Draw a subtle, non-intrusive translucent tap ripple at (cx, cy)."""
    if progress <= 0.0 or progress >= 1.0:
        return
    overlay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    r_ring = int(round((20 + 62 * _ease_out_cubic(progress)) * scale_xy))
    r_core = int(round((20 - 5 * progress) * scale_xy))
    alpha_ring = int(round(175 * (1.0 - progress)))
    alpha_core = int(round(125 * math.sin(progress * math.pi)))
    od.ellipse(
        (cx - r_ring, cy - r_ring, cx + r_ring, cy + r_ring),
        outline=(255, 255, 255, alpha_ring),
        width=max(2, int(round(4.5 * scale_xy))),
    )
    od.ellipse(
        (cx - r_core, cy - r_core, cx + r_core, cy + r_core),
        fill=(255, 255, 255, alpha_core),
    )
    canvas.alpha_composite(overlay)


def _draw_drag_hint(canvas: Image.Image, cx: int, y_start: int, y_end: int, progress: float, scale_xy: float) -> None:
    """Draw a subtle downward touch glide cue before expanding the story sheet."""
    if progress <= 0.0 or progress >= 1.0:
        return
    overlay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    p = _ease_in_out_cubic(progress)
    cy = int(round(y_start + (y_end - y_start) * p))
    fade = math.sin(progress * math.pi)
    a_fill = int(round(145 * fade))
    a_line = int(round(105 * fade))
    r = max(8, int(round(25 * scale_xy)))
    if cy > y_start + 6:
        od.line([(cx, y_start), (cx, cy)], fill=(255, 255, 255, a_line), width=max(3, int(round(7 * scale_xy))))
    od.ellipse(
        (cx - r, cy - r, cx + r, cy + r),
        fill=(255, 255, 255, a_fill),
        outline=(255, 240, 200, a_fill),
        width=max(2, int(round(3.5 * scale_xy))),
    )
    canvas.alpha_composite(overlay)


def _build_arc_mask_and_rim(
    out_w: int,
    out_h: int,
    arc_bottom_y: float,
    sag_px: float,
    rim_half_px: float,
) -> tuple[np.ndarray, np.ndarray]:
    """
    Compute anti-aliased convex downward arc mask for the top story viewport
    plus a crisp champagne-gold hairline rim along the arc boundary.
    """
    yy = np.arange(out_h, dtype=np.float32)[:, None]
    xx = np.arange(out_w, dtype=np.float32)[None, :]
    nx = (xx - (out_w - 1) * 0.5) / max(1.0, (out_w - 1) * 0.5)
    boundary = arc_bottom_y - sag_px * (nx ** 2)
    mask = np.clip(boundary - yy + 0.5, 0.0, 1.0)
    rim = np.clip(1.0 - np.abs(yy - boundary) / max(0.8, rim_half_px), 0.0, 1.0)
    return mask, rim


def _composite_with_alpha(dst: Image.Image, src: Image.Image, dest: tuple[int, int], alpha: float) -> None:
    if alpha <= 0.01:
        return
    if alpha >= 0.99:
        dst.alpha_composite(src, dest=dest)
        return
    arr = np.array(src, dtype=np.float32)
    arr[:, :, 3] *= alpha
    dst.alpha_composite(Image.fromarray(arr.astype(np.uint8), "RGBA"), dest=dest)


def _draw_story_hud_icons(
    canvas: Image.Image,
    scale_xy: float,
    arc_bottom_px: int,
    collapse_progress: float,
    has_audio: bool,
    short_name: Optional[str],
    preset: str,
    sender_initial: str,
    hud_icons: dict[str, Image.Image],
) -> None:
    w, _ = canvas.size

    # Top-left "<" chevron
    chev = hud_icons["chevron"]
    canvas.alpha_composite(
        chev,
        dest=(int(round(38 * scale_xy)), int(round(178 * scale_xy)) - chev.height // 2),
    )

    # Frosted translucent downward capsule "⌄"
    cap_alpha = max(0.0, 1.0 - collapse_progress * 1.85)
    if cap_alpha > 0.02:
        cap = hud_icons["capsule"]
        _composite_with_alpha(
            canvas,
            cap,
            dest=(w // 2 - cap.width // 2, arc_bottom_px - int(round(52 * scale_xy)) - cap.height // 2),
            alpha=cap_alpha,
        )

    # Top-right speaker icon (fades in on expansion)
    spk_alpha = max(0.0, min(1.0, (collapse_progress - 0.25) / 0.65))
    if spk_alpha > 0.02:
        spk = hud_icons["spk_on"] if has_audio else hud_icons["spk_off"]
        _composite_with_alpha(
            canvas,
            spk,
            dest=(int(round(1148 * scale_xy)) - spk.width // 2, int(round(178 * scale_xy)) - spk.height // 2),
            alpha=spk_alpha,
        )

    # Optional short_name attribution (only rendered if explicitly provided)
    if short_name:
        sn = short_name.strip()[:8]
        if sn:
            draw = ImageDraw.Draw(canvas)
            half_attr_alpha = int(round(255 * max(0.0, 1.0 - collapse_progress * 1.9)))
            if half_attr_alpha > 6:
                f_attr = _load_ui_font(max(11, int(round(30 * scale_xy))), role="regular")
                draw.text(
                    (w // 2, arc_bottom_px + int(round(48 * scale_xy))),
                    f"封面来自 {sn}",
                    font=f_attr,
                    fill=(146, 146, 152, half_attr_alpha),
                    anchor="mm",
                )
            exp_attr_alpha = int(round(255 * max(0.0, (collapse_progress - 0.35) / 0.65)))
            if exp_attr_alpha > 6:
                f_exp = _load_ui_font(max(12, int(round(34 * scale_xy))), role="medium")
                bbox = draw.textbbox((0, 0), sn, font=f_exp)
                tw = bbox[2] - bbox[0]
                bsz = max(14, int(round(40 * scale_xy)))
                gap = max(6, int(round(12 * scale_xy)))
                gx0 = w // 2 - (bsz + gap + tw) // 2
                by = arc_bottom_px - int(round(88 * scale_xy))
                badge = _make_wechat_badge(bsz) if preset == "review" else _make_red_packet_avatar(bsz, sender_initial)
                _composite_with_alpha(canvas, badge, dest=(gx0, by - bsz // 2), alpha=exp_attr_alpha / 255.0)
                draw.text(
                    (gx0 + bsz + gap, by),
                    sn,
                    font=f_exp,
                    fill=(255, 255, 255, exp_attr_alpha),
                    anchor="lm",
                )


def render_full_flow_preview_mp4(
    out_mp4_path: Path | str,
    cover_path: Optional[Path | str] = None,
    cover_video_path: Optional[Path | str] = None,
    cover_pendant_path: Optional[Path | str] = None,
    pendant_zip_path: Optional[Path | str] = None,
    bubble_pendant_path: Optional[Path | str] = None,
    story_path: Optional[Path | str] = None,
    story_video_path: Optional[Path | str] = None,
    source_dir: Optional[Path | str] = None,
    sender_name: Optional[str] = None,
    greeting: Optional[str] = None,
    short_name: Optional[str] = None,
    amount: str = "8.88",
    chat_theme: Literal["light", "dark"] = "light",
    preset: Literal["review", "showcase"] = "review",
    frame: Literal["screen", "iphone"] = "screen",
    show_touch: bool = True,
    fps: int = 30,
    height: int = 1920,
    open_hold_sec: float = 2.6,
    detail_hold_sec: float = 2.2,
) -> dict:
    """
    Render a clean, studio-grade 6-act WeChat phone-screen preview MP4:
    Chat Bubble -> Pop-in Open Packet -> 3D Coin Spin -> Split Reveal -> Half-Collapsed Detail ->
    Pull-Down Full-Screen Story (with synced audio if story_video has audio) -> Smooth Rebound.
    """
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        raise RuntimeError("未找到 ffmpeg，请先安装后再导出全流程实机预览视频。")

    if source_dir is not None:
        discovered = discover_bundle_assets(source_dir)
        cover_path = cover_path or discovered.get("cover")
        cover_video_path = cover_video_path or discovered.get("cover_video")
        cover_pendant_path = cover_pendant_path or discovered.get("cover_pendant")
        pendant_zip_path = pendant_zip_path or discovered.get("pendant_zip")
        bubble_pendant_path = bubble_pendant_path or discovered.get("bubble_pendant")
        story_path = story_path or discovered.get("story")
        story_video_path = story_video_path or discovered.get("story_video")

    if not cover_path and not cover_video_path:
        raise ValueError("必须至少提供 cover_path、cover_video_path 或包含有效素材的 source_dir。")

    fps = max(24, min(30, int(fps)))
    out_h = max(640, int(height))
    out_h -= out_h % 2

    if frame == "iphone":
        # Inner phone screen uses ~90% of studio frame height so bezel + titanium chassis sit cleanly in 9:16
        scr_h = max(560, int(round(out_h * 0.905)))
        scr_h -= scr_h % 2
        scale_xy = scr_h / float(PHONE_H)
        scr_w = int(round(PHONE_W * scale_xy))
        scr_w -= scr_w % 2
        scale_xy = scr_w / float(PHONE_W)
        studio_bg, scr_dest, scr_mask = _make_iphone_studio_frame(scr_w, scr_h, out_h)
        final_w, final_h = studio_bg.size
    else:
        scr_h = out_h
        scale_xy = scr_h / float(PHONE_H)
        scr_w = int(round(PHONE_W * scale_xy))
        scr_w -= scr_w % 2
        scale_xy = scr_w / float(PHONE_W)
        studio_bg, scr_dest, scr_mask = None, (0, 0), None
        final_w, final_h = scr_w, scr_h

    dark_mode = chat_theme == "dark"
    clean_sender = sender_name.strip() if sender_name and sender_name.strip() else None
    clean_short = short_name.strip()[:8] if short_name and short_name.strip() else None
    clean_greeting = (greeting or "恭喜发财，大吉大利").strip()

    if preset == "review":
        nav_title = "预览红包封面"
        if clean_sender:
            sender_label = (
                clean_sender
                if clean_sender.endswith(("红包", "封面"))
                else f"{clean_sender}的红包"
            )
        else:
            sender_label = "预览红包封面"
        footer_hint = "此界面仅用于预览红包封面"
    else:
        nav_title = clean_sender or clean_short or "微信好友"
        if clean_sender:
            sender_label = clean_sender if clean_sender.endswith("红包") else f"{clean_sender}的红包"
        elif clean_short:
            sender_label = f"{clean_short}的红包"
        else:
            sender_label = "好友的红包"
        footer_hint = "已存入零钱，可直接消费"

    sender_initial = (clean_sender or clean_short or "福")[0]

    has_story_video = bool(story_video_path and Path(story_video_path).is_file())
    has_story_image = bool(story_path and Path(story_path).is_file())
    has_story = has_story_video or has_story_image

    out_mp4 = Path(out_mp4_path)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)

        card_w = max(2, int(round(COVER_PENDANT_SIZE[0] * scale_xy)))
        card_h = max(2, int(round(COVER_PENDANT_SIZE[1] * scale_xy)))
        card_x = int(round(OPEN_CARD_DEST[0] * scale_xy))
        card_y = int(round(OPEN_CARD_DEST[1] * scale_xy))
        cov_w = max(2, int(round(COVER_SIZE[0] * scale_xy)))
        cov_w -= cov_w % 2
        cov_h = max(2, int(round(COVER_SIZE[1] * scale_xy)))
        cov_h -= cov_h % 2
        cov_in_card_x = int(round(48 * scale_xy))
        cov_in_card_y = int(round(115 * scale_xy))

        cover_frames_card: list[Image.Image] = []
        cover_static_full: Optional[Image.Image] = None
        if cover_path and Path(cover_path).is_file():
            cover_static_full = load_rgba(cover_path)

        clip_path = MASKS_DIR / "official_cover_clip_mask_1053x1746.png"
        if clip_path.exists():
            clip_alpha_1x = load_rgba(clip_path).crop((48, 115, 48 + 957, 115 + 1278)).getchannel("A")
            clip_alpha_scaled = clip_alpha_1x.resize((cov_w, cov_h), Image.Resampling.LANCZOS)
        else:
            clip_alpha_scaled = _rounded_mask((cov_w, cov_h), max(6, int(round(28 * scale_xy))))

        if cover_video_path and Path(cover_video_path).is_file():
            v_info = _probe_video_info(Path(cover_video_path))
            max_cv = max(24, min(int(math.ceil(v_info["duration"] * fps)) + 4, fps * 4))
            raw_cv = _extract_video_frames_scaled(
                ffmpeg_bin, Path(cover_video_path), tmp / "cv_frames", (cov_w, cov_h), fps, max_cv
            )
            for cf in raw_cv:
                if cf.size != (cov_w, cov_h):
                    cf = cf.resize((cov_w, cov_h), Image.Resampling.LANCZOS)
                masked = Image.new("RGBA", (cov_w, cov_h), (0, 0, 0, 0))
                masked.paste(cf, (0, 0), mask=clip_alpha_scaled)
                cover_frames_card.append(masked)
        if not cover_frames_card and cover_static_full is not None:
            fitted = ImageOps.fit(cover_static_full, (cov_w, cov_h), method=Image.Resampling.LANCZOS)
            masked = Image.new("RGBA", (cov_w, cov_h), (0, 0, 0, 0))
            masked.paste(fitted, (0, 0), mask=clip_alpha_scaled)
            cover_frames_card.append(masked)

        if cover_static_full is None:
            cover_static_full = cover_frames_card[0]

        pendant_frames_card: list[Image.Image] = []
        if pendant_zip_path and Path(pendant_zip_path).is_file():
            p_dir = tmp / "pframes"
            p_dir.mkdir(exist_ok=True)
            with zipfile.ZipFile(pendant_zip_path, "r") as zf:
                zf.extractall(p_dir)
            for p_png in sorted(p_dir.rglob("*.png"))[: fps * 4]:
                pendant_frames_card.append(load_rgba(p_png).resize((card_w, card_h), Image.Resampling.LANCZOS))
        elif cover_pendant_path and Path(cover_pendant_path).is_file():
            pendant_frames_card.append(
                load_rgba(cover_pendant_path).resize((card_w, card_h), Image.Resampling.LANCZOS)
            )

        bp_im = load_rgba(bubble_pendant_path) if bubble_pendant_path and Path(bubble_pendant_path).is_file() else None

        story_frames: list[Image.Image] = []
        story_audio_arr: Optional[np.ndarray] = None
        story_dur_sec = 2.6
        story_w = scr_w
        story_h_full = int(round(scr_w * (STORY_IMAGE_SIZE[1] / float(STORY_IMAGE_SIZE[0]))))
        story_h_full -= story_h_full % 2
        min_story_h = int(round(scr_h * ARC_FULL_RATIO)) + 8
        min_story_h += min_story_h % 2
        story_h_full = max(story_h_full, min_story_h)

        if has_story_video:
            sv_path = Path(story_video_path)  # type: ignore[arg-type]
            sv_info = _probe_video_info(sv_path)
            story_dur_sec = sv_info["duration"]
            max_sv = max(12, min(int(math.ceil(story_dur_sec * fps)) + 4, fps * 16))
            story_frames = _extract_video_frames_scaled(
                ffmpeg_bin, sv_path, tmp / "sv_frames", (story_w, story_h_full), fps, max_sv
            )
            if sv_info["has_audio"]:
                story_audio_arr = _extract_audio_pcm_stereo_44k(ffmpeg_bin, sv_path, tmp / "story_audio.wav")
        elif has_story_image:
            st_full = load_rgba(story_path)  # type: ignore[arg-type]
            story_frames = [ImageOps.fit(st_full, (story_w, story_h_full), method=Image.Resampling.LANCZOS)]
        else:
            story_frames = [
                ImageOps.fit(cover_static_full, (story_w, story_h_full), method=Image.Resampling.LANCZOS)
            ]

        has_audio = story_audio_arr is not None and len(story_audio_arr) > 0

        # Pre-render static UI layers at (scr_w, scr_h)
        status_light = _make_status_bar_overlay(scr_w, scr_h, scale_xy, dark_icons=False)
        status_dark = _make_status_bar_overlay(scr_w, scr_h, scale_xy, dark_icons=True)
        hud_icons = _make_hud_icon_pack(scale_xy)
        card_shadow = _make_card_elevation_shadow(scr_w, scr_h, scale_xy)

        chat_scene_full = _render_clean_chat_scene(
            cover_static_full,
            bp_im,
            nav_title=nav_title,
            short_name=clean_short,
            greeting=clean_greeting,
            dark_mode=dark_mode,
            preset=preset,
            sender_initial=sender_initial,
        )
        chat_scene_scaled = chat_scene_full.resize((scr_w, scr_h), Image.Resampling.LANCZOS)

        # iOS frosted glass backdrop behind open-packet card
        blurred_chat = chat_scene_scaled.filter(ImageFilter.GaussianBlur(radius=max(1.5, 4.5 * scale_xy)))
        veil_col = (14, 14, 18, 198) if dark_mode else (244, 244, 246, 196)
        chat_veiled = blurred_chat.copy()
        chat_veiled.alpha_composite(Image.new("RGBA", (scr_w, scr_h), veil_col))
        xbtn = hud_icons["close_x"]
        chat_veiled.alpha_composite(
            xbtn,
            dest=(int(round(621 * scale_xy)) - xbtn.width // 2, int(round(2320 * scale_xy)) - xbtn.height // 2),
        )

        flap_1x, front_coin_1x, back_coin_1x = _build_red_flap_and_coin_layers()
        flap_scaled = flap_1x.resize((card_w, card_h), Image.Resampling.LANCZOS)
        coin_px = max(48, int(round(300 * scale_xy)))
        front_coin_scaled = front_coin_1x.resize((coin_px, coin_px), Image.Resampling.LANCZOS)
        back_coin_scaled = back_coin_1x.resize((coin_px, coin_px), Image.Resampling.LANCZOS)

        open_text_1x = _build_open_text_overlay(sender_label, clean_greeting, preset, sender_initial)
        open_text_scaled = open_text_1x.resize((card_w, card_h), Image.Resampling.LANCZOS)

        detail_lower_1x = _build_detail_lower_card(
            sender_label, clean_greeting, amount, footer_hint, preset, sender_initial
        )
        detail_lower_h = max(120, int(round(680 * scale_xy)))
        detail_lower_scaled = detail_lower_1x.resize((scr_w, detail_lower_h), Image.Resampling.LANCZOS)

        # Timeline
        t_act1 = 1.35
        t_trans1 = 0.28
        t_act2 = max(1.4, float(open_hold_sec))
        t_coin = 0.72
        t_split = 0.38
        t_detail_hold = max(1.2, float(detail_hold_sec)) if has_story else 2.8

        if has_story:
            t_expand = 0.55
            if has_story_video:
                target_story_end = 2.0 * story_dur_sec if story_dur_sec <= 6.0 else story_dur_sec + 0.6
                elapsed_before_expand_end = t_detail_hold + t_expand
                t_act5 = max(3.0, min(15.0, target_story_end - elapsed_before_expand_end))
                if target_story_end <= elapsed_before_expand_end + 1.5:
                    t_act5 = max(3.0, story_dur_sec)
            else:
                t_act5 = 2.8
            t_collapse = 0.55
            t_end_hold = 0.75
        else:
            t_expand = 0.0
            t_act5 = 0.0
            t_collapse = 0.0
            t_end_hold = 0.0

        t1_end = t_act1
        t2_pop_end = t1_end + t_trans1
        t2_hold_end = t2_pop_end + t_act2
        t3_coin_end = t2_hold_end + t_coin
        t3_split_end = t3_coin_end + t_split
        t4_hold_end = t3_split_end + t_detail_hold
        t5_exp_end = t4_hold_end + t_expand
        t5_play_end = t5_exp_end + t_act5
        t6_col_end = t5_play_end + t_collapse
        total_dur = t6_col_end + t_end_hold
        total_frames = max(24, int(round(total_dur * fps)))

        n_cov = len(cover_frames_card)
        n_pend = len(pendant_frames_card)

        def compose_upper_card(t_open: float) -> Image.Image:
            c_idx = int(round(t_open * 24)) % n_cov if n_cov > 1 else 0
            card_top = Image.new("RGBA", (card_w, card_h), (0, 0, 0, 0))
            card_top.alpha_composite(cover_frames_card[c_idx], dest=(cov_in_card_x, cov_in_card_y))
            card_top.alpha_composite(open_text_scaled, dest=(0, 0))
            if n_pend > 0:
                p_idx = int(round(t_open * 24)) % n_pend if n_pend > 1 else 0
                card_top.alpha_composite(pendant_frames_card[p_idx], dest=(0, 0))
            return card_top

        arc_half_y = scr_h * ARC_HALF_RATIO
        arc_full_y = scr_h * ARC_FULL_RATIO
        sag_px = scr_h * ARC_SAG_RATIO
        rim_half_px = max(1.2, 2.0 * scale_xy)
        half_mask_cache, half_rim_cache = _build_arc_mask_and_rim(scr_w, scr_h, arc_half_y, sag_px, rim_half_px)
        full_mask_cache, full_rim_cache = _build_arc_mask_and_rim(scr_w, scr_h, arc_full_y, sag_px, rim_half_px)
        gold_rim_rgb = np.array([232.0, 200.0, 140.0], dtype=np.float32)

        def compose_detail_screen(t_global: float) -> tuple[Image.Image, bool]:
            t_story = max(0.0, t_global - t3_split_end)
            if t_global <= t4_hold_end:
                expand_p = 0.0
                arc_mask, arc_rim = half_mask_cache, half_rim_cache
                arc_bottom_y = arc_half_y
            elif t_global <= t5_exp_end:
                expand_p = _ease_out_cubic((t_global - t4_hold_end) / max(1e-6, t_expand))
                arc_bottom_y = arc_half_y + (arc_full_y - arc_half_y) * expand_p
                arc_mask, arc_rim = _build_arc_mask_and_rim(scr_w, scr_h, arc_bottom_y, sag_px, rim_half_px)
            elif t_global <= t5_play_end:
                expand_p = 1.0
                arc_mask, arc_rim = full_mask_cache, full_rim_cache
                arc_bottom_y = arc_full_y
            elif t_global <= t6_col_end:
                col_p = _ease_in_out_cubic((t_global - t5_play_end) / max(1e-6, t_collapse))
                expand_p = 1.0 - col_p
                arc_bottom_y = arc_half_y + (arc_full_y - arc_half_y) * expand_p
                arc_mask, arc_rim = _build_arc_mask_and_rim(scr_w, scr_h, arc_bottom_y, sag_px, rim_half_px)
            else:
                expand_p = 0.0
                arc_mask, arc_rim = half_mask_cache, half_rim_cache
                arc_bottom_y = arc_half_y

            if len(story_frames) > 1:
                sf_idx = int(math.floor(((t_story % story_dur_sec) / max(1e-6, story_dur_sec)) * len(story_frames))) % len(story_frames)
                sf_im = story_frames[sf_idx]
            else:
                sf_im = story_frames[0]
                if has_story_image and expand_p > 0.01:
                    zoom = 1.0 + 0.03 * math.sin(min(1.0, t_story / 5.0) * math.pi)
                    zw, zh = int(round(story_w * zoom)), int(round(story_h_full * zoom))
                    z_im = sf_im.resize((zw, zh), Image.Resampling.BILINEAR)
                    ox = (zw - story_w) // 2
                    oy = (zh - story_h_full) // 2
                    sf_im = z_im.crop((ox, oy, ox + story_w, oy + story_h_full))

            story_np = np.array(sf_im, dtype=np.float32)
            if story_np.shape[0] < scr_h:
                pad_np = np.zeros((scr_h, scr_w, 4), dtype=np.float32)
                pad_np[: story_np.shape[0], :, :] = story_np
                story_np = pad_np
            else:
                max_shift = max(0, min(story_h_full - int(round(arc_full_y)), int(round(120 * scale_xy))))
                shift_y = int(round(max_shift * (1.0 - expand_p)))
                story_np = story_np[shift_y : shift_y + scr_h, :scr_w, :]

            white_bg = np.full((scr_h, scr_w, 3), 255.0, dtype=np.float32)
            a3 = arc_mask[:, :, None]
            r3 = arc_rim[:, :, None] * 0.72
            comp_rgb = story_np[:, :, :3] * a3 + white_bg * (1.0 - a3)
            comp_rgb = comp_rgb * (1.0 - r3) + gold_rim_rgb[None, None, :] * r3
            page = Image.fromarray(np.clip(comp_rgb, 0, 255).astype(np.uint8), "RGB").convert("RGBA")

            lower_alpha = 1.0 - 0.72 * expand_p
            base_gap = (92 if clean_short else 44) * (1.0 - 0.82 * expand_p)
            lower_y = int(round(arc_bottom_y + base_gap * scale_xy))
            if lower_alpha > 0.05 and lower_y < scr_h:
                _composite_with_alpha(page, detail_lower_scaled, dest=(0, lower_y), alpha=lower_alpha)

            _draw_story_hud_icons(
                page,
                scale_xy=scale_xy,
                arc_bottom_px=int(round(arc_bottom_y)),
                collapse_progress=expand_p,
                has_audio=has_audio,
                short_name=clean_short,
                preset=preset,
                sender_initial=sender_initial,
                hud_icons=hud_icons,
            )

            if show_touch and has_story and (t4_hold_end - 0.50) <= t_global <= t4_hold_end:
                dp = (t_global - (t4_hold_end - 0.50)) / 0.50
                _draw_drag_hint(
                    page,
                    cx=scr_w // 2,
                    y_start=int(round(940 * scale_xy)),
                    y_end=int(round(1290 * scale_xy)),
                    progress=dp,
                    scale_xy=scale_xy,
                )

            return page, True

        def finalize_frame(scr_frame: Image.Image, dark_icons: bool, dark_indicator: bool) -> Image.Image:
            scr_frame.alpha_composite(status_dark if dark_icons else status_light, dest=(0, 0))
            _draw_home_indicator(scr_frame, scale_xy, dark_indicator=dark_indicator)
            if studio_bg is None:
                return scr_frame
            out_canvas = studio_bg.copy()
            rounded_scr = Image.new("RGBA", (scr_w, scr_h), (0, 0, 0, 0))
            rounded_scr.paste(scr_frame, (0, 0), mask=scr_mask)
            out_canvas.alpha_composite(rounded_scr, dest=scr_dest)
            return out_canvas

        raw_video_mp4 = tmp / "video_only.mp4"
        cmd_vid = [
            ffmpeg_bin,
            "-y",
            "-v",
            "error",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            f"{final_w}x{final_h}",
            "-r",
            str(fps),
            "-i",
            "pipe:0",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(raw_video_mp4),
        ]
        proc = subprocess.Popen(cmd_vid, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        assert proc.stdin is not None

        coin_cx = int(round(COIN_CENTER_PHONE[0] * scale_xy))
        coin_cy = int(round(COIN_CENTER_PHONE[1] * scale_xy))

        try:
            for f_idx in range(total_frames):
                t = f_idx / float(fps)

                if t < t1_end:
                    scr_frame = chat_scene_scaled.copy()
                    if show_touch and t >= (t1_end - 0.36):
                        tp = (t - (t1_end - 0.36)) / 0.36
                        _draw_touch_ripple(
                            scr_frame,
                            cx=int(round(572 * scale_xy)),
                            cy=int(round(518 * scale_xy)),
                            progress=tp,
                            scale_xy=scale_xy,
                        )
                    out_frame = finalize_frame(scr_frame, dark_icons=dark_mode, dark_indicator=not dark_mode)

                elif t < t2_pop_end:
                    p = (t - t1_end) / max(1e-6, t_trans1)
                    sc = 0.42 + 0.58 * _ease_out_back(p)
                    alpha_card = min(1.0, p * 2.2)

                    scr_frame = Image.blend(chat_scene_scaled, chat_veiled, min(1.0, p * 1.4))
                    _composite_with_alpha(scr_frame, card_shadow, dest=(0, 0), alpha=alpha_card)

                    card_full = compose_upper_card(0.0)
                    card_full.alpha_composite(flap_scaled, dest=(0, 0))
                    card_full.alpha_composite(
                        front_coin_scaled,
                        dest=(
                            int(round(COIN_CENTER_IN_PENDANT[0] * scale_xy)) - coin_px // 2,
                            int(round(COIN_CENTER_IN_PENDANT[1] * scale_xy)) - coin_px // 2,
                        ),
                    )
                    sw = max(4, int(round(card_w * sc)))
                    sh = max(4, int(round(card_h * sc)))
                    pop_card = card_full.resize((sw, sh), Image.Resampling.BILINEAR)
                    dx = card_x + (card_w - sw) // 2
                    dy = card_y + (card_h - sh) // 2
                    _composite_with_alpha(scr_frame, pop_card, dest=(dx, dy), alpha=alpha_card)
                    out_frame = finalize_frame(scr_frame, dark_icons=dark_mode, dark_indicator=not dark_mode)

                elif t < t2_hold_end:
                    t_open = t - t2_pop_end
                    scr_frame = chat_veiled.copy()
                    scr_frame.alpha_composite(card_shadow, dest=(0, 0))
                    card_top = compose_upper_card(t_open)
                    scr_frame.alpha_composite(card_top, dest=(card_x, card_y))
                    scr_frame.alpha_composite(flap_scaled, dest=(card_x, card_y))
                    scr_frame.alpha_composite(
                        front_coin_scaled, dest=(coin_cx - coin_px // 2, coin_cy - coin_px // 2)
                    )
                    if show_touch and t >= (t2_hold_end - 0.32):
                        tp = (t - (t2_hold_end - 0.32)) / 0.32
                        _draw_touch_ripple(scr_frame, cx=coin_cx, cy=coin_cy, progress=tp, scale_xy=scale_xy)
                    out_frame = finalize_frame(scr_frame, dark_icons=dark_mode, dark_indicator=not dark_mode)

                elif t < t3_coin_end:
                    t_open = t - t2_pop_end
                    cp = (t - t2_hold_end) / max(1e-6, t_coin)
                    theta = cp * 3.0 * math.pi
                    cos_v = math.cos(theta)
                    coin_face = front_coin_scaled if cos_v >= 0 else back_coin_scaled
                    cw = max(max(6, int(round(10 * scale_xy))), int(round(coin_px * abs(cos_v))))
                    spun_coin = coin_face.resize((cw, coin_px), Image.Resampling.BILINEAR)
                    # Subtle specular glint as coin catches light during spin
                    glint = 1.0 + 0.10 * (1.0 - abs(cos_v))
                    if glint > 1.02:
                        s_arr = np.array(spun_coin, dtype=np.float32)
                        s_arr[:, :, :3] = np.clip(s_arr[:, :, :3] * glint, 0, 255)
                        spun_coin = Image.fromarray(s_arr.astype(np.uint8), "RGBA")

                    scr_frame = chat_veiled.copy()
                    scr_frame.alpha_composite(card_shadow, dest=(0, 0))
                    card_top = compose_upper_card(t_open)
                    scr_frame.alpha_composite(card_top, dest=(card_x, card_y))
                    scr_frame.alpha_composite(flap_scaled, dest=(card_x, card_y))
                    scr_frame.alpha_composite(spun_coin, dest=(coin_cx - cw // 2, coin_cy - coin_px // 2))
                    out_frame = finalize_frame(scr_frame, dark_icons=dark_mode, dark_indicator=not dark_mode)

                elif t < t3_split_end:
                    t_open = t - t2_pop_end
                    sp = (t - t3_coin_end) / max(1e-6, t_split)
                    ease_sp = _ease_in_cubic(sp)
                    fade_sp = max(0.0, 1.0 - (sp ** 1.6))

                    scr_frame, dark_icons = compose_detail_screen(t)
                    card_top = compose_upper_card(t_open)
                    up_dy = int(round(-1580 * scale_xy * ease_sp))
                    dn_dy = int(round(+1180 * scale_xy * ease_sp))
                    _composite_with_alpha(scr_frame, card_top, dest=(card_x, card_y + up_dy), alpha=fade_sp)
                    _composite_with_alpha(scr_frame, flap_scaled, dest=(card_x, card_y + dn_dy), alpha=fade_sp)
                    out_frame = finalize_frame(scr_frame, dark_icons=dark_icons, dark_indicator=True)

                else:
                    scr_frame, dark_icons = compose_detail_screen(t)
                    out_frame = finalize_frame(scr_frame, dark_icons=dark_icons, dark_indicator=True)

                proc.stdin.write(out_frame.convert("RGB").tobytes())

            proc.stdin.close()
            stderr_out = proc.stderr.read().decode("utf-8", errors="ignore") if proc.stderr else ""
            ret = proc.wait()
            if ret != 0:
                raise RuntimeError(f"FFmpeg 渲染全流程预览视频失败:\n{stderr_out[-800:]}")
        finally:
            if proc.stdin and not proc.stdin.closed:
                proc.stdin.close()
            if proc.stderr and not proc.stderr.closed:
                proc.stderr.close()
            if proc.poll() is None:
                proc.kill()
                proc.wait()

        if has_audio and story_audio_arr is not None:
            sr = 44100
            n_audio_total = int(round(total_dur * sr))
            master = np.zeros((n_audio_total, 2), dtype=np.float32)

            idx_unmute = int(round(t5_exp_end * sr))
            idx_mute_end = int(round(t6_col_end * sr))
            n_src = len(story_audio_arr)
            if n_src > 0 and idx_mute_end > idx_unmute:
                sample_pos = np.arange(idx_unmute, min(n_audio_total, idx_mute_end))
                t_samples = sample_pos / float(sr)
                src_idx = (np.round((t_samples - t3_split_end) * sr).astype(np.int64)) % n_src
                seg = story_audio_arr[src_idx].copy()

                fade_in_n = min(len(seg), int(0.08 * sr))
                if fade_in_n > 1:
                    seg[:fade_in_n] *= np.linspace(0.0, 1.0, fade_in_n, dtype=np.float32)[:, None]
                fade_out_n = min(len(seg), int(0.35 * sr))
                if fade_out_n > 1:
                    seg[-fade_out_n:] *= np.linspace(1.0, 0.0, fade_out_n, dtype=np.float32)[:, None]
                master[sample_pos] = seg

            master_wav = tmp / "master_audio.wav"
            pcm = np.clip(master * 32767.0, -32768, 32767).astype(np.int16)
            with wave.open(str(master_wav), "wb") as wf:
                wf.setnchannels(2)
                wf.setsampwidth(2)
                wf.setframerate(sr)
                wf.writeframes(pcm.tobytes())

            subprocess.run(
                [
                    ffmpeg_bin,
                    "-y",
                    "-v",
                    "error",
                    "-i",
                    str(raw_video_mp4),
                    "-i",
                    str(master_wav),
                    "-c:v",
                    "copy",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "128k",
                    "-ar",
                    "44100",
                    "-ac",
                    "2",
                    "-movflags",
                    "+faststart",
                    "-shortest",
                    str(out_mp4),
                ],
                capture_output=True,
                text=True,
                check=True,
            )
        else:
            shutil.copy2(raw_video_mp4, out_mp4)

    return {
        "path": str(out_mp4),
        "resolution": f"{final_w}x{final_h}",
        "fps": fps,
        "total_frames": total_frames,
        "duration_sec": round(total_dur, 2),
        "preset": preset,
        "frame": frame,
        "chat_theme": chat_theme,
        "show_touch": show_touch,
        "has_cover_video": bool(cover_video_path and Path(cover_video_path).is_file()),
        "has_pendant_zip": bool(pendant_zip_path and Path(pendant_zip_path).is_file()),
        "has_bubble_pendant": bp_im is not None,
        "has_story": has_story,
        "has_story_video": has_story_video,
        "has_audio": has_audio,
        "t_unmute_sec": round(t5_exp_end, 2) if has_audio else None,
        "bytes": out_mp4.stat().st_size,
        "size_kb": round(out_mp4.stat().st_size / 1024, 1),
    }
