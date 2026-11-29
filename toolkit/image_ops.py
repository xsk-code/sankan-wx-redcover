"""
Static Cover, Shaped Pendant Auto-Splitter, Magenta Violation Diagnostic,
sRGB Conversion, PNG Quantizer (libimagequant with Pillow FASTOCTREE fallback),
Visual Alignment Guides, and Layered Anti-UI-Pollution Prompt Builder.
"""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from typing import Literal, Optional

import numpy as np
from PIL import Image, ImageCms, ImageDraw, ImageFilter, ImageFont, ImageOps

try:
    import imagequant  # type: ignore
except ImportError:
    imagequant = None

from .specs import (
    BUBBLE_PENDANT_FORBIDDEN_RECT,
    BUBBLE_PENDANT_SAFE_BYTES,
    BUBBLE_PENDANT_SIZE,
    COVER_BOTTOM_FLAP_ZONE,
    COVER_IN_PENDANT_RECT,
    COVER_OPEN_BUTTON_CENTER,
    COVER_OPEN_BUTTON_RADIUS,
    COVER_OPEN_BUTTON_ZONE,
    COVER_PENDANT_FORBIDDEN_RECT,
    COVER_PENDANT_SAFE_BYTES,
    COVER_PENDANT_SIZE,
    COVER_SAFE_BYTES,
    COVER_SAFE_SUBJECT,
    COVER_SAFE_TEXT_BAND,
    COVER_SIZE,
    COVER_TOP_OVERLAY,
    GUIDES_DIR,
    REDPACKET_CARD_IN_PENDANT_RECT,
    STORY_IMAGE_SAFE_BYTES,
    STORY_IMAGE_SIZE,
    Rect,
)


def find_chinese_font(custom_font: Optional[str] = None) -> Optional[str]:
    if custom_font and Path(custom_font).is_file():
        return custom_font
    candidates = [
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/Hiragino Sans GB.ttc",
        "/System/Library/Fonts/STHeiti Medium.ttc",
        "/System/Library/Fonts/STHeiti Light.ttc",
        "/System/Library/Fonts/Supplemental/Songti.ttc",
        "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
        "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/msyhbd.ttc",
        "C:/Windows/Fonts/simhei.ttf",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    ]
    return next((p for p in candidates if Path(p).is_file()), None)


def load_font(size: int, custom_font: Optional[str] = None) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    fp = find_chinese_font(custom_font)
    if fp:
        try:
            return ImageFont.truetype(fp, size)
        except Exception:
            pass
    return ImageFont.load_default()


def get_srgb_icc_bytes() -> bytes:
    srgb_profile = ImageCms.createProfile("sRGB")
    return ImageCms.ImageCmsProfile(srgb_profile).tobytes()


def convert_to_srgb_rgba(im: Image.Image) -> Image.Image:
    """Convert any PIL image (with optional ICC profile) into sRGB RGBA."""
    im = ImageOps.exif_transpose(im)
    icc_raw = im.info.get("icc_profile")
    if icc_raw:
        try:
            src_profile = ImageCms.ImageCmsProfile(BytesIO(icc_raw))
            dst_profile = ImageCms.createProfile("sRGB")
            rgba = im.convert("RGBA")
            rgb = rgba.convert("RGB")
            alpha = rgba.getchannel("A")
            rgb_srgb = ImageCms.profileToProfile(rgb, src_profile, dst_profile, outputMode="RGB")
            rgb_srgb.putalpha(alpha)
            return rgb_srgb
        except Exception:
            pass
    return im.convert("RGBA")


def load_rgba(path: Path | str) -> Image.Image:
    with Image.open(path) as im:
        return convert_to_srgb_rgba(im)


def quantize_pil_rgba(
    img: Image.Image,
    max_colors: int = 256,
    min_quality: int = 45,
    max_quality: int = 92,
    dithering: float = 0.6,
) -> tuple[Image.Image, str]:
    """Quantize RGBA/RGB image using libimagequant if installed, otherwise Pillow FASTOCTREE."""
    if imagequant is not None:
        q = imagequant.quantize_pil_image(
            img.convert("RGBA"),
            dithering_level=dithering,
            max_colors=max_colors,
            min_quality=min_quality,
            max_quality=max_quality,
        )
        return q, f"imagequant(colors={max_colors},q={min_quality}-{max_quality})"

    if img.mode == "RGBA":
        q = img.quantize(
            colors=max_colors,
            method=Image.Quantize.FASTOCTREE,
            dither=Image.Dither.FLOYDSTEINBERG if dithering > 0 else Image.Dither.NONE,
        )
        return q, f"pillow_fastoctree(colors={max_colors})"
    q = img.convert("RGB").quantize(colors=max_colors, method=Image.Quantize.MEDIANCUT)
    return q, f"pillow_mediancut(colors={max_colors})"


def save_jpeg_under_limit(
    image: Image.Image,
    out_path: Path,
    max_bytes: int = COVER_SAFE_BYTES,
    bg_color: tuple[int, int, int] = (196, 48, 43),
) -> dict:
    """Convert RGBA/RGB image to sRGB JPEG guaranteed <= max_bytes."""
    if image.mode == "RGBA":
        bg = Image.new("RGBA", image.size, (*bg_color, 255))
        rgb = Image.alpha_composite(bg, image).convert("RGB")
    else:
        rgb = image.convert("RGB")

    srgb_bytes = get_srgb_icc_bytes()
    best = None
    for q in range(96, 19, -1):
        buf = BytesIO()
        rgb.save(
            buf,
            format="JPEG",
            quality=q,
            optimize=True,
            progressive=True,
            subsampling=0 if q >= 90 else 2,
            icc_profile=srgb_bytes,
        )
        if buf.tell() <= max_bytes:
            best = (q, buf.getvalue())
            break

    if best is None:
        raise ValueError(f"无法将图片压缩至 {max_bytes} 字节以内，请降低画面噪点复杂度。")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(best[1])
    return {
        "path": str(out_path),
        "width": rgb.width,
        "height": rgb.height,
        "bytes": len(best[1]),
        "size_kb": round(len(best[1]) / 1024, 1),
        "quality": best[0],
        "color_space": "sRGB",
        "format": "JPEG",
    }


def save_png_under_limit(
    image: Image.Image,
    out_path: Path,
    max_bytes: int = COVER_PENDANT_SAFE_BYTES,
    preserve_alpha: bool = True,
) -> dict:
    """Save sRGB RGBA/RGB PNG using lossless optimize first, then progressive palette quantization."""
    img = image.convert("RGBA") if preserve_alpha else image.convert("RGB")
    srgb_bytes = get_srgb_icc_bytes()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # 1. Try lossless PNG first
    buf = BytesIO()
    img.save(buf, format="PNG", optimize=True, compress_level=9, icc_profile=srgb_bytes)
    if buf.tell() <= max_bytes:
        data = buf.getvalue()
        out_path.write_bytes(data)
        return {
            "path": str(out_path),
            "width": img.width,
            "height": img.height,
            "bytes": len(data),
            "size_kb": round(len(data) / 1024, 1),
            "color_space": "sRGB",
            "method": "lossless_png",
        }

    # 2. Progressive quantization (keeps clean 8-bit alpha channel!)
    quality_steps = [
        (70, 98, 256),
        (55, 92, 256),
        (40, 85, 256),
        (30, 75, 192),
        (20, 65, 128),
        (10, 55, 96),
        (5, 45, 64),
    ]
    for q_min, q_max, n_colors in quality_steps:
        quantized, method_name = quantize_pil_rgba(img, max_colors=n_colors, min_quality=q_min, max_quality=q_max)
        buf = BytesIO()
        quantized.save(buf, format="PNG", optimize=True, compress_level=9, icc_profile=srgb_bytes)
        if buf.tell() <= max_bytes:
            data = buf.getvalue()
            out_path.write_bytes(data)
            return {
                "path": str(out_path),
                "width": img.width,
                "height": img.height,
                "bytes": len(data),
                "size_kb": round(len(data) / 1024, 1),
                "color_space": "sRGB",
                "method": method_name,
            }

    raise ValueError(
        f"透明 PNG 压缩后仍超过 {max_bytes} 字节上限，请减少挂件半透明大面积渐变或缩小绘制面积。"
    )


def clear_forbidden_rect(
    image: Image.Image,
    forbidden: Rect,
    feather_px: int = 0,
) -> tuple[Image.Image, int]:
    """
    Zero out alpha inside `forbidden` rect so WeChat's getImageData(alpha > 1) check passes 100%.
    Optionally applies a soft fade right *outside* the forbidden rect (never leaking inside!).
    """
    arr = np.array(image.convert("RGBA"), dtype=np.uint8)
    sub_alpha = arr[forbidden.y : forbidden.bottom, forbidden.x : forbidden.right, 3]
    cleared_count = int(np.count_nonzero(sub_alpha > 1))

    arr[forbidden.y : forbidden.bottom, forbidden.x : forbidden.right, :] = 0

    if feather_px > 0:
        h, w = arr.shape[:2]
        mask = Image.new("L", (w, h), 255)
        draw = ImageDraw.Draw(mask)
        draw.rectangle(
            (forbidden.x, forbidden.y, forbidden.right - 1, forbidden.bottom - 1),
            fill=0,
        )
        blurred = mask.filter(ImageFilter.GaussianBlur(radius=feather_px))
        blur_arr = np.array(blurred, dtype=np.float32) / 255.0
        blur_arr[forbidden.y : forbidden.bottom, forbidden.x : forbidden.right] = 0.0
        arr[:, :, 3] = np.clip(arr[:, :, 3].astype(np.float32) * blur_arr, 0, 255).astype(np.uint8)

    return Image.fromarray(arr, mode="RGBA"), cleared_count


def _make_checkerboard(size: tuple[int, int], tile: int = 20) -> Image.Image:
    w, h = size
    bg = Image.new("RGB", (w, h), (236, 236, 238))
    draw = ImageDraw.Draw(bg)
    for y in range(0, h, tile):
        for x in range(0, w, tile):
            if ((x // tile) + (y // tile)) % 2 == 1:
                draw.rectangle([x, y, x + tile - 1, y + tile - 1], fill=(216, 216, 220))
    return bg


def diagnose_pendant_violations(
    src_path: Path | str,
    pendant_type: Literal["cover", "bubble"] = "cover",
    diag_out: Optional[Path | str] = None,
    alpha_threshold: int = 1,
) -> dict:
    """
    Scan a cover (1053x1746) or bubble (480x384) pendant against exact official 2026
    WeChat forbidden coordinates and optionally export a high-contrast magenta diagnostic PNG.
    """
    expected_size = COVER_PENDANT_SIZE if pendant_type == "cover" else BUBBLE_PENDANT_SIZE
    forbidden = COVER_PENDANT_FORBIDDEN_RECT if pendant_type == "cover" else BUBBLE_PENDANT_FORBIDDEN_RECT
    max_bytes = COVER_PENDANT_SAFE_BYTES if pendant_type == "cover" else BUBBLE_PENDANT_SAFE_BYTES

    p = Path(src_path)
    img = load_rgba(p)
    fsize = p.stat().st_size
    errors: list[str] = []

    if img.size != expected_size:
        errors.append(f"尺寸不符：当前 {img.width}×{img.height}，官方要求 {expected_size[0]}×{expected_size[1]}")
        return {
            "passed": False,
            "type": pendant_type,
            "file": str(p),
            "size": list(img.size),
            "expected_size": list(expected_size),
            "violation_pixels": -1,
            "errors": errors,
        }

    arr = np.array(img, dtype=np.uint8)
    alpha = arr[:, :, 3]
    viol_mask_arr = np.zeros((expected_size[1], expected_size[0]), dtype=np.uint8)
    sub = alpha[forbidden.y : forbidden.bottom, forbidden.x : forbidden.right] > alpha_threshold
    viol_mask_arr[forbidden.y : forbidden.bottom, forbidden.x : forbidden.right] = np.where(sub, 255, 0)

    viol_count = int(np.count_nonzero(viol_mask_arr))
    viol_mask = Image.fromarray(viol_mask_arr, mode="L")
    viol_bbox = viol_mask.getbbox()
    opaque_pct = round(float(np.count_nonzero(alpha > alpha_threshold)) / (expected_size[0] * expected_size[1]) * 100.0, 1)

    if viol_count > 0:
        errors.append(
            f"官方不可编辑禁区 {forbidden.box} 内检测到 {viol_count} 个违规像素 (Alpha>{alpha_threshold}, bbox={viol_bbox})，上传后台将被拦截！"
        )
    if fsize > max_bytes + 12_200:  # > 300 KB
        errors.append(f"文件体积 {fsize / 1024:.1f} KB 超过 300 KB 上限。")

    if diag_out is not None:
        w, h = expected_size
        header_h = 84
        canvas = Image.new("RGB", (w, h + header_h), (24, 24, 28))
        draw = ImageDraw.Draw(canvas)
        f_title = load_font(24 if w >= 800 else 15)
        f_sub = load_font(17 if w >= 800 else 12)
        label = "封面挂件" if pendant_type == "cover" else "气泡挂件"
        status_txt = "通过（禁区 0 越界）" if viol_count == 0 else f"拦截：发现 {viol_count} 个越界像素（品红高亮）"
        status_col = (72, 214, 126) if viol_count == 0 else (255, 76, 142)

        draw.text((18, 14), f"{label} 官方禁区诊断：{status_txt}", fill=status_col, font=f_title)
        draw.text(
            (18, 48),
            f"蓝区=2026官方不可编辑禁区 {forbidden.box} | 品红=越界违规像素",
            fill=(200, 204, 214),
            font=f_sub,
        )

        board = _make_checkerboard((w, h), tile=24 if w >= 800 else 16).convert("RGBA")
        blue = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(blue).rectangle(forbidden.box, fill=(32, 124, 255, 74), outline=(32, 124, 255, 220), width=3)
        board = Image.alpha_composite(board, blue)
        board = Image.alpha_composite(board, img)

        if viol_count > 0:
            magenta = Image.new("RGBA", (w, h), (255, 0, 170, 225))
            empty = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            board = Image.alpha_composite(board, Image.composite(magenta, empty, viol_mask))
            if viol_bbox:
                pad = 6
                ImageDraw.Draw(board).rectangle(
                    [max(0, viol_bbox[0] - pad), max(0, viol_bbox[1] - pad), min(w - 1, viol_bbox[2] + pad), min(h - 1, viol_bbox[3] + pad)],
                    outline=(255, 0, 170, 255),
                    width=4 if w >= 800 else 2,
                )

        canvas.paste(board.convert("RGB"), (0, header_h))
        out_p = Path(diag_out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        canvas.save(out_p, format="PNG")

    return {
        "passed": len(errors) == 0,
        "type": pendant_type,
        "file": str(p),
        "diag_out": str(diag_out) if diag_out else None,
        "size": list(expected_size),
        "size_kb": round(fsize / 1024, 1),
        "opaque_ratio_pct": opaque_pct,
        "forbidden_box": list(forbidden.box),
        "violation_pixels": viol_count,
        "violation_bbox": list(viol_bbox) if viol_bbox else None,
        "errors": errors,
    }


def export_static_cover(
    src_path: Path | str,
    out_path: Path | str,
    centering: tuple[float, float] = (0.5, 0.5),
    as_png: bool = False,
) -> dict:
    """Fit source image to 957x1278 sRGB and export compliant <=500KB cover."""
    src = load_rgba(src_path)
    fitted = ImageOps.fit(src, COVER_SIZE, method=Image.Resampling.LANCZOS, centering=centering)
    out = Path(out_path)
    if as_png or out.suffix.lower() == ".png":
        return save_png_under_limit(fitted, out, max_bytes=COVER_SAFE_BYTES, preserve_alpha=False)
    return save_jpeg_under_limit(fitted, out, max_bytes=COVER_SAFE_BYTES)


def export_story_image(
    src_path: Path | str,
    out_path: Path | str,
    centering: tuple[float, float] = (0.5, 0.5),
) -> dict:
    """Fit source image to 750x1250 sRGB and export compliant <=300KB story image."""
    src = load_rgba(src_path)
    fitted = ImageOps.fit(src, STORY_IMAGE_SIZE, method=Image.Resampling.LANCZOS, centering=centering)
    out = Path(out_path)
    if out.suffix.lower() == ".png":
        return save_png_under_limit(fitted, out, max_bytes=STORY_IMAGE_SAFE_BYTES, preserve_alpha=False)
    return save_jpeg_under_limit(fitted, out, max_bytes=STORY_IMAGE_SAFE_BYTES)


def cutout_solid_background(
    img: Image.Image,
    bg_mode: Literal["auto", "keep", "black", "white", "edge", "chroma_blue", "chroma_green"] = "auto",
) -> tuple[Image.Image, str]:
    """
    Universal zero-dependency AI foreground cutout for WeChat red-packet pendants & 3D subjects:
    - keep: preserve existing alpha channel
    - black: crisp zero-fog luminous matte (ideal for glowing angel wings, gold halos, fire/neon on #000000)
    - white / edge: C-speed border-connected flood-fill + anti-aliased edge de-fringing
      (removes ONLY exterior solid backdrop while preserving interior white fur/highlights!)
    - chroma_blue / chroma_green: C-speed border flood-fill chroma keying + enclosed pinhole removal
      + edge-only optical color unmix & despill (preserves warm interior gold/crimson/white 3D highlights!)
    - auto: detects existing transparency, chroma blue/green studio backdrop, black, white, or uniform edge color
    """
    rgba = img.convert("RGBA")
    arr = np.asarray(rgba, dtype=np.float32)
    h, w = arr.shape[:2]

    pad = max(2, min(12, min(w, h) // 40))
    border_rgb = np.concatenate(
        [
            arr[:pad, :, :3].reshape(-1, 3),
            arr[-pad:, :, :3].reshape(-1, 3),
            arr[:, :pad, :3].reshape(-1, 3),
            arr[:, -pad:, :3].reshape(-1, 3),
        ],
        axis=0,
    )
    med = np.median(border_rgb, axis=0)

    mode = bg_mode
    if mode == "auto":
        border_a = np.concatenate([arr[0, :, 3], arr[-1, :, 3], arr[:, 0, 3], arr[:, -1, 3]])
        if float(np.mean(border_a < 200.0)) > 0.15:
            return rgba, "auto->keep"
        med_luma = float(0.299 * med[0] + 0.587 * med[1] + 0.114 * med[2])
        if float(med[2] - max(med[0], med[1])) > 70.0 and float(med[2]) > 140.0:
            mode = "chroma_blue"
            tag = "auto->chroma_blue"
        elif float(med[1] - max(med[0], med[2])) > 70.0 and float(med[1]) > 140.0:
            mode = "chroma_green"
            tag = "auto->chroma_green"
        elif med_luma < 38.0:
            mode = "black"
            tag = "auto->black"
        elif med_luma > 216.0 and float(np.max(med) - np.min(med)) < 24.0:
            mode = "white"
            tag = "auto->white"
        else:
            mode = "edge"
            tag = "auto->edge"
    else:
        tag = mode

    if mode == "keep":
        return rgba, tag

    if mode in ("chroma_blue", "chroma_green"):
        bg = med.astype(np.float32)
        rgb = arr[:, :, :3].copy()
        r_ch, g_ch, b_ch = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
        if mode == "chroma_blue":
            ex = b_ch - np.maximum(r_ch, g_ch)
            spill_idx = 2
            other_max = np.maximum(r_ch, g_ch)
        else:
            ex = g_ch - np.maximum(r_ch, b_ch)
            spill_idx = 1
            other_max = np.maximum(r_ch, b_ch)

        bg_dist = np.linalg.norm(rgb - bg[None, None, :], axis=2)
        is_bg_cand = (ex > 24.0) & (bg_dist < 175.0)

        # Pad 1px around image with candidate 255 so C-level floodfill marks ONLY exterior connected chroma pixels.
        # Always use Image.frombytes() (Image.fromarray can be read-only on Pillow>=10).
        cand = np.full((h + 2, w + 2), 255, dtype=np.uint8)
        cand[1:-1, 1:-1] = np.where(is_bg_cand, 255, 0).astype(np.uint8)
        cand_img = Image.frombytes("L", (w + 2, h + 2), cand.tobytes())
        ImageDraw.floodfill(cand_img, (0, 0), 128)
        visited = np.asarray(cand_img, dtype=np.uint8)[1:-1, 1:-1] == 128

        # Also remove enclosed pure-chroma pinholes (e.g. gaps inside crown/handles/feet)
        enclosed = (~visited) & (ex > 65.0) & (bg_dist < 120.0)
        visited = visited | enclosed

        ext_img = Image.fromarray(np.where(visited, 255, 0).astype(np.uint8), mode="L")
        ext_dil = np.asarray(ext_img.filter(ImageFilter.MaxFilter(7)), dtype=np.float32) / 255.0
        in_band = (ext_dil > 0.5) & (~visited)

        alpha01 = np.where(visited, 0.0, 1.0).astype(np.float32)
        band_a = np.clip((44.0 - ex) / 48.0, 0.0, 1.0)
        alpha01 = np.where(in_band, np.minimum(1.0, band_a), alpha01)

        a_img = Image.fromarray(np.clip(alpha01 * 255.0, 0, 255).astype(np.uint8), mode="L")
        a_img = a_img.filter(ImageFilter.GaussianBlur(radius=0.55))
        alpha01 = np.asarray(a_img, dtype=np.float32) / 255.0
        alpha01 = np.where(alpha01 < 0.02, 0.0, alpha01)

        # Edge-only optical unmix & despill (NEVER alter interior foreground pixels!)
        despill_zone = (np.asarray(ext_img.filter(ImageFilter.MaxFilter(9)), dtype=np.uint8) > 128) & (alpha01 > 0.01)
        safe_a = np.maximum(alpha01, 0.22)
        unmixed = np.clip((rgb - (1.0 - alpha01[:, :, None]) * bg[None, None, :]) / safe_a[:, :, None], 0.0, 255.0)
        rgb = np.where(despill_zone[:, :, None], unmixed, rgb)

        if spill_idx == 2:
            other_edge = np.maximum(rgb[:, :, 0], rgb[:, :, 1])
        else:
            other_edge = np.maximum(rgb[:, :, 0], rgb[:, :, 2])
        clamped_spill = np.minimum(rgb[:, :, spill_idx], other_edge * 0.94)
        rgb[:, :, spill_idx] = np.where(despill_zone, clamped_spill, rgb[:, :, spill_idx])

        out = np.dstack([np.clip(rgb, 0, 255), np.clip(alpha01 * 255.0, 0, 255)]).astype(np.uint8)
        return Image.fromarray(out, mode="RGBA"), tag

    if mode == "black":
        rgb = arr[:, :, :3].copy()
        mx = rgb.max(axis=2)
        luma = 0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]
        energy = np.maximum(mx, luma)
        low_cut, solid_thresh = 18.0, 66.0
        alpha01 = np.clip((energy - low_cut) / max(1.0, solid_thresh - low_cut), 0.0, 1.0)
        alpha01 = np.power(alpha01, 0.85)
        alpha01 = np.where(energy < low_cut, 0.0, alpha01)
        semi = (alpha01 > 0.03) & (alpha01 < 0.98)
        denom = np.maximum(alpha01, 0.20)
        for ch in range(3):
            rgb[:, :, ch] = np.where(semi, np.clip(rgb[:, :, ch] / denom, 0.0, 255.0), rgb[:, :, ch])
        out = np.dstack([np.clip(rgb, 0, 255), np.clip(alpha01 * 255.0, 0, 255)]).astype(np.uint8)
        return Image.fromarray(out, mode="RGBA"), tag

    # white or edge: border-connected C-level flood-fill so interior white fur/highlights stay 100% intact!
    ref_rgb = np.array([255.0, 255.0, 255.0], dtype=np.float32) if mode == "white" else med.astype(np.float32)
    dist = np.sqrt(np.sum((arr[:, :, :3] - ref_rgb[None, None, :]) ** 2, axis=2))
    tol_bg = 40.0 if mode == "white" else 44.0

    # Pad 1px around image with candidate value 255 so one C-level floodfill reaches ALL exterior borders.
    # Use Image.frombytes() instead of Image.fromarray() because Pillow>=10 may return read-only images
    # from fromarray(), turning ImageDraw.floodfill into a silent no-op!
    cand = np.full((h + 2, w + 2), 255, dtype=np.uint8)
    cand[1:-1, 1:-1] = np.where(dist < tol_bg, 255, 0).astype(np.uint8)
    cand_img = Image.frombytes("L", (w + 2, h + 2), cand.tobytes())
    ImageDraw.floodfill(cand_img, (0, 0), 128)
    bg_ext = np.asarray(cand_img, dtype=np.uint8)[1:-1, 1:-1] == 128

    # Dilate exterior bg mask by 2px to locate the soft anti-aliased edge transition band
    bg_dilated = np.asarray(
        Image.fromarray(np.where(bg_ext, 255, 0).astype(np.uint8), mode="L").filter(ImageFilter.MaxFilter(5)),
        dtype=np.uint8,
    ) > 127
    edge_band = bg_dilated & (~bg_ext)

    alpha01 = np.where(bg_ext, 0.0, 1.0).astype(np.float32)
    soft_a = np.clip((dist - tol_bg * 0.65) / max(1.0, (tol_bg * 0.85)), 0.0, 1.0)
    alpha01 = np.where(edge_band, np.minimum(alpha01, soft_a), alpha01)

    # Color de-fringing on semi-transparent boundary pixels (eliminates white halo on dark mode bubbles!)
    rgb = arr[:, :, :3].copy()
    semi = edge_band & (alpha01 > 0.04) & (alpha01 < 0.96)
    denom = np.maximum(alpha01, 0.25)
    for ch in range(3):
        unmixed = (rgb[:, :, ch] - ref_rgb[ch] * (1.0 - alpha01)) / denom
        rgb[:, :, ch] = np.where(semi, np.clip(unmixed, 0.0, 255.0), rgb[:, :, ch])

    out = np.dstack([np.clip(rgb, 0, 255), np.clip(alpha01 * 255.0, 0, 255)]).astype(np.uint8)
    return Image.fromarray(out, mode="RGBA"), tag


def check_pendant_corner_coverage(img: Image.Image) -> dict:
    """
    Detect the classic 'bare rectangular corner' defect on 1053x1746 WeChat cover pendants:
    WeChat cards always have solid top corners at (48, 115) and (1005, 115). If a wide top arch
    or 3-sided frame spans across the top/sides yet leaves those two corners bare, emit a clear warning.
    """
    rgba = img.convert("RGBA")
    if rgba.size != COVER_PENDANT_SIZE:
        return {"is_wide_or_frame": False, "left_corner_pct": 0.0, "right_corner_pct": 0.0, "bare_corner_warning": None}

    alpha = np.asarray(rgba, dtype=np.uint8)[:, :, 3]
    top_band = alpha[:340, :] > 45
    cols_hit = np.where(top_band.any(axis=0))[0]
    span_w = int(cols_hit[-1] - cols_hit[0]) if len(cols_hit) > 1 else 0
    has_sides = (int(np.count_nonzero(alpha[350:1200, :82] > 45)) > 300) and (
        int(np.count_nonzero(alpha[350:1200, 971:] > 45)) > 300
    )
    is_wide_or_frame = has_sides or (span_w > 530)

    # Exact WeChat card top-left (48,115) & top-right (1005,115) inner corner zones
    l_cov = round(float(np.mean(alpha[115:165, 48:112] > 45)) * 100.0, 1)
    r_cov = round(float(np.mean(alpha[115:165, 941:1005] > 45)) * 100.0, 1)

    warn = None
    if is_wide_or_frame and (l_cov < 18.0 or r_cov < 18.0):
        warn = (
            f"检测到宽幅/三面挂件在红包左右顶角覆盖稀疏（左角 {l_cov}% / 右角 {r_cov}%），"
            "实机拆红包页可能在弧线外侧露出两个尴尬空白方角！建议改用 `prep-pendant --layout wings_wrap` 全包两顶角，"
            "或烟花类改用 `animate-pendant none ... --motion firework_burst`。"
        )
    return {
        "is_wide_or_frame": is_wide_or_frame,
        "left_corner_pct": l_cov,
        "right_corner_pct": r_cov,
        "bare_corner_warning": warn,
    }


def check_pendant_clipping_defect(
    img: Image.Image,
    pendant_type: Literal["cover", "bubble"] = "bubble",
) -> dict:
    """
    Detect TWO common real-world pendant defects on floating subjects (bubble icons & compact top mascots):
    1. Unremoved solid opaque rectangle (left/right/top edges all >= 85% flat opaque wall -> cutout failed!)
    2. Severed / half-sliced subject (e.g., off-center manual crop slicing half a face/ear -> >= 55% straight
       opaque cliff along left/right bbox edge or >= 65% along top edge).
    Bottom edge is intentionally exempt because peeking mascots naturally sit flush on y=95 / y=341.
    """
    rgba = img.convert("RGBA")
    alpha = np.asarray(rgba, dtype=np.uint8)[:, :, 3]
    if pendant_type == "bubble":
        # Focus primarily on top editable band y=0..96 if non-empty, else full canvas
        top_sub = alpha[:96, :]
        scan = top_sub if int(np.count_nonzero(top_sub > 45)) > 30 else alpha
        full_banner_w = 420
    else:
        scan = alpha[:342, :]
        full_banner_w = 820

    ys, xs = np.where(scan > 45)
    if len(xs) < 16:
        return {"passed": True, "error": None, "warning": None, "edge_cliff_pct": {"left": 0.0, "right": 0.0, "top": 0.0}}

    x0, x1 = int(xs.min()), int(xs.max()) + 1
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    bw, bh = x1 - x0, y1 - y0

    # Exempt intentional full-width frames/wings/ribbons spanning across the canvas
    if bw >= full_banner_w:
        return {"passed": True, "error": None, "warning": None, "edge_cliff_pct": {"left": 0.0, "right": 0.0, "top": 0.0}}

    sub = scan[y0:y1, x0:x1] > 45
    l1 = round(float(np.mean(sub[:, 0])) * 100.0, 1)
    r1 = round(float(np.mean(sub[:, -1])) * 100.0, 1)
    t1 = round(float(np.mean(sub[0, :])) * 100.0, 1)

    label = "气泡挂件" if pendant_type == "bubble" else "封面挂件"
    error_msg: Optional[str] = None
    warn_msg: Optional[str] = None

    if l1 >= 85.0 and r1 >= 85.0 and t1 >= 85.0:
        error_msg = (
            f"检测到{label}主体呈实心矩形色块（左 {l1}% / 右 {r1}% / 顶 {t1}% 均为直边），背景疑似未成功抠除透明！"
            f"请用 `prep-pendant --type {pendant_type} --bg-mode white/black` 重新去背。"
        )
    else:
        bad_sides = []
        if l1 >= 55.0:
            bad_sides.append(f"左侧({l1}%)")
        if r1 >= 55.0:
            bad_sides.append(f"右侧({r1}%)")
        if t1 >= 65.0:
            bad_sides.append(f"顶部({t1}%)")

        if bad_sides:
            fix_hint = (
                "请勿手工盲裁原图！建议直接用已定稿的完整封面挂件跑 `prep-pendant <封面挂件> <输出> --type bubble --layout bubble_top`，"
                "或重生成四周留白 ≥20% 的 1:1 完整头像图。"
                if pendant_type == "bubble"
                else "请检查原图是否四边被切边或手工裁剪偏移，换用四周留白完整的原图重跑 `prep-pendant`。"
            )
            error_msg = f"检测到{label}{'、'.join(bad_sides)}边缘呈平直硬切断面，主体疑似被裁切残缺！{fix_hint}"
        elif l1 >= 38.0 or r1 >= 38.0 or t1 >= 48.0:
            warn_msg = (
                f"提醒：{label}边缘直边占比偏高（左 {l1}% / 右 {r1}% / 顶 {t1}%），请放大检查主体是否完整无切耳/缺边。"
            )

    return {
        "passed": error_msg is None,
        "error": error_msg,
        "warning": warn_msg,
        "bbox": [x0, y0, x1, y1],
        "edge_cliff_pct": {"left": l1, "right": r1, "top": t1},
    }


def _safe_alpha_composite(dst: Image.Image, src: Image.Image, dx: int, dy: int) -> None:
    """Alpha-composite src onto dst safely even when dx/dy are negative or extend beyond canvas."""
    sx = max(0, -dx)
    sy = max(0, -dy)
    px = max(0, dx)
    py = max(0, dy)
    cw = min(src.width - sx, dst.width - px)
    ch = min(src.height - sy, dst.height - py)
    if cw > 0 and ch > 0:
        dst.alpha_composite(src.crop((sx, sy, sx + cw, sy + ch)), dest=(px, py))


def prepare_pendant_from_raw(
    src_path: Path | str,
    out_path: Path | str,
    pendant_type: Literal["cover", "bubble"] = "cover",
    bg_mode: Literal["auto", "keep", "black", "white", "edge", "chroma_blue", "chroma_green"] = "auto",
    layout: Literal["auto", "keep", "top_center", "three_sided", "wings_wrap", "bubble_top"] = "auto",
    scale: float = 1.0,
    dx: int = 0,
    dy: int = 0,
    feather_top: int = -1,
) -> dict:
    """
    End-to-end universal pendant processor from ANY raw AI image (pure black / pure white / transparent):
    1. Auto-cutout solid backdrop with zero dark/white halo
    2. Smart placement into 1053x1746 (cover) or 480x384 (bubble) official editable zones
    3. Optional wings_wrap corner blanketing + smooth top-edge feathering before y=342 (no harsh cut line!)
    4. Strict forbidden-rect clearing, <=300KB sRGB PNG compression, and bare-corner coverage check
    """
    raw = load_rgba(src_path)
    cut, cutout_mode = cutout_solid_background(raw, bg_mode=bg_mode)

    target_size = COVER_PENDANT_SIZE if pendant_type == "cover" else BUBBLE_PENDANT_SIZE
    forbidden = COVER_PENDANT_FORBIDDEN_RECT if pendant_type == "cover" else BUBBLE_PENDANT_FORBIDDEN_RECT
    max_bytes = COVER_PENDANT_SAFE_BYTES if pendant_type == "cover" else BUBBLE_PENDANT_SAFE_BYTES

    eff_layout = layout
    if eff_layout == "auto":
        if pendant_type == "bubble":
            eff_layout = "bubble_top"
        elif cut.size == COVER_PENDANT_SIZE and cutout_mode.endswith("keep"):
            eff_layout = "keep"
        else:
            eff_layout = "top_center"

    if eff_layout == "keep":
        canvas = cut if cut.size == target_size else ImageOps.fit(cut, target_size, method=Image.Resampling.LANCZOS)
    else:
        bb = cut.getbbox()
        cropped = cut.crop(bb) if bb else cut
        canvas = Image.new("RGBA", target_size, (0, 0, 0, 0))

        if pendant_type == "bubble" or eff_layout == "bubble_top":
            # If user passes a tall wings image (>1.45 aspect) take top 36% crown;
            # if passing a tall full-body sitting pet (1.15..1.45 aspect) take top 48% head+ears+bowtie cleanly!
            if cropped.height > cropped.width * 1.45:
                src_b = cropped.crop((0, 0, cropped.width, int(cropped.height * 0.36)))
            elif cropped.height > cropped.width * 1.15:
                src_b = cropped.crop((0, 0, cropped.width, int(cropped.height * 0.48)))
            else:
                src_b = cropped
            bb2 = src_b.getbbox()
            if bb2:
                src_b = src_b.crop(bb2)
            max_bw = min(BUBBLE_PENDANT_SIZE[0] - 28, int(round(232.0 * scale)))
            max_bh = min(92, int(round(90.0 * scale)))
            sc = min(max_bw / max(1.0, float(src_b.width)), max_bh / max(1.0, float(src_b.height)))
            nw, nh = max(2, int(round(src_b.width * sc))), max(2, int(round(src_b.height * sc)))
            res_b = src_b.resize((nw, nh), Image.Resampling.LANCZOS)
            # Clamp strictly inside [14 .. 480-14] horizontally so bubble icon can NEVER be sliced by right/left canvas border!
            ideal_x = 310 - nw // 2 + dx
            clamped_x = max(14, min(BUBBLE_PENDANT_SIZE[0] - nw - 14, ideal_x))
            clamped_y = max(2, min(95 - nh, 95 - nh + dy))
            _safe_alpha_composite(canvas, res_b, clamped_x, clamped_y)

        elif eff_layout == "top_center":
            sc = min((740.0 * scale) / max(1.0, float(cropped.width)), (318.0 * scale) / max(1.0, float(cropped.height)))
            nw, nh = max(2, int(round(cropped.width * sc))), max(2, int(round(cropped.height * sc)))
            res_t = cropped.resize((nw, nh), Image.Resampling.LANCZOS)
            _safe_alpha_composite(canvas, res_t, (COVER_PENDANT_SIZE[0] - nw) // 2 + dx, max(4, 330 - nh) + dy)

        elif eff_layout in ("three_sided", "wings_wrap"):
            tw = max(4, int(round(1138 * scale)))
            if eff_layout == "wings_wrap":
                th = max(4, min(1720, int(round(1660 * scale))))
            else:
                th = max(4, min(1720, int(round(tw * (cropped.height / max(1.0, float(cropped.width)))))))
                if th < 1450 and cropped.height >= cropped.width * 0.85:
                    th = max(th, int(round(1660 * scale)))
            base_res = cropped.resize((tw, th), Image.Resampling.LANCZOS)
            _safe_alpha_composite(canvas, base_res, (COVER_PENDANT_SIZE[0] - tw) // 2 + dx, dy)

            # For wings_wrap: guarantee ZERO bare rectangular top corners at (48,115) & (1005,115)!
            if eff_layout == "wings_wrap":
                cw_s, ch_s = cropped.size
                l_shoulder = cropped.crop((int(cw_s * 0.02), int(ch_s * 0.01), int(cw_s * 0.36), int(ch_s * 0.30)))
                if l_shoulder.getbbox():
                    l_cap = l_shoulder.resize((320, 340), Image.Resampling.LANCZOS).rotate(
                        14, resample=Image.Resampling.BICUBIC, expand=True
                    )
                    r_cap = l_cap.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
                    _safe_alpha_composite(canvas, l_cap, -32 + dx, 8 + dy)
                    _safe_alpha_composite(canvas, r_cap, COVER_PENDANT_SIZE[0] - r_cap.width + 32 + dx, 8 + dy)

    # Smooth directional vertical feather right above y=342 so 3-sided/wing pendants blend without a harsh cut line
    eff_feather_top = (44 if eff_layout in ("three_sided", "wings_wrap") else 0) if feather_top < 0 else feather_top
    if pendant_type == "cover" and eff_feather_top > 0:
        arr_c = np.array(canvas, dtype=np.float32)
        fh = min(eff_feather_top, COVER_PENDANT_FORBIDDEN_RECT.y)
        y0 = COVER_PENDANT_FORBIDDEN_RECT.y - fh
        y1 = COVER_PENDANT_FORBIDDEN_RECT.y
        ramp = (np.linspace(1.0, 0.0, fh, dtype=np.float32)[:, None]) ** 1.4
        arr_c[y0:y1, COVER_PENDANT_FORBIDDEN_RECT.x : COVER_PENDANT_FORBIDDEN_RECT.right, 3] *= ramp
        canvas = Image.fromarray(np.clip(arr_c, 0, 255).astype(np.uint8), mode="RGBA")

    canvas, cleared = clear_forbidden_rect(canvas, forbidden, feather_px=0)
    info = save_png_under_limit(canvas, Path(out_path), max_bytes=max_bytes, preserve_alpha=True)
    info["cutout_mode"] = cutout_mode
    info["layout"] = eff_layout
    info["feather_top_px"] = eff_feather_top
    info["cleared_forbidden_pixels"] = cleared
    info["clipping_check"] = check_pendant_clipping_defect(canvas, pendant_type=pendant_type)
    if pendant_type == "cover":
        info["corner_check"] = check_pendant_corner_coverage(canvas)
    return info


def export_cover_pendant(
    src_path: Path | str,
    out_path: Path | str,
    auto_clean_forbidden: bool = True,
    feather_px: int = 0,
) -> dict:
    """Fit/validate 1053x1746 transparent cover pendant and compress <=300KB."""
    src = load_rgba(src_path)
    if src.size != COVER_PENDANT_SIZE:
        src = ImageOps.fit(src, COVER_PENDANT_SIZE, method=Image.Resampling.LANCZOS)
    cleared = 0
    if auto_clean_forbidden:
        src, cleared = clear_forbidden_rect(src, COVER_PENDANT_FORBIDDEN_RECT, feather_px=feather_px)
    info = save_png_under_limit(src, Path(out_path), max_bytes=COVER_PENDANT_SAFE_BYTES, preserve_alpha=True)
    info["cleared_forbidden_pixels"] = cleared
    return info


def export_bubble_pendant(
    src_path: Path | str,
    out_path: Path | str,
    auto_clean_forbidden: bool = True,
    feather_px: int = 0,
) -> dict:
    """Fit/validate 480x384 transparent bubble pendant and compress <=300KB."""
    src = load_rgba(src_path)
    if src.size != BUBBLE_PENDANT_SIZE:
        src = ImageOps.fit(src, BUBBLE_PENDANT_SIZE, method=Image.Resampling.LANCZOS)
    cleared = 0
    if auto_clean_forbidden:
        src, cleared = clear_forbidden_rect(src, BUBBLE_PENDANT_FORBIDDEN_RECT, feather_px=feather_px)
    info = save_png_under_limit(src, Path(out_path), max_bytes=BUBBLE_PENDANT_SAFE_BYTES, preserve_alpha=True)
    info["cleared_forbidden_pixels"] = cleared
    return info


def split_layered_shaped_master(
    bg_path: Path | str,
    fg_pendant_path: Path | str,
    out_dir: Path | str,
    prefix: str = "shaped",
    fg_scale: float = 1.0,
    fg_offset: tuple[int, int] = (0, 0),
) -> dict:
    """
    Core "Layered Master -> Seamless Shaped Cover" Auto-Splitter!
    Produces TWO pixel-aligned upload files in `out_dir`:
      - `{prefix}_cover.jpg` (957x1278 <=500KB): background + in-card mascot body
      - `{prefix}_cover_pendant.png` (1053x1746 <=300KB): outer break-frame U-ring with forbidden center cleared
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    bg_raw = load_rgba(bg_path)
    bg_cover = ImageOps.fit(bg_raw, COVER_SIZE, method=Image.Resampling.LANCZOS)

    fg_raw = load_rgba(fg_pendant_path)
    master_fg = Image.new("RGBA", COVER_PENDANT_SIZE, (0, 0, 0, 0))

    if fg_raw.size == COVER_PENDANT_SIZE and fg_scale == 1.0 and fg_offset == (0, 0):
        master_fg = fg_raw
    else:
        target_w = max(1, int(fg_raw.width * fg_scale))
        target_h = max(1, int(fg_raw.height * fg_scale))
        fg_resized = (
            fg_raw.resize((target_w, target_h), Image.Resampling.LANCZOS)
            if (target_w, target_h) != fg_raw.size
            else fg_raw
        )
        px = (COVER_PENDANT_SIZE[0] - target_w) // 2 + fg_offset[0]
        py = 24 + fg_offset[1]
        master_fg.alpha_composite(fg_resized, dest=(px, py))

    fg_in_cover = master_fg.crop(COVER_IN_PENDANT_RECT.box)
    merged_cover = Image.alpha_composite(bg_cover, fg_in_cover)
    cover_out = out_dir / f"{prefix}_cover.jpg"
    cover_info = save_jpeg_under_limit(merged_cover, cover_out, max_bytes=COVER_SAFE_BYTES)

    pendant_clean, cleared_px = clear_forbidden_rect(
        master_fg, COVER_PENDANT_FORBIDDEN_RECT, feather_px=0
    )
    pendant_out = out_dir / f"{prefix}_cover_pendant.png"
    pendant_info = save_png_under_limit(
        pendant_clean, pendant_out, max_bytes=COVER_PENDANT_SAFE_BYTES, preserve_alpha=True
    )
    pendant_info["cleared_forbidden_pixels"] = cleared_px

    return {
        "cover": cover_info,
        "cover_pendant": pendant_info,
    }


def generate_alignment_guides(out_dir: Path = GUIDES_DIR) -> list[str]:
    """Generate visual alignment & safe-zone blueprint PNGs for Cover, Cover Pendant, and Bubble Pendant."""
    out_dir.mkdir(parents=True, exist_ok=True)
    f_title = load_font(28)
    f_small = load_font(20)
    generated = []

    # 1. Cover Safe-Zone Guide (957 x 1278) — calibrated to 2026 official open-packet PSD UI
    g1 = Image.new("RGBA", COVER_SIZE, (250, 246, 240, 255))
    d1 = ImageDraw.Draw(g1)
    d1.rectangle(COVER_TOP_OVERLAY.box, fill=(255, 190, 90, 85), outline=(220, 120, 20, 220), width=3)
    d1.rectangle(COVER_SAFE_SUBJECT.box, fill=(60, 185, 110, 65), outline=(30, 150, 80, 255), width=4)
    d1.rectangle(COVER_SAFE_TEXT_BAND.box, outline=(40, 110, 220, 220), width=2)
    d1.rectangle(COVER_BOTTOM_FLAP_ZONE.box, fill=(220, 60, 60, 75), outline=(190, 40, 40, 220), width=3)
    ocx, ocy = COVER_OPEN_BUTTON_CENTER
    orad = COVER_OPEN_BUTTON_RADIUS
    d1.ellipse((ocx - orad, ocy - orad, ocx + orad, ocy + orad), fill=(235, 185, 95, 175), outline=(160, 100, 30, 255), width=4)

    d1.text((478, 130), "顶部安全留白区 (y=0~468, 占 36.6%)\n实机头像/昵称/祝福语位于 y=250~465\n【禁放人脸与花哨高光，保持净面衬白字】", font=f_title, fill=(140, 70, 0, 255), anchor="mm", align="center")
    d1.text((478, 760), "主视觉黄金全露出区\n(y=468~1088, 占 37%~85%)\n角色主体 / 扭蛋仓 / 雕塑核心放这里", font=f_title, fill=(15, 110, 55, 255), anchor="mm", align="center")
    d1.text((478, 1190), "2026实机“開”按钮圆心\n(y=1258 / 98.4%, r=149px)\n借位圆环/旋钮严格对齐此处", font=f_small, fill=(100, 45, 5, 255), anchor="mm", align="center")

    p1 = out_dir / "guide_cover_957x1278.png"
    g1.save(p1)
    generated.append(str(p1))

    # 2. Cover Pendant Guide (1053 x 1746) — includes top-corner anti-gap warning zones!
    g2 = Image.new("RGBA", COVER_PENDANT_SIZE, (210, 236, 255, 160))
    d2 = ImageDraw.Draw(g2)
    d2.rounded_rectangle(REDPACKET_CARD_IN_PENDANT_RECT.box, radius=32, outline=(210, 60, 60, 230), width=4)
    d2.rectangle(COVER_IN_PENDANT_RECT.box, outline=(60, 120, 200, 180), width=2)
    d2.rectangle(COVER_PENDANT_FORBIDDEN_RECT.box, fill=(255, 150, 90, 210), outline=(200, 60, 10, 255), width=4)
    # Mark the two card top corners (48,114) and (1005,114) to prevent bare-corner arch artifacts
    d2.rectangle((28, 94, 148, 214), fill=(255, 60, 140, 80), outline=(220, 20, 100, 240), width=3)
    d2.rectangle((905, 94, 1025, 214), fill=(255, 60, 140, 80), outline=(220, 20, 100, 240), width=3)

    d2.text((526, 56), "顶部破框出界区 (y=0~114, 超出红包顶边 114px，主体跨坐顶边或双翼全包两角)", font=f_small, fill=(10, 75, 150, 255), anchor="mm")
    d2.text((526, 235), "挂件顶部衔接编辑区 (y=114~342)\n【防露角铁律】若做拱形/三面框，必须用实体角饰/羽翼完全包住左右品红方角！", font=f_small, fill=(150, 15, 70, 255), anchor="mm", align="center")
    d2.text((526, 980), "【官方挂件不可编辑禁区】\nx=96~957, y=342~1650 (861×1308 px)\n\n导出挂件时此区域必须 100% 纯透明 (Alpha=0)\n否则上传后台直接报错拦截！\n(左右各留 96px 可编辑边，适合大天使翅膀/流光翼三面破框)", font=f_title, fill=(130, 35, 0, 255), anchor="mm", align="center")
    d2.text((526, 1700), "底部挂件可编辑区 (y=1650~1746, 含框外 48px)", font=f_small, fill=(10, 75, 150, 255), anchor="mm")

    p2 = out_dir / "guide_cover_pendant_1053x1746.png"
    g2.save(p2)
    generated.append(str(p2))

    # 3. Bubble Pendant Guide (480 x 384)
    f_b = load_font(18)
    g3 = Image.new("RGBA", BUBBLE_PENDANT_SIZE, (210, 236, 255, 180))
    d3 = ImageDraw.Draw(g3)
    d3.line([(0, 60), (480, 60)], fill=(230, 130, 30, 220), width=2)
    d3.line([(0, 324), (480, 324)], fill=(230, 130, 30, 220), width=2)
    d3.rectangle(BUBBLE_PENDANT_FORBIDDEN_RECT.box, fill=(255, 165, 95, 225), outline=(200, 70, 10, 255), width=3)
    d3.text((240, 48), "气泡顶部挂件编辑区 (y=0~96, 探出气泡顶边 60px)", font=f_b, fill=(10, 80, 150, 255), anchor="mm")
    d3.text((240, 204), "【不可编辑禁区 y=96~312 (216px)】\n必须 100% 透明 (Alpha=0)", font=f_b, fill=(135, 35, 0, 255), anchor="mm", align="center")
    d3.text((240, 350), "气泡底部挂件编辑区 (y=312~384)", font=f_b, fill=(10, 80, 150, 255), anchor="mm")

    p3 = out_dir / "guide_bubble_pendant_480x384.png"
    g3.save(p3)
    generated.append(str(p3))

    return generated


PROMPT_STYLE_CHOICES = (
    "standard",
    "packaging",
    "obsidian_gold",
    "peek_interact",
    "night_firework",
    "angel_wings",
    "dreamy_3d",
    "studio_3d",
)

PROMPT_STYLE_PRESETS: dict[str, dict[str, str]] = {
    "standard": {
        "label": "标准喜庆安全区",
        "default_colors": "朱砂红、流光暖金与柔和米白点缀",
        "cover_extra": (
            "1. 主体放置在画面黄金全露出区（纵向 38%~82% 高度区间），神态生动讨喜；\n"
            "2. 画面顶部上方 37% 区域保持干净柔和的纯色或微弱光晕渐变，不放复杂物体，方便衬托浅色昵称与祝福语；\n"
            "3. 画面下方 85%~100% 区域自然延续背景纹理直达画布最底边（系统底部弧线与圆形按钮中心位于 98.4% 处，勿在此处放人脸）；"
        ),
        "pendant_extra": (
            "跨坐在红包顶沿中段的立体破框主体（如角色探头与耳朵/帽饰），不画切过左右顶角的裸露孤立弧门，底部与矩形顶边自然贴合"
        ),
        "bubble_extra": "角色双手扒在一条隐形水平线边缘俏皮探出小脑袋和耳朵，旁边点缀一朵迷你祥云或小星星",
        "video_extra": (
            "固定机位，画面充满生机与节日爆发力：主角开心眨眼、欢快挥手招财，背景中漫天 3D 立体金箔与暖金光斑由远及近扑面飞扬闪烁，"
            "一道柔和的流金光波划过主体，首尾动作衔接自然形成无缝循环。"
        ),
    },
    "packaging": {
        "label": "实物/零食包装破框拟态",
        "default_colors": "高饱和复古红白包装纸色、酥脆暖金与奶油米白",
        "cover_extra": (
            "1. 【实物包装拟态构图（严禁上下重复双主角！）】：将整张 3:4 满画幅画面设计为一件真实、有纸纹褶皱与棚拍高光的立体实物包装正面（如复古脆薯纸袋、零食袋、盲盒/扭蛋机机身），袋身保持极简高辨识包装图形，绝不在袋身上重复画第二个主角；\n"
            "2. 画面顶部 37% 保持包装袋上部干净简洁的净色纸面或机顶盖，方便清晰衬托顶部白色昵称与祝福语；\n"
            "3. 包装中下部（纵向 86%~100% 居中圆心 98.4% 处）预留平整简洁的借位区或柔和外圈装饰，让系统圆形按钮自然借位成「包装封口贴 / 扭蛋旋钮」，绝不自己画按钮或任何文字；\n"
            "4. 包装褶皱、条纹或机台底纹自然延续到画布最底边。"
        ),
        "pendant_extra": (
            "从包装袋顶部开口大幅拔地而起、冲破顶沿的唯一巨型高立体感核心主体（如厚实酥脆的立体零食主角 + 放射状脆薯条，或从扭蛋顶盖蹦出的萌宠），造型饱满立体、跨坐顶边中段绝不裸露奇怪方角"
        ),
        "bubble_extra": "迷你包装袋口探出半个俏皮立体主角小脑袋/脆薯，造型紧凑高反差、边缘干净利落",
        "video_extra": (
            "固定机位，包装袋在棚拍强光下掠过耀眼的流金高光，漫天细碎的 3D 金箔与香脆金星由画面深处朝镜头飞溅旋转，主体弹性微动、活力十足，首尾无缝循环。"
        ),
    },
    "obsidian_gold": {
        "label": "暗黑鎏金 / 3D 浮雕碎光",
        "default_colors": "黑曜石纯黑、高反差液态鎏金、香槟金与冰蓝琉璃碎光",
        "cover_extra": (
            "1. 【暗黑奢华 3D 浮雕质感】：以深邃纯黑/黑曜石丝绒暗底打底，彻底摆脱平庸大红底；主体采用高精度 3D 金属浮雕、液态流动鎏金与通透冰蓝琉璃工艺，明暗对比强烈、高光锐利高级；\n"
            "2. 画面顶部 37% 为深沉干净的黑曜石暗夜渐变与极微弱金粉星尘，确保顶部白色系统文字拥有极致清晰度；\n"
            "3. 鎏金 3D 浮雕主体稳稳聚焦在纵向 38%~82% 黄金视觉中心，下方 84%~100% 过渡为流动暗金丝带与柔焦星尘直达底边；"
        ),
        "pendant_extra": (
            "【反露方角全包覆结构】：沿矩形三面（顶部 + 左右两侧翼）展开的 3D 液态鎏金与冰蓝晶钻华丽外框，必须在左右两个顶角位置设计厚实饱满的鎏金云翼/羽饰实体转角，彻底包覆微信卡片两个硬方角（严禁做成露出两个空白方角的单薄圆拱！），中央保持 100% 透明留空"
        ),
        "bubble_extra": "一枚高质感 3D 鎏金立体小冠冕/冰蓝晶钻光翼挂饰，自带细腻金属高光与星芒点缀，深浅聊天背景均极醒目",
        "video_extra": (
            "固定机位，强反差液态黄金光束斜劈掠过 3D 雕塑表面，大量璀璨 3D 金箔与冰蓝碎晶从主体背后向镜头扑面喷涌旋转，神圣体积光射线缓缓转动，奢华震撼、首尾无缝循环。"
        ),
    },
    "peek_interact": {
        "label": "角色探头破框 + 借位互动",
        "default_colors": "高饱和糖果朱砂红、奶油米白、暖金高光与干净角色原色",
        "cover_extra": (
            "1. 【叙事分工借位构图（绝不上下画两个一样的大头！）】：若顶部破框挂件已有探头主角，主封面画面聚焦互动场景主体（如装满迷你公仔的宽幅透明展示窗/扭蛋仓、满满元宝盒或机械道具），位于纵向 38%~82% 全露出黄金区；\n"
            "2. 【仅当采用 3D 风格制作机台/装置时生效；2D 平面/国潮/手绘插画请保持原 2D 画风】：若做 3D 扭蛋机/盲盒柜，采用方正斜切倒角宽屏柜体（展示窗占宽 85%~94%）+ 厚实外凸倒角窗框 + 暖白顶灯背光 + 下部精工微件（投币口/灯牌），避免瘦长圆柱或扁平塑料感；\n"
            "3. 画面顶部 37% 为干净柔和渐变或极简顶盖（无白角、无杂乱高光，确保白色系统文字清晰可读）；\n"
            "4. 底部正中（纵向 86%~100%，圆心 98.4% 处）为系统圆形按钮留出极简奶油面板或柔和浅金同心圆环槽，让按钮自然变身「扭蛋旋钮 / 互动机关」，绝不自绘按钮或文字；"
        ),
        "pendant_extra": (
            "超萌 3D 毛绒主角两只小爪子水平扒在红包顶沿（跨坐顶边中段），俏皮探出半个毛绒圆脑袋与耳朵，两侧点缀闪耀暖金小星星，轮廓干净无杂边"
        ),
        "bubble_extra": "超萌 Q 版角色双爪扒在隐形边框上探出半张小脸和耳朵，轮廓概括清晰，缩小在聊天气泡上依然一眼认出",
        "video_extra": (
            "固定机位，画面中立体金箔与治愈星光粒子欢快向镜头飘散旋转，糖果机身表面掠过精致棚拍扫光，主体弹性律动、活力满满，首尾无缝循环。"
        ),
    },
    "night_firework": {
        "label": "暗夜霓虹烟花流光",
        "default_colors": "深墨蓝午夜星空、炽热鎏金、电光青蓝与赛博品紫烟花",
        "cover_extra": (
            "1. 【暗夜高反差赛博节庆氛围】：以深邃墨蓝/午夜靛蓝星空为底色，主体采用精致潮玩 3D 或赛博国潮光影渲染，带有鲜明的霓虹/暖金边缘轮廓光（rim light）；\n"
            "2. 画面顶部 37% 中央保持深邃通透的暗蓝星空净面（衬托白色系统文字极其清晰），仅左右边缘点缀柔和远景烟花光晕；\n"
            "3. 核心主体聚焦于纵向 38%~82% 黄金区，两侧夜空绚丽绽放立体烟花；下方 85%~100% 延续深邃夜色流光纹理与都市霓虹散景直达画布底边；"
        ),
        "pendant_extra": (
            "【无需 AI 生成静态顶部弧形烟花！】：静态弧形烟花做挂件极易露出两侧空白方角且动起来发假。请直接跳过 AI 画顶部烟花挂件，运行本 Skill 内置纯物理连续拉丝烟花引擎：\n"
            "`uv run scripts/hb.py animate-pendant none build/my_pendant_seq.zip --motion firework_burst --static-out build/my_cover_pendant.png`\n"
            "一条命令直出「顶部满宽+两顶角全覆盖+左右双侧烟花瀑布」的 24fps 真拉丝动态序列帧 ZIP 与配套静态回退挂件 PNG（零露角、零底图抖动、零视频费）"
        ),
        "bubble_extra": "一簇高反差绚丽流光小烟花搭配发光迷你角色徽章（纯黑底方便 `prep-pendant --type bubble --bg-mode black` 零灰边抠图），在深浅模式聊天气泡上都极其出挑",
        "video_extra": (
            "固定机位（底图主体严格稳固不颤动、不缩放），深蓝夜空中多层超大立体拉丝烟花接连满屏绽放并化作万千连续发光流丝垂落，每次绽放仅柔和点亮主角表面反光，首尾无缝循环。"
        ),
    },
    "angel_wings": {
        "label": "高饱和神圣金光天使光翼",
        "default_colors": "高饱和炽热流金、耀眼圣光琥珀橙、深宝蓝夜穹与纯白神圣高光",
        "cover_extra": (
            "1. 【西方神圣大天使高饱和史诗美学】：采用极高饱和度与强电影光影反差——深邃午夜蓝/皇家深红金天穹打底，中央（纵向 38%~82%）是一尊极致华丽圣洁、浑身沐浴炽热金色圣光的 3D 西方神圣天使/光翼守护瑞兽雕塑，背后射出璀璨夺目的金色神圣体积光柱（God Rays）与飞舞发光羽毛；\n"
            "2. 画面顶部 37% 为深邃纯净的皇家夜蓝/暗金云穹与微弱金粉星尘（不放杂乱强高光，确保微信白色昵称与祝福语清晰如刀）；\n"
            "3. 画面下方 84%~100% 延伸翻涌的鎏金祥云与深邃暗金圣光粒子直达底边，绝不画文字、圆框或按钮；"
        ),
        "pendant_extra": (
            "【双翼全包两角 · 专为扇动动画设计的对称神圣大天使金翅】：一对极其宏大、高饱和金光闪闪、根根立体发光羽毛分明的西方大天使展开双翼（左右严格对称），翅膀宽厚饱满的羽肩从顶部两侧优雅垂落并**严丝合缝完全包覆微信卡片左上角与右上角两个硬方角（绝不留空白方角！）**，外翼沿左右边框霸气舒展并向上高高扬起，顶中点缀一枚精致悬浮神圣金光环，中央超大矩形区域 100% 纯透明/纯黑留空，绝不画任何人物头像"
        ),
        "bubble_extra": "一对高饱和金光闪闪的迷你立体西方天使翅膀托起一枚璀璨金星光环，羽片锐利耀眼，在浅色与深色微信聊天气泡上均极震撼",
        "video_extra": (
            "固定机位，宏大炫目的高饱和金色圣光体积光柱从画面中心向外旋转辐射，漫天发光金羽与璀璨 3D 金箔光粒朝镜头扑面飞舞，神圣耀斑呼吸闪烁，史诗感拉满、首尾无缝循环。"
        ),
    },
    "dreamy_3d": {
        "label": "梦幻国风 / 3D 潮玩立体主体（双层分离 · 整机Q弹动效）",
        "default_colors": "绯霞流金、深绯星夜天幕、琉璃玉釉与 24K 香槟金",
        "cover_extra": (
            "1. 【纯背景氛围底幕（本图不画主角或机器本体，留给 1b 独立蓝幕 3D 主体做整机 Q 弹扭动！）】：绘制一张 3:4 梦幻国风仙境全画幅底幕；\n"
            "2. 顶部 37%（y=0~468px）为沉静深邃的深绯红/墨蓝星夜天幕与极淡远景微星（确保顶部白色昵称与祝福语拥有极致反差可读性）；\n"
            "3. 中段（38%~82%）为柔和温暖的霞光流金云霭柔光圈（用于稳稳衬托前方悬浮 Q 弹的 3D 立体主体）；\n"
            "4. 底部（85%~100%，圆心 98.4% 处）自然延伸为软糯绯粉珠光云海与极淡同心微光，承托微信原生「開」按钮，四边无白角、无边框、无文字。"
        ),
        "subject_extra": (
            "【纯蓝幕棚拍独立 3D 主体 · 专供 `hb.py living-cover` 光学抠图与整机 Q 弹扭动】：\n"
            "在**绝对均匀、纯平无阴影的纯色抠像亮蓝背景（#0038FF）**正中央，单独绘制一件高精度 Octane / C4D 光线追踪级 3D 立体主体（如：琉璃玉釉国风海棠花窗扭蛋机、或独立 3D 潮玩招财机台/吉祥物）：\n"
            "1. 【强 3D 立体层次】：厚实斜切倒角外凸框体 + 通透玻璃折射 + 暖白内置顶灯背光 + 精致立体小配件（如 24K 鎏金旋钮、暖光出蛋口、两只俏皮小机脚），绝非扁平贴纸或瘦长圆柱；\n"
            "2. 【四边安全留白】：主体四周至少保留 ≥12% 纯净 #0038FF 蓝幕边距，绝对不触碰、不被画布四边裁切；\n"
            "3. 主体色系使用暖金、朱砂红、羊脂玉白等暖调（避开冷蓝色机身以防抠图误伤），无底座投影、无地面反光、无任何文字。"
        ),
        "pendant_extra": (
            "同源材质的高精 3D 琉璃玉釉/鎏金顶部破框小主件（如盘云跃顶的琉璃金鲤或跨坐顶边萌宠），跨坐红包顶边中段、轮廓圆润饱满、四边留白充足不触边"
        ),
        "bubble_extra": "与顶部挂件同源的 3D 迷你探头头像/琉璃小饰件（1:1 正方画幅、四周留白 ≥20%、轮廓厚实高反差，缩到聊天小气泡上依然清晰可爱）",
        "video_extra": (
            "整机或核心 3D 主体在梦幻云海前欢快悬浮弹性扭摆、Q 弹挤压拉伸，流金光纱与温柔星尘粒子缓缓升腾旋转，首尾完美无缝循环。"
        ),
    },
    "studio_3d": {
        "label": "通用 3D 立体棚拍（潮玩/产品/雕塑/装置 · 双层分离 + 光影动效）",
        "default_colors": "高反差品牌主色、柔光棚拍高光与暖金/冷白轮廓光",
        "cover_extra": (
            "1. 【纯背景氛围舞台底幕（本图不画主角或产品本体，留给 1b 独立 3D 主体做光影+整机动效！）】：绘制一张 3:4 电影级立体棚拍背景舞台；\n"
            "2. 顶部 37%（y=0~468px）保持干净沉稳的深色/渐变负空间与柔和远景光晕（确保微信顶部白色昵称与祝福语高反差清晰可读）；\n"
            "3. 中段（38%~82%）为带景深虚化与柔光聚光台的氛围空间（稳稳承接前方悬浮或伫立的 3D 主体）；\n"
            "4. 底部（85%~100%，圆心 98.4% 处）自然延续舞台材质纹理、光带或微光环承托微信原生「開」按钮，四边无白角、无边框、无文字。"
        ),
        "subject_extra": (
            "【纯色幕独立 3D 棚拍主体 · 适配任意 3D 潮玩/盲盒/商业礼盒产品/金属玉雕/赛博机甲/机械装置】：\n"
            "在**绝对均匀、纯平无阴影的纯亮蓝幕（#0038FF）**（若主体自身包含大面积蓝色则改用纯亮绿幕 **#00FF44**）正中央，单独绘制一件 Octane / C4D / Redshift 离线光追渲染级的 3D 立体主体：\n"
            "1. 【三点棚拍布光（绝不发平！）】：45° 柔光箱主光塑造清晰受光面与明暗交界线 + 高反差背边缘轮廓光（Rim Light）把主体彻底从背景抠出 + 细腻环境反光与真实 AO 环境遮蔽；\n"
            "2. 【真 3D 几何纵深】：采用微透视 3/4 立体视角、厚实倒角/斜切边缘、可信材质反射（哑光磨砂/珠光烤漆/玻璃折射/拉丝金属/植绒绒毛）——严禁画成正面死平贴纸、廉价塑料低模或无意义的瘦长圆柱；\n"
            "3. 【四边安全留白】：主体四周至少保留 ≥12% 纯净背景边距，绝对不触碰、不被画布四边裁切；无地面投影、无支架、无任何文字。"
        ),
        "pendant_extra": (
            "同源 Octane 3D 材质的顶部破框立体小主件/角饰（跨坐顶边中段或全包两顶角），轮廓立体饱满、高光锐利、四边留白充足不触边"
        ),
        "bubble_extra": "同源 3D 材质的迷你探头头像/立体徽章（1:1 正方画幅、四周留白 ≥20%、强边缘高光，缩到聊天小气泡上依然一眼认出）",
        "video_extra": (
            "固定机位，棚拍主光束与高光流金扫光斜掠过 3D 立体表面，细腻轮廓光呼吸闪烁、主体微微弹性律动，景深光斑缓缓浮动，首尾无缝循环。"
        ),
    },
}


def build_gpt_layered_prompts(
    mascot_desc: str,
    theme_desc: str = "新春招财喜庆国潮",
    color_palette: Optional[str] = None,
    style: Literal["standard", "packaging", "obsidian_gold", "peek_interact", "night_firework", "angel_wings", "dreamy_3d", "studio_3d"] = "standard",
) -> dict[str, str]:
    """Generate anti-UI-pollution, anti-corner-gap, safe-zone-compliant prompts for full-suite cover creation."""
    preset = PROMPT_STYLE_PRESETS.get(style)
    if preset is None:
        raise ValueError(f"未知风格预设: {style}，可选: {', '.join(PROMPT_STYLE_PRESETS.keys())}")

    palette = color_palette or preset["default_colors"]
    style_tag = f"（风格范式：{preset['label']}）" if style != "standard" else ""

    prompts = {
        "1_普通/视频底图_AI提示词 (支持附参考图)": (
            f"请严格保持参考图中角色的五官、配色与造型特征一致，绘制一张 3:4 竖版全画幅节庆插画原画{style_tag}（非手机界面、非卡片mockup）。\n"
            f"【画面内容】：{mascot_desc}，整体氛围为「{theme_desc}」，主色调采用「{palette}」。\n"
            f"【严格构图与留白约束（已校准 2026 官方像素坐标）】：\n"
            f"{preset['cover_extra']}\n"
            f"【绝对禁止】：禁止出现任何文字、字母、水印、圆角边框、内嵌画框、底部弧线分割、圆形按钮、“开”字、手机界面或二维码，画面必须无边框铺满四边。"
        ),
        "2_异形封面挂件组件_AI提示词 (透明底PNG，用于合成破框效果)": (
            f"请严格参考主画面风格，生成一张【纯透明/纯黑单色孤立背景】的破框装饰组件{style_tag}。\n"
            f"【画面内容】：{preset['pendant_extra']}（主体设定：{mascot_desc}；风格：{theme_desc}；配色：{palette}）。\n"
            f"【防穿帮美学铁律】：\n"
            f"1. 微信红包本体永远是实心矩形！严禁画单薄的圆拱弧线斜切顶角导致露出两个尴尬的空白方角；要么用实体羽翼/云角完全包覆左右顶角，要么让主角紧凑跨坐在顶边中段；\n"
            f"2. 严禁与主封面重复画两个一模一样的主角大头（遵循“一体破框”或“叙事分工”原则）；\n"
            f"3. 背景 100% 纯净无脏边，四边留出充足安全边距不裁切光尖/羽尖，禁止包含任何文字、矩形外框或手机按钮。"
        ),
        "3_异形气泡挂件小图标_AI提示词 (透明底PNG，480x384聊天框小挂饰)": (
            f"【首选更省事做法】：若已生成完整的封面挂件原图，可直接复用来跑 `hb.py prep-pendant <封面挂件> build/my_bubble_pendant.png --type bubble --layout bubble_top`，100% 画风一致且绝不切残。\n"
            f"如需单独生图，请使用【1:1 正方画幅】（禁止 3:1 超宽横幅）在纯白/纯黑单色孤立背景上生成迷你高反差气泡破框小图标{style_tag}：\n"
            f"【画面内容】：{preset['bubble_extra']}（主体设定：{mascot_desc}；{theme_desc}风格；配色：{palette}）。\n"
            f"【防残缺铁律】：仅画探头半身/头像/顶饰（禁止画落地全身或底座），主体居中且四周留出 ≥20% 纯净空白边距（左/右/顶三边绝不触边被裁），无阴影脏边、无任何文字。"
        ),
        "4_封面故事竖屏插画_AI提示词 (3:5竖图，750x1250详情页展示)": (
            f"请保持参考图中角色形象一致，绘制一张 3:5 竖版全景故事感插画{style_tag}。\n"
            f"【画面内容】：{mascot_desc}置身于富有故事感与纵深感的「{theme_desc}」完整场景中，主色调呼应「{palette}」，光影层次丰富，核心角色与视觉焦点集中在画面中央安全区（上下两端各留 15% 延伸背景以防机型裁切）。\n"
            f"【禁止项】：禁止出现任何文字、Logo、边框或 UI 控件。"
        ),
        "5_即梦Seedance_可灵Kling_3秒无缝循环视频提示词 (首帧=尾帧=定稿封面图)": (
            f"固定机位，镜头主体位置稳定不偏移裁切（locked static camera framing）。"
            f"{preset['video_extra']}"
        ),
    }
    if "subject_extra" in preset:
        prompts["1b_独立3D主体_纯色幕棚拍提示词 (配合 living-cover 3D光效与整机动效)"] = (
            f"请保持与底幕一致的视觉风格与配色（{palette}），绘制独立 3D 主体：{mascot_desc}（主题：{theme_desc}）。\n"
            f"{preset['subject_extra']}\n"
            f"【生成后一步合成为带 3D 轮廓光/扫光/景深视差的动态封面】：\n"
            f"`uv run scripts/hb.py living-cover --bg <1_纯底幕图> --subject <1b_纯色幕3D主体> --out build/cover_video.mp4 --static-out build/cover.jpg --motion wiggle_bounce --lighting warm_gold`"
        )
    return prompts
