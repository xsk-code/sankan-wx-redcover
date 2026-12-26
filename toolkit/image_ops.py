"""
Static Cover, Shaped Pendant Auto-Splitter, Magenta Violation Diagnostic,
sRGB Conversion, PNG Quantizer (libimagequant with Pillow FASTOCTREE fallback),
Visual Alignment Guides, and Layered Anti-UI-Pollution Prompt Builder.
"""

from __future__ import annotations

import glob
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
    BUBBLE_BODY_IN_CANVAS,
    BUBBLE_CANVAS_SIZE,
    BUBBLE_PENDANT_FORBIDDEN_RECT,
    BUBBLE_PENDANT_IN_CANVAS,
    BUBBLE_PENDANT_OUTER_MARGIN_BOTTOM,
    BUBBLE_PENDANT_OUTER_MARGIN_TOP,
    BUBBLE_PENDANT_OUTER_MARGIN_X,
    BUBBLE_PENDANT_SAFE_BYTES,
    BUBBLE_PENDANT_SIZE,
    COVER_BOTTOM_FLAP_ZONE,
    COVER_HORIZONTAL_SAFE_INSET,
    COVER_IN_PENDANT_RECT,
    COVER_OPEN_BUTTON_CENTER,
    COVER_OPEN_BUTTON_RADIUS,
    COVER_OPEN_BUTTON_ZONE,
    COVER_PENDANT_FORBIDDEN_RECT,
    COVER_PENDANT_MAX_ASPECT_DISTORTION,
    COVER_PENDANT_OUTER_MARGIN_BOTTOM,
    COVER_PENDANT_OUTER_MARGIN_TOP,
    COVER_PENDANT_OUTER_MARGIN_X,
    COVER_PENDANT_SAFE_BYTES,
    COVER_PENDANT_SIZE,
    COVER_SAFE_BYTES,
    COVER_SAFE_SUBJECT,
    COVER_SAFE_TEXT_BAND,
    COVER_SIZE,
    COVER_TOP_OVERLAY,
    GUIDES_DIR,
    REDPACKET_CARD_IN_PENDANT_RECT,
    STORY_HORIZONTAL_SAFE_INSET,
    STORY_IMAGE_SAFE_BYTES,
    STORY_IMAGE_SIZE,
    STORY_VERTICAL_SAFE_INSET,
    Rect,
)


_ASSET_PINGFANG_CACHE: Optional[str] = None
_ASSET_PINGFANG_CHECKED = False


def find_chinese_font(custom_font: Optional[str] = None) -> Optional[str]:
    global _ASSET_PINGFANG_CACHE, _ASSET_PINGFANG_CHECKED
    if custom_font and Path(custom_font).is_file():
        return custom_font
    direct_pf = "/System/Library/Fonts/PingFang.ttc"
    if Path(direct_pf).is_file():
        return direct_pf
    if not _ASSET_PINGFANG_CHECKED:
        _ASSET_PINGFANG_CHECKED = True
        matches = sorted(glob.glob("/System/Library/AssetsV2/**/PingFang.ttc", recursive=True))
        if matches:
            _ASSET_PINGFANG_CACHE = matches[0]
    if _ASSET_PINGFANG_CACHE and Path(_ASSET_PINGFANG_CACHE).is_file():
        return _ASSET_PINGFANG_CACHE
    candidates = [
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
    for q in range(100, 19, -1):
        buf = BytesIO()
        rgb.save(
            buf,
            format="JPEG",
            quality=q,
            optimize=True,
            progressive=True,
            subsampling=0,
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

    # Repack indexed artwork without a second lossy quantization pass.
    if preserve_alpha and img.getcolors(256) is not None:
        # Exact RGBA palette, including translucent antialiasing ramps.
        rgba = np.asarray(img)
        colors, inverse = np.unique(rgba.view(np.uint32).ravel(), return_inverse=True)
        indexed = Image.frombytes("P", img.size, inverse.astype(np.uint8).tobytes())
        indexed.putpalette(colors.view(np.uint8).tobytes(), rawmode="RGBA")
        if indexed.convert("RGBA").tobytes() == img.tobytes():
            buf = BytesIO()
            indexed.save(buf, format="PNG", optimize=True, icc_profile=srgb_bytes)
            if buf.tell() <= max_bytes:
                out_path.write_bytes(buf.getvalue())
                return dict(path=str(out_path), width=img.width, height=img.height, bytes=buf.tell(),
                            size_kb=round(buf.tell()/1024, 1), color_space="sRGB", method="lossless_palette")
    # 2. Progressive quantization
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
        if preserve_alpha:
            # Preserve all 256 alpha levels whenever the file budget allows it.
            exact = quantized.convert("RGBA")
            exact.putalpha(img.getchannel("A"))
            exact.save(buf, format="PNG", optimize=True, compress_level=9, icc_profile=srgb_bytes)
            if buf.tell() <= max_bytes:
                data = buf.getvalue()
                out_path.write_bytes(data)
                return dict(path=str(out_path), width=img.width, height=img.height, bytes=len(data),
                            size_kb=round(len(data)/1024, 1), color_space="sRGB", method=method_name+"+alpha")
            buf = BytesIO()
            # Transparent holes must survive palette fallback.
            if np.any((np.asarray(img.getchannel("A")) == 0) &
                      (np.asarray(quantized.convert("RGBA").getchannel("A")) > 0)):
                continue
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

    return Image.fromarray(arr), cleared_count


def _max_contiguous_true_run(mask_1d: np.ndarray) -> int:
    """Return the longest contiguous True run in a 1D boolean mask."""
    if mask_1d.size == 0 or not bool(np.any(mask_1d)):
        return 0
    padded = np.concatenate(([0], mask_1d.astype(np.uint8), [0]))
    diffs = np.diff(padded)
    starts = np.where(diffs == 1)[0]
    ends = np.where(diffs == -1)[0]
    return int(np.max(ends - starts)) if len(starts) > 0 else 0


def _contain_on_transparent_canvas(
    img: Image.Image,
    target_size: tuple[int, int],
    margin_x: int = 0,
    margin_top: int = 0,
    margin_bottom: int = 0,
) -> Image.Image:
    """Proportionally fit RGBA image inside transparent target_size with outer margins, never cropping."""
    rgba = img.convert("RGBA")
    tw, th = target_size
    if rgba.size == target_size and margin_x == 0 and margin_top == 0 and margin_bottom == 0:
        return rgba
    avail_w = max(2, tw - 2 * margin_x)
    avail_h = max(2, th - margin_top - margin_bottom)
    sc = min(avail_w / max(1.0, float(rgba.width)), avail_h / max(1.0, float(rgba.height)))
    nw = max(2, int(round(rgba.width * sc)))
    nh = max(2, int(round(rgba.height * sc)))
    resized = rgba.resize((nw, nh), Image.Resampling.LANCZOS) if (nw, nh) != rgba.size else rgba
    canvas = Image.new("RGBA", target_size, (0, 0, 0, 0))
    px = margin_x + (avail_w - nw) // 2
    py = margin_top + (avail_h - nh) // 2
    canvas.alpha_composite(resized, dest=(px, py))
    return canvas


def _extend_fullbleed_canvas(
    src: Image.Image,
    target_size: tuple[int, int],
    centering: tuple[float, float] = (0.5, 0.5),
    bg_color: tuple[int, int, int] = (196, 48, 43),
) -> Image.Image:
    """
    Zero-crop seamless ambient canvas extension for full-bleed cover/story exports:
    scales `src` proportionally to fit inside `target_size`, pads extended edges with blurred
    edge-sampled ambient continuity (never duplicating patterns), and softly feathers extended seams.
    """
    if src.mode == "RGBA":
        bg = Image.new("RGBA", src.size, (*bg_color, 255))
        rgb = Image.alpha_composite(bg, src).convert("RGB")
    else:
        rgb = src.convert("RGB")

    tw, th = target_size
    sc = min(tw / max(1.0, float(rgb.width)), th / max(1.0, float(rgb.height)))
    nw = max(2, min(tw, int(round(rgb.width * sc))))
    nh = max(2, min(th, int(round(rgb.height * sc))))
    resized = rgb.resize((nw, nh), Image.Resampling.LANCZOS) if (nw, nh) != rgb.size else rgb
    if nw == tw and nh == th:
        return resized

    px = max(0, min(tw - nw, int(round((tw - nw) * centering[0]))))
    py = max(0, min(th - nh, int(round((th - nh) * centering[1]))))
    pad_l, pad_r = px, tw - nw - px
    pad_t, pad_b = py, th - nh - py

    arr = np.asarray(resized, dtype=np.uint8)
    padded = np.pad(arr, ((pad_t, pad_b), (pad_l, pad_r), (0, 0)), mode="edge")
    blur_radius = max(18, min(tw, th) // 22)
    ambient = Image.fromarray(padded).filter(ImageFilter.GaussianBlur(radius=blur_radius))

    # Build a feathered mask ONLY on edges that were actually extended so non-extended edges stay 100% crisp
    mask_arr = np.full((nh, nw), 255.0, dtype=np.float32)
    if pad_l > 0:
        fw = min(18, max(4, pad_l // 3), nw // 4)
        if fw > 1:
            mask_arr[:, :fw] *= np.linspace(0.0, 1.0, fw, dtype=np.float32)[None, :]
    if pad_r > 0:
        fw = min(18, max(4, pad_r // 3), nw // 4)
        if fw > 1:
            mask_arr[:, -fw:] *= np.linspace(1.0, 0.0, fw, dtype=np.float32)[None, :]
    if pad_t > 0:
        fh = min(18, max(4, pad_t // 3), nh // 4)
        if fh > 1:
            mask_arr[:fh, :] *= np.linspace(0.0, 1.0, fh, dtype=np.float32)[:, None]
    if pad_b > 0:
        fh = min(18, max(4, pad_b // 3), nh // 4)
        if fh > 1:
            mask_arr[-fh:, :] *= np.linspace(1.0, 0.0, fh, dtype=np.float32)[:, None]

    alpha_mask = Image.fromarray(np.clip(mask_arr, 0, 255).astype(np.uint8))
    ambient.paste(resized, (px, py), mask=alpha_mask)
    return ambient


def _strip_detail_score(strip_rgb: np.ndarray) -> float:
    """Estimate peak localized motif density (%) in a trimmed strip, ignoring smooth gradients."""
    if strip_rgb.size == 0 or strip_rgb.shape[0] < 4 or strip_rgb.shape[1] < 4:
        return 0.0
    dy = np.linalg.norm(strip_rgb[1:, :, :] - strip_rgb[:-1, :, :], axis=2)
    dx = np.linalg.norm(strip_rgb[:, 1:, :] - strip_rgb[:, :-1, :], axis=2)
    grad = np.maximum(dy[:, :-1], dx[:-1, :])
    edge_pct = float(np.mean(grad > 14.0)) * 100.0
    if edge_pct < 0.35:
        return 0.0
    med = np.median(strip_rgb, axis=(0, 1))
    dev = np.linalg.norm(strip_rgb[:-1, :-1, :] - med[None, None, :], axis=2)
    row_detail = np.mean((grad > 14.0) | (dev > 26.0), axis=1)
    top_k = max(1, len(row_detail) // 5)
    peak_band_pct = float(np.mean(np.sort(row_detail)[-top_k:])) * 100.0
    return round(peak_band_pct, 1)


def _fit_fullbleed_with_guard(
    src: Image.Image,
    target_size: tuple[int, int],
    centering: tuple[float, float] = (0.5, 0.5),
    fit_mode: Literal["auto", "crop", "extend"] = "auto",
) -> tuple[Image.Image, dict]:
    """
    Fit source artwork to full-bleed `target_size` with anti-clipping protection:
    - `auto`: crops silently only when aspect mismatch <= 4% or trimmed strips are uniform backdrop;
      switches to zero-crop ambient extension when trimmed strips contain visible motifs/details.
    - `extend`: always uses zero-crop ambient extension when aspect ratio differs.
    - `crop`: performs center-crop via ImageOps.fit and warns if significant motif area is sliced off.
    """
    tw, th = target_size
    sw, sh = src.size
    src_ratio = sw / max(1.0, float(sh))
    dst_ratio = tw / max(1.0, float(th))
    crop_x_pct = round(max(0.0, (1.0 - dst_ratio / max(1e-6, src_ratio)) * 100.0), 1)
    crop_y_pct = round(max(0.0, (1.0 - src_ratio / max(1e-6, dst_ratio)) * 100.0), 1)

    trimmed_detail = 0.0
    if crop_x_pct > 4.0 or crop_y_pct > 4.0:
        proxy_scale = min(1.0, 600.0 / max(1, max(sw, sh)))
        pw = max(12, int(round(sw * proxy_scale)))
        ph = max(12, int(round(sh * proxy_scale)))
        proxy = src.convert("RGB").resize((pw, ph), Image.Resampling.BILINEAR)
        arr = np.asarray(proxy, dtype=np.float32)
        scores = [0.0]
        if crop_x_pct > 4.0:
            keep_w = max(2, int(round(pw * (dst_ratio / max(1e-6, src_ratio)))))
            left_cut = max(0, int(round((pw - keep_w) * centering[0])))
            right_cut = max(0, pw - keep_w - left_cut)
            if left_cut >= 3:
                scores.append(_strip_detail_score(arr[:, :left_cut, :]))
            if right_cut >= 3:
                scores.append(_strip_detail_score(arr[:, pw - right_cut :, :]))
        if crop_y_pct > 4.0:
            keep_h = max(2, int(round(ph * (src_ratio / max(1e-6, dst_ratio)))))
            top_cut = max(0, int(round((ph - keep_h) * centering[1])))
            bot_cut = max(0, ph - keep_h - top_cut)
            if top_cut >= 3:
                scores.append(_strip_detail_score(arr[:top_cut, :, :]))
            if bot_cut >= 3:
                scores.append(_strip_detail_score(arr[ph - bot_cut :, :, :]))
        trimmed_detail = max(scores)

    crop_warning: Optional[str] = None
    if fit_mode == "extend":
        fitted = _extend_fullbleed_canvas(src, target_size, centering=centering)
        mode_used = "extend"
        crop_prevented = crop_x_pct > 1.0 or crop_y_pct > 1.0
    elif fit_mode == "crop":
        fitted = ImageOps.fit(src, target_size, method=Image.Resampling.LANCZOS, centering=centering)
        mode_used = "crop"
        crop_prevented = False
        if (crop_x_pct > 5.0 or crop_y_pct > 8.0) and trimmed_detail >= 12.0:
            crop_warning = (
                f"原图 ({sw}×{sh}) 与目标比例 ({tw}×{th}) 不一致，强行裁切已截掉横向 {crop_x_pct}% / 纵向 {crop_y_pct}% "
                f"含图案边缘（细节占比 {trimmed_detail}%），建议改用 `--fit-mode extend` 或按目标比例重绘。"
            )
    else:
        if (crop_x_pct > 4.0 or crop_y_pct > 4.0) and trimmed_detail >= 12.0:
            fitted = _extend_fullbleed_canvas(src, target_size, centering=centering)
            mode_used = "auto->extend"
            crop_prevented = True
            if max(crop_x_pct, crop_y_pct) > 25.0:
                crop_warning = (
                    f"原图 ({sw}×{sh}) 与目标画幅 ({tw}×{th}) 比例差异较大（横向 {crop_x_pct}% / 纵向 {crop_y_pct}%），"
                    "已自动启用无裁切无缝延展避免切图；如需更佳构图，建议按目标比例直接生成原画。"
                )
        else:
            fitted = ImageOps.fit(src, target_size, method=Image.Resampling.LANCZOS, centering=centering)
            mode_used = "auto->crop"
            crop_prevented = False

    meta = {
        "source_size": [sw, sh],
        "fit_mode_used": mode_used,
        "crop_x_pct": crop_x_pct,
        "crop_y_pct": crop_y_pct,
        "trimmed_detail_pct": trimmed_detail,
        "crop_prevented": crop_prevented,
        "crop_warning": crop_warning,
    }
    return fitted, meta


def check_fullbleed_edge_clipping(
    img: Image.Image,
    asset_type: Literal["cover", "story_image"] = "cover",
) -> dict:
    """
    Detect edge-clipping & border artifacts on full-bleed cover (957x1278) or story (750x1250) images:
    - Hard error on unambiguous residual white corners or solid black/white letterbox bars.
    - Advisory warning when high-contrast discrete motifs are visibly sliced along left/right edges.
    """
    arr = np.asarray(img.convert("RGB"), dtype=np.float32)
    h, w = arr.shape[:2]
    error_msg: Optional[str] = None
    warn_msg: Optional[str] = None
    label = "主封面" if asset_type == "cover" else "封面故事图"

    # Check A1: Unambiguous residual white corners
    c_sz = max(6, min(12, min(w, h) // 60))
    ring_in = max(24, min(48, min(w, h) // 20))
    corners = [
        (arr[:c_sz, :c_sz], arr[ring_in : ring_in + 16, ring_in : ring_in + 16], "左上角"),
        (arr[:c_sz, -c_sz:], arr[ring_in : ring_in + 16, -ring_in - 16 : -ring_in], "右上角"),
        (arr[-c_sz:, :c_sz], arr[-ring_in - 16 : -ring_in, ring_in : ring_in + 16], "左下角"),
        (arr[-c_sz:, -c_sz:], arr[-ring_in - 16 : -ring_in, -ring_in - 16 : -ring_in], "右下角"),
    ]
    bad_corners = []
    for c_patch, i_patch, cname in corners:
        c_mean = float(np.mean(c_patch))
        c_std = float(np.std(c_patch))
        i_med = np.median(i_patch, axis=(0, 1))
        c_med = np.median(c_patch, axis=(0, 1))
        dist = float(np.linalg.norm(c_med - i_med))
        if c_mean > 246.0 and c_std < 5.0 and dist > 55.0:
            bad_corners.append(cname)
    if bad_corners:
        error_msg = (
            f"检测到{label}四角存在疑似残留白角（{'、'.join(bad_corners)}），"
            "上传后可能露白穿帮，请重绘满幅底图或微调裁切去除白角。"
        )

    # Check A2: Solid black or white letterbox bars on opposing edges
    if error_msg is None:
        bar_w = max(8, min(14, w // 60))
        bar_h = max(8, min(14, h // 60))
        l_bar, r_bar = arr[:, :bar_w], arr[:, -bar_w:]
        l_in, r_in = arr[:, bar_w + 8 : bar_w + 24], arr[:, -bar_w - 24 : -bar_w - 8]
        t_bar, b_bar = arr[:bar_h, :], arr[-bar_h:, :]
        t_in, b_in = arr[bar_h + 8 : bar_h + 24, :], arr[-bar_h - 24 : -bar_h - 8, :]

        def _is_letterbox(b1: np.ndarray, b2: np.ndarray, i1: np.ndarray, i2: np.ndarray) -> bool:
            m1, s1 = float(np.mean(b1)), float(np.std(b1))
            m2, s2 = float(np.mean(b2)), float(np.std(b2))
            is_black = m1 < 8.0 and m2 < 8.0 and s1 < 3.0 and s2 < 3.0
            is_white = m1 > 248.0 and m2 > 248.0 and s1 < 3.0 and s2 < 3.0
            if not (is_black or is_white):
                return False
            d1 = float(np.linalg.norm(np.median(b1, axis=(0, 1)) - np.median(i1, axis=(0, 1))))
            d2 = float(np.linalg.norm(np.median(b2, axis=(0, 1)) - np.median(i2, axis=(0, 1))))
            return d1 > 50.0 and d2 > 50.0

        if _is_letterbox(l_bar, r_bar, l_in, r_in):
            error_msg = f"检测到{label}左右两侧存在纯黑/纯白黑边（letterbox），请导出无边框满幅画面。"
        elif _is_letterbox(t_bar, b_bar, t_in, b_in):
            error_msg = f"检测到{label}上下两端存在纯黑/纯白黑边（letterbox），请导出无边框满幅画面。"

    # Check B: High-contrast discrete motifs sliced along left/right edges (advisory warning)
    y0 = int(round(h * (0.18 if asset_type == "cover" else 0.12)))
    y1 = int(round(h * (0.86 if asset_type == "cover" else 0.88)))
    band = arr[y0:y1, :, :]
    dy = np.linalg.norm(band[1:, :, :] - band[:-1, :, :], axis=2)

    def _edge_stats(strip_dy: np.ndarray, strip_rgb: np.ndarray, margin_rgb: np.ndarray) -> float:
        crossings = int(np.count_nonzero(np.max(strip_dy, axis=1) > 24.0))
        col_range = float(np.max(np.percentile(strip_rgb, 95, axis=(0, 1)) - np.percentile(strip_rgb, 5, axis=(0, 1))))
        if crossings < 2 or col_range <= 45.0:
            return 0.0
        bg_med = np.median(margin_rgb, axis=(0, 1))
        dist = np.linalg.norm(strip_rgb - bg_med[None, None, :], axis=2)
        cut_pct = float(np.mean(np.max(dist, axis=1) > 45.0)) * 100.0
        return round(cut_pct, 1)

    left_pct = _edge_stats(dy[:, :4], band[:, :4, :], band[:, :16, :])
    right_pct = _edge_stats(dy[:, -4:], band[:, -4:, :], band[:, -16:, :])
    sliced_sides = []
    if left_pct >= 20.0:
        sliced_sides.append(f"左侧({left_pct}%)")
    if right_pct >= 20.0:
        sliced_sides.append(f"右侧({right_pct}%)")
    if sliced_sides and error_msg is None:
        warn_msg = (
            f"检测到{label}{'、'.join(sliced_sides)}边缘存在高反差图案被直接贴边截断的风险，"
            "建议检查原图比例并用 `--fit-mode extend` 无裁切延展，或重绘时为左右保留 ≥8% 安全留白。"
        )

    return {
        "passed": error_msg is None,
        "error": error_msg,
        "warning": warn_msg,
        "edge_detail_pct": {"left": left_pct, "right": right_pct},
    }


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
    viol_mask = Image.fromarray(viol_mask_arr)
    viol_bbox = viol_mask.getbbox()
    opaque_pct = round(float(np.count_nonzero(alpha > alpha_threshold)) / (expected_size[0] * expected_size[1]) * 100.0, 1)

    if viol_count > 0:
        errors.append(
            f"官方不可编辑禁区 {forbidden.box} 内检测到 {viol_count} 个违规像素 (Alpha>{alpha_threshold}, bbox={viol_bbox})，上传后台将被拦截！"
        )
    if fsize > max_bytes + 12_200:  # > 300 KB
        errors.append(f"文件体积 {fsize / 1024:.1f} KB 超过 300 KB 上限。")

    clip_chk = check_pendant_clipping_defect(img, pendant_type=pendant_type)
    contact = check_pendant_contact(img, pendant_type)
    if contact["error"]:
        errors.append(contact["error"])
    if clip_chk["error"]:
        errors.append(clip_chk["error"])
    seat_chk = check_pendant_top_seating(img) if pendant_type == "cover" else None
    if seat_chk and seat_chk.get("error"):
        errors.append(seat_chk["error"])

    if diag_out is not None:
        w, h = expected_size
        header_h = 84
        canvas = Image.new("RGB", (w, h + header_h), (24, 24, 28))
        draw = ImageDraw.Draw(canvas)
        f_title = load_font(24 if w >= 800 else 15)
        f_sub = load_font(17 if w >= 800 else 12)
        label = "封面挂件" if pendant_type == "cover" else "气泡挂件"
        if contact["passed"] and viol_count == 0 and clip_chk["error"] is None and not (seat_chk and seat_chk.get("error")):
            status_txt = "通过（禁区 0 越界 · 边缘完整 · 压边稳固）" if pendant_type == "cover" else "通过（禁区 0 越界 · 边缘完整）"
            status_col = (72, 214, 126)
        elif viol_count > 0:
            status_txt = f"拦截：发现 {viol_count} 个禁区越界像素（品红高亮）"
            status_col = (255, 76, 142)
        elif contact["error"]:
            status_txt = "拦截：挂件主体未压实边缘"
            status_col = (255, 168, 56)
        elif seat_chk and seat_chk.get("error"):
            status_txt = "拦截：顶部中段悬空脱离 y=114 卡片顶边（露出黑缝）"
            status_col = (255, 168, 56)
        else:
            status_txt = "拦截：检测到挂件外框边缘被硬裁切（橙色高亮）"
            status_col = (255, 168, 56)

        draw.text((18, 14), f"{label} 官方禁区诊断：{status_txt}", fill=status_col, font=f_title)
        draw.text(
            (18, 48),
            (
                f"蓝区=不可编辑禁区 {forbidden.box} | 绿框=主卡轮廓(y=114顶边) | 品红=禁区越界 | 橙框=外围安全留白"
                if pendant_type == "cover"
                else f"蓝区=不可编辑禁区 {forbidden.box} | 品红=禁区越界 | 橙框=外围安全留白"
            ),
            fill=(200, 204, 214),
            font=f_sub,
        )

        board = _make_checkerboard((w, h), tile=24 if w >= 800 else 16).convert("RGBA")
        blue = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        b_draw = ImageDraw.Draw(blue)
        b_draw.rectangle(forbidden.draw_box, fill=(32, 124, 255, 74), outline=(32, 124, 255, 220), width=3)
        if pendant_type == "cover":
            b_draw.rounded_rectangle(REDPACKET_CARD_IN_PENDANT_RECT.draw_box, radius=28, outline=(52, 212, 138, 220), width=3)
            b_draw.line(
                [(REDPACKET_CARD_IN_PENDANT_RECT.x, REDPACKET_CARD_IN_PENDANT_RECT.y), (REDPACKET_CARD_IN_PENDANT_RECT.right, REDPACKET_CARD_IN_PENDANT_RECT.y)],
                fill=(52, 232, 152, 240),
                width=2,
            )
        mx = COVER_PENDANT_OUTER_MARGIN_X if pendant_type == "cover" else BUBBLE_PENDANT_OUTER_MARGIN_X
        mt = COVER_PENDANT_OUTER_MARGIN_TOP if pendant_type == "cover" else BUBBLE_PENDANT_OUTER_MARGIN_TOP
        mb = COVER_PENDANT_OUTER_MARGIN_BOTTOM if pendant_type == "cover" else 0
        b_draw.rectangle((mx, mt, w - 1 - mx, h - 1 - mb), outline=(255, 190, 64, 175), width=2)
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

        if clip_chk["error"] is not None:
            border_mask_arr = np.zeros((h, w), dtype=np.uint8)
            border_mask_arr[:, :4] = np.where(alpha[:, :4] > 45, 255, 0)
            border_mask_arr[:, -4:] = np.maximum(border_mask_arr[:, -4:], np.where(alpha[:, -4:] > 45, 255, 0))
            border_mask_arr[:4, :] = np.maximum(border_mask_arr[:4, :], np.where(alpha[:4, :] > 45, 255, 0))
            border_mask_arr[-4:, :] = np.maximum(border_mask_arr[-4:, :], np.where(alpha[-4:, :] > 45, 255, 0))
            if np.any(border_mask_arr):
                orange = Image.new("RGBA", (w, h), (255, 156, 24, 230))
                empty = Image.new("RGBA", (w, h), (0, 0, 0, 0))
                board = Image.alpha_composite(board, Image.composite(orange, empty, Image.fromarray(border_mask_arr)))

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
        "clipping_check": clip_chk,
        "top_seating_check": seat_chk,
        "errors": errors,
    }


def _working_master(src: Image.Image):
    minimum = 3840
    scale = max(1, minimum / max(src.size))
    if scale > 1:
        return src.resize((round(src.width * scale), round(src.height * scale)), Image.Resampling.LANCZOS)
    return src


def export_static_cover(
    src_path: Path | str,
    out_path: Path | str,
    centering: tuple[float, float] = (0.5, 0.5),
    as_png: bool = False,
    fit_mode: Literal["auto", "crop", "extend"] = "auto",
) -> dict:
    """Fit source image to 957x1278 sRGB (guarding against accidental side clipping) and export <=500KB cover."""
    src = load_rgba(src_path)
    master = _working_master(src)
    fitted, fit_meta = _fit_fullbleed_with_guard(master, COVER_SIZE, centering=centering, fit_mode=fit_mode)
    out = Path(out_path)
    if as_png or out.suffix.lower() == ".png":
        info = save_png_under_limit(fitted, out, max_bytes=COVER_SAFE_BYTES, preserve_alpha=False)
    else:
        info = save_jpeg_under_limit(fitted, out, max_bytes=COVER_SAFE_BYTES)
    info.update(fit_meta)
    info.update(source_size=list(src.size), working_size=list(master.size), interpolation=master is not src)
    info["edge_clipping_check"] = check_fullbleed_edge_clipping(fitted, asset_type="cover")
    return info


def export_story_image(
    src_path: Path | str,
    out_path: Path | str,
    centering: tuple[float, float] = (0.5, 0.5),
    fit_mode: Literal["auto", "crop", "extend"] = "auto",
) -> dict:
    """Fit source image to 750x1250 sRGB (guarding against accidental side clipping) and export <=300KB story image."""
    src = load_rgba(src_path)
    master = _working_master(src)
    fitted, fit_meta = _fit_fullbleed_with_guard(master, STORY_IMAGE_SIZE, centering=centering, fit_mode=fit_mode)
    out = Path(out_path)
    if out.suffix.lower() == ".png":
        info = save_png_under_limit(fitted, out, max_bytes=STORY_IMAGE_SAFE_BYTES, preserve_alpha=False)
    else:
        info = save_jpeg_under_limit(fitted, out, max_bytes=STORY_IMAGE_SAFE_BYTES)
    info.update(fit_meta)
    info.update(source_size=list(src.size), working_size=list(master.size), interpolation=master is not src)
    info["edge_clipping_check"] = check_fullbleed_edge_clipping(fitted, asset_type="story_image")
    return info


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

        ext_img = Image.fromarray(np.where(visited, 255, 0).astype(np.uint8))
        ext_dil = np.asarray(ext_img.filter(ImageFilter.MaxFilter(7)), dtype=np.float32) / 255.0
        in_band = (ext_dil > 0.5) & (~visited)

        alpha01 = np.where(visited, 0.0, 1.0).astype(np.float32)
        band_a = np.clip((44.0 - ex) / 48.0, 0.0, 1.0)
        alpha01 = np.where(in_band, np.minimum(1.0, band_a), alpha01)

        a_img = Image.fromarray(np.clip(alpha01 * 255.0, 0, 255).astype(np.uint8))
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
        return Image.fromarray(out), tag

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
        return Image.fromarray(out), tag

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
        Image.fromarray(np.where(bg_ext, 255, 0).astype(np.uint8)).filter(ImageFilter.MaxFilter(5)),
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
    return Image.fromarray(out), tag


def check_pendant_corner_coverage(img: Image.Image) -> dict:
    """
    Detect the classic 'bare rectangular corner' defect on 1053x1746 WeChat cover pendants:
    WeChat cards always have solid top corners at (48, 114) and (1005, 114).
    - Hard error (`bare_corner_error`): fires when a pendant has side frames (`has_sides`)
      or reaches across the card's top corners (`reaches_card_corners`) yet leaves either
      top corner bare (<18% coverage).
    - Non-blocking warning (`bare_corner_warning`): fires for centered wide toppers without
      sides that do not reach the card corners.
    """
    rgba = img.convert("RGBA")
    if rgba.size != COVER_PENDANT_SIZE:
        return {
            "is_wide_or_frame": False,
            "requires_corner_wrap": False,
            "left_corner_pct": 0.0,
            "right_corner_pct": 0.0,
            "bare_corner_warning": None,
            "bare_corner_error": None,
        }

    alpha = np.asarray(rgba, dtype=np.uint8)[:, :, 3]
    top_band = alpha[:340, :] > 45
    cols_hit = np.where(top_band.any(axis=0))[0]
    x_min = int(cols_hit[0]) if len(cols_hit) > 1 else 0
    x_max = int(cols_hit[-1]) if len(cols_hit) > 1 else 0
    span_w = (x_max - x_min) if len(cols_hit) > 1 else 0
    has_sides = (int(np.count_nonzero(alpha[350:1200, :82] > 45)) > 300) and (
        int(np.count_nonzero(alpha[350:1200, 971:] > 45)) > 300
    )
    card = REDPACKET_CARD_IN_PENDANT_RECT
    reaches_card_corners = (len(cols_hit) > 1) and (x_min <= card.x + 12) and (x_max >= card.right - 12)
    is_wide_or_frame = has_sides or (span_w > 530)
    requires_corner_wrap = has_sides or reaches_card_corners

    l_cov = round(float(np.mean(alpha[card.y:card.y + 50, card.x:card.x + 64] > 45)) * 100.0, 1)
    r_cov = round(float(np.mean(alpha[card.y:card.y + 50, card.right - 64:card.right] > 45)) * 100.0, 1)

    warn = None
    err = None
    if requires_corner_wrap and (l_cov < 18.0 or r_cov < 18.0):
        err = (
            f"检测到宽幅/三面挂件在红包左右顶角覆盖稀疏（左角 {l_cov}% / 右角 {r_cov}%），"
            "实机拆红包页可能在弧线外侧露出两个尴尬空白方角！请改用 `assemble-pendant --corner ...` 或 "
            "`prep-pendant --layout wings_wrap` 全包两顶角，烟花类请用 `animate-pendant none ... --motion firework_burst`。"
        )
        warn = err
    elif is_wide_or_frame and (l_cov < 18.0 or r_cov < 18.0):
        warn = (
            f"提醒：居中宽顶饰（跨度 {span_w}px）未延伸包覆红包左右顶角（左角 {l_cov}% / 右角 {r_cov}%）；"
            "若仅做居中顶部横幅可忽略，若希望三面全包框请改用 `assemble-pendant` 或 `wings_wrap` 包覆两顶角。"
        )
    return {
        "is_wide_or_frame": is_wide_or_frame,
        "requires_corner_wrap": requires_corner_wrap,
        "left_corner_pct": l_cov,
        "right_corner_pct": r_cov,
        "bare_corner_warning": warn,
        "bare_corner_error": err,
    }


def _visible_column_bottoms(top_band: np.ndarray) -> np.ndarray:
    active = top_band.any(axis=0)
    return top_band.shape[0] - 1 - np.argmax(top_band[::-1, active], axis=0)


def check_pendant_contact(img: Image.Image, pendant_type: str) -> dict:
    """Check load-bearing silhouettes in strips ordered from outside to inside."""
    alpha = np.asarray(img.convert("RGBA").getchannel("A"))
    a = alpha >= 96
    if pendant_type == "bubble":
        r, f = BUBBLE_BODY_IN_CANVAS, BUBBLE_PENDANT_FORBIDDEN_RECT
        strips = [("气泡顶部", a[:f.y], r.y), ("气泡底部", a[f.bottom:][::-1], img.height-r.bottom)]
    else:
        r, f = REDPACKET_CARD_IN_PENDANT_RECT, COVER_PENDANT_FORBIDDEN_RECT
        # Treat diffuse light effects as particles unless a solid body is present.
        solid = alpha >= 192
        sides = a[r.y:r.bottom].T
        cores = {"封面顶部": solid[:r.y, r.x:r.right],
                 "封面左侧": solid[r.y:r.bottom, :r.x].T,
                 "封面右侧": solid[r.y:r.bottom, r.right:].T[::-1],
                 "封面底部": solid[r.bottom:, r.x:r.right][::-1]}
        strips = [("封面顶部", a[:f.y, r.x:r.right], r.y),
                  ("封面左侧", sides[:f.x], r.x),
                  ("封面右侧", sides[f.right:][::-1], img.width-r.right),
                  ("封面底部", a[f.bottom:, r.x:r.right][::-1], img.height-r.bottom)]
    checks, failures = [], []
    for label, band, edge in strips:
        # Split distinct ornaments along an edge so one cannot mask another.
        cols = np.flatnonzero(band[:edge].any(axis=0))
        for group in np.split(cols, np.flatnonzero(np.diff(cols) > 3) + 1):
            if not group.size:
                continue
            part = band[:, group[0]:group[-1]+1]
            outside = part[:edge]
            if outside.sum() < 48:  # ignore isolated specks
                continue
            # Sparse particle trails have no solid body. Look for a compact
            # opaque patch before treating a cover projection as an ornament.
            if pendant_type == "cover":
                core = cores[label][:, group[0]:group[-1]+1]
                k = 6 if core.sum() >= 0.8 * outside.sum() else 24
                sums = np.pad(core, ((1, 0), (1, 0))).cumsum(0, dtype=np.int32).cumsum(1, dtype=np.int32)
                windows = sums[k:, k:] - sums[:-k, k:] - sums[k:, :-k] + sums[:-k, :-k]
                if not np.any(windows == k*k):
                    continue
            width = int(outside.sum(axis=1).max())
            bridge = int(part[edge-2:edge+4].all(axis=0).sum())
            needed = max(3, round(width * 0.30))
            checks.append(dict(edge=label, start=int(group[0]), bridge=bridge, required=needed))
            if bridge < needed:
                failures.append(f"{label}挂件悬空或仅细线搭边（连续压边 {bridge}/{needed}px），请将主体向内压实并检查合成图")
    return {"passed": not failures, "checks": checks, "error": "、".join(failures) or None}


def _seat_depth(piece: Image.Image, bottom: bool = False) -> int:
    """Depth to the last substantial row, excluding tassels and soft shadows."""
    mask = np.asarray(piece.getchannel("A")) >= 96
    widths = (mask[::-1] if bottom else mask).sum(axis=1)
    rows = np.flatnonzero(widths >= max(3, widths.max() * 0.55))
    return int(rows[-1]) + 1 if rows.size else piece.height


def check_pendant_top_seating(img: Image.Image) -> dict:
    """
    Detect a floating top ornament, and check middle-column seating on wide frames.
    """
    rgba = img.convert("RGBA")
    if rgba.size != COVER_PENDANT_SIZE:
        return {"checked": False, "median_bottom_y": 0.0, "floating_pct": 0.0, "error": None, "warning": None}

    alpha = np.asarray(rgba, dtype=np.uint8)[:, :, 3]
    top_band = alpha[:342, :] > 45
    rows_hit = np.flatnonzero(top_band.any(axis=1))
    card_top = REDPACKET_CARD_IN_PENDANT_RECT.y
    if rows_hit.size and rows_hit[-1] < card_top:
        bottom_y = int(rows_hit[-1])
        return {
            "checked": True,
            "median_bottom_y": float(bottom_y),
            "floating_pct": 100.0,
            "error": (
                f"检测到封面挂件顶饰底缘悬空在 y={bottom_y}，未触及主卡顶边 y={card_top}。"
                "请用 `prep-pendant --layout top_center` 重新跨顶排版，或用 `assemble-pendant` 调整顶冠压边。"
            ),
            "warning": None,
        }
    cols_hit = np.where(top_band.any(axis=0))[0]
    span_w = int(cols_hit[-1] - cols_hit[0]) if len(cols_hit) > 1 else 0
    has_sides = (int(np.count_nonzero(alpha[350:1200, :82] > 45)) > 300) and (
        int(np.count_nonzero(alpha[350:1200, 971:] > 45)) > 300
    )
    is_wide_or_frame = has_sides or (span_w > 530)
    if not is_wide_or_frame:
        return {
            "checked": bool(rows_hit.size),
            "median_bottom_y": float(rows_hit[-1]) if rows_hit.size else 0.0,
            "floating_pct": 0.0,
            "error": None,
            "warning": None,
        }

    center_band = alpha[:342, 340:713] > 45
    center_bot_y = _visible_column_bottoms(center_band)
    mid_band = alpha[:342, 180:873] > 45
    col_bot_y = _visible_column_bottoms(mid_band)
    if col_bot_y.size < 160 and center_bot_y.size < 80:
        return {"checked": False, "median_bottom_y": 0.0, "floating_pct": 0.0, "error": None, "warning": None}

    if center_bot_y.size >= 80:
        # Modular pendants often pair a seated central crown with L-corners whose upper arms extend
        # above y=114 at x=180..340 / 713..873. Judge seating primarily by the central crown span
        # so an intact seated crown is never falsely flagged as floating.
        eval_bots = center_bot_y
    else:
        eval_bots = col_bot_y

    median_bot = round(float(np.median(eval_bots)), 1)
    floating_pct = round(float(np.mean(eval_bots < 116.0)) * 100.0, 1)

    err_msg: Optional[str] = None
    warn_msg: Optional[str] = None
    if median_bot < 116.0 or (floating_pct >= 35.0 and median_bot < 130.0):
        err_msg = (
            f"检测到封面挂件顶部中段下缘悬空在 y={median_bot:.0f}（{floating_pct:.1f}% 列未触及主卡顶边 y=114），"
            "拆红包页卡片上方会露出明显黑色悬空缝隙！请改用 `hb.py assemble-pendant --top-seat-y 165 ...` "
            "或把顶部装饰下缘稳固压住 y=130..220。"
        )
    elif median_bot < 124.0 or (floating_pct >= 15.0 and median_bot < 136.0):
        warn_msg = (
            f"提醒：封面挂件顶部中段下缘偏高（中位 y={median_bot:.0f}，仅略微搭住 y=114 顶边），"
            "建议下移至 y=130..180 压边更稳固。"
        )
    return {
        "checked": True,
        "median_bottom_y": median_bot,
        "floating_pct": floating_pct,
        "error": err_msg,
        "warning": warn_msg,
    }


def check_pendant_breakout_effect(
    img: Image.Image,
    pendant_type: Literal["cover", "bubble"] = "cover",
) -> dict:
    """Measure the share and reach of visible pixels outside the card or bubble."""
    alpha = np.asarray(img.convert("RGBA"), dtype=np.uint8)[:, :, 3]
    visible = alpha > 45
    total = int(np.count_nonzero(visible))
    bbox = Image.fromarray(visible).getbbox()
    if pendant_type == "cover":
        body = REDPACKET_CARD_IN_PENDANT_RECT
        inside = visible[body.y:body.bottom, body.x:body.right]
        pct_key, min_pct, min_depth = "outside_card_pct", 8.0, 18
        label = "卡片"
        fix = (
            "请改用 `prep-pendant --layout top_center` 或 `assemble-pendant` 让顶饰跨骑 y=114，"
            "也可取消挂件，交付纯普通封面。"
        )
    else:
        body = BUBBLE_BODY_IN_CANVAS
        inside = visible[body.y:body.bottom, :]
        pct_key, min_pct, min_depth = "outside_bubble_pct", 10.0, 14
        label = "气泡"
        fix = "请用独立的 1:1 小图标运行 `prep-pendant --type bubble --layout bubble_top`，让顶饰跨骑 y=60。"

    outside_pct = (total - int(np.count_nonzero(inside))) * 100.0 / max(1, total)
    depths = {
        "top_protrude_px": max(0, body.y - bbox[1]) if bbox else 0,
        "bottom_protrude_px": max(0, bbox[3] - body.bottom) if bbox else 0,
    }
    if pendant_type == "cover":
        depths["left_protrude_px"] = max(0, body.x - bbox[0]) if bbox else 0
        depths["right_protrude_px"] = max(0, bbox[2] - body.right) if bbox else 0
    max_depth = max(depths.values())
    error = warning = None
    if not total:
        error = f"假破框：挂件没有可见像素（Alpha > 45）。{fix}"
    elif outside_pct < min_pct or max_depth < min_depth:
        error = (
            f"假破框：挂件几乎全缩在{label}内部或探出距离不足"
            f"（框外 {outside_pct:.1f}%，最远 {max_depth}px，须达到 {min_pct:g}% 且 {min_depth}px）。{fix}"
        )
    elif pendant_type == "cover" and (outside_pct < 18.0 or max_depth < 36):
        warning = f"封面挂件破框幅度偏弱（框外 {outside_pct:.1f}%，最远 {max_depth}px）。{fix}"
    return {
        "passed": error is None,
        "visible_pixels": total,
        pct_key: round(outside_pct, 2),
        **depths,
        "max_protrude_px": max_depth,
        **(
            {
                "dual_breakout": bool(
                    depths["top_protrude_px"] >= 14 and depths["bottom_protrude_px"] >= 14
                )
            }
            if pendant_type == "bubble"
            else {}
        ),
        "error": error,
        "warning": warning,
    }


def _measure_bottom_guillotine(band_alpha: np.ndarray) -> dict:
    """
    Detect a razor-sharp horizontal guillotine cut along the bottom edge of a top/bubble pendant band.
    Distinguishes pre-cropped/severed artwork (multiple separate shapes or wide opaque slab sliced flat
    on one scanline with >=200->=15 1px alpha cliff) from natural rounded or organic contours.
    """
    if band_alpha.size == 0 or band_alpha.shape[0] < 8 or band_alpha.shape[1] < 24:
        return {
            "active_cols": 0,
            "mode_y": 0,
            "exact_pct": 0.0,
            "razor_pct": 0.0,
            "razor_run": 0,
            "wide_gaps": 0,
        }
    vis = band_alpha > 45
    active_cols = vis.any(axis=0)
    n_act = int(np.count_nonzero(active_cols))
    if n_act < 24:
        return {
            "active_cols": n_act,
            "mode_y": 0,
            "exact_pct": 0.0,
            "razor_pct": 0.0,
            "razor_run": 0,
            "wide_gaps": 0,
        }
    col_bot = band_alpha.shape[0] - 1 - np.argmax(vis[::-1, active_cols], axis=0)
    vals, counts = np.unique(col_bot, return_counts=True)
    best_idx = int(np.argmax(counts))
    mode_y = int(vals[best_idx])
    mode_cnt = int(counts[best_idx])
    exact_pct = round(mode_cnt / n_act * 100.0, 1)

    row = band_alpha[mode_y, :]
    nxt = band_alpha[mode_y + 1, :] if (mode_y + 1) < band_alpha.shape[0] else np.zeros_like(row)
    razor = (row >= 200) & (nxt <= 15)
    razor_cnt = int(np.count_nonzero(razor))
    razor_pct = round(razor_cnt / n_act * 100.0, 1)
    razor_run = _max_contiguous_true_run(razor)

    # Count distinct horizontal segments (>=12px) all severed along the exact same scanline
    seg_mask = (row > 45) & (nxt <= 20)
    padded = np.concatenate([[False], seg_mask, [False]])
    starts = np.where(~padded[:-1] & padded[1:])[0]
    ends = np.where(padded[:-1] & ~padded[1:])[0]
    segs = [(int(s), int(e)) for s, e in zip(starts, ends) if (e - s) >= 12]
    wide_gaps = sum(1 for i in range(len(segs) - 1) if (segs[i + 1][0] - segs[i][1]) >= 12)

    return {
        "active_cols": n_act,
        "mode_y": mode_y,
        "exact_pct": exact_pct,
        "razor_pct": razor_pct,
        "razor_run": razor_run,
        "wide_gaps": wide_gaps,
    }


def check_pendant_clipping_defect(
    img: Image.Image,
    pendant_type: Literal["cover", "bubble"] = "bubble",
) -> dict:
    """
    Detect real-world pendant clipping & background-removal defects across ALL layouts:
    1. Outer canvas-border truncation (x=0, x=W-1, y=0, y=H-1) on compact, wide, three-sided, or wings pendants.
    2. Unremoved solid opaque rectangle (>=85% flat opaque walls -> cutout failed).
    3. Straight-cliff severed edges including horizontal bottom guillotine cuts (e.g. manual im.crop()).
    4. Inner forbidden-rect vertical knife-cut warning on side wings lacking smooth side feathering.
    """
    rgba = img.convert("RGBA")
    alpha = np.asarray(rgba, dtype=np.uint8)[:, :, 3]
    h, w = alpha.shape
    ys_f, xs_f = np.where(alpha > 45)
    if len(xs_f) < 16:
        return {
            "passed": True,
            "error": None,
            "warning": None,
            "inner_cliff_warning": None,
            "bbox": None,
            "edge_cliff_pct": {"left": 0.0, "right": 0.0, "top": 0.0, "bottom": 0.0},
            "canvas_border_hits": {"left": 0, "right": 0, "top": 0, "bottom": 0},
        }

    fx0, fx1 = int(xs_f.min()), int(xs_f.max()) + 1
    fy0, fy1 = int(ys_f.min()), int(ys_f.max()) + 1
    label = "气泡挂件" if pendant_type == "bubble" else "封面挂件"

    error_msg: Optional[str] = None
    warn_msg: Optional[str] = None
    inner_cliff_warning: Optional[str] = None

    # Layer 1: Outer canvas-border truncation (works for ALL layouts including three_sided/wings_wrap)
    b_l = alpha[:, 0] > 45
    b_r = alpha[:, w - 1] > 45
    b_t = alpha[0, :] > 45
    b_b = alpha[h - 1, :] > 45
    hits_l, hits_r = int(np.count_nonzero(b_l)), int(np.count_nonzero(b_r))
    hits_t, hits_b = int(np.count_nonzero(b_t)), int(np.count_nonzero(b_b))
    run_l, run_r = _max_contiguous_true_run(b_l), _max_contiguous_true_run(b_r)
    run_t, run_b = _max_contiguous_true_run(b_t), _max_contiguous_true_run(b_b)
    border_hits = {"left": hits_l, "right": hits_r, "top": hits_t, "bottom": hits_b}

    if pendant_type == "cover":
        left_active = int(np.count_nonzero((alpha[:, :96] > 45).any(axis=1)))
        right_active = int(np.count_nonzero((alpha[:, max(0, w - 96) :] > 45).any(axis=1)))
        top_active = int(np.count_nonzero((alpha[: min(342, h), :] > 45).any(axis=0)))
        bot_active = int(np.count_nonzero((alpha[max(0, h - 96) :, :] > 45).any(axis=0)))

        pct_l = round(hits_l / max(1, left_active) * 100.0, 1)
        pct_r = round(hits_r / max(1, right_active) * 100.0, 1)
        pct_t = round(hits_t / max(1, top_active) * 100.0, 1)
        pct_b = round(hits_b / max(1, bot_active) * 100.0, 1)

        border_err_sides = []
        border_warn_sides = []
        if hits_l >= 40 and (pct_l >= 20.0 or run_l >= 32):
            border_err_sides.append(f"左侧画布边缘(触边 {hits_l}px / {pct_l}%)")
        elif hits_l >= 16 and (pct_l >= 10.0 or run_l >= 18):
            border_warn_sides.append(f"左侧({hits_l}px)")
        if hits_r >= 40 and (pct_r >= 20.0 or run_r >= 32):
            border_err_sides.append(f"右侧画布边缘(触边 {hits_r}px / {pct_r}%)")
        elif hits_r >= 16 and (pct_r >= 10.0 or run_r >= 18):
            border_warn_sides.append(f"右侧({hits_r}px)")
        if hits_t >= 40 and (pct_t >= 25.0 or run_t >= 48):
            border_err_sides.append(f"顶部画布边缘(触边 {hits_t}px / {pct_t}%)")
        elif hits_t >= 20 and (pct_t >= 12.0 or run_t >= 24):
            border_warn_sides.append(f"顶部({hits_t}px)")
        if hits_b >= 40 and (pct_b >= 25.0 or run_b >= 48):
            border_err_sides.append(f"底部画布边缘(触边 {hits_b}px / {pct_b}%)")
        elif hits_b >= 20 and (pct_b >= 12.0 or run_b >= 24):
            border_warn_sides.append(f"底部({hits_b}px)")
    else:
        row_active = int(np.count_nonzero((alpha > 45).any(axis=1)))
        top_active = int(np.count_nonzero((alpha[: min(96, h), :] > 45).any(axis=0)))
        bot_active = int(np.count_nonzero((alpha[min(312, h) :, :] > 45).any(axis=0)))
        pct_l = round(hits_l / max(1, row_active) * 100.0, 1)
        pct_r = round(hits_r / max(1, row_active) * 100.0, 1)
        pct_t = round(hits_t / max(1, top_active) * 100.0, 1)
        pct_b = round(hits_b / max(1, bot_active) * 100.0, 1)

        border_err_sides = []
        border_warn_sides = []
        if hits_l >= 14 and (pct_l >= 25.0 or run_l >= 14):
            border_err_sides.append(f"左侧画布边缘(触边 {hits_l}px / {pct_l}%)")
        elif hits_l >= 8 and (pct_l >= 12.0 or run_l >= 8):
            border_warn_sides.append(f"左侧({hits_l}px)")
        if hits_r >= 14 and (pct_r >= 25.0 or run_r >= 14):
            border_err_sides.append(f"右侧画布边缘(触边 {hits_r}px / {pct_r}%)")
        elif hits_r >= 8 and (pct_r >= 12.0 or run_r >= 8):
            border_warn_sides.append(f"右侧({hits_r}px)")
        if hits_t >= 24 and (pct_t >= 30.0 or run_t >= 24):
            border_err_sides.append(f"顶部画布边缘(触边 {hits_t}px / {pct_t}%)")
        elif hits_t >= 12 and (pct_t >= 15.0 or run_t >= 14):
            border_warn_sides.append(f"顶部({hits_t}px)")
        if hits_b >= 24 and (pct_b >= 30.0 or run_b >= 24):
            border_err_sides.append(f"底部画布边缘(触边 {hits_b}px / {pct_b}%)")
        elif hits_b >= 12 and (pct_b >= 15.0 or run_b >= 14):
            border_warn_sides.append(f"底部({hits_b}px)")

    if border_err_sides:
        error_msg = (
            f"检测到{label}{'、'.join(border_err_sides)}发生图案硬裁切截断（紧贴画布外框被直接切平）！"
            f"请用 `prep-pendant --type {pendant_type} --outer-margin {COVER_PENDANT_OUTER_MARGIN_X if pendant_type == 'cover' else BUBBLE_PENDANT_OUTER_MARGIN_X}` "
            "保留外围安全边距并确保原图图案四边完整闭环。"
        )
    elif border_warn_sides:
        warn_msg = f"提醒：{label}{'、'.join(border_warn_sides)}贴近画布外框边缘，请确认外侧图案轮廓完整未被截断。"

    # Layer 2: BBox straight-cliff check (catches unremoved rects & pre-clipped AI inputs)
    l1 = r1 = t1 = b1 = 0.0
    rep_bbox = [fx0, fy0, fx1, fy1]

    if pendant_type == "bubble":
        top_limit = min(96, h)
        bot_start = min(312, h)
        bands: list[tuple[str, int, np.ndarray]] = []
        top_band_arr = alpha[:top_limit, :]
        bot_band_arr = alpha[bot_start:, :]
        has_top_band = int(np.count_nonzero(top_band_arr > 45)) > 30
        has_bottom_band = int(np.count_nonzero(bot_band_arr > 45)) > 30
        if has_top_band:
            bands.append(("top", 0, top_band_arr))
        if has_bottom_band:
            bands.append(("bottom", bot_start, bot_band_arr))
        if not bands:
            bands.append(("full", 0, alpha))

        is_dual_through = False
        if has_top_band and has_bottom_band:
            tys_top = np.where(top_band_arr > 45)[0]
            bys_bot = np.where(bot_band_arr > 45)[0]
            top_abs_y1 = int(tys_top.max()) + 1
            bot_abs_y0 = bot_start + int(bys_bot.min())
            top_reaches_seam = top_abs_y1 >= 90 or int(np.count_nonzero(alpha[min(90, top_limit):top_limit, :] > 10)) > 20
            bot_reaches_seam = bot_abs_y0 <= 318 or int(np.count_nonzero(alpha[bot_start:min(318, h), :] > 10)) > 20
            is_dual_through = top_reaches_seam and bot_reaches_seam

        for band_name, y_off, band in bands:
            bys, bxs = np.where(band > 45)
            if len(bxs) < 16:
                continue
            bx0, bx1 = int(bxs.min()), int(bxs.max()) + 1
            by0, by1 = int(bys.min()), int(bys.max()) + 1
            abs_y0 = y_off + by0
            abs_y1 = y_off + by1
            sub = band[by0:by1, bx0:bx1] > 45
            bl1 = round(float(np.mean(sub[:, 0])) * 100.0, 1)
            br1 = round(float(np.mean(sub[:, -1])) * 100.0, 1)
            bt1 = round(float(np.mean(sub[0, :])) * 100.0, 1)
            bg_stat = _measure_bottom_guillotine(band[by0 : min(band.shape[0], by1 + 1), bx0:bx1])
            bb1 = bg_stat["razor_pct"]
            l1, r1, t1, b1 = max(l1, bl1), max(r1, br1), max(t1, bt1), max(b1, bb1)
            rep_bbox = [bx0, abs_y0, bx1, abs_y1]

            has_bot_feather_seam = (
                band_name == "bottom"
                and abs_y0 <= 324
                and by0 >= 1
                and int(
                    np.count_nonzero(
                        (band[max(0, by0 - 3) : by0, bx0:bx1] > 4) & (band[max(0, by0 - 3) : by0, bx0:bx1] <= 45)
                    )
                )
                >= 8
            )
            has_top_feather_seam = (
                band_name == "top"
                and abs_y1 >= 60
                and by1 < band.shape[0]
                and int(
                    np.count_nonzero(
                        (band[by1 : min(band.shape[0], by1 + 3), bx0:bx1] > 4)
                        & (band[by1 : min(band.shape[0], by1 + 3), bx0:bx1] <= 45)
                    )
                )
                >= 8
            )

            if error_msg is None:
                bh = by1 - by0
                bw = bx1 - bx0
                aspect = bw / max(1.0, float(bh))
                is_bottom_seam = band_name == "bottom" and ((is_dual_through and abs_y0 <= 318) or has_bot_feather_seam)
                is_top_seam = band_name == "top" and ((is_dual_through and abs_y1 >= 90) or has_top_feather_seam)
                is_flat_strip = (
                    (not is_dual_through and bh < 26 and aspect >= 6.0)
                    if band_name == "bottom"
                    else (bh < 44 and aspect >= 4.2)
                )
                is_solid_rect = (
                    (bl1 >= 85.0 and br1 >= 85.0 and bg_stat["exact_pct"] >= 85.0)
                    if is_bottom_seam
                    else (bl1 >= 85.0 and br1 >= 85.0 and bt1 >= 85.0)
                )
                if is_flat_strip:
                    error_msg = (
                        f"检测到{label}过扁残缺（仅高 {bh}px、宽高比 {aspect:.1f}:1），"
                        "疑似从宽幅三面挂件顶缘硬截出的扁条！请改用 1:1/4:3 独立小图标原图跑 "
                        "`prep-pendant --type bubble --layout bubble_top` 或 `assemble-pendant --bubble-out ...`。"
                    )
                elif is_solid_rect:
                    error_msg = (
                        f"检测到{label}主体呈实心矩形色块（左 {bl1}% / 右 {br1}% / 顶 {bt1}% 均为直边），背景疑似未成功抠除透明！"
                        f"请用 `prep-pendant --type bubble --bg-mode white/black` 重新去背。"
                    )
                else:
                    bad_sides = []
                    if bl1 >= 55.0:
                        bad_sides.append(f"左侧({bl1}%)")
                    if br1 >= 55.0:
                        bad_sides.append(f"右侧({br1}%)")
                    if bt1 >= 65.0 and not is_bottom_seam:
                        bad_sides.append(f"顶部({bt1}%)")
                    if (
                        not is_top_seam
                        and bg_stat["exact_pct"] >= 72.0
                        and bg_stat["razor_pct"] >= 65.0
                        and (bg_stat["wide_gaps"] >= 1 or bg_stat["razor_run"] >= 56)
                    ):
                        bad_sides.append(f"底部水平齐切({bg_stat['razor_pct']}%)")
                    if bad_sides:
                        error_msg = (
                            f"检测到{label}{'、'.join(bad_sides)}边缘呈平直硬切断面，主体疑似被裁切残缺！"
                            "请勿手工盲裁原图！建议改用 1:1 独立气泡小图标原图跑 `prep-pendant --type bubble --layout bubble_top`，"
                            "或通过 `assemble-pendant --bubble-out` 自动生成。"
                        )
                    elif warn_msg is None and band_name == "top" and abs_y1 < 58:
                        warn_msg = (
                            f"提醒：{label}底缘位于 y={abs_y1}，悬空在聊天气泡顶边 y=60 上方，建议适当下移压住 y=72..94。"
                        )
                    elif warn_msg is None and band_name == "bottom" and abs_y0 > 326:
                        warn_msg = (
                            f"提醒：{label}底部元件顶缘位于 y={abs_y0}，悬空在聊天气泡底边 y=324 下方，建议适当上移压住 y=312..324。"
                        )
                    elif warn_msg is None and (
                        bl1 >= 38.0 or br1 >= 38.0 or (not is_bottom_seam and bt1 >= 48.0)
                    ):
                        warn_msg = (
                            f"提醒：{label}边缘直边占比偏高（左 {bl1}% / 右 {br1}% / 顶 {bt1}%），请放大检查主体是否完整无切耳/缺边。"
                        )
    else:
        top_scan = alpha[: min(342, h), :]
        tys, txs = np.where(top_scan > 45)
        top_bw = (int(txs.max()) + 1 - int(txs.min())) if len(txs) >= 16 else 0
        has_sides = (
            int(np.count_nonzero(alpha[min(342, h) : min(1650, h), : min(96, w)] > 45)) > 200
            or int(np.count_nonzero(alpha[min(342, h) : min(1650, h), max(0, w - 96) :] > 45)) > 200
        )

        if not has_sides and top_bw < 820 and len(txs) >= 16:
            tx0, tx1 = int(txs.min()), int(txs.max()) + 1
            ty0, ty1 = int(tys.min()), int(tys.max()) + 1
            sub = top_scan[ty0:ty1, tx0:tx1] > 45
            l1 = round(float(np.mean(sub[:, 0])) * 100.0, 1)
            r1 = round(float(np.mean(sub[:, -1])) * 100.0, 1)
            t1 = round(float(np.mean(sub[0, :])) * 100.0, 1)
            bg_stat = _measure_bottom_guillotine(top_scan[ty0 : min(top_scan.shape[0], ty1 + 1), tx0:tx1])
            b1 = bg_stat["razor_pct"]
            rep_bbox = [tx0, ty0, tx1, ty1]

            if error_msg is None:
                if l1 >= 85.0 and r1 >= 85.0 and t1 >= 85.0:
                    error_msg = (
                        f"检测到{label}主体呈实心矩形色块（左 {l1}% / 右 {r1}% / 顶 {t1}% 均为直边），背景疑似未成功抠除透明！"
                        "请用 `prep-pendant --type cover --bg-mode white/black` 重新去背。"
                    )
                else:
                    bad_sides = []
                    if l1 >= 55.0:
                        bad_sides.append(f"左侧({l1}%)")
                    if r1 >= 55.0:
                        bad_sides.append(f"右侧({r1}%)")
                    if t1 >= 65.0:
                        bad_sides.append(f"顶部({t1}%)")
                    is_bot_multi_cut = (
                        bg_stat["exact_pct"] >= 55.0
                        and bg_stat["razor_pct"] >= 45.0
                        and bg_stat["wide_gaps"] >= 2
                    )
                    is_bot_slab_cut = (
                        bg_stat["exact_pct"] >= 70.0
                        and bg_stat["razor_pct"] >= 60.0
                        and bg_stat["razor_run"] >= 120
                    )
                    if is_bot_multi_cut or is_bot_slab_cut:
                        bad_sides.append(f"底缘 y={ty0 + bg_stat['mode_y']} 水平齐切({bg_stat['razor_pct']}%)")
                    if bad_sides:
                        error_msg = (
                            f"检测到{label}{'、'.join(bad_sides)}呈平直硬切断面，主体疑似被裁切残缺！"
                            "严禁对挂件原图做手工 `im.crop()` 切主体；请换用四边留白完整、底部自然收口的原图重跑 `prep-pendant` 或 `assemble-pendant`。"
                        )
                    elif warn_msg is None and (l1 >= 38.0 or r1 >= 38.0 or t1 >= 48.0):
                        warn_msg = (
                            f"提醒：{label}边缘直边占比偏高（左 {l1}% / 右 {r1}% / 顶 {t1}%），请放大检查主体是否完整无切耳/缺边。"
                        )
        else:
            l_wall = alpha[:, fx0] > 45
            r_wall = alpha[:, fx1 - 1] > 45
            t_wall = alpha[fy0, :] > 45
            wl_hits, wr_hits, wt_hits = int(np.count_nonzero(l_wall)), int(np.count_nonzero(r_wall)), int(np.count_nonzero(t_wall))
            wl_run, wr_run, wt_run = _max_contiguous_true_run(l_wall), _max_contiguous_true_run(r_wall), _max_contiguous_true_run(t_wall)
            l_act = int(np.count_nonzero((alpha[:, :96] > 45).any(axis=1)))
            r_act = int(np.count_nonzero((alpha[:, max(0, w - 96) :] > 45).any(axis=1)))
            t_act = int(np.count_nonzero((alpha[: min(342, h), :] > 45).any(axis=0)))
            l1 = round(wl_hits / max(1, l_act) * 100.0, 1)
            r1 = round(wr_hits / max(1, r_act) * 100.0, 1)
            t1 = round(wt_hits / max(1, t_act) * 100.0, 1)

            # Check horizontal guillotine cut along the bottom of the top ornament band (x=120..w-120 excludes L-corner vertical arms)
            x_l = min(120, w // 4)
            x_r = max(x_l + 32, w - x_l)
            bg_stat = _measure_bottom_guillotine(top_scan[:, x_l:x_r])
            b1 = bg_stat["razor_pct"]

            if error_msg is None:
                if l1 >= 85.0 and r1 >= 85.0 and t1 >= 85.0:
                    error_msg = (
                        f"检测到{label}外框呈实心矩形块（左 {l1}% / 右 {r1}% / 顶 {t1}% 均为直边），背景疑似未成功抠除透明！"
                    )
                else:
                    bad_sides = []
                    if (wl_hits >= 60 and l1 >= 55.0) or (wl_run >= 120 and l1 >= 45.0):
                        bad_sides.append(f"左侧({l1}%)")
                    if (wr_hits >= 60 and r1 >= 55.0) or (wr_run >= 120 and r1 >= 45.0):
                        bad_sides.append(f"右侧({r1}%)")
                    if (wt_hits >= 70 and t1 >= 55.0) or (wt_run >= 140 and t1 >= 45.0):
                        bad_sides.append(f"顶部({t1}%)")
                    is_bot_multi_cut = (
                        bg_stat["exact_pct"] >= 55.0
                        and bg_stat["razor_pct"] >= 45.0
                        and bg_stat["wide_gaps"] >= 2
                    )
                    is_bot_slab_cut = (
                        bg_stat["exact_pct"] >= 70.0
                        and bg_stat["razor_pct"] >= 60.0
                        and bg_stat["razor_run"] >= 120
                    )
                    if is_bot_multi_cut or is_bot_slab_cut:
                        bad_sides.append(
                            f"顶冠底缘 y={bg_stat['mode_y']} 水平一刀切"
                            f"（{bg_stat['exact_pct']}% 列齐平截断，锐利断面 {bg_stat['razor_pct']}% / 连续 {bg_stat['razor_run']}px）"
                        )
                    if bad_sides:
                        error_msg = (
                            f"检测到{label}宽幅/三面外框在{'、'.join(bad_sides)}呈平直硬切断面，图案疑似已被提前截断或手工盲裁！"
                            "严禁对挂件原图做手工 `im.crop()` 切主体；请换用四边留白 ≥8%、轮廓完整闭环的原图重跑 `prep-pendant` 或 `assemble-pendant`。"
                        )
                    elif warn_msg is None and (
                        (wl_hits >= 45 and l1 >= 48.0)
                        or (wr_hits >= 45 and r1 >= 48.0)
                        or (wt_hits >= 55 and t1 >= 48.0)
                    ):
                        warn_msg = (
                            f"提醒：{label}外框边缘直边占比较高（左 {l1}% / 右 {r1}% / 顶 {t1}%），请确认两侧云纹/羽翼轮廓完整未被切平。"
                        )
                    elif warn_msg is None and bg_stat["exact_pct"] >= 68.0 and bg_stat["razor_pct"] >= 42.0:
                        warn_msg = (
                            f"提醒：{label}顶冠底缘 y={bg_stat['mode_y']} 较平直（{bg_stat['exact_pct']}% 列齐平），"
                            "请对照独立挂件 PNG 确认是自然底座而非手工裁切断面。"
                        )

        # Layer 3: Inner forbidden-rect vertical knife-cut warning on side wings (y=342..1650)
        if has_sides and w >= 960 and h >= 1650:
            l_in_mask = alpha[342:1650, 95] > 180
            r_in_mask = alpha[342:1650, 957] > 180
            l_in_hits = int(np.count_nonzero(l_in_mask))
            r_in_hits = int(np.count_nonzero(r_in_mask))
            l_in_run = _max_contiguous_true_run(l_in_mask)
            r_in_run = _max_contiguous_true_run(r_in_mask)
            l_in_act = int(np.count_nonzero((alpha[342:1650, :96] > 45).any(axis=1)))
            r_in_act = int(np.count_nonzero((alpha[342:1650, 957:] > 45).any(axis=1)))
            l_in_bad = l_in_hits >= 50 and l_in_run >= 40 and (l_in_hits / max(1, l_in_act) >= 0.35)
            r_in_bad = r_in_hits >= 50 and r_in_run >= 40 and (r_in_hits / max(1, r_in_act) >= 0.35)
            if l_in_bad or r_in_bad:
                inner_cliff_warning = (
                    "检测到封面挂件左右内侧紧贴禁区边线 (x=96 / x=957) 存在较高硬截断面，"
                    "建议重新运行 `prep-pendant --layout three_sided --feather-side 18` 让侧翼向卡片内柔和羽化过渡。"
                )

    return {
        "passed": error_msg is None,
        "error": error_msg,
        "warning": warn_msg,
        "inner_cliff_warning": inner_cliff_warning,
        "bbox": rep_bbox,
        "edge_cliff_pct": {"left": l1, "right": r1, "top": t1, "bottom": b1},
        "canvas_border_hits": border_hits,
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


def _detect_raw_input_edge_clipping(cut: Image.Image) -> Optional[str]:
    """Detect if an input foreground cutout hits its own source borders (left/right/top/bottom) with hard cuts."""
    alpha = np.asarray(cut.convert("RGBA"), dtype=np.uint8)[:, :, 3]
    h, w = alpha.shape
    if h < 16 or w < 16:
        return None
    row_act = max(1, int(np.count_nonzero((alpha > 45).any(axis=1))))
    col_act = max(1, int(np.count_nonzero((alpha > 45).any(axis=0))))
    l_pct = round(float(np.count_nonzero(alpha[:, 0] > 45)) / row_act * 100.0, 1)
    r_pct = round(float(np.count_nonzero(alpha[:, w - 1] > 45)) / row_act * 100.0, 1)
    t_pct = round(float(np.count_nonzero(alpha[0, :] > 45)) / col_act * 100.0, 1)
    b_pct = round(float(np.count_nonzero(alpha[h - 1, :] > 45)) / col_act * 100.0, 1)
    hit_sides = []
    if l_pct >= 35.0:
        hit_sides.append(f"左侧({l_pct}%)")
    if r_pct >= 35.0:
        hit_sides.append(f"右侧({r_pct}%)")
    if t_pct >= 45.0:
        hit_sides.append(f"顶部({t_pct}%)")
    if b_pct >= 35.0:
        hit_sides.append(f"底部({b_pct}%)")
    if hit_sides:
        return (
            f"原图前景在{'、'.join(hit_sides)}已贴近自身画布边缘被裁断！"
            "严禁对挂件原图做手工 `im.crop()` 切主体（若需去右下角水印请仅局部抹除水印块），请换用四周留白完整未裁切的原图。"
        )
    return None


def _detect_hollow_frame_bounds(cropped: Image.Image) -> Optional[dict]:
    """
    Detect whether a transparent cutout is a hollow 3-sided/4-sided frame (side columns + empty center).
    Returns inner/outer boundary landmarks or None if the input is a solid/compact subject.
    """
    alpha = np.asarray(cropped.convert("RGBA"), dtype=np.uint8)[:, :, 3]
    h, w = alpha.shape
    if h < 64 or w < 64:
        return None

    y0, y1 = int(h * 0.35), int(h * 0.92)
    mid_band = alpha[y0:y1, :] > 45
    left_half = mid_band[:, : w // 2]
    right_half = mid_band[:, w // 2 :]
    if int(np.count_nonzero(left_half)) < 150 or int(np.count_nonzero(right_half)) < 150:
        return None

    left_cols = np.where(left_half.any(axis=0))[0]
    right_cols = np.where(right_half.any(axis=0))[0]
    if len(left_cols) == 0 or len(right_cols) == 0:
        return None

    s_lx = int(left_cols.max()) + 1
    s_rx = (w // 2) + int(right_cols.min())
    if s_rx - s_lx < int(w * 0.38):
        return None

    inner = alpha[int(h * 0.42) : int(h * 0.88), s_lx + 4 : s_rx - 4] > 45
    if inner.size == 0 or float(np.mean(inner)) >= 0.05:
        return None

    top_inner = alpha[: int(h * 0.55), s_lx + 2 : s_rx - 2] > 45
    top_ys = np.where(top_inner.any(axis=1))[0]
    s_ty = (int(top_ys.max()) + 1) if len(top_ys) > 0 else int(h * 0.20)
    s_ty = max(4, min(int(h * 0.50), s_ty))

    bot_inner = alpha[int(h * 0.82) :, s_lx + 2 : s_rx - 2] > 45
    if int(np.count_nonzero(bot_inner)) > 120:
        bot_ys = np.where(bot_inner.any(axis=1))[0]
        s_by = int(h * 0.82) + int(bot_ys.min())
    else:
        s_by = h

    mid_span_x0 = s_lx + max(2, int(round((s_rx - s_lx) * 0.18)))
    mid_span_x1 = s_rx - max(2, int(round((s_rx - s_lx) * 0.18)))
    if mid_span_x1 > mid_span_x0 + 8:
        top_mid_band = alpha[:s_ty, mid_span_x0:mid_span_x1] > 45
        mid_ys = np.where(top_mid_band.any(axis=1))[0]
        s_top_mid_top = int(mid_ys.min()) if len(mid_ys) > 0 else 0
        s_top_mid_bot = (int(mid_ys.max()) + 1) if len(mid_ys) > 0 else s_ty
    else:
        s_top_mid_top = 0
        s_top_mid_bot = s_ty

    return {
        "s_lx": s_lx,
        "s_rx": s_rx,
        "s_ty": s_ty,
        "s_by": s_by,
        "s_top_mid_top": s_top_mid_top,
        "s_top_mid_bot": s_top_mid_bot,
        "w": w,
        "h": h,
    }


def _fit_hollow_frame_to_editable_zones(
    cropped: Image.Image,
    bounds: dict,
    mx: int = 8,
    mt: int = 8,
    mb: int = 10,
    scale: float = 1.0,
) -> tuple[Optional[Image.Image], Optional[dict]]:
    """
    Strictly aspect-preserving fitter for a thin-border hollow 3-sided/4-sided frame into WeChat's
    1053x1746 editable perimeter. Rejects (returns error dict instead of squishing) any monolithic
    frame whose side borders exceed 1.15x compression or whose top-middle arch floats above y=114.
    """
    W, H = COVER_PENDANT_SIZE
    sw, sh = bounds["w"], bounds["h"]
    s_lx, s_rx, s_ty, s_by = bounds["s_lx"], bounds["s_rx"], bounds["s_ty"], bounds["s_by"]
    s_top_mid_top = bounds.get("s_top_mid_top", 0)
    s_top_mid_bot = bounds.get("s_top_mid_bot", s_ty)

    dst_x0 = max(4, min(40, mx))
    dst_x1 = W - dst_x0
    dst_lx = COVER_PENDANT_FORBIDDEN_RECT.x - 2   # 94px
    dst_rx = COVER_PENDANT_FORBIDDEN_RECT.right + 2  # 959px
    dst_y0 = max(4, min(40, mt))
    dst_ty = COVER_PENDANT_FORBIDDEN_RECT.y - 2   # 340px

    dst_side_w = max(1, dst_lx - dst_x0)
    dst_w = max(1, dst_x1 - dst_x0)
    s_uniform = dst_w / max(1.0, float(sw))
    w_left_u = float(s_lx) * s_uniform
    w_right_u = float(sw - s_rx) * s_uniform
    w_side_u = max(w_left_u, w_right_u)
    side_compression = w_side_u / float(dst_side_w)

    side_l_pct = round(float(s_lx) / max(1.0, float(sw)) * 100.0, 1)
    side_r_pct = round(float(sw - s_rx) / max(1.0, float(sw)) * 100.0, 1)

    if side_compression > COVER_PENDANT_MAX_ASPECT_DISTORTION:
        return None, {
            "code": "HOLLOW_FRAME_SIDE_TOO_WIDE",
            "side_left_pct": side_l_pct,
            "side_right_pct": side_r_pct,
            "uniform_side_px": round(w_side_u, 1),
            "legal_side_px": dst_side_w,
            "required_compression": round(side_compression, 2),
            "max_allowed_compression": COVER_PENDANT_MAX_ASPECT_DISTORTION,
            "message": (
                f"原图两侧边框过宽（左 {side_l_pct}% / 右 {side_r_pct}%，等比缩放后单侧宽 {w_side_u:.0f}px，"
                f"超过微信 96px 侧边可编辑区允许的 {dst_side_w}px，需 {side_compression:.2f}x 非等比压扁 > 上限 {COVER_PENDANT_MAX_ASPECT_DISTORTION}x）！"
                "强行压扁会严重变形且破坏顶角衔接。请二选一：\n"
                "1) 【推荐】拆分为「顶冠 + 转角 + 侧边独立小元件」，运行 `hb.py assemble-pendant --top ... --corner ... --side ... --bubble-out ...` 1:1 零畸变拼装；\n"
                "2) 重绘 9:16 细边镂空整框（单侧边宽 ≤8.5%，顶部云带厚实下延至能稳稳压住 y=114 顶边）。"
            ),
        }

    sx_l = dst_side_w / max(1.0, float(s_lx))
    sx_r = dst_side_w / max(1.0, float(sw - s_rx))
    sx_side = min(sx_l, sx_r, s_uniform * 1.10)
    sy = min(s_uniform * 1.10, max(s_uniform / 1.12, sx_side * 1.05))
    has_bottom = s_by < sh - 8
    dst_by = COVER_PENDANT_FORBIDDEN_RECT.bottom + 2  # 1652px

    # Seat the top-middle band across card top edge y=114 (aiming bottom >= 134, while keeping s_ty <= dst_ty)
    max_y0_for_ty = max(dst_y0, int(round(dst_ty - s_ty * sy)))
    target_y0_for_seat = int(round(136.0 - float(s_top_mid_bot) * sy))
    placed_y0 = max(dst_y0, min(max_y0_for_ty, target_y0_for_seat))
    seated_mid_bot_y = placed_y0 + float(s_top_mid_bot) * sy
    if seated_mid_bot_y < 118.0:
        return None, {
            "code": "HOLLOW_FRAME_TOP_FLOATING",
            "seated_mid_bot_y": round(seated_mid_bot_y, 1),
            "top_mid_thickness_px": round((s_top_mid_bot - s_top_mid_top) * sy, 1),
            "message": (
                f"原图顶部中段云带/边框偏高偏薄，等比对位后底缘最高只能落到 y={seated_mid_bot_y:.0f}，"
                "无法稳稳压住主卡顶边 y=114（会在卡片上方露出黑色悬空缝隙）！请改用 `hb.py assemble-pendant` 模块化 1:1 拼装，"
                "或重绘顶部下缘更厚实饱满的原图。"
            ),
        }

    ys = np.arange(H, dtype=np.float32)
    map_y_1d = np.full(H, -1.0, dtype=np.float32)

    if has_bottom:
        dst_bot = min(H - mb, int(round(placed_y0 + sh * sy)))
        top_end_y = min(dst_ty, placed_y0 + float(s_ty) * sy)
        bot_start_y = max(dst_by, dst_bot - float(sh - 1 - s_by) * sy)
        top_mask = (ys >= placed_y0) & (ys <= top_end_y)
        mid_mask = (ys > top_end_y) & (ys <= bot_start_y)
        bot_mask = (ys > bot_start_y) & (ys <= dst_bot)
        map_y_1d[top_mask] = (ys[top_mask] - placed_y0) / max(1.0, float(top_end_y - placed_y0)) * float(s_ty)
        map_y_1d[mid_mask] = float(s_ty) + (ys[mid_mask] - top_end_y) / max(1.0, float(bot_start_y - top_end_y)) * float(s_by - s_ty)
        map_y_1d[bot_mask] = float(s_by) + (ys[bot_mask] - bot_start_y) / max(1.0, float(dst_bot - bot_start_y)) * float(sh - 1 - s_by)
    else:
        top_end_y = min(dst_ty, placed_y0 + float(s_ty) * sy)
        dst_bot = min(H - mb, int(round(top_end_y + float(sh - s_ty) * sy * scale)))
        top_mask = (ys >= placed_y0) & (ys <= top_end_y)
        side_mask = (ys > top_end_y) & (ys <= dst_bot)
        map_y_1d[top_mask] = (ys[top_mask] - placed_y0) / max(1.0, float(top_end_y - placed_y0)) * float(s_ty)
        map_y_1d[side_mask] = float(s_ty) + (ys[side_mask] - top_end_y) / max(1.0, float(dst_bot - top_end_y)) * float(sh - 1 - s_ty)

    xs = np.arange(W, dtype=np.float32)
    u_uniform = np.full(W, -1.0, dtype=np.float32)
    in_x = (xs >= dst_x0) & (xs <= dst_x1)
    u_uniform[in_x] = (xs[in_x] - dst_x0) / max(1.0, float(dst_x1 - dst_x0)) * float(sw - 1)

    u_side = np.full(W, -1.0, dtype=np.float32)
    l_m = (xs >= dst_x0) & (xs <= dst_lx)
    c_m = (xs > dst_lx) & (xs < dst_rx)
    r_m = (xs >= dst_rx) & (xs <= dst_x1)
    u_side[l_m] = (xs[l_m] - dst_x0) / max(1.0, float(dst_lx - dst_x0)) * float(s_lx)
    u_side[c_m] = float(s_lx) + (xs[c_m] - dst_lx) / max(1.0, float(dst_rx - dst_lx)) * float(s_rx - s_lx)
    u_side[r_m] = float(s_rx) + (xs[r_m] - dst_rx) / max(1.0, float(dst_x1 - dst_rx)) * float(sw - 1 - s_rx)

    blend_start = max(float(placed_y0) + 40.0, 120.0)
    t_blend = np.clip((ys - blend_start) / max(1.0, float(dst_ty - blend_start)), 0.0, 1.0)
    blend = (t_blend * t_blend * (3.0 - 2.0 * t_blend))[:, None]

    map_x = np.where(u_uniform[None, :] >= 0.0, u_uniform[None, :] * (1.0 - blend) + u_side[None, :] * blend, -1.0)
    map_y = np.broadcast_to(map_y_1d[:, None], (H, W))

    src_arr = np.asarray(cropped.convert("RGBA"), dtype=np.float32)
    valid = (map_x >= 0.0) & (map_x <= sw - 1.001) & (map_y >= 0.0) & (map_y <= sh - 1.001)
    mx_c = np.clip(map_x, 0.0, sw - 1.001)
    my_c = np.clip(map_y, 0.0, sh - 1.001)

    x0_i = np.floor(mx_c).astype(np.int32)
    y0_i = np.floor(my_c).astype(np.int32)
    x1_i = np.minimum(x0_i + 1, sw - 1)
    y1_i = np.minimum(y0_i + 1, sh - 1)

    wx = (mx_c - x0_i)[:, :, None]
    wy = (my_c - y0_i)[:, :, None]

    c00 = src_arr[y0_i, x0_i]
    c10 = src_arr[y0_i, x1_i]
    c01 = src_arr[y1_i, x0_i]
    c11 = src_arr[y1_i, x1_i]

    sampled = c00 * (1.0 - wx) * (1.0 - wy) + c10 * wx * (1.0 - wy) + c01 * (1.0 - wx) * wy + c11 * wx * wy
    sampled *= valid[:, :, None]
    return Image.fromarray(np.clip(sampled + 0.5, 0, 255).astype(np.uint8)), None


def _feather_bubble_inner_seams(canvas: Image.Image, top_px: int = 12, bottom_px: int = 6) -> Image.Image:
    """Smoothly fade bubble-through inner seams inside bubble body while keeping outer breakout crisp."""
    arr = np.array(canvas.convert("RGBA"), dtype=np.float32)
    top_bound = BUBBLE_PENDANT_FORBIDDEN_RECT.y
    bot_bound = BUBBLE_PENDANT_FORBIDDEN_RECT.bottom
    if top_px > 0:
        tp = min(int(top_px), 24)
        if tp > 1:
            t = np.linspace(0.0, 1.0, tp, dtype=np.float32)[:, None]
            ramp_top = 0.5 * (1.0 + np.cos(np.pi * t))
            arr[top_bound - tp : top_bound, :, 3] *= ramp_top
    if bottom_px > 0:
        bp = min(int(bottom_px), 10)
        if bp > 1:
            t = np.linspace(0.0, 1.0, bp, dtype=np.float32)[:, None]
            ramp_bot = 0.5 * (1.0 - np.cos(np.pi * t))
            arr[bot_bound : bot_bound + bp, :, 3] *= ramp_bot
    arr[top_bound:bot_bound, :, :] = 0.0
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))


def _resolve_bubble_top_source(
    cut: Image.Image,
    cropped: Image.Image,
    pendant_type: str,
    out_path: Path | str,
    cutout_mode: str,
    eff_layout: str,
) -> tuple[Optional[Image.Image], Optional[dict]]:
    """Extract and validate a compact top ornament source for bubble_top / bubble_wrap."""
    src_b = None
    if cut.size == COVER_PENDANT_SIZE:
        cut_alpha = np.asarray(cut, dtype=np.uint8)[:, :, 3]
        has_side_cols = (
            int(np.count_nonzero(cut_alpha[600:1450, :96] > 45)) > 300
            or int(np.count_nonzero(cut_alpha[600:1450, 957:] > 45)) > 300
        )
        if has_side_cols:
            return None, {
                "passed": False,
                "type": pendant_type,
                "out_path": str(out_path),
                "cutout_mode": cutout_mode,
                "layout": eff_layout,
                "geometry_error": {
                    "code": "BUBBLE_FROM_WIDE_FRAME",
                    "message": (
                        "检测到输入是带左右侧边的宽幅三面封面挂件！硬切顶缘只会导致气泡挂件变成一条极扁残片。"
                        "请改用独立的 1:1 / 4:3 小图标原图运行 `prep-pendant --type bubble --layout bubble_top`，"
                        "或通过 `assemble-pendant --bubble-out ...` 传入独立角饰/徽章元素生成。"
                    ),
                },
            }
        if (
            int(np.count_nonzero(cut_alpha[342:1650, 96:957] > 45)) == 0
            and int(np.count_nonzero(cut_alpha[:342, :] > 45)) > 200
        ):
            mid_ys = np.where(cut_alpha[:342, 200:853] > 45)[0]
            crown_bottom = min(342, int(mid_ys.max()) + 10) if len(mid_ys) > 0 else 342
            src_b = cut.crop((0, 0, COVER_PENDANT_SIZE[0], crown_bottom))
    if src_b is None:
        if cropped.height > cropped.width * 1.65:
            src_b = cropped.crop((0, 0, cropped.width, int(cropped.height * 0.42)))
        else:
            src_b = cropped
    bb2 = src_b.getbbox()
    if bb2:
        src_b = src_b.crop(bb2)
    src_aspect = src_b.width / max(1.0, float(src_b.height))
    if src_aspect > 3.6:
        return None, {
            "passed": False,
            "type": pendant_type,
            "out_path": str(out_path),
            "cutout_mode": cutout_mode,
            "layout": eff_layout,
            "geometry_error": {
                "code": "BUBBLE_INPUT_TOO_FLAT",
                "aspect": round(src_aspect, 2),
                "message": (
                    f"气泡挂件输入前景宽高比过扁（{src_aspect:.1f}:1），等比缩入气泡顶区后高度不足 44px 会显得残缺！"
                    "请换用 1:1 / 4:3 完整独立小图标或角饰元件重跑。"
                ),
            },
        }
    return src_b, None


def bubble_visibility(layer: Image.Image, base: Image.Image, search: int = 0) -> dict:
    """Measure visible contour inside the actual scrim, separately for both edges."""
    from .ui_procedural import BUBBLE_PENDANT_POS
    ox, oy = BUBBLE_PENDANT_POS
    bg = np.asarray(base.convert("RGB"), dtype=np.float32)
    pixels = np.asarray(layer.convert("RGBA"), dtype=np.float32)
    alpha = layer.getchannel("A")
    contour = (pixels[:, :, 3] >= 128) & (np.asarray(alpha.filter(ImageFilter.MinFilter(5))) < 128)
    samples = []
    for start, stop in ((60, 96), (312, 324)):
        y, x = np.nonzero(contour[start:stop])
        if len(x):
            y += start
            samples.append((x, y, pixels[y, x, :3], pixels[y, x, 3] / 255))
    # Prefer the rightmost clearly readable site. A pair moves as a unit.
    best = -1
    shift = 0
    for left in range(0, search + 1, 4):
        scores = []
        for x, y, rgb, opacity in samples:
            delta = np.abs(rgb - bg[y + oy, x + ox - left]).max(axis=1) * opacity
            scores.append(float(np.mean(delta >= 45)))
        score = min(scores, default=0)
        if score > best:
            best, shift = score, left
        if score >= 0.80:
            break
    return {"passed": best >= 0.55, "visible_fraction": round(best, 3), "shift_left": shift,
            "error": None if best >= 0.55 else "挂件轮廓与气泡底色过近，请只调整挂件边缘明暗或局部配色后重试"}


def _place_bubble_top_ornament(
    canvas: Image.Image,
    src_b: Image.Image,
    mx: int,
    mt: int,
    scale: float,
    dx: int,
    dy: int,
) -> int:
    """Fit and composite a single ornament straddling the bubble top edge y=60, returning its center X."""
    max_bw = min(BUBBLE_PENDANT_SIZE[0] - 2 * mx, int(round(240.0 * scale)))
    bubble_top = BUBBLE_BODY_IN_CANVAS.y
    max_bh = min(bubble_top + 32 - mt, int(round(88.0 * scale)))
    sc = min(max_bw / max(1.0, float(src_b.width)), max_bh / max(1.0, float(src_b.height)))
    nw, nh = max(2, int(round(src_b.width * sc))), max(2, int(round(src_b.height * sc)))
    res_b = src_b.resize((nw, nh), Image.Resampling.LANCZOS)
    # Keep the body seated without cropping the tail against the forbidden zone.
    while nh > 20 and nh - _seat_depth(res_b) > 26:
        nh -= 2
        nw = max(2, round(src_b.width * nh / src_b.height))
        res_b = src_b.resize((nw, nh), Image.Resampling.LANCZOS)
    ideal_x = BUBBLE_PENDANT_SIZE[0] - mx - nw + dx
    clamped_x = max(mx, min(BUBBLE_PENDANT_SIZE[0] - nw - mx, ideal_x))
    ideal_y = bubble_top - round(nh * 0.60)
    min_protrude = min(14, max(1, nh - 6))
    latest_y = max(mt, min(bubble_top - min_protrude, bubble_top + 32 - nh))
    earliest_y = max(mt, min(latest_y, bubble_top + 6 - _seat_depth(res_b)))
    clamped_y = max(earliest_y, min(latest_y, ideal_y + dy))
    _safe_alpha_composite(canvas, res_b, clamped_x, clamped_y)
    return clamped_x + nw // 2


def _place_bubble_through_subject(
    canvas: Image.Image,
    cropped: Image.Image,
    mx: int,
    mt: int,
    mb: int,
    scale: float,
    dx: int,
    dy: int,
    bubble_seam_feather: int,
    pendant_type: str,
    out_path: Path | str,
    cutout_mode: str,
    eff_layout: str,
) -> tuple[Image.Image, Optional[dict]]:
    """Place a complete subject spanning top (y=0..96) & bottom (y=312..384) with inner-seam feathering."""
    avail_w = BUBBLE_PENDANT_SIZE[0] - 2 * mx
    avail_h = BUBBLE_PENDANT_SIZE[1] - mt - mb
    target_w = min(avail_w, max(2, int(round(min(float(avail_w), 380.0 * scale)))))
    target_h = min(avail_h, max(2, int(round(avail_h * scale))))
    sc = min(target_w / max(1.0, float(cropped.width)), target_h / max(1.0, float(cropped.height)))
    nw, nh = max(2, int(round(cropped.width * sc))), max(2, int(round(cropped.height * sc)))
    if nh < 304:
        return canvas, {
            "passed": False,
            "type": pendant_type,
            "out_path": str(out_path),
            "cutout_mode": cutout_mode,
            "layout": eff_layout,
            "geometry_error": {
                "code": "BUBBLE_THROUGH_TOO_WIDE",
                "placed_height": nh,
                "message": (
                    f"上下贯通模式需要主体在等比放入 480×384 气泡挂件后高度 ≥304px（当前仅 {nh}px），"
                    "当前原图过宽无法同时探出气泡顶边(y<46)和底边(y>338)！请换用 1:1 / 4:5 完整立式主体，"
                    "或改用 `--layout bubble_wrap --bottom ...` / `--layout bubble_top`。"
                ),
            },
        }
    res_b = _resize_layer(cropped, (nw, nh))
    ideal_x = 278 - nw // 2 + dx
    clamped_x = max(mx, min(BUBBLE_PENDANT_SIZE[0] - nw - mx, ideal_x))
    bubble_mid_y = BUBBLE_BODY_IN_CANVAS.y + BUBBLE_BODY_IN_CANVAS.height // 2
    ideal_y = bubble_mid_y - nh // 2 + dy
    min_y_for_bot = max(mt, (BUBBLE_BODY_IN_CANVAS.bottom + 14) - nh)
    max_y_for_top = min(BUBBLE_PENDANT_SIZE[1] - mb - nh, BUBBLE_BODY_IN_CANVAS.y - 14)
    if min_y_for_bot <= max_y_for_top:
        clamped_y = max(min_y_for_bot, min(max_y_for_top, ideal_y))
    else:
        clamped_y = max(mt, min(BUBBLE_PENDANT_SIZE[1] - mb - nh, ideal_y))
    _safe_alpha_composite(canvas, res_b, clamped_x, clamped_y)

    top_f = 12 if bubble_seam_feather < 0 else max(0, int(bubble_seam_feather))
    bot_f = 6 if bubble_seam_feather < 0 else min(10, max(0, int(bubble_seam_feather) // 2))
    canvas = _feather_bubble_inner_seams(canvas, top_px=top_f, bottom_px=bot_f)

    alpha = np.asarray(canvas, dtype=np.uint8)[:, :, 3]
    top_vis = int(np.count_nonzero(alpha[: BUBBLE_BODY_IN_CANVAS.y, :] > 45))
    bot_vis = int(np.count_nonzero(alpha[BUBBLE_BODY_IN_CANVAS.bottom :, :] > 45))
    if top_vis <= 30 or bot_vis <= 30:
        missing = "顶部破框区(y<60)" if top_vis <= 30 else "底部破框区(y>=324)"
        return canvas, {
            "passed": False,
            "type": pendant_type,
            "out_path": str(out_path),
            "cutout_mode": cutout_mode,
            "layout": eff_layout,
            "geometry_error": {
                "code": "BUBBLE_THROUGH_MISSING_BAND",
                "top_outside_pixels": top_vis,
                "bottom_outside_pixels": bot_vis,
                "message": (
                    f"上下贯通模式未能在{missing}形成足够破框像素（顶 {top_vis}px / 底 {bot_vis}px，须均 >30px），"
                    "请检查主体上下轮廓是否过窄，或调大 `--scale` / 改用 `--layout bubble_wrap --bottom ...`。"
                ),
            },
        }
    return canvas, None


def _is_bubble_canvas_aspect(img: Image.Image) -> bool:
    """Check whether an image matches the 480x384 (5:4 = 1.25) bubble pendant canvas ratio."""
    ratio = img.width / max(1.0, float(img.height))
    return 0.90 <= (ratio / 1.25) <= 1.12


def _place_bubble_linked_subject(
    canvas: Image.Image,
    cut: Image.Image,
    cropped: Image.Image,
    mx: int,
    mt: int,
    mb: int,
    dx: int,
    dy: int,
    bubble_seam_feather: int,
    pendant_type: str,
    out_path: Path | str,
    cutout_mode: str,
    eff_layout: str,
    bottom_cut: Optional[Image.Image] = None,
) -> tuple[Image.Image, Optional[dict]]:
    """
    Coordinate-preserving compositor for `bubble_linked` (aligned 1:1 with main cover in 750x384 bubble space):
    - Keeps exact canvas X/Y positions when input is 480x384 (or any 5:4 HD canvas from bubble-link-guide),
      never recentering or shifting to x=278!
    - Clears forbidden middle band y=96..312 (Alpha=0) with smooth inner-seam feathering (12px top / 6px bottom).
    """
    pw, ph = BUBBLE_PENDANT_SIZE
    fy0, fy1 = BUBBLE_PENDANT_FORBIDDEN_RECT.y, BUBBLE_PENDANT_FORBIDDEN_RECT.bottom  # 96, 312
    top_f = 12 if bubble_seam_feather < 0 else max(0, int(bubble_seam_feather))
    bot_f = 6 if bubble_seam_feather < 0 else min(10, max(0, int(bubble_seam_feather) // 2))

    if bottom_cut is not None:
        if _is_bubble_canvas_aspect(cut):
            top_aligned = cut.resize(BUBBLE_PENDANT_SIZE, Image.Resampling.LANCZOS)
            t_arr = np.array(top_aligned, dtype=np.uint8)
            t_arr[fy0:, :, :] = 0
            _safe_alpha_composite(canvas, Image.fromarray(t_arr), dx, dy)
            t_alpha = t_arr[:, :, 3] > 45
            xs = np.where(t_alpha)[1]
            top_cx = int(round((xs.min() + xs.max()) / 2.0)) if len(xs) else pw // 2
        else:
            top_cx = _place_bubble_top_ornament(canvas, cropped, mx, mt, 1.0, dx, dy)

        if _is_bubble_canvas_aspect(bottom_cut):
            bot_aligned = bottom_cut.resize(BUBBLE_PENDANT_SIZE, Image.Resampling.LANCZOS)
            b_arr = np.array(bot_aligned, dtype=np.uint8)
            b_arr[:fy1, :, :] = 0
            _safe_alpha_composite(canvas, Image.fromarray(b_arr), dx, dy)
        else:
            bbb = bottom_cut.getbbox()
            if not bbb:
                return canvas, {
                    "passed": False,
                    "type": pendant_type,
                    "out_path": str(out_path),
                    "cutout_mode": cutout_mode,
                    "layout": eff_layout,
                    "geometry_error": {"code": "BUBBLE_BOTTOM_EMPTY", "message": "气泡底部元件原图没有可见像素！"},
                }
            bot_crop = bottom_cut.crop(bbb)
            max_bw = min(pw - 2 * mx, 320)
            max_bh = ph - fy1 - mb
            bsc = min(max_bw / max(1.0, float(bot_crop.width)), max_bh / max(1.0, float(bot_crop.height)))
            b_nw, b_nh = max(2, int(round(bot_crop.width * bsc))), max(2, int(round(bot_crop.height * bsc)))
            res_bot = _resize_layer(bot_crop, (b_nw, b_nh))
            bubble_bottom = BUBBLE_BODY_IN_CANVAS.bottom
            clamped_bx = max(mx, min(pw - b_nw - mx, top_cx - b_nw // 2 + dx))
            clamped_by = max(fy1, min(ph - mb - b_nh, bubble_bottom - round(b_nh * 0.25) + dy))
            _safe_alpha_composite(canvas, res_bot, clamped_bx, clamped_by)
    elif _is_bubble_canvas_aspect(cut):
        aligned = cut.resize(BUBBLE_PENDANT_SIZE, Image.Resampling.LANCZOS)
        _safe_alpha_composite(canvas, aligned, dx, dy)
    else:
        avail_w = pw - 2 * mx
        avail_h = ph - mt - mb
        sc = min(avail_w / max(1.0, float(cropped.width)), avail_h / max(1.0, float(cropped.height)))
        nw, nh = max(2, int(round(cropped.width * sc))), max(2, int(round(cropped.height * sc)))
        res_b = _resize_layer(cropped, (nw, nh))
        cx = (pw - nw) // 2 + dx
        cy = (ph - nh) // 2 + dy
        _safe_alpha_composite(canvas, res_b, cx, cy)

    canvas = _feather_bubble_inner_seams(canvas, top_px=top_f, bottom_px=bot_f)

    alpha = np.asarray(canvas, dtype=np.uint8)[:, :, 3]
    top_vis = int(np.count_nonzero(alpha[: BUBBLE_BODY_IN_CANVAS.y, :] > 45))
    bot_vis = int(np.count_nonzero(alpha[BUBBLE_BODY_IN_CANVAS.bottom :, :] > 45))
    if top_vis <= 25 and bot_vis <= 25:
        return canvas, {
            "passed": False,
            "type": pendant_type,
            "out_path": str(out_path),
            "cutout_mode": cutout_mode,
            "layout": eff_layout,
            "geometry_error": {
                "code": "BUBBLE_LINKED_EMPTY_BREAKOUT",
                "top_outside_pixels": top_vis,
                "bottom_outside_pixels": bot_vis,
                "message": (
                    f"bubble_linked 未在气泡顶边(y<60, {top_vis}px)或底边(y>=324, {bot_vis}px)形成有效破框像素，"
                    "请基于 `hb.py bubble-link-guide` 生成的 480×384 底版向顶/底区域延展破框元素。"
                ),
            },
        }
    return canvas, None


def build_bubble_link_guide(
    cover_path: Path | str,
    out_dir: Path | str,
    prefix: str = "bubble",
    bubble_crop_y_ratio: float = 0.503,
    greeting: str = "恭喜发财，大吉大利",
    short_name: str = "",
) -> dict:
    """Delegate to `ui_procedural.build_bubble_link_guide` without creating circular imports."""
    from .ui_procedural import build_bubble_link_guide as _build_guide

    return _build_guide(
        cover_path=cover_path,
        out_dir=out_dir,
        prefix=prefix,
        bubble_crop_y_ratio=bubble_crop_y_ratio,
        greeting=greeting,
        short_name=short_name,
    )


def _map_master_fg_to_bubble_2x(
    fg_cut: Image.Image,
    bubble_crop_y_ratio: float,
) -> tuple[Image.Image, dict]:
    """
    Project a 957x1278 or 1053x1746 aligned foreground onto 2x bubble pendant canvas (960x768)
    matching `ui_procedural.py`'s exact 1:1 iOS chat-bubble geometry:
      cover_w = round(750 * 0.977) = 733, cover_x0 = round(750 * 0.034) = 26,
      pendant_in_canvas = (258, 0, 480, 384).
    """
    from .ui_procedural import (
        BUBBLE_COVER_DEFAULT_CROP_Y,
        BUBBLE_COVER_LEFT_RATIO,
        BUBBLE_COVER_WIDTH_RATIO,
    )

    bw, bh = BUBBLE_CANVAS_SIZE  # 750 x 384
    pw, ph = BUBBLE_PENDANT_SIZE  # 480 x 384
    body_h = BUBBLE_BODY_IN_CANVAS.height  # 264
    by0 = BUBBLE_BODY_IN_CANVAS.y  # 60
    px_off = BUBBLE_PENDANT_IN_CANVAS.x  # 258

    cover_w = int(round(bw * BUBBLE_COVER_WIDTH_RATIO))  # 733
    cover_h = int(round(COVER_SIZE[1] * (cover_w / float(COVER_SIZE[0]))))  # 979
    scale = cover_w / float(COVER_SIZE[0])
    cover_x0 = int(round(bw * BUBBLE_COVER_LEFT_RATIO))  # 26
    clamped_ratio = max(0.0, min(1.0, float(bubble_crop_y_ratio if bubble_crop_y_ratio >= 0 else BUBBLE_COVER_DEFAULT_CROP_Y)))
    crop_y = int(round(max(0, cover_h - body_h) * clamped_ratio))

    # Map from COVER coordinates (cx, cy) -> 2x pendant canvas (2*px, 2*py)
    dx_1x = float(cover_x0 - px_off)
    dy_1x = float(by0 - crop_y)

    # Normalize fg_cut to 1053x1746 if needed, keeping any above-card breakout (y < 114) intact!
    if fg_cut.size == COVER_SIZE:
        fg_src = fg_cut
        origin_in_cover_x, origin_in_cover_y = 0.0, 0.0
    elif fg_cut.size == COVER_PENDANT_SIZE:
        fg_src = fg_cut
        origin_in_cover_x = -float(COVER_IN_PENDANT_RECT.x)  # -48
        origin_in_cover_y = -float(COVER_IN_PENDANT_RECT.y)  # -114
    else:
        # Proportionally fit unknown size onto 957x1278 cover space first
        fg_src = ImageOps.contain(fg_cut.convert("RGBA"), COVER_SIZE, method=Image.Resampling.LANCZOS)
        origin_in_cover_x = float((COVER_SIZE[0] - fg_src.width) // 2)
        origin_in_cover_y = float((COVER_SIZE[1] - fg_src.height) // 2)

    scale_2x = 2.0 * scale
    dst_w = max(2, int(round(fg_src.width * scale_2x)))
    dst_h = max(2, int(round(fg_src.height * scale_2x)))
    fg_scaled = fg_src.resize((dst_w, dst_h), Image.Resampling.LANCZOS)

    dst_x = int(round(2.0 * (origin_in_cover_x * scale + dx_1x)))
    dst_y = int(round(2.0 * (origin_in_cover_y * scale + dy_1x)))

    canvas_2x = Image.new("RGBA", (pw * 2, ph * 2), (0, 0, 0, 0))
    _safe_alpha_composite(canvas_2x, fg_scaled, dst_x, dst_y)
    return canvas_2x, {
        "scale": round(scale, 4),
        "crop_y_px": crop_y,
        "bubble_crop_y_ratio": round(clamped_ratio, 4),
        "input_size": list(fg_cut.size),
    }


def _soft_squeeze_zone_vertical(
    band: Image.Image,
    seam_row: int,
    edge_pad: int,
    anchor: Literal["bottom", "top"],
    power: float = 1.8,
) -> Image.Image:
    """
    Lock inner bubble seam pixels untouched, and gently compress ONLY the outer overflow zone
    when visible breakout pixels cross edge_pad (top y < edge_pad or bottom y > h-1-edge_pad).
    """
    del power
    arr = np.asarray(band, dtype=np.float32)
    h, _ = arr.shape[:2]
    vis = arr[:, :, 3] > 20
    ys = np.where(vis.any(axis=1))[0]
    if len(ys) == 0:
        return band

    if anchor == "bottom":
        y_min = int(ys.min())
        if y_min >= edge_pad:
            return band
        # Keep rows [seam_row .. h-1] 100% locked; compress outer [y_min .. seam_row) into [edge_pad .. seam_row)
        seam = max(edge_pad + 4, min(h - 1, int(seam_row)))
        if y_min >= seam:
            return band
        out = arr.copy()
        out[:edge_pad, :, :] = 0.0
        src_span = float(seam - y_min)
        dst_span = float(seam - edge_pad)
        dst_ys = np.arange(edge_pad, seam, dtype=np.float32)
        src_ys = np.clip(float(y_min) + ((dst_ys - float(edge_pad)) / dst_span) * src_span, 0.0, float(h - 1))
        y0 = np.floor(src_ys).astype(np.int32)
        y1 = np.minimum(y0 + 1, h - 1)
        wy = (src_ys - y0)[:, None, None]
        out[edge_pad:seam] = arr[y0] * (1.0 - wy) + arr[y1] * wy
        return Image.fromarray(np.clip(out + 0.5, 0, 255).astype(np.uint8))

    # anchor == "top": keep rows [0 .. seam_row] 100% locked; compress outer [seam_row+1 .. y_max]
    # and softly feather the outer 6px tip only when compressed from an overflowing foreground!
    y_max = int(ys.max())
    max_allowed = h - 1 - edge_pad
    if y_max <= max_allowed:
        return band
    seam = max(0, min(max_allowed - 4, int(seam_row)))
    if y_max <= seam:
        return band
    out = arr.copy()
    out[max_allowed + 1 :, :, :] = 0.0
    src_span = float(y_max - seam)
    dst_span = float(max_allowed - seam)
    dst_ys = np.arange(seam + 1, max_allowed + 1, dtype=np.float32)
    src_ys = np.clip(float(seam + 1) + ((dst_ys - float(seam + 1)) / dst_span) * src_span, 0.0, float(h - 1))
    y0 = np.floor(src_ys).astype(np.int32)
    y1 = np.minimum(y0 + 1, h - 1)
    wy = (src_ys - y0)[:, None, None]
    out[seam + 1 : max_allowed + 1] = arr[y0] * (1.0 - wy) + arr[y1] * wy
    return Image.fromarray(np.clip(out + 0.5, 0, 255).astype(np.uint8))


def _place_bubble_overlay_component(
    canvas: Image.Image,
    src_path: Path | str,
    bg_mode: Literal["auto", "keep", "black", "white", "edge", "chroma_blue", "chroma_green"],
    zone: Literal["top", "bottom"],
    scale: float = 1.0,
    dx: int = 0,
    dy: int = 0,
    max_h_override: Optional[int] = None,
    anchor_y_override: Optional[int] = None,
) -> tuple[Optional[Image.Image], str, Optional[str]]:
    """Load, clean, scale, and clamp an optional top/bottom overlay strictly inside bubble safe bounds."""
    comp, cm, cw = _load_clean_component(src_path, bg_mode=bg_mode)
    mx = BUBBLE_PENDANT_OUTER_MARGIN_X  # 14
    mt = BUBBLE_PENDANT_OUTER_MARGIN_TOP  # 4
    mb = BUBBLE_PENDANT_OUTER_MARGIN_BOTTOM  # 4
    pw, ph = BUBBLE_PENDANT_SIZE  # 480 x 384
    fy0 = BUBBLE_PENDANT_FORBIDDEN_RECT.y  # 96
    fy1 = BUBBLE_PENDANT_FORBIDDEN_RECT.bottom  # 312

    avail_w = pw - 2 * mx
    if zone == "top":
        max_h = min(fy0 - mt - 2, max(18, int(round((max_h_override or 74) * scale))))
        max_w = min(avail_w, max(40, int(round(320 * scale))))
    else:
        max_h = min(ph - fy1 - mb, max(18, int(round((max_h_override or 66) * scale))))
        max_w = min(avail_w, max(40, int(round(380 * scale))))

    res = _resize_uniform(comp, max_w, max_h)
    if zone == "top":
        default_cx = int(round(pw * 0.68))  # sits in right golden window above bubble body
        px = max(mx, min(pw - mx - res.width, default_cx - res.width // 2 + dx))
        ay = anchor_y_override if anchor_y_override is not None else mt
        py = max(mt, min(fy0 - res.height - 2, ay + dy))
        _safe_alpha_composite(canvas, res, px, py)
    else:
        default_cx = int(round(pw * 0.64))
        px = max(mx, min(pw - mx - res.width, default_cx - res.width // 2 + dx))
        ay = anchor_y_override if anchor_y_override is not None else (BUBBLE_BODY_IN_CANVAS.bottom - int(round(res.height * 0.16)))
        py = max(fy1, min(ph - mb - res.height, ay + dy))
        _safe_alpha_composite(canvas, res, px, py)
    return res, cm, cw


def extract_bubble_breakout_pendant(
    fg_path: Path | str,
    out_path: Path | str,
    *,
    bg_mode: Literal["auto", "keep", "black", "white", "edge", "chroma_blue", "chroma_green"] = "auto",
    bubble_crop_y_ratio: float = 0.503,
    seam_feather_top: int = 12,
    seam_feather_bottom: int = 12,
    squeeze_power: float = 1.8,
    top_overlay: Optional[Path | str] = None,
    top_scale: float = 1.0,
    top_dx: int = 0,
    top_dy: int = 0,
    top_max_h: int = 74,
    top_anchor_y: int = 4,
    bottom_overlay: Optional[Path | str] = None,
    bottom_scale: float = 1.0,
    bottom_dx: int = 0,
    bottom_dy: int = 0,
    bottom_max_h: int = 66,
    cover_path: Optional[Path | str] = None,
    greeting: str = "恭喜发财，大吉大利",
    short_name: Optional[str] = None,
) -> dict:
    """
    Direct Cover-Continuation Bubble Breakout Engine (`hb.py bubble-breakout`):
    Projects an aligned 957x1278 or 1053x1746 foreground onto 2x iOS bubble coordinates (480x384),
    locks the bubble seam with smooth cosine fading across y=60..60+f_top and y=324-f_bot..324,
    clears the forbidden y=96..312 band, applies optional top/bottom overlays and soft edge tapers,
    and optionally writes a 750x384 simulated composite preview alongside the compressed PNG.
    """
    raw_fg = load_rgba(fg_path)
    fg_cut, cutout_mode = cutout_solid_background(raw_fg, bg_mode=bg_mode)
    canvas_2x, proj_meta = _map_master_fg_to_bubble_2x(fg_cut, bubble_crop_y_ratio=bubble_crop_y_ratio)

    pw, ph = BUBBLE_PENDANT_SIZE  # 480 x 384
    fy0, fy1 = BUBBLE_PENDANT_FORBIDDEN_RECT.y, BUBBLE_PENDANT_FORBIDDEN_RECT.bottom  # 96, 312
    by0, by1 = BUBBLE_BODY_IN_CANVAS.y, BUBBLE_BODY_IN_CANVAS.bottom  # 60, 324
    mx, mt, mb = BUBBLE_PENDANT_OUTER_MARGIN_X, BUBBLE_PENDANT_OUTER_MARGIN_TOP, BUBBLE_PENDANT_OUTER_MARGIN_BOTTOM

    # 1. Apply 2x cosine inner-seam fade right inside bubble top/bottom edges & zero middle forbidden zone
    f_top = max(0, min(fy0 - by0 - 2, int(seam_feather_top)))
    f_bot = max(0, min(by1 - fy1, int(seam_feather_bottom)))

    arr2x = np.array(canvas_2x, dtype=np.float32)
    by0_2x, by1_2x = by0 * 2, by1 * 2
    fy0_2x, fy1_2x = fy0 * 2, fy1 * 2
    if f_top > 0:
        ft_2x = f_top * 2
        t = np.linspace(0.0, 1.0, ft_2x, dtype=np.float32)[:, None]
        arr2x[by0_2x : by0_2x + ft_2x, :, 3] *= 0.5 * (1.0 + np.cos(np.pi * t))
        arr2x[by0_2x + ft_2x : fy0_2x, :, :] = 0.0
    else:
        arr2x[by0_2x:fy0_2x, :, :] = 0.0

    arr2x[fy0_2x:fy1_2x, :, :] = 0.0

    if f_bot > 0:
        fb_2x = f_bot * 2
        t = np.linspace(0.0, 1.0, fb_2x, dtype=np.float32)[:, None]
        arr2x[by1_2x - fb_2x : by1_2x, :, 3] *= 0.5 * (1.0 - np.cos(np.pi * t))
        arr2x[fy1_2x : by1_2x - fb_2x, :, :] = 0.0
    else:
        arr2x[fy1_2x:by1_2x, :, :] = 0.0

    canvas = Image.fromarray(np.clip(arr2x + 0.5, 0, 255).astype(np.uint8)).resize(
        (pw, ph), Image.Resampling.LANCZOS
    )

    # 2. Gentle seam-locked compression if outer continuation kisses y=0..3 or y=381..383
    top_band = canvas.crop((0, 0, pw, fy0))
    top_band = _soft_squeeze_zone_vertical(top_band, seam_row=by0, edge_pad=mt, anchor="bottom", power=squeeze_power)
    bot_band = canvas.crop((0, fy1, pw, ph))
    bot_band = _soft_squeeze_zone_vertical(bot_band, seam_row=by1 - fy1, edge_pad=mb, anchor="top", power=squeeze_power)

    canvas_squeezed = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
    canvas_squeezed.paste(top_band, (0, 0))
    canvas_squeezed.paste(bot_band, (0, fy1))
    canvas = canvas_squeezed

    # 3. Optional top / bottom overlays (e.g., mini title banner or corner currency/beads)
    overlay_modes: dict[str, str] = {}
    overlay_warnings: list[str] = []
    if top_overlay:
        _, om_t, ow_t = _place_bubble_overlay_component(
            canvas,
            top_overlay,
            bg_mode=bg_mode,
            zone="top",
            scale=top_scale,
            dx=top_dx,
            dy=top_dy,
            max_h_override=top_max_h,
            anchor_y_override=top_anchor_y,
        )
        overlay_modes["top_overlay"] = om_t
        if ow_t:
            overlay_warnings.append(f"top_overlay: {ow_t}")
    if bottom_overlay:
        _, om_b, ow_b = _place_bubble_overlay_component(
            canvas,
            bottom_overlay,
            bg_mode=bg_mode,
            zone="bottom",
            scale=bottom_scale,
            dx=bottom_dx,
            dy=bottom_dy,
            max_h_override=bottom_max_h,
        )
        overlay_modes["bottom_overlay"] = om_b
        if ow_b:
            overlay_warnings.append(f"bottom_overlay: {ow_b}")

    # 4. Taper outer margins smoothly (14px left/right, 4px top/bottom) to prevent straight canvas-edge cliffs
    # Wait: in bubble-breakout, continuous foreground from cover extends below y=380 -> also softly feather y=370..380
    # and right edge x=456..466 if continuous silhouette runs to the outer box border!
    arr = np.array(canvas, dtype=np.float32)
    arr[:mt, :, 3] = 0.0
    arr[ph - mb :, :, 3] = 0.0
    arr[:, :mx, 3] = 0.0
    arr[:, pw - mx :, 3] = 0.0
    lr_f = 6
    arr[:, mx : mx + lr_f, 3] *= np.linspace(0.0, 1.0, lr_f, dtype=np.float32)[None, :]
    arr[:, pw - mx - lr_f : pw - mx, 3] *= np.linspace(1.0, 0.0, lr_f, dtype=np.float32)[None, :]
    # Soften extreme bottom boundary y=372..380 ONLY when extracted continuation pixels run past y=377
    if int(np.count_nonzero(arr[ph - mb - 3 : ph - mb, :, 3] > 60)) > 40:
        bf_h = 8
        bf_start = ph - mb - bf_h
        arr[bf_start : ph - mb, :, 3] *= np.linspace(1.0, 0.0, bf_h, dtype=np.float32)[:, None]
    canvas = Image.fromarray(np.clip(arr + 0.5, 0, 255).astype(np.uint8))

    # 5. Clear forbidden rect, validate, compress to <= 300KB PNG
    canvas, cleared = clear_forbidden_rect(canvas, BUBBLE_PENDANT_FORBIDDEN_RECT, feather_px=0)
    out_p = Path(out_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    info = save_png_under_limit(canvas, out_p, max_bytes=BUBBLE_PENDANT_SAFE_BYTES, preserve_alpha=True)
    info["type"] = "bubble"
    info["layout"] = "bubble_breakout"
    info["cutout_mode"] = cutout_mode
    info["projection"] = proj_meta
    info["seam_feather"] = {"top_px": f_top, "bottom_px": f_bot}
    info["cleared_forbidden_pixels"] = cleared
    if overlay_modes:
        info["overlay_modes"] = overlay_modes
    if overlay_warnings:
        info["overlay_warnings"] = overlay_warnings
    info["contact_check"] = check_pendant_contact(canvas, "bubble")
    info["clipping_check"] = check_pendant_clipping_defect(canvas, pendant_type="bubble")
    info["breakout_check"] = check_pendant_breakout_effect(canvas, pendant_type="bubble")
    info["dual_breakout"] = bool(info["breakout_check"].get("dual_breakout", False))
    info["passed"] = bool(info["contact_check"]["passed"] and info["clipping_check"]["passed"] and info["breakout_check"]["passed"])

    if cover_path:
        from .ui_procedural import build_bubble_composite_canvas

        with Image.open(cover_path) as cov_raw:
            cov_rgba = cov_raw.convert("RGBA")
        comp = build_bubble_composite_canvas(
            cover_img=cov_rgba,
            greeting=greeting,
            short_name=short_name,
            dark=False,
            bubble_crop_y_ratio=proj_meta["bubble_crop_y_ratio"],
        )
        comp.alpha_composite(canvas, dest=(BUBBLE_PENDANT_IN_CANVAS.x, BUBBLE_PENDANT_IN_CANVAS.y))
        prev_out = out_p.with_name(f"{out_p.stem}_preview_750x384.png")
        comp.save(prev_out)
        info["preview_750x384"] = str(prev_out)

    return info


def _apply_wings_wrap_corner_caps(
    canvas: Image.Image,
    cropped: Image.Image,
    mx: int,
    mt: int,
    mb: int,
    dx: int,
    dy: int,
) -> None:
    """Wrap both top card corners (48,114) & (1005,114) cleanly with feathered shoulder caps."""
    cw_s, ch_s = cropped.size
    l_shoulder = cropped.crop((int(cw_s * 0.02), int(ch_s * 0.01), int(cw_s * 0.40), int(ch_s * 0.40)))
    sh_bbox = l_shoulder.getbbox()
    if sh_bbox:
        l_shoulder = l_shoulder.crop(sh_bbox)
    sh_alpha = np.asarray(l_shoulder.convert("RGBA"), dtype=np.uint8)[:, :, 3] if sh_bbox else np.zeros((1, 1), dtype=np.uint8)
    top_left_fill = float(np.mean(sh_alpha[: max(1, sh_alpha.shape[0] // 2), : max(1, sh_alpha.shape[1] // 2)] > 45))

    if (not sh_bbox) or (top_left_fill < 0.35):
        full_a = np.asarray(cropped.convert("RGBA"), dtype=np.uint8)[:, :, 3]
        sub_h = max(1, int(ch_s * 0.65))
        sub_w = max(1, int(cw_s * 0.50))
        ys_d, xs_d = np.where(full_a[:sub_h, :sub_w] > 120)
        if len(xs_d) == 0:
            if not sh_bbox:
                return
        else:
            cx_d = int(np.percentile(xs_d, 35))
            cy_d = int(np.percentile(ys_d, 35))
            rx_d = max(24, cw_s // 6)
            ry_d = max(24, ch_s // 5)
            x0_d = max(0, cx_d - rx_d)
            y0_d = max(0, cy_d - ry_d)
            x1_d = min(cw_s, x0_d + 2 * rx_d)
            y1_d = min(ch_s, y0_d + 2 * ry_d)
            l_shoulder = cropped.crop((x0_d, y0_d, x1_d, y1_d))
            b2 = l_shoulder.getbbox()
            if not b2:
                return
            l_shoulder = l_shoulder.crop(b2)

    sh_arr = np.array(l_shoulder.convert("RGBA"), dtype=np.float32)
    sh_h, sh_w = sh_arr.shape[:2]
    fw_cap = max(4, int(round(sh_w * 0.24)))
    fh_cap = max(4, int(round(sh_h * 0.24)))
    if fw_cap < sh_w:
        sh_arr[:, -fw_cap:, 3] *= np.linspace(1.0, 0.0, fw_cap, dtype=np.float32)[None, :]
    if fh_cap < sh_h:
        sh_arr[-fh_cap:, :, 3] *= np.linspace(1.0, 0.0, fh_cap, dtype=np.float32)[:, None]
    # Soften outer edges slightly so synthetic caps never exhibit hard guillotine borders
    edge_soft = min(6, sh_w // 6, sh_h // 6)
    if edge_soft >= 2:
        sh_arr[:, :edge_soft, 3] *= np.linspace(0.0, 1.0, edge_soft, dtype=np.float32)[None, :]
        sh_arr[:edge_soft, :, 3] *= np.linspace(0.0, 1.0, edge_soft, dtype=np.float32)[:, None]

    l_shoulder_soft = Image.fromarray(np.clip(sh_arr, 0, 255).astype(np.uint8))
    l_cap = l_shoulder_soft.resize((220, 220), Image.Resampling.LANCZOS).rotate(
        12, resample=Image.Resampling.BICUBIC, expand=True
    )
    if l_cap.height > 265:
        scale_h = 265.0 / float(l_cap.height)
        l_cap = l_cap.resize(
            (max(4, int(round(l_cap.width * scale_h))), 265),
            Image.Resampling.LANCZOS,
        )
    r_cap = l_cap.transpose(Image.Transpose.FLIP_LEFT_RIGHT)

    cap_a = np.asarray(l_cap, dtype=np.uint8)[:, :, 3]
    cys, cxs = np.where(cap_a > 45)
    ocx = int(cxs.mean()) if len(cxs) else l_cap.width // 2
    ocy = int(cys.mean()) if len(cys) else l_cap.height // 2

    target_lx = REDPACKET_CARD_IN_PENDANT_RECT.x + 30 - ocx + dx
    lx = max(mx, min(COVER_PENDANT_SIZE[0] - mx - l_cap.width, target_lx))
    rx = max(mx, min(COVER_PENDANT_SIZE[0] - mx - r_cap.width, COVER_PENDANT_SIZE[0] - lx - r_cap.width))
    max_safe_y = max(mt, min(COVER_PENDANT_SIZE[1] - mb - l_cap.height, COVER_PENDANT_FORBIDDEN_RECT.y - l_cap.height))
    target_cy = REDPACKET_CARD_IN_PENDANT_RECT.y + 24 - ocy + dy
    cap_y = max(mt, min(max_safe_y, target_cy))
    _safe_alpha_composite(canvas, l_cap, lx, cap_y)
    _safe_alpha_composite(canvas, r_cap, rx, cap_y)


def prepare_pendant_from_raw(
    src_path: Path | str,
    out_path: Path | str,
    pendant_type: Literal["cover", "bubble"] = "cover",
    bg_mode: Literal["auto", "keep", "black", "white", "edge", "chroma_blue", "chroma_green"] = "auto",
    layout: Literal[
        "auto",
        "keep",
        "top_center",
        "three_sided",
        "wings_wrap",
        "bubble_top",
        "bubble_through",
        "bubble_wrap",
        "bubble_linked",
    ] = "auto",
    scale: float = 1.0,
    dx: int = 0,
    dy: int = 0,
    feather_top: int = -1,
    feather_side: int = -1,
    outer_margin: int = -1,
    *,
    forbidden_feather_px: int = 0,
    bottom_src_path: Optional[Path | str] = None,
    bubble_seam_feather: int = -1,
    cover_path: Optional[Path | str] = None,
) -> dict:
    """
    End-to-end universal pendant processor from ANY raw AI image (pure black / pure white / transparent):
    1. Auto-cutout solid backdrop with zero dark/white halo
    2. Smart placement strictly inside outer safe margins (ZERO canvas-edge clipping!)
    3. Optional wings_wrap corner blanketing, bubble_through / bubble_wrap dual breakout, & edge feathering
    4. Strict forbidden-rect clearing, <=300KB sRGB PNG compression, and clipping + bare-corner checks
    """
    raw = load_rgba(src_path)
    cut, cutout_mode = cutout_solid_background(raw, bg_mode=bg_mode)
    raw_clip_warning = _detect_raw_input_edge_clipping(cut)

    target_size = COVER_PENDANT_SIZE if pendant_type == "cover" else BUBBLE_PENDANT_SIZE
    forbidden = COVER_PENDANT_FORBIDDEN_RECT if pendant_type == "cover" else BUBBLE_PENDANT_FORBIDDEN_RECT
    max_bytes = COVER_PENDANT_SAFE_BYTES if pendant_type == "cover" else BUBBLE_PENDANT_SAFE_BYTES

    mx = (COVER_PENDANT_OUTER_MARGIN_X if pendant_type == "cover" else BUBBLE_PENDANT_OUTER_MARGIN_X) if outer_margin < 0 else max(0, outer_margin)
    mt = (COVER_PENDANT_OUTER_MARGIN_TOP if pendant_type == "cover" else BUBBLE_PENDANT_OUTER_MARGIN_TOP) if outer_margin < 0 else max(0, outer_margin)
    mb = (
        COVER_PENDANT_OUTER_MARGIN_BOTTOM if pendant_type == "cover" else BUBBLE_PENDANT_OUTER_MARGIN_BOTTOM
    ) if outer_margin < 0 else max(0, outer_margin)

    eff_layout = layout
    if eff_layout == "auto":
        if pendant_type == "bubble":
            eff_layout = "bubble_wrap" if bottom_src_path is not None else "bubble_top"
        elif cut.size == COVER_PENDANT_SIZE and cutout_mode.endswith("keep"):
            eff_layout = "keep"
        else:
            eff_layout = "top_center"

    hollow_frame_fitted = False

    if eff_layout == "keep":
        if cut.size == target_size and outer_margin <= 0:
            canvas = cut
        else:
            canvas = _contain_on_transparent_canvas(cut, target_size, margin_x=mx, margin_top=mt, margin_bottom=mb)
    else:
        bb = cut.getbbox()
        cropped = cut.crop(bb) if bb else cut
        canvas = Image.new("RGBA", target_size, (0, 0, 0, 0))

        if pendant_type == "bubble" or eff_layout in ("bubble_top", "bubble_through", "bubble_wrap", "bubble_linked"):
            if cut.size == COVER_PENDANT_SIZE and eff_layout != "bubble_top":
                _, wide_err = _resolve_bubble_top_source(cut, cropped, pendant_type, out_path, cutout_mode, eff_layout)
                if wide_err and wide_err.get("geometry_error", {}).get("code") == "BUBBLE_FROM_WIDE_FRAME":
                    return wide_err

            if eff_layout == "bubble_linked":
                bot_cut_linked = None
                if bottom_src_path is not None:
                    bot_raw = load_rgba(bottom_src_path)
                    bot_cut_linked, _ = cutout_solid_background(bot_raw, bg_mode=bg_mode)
                canvas, err_res = _place_bubble_linked_subject(
                    canvas,
                    cut,
                    cropped,
                    mx,
                    mt,
                    mb,
                    dx,
                    dy,
                    bubble_seam_feather,
                    pendant_type,
                    out_path,
                    cutout_mode,
                    eff_layout,
                    bottom_cut=bot_cut_linked,
                )
                if err_res is not None:
                    return err_res
                # In bubble_linked mode, middle forbidden band y=96..312 may have contained cover reference pixels
                # before clearing; check edge clipping strictly on the resulting editable top/bottom zones only.
                raw_clip_warning = _detect_raw_input_edge_clipping(canvas)
            elif eff_layout == "bubble_through":
                canvas, err_res = _place_bubble_through_subject(
                    canvas,
                    cropped,
                    mx,
                    mt,
                    mb,
                    scale,
                    dx,
                    dy,
                    bubble_seam_feather,
                    pendant_type,
                    out_path,
                    cutout_mode,
                    eff_layout,
                )
                if err_res is not None:
                    return err_res
            elif eff_layout == "bubble_wrap":
                if bottom_src_path is not None:
                    src_b, err_res = _resolve_bubble_top_source(cut, cropped, pendant_type, out_path, cutout_mode, eff_layout)
                    if err_res is not None or src_b is None:
                        return err_res  # type: ignore[return-value]
                    top_cx = _place_bubble_top_ornament(canvas, src_b, mx, mt, scale, dx, dy)

                    bot_raw = load_rgba(bottom_src_path)
                    bot_cut, _ = cutout_solid_background(bot_raw, bg_mode=bg_mode)
                    bot_clip_warn = _detect_raw_input_edge_clipping(bot_cut)
                    if bot_clip_warn and not raw_clip_warning:
                        raw_clip_warning = f"bottom: {bot_clip_warn}"
                    bot_bb = bot_cut.getbbox()
                    if not bot_bb:
                        return {
                            "passed": False,
                            "type": pendant_type,
                            "out_path": str(out_path),
                            "cutout_mode": cutout_mode,
                            "layout": eff_layout,
                            "geometry_error": {"code": "BUBBLE_BOTTOM_EMPTY", "message": "气泡底部元件原图没有可见像素！"},
                        }
                    bot_crop = bot_cut.crop(bot_bb)
                    bot_aspect = bot_crop.width / max(1.0, float(bot_crop.height))
                    if bot_aspect > 4.5:
                        return {
                            "passed": False,
                            "type": pendant_type,
                            "out_path": str(out_path),
                            "cutout_mode": cutout_mode,
                            "layout": eff_layout,
                            "geometry_error": {
                                "code": "BUBBLE_BOTTOM_TOO_FLAT",
                                "aspect": round(bot_aspect, 2),
                                "message": (
                                    f"气泡底部元件宽高比过扁（{bot_aspect:.1f}:1），在仅 72px 高的底部可编辑带中会显得残缺！"
                                    "请换用 1:1 / 4:3 完整小装饰元件。"
                                ),
                            },
                        }
                    max_bw = min(BUBBLE_PENDANT_SIZE[0] - 2 * mx, int(round(240.0 * scale)))
                    max_bh = min(BUBBLE_PENDANT_SIZE[1] - BUBBLE_PENDANT_FORBIDDEN_RECT.bottom - mb, int(round(68.0 * scale)))
                    bsc = min(max_bw / max(1.0, float(bot_crop.width)), max_bh / max(1.0, float(bot_crop.height)))
                    b_nw, b_nh = max(2, int(round(bot_crop.width * bsc))), max(2, int(round(bot_crop.height * bsc)))
                    res_bot = _resize_layer(bot_crop, (b_nw, b_nh))
                    bubble_bottom = BUBBLE_BODY_IN_CANVAS.bottom
                    ideal_bx = top_cx - b_nw // 2
                    clamped_bx = max(mx, min(BUBBLE_PENDANT_SIZE[0] - b_nw - mx, ideal_bx))
                    ideal_by = bubble_bottom - round(b_nh * 0.25)
                    earliest_by = BUBBLE_PENDANT_FORBIDDEN_RECT.bottom
                    latest_by = max(earliest_by, min(BUBBLE_PENDANT_SIZE[1] - mb - b_nh, bubble_bottom - 5 - (b_nh - _seat_depth(res_bot, bottom=True))))
                    clamped_by = max(earliest_by, min(latest_by, ideal_by + dy))
                    _safe_alpha_composite(canvas, res_bot, clamped_bx, clamped_by)
                else:
                    raise ValueError("独立双挂件需要 --bottom 提供完整底饰，禁止把单个图案裁成两半。")
            else:
                src_b, err_res = _resolve_bubble_top_source(cut, cropped, pendant_type, out_path, cutout_mode, eff_layout)
                if err_res is not None or src_b is None:
                    return err_res  # type: ignore[return-value]
                _place_bubble_top_ornament(canvas, src_b, mx, mt, scale, dx, dy)

        elif eff_layout == "top_center":
            max_tw = COVER_PENDANT_SIZE[0] - 2 * mx
            if outer_margin < 0:
                mt = 12
            max_th = max(2, 332 - mt)
            fit_w = min(max_tw, min(880.0, float(max_tw)) * scale)
            fit_h = min(max_th, min(226.0, float(max_th)) * scale)
            sc = min(fit_w / cropped.width, fit_h / cropped.height)
            nw = min(max_tw, max(2, int(round(cropped.width * sc))))
            nh = min(max_th, max(2, int(round(cropped.height * sc))))
            res_t = _resize_layer(cropped, (nw, nh))
            px = max(mx, min(COVER_PENDANT_SIZE[0] - mx - nw, (COVER_PENDANT_SIZE[0] - nw) // 2 + dx))
            card_top = REDPACKET_CARD_IN_PENDANT_RECT.y
            thin = nh < 96
            protrude = max(36, round(nh * 0.58)) if thin else round(nh * 0.50)
            min_bottom = card_top + (10 if thin else 18)
            latest_y = max(mt, min(card_top - 24, 332 - nh))
            if nh < 50 and min_bottom - nh > latest_y:
                min_bottom = card_top + 1
            earliest_y = max(mt, min_bottom - nh)
            if nw > 530:
                mid_left, mid_right = max(0, 180 - px), max(0, 873 - px)
                mid_visible = np.asarray(res_t.getchannel("A"))[:, mid_left:mid_right] > 45
                col_bottoms = _visible_column_bottoms(mid_visible)
                if col_bottoms.size >= 160:
                    # Tapered ornaments need contact across the middle, not just at their tips.
                    seating_y = card_top + 2 - int(np.percentile(col_bottoms, 30, method="lower"))
                    earliest_y = max(earliest_y, seating_y)
            earliest_y = min(latest_y, earliest_y)
            anchor_y = max(earliest_y, min(latest_y, card_top - protrude))
            py = max(earliest_y, min(latest_y, anchor_y + dy))
            _safe_alpha_composite(canvas, res_t, px, py)

        elif eff_layout in ("three_sided", "wings_wrap"):
            hollow_bounds = _detect_hollow_frame_bounds(cropped) if pendant_type == "cover" else None
            if hollow_bounds is not None:
                eff_mx = 8 if outer_margin < 0 else max(0, outer_margin)
                eff_mt = 8 if outer_margin < 0 else max(0, outer_margin)
                eff_mb = 10 if outer_margin < 0 else max(0, outer_margin)
                mx, mt, mb = eff_mx, eff_mt, eff_mb
                fitted, fit_err = _fit_hollow_frame_to_editable_zones(
                    cropped,
                    hollow_bounds,
                    mx=eff_mx,
                    mt=eff_mt,
                    mb=eff_mb,
                    scale=scale,
                )
                if fit_err is not None or fitted is None:
                    return {
                        "passed": False,
                        "type": pendant_type,
                        "out_path": str(out_path),
                        "cutout_mode": cutout_mode,
                        "layout": eff_layout,
                        "geometry_error": fit_err,
                    }
                if dx != 0 or dy != 0:
                    _safe_alpha_composite(canvas, fitted, dx, dy)
                else:
                    canvas = fitted
                hollow_frame_fitted = True

                if eff_layout == "wings_wrap":
                    cc = check_pendant_corner_coverage(canvas)
                    if cc["left_corner_pct"] < 45.0 or cc["right_corner_pct"] < 45.0:
                        _apply_wings_wrap_corner_caps(canvas, cropped, mx, mt, mb, dx, dy)
            else:
                max_w = COVER_PENDANT_SIZE[0] - 2 * mx
                max_h = COVER_PENDANT_SIZE[1] - mt - mb
                tw = min(max_w, max(4, int(round(max_w * scale))))
                th = max(4, int(round(tw * (cropped.height / max(1.0, float(cropped.width))))))
                if th > max_h:
                    sc_fit = min(max_w / max(1.0, float(cropped.width)), max_h / max(1.0, float(cropped.height))) * scale
                    tw = min(max_w, max(4, int(round(cropped.width * sc_fit))))
                    th = min(max_h, max(4, int(round(cropped.height * sc_fit))))
                base_res = cropped.resize((tw, th), Image.Resampling.LANCZOS)
                px = max(mx, min(COVER_PENDANT_SIZE[0] - mx - tw, (COVER_PENDANT_SIZE[0] - tw) // 2 + dx))
                default_py = max(mt, 150 - th) if th <= 332 else mt
                py = max(mt, min(COVER_PENDANT_SIZE[1] - mb - th, default_py + dy))
                _safe_alpha_composite(canvas, base_res, px, py)

                # Wrap both top card corners without overflowing the canvas.
                if eff_layout == "wings_wrap":
                    _apply_wings_wrap_corner_caps(canvas, cropped, mx, mt, mb, dx, dy)

    # Smooth directional vertical & side feather only when the frame wasn't already non-destructively fitted
    auto_f_top = 0 if hollow_frame_fitted else (44 if eff_layout in ("three_sided", "wings_wrap") else 0)
    auto_f_side = 0 if hollow_frame_fitted else (18 if eff_layout in ("three_sided", "wings_wrap") else 0)
    eff_feather_top = auto_f_top if feather_top < 0 else feather_top
    eff_feather_side = auto_f_side if feather_side < 0 else feather_side
    if pendant_type == "cover" and (eff_feather_top > 0 or eff_feather_side > 0):
        arr_c = np.array(canvas, dtype=np.float32)
        fx0, fy0, fx1, fy1 = (
            COVER_PENDANT_FORBIDDEN_RECT.x,
            COVER_PENDANT_FORBIDDEN_RECT.y,
            COVER_PENDANT_FORBIDDEN_RECT.right,
            COVER_PENDANT_FORBIDDEN_RECT.bottom,
        )
        if eff_feather_top > 0:
            fh = min(eff_feather_top, fy0)
            if fh > 1:
                ramp_t = (np.linspace(1.0, 0.0, fh, dtype=np.float32)[:, None]) ** 1.4
                arr_c[fy0 - fh : fy0, fx0:fx1, 3] *= ramp_t
        if eff_feather_side > 0:
            fs_l = min(eff_feather_side, fx0)
            fs_r = min(eff_feather_side, COVER_PENDANT_SIZE[0] - fx1)
            fs_b = min(eff_feather_side, COVER_PENDANT_SIZE[1] - fy1)
            if fs_l > 1:
                ramp_l = (np.linspace(1.0, 0.0, fs_l, dtype=np.float32)[None, :]) ** 1.3
                arr_c[fy0:fy1, fx0 - fs_l : fx0, 3] *= ramp_l
            if fs_r > 1:
                ramp_r = (np.linspace(0.0, 1.0, fs_r, dtype=np.float32)[None, :]) ** 1.3
                arr_c[fy0:fy1, fx1 : fx1 + fs_r, 3] *= ramp_r
            if fs_b > 1:
                ramp_b = (np.linspace(0.0, 1.0, fs_b, dtype=np.float32)[:, None]) ** 1.3
                arr_c[fy1 : fy1 + fs_b, fx0:fx1, 3] *= ramp_b
        canvas = Image.fromarray(np.clip(arr_c, 0, 255).astype(np.uint8))

    visibility = None
    if eff_layout in ("bubble_top", "bubble_wrap") and cover_path:
        from .ui_procedural import build_bubble_composite_canvas
        base = build_bubble_composite_canvas(load_rgba(cover_path))
        box = canvas.getchannel("A").getbbox()
        limit = min(64, max(0, box[0] - mx)) if box and not dx else 0
        visibility = bubble_visibility(canvas, base, limit)
        if visibility["shift_left"]:
            moved = Image.new("RGBA", canvas.size)
            moved.paste(canvas, (-visibility["shift_left"], 0))
            canvas = moved
    canvas, cleared = clear_forbidden_rect(canvas, forbidden, feather_px=forbidden_feather_px)
    breakout_check = check_pendant_breakout_effect(canvas, pendant_type=pendant_type)
    if not breakout_check["visible_pixels"]:
        return {
            "passed": False,
            "type": pendant_type,
            "out_path": str(out_path),
            "layout": eff_layout,
            "breakout_check": breakout_check,
            "geometry_error": {"code": "PENDANT_EMPTY", "message": breakout_check["error"]},
        }
    vis_px = int(np.count_nonzero(np.asarray(canvas, dtype=np.uint8)[:, :, 3] > 20))
    cleared_ratio_pct = round(cleared / max(1, vis_px + cleared) * 100.0, 1)
    info = save_png_under_limit(canvas, Path(out_path), max_bytes=max_bytes, preserve_alpha=True)
    info["cutout_mode"] = cutout_mode
    info["layout"] = eff_layout
    if visibility is not None:
        info["visibility_check"] = visibility
    info["hollow_frame_fitted"] = hollow_frame_fitted
    info["outer_margin_px"] = {"x": mx, "top": mt, "bottom": mb}
    info["feather_top_px"] = eff_feather_top
    info["feather_side_px"] = eff_feather_side
    info["cleared_forbidden_pixels"] = cleared
    info["cleared_forbidden_ratio_pct"] = cleared_ratio_pct
    if cleared_ratio_pct > 12.0:
        info["inner_clipping_warning"] = (
            f"检测到挂件有 {cleared_ratio_pct}% 像素落入中央禁区而被强制裁剪，"
            "建议使用细边镂空比例原图（两侧边宽 ≤8.5%、顶部 ≤19%、中央净空 ≥82%）以保留 100% 完整描边。"
        )
    raw_clip_blocking = False
    if raw_clip_warning:
        info["raw_input_clipped_warning"] = raw_clip_warning
        if eff_layout in ("top_center", "bubble_top", "bubble_through", "bubble_wrap", "bubble_linked", "wings_wrap", "bottom_corner") or ("底部(" in raw_clip_warning):
            info["raw_input_clipped_error"] = raw_clip_warning
            raw_clip_blocking = True
    info["breakout_check"] = breakout_check
    if pendant_type == "bubble":
        info["bubble_layout"] = eff_layout
        info["dual_breakout"] = breakout_check.get("dual_breakout", False)
        if cover_path is not None:
            info["linked_cover"] = {
                "cover_path": str(cover_path),
                "bubble_body_cover_y_pct": [36.8, 63.7],
                "pendant_mapped_cover_x_pct": [31.7, 97.1],
                "pendant_mapped_cover_y_pct": [30.6, 69.9],
            }
    info["contact_check"] = check_pendant_contact(canvas, pendant_type)
    info["clipping_check"] = check_pendant_clipping_defect(canvas, pendant_type=pendant_type)
    if pendant_type == "cover":
        info["corner_check"] = check_pendant_corner_coverage(canvas)
        info["top_seating_check"] = check_pendant_top_seating(canvas)
    info["passed"] = (
        info["contact_check"]["passed"] and info["clipping_check"]["passed"]
        and breakout_check["passed"]
        and (visibility is None or visibility["passed"])
        and not raw_clip_blocking
        and not (pendant_type == "cover" and info["top_seating_check"].get("error"))
    )
    return info


def _load_clean_component(
    src_path: Path | str,
    bg_mode: Literal["auto", "keep", "black", "white", "edge", "chroma_blue", "chroma_green"] = "auto",
) -> tuple[Image.Image, str, Optional[str]]:
    """Load an independent ornament component, remove its backdrop, and trim strictly to alpha > 15."""
    raw = load_rgba(src_path)
    cut, cutout_mode = cutout_solid_background(raw, bg_mode=bg_mode)
    clip_warn = _detect_raw_input_edge_clipping(cut)
    alpha = np.asarray(cut, dtype=np.uint8)[:, :, 3]
    ys, xs = np.where(alpha > 15)
    if len(xs) > 0:
        cropped = cut.crop((int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1))
    else:
        cropped = cut
    return cropped, cutout_mode, clip_warn


def _resize_layer(img: Image.Image, size: tuple[int, int]) -> Image.Image:
    """Downsample artwork in premultiplied alpha, keeping exact-size pixels intact."""
    if img.size == size:
        return img
    work = img.convert("RGBa")
    if img.width < 2 * size[0] and img.height < 2 * size[1]:
        work = work.resize((2*size[0], 2*size[1]), Image.Resampling.LANCZOS)
    return work.resize(size, Image.Resampling.LANCZOS).convert("RGBA")


def _resize_uniform(img: Image.Image, max_w: int, max_h: int) -> Image.Image:
    """Strictly uniform 1:1 aspect-preserving Lanczos resize fitting inside (max_w, max_h)."""
    sc = min(max_w / max(1.0, float(img.width)), max_h / max(1.0, float(img.height)))
    nw = max(2, int(round(img.width * sc)))
    nh = max(2, int(round(img.height * sc)))
    return _resize_layer(img, (nw, nh))


def assemble_modular_pendant(
    out_path: Path | str,
    top_path: Optional[Path | str] = None,
    corner_path: Optional[Path | str] = None,
    corner_right_path: Optional[Path | str] = None,
    side_paths: Optional[list[Path | str]] = None,
    side_strip_path: Optional[Path | str] = None,
    bottom_path: Optional[Path | str] = None,
    bg_mode: Literal["auto", "keep", "black", "white", "edge", "chroma_blue", "chroma_green"] = "auto",
    top_width: int = 860,
    top_seat_y: int = 160,
    corner_size: int = 260,
    side_width: int = 84,
    side_start_y: int = 318,
    side_end_y: int = 1646,
    side_overlap_ratio: float = 0.14,
    side_taper_bottom: bool = True,
    outer_margin: int = 8,
    bubble_out: Optional[Path | str] = None,
    bubble_src: Optional[Path | str] = None,
    bubble_layout: Literal["bubble_top", "bubble_through", "bubble_wrap"] = "bubble_top",
    bubble_bottom_src: Optional[Path | str] = None,
) -> dict:
    """
    Assemble a 1053x1746 WeChat cover pendant (and optional 480x384 bubble pendant) from
    modular, intact independent components using STRICT 1:1 uniform scaling:
    - Zero aspect-ratio distortion (1.000x)
    - Zero clipping along outer canvas edges (x=outer_margin..1053-outer_margin)
    - Zero clipping along inner forbidden edges (x=96..957, y=342..1650)
    - Top crown seated firmly across y=114 with lush corners blanketing (48,114) and (1005,114).
    """
    if not any([top_path, corner_path, corner_right_path, side_paths, side_strip_path, bottom_path]):
        raise ValueError("assemble_modular_pendant 至少需要提供 top/corner/side/bottom 之一。")

    W, H = COVER_PENDANT_SIZE
    mx = max(4, min(32, int(outer_margin)))
    mt = max(4, min(32, int(outer_margin)))
    mb = max(4, min(32, int(outer_margin)))

    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    component_warnings: list[str] = []
    cutout_modes: dict[str, str] = {}
    placed_summary: dict = {"side_count_per_edge": 0}

    # 1. Side Columns (placed first so corner clusters overlap naturally over the top-side junction)
    legal_side_max_w = max(16, (COVER_PENDANT_FORBIDDEN_RECT.x - 2) - mx)  # 86px when mx=8
    eff_side_w = max(16, min(int(side_width), legal_side_max_w))
    eff_side_start_y = max(mt, min(COVER_PENDANT_FORBIDDEN_RECT.y - 4, int(side_start_y)))
    eff_side_end_y = max(eff_side_start_y + 40, min(COVER_PENDANT_FORBIDDEN_RECT.bottom - 2, int(side_end_y)))
    side_cx_left = (mx + (COVER_PENDANT_FORBIDDEN_RECT.x - 2)) // 2  # ~51px, straddling card edge x=48

    loaded_sides: list[Image.Image] = []
    if side_paths:
        for idx, sp in enumerate(side_paths):
            comp, cm, cw = _load_clean_component(sp, bg_mode=bg_mode)
            cutout_modes[f"side_{idx}"] = cm
            if cw:
                component_warnings.append(f"side_{idx}: {cw}")
            loaded_sides.append(comp)

        max_unit_h = min(220, int(round(eff_side_w * 2.4)))
        base_units = [_resize_uniform(c, eff_side_w, max_unit_h) for c in loaded_sides]
        avg_h = float(np.mean([u.height for u in base_units]))
        overlap_r = max(0.0, min(0.45, float(side_overlap_ratio)))
        avail_h = eff_side_end_y - eff_side_start_y
        if avail_h >= avg_h:
            nom_step = max(12.0, avg_h * (1.0 - overlap_r))
            n_units = max(1, int(round((avail_h - avg_h) / nom_step)) + 1)
            # Ensure last unit bottom never overshoots eff_side_end_y
            while n_units > 1:
                step_test = (avail_h - avg_h) / (n_units - 1)
                if step_test >= avg_h * 0.45:
                    break
                n_units -= 1

            # Choose exact uniform scale rhythm + optional bottom taper
            placements: list[tuple[Image.Image, int]] = []
            unit_list: list[Image.Image] = []
            single_rhythm = (1.00, 0.94, 0.98, 0.92)
            for k in range(n_units):
                src_comp = loaded_sides[k % len(loaded_sides)]
                r_fac = single_rhythm[k % len(single_rhythm)] if len(loaded_sides) == 1 else 1.0
                if side_taper_bottom and n_units >= 4:
                    if k == n_units - 2:
                        r_fac *= 0.90
                    elif k == n_units - 1:
                        r_fac *= 0.78
                uw_cap = max(14, int(round(eff_side_w * r_fac)))
                uh_cap = max(14, int(round(max_unit_h * r_fac)))
                unit_list.append(_resize_uniform(src_comp, uw_cap, uh_cap))

            if n_units == 1:
                placements.append((unit_list[0], eff_side_start_y))
            else:
                last_h = unit_list[-1].height
                step_y = (eff_side_end_y - last_h - eff_side_start_y) / float(n_units - 1)
                for k, u_img in enumerate(unit_list):
                    uy = int(round(eff_side_start_y + k * step_y))
                    uy = max(mt, min(eff_side_end_y - u_img.height, uy))
                    placements.append((u_img, uy))

            for u_img, uy in placements:
                lx = max(mx, min(COVER_PENDANT_FORBIDDEN_RECT.x - 2 - u_img.width, side_cx_left - u_img.width // 2))
                _safe_alpha_composite(canvas, u_img, lx, uy)
                r_img = u_img.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
                rx = W - (lx + u_img.width)
                _safe_alpha_composite(canvas, r_img, rx, uy)
            placed_summary["side_count_per_edge"] = len(placements)
            placed_summary["side_width_px"] = eff_side_w

    elif side_strip_path:
        strip_comp, cm, cw = _load_clean_component(side_strip_path, bg_mode=bg_mode)
        cutout_modes["side_strip"] = cm
        if cw:
            component_warnings.append(f"side_strip: {cw}")
        avail_h = eff_side_end_y - eff_side_start_y
        strip_u = _resize_uniform(strip_comp, eff_side_w, avail_h)
        n_tiles = max(1, int(round(avail_h / max(1.0, float(strip_u.height)))))
        while n_tiles > 1 and n_tiles * strip_u.height > avail_h * 1.18:
            n_tiles -= 1
        tile_max_h = max(16, int(avail_h // n_tiles))
        if strip_u.height > tile_max_h:
            strip_u = _resize_uniform(strip_comp, eff_side_w, tile_max_h)
        step_y = (avail_h - strip_u.height) / float(max(1, n_tiles - 1)) if n_tiles > 1 else 0.0
        for k in range(n_tiles):
            uy = int(round(eff_side_start_y + k * step_y))
            lx = max(mx, min(COVER_PENDANT_FORBIDDEN_RECT.x - 2 - strip_u.width, side_cx_left - strip_u.width // 2))
            _safe_alpha_composite(canvas, strip_u, lx, uy)
            r_img = strip_u.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            rx = W - (lx + strip_u.width)
            _safe_alpha_composite(canvas, r_img, rx, uy)
        placed_summary["side_count_per_edge"] = n_tiles
        placed_summary["side_width_px"] = strip_u.width

    # 2. Top Crown (1:1 uniform scaling, seated cleanly across y=114)
    top_y_anchor: Optional[int] = None
    top_comp_for_bubble: Optional[Image.Image] = None
    if top_path:
        top_comp, cm, cw = _load_clean_component(top_path, bg_mode=bg_mode)
        cutout_modes["top"] = cm
        if cw:
            component_warnings.append(f"top: {cw}")
        top_comp_for_bubble = top_comp
        eff_top_max_w = W - 2 * mx if (corner_path is None and top_width == 860) else min(W - 2 * mx, int(top_width))
        eff_top_max_h = max(40, COVER_PENDANT_FORBIDDEN_RECT.y - 6 - mt)  # <= 336 - mt
        top_res = _resize_uniform(top_comp, eff_top_max_w, eff_top_max_h)

        # Measure visual bottom edge of middle 50% of top crown to seat firmly on y=114
        ta = np.asarray(top_res, dtype=np.uint8)[:, :, 3]
        mx0, mx1 = int(top_res.width * 0.25), int(top_res.width * 0.75)
        col_bots = _visible_column_bottoms(ta[:, mx0:mx1] > 45)
        mid_bot = float(np.median(col_bots) + 1) if col_bots.size else float(top_res.height)

        max_py = max(mt, (COVER_PENDANT_FORBIDDEN_RECT.y - 6) - top_res.height)
        py = int(round(max(136, top_seat_y) - mid_bot))
        card_top = REDPACKET_CARD_IN_PENDANT_RECT.y
        if py > card_top - 36:
            py = max(card_top - 40, int(np.ceil(card_top + 12 - mid_bot)))
        py = max(mt, min(max_py, py))
        px = (W - top_res.width) // 2
        _safe_alpha_composite(canvas, top_res, px, py)
        top_y_anchor = py
        placed_summary["top_bbox"] = [px, py, px + top_res.width, py + top_res.height]
        placed_summary["top_mid_bottom_y"] = round(py + mid_bot, 1)

    # 3. Corner Ornaments (1:1 uniform, strictly above y=338, covering (48,114) and (1005,114))
    corner_comp_for_bubble: Optional[Image.Image] = None
    if corner_path:
        c_left_raw, cm, cw = _load_clean_component(corner_path, bg_mode=bg_mode)
        cutout_modes["corner_left"] = cm
        if cw:
            component_warnings.append(f"corner_left: {cw}")
        corner_comp_for_bubble = c_left_raw
        eff_c_max_h = min(int(corner_size), COVER_PENDANT_FORBIDDEN_RECT.y - 4 - mt)
        c_left = _resize_uniform(c_left_raw, int(corner_size), eff_c_max_h)
        if corner_right_path:
            c_right_raw, cm_r, cw_r = _load_clean_component(corner_right_path, bg_mode=bg_mode)
            cutout_modes["corner_right"] = cm_r
            if cw_r:
                component_warnings.append(f"corner_right: {cw_r}")
            c_right = _resize_uniform(c_right_raw, int(corner_size), eff_c_max_h)
        else:
            c_right = c_left.transpose(Image.Transpose.FLIP_LEFT_RIGHT)

        # Anchor L-corners directly to the card top corners (48, 114) and (1005, 114), NOT top_y_anchor,
        # so a tall centered crown (y=8..336) never pulls the corners into mid-air above y=114.
        ideal_ly = REDPACKET_CARD_IN_PENDANT_RECT.y - int(round(c_left.height * 0.14))
        ly = max(mt, min(COVER_PENDANT_FORBIDDEN_RECT.y - 4 - c_left.height, ideal_ly))
        lx = mx
        rx = W - mx - c_right.width
        _safe_alpha_composite(canvas, c_left, lx, ly)
        _safe_alpha_composite(canvas, c_right, rx, ly)
        placed_summary["corner_left_bbox"] = [lx, ly, lx + c_left.width, ly + c_left.height]
        placed_summary["corner_right_bbox"] = [rx, ly, rx + c_right.width, ly + c_right.height]

    # 4. Optional Bottom Ornament (y=1654..1746-mb)
    if bottom_path:
        bot_comp, cm, cw = _load_clean_component(bottom_path, bg_mode=bg_mode)
        cutout_modes["bottom"] = cm
        if cw:
            component_warnings.append(f"bottom: {cw}")
        avail_bh = max(16, H - mb - (COVER_PENDANT_FORBIDDEN_RECT.bottom + 4))
        bot_res = _resize_uniform(bot_comp, W - 2 * mx, avail_bh)
        bx = (W - bot_res.width) // 2
        by = (COVER_PENDANT_FORBIDDEN_RECT.bottom + 4) + (avail_bh - bot_res.height) // 2
        _safe_alpha_composite(canvas, bot_res, bx, by)
        placed_summary["bottom_bbox"] = [bx, by, bx + bot_res.width, by + bot_res.height]

    canvas, cleared = clear_forbidden_rect(canvas, COVER_PENDANT_FORBIDDEN_RECT, feather_px=0)
    info = save_png_under_limit(canvas, Path(out_path), max_bytes=COVER_PENDANT_SAFE_BYTES, preserve_alpha=True)
    info["assembly_mode"] = "modular_1to1"
    info["aspect_distortion_max"] = 1.0
    info["cutout_modes"] = cutout_modes
    info["outer_margin_px"] = {"x": mx, "top": mt, "bottom": mb}
    info["placed"] = placed_summary
    info["cleared_forbidden_pixels"] = cleared
    if component_warnings:
        info["component_warnings"] = component_warnings
        info["raw_input_clipped_errors"] = list(component_warnings)
    info["contact_check"] = check_pendant_contact(canvas, "cover")
    info["clipping_check"] = check_pendant_clipping_defect(canvas, pendant_type="cover")
    info["corner_check"] = check_pendant_corner_coverage(canvas)
    info["top_seating_check"] = check_pendant_top_seating(canvas)
    info["breakout_check"] = check_pendant_breakout_effect(canvas)
    info["passed"] = (
        info["contact_check"]["passed"] and info["clipping_check"]["passed"]
        and info["breakout_check"]["passed"]
        and not component_warnings
        and not info["top_seating_check"].get("error")
        and cleared == 0
    )

    if bubble_out is not None:
        chosen_bubble_src: Optional[Path | str] = bubble_src
        if chosen_bubble_src is None:
            candidates = [p for p in [corner_path, *(side_paths or []), top_path] if p is not None]
            for cand_p in candidates:
                c_img, _, _ = _load_clean_component(cand_p, bg_mode=bg_mode)
                if c_img.width / max(1.0, float(c_img.height)) <= 3.5:
                    chosen_bubble_src = cand_p
                    break
            if chosen_bubble_src is None and candidates:
                chosen_bubble_src = candidates[0]
        if chosen_bubble_src is not None:
            b_res = prepare_pendant_from_raw(
                chosen_bubble_src,
                bubble_out,
                pendant_type="bubble",
                bg_mode=bg_mode,
                layout=bubble_layout,
                bottom_src_path=bubble_bottom_src,
            )
            info["bubble_pendant"] = b_res
            if b_res.get("passed") is False:
                info["passed"] = False

    return info


def export_cover_pendant(
    src_path: Path | str,
    out_path: Path | str,
    auto_clean_forbidden: bool = True,
    feather_px: int = 0,
) -> dict:
    """Export a cover pendant, anchoring off-size artwork across the card top."""
    return _export_pendant(src_path, out_path, "cover", auto_clean_forbidden, feather_px)


def export_bubble_pendant(
    src_path: Path | str,
    out_path: Path | str,
    auto_clean_forbidden: bool = True,
    feather_px: int = 0,
    layout: Literal["bubble_top", "bubble_through", "bubble_wrap"] = "bubble_top",
) -> dict:
    """Export a bubble pendant (480x384), anchoring off-size artwork via top or dual-band layout."""
    return _export_pendant(src_path, out_path, "bubble", auto_clean_forbidden, feather_px, bubble_layout=layout)


def _export_pendant(
    src_path: Path | str,
    out_path: Path | str,
    pendant_type: Literal["cover", "bubble"],
    auto_clean_forbidden: bool,
    feather_px: int,
    bubble_layout: Literal["bubble_top", "bubble_through", "bubble_wrap"] = "bubble_top",
) -> dict:
    src = load_rgba(src_path)
    is_cover = pendant_type == "cover"
    target = COVER_PENDANT_SIZE if is_cover else BUBBLE_PENDANT_SIZE
    if src.width > target[0] and src.width * target[1] == src.height * target[0]:
        src = src.resize(target, Image.Resampling.LANCZOS)
    if src.size != target:
        return prepare_pendant_from_raw(
            src_path, out_path, pendant_type=pendant_type, bg_mode="keep",
            layout="top_center" if is_cover else bubble_layout,
            forbidden_feather_px=feather_px if auto_clean_forbidden else 0,
        )
    cleared = 0
    if auto_clean_forbidden:
        forbidden = COVER_PENDANT_FORBIDDEN_RECT if is_cover else BUBBLE_PENDANT_FORBIDDEN_RECT
        src, cleared = clear_forbidden_rect(src, forbidden, feather_px=feather_px)
    breakout_check = check_pendant_breakout_effect(src, pendant_type=pendant_type)
    if not breakout_check["visible_pixels"]:
        return {
            "passed": False,
            "out_path": str(out_path),
            "cleared_forbidden_pixels": cleared,
            "breakout_check": breakout_check,
            "geometry_error": {"code": "PENDANT_EMPTY", "message": breakout_check["error"]},
        }
    max_bytes = COVER_PENDANT_SAFE_BYTES if is_cover else BUBBLE_PENDANT_SAFE_BYTES
    info = save_png_under_limit(src, Path(out_path), max_bytes=max_bytes, preserve_alpha=True)
    info["cleared_forbidden_pixels"] = cleared
    info["contact_check"] = check_pendant_contact(src, pendant_type)
    info["clipping_check"] = check_pendant_clipping_defect(src, pendant_type=pendant_type)
    info["breakout_check"] = breakout_check
    info["passed"] = info["contact_check"]["passed"] and info["clipping_check"]["passed"] and breakout_check["passed"]
    if not is_cover:
        info["dual_breakout"] = breakout_check.get("dual_breakout", False)
    return info


def _smooth_relay_clear_forbidden(
    image: Image.Image,
    forbidden: Rect,
    feather_px: int = 36,
) -> tuple[Image.Image, int]:
    """
    Zero out alpha inside `forbidden` rect and apply a smoothstep (3t^2 - 2t^3) alpha ramp strictly
    outside the forbidden boundary when foreground pixels actually cross into `forbidden`.
    Clamps horizontal feathering to <=32px so side overlap strictly stays inside the card
    (x=64..96 / x=957..989) and NEVER dims breakout pixels outside x=48 / x=1005.
    """
    arr = np.array(image.convert("RGBA"), dtype=np.uint8)
    sub_alpha = arr[forbidden.y : forbidden.bottom, forbidden.x : forbidden.right, 3]
    cleared_count = int(np.count_nonzero(sub_alpha > 1))
    arr[forbidden.y : forbidden.bottom, forbidden.x : forbidden.right, :] = 0

    if cleared_count > 0 and feather_px > 0:
        h, w = arr.shape[:2]
        fx = float(max(1, min(int(feather_px), 32)))
        fy = float(max(1, min(int(feather_px), 120)))
        ys_grid = np.arange(h, dtype=np.float32)[:, None]
        xs_grid = np.arange(w, dtype=np.float32)[None, :]
        dx = np.maximum(0.0, np.maximum(float(forbidden.x) - xs_grid, xs_grid - float(forbidden.right - 1)))
        dy = np.maximum(0.0, np.maximum(float(forbidden.y) - ys_grid, ys_grid - float(forbidden.bottom - 1)))
        # Normalized elliptical distance so horizontal feather <=32px never leaks past card edge x=48/1005
        nx = np.maximum(0.0, dx - 1.0) / fx
        ny = np.maximum(0.0, dy - 1.0) / fy
        t = np.clip(np.hypot(nx, ny), 0.0, 1.0)
        # Ensure 1px ring immediately outside forbidden is 0 for zero step discontinuity
        t = np.where((dx <= 1.0) & (dy <= 1.0), 0.0, t)
        ramp = t * t * (3.0 - 2.0 * t)
        arr[:, :, 3] = np.clip(arr[:, :, 3].astype(np.float32) * ramp, 0.0, 255.0).astype(np.uint8)
        arr[forbidden.y : forbidden.bottom, forbidden.x : forbidden.right, :] = 0

    return Image.fromarray(arr), cleared_count


def split_layered_shaped_master(
    bg_path: Path | str,
    fg_pendant_path: Path | str,
    out_dir: Path | str,
    prefix: str = "shaped",
    fg_scale: float = 1.0,
    fg_offset: tuple[int, int] = (0, 0),
    fit_mode: Literal["auto", "crop", "extend"] = "auto",
    bg_mode: Literal["auto", "keep", "black", "white", "edge", "chroma_blue", "chroma_green"] = "auto",
    layout: Literal["auto", "top_relay", "full_wrap"] = "auto",
    protrude_ratio: Optional[float] = None,
    seam_feather_px: int = 36,
    corner_path: Optional[Path | str] = None,
    corner_right_path: Optional[Path | str] = None,
    side_paths: Optional[list[Path | str]] = None,
    corner_size: int = 260,
    side_width: int = 84,
    bubble_src: Optional[Path | str] = None,
    bubble_out: Optional[Path | str] = None,
    bubble_layout: Literal["bubble_top", "bubble_through", "bubble_wrap"] = "bubble_top",
    bubble_bottom_src: Optional[Path | str] = None,
    save_master_fg: bool = False,
) -> dict:
    """
    Core "Layered Master -> Seamless Cover + Pendant Layer Relay" Auto-Splitter!
    Supports BOTH top-crossing subjects (half-pendant / half-cover cake or mascot) AND left/right/top
    side-wrapping subjects (`layout="full_wrap"`, e.g., clouds, ribbons, dragon, wings flowing across
    x=48 / x=1005 and y=114 into the main cover):
      - `{prefix}_cover.jpg` (957x1278 <=500KB): background + full pixel-aligned in-card continuation
      - `{prefix}_cover_pendant.png` (1053x1746 <=300KB): outer breakout with smoothstep relay feathering
        strictly inside the card border (horizontal <=32px, vertical <=seam_feather_px), plus optional
        L-corners, side charms, and independent bubble pendant.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    bg_raw = load_rgba(bg_path)
    bg_fitted, bg_fit_meta = _fit_fullbleed_with_guard(bg_raw, COVER_SIZE, fit_mode=fit_mode)
    bg_cover = bg_fitted.convert("RGBA")

    fg_raw_orig = load_rgba(fg_pendant_path)
    cutout_modes: dict[str, str] = {}
    raw_input_clipped_errors: list[str] = []

    is_full_canvas_passthrough = (
        fg_raw_orig.size == COVER_PENDANT_SIZE
        and fg_scale == 1.0
        and fg_offset == (0, 0)
        and protrude_ratio is None
        and layout == "auto"
    )

    if is_full_canvas_passthrough:
        fg_cut, cm = cutout_solid_background(fg_raw_orig, bg_mode=bg_mode)
        cutout_modes["fg"] = cm
        master_fg = fg_cut
    else:
        fg_cut, cm = cutout_solid_background(fg_raw_orig, bg_mode=bg_mode)
        cutout_modes["fg"] = cm
        fg_clip_err = _detect_raw_input_edge_clipping(fg_cut)
        if fg_clip_err:
            raw_input_clipped_errors.append(f"fg: {fg_clip_err}")

        # Trim strictly to visible foreground when cutout ran, protrude_ratio requested, or full_wrap requested
        fg_alpha = np.asarray(fg_cut, dtype=np.uint8)[:, :, 3]
        ys_fg, xs_fg = np.where(fg_alpha > 15)
        if len(xs_fg) > 0 and (protrude_ratio is not None or layout == "full_wrap" or not cm.endswith("keep")):
            fg_work = fg_cut.crop((int(xs_fg.min()), int(ys_fg.min()), int(xs_fg.max()) + 1, int(ys_fg.max()) + 1))
        else:
            fg_work = fg_cut

        master_fg = Image.new("RGBA", COVER_PENDANT_SIZE, (0, 0, 0, 0))
        max_w = COVER_PENDANT_SIZE[0] - 2 * COVER_PENDANT_OUTER_MARGIN_X
        max_h = COVER_PENDANT_SIZE[1] - COVER_PENDANT_OUTER_MARGIN_TOP - COVER_PENDANT_OUTER_MARGIN_BOTTOM
        card_top = REDPACKET_CARD_IN_PENDANT_RECT.y
        top_budget = card_top - COVER_PENDANT_OUTER_MARGIN_TOP  # 104px above card top

        eff_layout = layout
        if eff_layout == "auto" and protrude_ratio is not None:
            eff_layout = "top_relay"

        if eff_layout == "full_wrap":
            # Span top + left + right across card borders (x=12..1041, y=10..1200) while keeping above red flap
            wrap_max_h = min(max_h, 1192)  # stops cleanly above WeChat red bottom flap y=1202
            fit_sc = min(max_w / max(1.0, float(fg_work.width)), wrap_max_h / max(1.0, float(fg_work.height))) * fg_scale
            target_w = max(2, min(max_w, int(round(fg_work.width * fit_sc))))
            target_h = max(2, min(max_h, int(round(fg_work.height * fit_sc))))
            fg_resized = (
                fg_work.resize((target_w, target_h), Image.Resampling.LANCZOS)
                if (target_w, target_h) != fg_work.size
                else fg_work
            )
            default_py = COVER_PENDANT_OUTER_MARGIN_TOP
        elif eff_layout == "top_relay" or protrude_ratio is not None:
            pr = max(0.15, min(0.75, float(protrude_ratio if protrude_ratio is not None else 0.35)))
            natural_h = int(round((top_budget / pr) * fg_scale))
            natural_h = max(48, min(max_h, natural_h))
            sc = natural_h / max(1.0, float(fg_work.height))
            target_w = max(2, int(round(fg_work.width * sc)))
            target_h = max(2, int(round(fg_work.height * sc)))
            if target_w > max_w:
                fit_w = max_w / float(target_w)
                target_w = max(2, int(round(target_w * fit_w)))
                target_h = max(2, int(round(target_h * fit_w)))
            fg_resized = (
                fg_work.resize((target_w, target_h), Image.Resampling.LANCZOS)
                if (target_w, target_h) != fg_work.size
                else fg_work
            )
            default_py = int(round(card_top - target_h * pr))
        else:
            target_w = max(1, int(round(fg_work.width * fg_scale)))
            target_h = max(1, int(round(fg_work.height * fg_scale)))
            if target_w > max_w or target_h > max_h:
                fit_sc = min(max_w / float(target_w), max_h / float(target_h))
                target_w = max(2, int(round(target_w * fit_sc)))
                target_h = max(2, int(round(target_h * fit_sc)))
            fg_resized = (
                fg_work.resize((target_w, target_h), Image.Resampling.LANCZOS)
                if (target_w, target_h) != fg_work.size
                else fg_work
            )
            default_py = 24
            visible_bbox = fg_resized.getchannel("A").point(lambda a: 255 if a > 45 else 0).getbbox()
            if visible_bbox:
                visible_height = visible_bbox[3] - visible_bbox[1]
                overlap = min(24, max(1, visible_height - 18))
                default_py = max(default_py, card_top + overlap - visible_bbox[3])

        px = max(
            COVER_PENDANT_OUTER_MARGIN_X,
            min(
                COVER_PENDANT_SIZE[0] - COVER_PENDANT_OUTER_MARGIN_X - target_w,
                (COVER_PENDANT_SIZE[0] - target_w) // 2 + fg_offset[0],
            ),
        )
        py = max(
            COVER_PENDANT_OUTER_MARGIN_TOP,
            min(
                COVER_PENDANT_SIZE[1] - COVER_PENDANT_OUTER_MARGIN_BOTTOM - target_h,
                default_py + fg_offset[1],
            ),
        )
        _safe_alpha_composite(master_fg, fg_resized, px, py)

    fg_in_cover = master_fg.crop(COVER_IN_PENDANT_RECT.box)
    merged_cover = Image.alpha_composite(bg_cover, fg_in_cover)
    cover_out = out_dir / f"{prefix}_cover.jpg"
    cover_info = save_jpeg_under_limit(merged_cover, cover_out, max_bytes=COVER_SAFE_BYTES)
    cover_info.update(bg_fit_meta)
    cover_info["edge_clipping_check"] = check_fullbleed_edge_clipping(merged_cover, asset_type="cover")

    # Check whether the lower continuation baked onto cover intrudes into WeChat white text band (y=250..465)
    fg_cov_a = np.asarray(fg_in_cover, dtype=np.uint8)[:, :, 3]
    tb = COVER_SAFE_TEXT_BAND
    text_band_cov_pct = round(float(np.mean(fg_cov_a[tb.y : tb.bottom, tb.x : tb.right] > 45)) * 100.0, 1)
    text_zone_warning: Optional[str] = None
    if text_band_cov_pct >= 12.0:
        text_zone_warning = (
            f"跨界主体下半部进入封面顶部白色昵称/祝福语区 (y=250..465，覆盖 {text_band_cov_pct}%)，"
            "请确认文字区对比度清晰，必要时调大 `--protrude-ratio`（如 0.38..0.48）或调小 `--scale`。"
        )
    cover_info["text_zone_check"] = {
        "text_band_fg_pct": text_band_cov_pct,
        "warning": text_zone_warning,
    }

    # Check whether fg attempts to relay pixels inside WeChat's lower red bottom-flap zone (y_pendant >= 1202)
    mfg_alpha = np.asarray(master_fg, dtype=np.uint8)[:, :, 3]
    flap_y = REDPACKET_CARD_IN_PENDANT_RECT.y + COVER_BOTTOM_FLAP_ZONE.y  # 114 + 1088 = 1202
    lower_flap_crossed = int(
        np.count_nonzero(
            mfg_alpha[flap_y : COVER_PENDANT_FORBIDDEN_RECT.bottom, COVER_PENDANT_FORBIDDEN_RECT.x : COVER_PENDANT_FORBIDDEN_RECT.right] > 45
        )
    )
    lower_flap_relay_warning: Optional[str] = None
    if lower_flap_crossed >= 200:
        lower_flap_relay_warning = (
            f"检测到前景在微信底部原生红盖区（y≥{flap_y}，共 {lower_flap_crossed}px）跨入中央禁区："
            "该区域主封面会被微信原生红盖遮挡，无法与主图无缝接力！建议左右联动图案收束在 y=114..1200（红盖上方），"
            "红盖两侧下段装饰请改用 `--side` 独立收在 86px 合法侧边通道内。"
        )

    # Relay handoff: zero forbidden center and smoothly feather strictly inside the card border
    pendant_clean, cleared_px = _smooth_relay_clear_forbidden(
        master_fg, COVER_PENDANT_FORBIDDEN_RECT, feather_px=max(0, int(seam_feather_px))
    )

    # Optional modular L-corners & side ornaments composited cleanly on top of the relayed pendant
    W, H = COVER_PENDANT_SIZE
    mx, mt, mb = COVER_PENDANT_OUTER_MARGIN_X, COVER_PENDANT_OUTER_MARGIN_TOP, COVER_PENDANT_OUTER_MARGIN_BOTTOM
    frame_placed: dict[str, Any] = {}
    if side_paths:
        side_comps: list[Image.Image] = []
        eff_sw = min(84, max(24, int(side_width)))
        for idx, sp in enumerate(side_paths):
            comp, cm_s, cw_s = _load_clean_component(sp, bg_mode=bg_mode)
            cutout_modes[f"side_{idx}"] = cm_s
            if cw_s:
                raw_input_clipped_errors.append(f"side_{idx}: {cw_s}")
            side_comps.append(_resize_uniform(comp, eff_sw, 260))
        y_cur = 352
        y_limit = 1644
        step_idx = 0
        placed_sides = 0
        while y_cur < y_limit:
            u = side_comps[step_idx % len(side_comps)]
            if y_cur + u.height > y_limit:
                break
            lx = mx + max(0, (86 - u.width) // 2)
            _safe_alpha_composite(pendant_clean, u, lx, y_cur)
            u_r = u.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            rx = (W - mx - 86) + max(0, (86 - u_r.width) // 2)
            _safe_alpha_composite(pendant_clean, u_r, rx, y_cur)
            y_cur += u.height + 16
            step_idx += 1
            placed_sides += 1
        frame_placed["side_count_per_edge"] = placed_sides

    if corner_path:
        c_left_raw, cm_c, cw_c = _load_clean_component(corner_path, bg_mode=bg_mode)
        cutout_modes["corner_left"] = cm_c
        if cw_c:
            raw_input_clipped_errors.append(f"corner_left: {cw_c}")
        eff_c_max_h = min(int(corner_size), COVER_PENDANT_FORBIDDEN_RECT.y - 4 - mt)
        c_left = _resize_uniform(c_left_raw, int(corner_size), eff_c_max_h)
        if corner_right_path:
            c_right_raw, cm_cr, cw_cr = _load_clean_component(corner_right_path, bg_mode=bg_mode)
            cutout_modes["corner_right"] = cm_cr
            if cw_cr:
                raw_input_clipped_errors.append(f"corner_right: {cw_cr}")
            c_right = _resize_uniform(c_right_raw, int(corner_size), eff_c_max_h)
        else:
            c_right = c_left.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        ideal_ly = REDPACKET_CARD_IN_PENDANT_RECT.y - int(round(c_left.height * 0.14))
        ly = max(mt, min(COVER_PENDANT_FORBIDDEN_RECT.y - 4 - c_left.height, ideal_ly))
        _safe_alpha_composite(pendant_clean, c_left, mx, ly)
        _safe_alpha_composite(pendant_clean, c_right, W - mx - c_right.width, ly)
        frame_placed["corner_left_bbox"] = [mx, ly, mx + c_left.width, ly + c_left.height]
        frame_placed["corner_right_bbox"] = [W - mx - c_right.width, ly, W - mx, ly + c_right.height]

    if side_paths or corner_path:
        pendant_clean, _ = clear_forbidden_rect(pendant_clean, COVER_PENDANT_FORBIDDEN_RECT, feather_px=0)

    pendant_out = out_dir / f"{prefix}_cover_pendant.png"
    pendant_info = save_png_under_limit(
        pendant_clean, pendant_out, max_bytes=COVER_PENDANT_SAFE_BYTES, preserve_alpha=True
    )
    pendant_info["cutout_modes"] = cutout_modes
    pendant_info["cleared_forbidden_pixels"] = cleared_px
    pendant_info["seam_feather_px"] = seam_feather_px if cleared_px > 0 else 0
    if frame_placed:
        pendant_info["placed"] = frame_placed
    if raw_input_clipped_errors:
        pendant_info["raw_input_clipped_errors"] = raw_input_clipped_errors
    pendant_info["contact_check"] = check_pendant_contact(pendant_clean, "cover")
    pendant_info["clipping_check"] = check_pendant_clipping_defect(pendant_clean, pendant_type="cover")
    pendant_info["corner_check"] = check_pendant_corner_coverage(pendant_clean)
    pendant_info["top_seating_check"] = check_pendant_top_seating(pendant_clean)
    pendant_info["breakout_check"] = check_pendant_breakout_effect(pendant_clean)
    pendant_info["passed"] = (
        pendant_info["contact_check"]["passed"] and pendant_info["clipping_check"]["passed"]
        and pendant_info["breakout_check"]["passed"]
        and not raw_input_clipped_errors
        and not pendant_info["top_seating_check"].get("error")
    )

    # Measure seamless relay split stats (top + left + right)
    mfg_bbox = Image.fromarray(mfg_alpha > 45).getbbox()
    card = REDPACKET_CARD_IN_PENDANT_RECT
    protrude_px = max(0, card.y - mfg_bbox[1]) if mfg_bbox else 0
    in_cover_px = max(0, mfg_bbox[3] - card.y) if mfg_bbox else 0
    left_protrude_px = max(0, card.x - mfg_bbox[0]) if mfg_bbox else 0
    right_protrude_px = max(0, mfg_bbox[2] - card.right) if mfg_bbox else 0
    side_linked_left = bool(
        np.count_nonzero((mfg_alpha[card.y : flap_y, card.x - 4 : card.x] > 45) & (mfg_alpha[card.y : flap_y, card.x : card.x + 4] > 45)) > 40
    )
    side_linked_right = bool(
        np.count_nonzero((mfg_alpha[card.y : flap_y, card.right - 4 : card.right] > 45) & (mfg_alpha[card.y : flap_y, card.right : card.right + 4] > 45)) > 40
    )
    relay_meta: dict[str, Any] = {
        "linked_cover_pendant": True,
        "layout": layout,
        "protrude_above_card_px": protrude_px,
        "continue_into_cover_px": in_cover_px,
        "left_protrude_px": left_protrude_px,
        "right_protrude_px": right_protrude_px,
        "side_linked_left": side_linked_left,
        "side_linked_right": side_linked_right,
        "crossed_forbidden_relay": cleared_px > 0,
        "seam_feather_px": seam_feather_px if cleared_px > 0 else 0,
        "seam_feather_side_px": min(seam_feather_px, 32) if cleared_px > 0 else 0,
    }
    if lower_flap_relay_warning:
        relay_meta["lower_flap_relay_warning"] = lower_flap_relay_warning
    if cleared_px > 0 or side_linked_left or side_linked_right:
        safe_motions = (
            "`halo_breath` / `sparkle_breathe` / `firework_burst` / `gold_explosion`"
            if (side_linked_left or side_linked_right)
            else "`halo_breath` / `sparkle_breathe` / `ribbon_wave` / `firework_burst`"
        )
        relay_meta["animation_hint"] = (
            "该挂件与主封面呈无缝跨界图层接力：禁止对挂件施加刚体位移动效（float/swing/bounce_peek/pulse 会撕裂接缝），"
            f"也禁止对主封面使用 `living-cover` 扭动；动态化请选无位移/锚定模式 {safe_motions} 搭配底图稳固的 `quick-video`。"
        )

    out_payload: dict[str, Any] = {
        "passed": bool(pendant_info["passed"]),
        "relay": relay_meta,
        "cover": cover_info,
        "cover_pendant": pendant_info,
    }
    if save_master_fg:
        fg_master_out = out_dir / f"{prefix}_fg_master_1053x1746.png"
        master_fg.save(fg_master_out)
        bg_master, _ = _fit_fullbleed_with_guard(bg_raw, (2880, 3840), fit_mode=fit_mode)
        merged = Image.alpha_composite(bg_master.convert("RGBA"), fg_in_cover.resize(bg_master.size, Image.Resampling.LANCZOS))
        merged.save(out_dir / f"{prefix}_relay_master.png")
        out_payload["fg_master_1053x1746"] = str(fg_master_out)

    if bubble_out is not None:
        chosen_bubble_src = bubble_src
        if chosen_bubble_src is None and bubble_layout == "bubble_through":
            chosen_bubble_src = fg_pendant_path
        elif chosen_bubble_src is None:
            for cand_p in [p for p in [corner_path, *(side_paths or []), fg_pendant_path] if p is not None]:
                c_img, _, _ = _load_clean_component(cand_p, bg_mode=bg_mode)
                if c_img.width / max(1.0, float(c_img.height)) <= 3.5:
                    chosen_bubble_src = cand_p
                    break
        if chosen_bubble_src is not None:
            b_res = prepare_pendant_from_raw(
                chosen_bubble_src,
                bubble_out,
                pendant_type="bubble",
                bg_mode=bg_mode,
                layout=bubble_layout,
                bottom_src_path=bubble_bottom_src,
            )
            out_payload["bubble_pendant"] = b_res
            if b_res.get("passed") is False:
                out_payload["passed"] = False

    return out_payload


def _draw_dashed_rect(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    outline: tuple[int, int, int, int],
    width: int = 3,
    dash: int = 16,
    gap: int = 10,
) -> None:
    x0, y0, x1, y1 = box
    step = dash + gap
    for x in range(x0, x1, step):
        draw.line([(x, y0), (min(x + dash, x1), y0)], fill=outline, width=width)
        draw.line([(x, y1), (min(x + dash, x1), y1)], fill=outline, width=width)
    for y in range(y0, y1, step):
        draw.line([(x0, y), (x0, min(y + dash, y1))], fill=outline, width=width)
        draw.line([(x1, y), (x1, min(y + dash, y1))], fill=outline, width=width)


def _draw_dashed_hline(
    draw: ImageDraw.ImageDraw,
    x0: int,
    x1: int,
    y: int,
    fill: tuple[int, int, int, int],
    width: int = 2,
    dash: int = 14,
    gap: int = 10,
) -> None:
    step = dash + gap
    for x in range(x0, x1, step):
        draw.line([(x, y), (min(x + dash, x1), y)], fill=fill, width=width)


def generate_alignment_guides(out_dir: Path = GUIDES_DIR) -> list[str]:
    """Generate visual alignment & safe-zone blueprint PNGs for Cover, Cover Pendant, Bubble Pendant, and Story."""
    out_dir.mkdir(parents=True, exist_ok=True)
    f_title = load_font(28)
    f_small = load_font(20)
    generated = []

    # 1. Cover Safe-Zone Guide (957 x 1278) — calibrated to 2026 official open-packet PSD UI
    g1 = Image.new("RGBA", COVER_SIZE, (250, 246, 240, 255))
    d1 = ImageDraw.Draw(g1)
    d1.rectangle(COVER_TOP_OVERLAY.draw_box, fill=(255, 190, 90, 85), outline=(220, 120, 20, 220), width=3)
    d1.rectangle(COVER_SAFE_SUBJECT.draw_box, fill=(60, 185, 110, 65), outline=(30, 150, 80, 255), width=4)
    d1.rectangle(COVER_SAFE_TEXT_BAND.draw_box, outline=(40, 110, 220, 220), width=2)
    d1.rectangle(COVER_BOTTOM_FLAP_ZONE.draw_box, fill=(220, 60, 60, 75), outline=(190, 40, 40, 220), width=3)
    # Horizontal safe inset lines (x=76..881) keeping discrete decorative motifs away from left/right edges
    d1.line([(COVER_HORIZONTAL_SAFE_INSET, 0), (COVER_HORIZONTAL_SAFE_INSET, COVER_SIZE[1])], fill=(24, 140, 190, 200), width=2)
    d1.line([(COVER_SIZE[0] - COVER_HORIZONTAL_SAFE_INSET, 0), (COVER_SIZE[0] - COVER_HORIZONTAL_SAFE_INSET, COVER_SIZE[1])], fill=(24, 140, 190, 200), width=2)
    ocx, ocy = COVER_OPEN_BUTTON_CENTER
    orad = COVER_OPEN_BUTTON_RADIUS
    d1.ellipse((ocx - orad, ocy - orad, ocx + orad, ocy + orad), fill=(235, 185, 95, 175), outline=(160, 100, 30, 255), width=4)

    d1.text((478, 130), "顶部环境延伸区 (y=0~468, 占 36.6%)\n实机头像/昵称/祝福语位于 y=250~465\n【禁放人脸与花哨高光，保持净面衬白字】", font=f_title, fill=(140, 70, 0, 255), anchor="mm", align="center")
    d1.text((478, 644), "主视觉中心 · 表情与动作清楚", font=f_title, fill=(15, 110, 55, 255), anchor="mm")
    d1.text((478, 888), "主视觉黄金全露出区\n(y=468~1088, 占 37%~85%)\n独立装饰图案收进 x=76~881，底纹铺满四边", font=f_title, fill=(15, 110, 55, 255), anchor="mm", align="center")
    d1.text((478, 1225), "2026实机“開”按钮圆心\n(y=1258 / 98.4%, r=149px)\n借位圆环/旋钮严格对齐此处", font=f_small, fill=(100, 45, 5, 255), anchor="mm", align="center")

    p1 = out_dir / "guide_cover_957x1278.png"
    g1.save(p1)
    generated.append(str(p1))

    # 2. Cover Pendant Guide (1053 x 1746) — includes top-corner anti-gap & outer non-clipping boundary!
    g2 = Image.new("RGBA", COVER_PENDANT_SIZE, (210, 236, 255, 160))
    d2 = ImageDraw.Draw(g2)
    d2.rounded_rectangle(REDPACKET_CARD_IN_PENDANT_RECT.draw_box, radius=32, outline=(210, 60, 60, 230), width=4)
    d2.rectangle(COVER_IN_PENDANT_RECT.draw_box, outline=(60, 120, 200, 180), width=2)
    d2.rectangle(COVER_PENDANT_FORBIDDEN_RECT.draw_box, fill=(255, 150, 90, 210), outline=(200, 60, 10, 255), width=4)
    # Outer non-clipping safe boundary (x=12..1041, y=10..1734)
    d2.rectangle(
        (
            COVER_PENDANT_OUTER_MARGIN_X,
            COVER_PENDANT_OUTER_MARGIN_TOP,
            COVER_PENDANT_SIZE[0] - 1 - COVER_PENDANT_OUTER_MARGIN_X,
            COVER_PENDANT_SIZE[1] - 1 - COVER_PENDANT_OUTER_MARGIN_BOTTOM,
        ),
        outline=(20, 155, 95, 235),
        width=3,
    )
    # Mark the two card top corners (48,114) and (1005,114) to prevent bare-corner arch artifacts
    d2.rectangle((28, 94, 148, 214), fill=(255, 60, 140, 80), outline=(220, 20, 100, 240), width=3)
    d2.rectangle((905, 94, 1025, 214), fill=(255, 60, 140, 80), outline=(220, 20, 100, 240), width=3)

    d2.text((526, 56), "顶部破框出界区 (y=0~114) | 绿框内(x=12..1041, y=10..1734)绘制完整闭环，严禁外边被裁切！", font=f_small, fill=(10, 75, 150, 255), anchor="mm")
    d2.text((526, 235), "挂件顶部衔接编辑区 (y=114~342)\n【防露角铁律】若做拱形/三面框，必须用实体角饰/羽翼完全包住左右品红方角！", font=f_small, fill=(150, 15, 70, 255), anchor="mm", align="center")
    d2.text((526, 980), "【官方挂件不可编辑禁区】\nx=96~957, y=342~1650 (861×1308 px)\n\n导出挂件时此区域必须 100% 纯透明 (Alpha=0)\n否则上传后台直接报错拦截！\n(左右各留 96px 可编辑边\n侧饰须收在绿框 x=12..1041 内完整收口)", font=f_title, fill=(130, 35, 0, 255), anchor="mm", align="center")
    d2.text((526, 1674), "底部挂件可编辑区 (y=1650~1734，外留 12px 防底边切平)", font=f_small, fill=(10, 75, 150, 255), anchor="mm")

    p2 = out_dir / "guide_cover_pendant_1053x1746.png"
    g2.save(p2)
    generated.append(str(p2))

    # 3. Bubble Pendant Guide (480 x 384) — zero text clipping, paired with 750x384 bubble at x=258..738
    f_b15 = load_font(15)
    f_b13 = load_font(13)
    g3 = Image.new("RGBA", BUBBLE_PENDANT_SIZE, (210, 236, 255, 180))
    d3 = ImageDraw.Draw(g3)
    d3.line([(0, 60), (480, 60)], fill=(230, 130, 30, 220), width=2)
    d3.line([(0, 324), (480, 324)], fill=(230, 130, 30, 220), width=2)
    d3.rectangle(
        (
            BUBBLE_PENDANT_OUTER_MARGIN_X,
            BUBBLE_PENDANT_OUTER_MARGIN_TOP,
            BUBBLE_PENDANT_SIZE[0] - 1 - BUBBLE_PENDANT_OUTER_MARGIN_X,
            BUBBLE_PENDANT_SIZE[1] - 1 - BUBBLE_PENDANT_OUTER_MARGIN_TOP,
        ),
        outline=(20, 155, 95, 230),
        width=2,
    )
    d3.rectangle(BUBBLE_PENDANT_FORBIDDEN_RECT.draw_box, fill=(255, 165, 95, 225), outline=(200, 70, 10, 255), width=3)
    d3.text((240, 26), "气泡顶部挂件区 (y=4~96, 跨气泡顶边y=60)", font=f_b15, fill=(10, 80, 150, 255), anchor="mm")
    d3.text((240, 46), "收在绿框 x=14..466 防切边 | 对应 750x384 气泡 x=258..738", font=f_b13, fill=(20, 110, 75, 255), anchor="mm")
    d3.text((240, 204), "【不可编辑禁区 y=96~312 (216px)】\n必须 100% 透明 (Alpha=0)\n建议用 `hb.py bubble-link-guide` 对位主封面顺势破框", font=f_b15, fill=(135, 35, 0, 255), anchor="mm", align="center")
    d3.text((240, 352), "气泡底部挂件区 (y=312~380, 跨气泡底边y=324)", font=f_b15, fill=(10, 80, 150, 255), anchor="mm")

    p3 = out_dir / "guide_bubble_pendant_480x384.png"
    g3.save(p3)
    generated.append(str(p3))

    # 4. Cover Story Guide (750 x 1250) — calibrated 1:1 to true iOS collapse (top 19.7% hidden, arc 45.4%)
    sw, sh = STORY_IMAGE_SIZE
    g4 = Image.new("RGBA", STORY_IMAGE_SIZE, (250, 246, 240, 255))
    d4 = ImageDraw.Draw(g4)
    sy_20 = int(round(sh * 0.197))                   # 246 (19.7% top scroll reveal)
    sy_26 = int(round(sh * 0.26))                    # 325 (26% head top start)
    sy_28 = int(round(sh * 0.28))                    # 350 (28% status bar / Dynamic Island bottom)
    sy_32 = int(round(sh * 0.32))                    # 400 (32% eyes/mouth zone start)
    sy_48 = int(round(sh * 0.48))                    # 600 (48% eyes/mouth zone end)
    sy_72 = int(round(sh * 0.72))                    # 900 (72% core stage bottom)
    sy_79 = int(round(sh * 0.787))                   # 984 (78.7% collapsed arc bottom)
    sy_88 = int(round(sh * 0.88))                    # 1100 (88% attribution start)
    sy_95 = int(round(sh * 0.95))                    # 1188 (95% attribution end)

    d4.rectangle((0, 0, sw - 1, sy_20), fill=(80, 165, 235, 75), outline=(30, 115, 200, 225), width=3)
    d4.rectangle((0, sy_20, sw - 1, sy_28), fill=(255, 190, 90, 90), outline=(220, 120, 20, 225), width=3)
    d4.rectangle((0, sy_28, sw - 1, sy_72), fill=(60, 185, 110, 70), outline=(30, 150, 80, 255), width=3)
    d4.rectangle((0, sy_72, sw - 1, sy_79), fill=(235, 185, 70, 80), outline=(185, 130, 20, 225), width=3)
    d4.rectangle((0, sy_79, sw - 1, sh - 1), fill=(195, 55, 65, 80), outline=(175, 40, 50, 230), width=3)

    _draw_dashed_hline(d4, STORY_HORIZONTAL_SAFE_INSET, sw - STORY_HORIZONTAL_SAFE_INSET, sy_26, fill=(20, 130, 65, 210), width=2)
    _draw_dashed_hline(d4, STORY_HORIZONTAL_SAFE_INSET, sw - STORY_HORIZONTAL_SAFE_INSET, sy_32, fill=(135, 45, 210, 210), width=2)
    _draw_dashed_hline(d4, STORY_HORIZONTAL_SAFE_INSET, sw - STORY_HORIZONTAL_SAFE_INSET, sy_48, fill=(135, 45, 210, 210), width=2)
    _draw_dashed_hline(d4, STORY_HORIZONTAL_SAFE_INSET, sw - STORY_HORIZONTAL_SAFE_INSET, sy_88, fill=(155, 30, 50, 210), width=2)
    _draw_dashed_hline(d4, STORY_HORIZONTAL_SAFE_INSET, sw - STORY_HORIZONTAL_SAFE_INSET, sy_95, fill=(155, 30, 50, 210), width=2)

    # Horizontal safe inset lines (x=60..690, 8% margin each side)
    d4.line([(STORY_HORIZONTAL_SAFE_INSET, 0), (STORY_HORIZONTAL_SAFE_INSET, sh)], fill=(24, 140, 190, 210), width=2)
    d4.line([(sw - STORY_HORIZONTAL_SAFE_INSET, 0), (sw - STORY_HORIZONTAL_SAFE_INSET, sh)], fill=(24, 140, 190, 210), width=2)

    f_s22 = load_font(22)
    f_s18 = load_font(18)
    d4.text((sw // 2, sy_20 // 2), "0–19.7% 下拉顶幕彩蛋区 (y=0~246)\n未下拉时隐藏于顶部，下拉全屏完整展开天空/云霞/彩虹", font=f_s22, fill=(15, 85, 165, 255), anchor="mm", align="center")
    d4.text((sw // 2, (sy_20 + sy_28) // 2), "19.7–28.0% 未下拉顶部留白带 (y=246~350)\n(全屏无黑框遮挡 · 推荐头顶自 26% 起防贴顶)", font=f_s18, fill=(140, 70, 0, 255), anchor="mm", align="center")
    d4.text((sw // 2, (sy_32 + sy_48) // 2), "32–48% 眼嘴核心区 (y=400~600)\n【未下拉首屏黄金视觉中心 · 处于中上部】", font=f_s22, fill=(105, 30, 175, 255), anchor="mm", align="center")
    d4.text((sw // 2, (sy_48 + sy_72) // 2), "28.0–72.0% 未下拉首屏主舞台 (y=350~900)\n主角色/道具/姿态饱满呈现，前景收在 x=60~690", font=f_s22, fill=(15, 110, 55, 255), anchor="mm", align="center")
    d4.text((sw // 2, (sy_72 + sy_79) // 2), "72.0–78.7% 未下拉弧底与下拉提示胶囊区 (y=900~984)", font=f_s18, fill=(135, 85, 10, 255), anchor="mm")
    d4.text((sw // 2, (sy_79 + sy_88) // 2), "78.7–100% 下拉底幕展开区 (y=984~1250)", font=f_s18, fill=(135, 25, 35, 255), anchor="mm")
    d4.text((sw // 2, (sy_88 + sy_95) // 2), "88–95% 弧底上方居中品牌名区（预留纯背景）", font=f_s18, fill=(155, 25, 45, 255), anchor="mm")

    p4 = out_dir / "guide_story_750x1250.png"
    g4.save(p4)
    generated.append(str(p4))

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
    "guofeng",
    "minimal_elegant",
    "cyber_edm",
    "cute_healing",
)

PROMPT_STYLE_PRESETS: dict[str, dict[str, str]] = {
    "standard": {
        "label": "经典构图",
        "default_colors": "朱砂红、流光暖金与柔和米白点缀",
        "cover_extra": (
            "1. 主体放置在画面黄金全露出区（纵向 38%~82% 高度区间），神态符合主题；\n"
            "2. 画面顶部上方 37% 区域保持干净柔和的纯色或微弱光晕渐变，不放复杂物体，方便衬托浅色昵称与祝福语；\n"
            "3. 画面下方 85%~100% 区域自然延续背景纹理直达画布最底边（系统底部弧线与圆形按钮中心位于 98.4% 处，勿在此处放人脸）；"
        ),
        "pendant_extra": (
            "跨坐在红包顶沿中段的立体破框主体（如角色探头与耳朵/帽饰），不画切过左右顶角的裸露孤立弧门，底部与矩形顶边自然贴合"
        ),
        "video_extra": (
            "固定机位，画面充满生机与节日爆发力：主角开心眨眼、欢快挥手招财，背景中漫天 3D 立体金箔与暖金光斑由远及近扑面飞扬闪烁，"
            "一道柔和的流金光波划过主体，首尾动作衔接自然形成无缝循环。"
        ),
    },
    "guofeng": {
        "label": "东方国风 / 宋韵工笔烫金",
        "default_colors": "传统朱砂红、古法鎏金、远山黛青与温润宣纸米白",
        "cover_extra": (
            "1. 【东方美学工笔/新中式构图】：采用细腻工笔线描、绢帛或宣纸肌理搭配古法局部烫金工艺，色泽雅致温润；\n"
            "2. 画面顶部 37% 保持沉静统一的朱砂或远山黛青留白与极微暗纹（不堆砌繁复花纹），确保顶部微信白色文字高反差清晰；\n"
            "3. 核心主体与祥云/花枝/瑞兽安排在纵向 38%~82% 黄金区，线条与衣袂飘带保留呼吸感，下端自然延伸至底边避开 98.4%「開」字圆心；"
        ),
        "pendant_extra": (
            "与主图同源工笔烫金风格的东方祥云顶冠、对称折枝花鸟或云纹 L 形转角与独立侧边卷草小单元（可用 assemble-pendant 1:1 无畸变拼装，或 split-shaped 与主图连体跨界接力）"
        ),
        "video_extra": (
            "固定机位，古法流金细粉沿工笔衣袂与花枝缓缓升腾飘浮，暖润宣纸微光流转闪烁，主角神态端庄微动，首尾丝滑无缝循环。"
        ),
    },
    "minimal_elegant": {
        "label": "极简素雅 / 克制高定留白",
        "default_colors": "正朱砂红、微暖宣纸白、深墨黛或哑光香槟金",
        "cover_extra": (
            "1. 【少即是多的克制高定留白】：整幅画面至少保留 45% 以上纯净负空间与细腻特种纸/丝绸肌理，绝不塞满繁杂装饰；\n"
            "2. 顶部 37% 完全纯净平整，让微信白色昵称与祝福语宛如高定烫银印刷般高级清晰；\n"
            "3. 唯一点睛主体或极简线条/书法意象稳落于黄金视窗区，色彩低饱和或纯正单色统御全局，底部留白平稳承托「開」按钮；"
        ),
        "pendant_extra": (
            "极度克制的哑光金属微雕角饰、极简流线祥云眉饰或轻盈细枝挂件（若追求极致纯净，也可在蓝图中直接关闭挂件以保留素雅轮廓）"
        ),
        "video_extra": (
            "固定机位，一道柔和克制的哑光香槟金呼吸光晕缓缓拂过纸墨肌理，极少许细微金尘如呼吸般明灭，整体沉静稳重、首尾无缝循环。"
        ),
    },
    "cyber_edm": {
        "label": "潮流电音 / 赛博霓虹狂欢",
        "default_colors": "深午夜电光紫蓝、高饱和赛博青、电音品红与炽热霓虹金",
        "cover_extra": (
            "1. 【赛博电音派对高能舞台】：以深邃午夜电光紫蓝/暗黑舞台打底，主体自带高反差冷暖双色霓虹轮廓光（青蓝+洋红）与激光光束氛围；\n"
            "2. 画面顶部 37% 保持深邃干净的暗夜紫蓝天空（仅边角微弱光斑散景），让微信白色文字高反差跳脱而出；\n"
            "3. 核心主体聚焦于纵向 38%~82%，可结合声波光环、霓虹耳机/光效道具，底边延伸科技网格或舞台光线波纹直达画布底沿；"
        ),
        "pendant_extra": (
            "高对比霓虹光环顶冠、对称赛博激光羽翼或程序化三面霓虹烟花（纯黑底方便 `--bg-mode black` 无灰边抠出发光渐变），两顶角饱满包覆零露方角"
        ),
        "video_extra": (
            "固定机位，高能赛博霓虹轮廓光随节拍脉冲流转，激光束与霓虹光粒由深处朝前景高速律动穿行，主体动感稳固不糊脸，首尾无缝循环。"
        ),
    },
    "cute_healing": {
        "label": "萌趣治愈 / 手绘暖心绘本",
        "default_colors": "蜜桃奶油白、暖阳杏黄、珊瑚柔红与柔和奶咖点缀",
        "cover_extra": (
            "1. 【温暖手绘绘本治愈感】：柔和粉蜡/水彩颗粒质感或圆润 Q 萌画风，角色比例圆润可爱、眼神温柔有感染力；\n"
            "2. 顶部 37% 为柔和干净的奶油暖阳/浅珊瑚渐层背景，无杂乱笔触遮挡顶部白色昵称与祝福语；\n"
            "3. 核心互动小场景置于纵向 38%~82% 黄金露出区（可向右透出窗偏移留出好表情），底部地面/毯子纹理顺滑延伸直达底沿；"
        ),
        "pendant_extra": (
            "软萌可爱的顶部跨坐小爪/小花环/毛绒云朵挂件（轮廓圆润闭合、四周留白充足，压住顶边 y=114 不留黑缝）"
        ),
        "video_extra": (
            "固定机位，温暖细碎的小星光与柔美奶油光斑轻轻漂浮，主体轻柔呼吸眨眼，氛围温馨治愈、首尾丝滑无缝循环。"
        ),
    },
    "packaging": {
        "label": "实物/零食包装破框拟态",
        "default_colors": "高饱和复古红白包装纸色、酥脆暖金与奶油米白",
        "cover_extra": (
            "1. 【实物包装拟态构图（严禁上下重复双主角！）】：将整张 3:4 满画幅画面设计为一件真实、有纸纹褶皱与棚拍高光的立体实物包装正面（如复古脆薯纸袋、零食袋、盲盒/扭蛋机机身）（采用原创插画/卡通化虚拟包装表现，避免直接放真实在售商品实拍图或未授权品牌包装），袋身保持极简高辨识包装图形，绝不在袋身上重复画第二个主角；\n"
            "2. 画面顶部 37% 保持包装袋上部干净简洁的净色纸面或机顶盖，方便清晰衬托顶部白色昵称与祝福语；\n"
            "3. 包装中下部（纵向 86%~100% 居中圆心 98.4% 处）预留平整简洁的借位区或柔和外圈装饰，让系统圆形按钮自然借位成「包装封口贴 / 扭蛋旋钮」，绝不自己画按钮或任何文字；\n"
            "4. 包装褶皱、条纹或机台底纹自然延续到画布最底边。"
        ),
        "pendant_extra": (
            "从包装袋顶部开口大幅拔地而起、冲破顶沿的唯一巨型高立体感核心主体（如厚实酥脆的立体零食主角 + 放射状脆薯条，或从扭蛋顶盖蹦出的萌宠），造型饱满立体、跨坐顶边中段绝不裸露奇怪方角"
        ),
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
        "video_extra": (
            "固定机位，棚拍主光束与高光流金扫光斜掠过 3D 立体表面，细腻轮廓光呼吸闪烁、主体微微弹性律动，景深光斑缓缓浮动，首尾无缝循环。"
        ),
    },
}

# Each medium carries the same emotional beat through a different visible action.
_IMPACT_BY_STYLE = {
    "standard": "选择最能传情的关键一刻，前景大弧线托起主角，远处小形呼应。",
    "guofeng": "以笔势和浓淡拉开远近，主形沿一条清晰曲线展开，次要线条收向焦点。",
    "minimal_elegant": "让一条有方向的线和一处精确的明暗反差引导视线，用留白烘托主体。",
    "cyber_edm": "抓住全场同拍跃起的瞬间，舞台光束从背后扇形打开，近景节拍斜冲向观者。",
    "cute_healing": "用姿态的倾斜和柔软细节的起伏传递情绪，让圆润的前景从画里探出来。",
    "packaging": "抓住造型展开的一刻，翻开的两侧形成导线，近大远小的礼物向前涌出。",
    "obsidian_gold": "深暗舞台里，一束暖金沿上升轮廓迸亮，大小错落的金色弧面突出强烈的明暗反差。",
    "peek_interact": "定格突然探身打招呼的瞬间，身体斜倾，近处伸出的动作和身后弹起的小物反向呼应。",
    "night_firework": "光花在主形背后错层绽放，暖光反照主体，最亮的轮廓围住关键动作。",
    "angel_wings": "抓住两翼带起主角向上腾飞的一拍，两侧羽片由密到疏，前后错位打开。",
    "dreamy_3d": "借低机位表现主形轻快腾空，近景圆弧前探，后方层叠形体沿跃起轨迹散开。",
    "studio_3d": "用近大远小的透视让招牌动作伸向镜头，柔亮轮廓勾出腾跃姿势，背后造型跟着弹起。",
}


_AESTHETIC_PROMPT_HINTS: dict[str, str] = {
    "guofeng": "东方构图，借虚实与线条节奏传情，顶部对比柔和",
    "minimal_elegant": "极简素雅高定气质，大面积克制留白与高级纸墨肌理，构图干净克制不堆砌",
    "cyber_edm": "潮流电音派对与赛博霓虹狂欢氛围，强烈冷暖霓虹轮廓光、能量光环与高反差舞台纵深",
    "cute_healing": "软萌治愈系温暖氛围，圆润可爱的角色神态、柔和暖光与治愈细节",
    "luxury_dark_gold": "暗黑鎏金史诗级高对比光影，深邃暗调打底衬托锐利金属雕塑高光与神圣体积光",
    "playful_creative": "趣味脑洞创意互动玩法（虚拟包装/展示窗/借位机关构思），色彩明快有网感与高停滑率",
    "reference_lock": "严格锁定参考图原有的视觉风格、色彩体系、笔触材质与主角五官服饰特征",
}

_CRAFT_PROMPT_HINTS: dict[str, str] = {
    "illustration_2d": "高精度 2D 艺术插画/手绘笔触，线条清晰流畅、色彩通透有层次",
    "render_3d": "Octane / C4D 离线光线追踪级 3D 立体渲染，45° 柔光箱三点布光、清晰轮廓光与真实材质反射（非廉价低模）",
    "physical_craft": "逼真实体手工微缩工艺质感（立体剪纸叠层/织锦刺绣/软陶羊毛毡/特种纸压纹），有真实物理阴影厚度",
    "pixel_typography": "精良 16-bit 像素点阵或现代主义平面构成，边界锐利不糊边、几何秩序感强",
    "photography": "电影感专业棚拍艺术摄影风格，柔美大光圈景深虚化、真实自然肤质/毛发纹理与通透光影",
    "reference_lock": "忠实延续参考图本身的画面工艺与渲染媒介质感",
}

_COMPOSITION_PROMPT_HINTS: dict[str, str] = {
    "hero": "视觉重心自然平衡，主体和环境之间有明确的动作或视线联系",
    "golden_window": "指定右窗联动时可自然偏右，保持主角醒目和动作完整",
    "open_button_interact": "底部纵向 86%–100%（圆心 y=98.4%）预留浅金环槽/封口贴/旋钮造型以借位承载微信原生「開」字按钮（切勿自绘「開」字）",
    "minimal_zen": "强化负空间与极简视觉呼吸感，顶部 37% 完全纯净，主体克制居中偏下呈现",
    "calligraphy_hero": "主图有机融入保风格手写/烫金艺术字祝愿（避开顶部 y=250..465 与底部弧线），保留字形笔画清晰与内孔干净",
}

_PENDANT_LAYOUT_HINTS: dict[str, str] = {
    "top_relay": "采用顶部跨界连体（`split-shaped --layout top_relay`）：底图只画纯净氛围背景不重复画主角，前景在纯净黑/白底完整生成后于 y=114 跨界接力",
    "three_sided_modular": "采用三面模块化 1:1 拼装（`assemble-pendant`）：请分别生成 1:1 顶冠、左上实心 L 形包角与 3:4 侧边小单元（切勿强行画整张压扁三面框）",
    "full_wrap_relay": "采用顶+左右三面跨界连体包裹（`split-shaped --layout full_wrap`）：左右飘带/云翼跨 x=48/1005 接力主图且收束在红盖 y=1202 上方，红盖下段用 `--side` 收在 86px 通道",
    "top_center": "采用顶部跨坐扒边独立挂件（`prep-pendant --layout top_center`）：主体紧凑跨坐 y=114 顶边中段，向上探出 40–90px",
    "wings_wrap": "采用对称双翼包角（`prep-pendant --layout wings_wrap`）：双翼厚实羽肩必须完全包覆卡片左上 (48,114) 与右上 (1005,114) 两硬方角",
    "firework_burst": "采用暗夜纯程序化真烟花（`animate-pendant none --motion firework_burst`）：禁止 AI 生成静态弧形顶部烟花，交由脚本程序化双出",
    "none": "本次设计选择纯净普通封面（不做封面挂件），可跳过封面挂件生图步骤",
}

_STORY_MODE_HINTS: dict[str, str] = {
    "dual_scene_video": "以已定型的 A1 主视觉图为参考图，串行生成 3:5 双幕五段式故事图并转视频（支持有声卡点）",
    "dual_scene_image": "以已定型的 A1 主视觉图为参考图，串行生成 3:5 双幕五段式高清静态故事图（≤300KB）",
    "brand_story_video": "围绕品牌/IP 策划 3:5 竖屏叙事微片（≤15s、≤10MB，严格禁用任何诱导操作界面与假按钮）",
    "gallery_images": "最多准备 5 张 750×1250 统一画风叙事图构成画廊，每张均严格避开诱导按钮与二维码",
    "none": "本次设计不做封面故事，可跳过封面故事生图步骤",
}


def build_gpt_layered_prompts(
    mascot_desc: str,
    theme_desc: str = "主题创作",
    color_palette: Optional[str] = None,
    style: Optional[str] = None,
    *,
    detail: str = "",
    story_beat: str = "",
    scene: str = "",
    movement: str = "",
    extension: str = "",
    aesthetic: Optional[str] = None,
    craft: Optional[str] = None,
    composition: Optional[str] = None,
    pendant_layout: Optional[str] = None,
    bubble_layout: Optional[str] = None,
    story_mode: Optional[str] = None,
    has_reference: bool = False,
    emotion: str = "",
    style_brief: str = "",
) -> dict[str, str]:
    """Generate anti-UI-pollution, anti-corner-gap, safe-zone-compliant prompts for full-suite cover creation."""
    from .art_direction import bubble_prompt, compose_prompts, story_prompt
    if style in (None, "open") or style_brief.strip():
        direction = style_brief.strip() or "。".join(filter(None, (
            _AESTHETIC_PROMPT_HINTS.get(aesthetic or ""), _CRAFT_PROMPT_HINTS.get(craft or ""))))
        prompts = compose_prompts(mascot_desc, theme_desc, color_palette,
                               style_brief=direction, emotion=emotion, scene=scene,
                               movement=movement, extension=extension, has_reference=has_reference,
                               bubble_layout=bubble_layout, detail=detail, story_beat=story_beat)
        if pendant_layout == "three_sided_modular":
            prompts["2_封面挂件"] += (
                "分别输出三个完整透明元件，四周留透明余量。pendant_top.png 为顶部主件，"
                "pendant_corner.png 为左上转角，pendant_side.png 为可沿侧边延展的独立竖向单元。"
                "拼装后顶部、左侧、右侧都要越过卡片边缘，侧件向下延伸，不能只做两个顶角。"
            )
        return prompts
    preset = PROMPT_STYLE_PRESETS.get(style)
    if preset is None:
        raise ValueError(f"未知风格预设: {style}，可选: {', '.join(PROMPT_STYLE_PRESETS.keys())}")

    intent = emotion.strip() or "从主题、动作和参考图提炼一种明确情绪"
    palette = color_palette or ("按表达意图和参考图决定配色" if emotion or has_reference else preset["default_colors"])
    style_tag = f"（风格范式：{preset['label']}）" if style != "standard" else ""

    axis_notes: list[str] = []
    if aesthetic:
        hint = _AESTHETIC_PROMPT_HINTS.get(aesthetic)
        if hint:
            axis_notes.append(f"- 审美气质（{aesthetic}）：{hint}")
    if craft:
        hint = _CRAFT_PROMPT_HINTS.get(craft)
        if hint:
            axis_notes.append(f"- 画面工艺（{craft}）：{hint}")
    if composition:
        hint = _COMPOSITION_PROMPT_HINTS.get(composition)
        if hint:
            axis_notes.append(f"- 主图构图（{composition}）：{hint}")
    if has_reference:
        axis_notes.append(
            "- 【参考图锁风与 A1 定妆锚点】：仅在获得对应授权后将参考图传入生图工具，先验收完整 A1，再串行生成其余关联图层！"
        )

    axis_block = ("\n【画风与构图】：\n" + "\n".join(axis_notes)) if axis_notes else ""
    pendant_mode_note = (
        f"\n【指定封面挂件方案（{pendant_layout}）】：{_PENDANT_LAYOUT_HINTS[pendant_layout]}"
        if pendant_layout and pendant_layout in _PENDANT_LAYOUT_HINTS
        else ""
    )
    story_mode_note = (
        f"\n【指定封面故事形态（{story_mode}）】：{_STORY_MODE_HINTS[story_mode]}"
        if story_mode and story_mode in _STORY_MODE_HINTS
        else ""
    )

    prompts = {
        "1_普通/视频底图_AI提示词 (支持附参考图)": (
            f"请严格保持参考图中角色的五官、配色与造型特征一致，绘制一张原生 3:4 2880×3840 或更高分辨率竖版全画幅主题原画{style_tag}（非手机界面、非卡片mockup）。\n"
            f"【画面内容】：{mascot_desc}，整体氛围为「{theme_desc}」，主色调采用「{palette}」。{axis_block}\n"
            f"【严格构图与留白约束（已校准 2026 官方像素坐标）】：\n"
            f"{preset['cover_extra']}\n"
            f"4. 【左右零裁切完整构图铁律】：底色氛围自然铺满画布四边，但所有独立前景图案（角色肢体/耳朵/祥云/花枝/两侧装饰）必须完整收束在左右 ≥8% 安全留白以内，严禁贴左右边缘画半朵云、半只角或被画布切平的装饰！\n"
            f"【绝对禁止】：禁止出现任何文字、字母、水印、圆角边框、内嵌画框、底部弧线分割、圆形按钮、“开”字、手机界面、二维码、商品实物直拍硬广、促销价格、小程序码、条形码、微信号/联系方式、截屏状态栏、鼠标手/光标、播放按钮或指引箭头，画面必须无边框铺满四边。"
        ),
        "2_异形封面挂件组件_AI提示词 (透明底PNG，用于合成破框效果)": (
            f"请严格参考主画面风格，生成【纯透明/纯黑单色孤立背景】的破框装饰组件{style_tag}。\n"
            f"【画面内容】：{preset['pendant_extra']}（主体设定：{mascot_desc}；风格：{theme_desc}；配色：{palette}）。{pendant_mode_note}\n"
            f"【先定裁切线再生图 · 防穿帮与零畸变铁律】：\n"
            f"1. 【三面/云纹/花边框首选「模块化 1:1 零畸变元件组」】：微信官方侧边合法通道单侧最大仅 96px（扣除外边距约 86px / 占画宽 8.2%），直接生成整张 2:3 宽边三面框必被压扁或切半！请按裁切线直接独立生成 4 枚正常比例、轮廓 100% 闭合的元件，再用 `hb.py assemble-pendant --top ... --corner ... --side ... --bubble-out ... --bg-mode auto`（实心插画用 edge，发光特效用 black）1:1 等比拼装：\n"
            f"   - (a) 立体顶冠（1:1 或 4:3，四周留白 ≥15%）：画有纵深的蛋糕顶冠、立体蝴蝶结或立体祥云拱冠，主体饱满，中段下缘平稳闭合；避免细扁平直横条和下缘悬空的陡峭倒 V 尖拱。\n"
            f"   - (b) 左上包角元件（1:1 正方，四周留白 ≥12%）：呈实心紧密 L 形包住左上角（云叶间严禁夹出封闭黑洞），向右/向下自然收细衔接；\n"
            f"   - (c) 侧边独立小单元（3:4 竖图 1~2 款，四周留白 ≥18%）：单枚比例自然正常、上下左右轮廓 100% 闭合的小云纹/花纹单元（绝非切平的半朵云或预压瘦长条）。\n"
            f"2. 顶冠或探头萌宠须有立体纵深，排版后主体明确向上探出卡片顶边 `y=114` 达 40–90px，下缘稳压顶边且无黑缝；若做整框须用 9:16 竖图且单侧边宽 ≤8.5%（压缩比 ≤1.15×，超标将被脚本拦截）；\n"
            f"3. 严禁与主封面重复画两个一模一样的主角大头（遵循“一体破框”或“叙事分工”原则）；\n"
            f"4. 背景 100% 纯净无脏边，禁止包含任何文字、矩形外框或手机按钮。"
        ),
        "3_气泡挂件": bubble_prompt(bubble_layout, palette),
        "4_封面故事竖屏插画_AI提示词 (3:5竖图，750x1250详情页展示)": (
            f"请保持已锁定 A1 主视觉参考图中角色形象一致，绘制一张原生 3:5 2304×3840 或更高分辨率竖版全景故事感双幕插画{style_tag}。\n"
            f"【画面内容】：延续主图情绪（{intent}），{mascot_desc}置身于富有故事感与纵深感的「{theme_desc}」完整场景中，主色调呼应「{palette}」，光影层次丰富。{story_mode_note}\n"
            f"【双幕五段式无黑框全屏黄金构图（已校准 2026 折叠态 + 下拉展开态）】：\n"
            f"1. **0%–19.7%（顶部 20% 下拉顶幕彩蛋区）**：绘制绚丽天空、飞檐、祥云、彩虹或飘散彩蛋——微信未下拉时此区自动隐藏在屏外，用户下拉全屏后完整丝滑揭示（实机顶部全屏展开，无黑框遮挡）；\n"
            f"2. **19.7%–28.0%（未下拉顶部柔和留白带）**：保持轻盈通透的背景延伸（天空/云海/渐层），**推荐主角头顶从 26%–30%（y=325..375）开始**，避免未下拉时主角顶边贴死屏幕最上沿；\n"
            f"3. **26%–72%（未下拉首屏核心主舞台）**：将主角**眼嘴五官落在 32%–48% 黄金视窗**，全身道具与互动姿态饱满铺展至 `~72%`（左右独立图案收在 ≥8%–10% 安全留白 `x=60..690` 以内），确保未下拉第一眼即饱满完整且不被底弧 `72%–78.7%` 处的 `⌄` 胶囊压脸；\n"
            f"4. **78.7%–100%（下拉底幕展开与品牌名区）**：自然铺设花草/台阶/地景氛围底纹至画布底边，在 `88%–95%` 居中留出相对均匀暗润/柔美底纹衬托白色品牌简称，绝不把核心图案硬切在画布边缘。\n"
            f"【绝对禁止（微信官方封面故事红线）】：严禁出现任何诱导用户操作的元素——包括手机/电脑截屏、状态栏、聊天界面、录屏边框、鼠标指针/鼠标手、手指点击图标、播放按钮/三角形播放键、进度条、指引箭头、假按钮框、“点击/关注/长按/领取”引导文案；同时严禁出现二维码、小程序码、条形码、微信号/联系方式、商品实物直拍硬广、促销文案、水印或未授权第三方 Logo。"
        ),
        "5_即梦Seedance_可灵Kling_3秒无缝循环视频提示词 (首帧=尾帧=定稿封面图)": (
            f"固定机位，镜头主体位置稳定不偏移裁切（locked static camera framing）。"
            f"{style_tag}情绪与动作意图：{intent}。按定稿设计一次可辨的主体动作，从起势、关键姿态到自然回环，环境延迟跟随，保持主体造型、边界与接缝稳定。画面保持纯艺术动态，严禁出现播放按钮、进度条、鼠标光标、指引箭头、手机录屏边框或水印。"
        ),
        "6_按蓝图制作与验收": (
            "只制作蓝图选定的模块。分层时严格复现 A1 的表情、动势、比例和空间。"
            "主体运动需干净背景 cover_bg.png 和独立透明主体 subject.png（3D 用 subject_3d.png）。"
            "连体边框固定在底层。动态先播放预览，核对主体动作、循环与首帧，静态只核对定稿。"
        ),
    }

    # A complete composition for approval, even when production uses separate 3D layers.
    framing = _COMPOSITION_PROMPT_HINTS.get(composition or "hero", "")
    scale = ""
    if composition in (None, "hero"):
        scale = "用轮廓、方向和明暗形成一个焦点，主体尺度服从表达意图。"
    medium = _CRAFT_PROMPT_HINTS.get(craft or "", preset["label"])
    mood = _AESTHETIC_PROMPT_HINTS.get(aesthetic or "", theme_desc) if not has_reference else "延续参考图"
    if has_reference:
        medium = "以所附参考图的造型、配色和媒介为准"
    elif craft == "physical_craft":
        medium = "层叠剪纸，以镂空花纹、清晰切边、纸层间真实投影表现体积" if aesthetic == "guofeng" else medium
    elif craft == "render_3d" and aesthetic == "cute_healing":
        medium = "收藏级毛绒玩偶，细密卷毛、透亮眼神、暖金轮廓光，哑光绒面与亮面细节形成反差"
    elif craft == "illustration_2d" and aesthetic == "cute_healing":
        medium = "手绘水粉绘本，大块明暗塑形，保留干刷飞白、纸纹和柔软暖色腮红"
    impact = _IMPACT_BY_STYLE[style]
    if has_reference or composition == "minimal_zen":
        impact = ("保留原有造型，沿动作方向放大近景、拉开节奏，用轮廓传达情绪。"
                  if has_reference else _IMPACT_BY_STYLE["minimal_elegant"])
    lettering = "仅保留指定书法字样" if composition == "calligraphy_hero" else "无文字"
    prompts = {"A1_主封面完整效果图": (
        f"3:4 竖版满幅原画（至少 2880×3840），{theme_desc}，{mascot_desc}。{medium}。{mood}。"
        f"{palette + '。' if not has_reference or style_brief else ''}{framing}。{scale}"
        f"表达意图：{intent}。定格最有张力的一拍。{impact}"
        "有角色时让视线、表情与肢体重心共同传情；纯物象用方向、疏密与明暗传情。动作幅度服从情绪。"
        "场景、道具、背景和主角统一媒介。节日只提供场景语境，装饰依据已选画风和用户要求，"
        "背景靠材质与空间延续动作，避免重复纹样抢走焦点。"
        "一处强焦点，近景引导视线，中景动作最清晰，远景顺势展开并减弱对比，缩小仍有冲击力。"
        "顶部约37%保留低对比的环境层次，中央衬白字，两侧以同源形状承接动势，避免空白断层。"
        "关键表情和动作放在画高38%至82%，独立图案左右各留8%，底部自然延伸。"
        f"{lettering}，无按钮、边框、水印或界面。"
    ), **prompts}

    if detail.strip():
        prompts["A1_主封面完整效果图"] += f"缩小后仍须看清{detail.strip()}。"
    if story_beat.strip() and story_mode != "none":
        story_key = next(key for key in prompts if key.startswith("4_"))
        prompts[story_key] = story_prompt(style_tag, palette, story_beat)

    subject_guide = preset.get("subject_extra")
    if not subject_guide and craft == "render_3d":
        subject_guide = PROMPT_STYLE_PRESETS["studio_3d"]["subject_extra"]

    if subject_guide:
        prompts["1b_独立3D主体_纯色幕棚拍提示词 (配合 living-cover 3D光效与整机动效)"] = (
            f"严格复现定稿 A1 的表情、姿态、透视与动作张力，保持与底幕一致的视觉风格与配色（{palette}），绘制独立 3D 主体：{mascot_desc}（主题：{theme_desc}）。\n"
            f"{subject_guide}\n"
            f"【生成后一步合成为带 3D 轮廓光/扫光/景深视差的动态封面】：\n"
            f"`uv run scripts/hb.py living-cover --bg <1_纯底幕图> --subject <1b_纯色幕3D主体> --out build/my_cover_video.mp4 --static-out build/my_cover.jpg --motion wiggle_bounce --lighting studio_rim`"
        )
    return prompts
