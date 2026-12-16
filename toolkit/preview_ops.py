"""
Genuine 2026 WeChat Official UI Multi-Scene Preview Compositor:
1. Open-Packet Scene (`拆红包页`, 1242x2688): Official PSD UI + optional 1053x1746 Cover Pendant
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
from PIL import Image, ImageDraw, ImageOps

from .flow_preview import (
    ARC_HALF_RATIO,
    ARC_SAG_RATIO,
    FLOW_FRAME_CHOICES,
    FLOW_PRESET_CHOICES,
    PHONE_H,
    PHONE_W,
    _build_arc_mask_and_rim,
    _build_detail_lower_card,
    _make_hud_icon_pack,
    discover_bundle_assets,
    render_full_flow_preview_mp4,
)
from .image_ops import load_font, load_rgba
from .specs import (
    BUBBLE_PENDANT_IN_CANVAS,
    BUBBLE_PENDANT_SIZE,
    COVER_PENDANT_SIZE,
    COVER_SIZE,
    STORY_IMAGE_SIZE,
)
from .ui_procedural import (
    build_bubble_composite_canvas,
    build_open_bg_layer,
    build_open_packet_ui_layer,
    build_story_ui_layer,
)
from .zip_safety import safe_extract_zip


def _rounded_mask(size: tuple[int, int], radius: int) -> Image.Image:
    mask = Image.new("L", size, 0)
    draw = ImageDraw.Draw(mask)
    draw.rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), radius=radius, fill=255)
    return mask


def render_open_packet_scene(
    cover_img: Image.Image,
    cover_pendant_img: Optional[Image.Image] = None,
    sender_name: Optional[str] = None,
    greeting: Optional[str] = None,
) -> Image.Image:
    """Composite 1242x2688 WeChat Open-Packet preview using procedural 1:1 UI layers."""
    scene = build_open_bg_layer()
    sub = Image.new("RGBA", COVER_PENDANT_SIZE, (0, 0, 0, 0))

    cover_fitted = ImageOps.fit(cover_img.convert("RGBA"), COVER_SIZE, method=Image.Resampling.LANCZOS)
    rmask = _rounded_mask(COVER_SIZE, 28)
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

    scene.alpha_composite(sub, dest=(94, 471))
    return scene


def render_chat_bubble_scene(
    cover_img: Image.Image,
    bubble_pendant_img: Optional[Image.Image] = None,
    bubble_crop_y_ratio: float = 0.48,
    short_name: Optional[str] = None,
    dark_mode: bool = False,
) -> Image.Image:
    """Composite 1242x2688 WeChat Chat Bubble preview (Light or Dark mode) + 480x384 Bubble Pendant."""

    bg_col = (17, 17, 19, 255) if dark_mode else (237, 237, 237, 255)
    nav_col = (24, 24, 27, 255) if dark_mode else (237, 237, 237, 255)
    div_col = (46, 46, 50, 255) if dark_mode else (218, 218, 218, 255)
    bar_col = (28, 28, 32, 255) if dark_mode else (247, 247, 247, 255)
    inp_col = (44, 44, 48, 255) if dark_mode else (255, 255, 255, 255)
    nav_txt = (238, 238, 242, 255) if dark_mode else (25, 25, 25, 255)

    scene = Image.new("RGBA", (1242, 2688), bg_col)
    s_draw = ImageDraw.Draw(scene)
    s_draw.rectangle((0, 0, 1242, 240), fill=nav_col)
    s_draw.line([(0, 240), (1242, 240)], fill=div_col, width=2)
    s_draw.rectangle((0, 2460, 1242, 2688), fill=bar_col)
    s_draw.line([(0, 2460), (1242, 2460)], fill=div_col, width=2)
    s_draw.rounded_rectangle((180, 2492, 980, 2596), radius=16, fill=inp_col)
    s_draw.rounded_rectangle((64, 356, 184, 476), radius=16, fill=(215, 58, 52, 255))

    f_nav = load_font(46)
    f_av = load_font(48)
    mode_tag = "深色模式" if dark_mode else "浅色模式"
    s_draw.text((621, 175), f"春节亲友群 · {mode_tag}", font=f_nav, fill=nav_txt, anchor="mm")
    s_draw.text((124, 416), (short_name or "福")[0], font=f_av, fill=(255, 238, 195, 255), anchor="mm")
    s_draw.polygon([(196, 416), (214, 400), (214, 432)], fill=(250, 157, 59, 255))

    sub = build_bubble_composite_canvas(
        cover_img=cover_img,
        bubble_crop_y_ratio=bubble_crop_y_ratio,
        short_name=short_name,
    )

    if bubble_pendant_img is not None:
        bp = bubble_pendant_img.convert("RGBA")
        if bp.size != BUBBLE_PENDANT_SIZE:
            bp = bp.resize(BUBBLE_PENDANT_SIZE, Image.Resampling.LANCZOS)
        sub.alpha_composite(bp, dest=(BUBBLE_PENDANT_IN_CANVAS.x, BUBBLE_PENDANT_IN_CANVAS.y))

    scene.alpha_composite(sub, dest=(212, 296))

    # Add a 1.5x full-span magnified bubble-pendant inspection loupe in the empty lower chat area
    # covering BOTH top (y=0..96) and bottom (y=312..384) breakout zones so any clipping is immediately visible!
    if bubble_pendant_img is not None:
        loupe_src = scene.crop((212, 286, 212 + 720, 286 + 404))
        lw, lh = 1080, 606
        loupe_zoom = loupe_src.resize((lw, lh), Image.Resampling.LANCZOS)
        box_x, box_y = 81, 920
        card_fill = (32, 32, 36, 255) if dark_mode else (250, 250, 252, 255)
        border_col = (82, 82, 92, 220) if dark_mode else (200, 202, 210, 235)
        cap_col = (210, 214, 224, 255) if dark_mode else (75, 78, 86, 255)
        s_draw.rounded_rectangle((box_x - 16, box_y - 72, box_x + lw + 16, box_y + lh + 24), radius=24, fill=card_fill, outline=border_col, width=3)
        s_draw.text(
            (621, box_y - 36),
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
) -> Image.Image:
    """Composite 1242x2688 WeChat Cover Story detail page using procedural scrim overlay."""
    scene = Image.new("RGBA", (1242, 2688), (24, 24, 28, 255))

    fitted = ImageOps.fit(story_img.convert("RGBA"), STORY_IMAGE_SIZE, method=Image.Resampling.LANCZOS)
    scaled_story = fitted.resize((1242, 2070), Image.Resampling.LANCZOS)
    scene.alpha_composite(scaled_story, dest=(0, 0))
    scene.alpha_composite(build_story_ui_layer(), dest=(0, 0))

    if short_name or story_caption:
        draw = ImageDraw.Draw(scene)
        if story_caption:
            draw.text((84, 1850), story_caption[:40], font=load_font(36), fill=(255, 255, 255, 235))
        if short_name:
            draw.text((160, 1955), short_name[:8], font=load_font(34), fill=(255, 240, 205, 245))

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
    Generate a 1242x1344 side-by-side Cover Story inspection image comparing:
    - Left phone: half-collapsed default detail view (ARC_HALF_RATIO=0.425, ARC_SAG_RATIO=0.042,
      champagne-gold rim, downward capsule '⌄', white detail backdrop with avatar/sender/amount)
    - Right phone: full pull-down expanded story view with bottom dark vignette scrim
    """
    fitted = ImageOps.fit(story_img.convert("RGBA"), STORY_IMAGE_SIZE, method=Image.Resampling.LANCZOS)
    scaled_story = fitted.resize((PHONE_W, 2070), Image.Resampling.LANCZOS)

    story_np = np.zeros((PHONE_H, PHONE_W, 4), dtype=np.float32)
    story_np[:2070, :, :] = np.array(scaled_story, dtype=np.float32)

    arc_half_y = PHONE_H * ARC_HALF_RATIO
    sag_px = PHONE_H * ARC_SAG_RATIO
    arc_mask, arc_rim = _build_arc_mask_and_rim(PHONE_W, PHONE_H, arc_half_y, sag_px, 2.2)

    white_bg = np.full((PHONE_H, PHONE_W, 3), 255.0, dtype=np.float32)
    gold_rim_rgb = np.array([232.0, 200.0, 140.0], dtype=np.float32)
    a3 = arc_mask[:, :, None]
    r3 = arc_rim[:, :, None] * 0.78
    comp_rgb = story_np[:, :, :3] * a3 + white_bg * (1.0 - a3)
    comp_rgb = comp_rgb * (1.0 - r3) + gold_rim_rgb[None, None, :] * r3
    left_phone = Image.fromarray(np.clip(comp_rgb, 0, 255).astype(np.uint8)).convert("RGBA")

    hud = _make_hud_icon_pack(1.0)
    chev = hud["chevron"]
    cap = hud["capsule"]
    arc_bottom_px = int(round(arc_half_y))
    left_phone.alpha_composite(chev, dest=(38, 178 - chev.height // 2))
    left_phone.alpha_composite(cap, dest=(PHONE_W // 2 - cap.width // 2, arc_bottom_px - 52 - cap.height // 2))

    clean_sender = sender_name.strip() if sender_name and sender_name.strip() else None
    clean_short = short_name.strip()[:8] if short_name and short_name.strip() else None
    disp_greet = (greeting or "恭喜发财，大吉大利").strip()
    if clean_sender:
        sender_label = clean_sender if clean_sender.endswith(("红包", "封面")) else f"{clean_sender}的红包"
    elif clean_short:
        sender_label = f"{clean_short}的红包"
    else:
        sender_label = "三看玩点AI的红包"
    sender_initial = (clean_sender or clean_short or "福")[0]

    if clean_short:
        ldraw = ImageDraw.Draw(left_phone)
        ldraw.text(
            (PHONE_W // 2, arc_bottom_px + 48),
            f"封面来自 {clean_short}",
            font=load_font(30),
            fill=(146, 146, 152, 255),
            anchor="mm",
        )

    lower_card = _build_detail_lower_card(
        sender_label=sender_label,
        greeting=disp_greet,
        amount=amount,
        footer_hint="已存入零钱，可直接消费",
        preset="showcase",
        sender_initial=sender_initial,
    )
    lower_y = arc_bottom_px + (92 if clean_short else 48)
    left_phone.alpha_composite(lower_card, dest=(0, lower_y))

    right_phone = render_story_scene(story_img, short_name=short_name, story_caption=story_caption)

    board_w, board_h = 1242, 1344
    board = Image.new("RGBA", (board_w, board_h), (24, 22, 26, 255))
    draw = ImageDraw.Draw(board)
    draw.text(
        (board_w // 2, 46),
        "封面故事 · 未下拉折叠态 vs 下拉完整态 自检",
        font=load_font(32),
        fill=(255, 230, 185, 255),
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
        thumb = phone_img.resize((card_w, card_h), Image.Resampling.LANCZOS)
        rmask = _rounded_mask((card_w, card_h), 28)
        card = Image.new("RGBA", (card_w, card_h), (0, 0, 0, 0))
        card.paste(thumb, (0, 0), mask=rmask)
        board.alpha_composite(card, dest=(x, top_y))
        draw.rounded_rectangle((x, top_y, x + card_w, top_y + card_h), radius=28, outline=(90, 80, 75, 210), width=2)
        draw.text((x + card_w // 2, top_y - 26), label, font=f_label, fill=(220, 216, 210, 255), anchor="mm")

    return board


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
    bubble_crop_y_ratio: float = 0.48,
) -> dict:
    """Generate a studio-quality official-UI presentation board + individual scene PNGs."""
    cover_im = load_rgba(cover_path)
    cp_im = load_rgba(cover_pendant_path) if cover_pendant_path and Path(cover_pendant_path).exists() else None
    bp_im = load_rgba(bubble_pendant_path) if bubble_pendant_path and Path(bubble_pendant_path).exists() else None
    st_im = load_rgba(story_path) if story_path and Path(story_path).exists() else cover_im

    s_open = render_open_packet_scene(cover_im, cp_im, sender_name=sender_name, greeting=greeting)
    s_chat_light = render_chat_bubble_scene(
        cover_im, bp_im, bubble_crop_y_ratio=bubble_crop_y_ratio, short_name=short_name, dark_mode=False
    )
    s_chat_dark = render_chat_bubble_scene(
        cover_im, bp_im, bubble_crop_y_ratio=bubble_crop_y_ratio, short_name=short_name, dark_mode=True
    )
    s_story = render_story_scene(st_im, short_name=short_name)
    s_story_compare = render_story_fold_compare_scene(
        st_im,
        sender_name=sender_name,
        greeting=greeting,
        short_name=short_name,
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
    s_story.resize((621, 1344), Image.Resampling.LANCZOS).convert("RGB").save(story_file, optimize=True)
    s_story_compare.convert("RGB").save(story_compare_file, optimize=True)

    cards: list[tuple[str, Image.Image]] = [("1. 拆红包页（主封面 + 封面挂件）", s_open)]
    if chat_theme == "light":
        cards.append(("2. 聊天窗口气泡（浅色模式）", s_chat_light))
    elif chat_theme == "dark":
        cards.append(("2. 聊天窗口气泡（深色模式）", s_chat_dark))
    else:
        cards.append(("2. 聊天气泡（浅色模式）", s_chat_light))
        cards.append(("3. 聊天气泡（深色模式）", s_chat_dark))
    cards.append((f"{len(cards) + 1}. 红包详情页（封面故事）", s_story))

    card_w, card_h = 540 if len(cards) == 4 else 621, 1168 if len(cards) == 4 else 1344
    gap = 48 if len(cards) == 4 else 64
    margin_x = 64 if len(cards) == 4 else 85
    top_y = 148
    board_w = margin_x * 2 + card_w * len(cards) + gap * (len(cards) - 1)
    board_h = top_y + card_h + 64

    board = Image.new("RGBA", (board_w, board_h), (24, 22, 26, 255))
    draw = ImageDraw.Draw(board)
    f_header = load_font(38)
    f_label = load_font(24 if len(cards) == 4 else 28)

    mode_tag = "异形挂件版" if (cp_im or bp_im) else "标准静态版"
    draw.text(
        (board_w // 2, 56),
        f"三看·微信红包封面助手 ｜ 官方 1:1 UI 实机模拟总览（{mode_tag} · 仅供本地预览切勿上传）",
        font=f_header,
        fill=(255, 230, 185, 255),
        anchor="mm",
    )

    for idx, (title, img) in enumerate(cards):
        x = margin_x + idx * (card_w + gap)
        thumb = img.resize((card_w, card_h), Image.Resampling.LANCZOS)
        rmask = _rounded_mask((card_w, card_h), 32)
        card = Image.new("RGBA", (card_w, card_h), (0, 0, 0, 0))
        card.paste(thumb, (0, 0), mask=rmask)
        board.alpha_composite(card, dest=(x, top_y))
        draw.rounded_rectangle((x, top_y, x + card_w, top_y + card_h), radius=32, outline=(90, 80, 75, 200), width=2)
        draw.text((x + card_w // 2, top_y - 28), title, font=f_label, fill=(215, 210, 205, 255), anchor="mm")

    board.convert("RGB").save(out_board, format="PNG", optimize=True)
    res = {
        "board": str(out_board),
        "open_scene": str(open_file),
        "chat_scene_light": str(chat_file),
        "story_scene": str(story_file),
        "story_fold_compare": str(story_compare_file),
    }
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

    if cover_video_path and Path(cover_video_path).exists() and ffmpeg_bin:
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
    elif cover_path and Path(cover_path).exists():
        cover_frames = [load_rgba(cover_path)]
    else:
        raise ValueError("必须提供 cover_path 或 cover_video_path 之一。")

    if pendant_zip_path and Path(pendant_zip_path).exists():
        p_dir = tmp / "pframes"
        extracted_pngs = safe_extract_zip(pendant_zip_path, p_dir, allowed_suffixes=(".png",))
        pendant_frames = [load_rgba(p) for p in extracted_pngs[:max_frames]]
    elif static_pendant_path and Path(static_pendant_path).exists():
        pendant_frames = [load_rgba(static_pendant_path)]

    return cover_frames, pendant_frames


def render_animated_open_preview_gif(
    out_gif_path: Path | str,
    cover_path: Optional[Path | str] = None,
    cover_video_path: Optional[Path | str] = None,
    pendant_zip_path: Optional[Path | str] = None,
    static_pendant_path: Optional[Path | str] = None,
    sender_name: Optional[str] = None,
    greeting: Optional[str] = None,
    max_frames: int = 48,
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
