"""
Motion & Video Operations for WeChat Red Packet Covers (V1.2 Explosive Engine):
1. Zero-AE Programmatic 24fps Transparent Pendant Sequence Generator (`animate-pendant`)
   - Classic rigid presets: float | swing | pulse | float_sparkle | bounce_peek | sparkle_breathe | elastic_swing
   - V1.2 Explosive & Non-Rigid presets:
     * wing_flap: Non-rigid bilinear mesh warp driving natural undulating twin-wing flapping + wingtip stardust
     * firework_burst: True timeline-evolving full-width + 3-sided continuous silk firework bursts
     * gold_explosion: 3D outward-erupting golden foil & spark burst paired with elastic hero impact pulse
2. External Rive / AE Sequence Frame Processor (`pack-sequence`, supports `--fix-rive-1px`)
3. FFmpeg Compliant Video Transcoder (`transcode-video`)
4. Quick Static-to-Looping-MP4 Cover Generator (`quick-video`)
   - Classic subtle presets: gold_bokeh | gold_sweep | firework_glow | breathing_rim
   - V1.2 High-Impact Explosive presets:
     * burst_gold: 3D perspective camera-rushing golden foil & coin rain + volumetric god rays + shockwave
     * firework_blast: Full-screen continuous silky multi-ring fireworks + ambient relighting (rock-steady base)
     * angel_radiance: High-saturation divine golden god rays + anamorphic flare + swirling sacred feather dust
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from fractions import Fraction
from io import BytesIO
import json
import math
from pathlib import Path
import shutil
import subprocess
import tempfile
from typing import Literal, Optional
import zipfile

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

from .image_ops import (
    _detect_raw_input_edge_clipping,
    _fit_fullbleed_with_guard,
    clear_forbidden_rect,
    cutout_solid_background,
    load_rgba,
    quantize_pil_rgba,
    save_jpeg_under_limit,
    save_png_under_limit,
)
from .specs import (
    COVER_IN_PENDANT_RECT,
    COVER_PENDANT_FORBIDDEN_RECT,
    COVER_PENDANT_SAFE_BYTES,
    COVER_PENDANT_SEQ_MAX_ZIP_BYTES,
    COVER_PENDANT_SIZE,
    COVER_SAFE_BYTES,
    COVER_SEQ_MAX_ZIP_BYTES,
    COVER_SIZE,
    COVER_VIDEO_SPEC, HD_COVER_SIZE, HD_COVER_FPS, HD_COVER_TARGET_KBPS, HD_SAFE_BYTES,
    SEQ_FPS,
    SEQ_MAX_FRAMES,
    SEQ_MIN_FRAMES,
    STORY_VIDEO_SPEC,
)

PendantMotion = Literal[
    "float",
    "swing",
    "pulse",
    "float_sparkle",
    "bounce_peek",
    "sparkle_breathe",
    "elastic_swing",
    "wing_flap",
    "firework_burst",
    "gold_explosion",
    "ribbon_wave",
    "plain_wave",
    "halo_breath",
]
PENDANT_MOTION_CHOICES: tuple[str, ...] = (
    "float",
    "swing",
    "pulse",
    "float_sparkle",
    "bounce_peek",
    "sparkle_breathe",
    "elastic_swing",
    "wing_flap",
    "firework_burst",
    "gold_explosion",
    "ribbon_wave",
    "plain_wave",
    "halo_breath",
)

QuickVideoPreset = Literal[
    "ambient_light",
    "gold_bokeh",
    "gold_sweep",
    "firework_glow",
    "breathing_rim",
    "burst_gold",
    "firework_blast",
    "angel_radiance",
    "studio_3d_sweep",
]
QUICK_VIDEO_PRESET_CHOICES: tuple[str, ...] = (
    "ambient_light",
    "gold_bokeh",
    "gold_sweep",
    "firework_glow",
    "breathing_rim",
    "burst_gold",
    "firework_blast",
    "angel_radiance",
    "studio_3d_sweep",
)

LivingMotion = Literal["wiggle_bounce", "float_breath", "excited_shimmy", "swing_hop"]
LIVING_MOTION_CHOICES: tuple[str, ...] = (
    "wiggle_bounce",
    "float_breath",
    "excited_shimmy",
    "swing_hop",
)

LivingLighting = Literal["warm_gold", "studio_rim", "cyber_neon", "dreamy_halo", "none"]
LIVING_LIGHTING_CHOICES: tuple[str, ...] = (
    "warm_gold",
    "studio_rim",
    "cyber_neon",
    "dreamy_halo",
    "none",
)


def _draw_sparkles(
    canvas: Image.Image,
    t_norm: float,
    anchors: list[tuple[int, int, int]],
    palette: tuple[tuple[int, int, int], ...] = ((255, 240, 175), (255, 218, 128)),
    soft_halo: bool = True,
) -> None:
    """Draw festive 4-point sparkles with soft glow halos in the editable pendant zones."""
    glow_layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0)) if soft_halo else None
    glow_draw = ImageDraw.Draw(glow_layer) if glow_layer is not None else None
    star_draw = ImageDraw.Draw(canvas)

    for idx, (cx, cy, max_r) in enumerate(anchors):
        phase = (t_norm + idx * 0.23) % 1.0
        strength = 0.5 * (1.0 + math.sin(2.0 * math.pi * phase))
        pulse = strength**1.5
        r = int(round(max_r * (0.28 + 0.72 * pulse)))
        alpha = int(round(40 + 210 * pulse))
        if r < 2:
            continue
        rgb = palette[idx % len(palette)]
        if glow_draw is not None:
            hr = int(round(r * 1.45))
            glow_draw.ellipse(
                (cx - hr, cy - hr, cx + hr, cy + hr),
                fill=(rgb[0], rgb[1], rgb[2], int(alpha * 0.38)),
            )
        inner = max(1, r // 4)
        pts = [
            (cx, cy - r),
            (cx + inner, cy - inner),
            (cx + r, cy),
            (cx + inner, cy + inner),
            (cx, cy + r),
            (cx - inner, cy + inner),
            (cx - r, cy),
            (cx - inner, cy - inner),
        ]
        star_draw.polygon(pts, fill=(rgb[0], rgb[1], rgb[2], alpha))
        core_r = max(1, r // 5)
        star_draw.ellipse(
            (cx - core_r, cy - core_r, cx + core_r, cy + core_r),
            fill=(255, 255, 245, min(255, alpha + 25)),
        )

    if glow_layer is not None:
        glow_blurred = glow_layer.filter(ImageFilter.GaussianBlur(radius=5))
        combined = Image.alpha_composite(glow_blurred, canvas)
        canvas.paste(combined)


def _composite_clipped(target: Image.Image, src: Image.Image, dest_x: int, dest_y: int) -> None:
    """Safely alpha-composite src onto target at any (possibly negative) integer offset."""
    tw, th = target.size
    sw, sh = src.size
    src_x0 = max(0, -dest_x)
    src_y0 = max(0, -dest_y)
    dst_x0 = max(0, dest_x)
    dst_y0 = max(0, dest_y)
    copy_w = min(sw - src_x0, tw - dst_x0)
    copy_h = min(sh - src_y0, th - dst_y0)
    if copy_w <= 0 or copy_h <= 0:
        return
    if src_x0 == 0 and src_y0 == 0 and copy_w == sw and copy_h == sh:
        target.alpha_composite(src, dest=(dst_x0, dst_y0))
    else:
        cropped = src.crop((src_x0, src_y0, src_x0 + copy_w, src_y0 + copy_h))
        target.alpha_composite(cropped, dest=(dst_x0, dst_y0))


def _render_transformed_pendant(
    base_img: Image.Image,
    scale_x: float = 1.0,
    scale_y: float = 1.0,
    angle_deg: float = 0.0,
    dx: float = 0.0,
    dy: float = 0.0,
    pivot_x: float = 526.5,
    pivot_y: float = 340.0,
) -> Image.Image:
    """Transform base pendant around (pivot_x, pivot_y) with optional squash/stretch + rotation + shift."""
    angle = math.radians(angle_deg)
    cos_a, sin_a = math.cos(angle), math.sin(angle)
    a, b = cos_a / scale_x, -sin_a / scale_x
    d, e = sin_a / scale_y, cos_a / scale_y
    x, y = pivot_x + dx, pivot_y + dy
    # Sample the affine warp on a 2x grid in premultiplied alpha.
    return base_img.convert("RGBa").transform(
        (2 * base_img.width, 2 * base_img.height),
        Image.Transform.AFFINE,
        (a/2, b/2, pivot_x - a*x - b*y, d/2, e/2, pivot_y - d*x - e*y),
        resample=Image.Resampling.BICUBIC,
    ).resize(base_img.size, Image.Resampling.LANCZOS).convert("RGBA")


def _pendant_motion_limit(
    bbox: tuple[int, int, int, int],
    pivot_x: float,
    pivot_y: float,
    max_shift: float,
    max_angle: float,
    max_growth: float,
) -> float:
    """Bound the combined scale, rotation and translation from the original silhouette."""
    left, top, right, bottom = bbox
    w, h = COVER_PENDANT_SIZE
    # Leave space for the bicubic filter footprint as well as the transformed pixels.
    avail_l, avail_r = left - 6, w - right - 6
    avail_u, avail_d = top - 6, h - bottom - 6
    rx = max(abs(left - pivot_x), abs(right - pivot_x))
    ry = max(abs(top - pivot_y), abs(bottom - pivot_y))
    rot = math.radians(abs(max_angle)) * (1.0 + max_growth)
    reach_x = max_growth * rx + rot * ry
    reach_y = max_growth * ry + rot * rx + abs(max_shift)
    limits = [1.0]
    for margin, reach in ((avail_l, reach_x), (avail_r, reach_x), (avail_u, reach_y), (avail_d, reach_y)):
        if reach > 0.0:
            limits.append(max(0.0, margin) / reach)
    return min(limits)


def _bilinear_sample_rgba(src_arr: np.ndarray, map_x: np.ndarray, map_y: np.ndarray) -> np.ndarray:
    """Fast vectorized bilinear RGBA sampler with transparent out-of-bounds clamping."""
    h, w, _ = src_arr.shape
    valid = (map_x >= 0.0) & (map_x <= w - 1) & (map_y >= 0.0) & (map_y <= h - 1)
    mx = np.clip(map_x, 0.0, w - 1)
    my = np.clip(map_y, 0.0, h - 1)

    x0 = np.floor(mx).astype(np.int32)
    y0 = np.floor(my).astype(np.int32)
    x1 = np.minimum(x0 + 1, w - 1)
    y1 = np.minimum(y0 + 1, h - 1)

    wx = (mx - x0)[:, :, None]
    wy = (my - y0)[:, :, None]

    c00 = src_arr[y0, x0]
    c10 = src_arr[y0, x1]
    c01 = src_arr[y1, x0]
    c11 = src_arr[y1, x1]

    out = (
        c00 * (1.0 - wx) * (1.0 - wy)
        + c10 * wx * (1.0 - wy)
        + c01 * (1.0 - wx) * wy
        + c11 * wx * wy
    )
    out = np.where(valid[:, :, None], out, 0.0)
    return out


def _warp_wing_flap_frame(
    base_f: np.ndarray,
    gx: np.ndarray,
    gy: np.ndarray,
    rx: np.ndarray,
    sign_x: np.ndarray,
    theta: float,
    amplitude_px: float,
) -> Image.Image:
    """
    Pure-script non-rigid bilinear mesh warp for realistic twin angel-wing flapping:
    - Center spine/halo stays anchored while left & right wings undulate with smooth phase lag from root to tip
    - Subtle 3D foreshortening as wings sweep forward/back + golden luminous shimmer at full wing expansion
    """
    # Phase lag from shoulder (rx=0) to outer wingtip (rx=1) creates fluid feather wave motion!
    flap_amp = max(14.0, amplitude_px * 3.4)
    phase = np.float32(theta) - np.float32(1.25) * rx
    wave = np.sin(phase)
    # Secondary gentle ripple along lower wing feathers
    vert_weight = np.clip(0.55 + 0.55 * (gy / np.float32(1450.0)), 0.5, 1.15)
    wing_env = np.power(rx, np.float32(1.38))

    # Inverse displacement: where to sample in source for each destination pixel
    disp_y = np.float32(flap_amp) * wing_env * vert_weight * wave
    # Gentle 3D horizontal contraction/expansion during stroke
    disp_x = sign_x * np.float32(22.0) * np.power(rx, np.float32(1.55)) * np.cos(phase)

    # Outer-canvas boundary damping so wingtips never clip off x=0/W-1 or y=0/H-1 during peak flap
    h, w, _ = base_f.shape
    guard_x = np.clip(np.minimum(gx, np.float32(w - 1) - gx) / np.float32(36.0), 0.0, 1.0)
    guard_y = np.clip(np.minimum(gy, np.float32(h - 1) - gy) / np.float32(28.0), 0.0, 1.0)
    disp_x = disp_x * guard_x
    disp_y = disp_y * guard_y

    map_x = gx - disp_x
    map_y = gy - disp_y

    warped = _bilinear_sample_rgba(base_f, map_x, map_y)

    # Dynamic divine golden shimmer pulsing at peak wing spread
    glow_boost = np.float32(1.0 + 0.16 * max(0.0, math.sin(theta)))
    warped[:, :, 0] = np.clip(warped[:, :, 0] * glow_boost, 0.0, 255.0)
    warped[:, :, 1] = np.clip(warped[:, :, 1] * (np.float32(1.0) + (glow_boost - np.float32(1.0)) * np.float32(0.86)), 0.0, 255.0)
    warped[:, :, 2] = np.clip(warped[:, :, 2] * (np.float32(1.0) + (glow_boost - np.float32(1.0)) * np.float32(0.45)), 0.0, 255.0)

    return Image.fromarray(np.clip(warped + 0.5, 0, 255).astype(np.uint8))


def _stamp_rgba_glow_dot(
    buf: np.ndarray,
    cx: float,
    cy: float,
    radius: float,
    rgb: tuple[float, float, float],
    alpha_peak: float,
) -> None:
    """Additive-screen stamp a luminous particle directly into RGBA float32 (H, W, 4) pendant buffer."""
    if alpha_peak <= 0.02 or radius < 1.2:
        return
    h, w, _ = buf.shape
    pad = int(math.ceil(radius * 2.1))
    x0 = max(0, int(cx) - pad)
    x1 = min(w, int(cx) + pad + 1)
    y0 = max(0, int(cy) - pad)
    y1 = min(h, int(cy) + pad + 1)
    if x0 >= x1 or y0 >= y1:
        return
    xs = np.arange(x0, x1, dtype=np.float32) - np.float32(cx)
    ys = np.arange(y0, y1, dtype=np.float32) - np.float32(cy)
    dist2 = xs[None, :] ** 2 + ys[:, None] ** 2
    sigma2 = np.float32((radius * 0.58) ** 2)
    w_fall = np.exp(-dist2 / (2.0 * sigma2))
    a_add = np.clip(w_fall * np.float32(alpha_peak), 0.0, 1.0)

    # Blend brightly into transparent RGBA canvas
    dst_a = buf[y0:y1, x0:x1, 3]
    out_a = 1.0 - (1.0 - dst_a) * (1.0 - a_add)
    for ch in range(3):
        buf[y0:y1, x0:x1, ch] = np.maximum(buf[y0:y1, x0:x1, ch], np.float32(rgb[ch]) * np.clip(w_fall * 1.45, 0.0, 1.0))
    buf[y0:y1, x0:x1, 3] = out_a


def _draw_rotated_foil(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    w_len: float,
    h_len: float,
    angle: float,
    flip_cos: float,
    color_rgba: tuple[int, int, int, int],
) -> None:
    """Draw a 3D tumbling metallic gold foil shard polygon."""
    eff_h = max(1.5, h_len * (0.22 + 0.78 * abs(flip_cos)))
    ca, sa = math.cos(angle), math.sin(angle)
    hw, hh = w_len * 0.5, eff_h * 0.5
    corners = [(-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)]
    pts = [(cx + px * ca - py * sa, cy + px * sa + py * ca) for px, py in corners]
    draw.polygon(pts, fill=color_rgba)


def _rgb01_to_u8(col: tuple[float, float, float], gain: float = 1.0, white_mix: float = 0.0) -> tuple[int, int, int]:
    """Scale float RGB color in [0,1], optionally mixing toward incandescent white, to 8-bit tuple."""
    r = (col[0] * (1.0 - white_mix) + white_mix) * gain
    g = (col[1] * (1.0 - white_mix) + white_mix) * gain
    b = (col[2] * (1.0 - white_mix) + white_mix) * gain
    return (
        int(max(0, min(255, round(r * 255.0)))),
        int(max(0, min(255, round(g * 255.0)))),
        int(max(0, min(255, round(b * 255.0)))),
    )


def _render_silk_fireworks_hdr(
    w: int,
    h: int,
    bursts: list[dict],
    t: float,
    gravity_scale: float = 1.0,
    line_scale: float = 1.0,
    extra_streams: Optional[list[dict]] = None,
    seed: int = 7788,
) -> np.ndarray:
    """
    Cinema-grade continuous silk-filament firework renderer (pure Pillow + NumPy, zero beaded dots!):
    - Draws connected 6-segment parabolic willow arcs with smooth tail-to-tip taper & luminance ramp
    - Optional double-ring chrysanthemum inner pistil cores + crackling strobe tips
    - Separates crisp white-hot filament core from deeply saturated blurred neon aura for photographic bloom
    Returns float32 HDR RGB array (H, W, 3) typically in [0.0, 2.2].
    """
    core_img = Image.new("RGB", (w, h), (0, 0, 0))
    halo_img = Image.new("RGB", (w, h), (0, 0, 0))
    core_draw = ImageDraw.Draw(core_img)
    halo_draw = ImageDraw.Draw(halo_img)

    rng = np.random.default_rng(seed)
    prepped: list[dict] = []
    for b in bursts:
        n = int(b["n"])
        angs = np.linspace(0.0, 2.0 * math.pi, n, endpoint=False) + rng.uniform(-0.065, 0.065, n)
        scales = rng.uniform(0.46, 1.14, n)
        twks = rng.uniform(0.0, 2.0 * math.pi, n)
        dur = float(b.get("dur", 0.88))
        lt = (t - float(b["t0"])) % 1.0
        if lt > dur:
            # Optional pre-ignition rising rocket comet right before detonation!
            rise_win = float(b.get("launch_dur", 0.0))
            if rise_win > 0.0 and lt > (1.0 - rise_win):
                rp = (lt - (1.0 - rise_win)) / rise_win
                rx0, ry0 = float(b["cx"]), float(b["cy"]) + float(b.get("launch_h", 190.0))
                ry_cur = ry0 - (ry0 - float(b["cy"])) * (1.0 - (1.0 - rp) ** 1.6)
                ry_tail = ry0 - (ry0 - float(b["cy"])) * (1.0 - (1.0 - max(0.0, rp - 0.28)) ** 1.6)
                rgain = math.sin(math.pi * rp) ** 0.65
                halo_draw.line([(rx0, ry_tail), (rx0, ry_cur)], fill=_rgb01_to_u8(b["ca"], rgain * 0.95), width=max(2, int(round(4 * line_scale))))
                core_draw.line([(rx0, ry_tail), (rx0, ry_cur)], fill=_rgb01_to_u8(b["ca"], rgain, white_mix=0.65), width=max(1, int(round(2 * line_scale))))
            continue

        prog = lt / dur
        rise = min(1.0, prog / 0.075)
        fade = rise * ((1.0 - prog) ** 0.72)
        if fade < 0.025:
            continue

        pistil_angs = None
        pistil_scales = None
        if b.get("pistil"):
            pn = int(b.get("pistil_n", max(18, n // 2)))
            pistil_angs = np.linspace(0.0, 2.0 * math.pi, pn, endpoint=False) + rng.uniform(-0.08, 0.08, pn)
            pistil_scales = rng.uniform(0.32, 0.56, pn)

        prepped.append(
            {
                "b": b,
                "prog": prog,
                "fade": fade,
                "angs": angs,
                "scales": scales,
                "twks": twks,
                "pistil_angs": pistil_angs,
                "pistil_scales": pistil_scales,
            }
        )

    # Sort dimmest/oldest bursts first so bright active filaments always layer cleanly on top
    prepped.sort(key=lambda item: item["fade"])

    n_segs = 6
    w_halo_tail = max(2, int(round(2.4 * line_scale)))
    w_halo_head = max(3, int(round(4.6 * line_scale)))
    w_core_tail = max(1, int(round(1.1 * line_scale)))
    w_core_head = max(2, int(round(2.2 * line_scale)))

    def _draw_ring(
        cx: float,
        cy: float,
        rmax_base: float,
        angs: np.ndarray,
        scales: np.ndarray,
        twks: np.ndarray,
        ca: tuple[float, float, float],
        cb: tuple[float, float, float],
        prog: float,
        fade: float,
        grav: float,
        trail_len: float,
        is_pistil: bool = False,
    ) -> None:
        span = min(prog, trail_len * (0.65 + 0.50 * (1.0 - prog)))
        if span < 0.008:
            return
        # Collect tips to draw after all continuous silk strokes so burning heads stay super crisp
        tips: list[tuple[float, float, tuple[float, float, float], float, bool]] = []
        for si in range(len(angs)):
            ang = float(angs[si])
            cos_a = math.cos(ang)
            sin_a = math.sin(ang)
            rmax = rmax_base * float(scales[si])
            twk = 0.72 + 0.28 * math.sin(prog * 26.0 + float(twks[si]))
            col = ca if (si % 2 == 0) else cb

            pts: list[tuple[float, float]] = []
            for k in range(n_segs + 1):
                frac = k / float(n_segs)
                tp = max(0.0, prog - span * (1.0 - frac))
                ease = 1.0 - (1.0 - tp) ** (2.55 if is_pistil else 2.85)
                px = cx + cos_a * rmax * ease
                py = cy + sin_a * rmax * ease + grav * (tp**2.15)
                pts.append((px, py))

            for k in range(n_segs):
                frac = (k + 1) / float(n_segs)
                seg_gain = fade * twk * (0.14 + 0.86 * (frac**1.35))
                if seg_gain < 0.03:
                    continue
                p0, p1 = pts[k], pts[k + 1]
                hw = w_halo_tail if k < 3 else w_halo_head
                cw = w_core_tail if k < 4 else w_core_head
                if is_pistil:
                    hw = max(2, hw - 1)
                    cw = max(1, cw - 1)
                halo_draw.line([p0, p1], fill=_rgb01_to_u8(col, min(1.0, seg_gain * 1.15)), width=hw)
                core_draw.line([p0, p1], fill=_rgb01_to_u8(col, min(1.0, seg_gain * 1.12), white_mix=0.30 + 0.45 * frac), width=cw)

            # Crackling glitter strobe near end of arc
            crackle = (prog > 0.46) and (si % 3 == 0) and (math.sin(prog * 44.0 + float(twks[si])) > 0.45)
            tips.append((pts[-1][0], pts[-1][1], col, fade * twk, crackle))

        tip_r_h = max(2.4, 4.0 * line_scale) * (0.78 if is_pistil else 1.0)
        tip_r_c = max(1.4, 2.2 * line_scale) * (0.78 if is_pistil else 1.0)
        for tx, ty, col, gain, crackle in tips:
            if gain < 0.05:
                continue
            r_h = tip_r_h * (1.35 if crackle else 1.0)
            r_c = tip_r_c * (1.30 if crackle else 1.0)
            halo_draw.ellipse((tx - r_h, ty - r_h, tx + r_h, ty + r_h), fill=_rgb01_to_u8(col, min(1.0, gain * 1.25), white_mix=0.25))
            core_draw.ellipse((tx - r_c, ty - r_c, tx + r_c, ty + r_c), fill=_rgb01_to_u8(col, min(1.0, gain * 1.35), white_mix=0.88))
            if crackle:
                arm = 6.0 * line_scale
                c_col = _rgb01_to_u8(col, min(1.0, gain * 1.35), white_mix=0.92)
                core_draw.line([(tx - arm, ty), (tx + arm, ty)], fill=c_col, width=1)
                core_draw.line([(tx, ty - arm), (tx, ty + arm)], fill=c_col, width=1)

    for item in prepped:
        b = item["b"]
        cx, cy = float(b["cx"]), float(b["cy"])
        rmax_base = float(b["r"])
        prog = item["prog"]
        fade = item["fade"]
        grav = float(b.get("gravity", 112.0)) * gravity_scale

        # Outer continuous willow/chrysanthemum silk ring
        _draw_ring(
            cx,
            cy,
            rmax_base,
            item["angs"],
            item["scales"],
            item["twks"],
            b["ca"],
            b["cb"],
            prog,
            fade,
            grav,
            trail_len=float(b.get("trail_len", 0.30)),
            is_pistil=False,
        )

        # Inner high-contrast pistil core ring
        if item["pistil_angs"] is not None:
            p_twks = item["twks"][: len(item["pistil_angs"])]
            p_col = b["pistil"]
            _draw_ring(
                cx,
                cy,
                rmax_base,
                item["pistil_angs"],
                item["pistil_scales"],
                p_twks,
                p_col,
                (1.0, 0.96, 0.80),
                prog,
                fade,
                grav * 0.65,
                trail_len=0.24,
                is_pistil=True,
            )

        # Bright detonation star flash right at ignition (prog < 0.24)
        if prog < 0.24:
            fl = (1.0 - prog / 0.24) ** 1.45
            fr = (14.0 + prog * 75.0) * line_scale
            halo_draw.ellipse((cx - fr, cy - fr, cx + fr, cy + fr), fill=_rgb01_to_u8(b["ca"], fl * 0.92, white_mix=0.45))
            cr = fr * 0.42
            core_draw.ellipse((cx - cr, cy - cr, cx + cr, cy + cr), fill=_rgb01_to_u8((1.0, 0.98, 0.92), fl))
            arm = fr * 1.45
            core_draw.line([(cx - arm, cy), (cx + arm, cy)], fill=_rgb01_to_u8(b["ca"], fl * 0.9, white_mix=0.8), width=2)
            core_draw.line([(cx, cy - arm), (cx, cy + arm)], fill=_rgb01_to_u8(b["ca"], fl * 0.9, white_mix=0.8), width=2)

    # Optional extra continuous cascading silk waterfall streams (used on left/right pendant side wings!)
    if extra_streams:
        for st in extra_streams:
            lt = (t + float(st["ph"])) % 1.0
            fade = math.sin(math.pi * lt) ** 0.70
            if fade < 0.04:
                continue
            bx = float(st["x"])
            ys = float(st["y"])
            flen = float(st["fall"])
            drift = float(st["drift"])
            col = st["col"]
            span = min(lt, 0.22)
            pts_w: list[tuple[float, float]] = []
            for k in range(6):
                tp = max(0.0, lt - span * (1.0 - k / 5.0))
                px = bx + drift * (tp**1.35)
                py = ys + flen * (tp**1.55)
                pts_w.append((px, py))
            for k in range(5):
                frac = (k + 1) / 5.0
                gain = fade * (0.15 + 0.85 * (frac**1.3))
                halo_draw.line([pts_w[k], pts_w[k + 1]], fill=_rgb01_to_u8(col, gain), width=max(2, int(round(3.6 * line_scale))))
                core_draw.line([pts_w[k], pts_w[k + 1]], fill=_rgb01_to_u8(col, gain, white_mix=0.35 + 0.45 * frac), width=max(1, int(round(1.8 * line_scale))))
            tx, ty = pts_w[-1]
            r_t = max(1.8, 2.5 * line_scale)
            core_draw.ellipse((tx - r_t, ty - r_t, tx + r_t, ty + r_t), fill=_rgb01_to_u8(col, min(1.0, fade * 1.25), white_mix=0.90))

    # Fast cinema-grade two-tier luminous bloom (tight crisp halo + wide neon atmosphere)
    half_w, half_h = max(2, w // 2), max(2, h // 2)
    wide_halo = (
        halo_img.resize((half_w, half_h), Image.Resampling.BILINEAR)
        .filter(ImageFilter.GaussianBlur(radius=3.6 * line_scale))
        .resize((w, h), Image.Resampling.BILINEAR)
    )
    tight_halo = halo_img.filter(ImageFilter.GaussianBlur(radius=1.5 * line_scale))

    core_f = np.asarray(core_img, dtype=np.float32) / 255.0
    tight_f = np.asarray(tight_halo, dtype=np.float32) / 255.0
    wide_f = np.asarray(wide_halo, dtype=np.float32) / 255.0
    return core_f * np.float32(1.08) + tight_f * np.float32(0.58) + wide_f * np.float32(0.95)


def _hdr_emissive_to_rgba(hdr: np.ndarray) -> Image.Image:
    """
    Convert additive HDR light buffer (H, W, 3) to vivid unmultiplied RGBA with ZERO muddy dark halo:
    - Outer glow preserves full neon color saturation while smoothly fading alpha
    - High-energy overlapping cores naturally push toward incandescent white
    """
    lum = np.max(hdr, axis=2)
    alpha = np.clip(np.power(np.clip(lum * np.float32(1.18), 0.0, 1.0), np.float32(0.84)), 0.0, 1.0)
    alpha = np.where(alpha < np.float32(0.025), np.float32(0.0), alpha)

    safe_lum = np.maximum(lum, np.float32(1e-4))[:, :, None]
    norm_rgb = np.where(lum[:, :, None] > np.float32(1e-4), hdr / safe_lum, np.float32(0.0))
    hot = np.clip((lum - np.float32(0.86)) * np.float32(0.68), 0.0, 0.90)[:, :, None]
    rgb = np.clip(norm_rgb * (np.float32(1.0) - hot) + hot, 0.0, 1.0)

    rgba = np.empty((hdr.shape[0], hdr.shape[1], 4), dtype=np.uint8)
    rgba[:, :, :3] = np.clip(rgb * 255.0 + 0.5, 0, 255).astype(np.uint8)
    rgba[:, :, 3] = np.clip(alpha * 255.0 + 0.5, 0, 255).astype(np.uint8)
    return Image.fromarray(rgba)


def _render_pendant_firework_burst_layer(t: float) -> Image.Image:
    """
    Render cinema-grade continuous silky glowing fireworks spanning FULL TOP WIDTH + BOTH CORNERS + LEFT/RIGHT SIDE WINGS:
    - 10 staggered double-ring chrysanthemum/willow bursts explicitly blanketing both top card corners (48,114) & (1005,114),
      the full top crown, AND both left/right side margins (zero empty side gaps, zero base scaling!)
    - 64 continuous golden/cyan/magenta willow waterfall streams cascading down both outer side edges
    - Smooth soft alpha feather right along the official forbidden-rect border so streaks melt cleanly without a hard cut line.
    """
    w, h = COVER_PENDANT_SIZE

    bursts = [
        # Far-left & far-right corner hero blasts (explicitly blanket both top corners & spill into side wings!)
        {"cx": 86.0, "cy": 134.0, "t0": 0.00, "r": 220.0, "ca": (0.28, 0.92, 1.00), "cb": (1.00, 0.86, 0.34), "pistil": (1.00, 0.92, 0.52), "n": 46, "gravity": 102.0},
        {"cx": 967.0, "cy": 134.0, "t0": 0.08, "r": 220.0, "ca": (1.00, 0.84, 0.32), "cb": (0.96, 0.38, 1.00), "pistil": (0.36, 0.94, 1.00), "n": 46, "gravity": 102.0},
        # Center grand crown chrysanthemum
        {"cx": 526.0, "cy": 144.0, "t0": 0.16, "r": 265.0, "ca": (1.00, 0.88, 0.36), "cb": (0.32, 0.92, 1.00), "pistil": (0.98, 0.44, 1.00), "n": 54, "gravity": 110.0},
        # Upper-left & upper-right bridge bursts (ensure lush seamless crown from x=0 to x=1053 on EVERY frame!)
        {"cx": 292.0, "cy": 118.0, "t0": 0.28, "r": 225.0, "ca": (0.98, 0.40, 1.00), "cb": (1.00, 0.90, 0.42), "pistil": (0.42, 0.94, 1.00), "n": 46, "gravity": 98.0},
        {"cx": 760.0, "cy": 118.0, "t0": 0.38, "r": 225.0, "ca": (0.34, 0.94, 1.00), "cb": (1.00, 0.56, 0.24), "pistil": (1.00, 0.90, 0.48), "n": 46, "gravity": 98.0},
        # Second-wave top-center + corner bursts offset by ~0.5 cycle so top canopy is NEVER empty!
        {"cx": 152.0, "cy": 176.0, "t0": 0.50, "r": 195.0, "ca": (1.00, 0.90, 0.44), "cb": (0.96, 0.42, 0.92), "n": 40, "gravity": 95.0},
        {"cx": 900.0, "cy": 176.0, "t0": 0.58, "r": 195.0, "ca": (0.36, 0.94, 1.00), "cb": (1.00, 0.86, 0.36), "n": 40, "gravity": 95.0},
        {"cx": 526.0, "cy": 122.0, "t0": 0.68, "r": 235.0, "ca": (0.36, 0.94, 1.00), "cb": (0.98, 0.44, 1.00), "pistil": (1.00, 0.90, 0.46), "n": 48, "gravity": 100.0},
        {"cx": 335.0, "cy": 146.0, "t0": 0.78, "r": 195.0, "ca": (1.00, 0.86, 0.38), "cb": (0.40, 0.94, 1.00), "n": 38, "gravity": 95.0},
        {"cx": 718.0, "cy": 146.0, "t0": 0.88, "r": 195.0, "ca": (1.00, 0.50, 0.78), "cb": (1.00, 0.90, 0.44), "n": 38, "gravity": 95.0},
        # Side-wing outer bursts exploding off the left (x=0..96) & right (x=957..1053) borders!
        {"cx": 58.0, "cy": 385.0, "t0": 0.24, "r": 158.0, "ca": (1.00, 0.86, 0.38), "cb": (0.36, 0.94, 1.00), "n": 34, "gravity": 115.0},
        {"cx": 995.0, "cy": 385.0, "t0": 0.74, "r": 158.0, "ca": (0.96, 0.42, 1.00), "cb": (1.00, 0.88, 0.40), "n": 34, "gravity": 115.0},
        {"cx": 52.0, "cy": 760.0, "t0": 0.82, "r": 142.0, "ca": (0.36, 0.94, 1.00), "cb": (0.96, 0.46, 1.00), "n": 30, "gravity": 112.0},
        {"cx": 1001.0, "cy": 760.0, "t0": 0.42, "r": 142.0, "ca": (1.00, 0.88, 0.40), "cb": (1.00, 0.52, 0.24), "n": 30, "gravity": 112.0},
    ]

    # Continuous cascading willow waterfall silk ribbons down both left & right editable wings
    rng_w = np.random.default_rng(9941)
    streams: list[dict] = []
    for side in (-1, 1):
        for k in range(32):
            bx = (12.0 + float(rng_w.uniform(0.0, 74.0))) if side == -1 else (967.0 + float(rng_w.uniform(0.0, 74.0)))
            col = (1.00, 0.88, 0.38) if k % 3 == 0 else ((0.34, 0.94, 1.00) if k % 3 == 1 else (0.96, 0.42, 1.00))
            streams.append(
                {
                    "x": bx,
                    "y": COVER_IN_PENDANT_RECT.y + float(rng_w.uniform(0.0, 920.0)),
                    "fall": 280.0 + float(rng_w.uniform(0.0, 320.0)),
                    "drift": side * float(rng_w.uniform(10.0, 34.0)),
                    "ph": float(rng_w.random()),
                    "col": col,
                }
            )

    hdr = _render_silk_fireworks_hdr(w, h, bursts, t, gravity_scale=1.0, line_scale=1.05, extra_streams=streams, seed=7788)
    rgba_img = _hdr_emissive_to_rgba(hdr)

    # Softly feather right along the official forbidden center box so streaks melt naturally into the cover sky
    arr = np.array(rgba_img, dtype=np.float32)
    fx0, fy0, fx1, fy1 = (
        COVER_PENDANT_FORBIDDEN_RECT.x,
        COVER_PENDANT_FORBIDDEN_RECT.y,
        COVER_PENDANT_FORBIDDEN_RECT.right,
        COVER_PENDANT_FORBIDDEN_RECT.bottom,
    )
    fade_top = 46
    ramp_top = (np.linspace(1.0, 0.0, fade_top, dtype=np.float32)[:, None]) ** 1.35
    arr[fy0 - fade_top : fy0, fx0:fx1, 3] *= ramp_top

    fade_side = 18
    ramp_l = (np.linspace(1.0, 0.0, fade_side, dtype=np.float32)[None, :]) ** 1.3
    ramp_r = (np.linspace(0.0, 1.0, fade_side, dtype=np.float32)[None, :]) ** 1.3
    arr[fy0:fy1, fx0 - fade_side : fx0, 3] *= ramp_l
    arr[fy0:fy1, fx1 : fx1 + fade_side, 3] *= ramp_r

    # Smooth 4-side outer-canvas border fade so bursts near side/top edges dissolve before touching x=0/W-1/y=0/H-1
    fade_outer = 20
    out_ramp_asc = (np.linspace(0.0, 1.0, fade_outer, dtype=np.float32)) ** 1.4
    out_ramp_desc = out_ramp_asc[::-1]
    arr[:, :fade_outer, 3] *= out_ramp_asc[None, :]
    arr[:, -fade_outer:, 3] *= out_ramp_desc[None, :]
    arr[:fade_outer, :, 3] *= out_ramp_asc[:, None]
    arr[-fade_outer:, :, 3] *= out_ramp_desc[:, None]

    arr[fy0:fy1, fx0:fx1, :] = 0.0
    return Image.fromarray(np.clip(arr + 0.5, 0, 255).astype(np.uint8))


def _render_pendant_gold_explosion_layer(t: float) -> Image.Image:
    """Render 3D outward-erupting golden foil shards + sparkling rays bursting out of top & side editable zones."""
    w, h = COVER_PENDANT_SIZE
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)

    rng = np.random.default_rng(202705)
    n_shards = 64
    angs = rng.uniform(-math.pi * 1.04, math.pi * 0.04, n_shards)
    speeds = rng.uniform(140.0, 440.0, n_shards)
    phases = rng.random(n_shards)
    sizes = rng.uniform(11.0, 26.0, n_shards)
    spins = rng.uniform(-5.0, 5.0, n_shards)
    flips = rng.uniform(4.0, 12.0, n_shards)

    palette = [
        (255, 226, 118),
        (255, 200, 62),
        (255, 246, 196),
        (255, 168, 48),
    ]

    for k in range(n_shards):
        lt = (t + float(phases[k])) % 1.0
        # Fast burst out from center top edge (526, 210) with gravity arc
        ease = 1.0 - (1.0 - lt) ** 2.2
        dist = float(speeds[k]) * ease
        cx = 526.0 + math.cos(float(angs[k])) * dist
        cy = 220.0 + math.sin(float(angs[k])) * (dist * 0.68) + 82.0 * (lt**2)
        if cy > 336.0 and 96.0 < cx < 957.0:
            continue
        edge_margin = min(cx, float(w) - cx, cy, float(h) - cy)
        if edge_margin < 12.0:
            continue
        edge_fade = min(1.0, (edge_margin - 12.0) / 24.0)
        fade = (math.sin(math.pi * lt) ** 0.65) * edge_fade
        alpha = int(min(255, 250 * fade))
        if alpha < 12:
            continue
        sz = float(sizes[k]) * (0.55 + 0.75 * ease)
        ang = float(angs[k]) + lt * float(spins[k]) * math.pi
        flip_c = math.cos(lt * float(flips[k]) * math.pi)
        rgb = palette[k % len(palette)]
        # Bright specular glint flash when foil turns face-on
        if abs(flip_c) > 0.85:
            rgb = (255, 252, 228)
        _draw_rotated_foil(draw, cx, cy, sz, sz * 0.56, ang, flip_c, (rgb[0], rgb[1], rgb[2], alpha))

    return layer


def _prepare_ribbon_wave(base: Image.Image, anchor_y: int, amplitude_px: float, *, glint: bool = True) -> Callable[[float], Image.Image]:
    """Shear the protruding rows horizontally while keeping their height and the anchor intact."""
    width = base.width
    top = base.crop((0, 0, width, anchor_y))
    pixels = np.asarray(top.convert("RGBa"))
    occupied = pixels[:, :, 3] > 0
    left = np.argmax(occupied, axis=1)
    right = np.argmax(occupied[:, ::-1], axis=1)
    room = np.maximum(0, np.minimum(left, right) - 6)
    height_weight = (1.0 - np.arange(anchor_y, dtype=np.float32) / anchor_y) ** 1.5
    amplitude = np.minimum(abs(amplitude_px) * 1.55 * height_weight, room).astype(np.float32)
    rows = np.arange(anchor_y)[:, None]
    columns = np.arange(width, dtype=np.float32)[None, :]
    edge_y = np.minimum(rows, anchor_y - 1 - rows)
    glint_guard = np.clip((edge_y - 5) / 10.0, 0.0, 1.0).astype(np.float32)

    anchors = []
    for x in np.linspace(28, width - 29, 11, dtype=int):
        edge = np.flatnonzero(pixels[:, x, 3] >= 128)
        if edge.size and 14 <= edge[0] < anchor_y - 12:
            anchors.append((int(x), int(edge[0]), 5))

    def render(t: float) -> Image.Image:
        theta = 2.0 * math.pi * t
        phase = theta - 2.2 * height_weight
        shift = amplitude * (0.80 * np.sin(phase) + 0.20 * np.sin(2.0 * phase + 0.65))
        sample_x = np.clip(columns - shift[:, None], 0.0, width - 1.0)
        x0 = sample_x.astype(np.int32)
        mix = (sample_x - x0.astype(np.float32))[:, :, None]
        warped = pixels[rows, x0] * (1.0 - mix) + pixels[rows, np.minimum(x0 + 1, width - 1)] * mix
        upper = Image.frombytes("RGBa", top.size, (warped + 0.5).astype(np.uint8).tobytes()).convert("RGBA")
        frame = base.copy()
        frame.paste(upper, (0, 0))

        if not glint:
            return frame
        glints = Image.new("RGBA", top.size)
        _draw_sparkles(glints, t, [(x + round(float(shift[y])), y, r) for x, y, r in anchors])
        glint_alpha = np.asarray(glints.getchannel("A")) * glint_guard
        glints.putalpha(Image.fromarray(np.rint(glint_alpha).astype(np.uint8)))
        frame.alpha_composite(glints)
        return frame

    return render


def _prepare_halo_breath(base: Image.Image) -> Callable[[float], Image.Image]:
    """Animate the lighting around a fixed silhouette, leaving the pendant geometry intact."""
    rgba = np.array(base)
    alpha = base.getchannel("A")
    w, h = base.size
    x = np.arange(w, dtype=np.float32)[None, :]
    y = np.arange(h, dtype=np.float32)[:, None]
    distance = np.minimum(np.minimum(x, w - 1 - x), np.minimum(y, h - 1 - y))
    guard = np.clip((distance - 5.0) / 12.0, 0.0, 1.0)
    near = np.asarray(alpha.filter(ImageFilter.GaussianBlur(2.4)), dtype=np.float32) * guard
    far = np.asarray(alpha.filter(ImageFilter.GaussianBlur(6.0)), dtype=np.float32) * guard
    diagonal = np.float32(2.0 * math.pi) * (0.68 * x / w + 0.32 * y / h)
    visible = rgba[:, :, 3] > 0
    tint = np.array([255, 231, 184], dtype=np.float32)
    colors = rgba[visible, :3].astype(np.float32)

    def render(t: float) -> Image.Image:
        theta = 2.0 * math.pi * t
        flow = 0.5 + 0.5 * np.cos(diagonal - theta)
        breath = 0.5 + 0.5 * math.sin(theta)
        glow_alpha = near * (0.20 + 0.42 * flow**3) + far * (0.16 + 0.18 * breath)
        halo = Image.new("RGBA", base.size, (255, 210, 131))
        halo.putalpha(Image.fromarray(np.minimum(glow_alpha + 0.5, 255.0).astype(np.uint8)))
        _feather_pendant_overflow(halo)

        sweep = (0.035 * breath + 0.32 * flow[visible] ** 12)[:, None]
        lit = rgba.copy()
        lit[visible, :3] = np.clip(colors + (tint - colors) * sweep + 0.5, 0, 255).astype(np.uint8)
        halo.alpha_composite(Image.fromarray(lit))
        return halo

    return render


def _loop_phases(frames: int) -> Iterator[float]:
    return (i / frames for i in range(frames))


def _feather_pendant_overflow(frame: Image.Image) -> None:
    """Fade only the columns spilling past the top of the forbidden box."""
    rect = COVER_PENDANT_FORBIDDEN_RECT
    alpha = frame.getchannel("A")
    spill = alpha.crop((rect.x, rect.y, rect.right, rect.y + 1)).point(lambda value: 255 if value else 0)
    if not spill.getbbox():
        return
    spill_soft = spill.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(2))
    coverage = np.maximum(np.asarray(spill), np.asarray(spill_soft)).astype(np.float32) / 255.0
    fade = np.linspace(0.0, 1.0, 10, dtype=np.float32)[:, None]
    box = (rect.x, rect.y - 10, rect.right, rect.y)
    weight = 1.0 - coverage * (fade * fade * (3.0 - 2.0 * fade))
    strip = np.asarray(alpha.crop(box)) * weight
    alpha.paste(Image.fromarray(np.rint(strip).astype(np.uint8)), box)
    frame.putalpha(alpha)


def _pack_sequence_zip(
    render_frames: Callable[[], Iterable[Image.Image]],
    out_zip: Path,
    max_bytes: int,
    color_budgets: Iterable[int],
    *,
    pendant: bool,
    min_quality: int,
    max_quality: int,
    preserve_alpha: bool = False,
) -> tuple[int, int]:
    """Publish the first successful palette budget, leaving existing output intact on failure."""
    out_zip.parent.mkdir(parents=True, exist_ok=True)
    forbidden_box = COVER_PENDANT_FORBIDDEN_RECT.box
    with tempfile.TemporaryDirectory(dir=out_zip.parent) as tmpdir:
        candidate = Path(tmpdir) / "sequence.zip"
        for attempt, colors in enumerate((0, *color_budgets)):
            with zipfile.ZipFile(candidate, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
                for i, frame in enumerate(render_frames(), start=1):
                    if pendant:
                        frame.paste((0, 0, 0, 0), forbidden_box)
                    if not colors:
                        data = BytesIO()
                        frame.save(data, format="PNG", compress_level=6)
                        archive.writestr(f"{i:05d}.png", data.getvalue())
                        if archive.fp.tell() > max_bytes:
                            break
                        continue
                    quantized, _ = quantize_pil_rgba(
                        frame, max_colors=colors, min_quality=min_quality, max_quality=max_quality,
                        dithering=0.5 if attempt == 1 else 0.0,
                    )
                    if preserve_alpha:
                        quantized = quantized.convert("RGBA")
                        quantized.putalpha(frame.getchannel("A"))
                    elif pendant and quantized.crop(forbidden_box).convert("RGBA").getchannel("A").getbbox():
                        quantized = quantized.convert("RGBA")
                        quantized.paste((0, 0, 0, 0), forbidden_box)
                    data = BytesIO()
                    quantized.save(data, format="PNG", optimize=True, compress_level=9)
                    archive.writestr(f"{i:05d}.png", data.getvalue())
            zip_bytes = candidate.stat().st_size
            if zip_bytes <= max_bytes:
                candidate.replace(out_zip)
                return zip_bytes, colors
    raise ValueError(
        f"序列帧 ZIP 降至 {colors} 色后仍为 {zip_bytes / 2**20:.2f} MB，"
        f"超过 {max_bytes / 2**20:.2f} MB 上限。请减少帧数或简化画面。"
    )


def generate_animated_pendant_zip(
    pendant_png_path: Optional[Path | str],
    out_zip_path: Path | str,
    frames: int = 48,
    motion: PendantMotion = "plain_wave",
    amplitude_px: float = 8.0,
    swing_deg: float = 2.5,
    quantize_colors: int = 256,
    static_out_path: Optional[Path | str] = None,
    max_zip_bytes: Optional[int] = None,
) -> dict:
    """
    Render a 100% seamless loop of 24fps transparent PNG sequence frames (default 48 frames = 2.0s)
    from a single static transparent cover pendant PNG (1053x1746) OR pure procedural canvas (`none`/`procedural`
    for `firework_burst`), strictly clearing the forbidden center rectangle (96, 342, 861, 1308) on EVERY frame.
    Optionally exports a matching <=300KB static fallback cover_pendant PNG via `static_out_path`.
    """
    if not (SEQ_MIN_FRAMES <= frames <= SEQ_MAX_FRAMES):
        raise ValueError(f"微信官方要求序列帧张数在 {SEQ_MIN_FRAMES}~{SEQ_MAX_FRAMES} 张之间（当前: {frames}）。")
    if motion not in PENDANT_MOTION_CHOICES:
        raise ValueError(f"未知动效模式: {motion}，可选: {', '.join(PENDANT_MOTION_CHOICES)}")

    is_procedural_input = (
        pendant_png_path is None
        or str(pendant_png_path).strip().lower() in ("", "none", "procedural", "auto")
    )
    warning_msg: Optional[str] = None
    if is_procedural_input:
        if motion != "firework_burst":
            raise ValueError(f"仅 `--motion firework_burst` 支持无底图纯程序化输入 `none`，当前模式 `{motion}` 需要传入 1053×1746 透明封面挂件 PNG。")
        base_img = Image.new("RGBA", COVER_PENDANT_SIZE, (0, 0, 0, 0))
    else:
        base_img = load_rgba(pendant_png_path)
        if base_img.size != COVER_PENDANT_SIZE:
            base_img = base_img.resize(COVER_PENDANT_SIZE, Image.Resampling.LANCZOS)
        if motion == "firework_burst" and base_img.getbbox() is not None:
            warning_msg = (
                "提示：`firework_burst` 已内置满宽顶角+左右双侧连续拉丝烟花；若输入图本身带有静态顶部弧形烟花，"
                "建议直接传 `none` 作为输入（并配 `--static-out` 导出静态回退挂件），避免静态与动态烟花重叠。"
            )

    base_img.paste((0, 0, 0, 0), COVER_PENDANT_FORBIDDEN_RECT.box)
    bbox = base_img.getbbox() or (0, 0, COVER_PENDANT_SIZE[0], COVER_PENDANT_FORBIDDEN_RECT.y)
    pivot_x = (bbox[0] + bbox[2]) / 2.0
    pivot_y = (bbox[1] + bbox[3]) / 2.0
    rim_pivot_y = float(min(max(bbox[3], 180), COVER_PENDANT_FORBIDDEN_RECT.y))

    # Bounds for the existing rigid and elastic curves, in units of amplitude, swing and scale.
    shift, swing, growth = {
        "float": (1.0, 0.0, 0.0),
        "float_sparkle": (1.0, 0.0, 0.0),
        "swing": (0.0, 1.0, 0.0),
        "pulse": (0.0, 0.0, 0.025),
        "bounce_peek": (1.15 * 1.28, 1.35, 0.036),
        "sparkle_breathe": (0.55, 0.0, 0.032),
        "elastic_swing": (0.65, 1.55 * 1.24, 0.018),
        "gold_explosion": (1.15 * 1.30, 1.2, 0.042),
    }.get(motion, (0.0, 0.0, 0.0))
    use_rim = motion in ("bounce_peek", "sparkle_breathe", "elastic_swing", "gold_explosion")
    motion_limit = _pendant_motion_limit(
        bbox, pivot_x, rim_pivot_y if use_rim else pivot_y, shift * amplitude_px, swing * swing_deg, growth,
    )
    eff_amp = amplitude_px * motion_limit
    eff_swing_deg = swing_deg * motion_limit
    eff_scale_delta = growth * motion_limit

    contour_renderer = None
    if motion in ("ribbon_wave", "plain_wave"):
        anchor_y = max(1, min(COVER_IN_PENDANT_RECT.y, bbox[3] - 1))
        contour_renderer = _prepare_ribbon_wave(base_img, anchor_y, amplitude_px, glint=motion == "ribbon_wave")
    elif motion == "halo_breath":
        contour_renderer = _prepare_halo_breath(base_img)

    # Precompute mesh grids if wing_flap is requested
    wing_precomp = None
    if motion == "wing_flap":
        base_f = np.asarray(base_img, dtype=np.float32)
        w, h = COVER_PENDANT_SIZE
        gx, gy = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
        cx = np.float32(w * 0.5)
        rx = np.abs(gx - cx) / cx
        sign_x = np.sign(gx - cx).astype(np.float32)
        wing_precomp = (base_f, gx, gy, rx, sign_x)

    sparkle_anchors = [
        (145, 92, 16),
        (902, 102, 15),
        (255, 48, 12),
        (795, 54, 13),
        (526, 36, 14),
    ]
    rich_sparkle_anchors = [
        (110, 76, 17),
        (225, 44, 13),
        (372, 36, 11),
        (526, 36, 14),
        (685, 36, 12),
        (828, 48, 14),
        (942, 84, 17),
        (56, 225, 13),
        (996, 232, 13),
    ]
    wing_tip_sparkles = [
        (48, 210, 17),
        (1005, 210, 17),
        (44, 520, 15),
        (1009, 520, 15),
        (48, 880, 15),
        (1005, 880, 15),
        (526, 44, 18),
        (310, 62, 14),
        (742, 62, 14),
        (58, 1180, 14),
        (994, 1180, 14),
    ]

    def render_frames() -> Iterator[Image.Image]:
        for t in _loop_phases(frames):
            theta = 2.0 * math.pi * t

            if contour_renderer is not None:
                frame = contour_renderer(t)
            elif motion in ("float", "float_sparkle"):
                frame = Image.new("RGBA", COVER_PENDANT_SIZE)
                dy = int(round(eff_amp * math.sin(theta)))
                _composite_clipped(frame, base_img, 0, dy)
                if motion == "float_sparkle":
                    _draw_sparkles(frame, t, sparkle_anchors, soft_halo=True)
            elif motion == "swing":
                angle = eff_swing_deg * math.sin(theta)
                frame = _render_transformed_pendant(
                    base_img, angle_deg=angle, pivot_x=pivot_x, pivot_y=pivot_y,
                )
            elif motion == "pulse":
                scale = 1.0 + eff_scale_delta * (0.5 + 0.5 * math.sin(theta))
                frame = _render_transformed_pendant(
                    base_img,
                    scale_x=scale,
                    scale_y=scale,
                    pivot_x=pivot_x,
                    pivot_y=pivot_y,
                )
            elif motion == "bounce_peek":
                bounce = math.sin(theta) - 0.28 * math.sin(2.0 * theta)
                dy = -eff_amp * 1.15 * bounce
                stretch = 0.5 + 0.5 * bounce / 1.28
                sy = 1.0 + eff_scale_delta * stretch
                sx = 1.0 + 0.5 * eff_scale_delta * (1.0 - stretch)
                angle = (eff_swing_deg * 1.35) * math.sin(theta + 0.35)
                frame = _render_transformed_pendant(
                    base_img,
                    scale_x=sx,
                    scale_y=sy,
                    angle_deg=angle,
                    dy=dy,
                    pivot_x=pivot_x,
                    pivot_y=rim_pivot_y,
                )
                _draw_sparkles(
                    frame,
                    t,
                    sparkle_anchors,
                    palette=((255, 242, 182), (255, 210, 145)),
                    soft_halo=True,
                )
            elif motion == "sparkle_breathe":
                breath = math.sin(theta) + 0.22 * math.cos(2.0 * theta)
                scale = 1.0 + eff_scale_delta * (0.5 + 0.5 * breath / 1.22)
                dy = eff_amp * 0.55 * math.sin(theta)
                frame = _render_transformed_pendant(
                    base_img,
                    scale_x=scale,
                    scale_y=scale,
                    dy=dy,
                    pivot_x=pivot_x,
                    pivot_y=rim_pivot_y,
                )
                _draw_sparkles(
                    frame,
                    t,
                    rich_sparkle_anchors,
                    palette=((255, 244, 195), (255, 214, 118), (235, 246, 255)),
                    soft_halo=True,
                )
            elif motion == "elastic_swing":
                elastic = math.sin(theta) + 0.24 * math.sin(3.0 * theta)
                angle = (eff_swing_deg * 1.55) * elastic
                dy = eff_amp * 0.65 * math.cos(2.0 * theta)
                scale = 1.0 + eff_scale_delta * (0.5 + 0.5 * math.sin(2.0 * theta))
                frame = _render_transformed_pendant(
                    base_img,
                    scale_x=scale,
                    scale_y=scale,
                    angle_deg=angle,
                    dy=dy,
                    pivot_x=pivot_x,
                    pivot_y=rim_pivot_y,
                )
                _draw_sparkles(
                    frame,
                    t,
                    rich_sparkle_anchors,
                    palette=((255, 224, 130), (140, 232, 255), (255, 166, 226)),
                    soft_halo=True,
                )
            elif motion == "wing_flap":
                assert wing_precomp is not None
                base_f, gx, gy, rx, sign_x = wing_precomp
                frame = _warp_wing_flap_frame(base_f, gx, gy, rx, sign_x, theta, amplitude_px)
                _draw_sparkles(
                    frame,
                    t,
                    wing_tip_sparkles,
                    palette=((255, 242, 175), (255, 206, 84), (255, 255, 242)),
                    soft_halo=True,
                )
            elif motion == "firework_burst":
                # True physical full-width + 3-sided cascading fireworks (ZERO base-image scaling bounce!)
                fw_layer = _render_pendant_firework_burst_layer(t)
                frame = Image.alpha_composite(base_img, fw_layer)
            else:  # gold_explosion
                # 3D outward-erupting golden foil burst behind + elastic impact bounce on hero pendant!
                burst_layer = _render_pendant_gold_explosion_layer(t)
                imp = math.sin(theta) - 0.30 * math.sin(2.0 * theta)
                stretch = 0.5 + 0.5 * imp / 1.30
                sy = 1.0 + eff_scale_delta * stretch
                sx = 1.0 + 0.52 * eff_scale_delta * (1.0 - stretch)
                dy = -eff_amp * 1.15 * imp
                ang = (eff_swing_deg * 1.2) * math.sin(theta + 0.25)
                hero = _render_transformed_pendant(
                    base_img,
                    scale_x=sx,
                    scale_y=sy,
                    angle_deg=ang,
                    dy=dy,
                    pivot_x=pivot_x,
                    pivot_y=rim_pivot_y,
                )
                frame = Image.alpha_composite(burst_layer, hero)
                _draw_sparkles(
                    frame,
                    t,
                    rich_sparkle_anchors,
                    palette=((255, 244, 185), (255, 208, 86)),
                    soft_halo=True,
                )

            if motion in ("wing_flap", "ribbon_wave", "plain_wave"):
                _feather_pendant_overflow(frame)
            yield frame

    out_zip = Path(out_zip_path)
    budgets = (quantize_colors, *(colors for colors in (112, 64) if colors < quantize_colors))
    limit = min(HD_SAFE_BYTES["cover_pendant_seq"], COVER_PENDANT_SEQ_MAX_ZIP_BYTES)
    if max_zip_bytes is not None:
        limit = min(limit, max_zip_bytes)
    zip_bytes, used_colors = _pack_sequence_zip(
        render_frames, out_zip, limit, budgets,
        pendant=True, min_quality=45, max_quality=92,
        preserve_alpha=True,
    )

    res = {
        "path": str(out_zip),
        "frames": frames,
        "fps": SEQ_FPS,
        "duration_sec": round(frames / SEQ_FPS, 2),
        "motion": motion,
        "procedural_base": is_procedural_input,
        "quantize_colors": used_colors,
        "zip_bytes": zip_bytes,
        "size_mb": round(zip_bytes / 1024 / 1024, 2),
    }
    if static_out_path:
        if motion == "firework_burst":
            peak_frame = Image.alpha_composite(base_img, _render_pendant_firework_burst_layer(0.32))
        else:
            peak_frame = base_img.copy()
        peak_frame.paste((0, 0, 0, 0), COVER_PENDANT_FORBIDDEN_RECT.box)
        res["static_pendant"] = save_png_under_limit(
            peak_frame, Path(static_out_path), max_bytes=COVER_PENDANT_SAFE_BYTES, preserve_alpha=True
        )
    if warning_msg:
        res["warning"] = warning_msg
    return res


def pack_external_sequence_frames(
    input_dir: Path | str,
    out_zip_path: Path | str,
    target_type: Literal["cover_pendant", "cover"] = "cover_pendant",
    fix_rive_1px: bool = False,
    quantize_colors: int = 256,
) -> dict:
    """Process PNG frames exported from Rive or After Effects into a compliant WeChat ZIP."""
    in_dir = Path(input_dir)
    pngs = sorted(
        [p for p in in_dir.iterdir() if p.suffix.lower() == ".png"],
        key=lambda p: (
            int("".join(ch for ch in p.stem if ch.isdigit()) or "0"),
            p.name,
        ),
    )
    if not (SEQ_MIN_FRAMES <= len(pngs) <= SEQ_MAX_FRAMES):
        raise ValueError(
            f"检测到 {len(pngs)} 张 PNG，微信官方要求序列帧张数必须在 {SEQ_MIN_FRAMES}~{SEQ_MAX_FRAMES} 张之间。"
        )

    target_size = COVER_PENDANT_SIZE if target_type == "cover_pendant" else COVER_SIZE
    max_zip_bytes = min(
        COVER_PENDANT_SEQ_MAX_ZIP_BYTES if target_type == "cover_pendant" else COVER_SEQ_MAX_ZIP_BYTES,
        HD_SAFE_BYTES["cover_pendant_seq" if target_type == "cover_pendant" else "cover_seq"]
    )

    out_zip = Path(out_zip_path)

    def load_frames() -> Iterator[Image.Image]:
        for src_p in pngs:
            im = load_rgba(src_p)
            if fix_rive_1px and im.width > 2:
                im = im.crop((1, 0, im.width, im.height))
            if im.size != target_size:
                im = im.resize(target_size, Image.Resampling.LANCZOS)
            yield im

    budgets = (quantize_colors, *(colors for colors in (192, 128, 96, 64) if colors < quantize_colors))
    zip_bytes, used_colors = _pack_sequence_zip(
        load_frames, out_zip, max_zip_bytes, budgets,
        pendant=target_type == "cover_pendant", min_quality=50, max_quality=95,
    )

    return {
        "path": str(out_zip),
        "frames": len(pngs),
        "target_type": target_type,
        "fix_rive_1px": fix_rive_1px,
        "quantize_colors": used_colors,
        "zip_bytes": zip_bytes,
        "size_mb": round(zip_bytes / 1024 / 1024, 2),
    }


VideoLoopMode = Literal["cut", "crossfade", "pingpong", "auto"]


def _probe_source_video(path: Path | str) -> tuple[int, int, Optional[Fraction], float]:
    ffprobe_bin = shutil.which("ffprobe")
    if not ffprobe_bin:
        return 0, 0, None, 0.0
    probe = subprocess.run(
        [
            ffprobe_bin, "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=width,height,avg_frame_rate,r_frame_rate,duration:format=duration",
            "-of", "json", str(path),
        ],
        capture_output=True, text=True,
    )
    if probe.returncode != 0:
        return 0, 0, None, 0.0
    try:
        info = json.loads(probe.stdout)
    except ValueError:
        return 0, 0, None, 0.0
    stream = (info.get("streams") or [{}])[0]
    fps = None
    for key in ("avg_frame_rate", "r_frame_rate"):
        try:
            rate = Fraction(stream.get(key, "0"))
        except (TypeError, ValueError, ZeroDivisionError):
            continue
        if rate >= 1:
            fps = rate
            break
    duration = 0.0
    for entry in (stream, info.get("format", {})):
        try:
            value = float(entry.get("duration", 0))
        except (TypeError, ValueError):
            continue
        if math.isfinite(value) and value > 0:
            duration = value
            break
    return int(stream.get("width") or 0), int(stream.get("height") or 0), fps, duration


def _sample_loop_seam(ffmpeg_bin: str, path: Path | str, fps: Fraction, frames: int) -> float:
    sample_bytes = 64 * 64 * 3
    proc = subprocess.run(
        [
            ffmpeg_bin, "-v", "error", "-i", str(path), "-map", "0:v:0", "-frames:v", "2",
            "-vf", f"fps={fps},select='eq(n,0)+eq(n,{frames - 1})',setpts=N,scale=64:64:flags=area",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-threads", "1", "pipe:1",
        ],
        capture_output=True,
    )
    if proc.returncode != 0 or len(proc.stdout) != 2 * sample_bytes:
        return math.inf
    first, last = np.frombuffer(proc.stdout, dtype=np.uint8).reshape(2, sample_bytes).astype(np.int16)
    return float(np.abs(first - last).mean())


def _build_loop_filter(loop_mode: VideoLoopMode, frames: int, fade_frames: int, fps: Fraction) -> str:
    if loop_mode == "pingpong":
        first_half = (frames + 1) // 2
        second_half = frames // 2
        return (
            f"tpad=stop_mode=clone:stop={first_half},trim=end_frame={first_half},split[forward][back];"
            f"[back]trim=end_frame={second_half},reverse,setpts=PTS-STARTPTS[reverse];"
            f"[forward][reverse]concat=n=2:v=1:a=0,settb=expr=1/({fps}),setpts=N"
        )

    # Keep the source middle, then blend the extra tail into the omitted head.
    # The next cycle begins one source frame after the last frame of the head.
    progress = f"(T*({fps})/{fade_frames - 1})"
    mix = f"({progress}*{progress}*(3-2*{progress}))"
    return (
        f"split=3[head_in][middle_in][tail_in];"
        f"[head_in]trim=end_frame={fade_frames},setpts=PTS-STARTPTS[head];"
        f"[middle_in]trim=start_frame={fade_frames}:end_frame={frames},setpts=PTS-STARTPTS[middle];"
        f"[tail_in]trim=start_frame={frames}:end_frame={frames + fade_frames},setpts=PTS-STARTPTS[tail];"
        f"[tail][head]blend=all_expr='A*(1-{mix})+B*{mix}':shortest=1[seam];"
        f"[middle][seam]concat=n=2:v=1:a=0,settb=expr=1/({fps}),setpts=N"
    )


def _hd_fps(mode: str, fps: Optional[float]) -> int:
    if mode != "cover" or fps not in (None, HD_COVER_FPS):
        raise ValueError("--hd 仅限主封面，帧率固定为 30fps。")
    return HD_COVER_FPS


def _encode_hd(cmd: list[str], output: Path) -> None:
    """Retry from the original input, publishing only a verified MP4."""
    from .validator import validate_asset

    if output.suffix.lower() != ".mp4":
        raise ValueError("高清动态主封面须输出为 .mp4")
    with tempfile.TemporaryDirectory(dir=output.parent) as work:
        candidate = Path(work) / "candidate.mp4"
        for rate in (HD_COVER_TARGET_KBPS, 2600, 2200, 1800):
            # Give the opening I-frame enough room for fine lines on a short loop.
            attempt = [*cmd[:-1], "-preset", "slow", str(candidate)]
            attempt[attempt.index("-x264-params") + 1] = "vbv-init=0.75"
            for option, value in (("-b:v", rate), ("-maxrate", rate), ("-bufsize", rate)):
                attempt[attempt.index(option) + 1] = f"{value}k"
            result = subprocess.run(attempt, capture_output=True, text=True)
            if result.returncode:
                raise RuntimeError(f"高清编码失败：{result.stderr[-800:]}")
            check = validate_asset(candidate, "cover_video", require_hd=True)
            if check["passed"]:
                candidate.replace(output)
                return
            if not check["meta"].get("over_budget"):
                break
        raise ValueError(f"高清主封面校验失败，未写入成品（最后目标 {rate}kbps）：" + "；".join(check["errors"]))


def _encode_checked(cmd: list[str], output: Path, story: bool) -> None:
    """Keep audio headroom for subsequent story muxing. Retry from source."""
    from .validator import validate_asset
    kind = "story_video" if story else "cover_video"
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        candidate = Path(tmp) / "candidate.mp4"
        for rate in ((1400, 1300, 1150, 950) if story else (2550, 2250, 1900)):
            args = [*cmd[:-1], "-preset", "slow", str(candidate)]
            for option in ("-b:v", "-maxrate", "-bufsize"):
                args[args.index(option)+1] = f"{rate}k"
            subprocess.run(args, capture_output=True, check=True)
            check = validate_asset(candidate, kind, require_hd=story)
            if check["passed"]:
                candidate.replace(output)
                return
            if not check["meta"].get("over_budget"):
                break
        raise ValueError("视频未通过校验，未写入成品。" + "；".join(check["errors"]))


def transcode_video_for_wechat(
    input_video_path: Path | str,
    out_mp4_path: Path | str,
    mode: Literal["cover", "story"] = "cover",
    duration_sec: Optional[float] = None,
    keep_audio: Optional[bool] = None,
    fit_mode: Literal["auto", "crop", "extend"] = "auto",
    fps: Optional[float] = None,
    loop_mode: VideoLoopMode = "cut",
    hd: Optional[bool] = None,
) -> dict:
    """Transcode AI/AE video to WeChat specs with an optional frame-accurate loop."""
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        raise RuntimeError("未找到 ffmpeg，请先安装（macOS: brew install ffmpeg；Windows: winget install Gyan.FFmpeg）")

    use_audio = (mode == "story") if keep_audio is None else bool(keep_audio)
    spec = COVER_VIDEO_SPEC if mode == "cover" else STORY_VIDEO_SPEC
    if hd is None:
        hd = mode == "cover" and not use_audio and fps in (None, 30)
    if hd:
        fps = _hd_fps(mode, fps)
        if use_audio:
            raise ValueError("--hd 不支持 --keep-audio，请使用静音主封面。")
    tw, th = HD_COVER_SIZE if hd else spec["recommended_size"]
    max_dur = spec["max_duration"]
    clip_dur = min(duration_sec, max_dur) if duration_sec else max_dur
    if mode == "cover":
        clip_dur = max(spec["min_duration"], clip_dur)
    if not math.isfinite(clip_dur) or clip_dur <= 0.0:
        raise ValueError("视频时长必须为有限正数。")
    if loop_mode not in ("cut", "crossfade", "pingpong", "auto"):
        raise ValueError(f"未知视频循环模式: {loop_mode}")
    max_fps = COVER_VIDEO_SPEC["max_fps"]
    if fps is not None and not (1.0 <= fps <= max_fps):
        raise ValueError(f"视频帧率需在 1~{max_fps:g}fps 之间（当前: {fps}）。")

    target_kbps = spec["target_bitrate_kbps"]
    max_kbps = spec["max_bitrate_kbps"] - (220 if use_audio else 200)
    target_kbps = min(target_kbps, max_kbps)
    src_w, src_h, src_fps, src_dur = _probe_source_video(input_video_path)
    if fps is None:
        rate = min(src_fps or Fraction(24), Fraction(max_fps))
    else:
        rate = Fraction(str(fps)).limit_denominator(100_000)

    min_frames = max(1, math.ceil(spec.get("min_duration", 0) * rate))
    max_frames = math.floor(max_dur * rate)
    frames = min(max_frames, max(min_frames, round(clip_dur * rate)))
    fade_dur = min(0.45, clip_dur * 0.2)
    fade_frames = max(2, math.floor(fade_dur * rate))
    effective_loop_mode = loop_mode
    if loop_mode == "auto":
        cut_frames = math.ceil(clip_dur * rate)
        if src_dur >= clip_dur and _sample_loop_seam(ffmpeg_bin, input_video_path, rate, cut_frames) <= 4.0:
            effective_loop_mode = "cut"
        else:
            effective_loop_mode = "crossfade"
    if effective_loop_mode == "crossfade" and (
        fade_frames >= frames or src_dur < max(clip_dur + fade_dur, (frames + fade_frames) / rate)
    ):
        effective_loop_mode = "pingpong"
    if effective_loop_mode == "pingpong" and frames < 2:
        effective_loop_mode = "cut"

    crop_x_pct = crop_y_pct = 0.0
    if src_w > 0 and src_h > 0:
        src_ratio = src_w / float(src_h)
        dst_ratio = tw / float(th)
        crop_x_pct = round(max(0.0, (1.0 - dst_ratio / src_ratio) * 100.0), 1)
        crop_y_pct = round(max(0.0, (1.0 - src_ratio / dst_ratio) * 100.0), 1)

    use_extend = fit_mode == "extend" or (fit_mode == "auto" and crop_x_pct > 6.0)
    fit_mode_used = "extend" if fit_mode == "extend" else ("auto->extend" if use_extend else ("crop" if fit_mode == "crop" else "auto->crop"))

    out_mp4 = Path(out_mp4_path)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    if use_extend:
        vf = (
            f"split=2[bg][fg];"
            f"[bg]scale={tw}:{th}:flags=lanczos:force_original_aspect_ratio=increase:out_range=tv,"
            f"crop={tw}:{th},boxblur=20:2[bgb];"
            f"[fg]scale={tw}:{th}:flags=lanczos:force_original_aspect_ratio=decrease:out_range=tv[fgb];"
            f"[bgb][fgb]overlay=(W-w)/2:(H-h)/2"
        )
    else:
        vf = (
            f"scale={tw}:{th}:flags=lanczos:force_original_aspect_ratio=increase:out_range=tv,"
            f"crop={tw}:{th}"
        )
    vf += f",fps={rate},setsar=1,format=yuv420p"
    if effective_loop_mode != "cut":
        vf += "," + _build_loop_filter(effective_loop_mode, frames, fade_frames, rate)
        clip_dur = frames / float(rate)

    cmd = [
        ffmpeg_bin,
        "-y",
        "-i",
        str(input_video_path),
        "-t",
        f"{clip_dur:.6f}",
        "-vf",
        vf,
        "-r",
        str(rate),
        "-c:v",
        "libx264",
        "-profile:v",
        "high",
        "-pix_fmt",
        "yuv420p",
        "-color_range",
        "tv",
        "-b:v",
        f"{target_kbps}k",
        "-maxrate",
        f"{max_kbps}k",
        "-bufsize",
        f"{max_kbps // 10}k",
        "-x264-params",
        "vbv-init=0.5",
    ]
    if use_audio:
        cmd += ["-c:a", "aac", "-profile:a", "aac_low", "-b:a", "96k", "-ar", "44100", "-ac", "2"]
    else:
        cmd += ["-an"]

    cmd += ["-movflags", "+faststart", "-brand", "mp42", str(out_mp4)]
    if hd:
        _encode_hd(cmd, out_mp4)
    else:
        _encode_checked(cmd, out_mp4, mode == "story")

    return {
        "path": str(out_mp4),
        "mode": mode,
        "resolution": f"{tw}x{th}",
        "source_resolution": f"{src_w}x{src_h}" if src_w and src_h else None,
        "fit_mode_used": fit_mode_used,
        "crop_x_pct": crop_x_pct,
        "crop_y_pct": crop_y_pct,
        "audio_kept": use_audio,
        "effective_fps": float(rate),
        "effective_loop_mode": effective_loop_mode,
        "bytes": out_mp4.stat().st_size,
        "size_kb": round(out_mp4.stat().st_size / 1024, 1),
    }


def _screen_blend(
    base_rgb: np.ndarray, fx_rgb: np.ndarray, gain: Optional[np.ndarray] = None,
) -> np.ndarray:
    """Screen blend float32 RGB arrays in range [0, 1] without harsh clipping."""
    fx = np.clip(fx_rgb, 0.0, 1.0)
    if gain is not None:
        fx *= gain[:, :, None]
    return 1.0 - (1.0 - base_rgb) * (1.0 - fx)


def _top_text_fx_gain(nx: np.ndarray, ny: np.ndarray) -> np.ndarray:
    def feather(coord: np.ndarray, start: float, end: float, width: float) -> np.ndarray:
        edge = np.clip(1.0 + np.minimum(coord - start, end - coord) / width, 0.0, 1.0)
        return edge * edge * (3.0 - 2.0 * edge)

    return 1.0 - 0.58 * feather(nx, 0.12, 0.88, 0.06) * feather(ny, 0.18, 0.37, 0.06)


def _encode_cover_png_frames(
    ffmpeg_bin: str,
    frames_dir: Path,
    output: Path,
    fps: int,
    *,
    story: bool = False,
    bitrate_kbps: int = 2150,
    maxrate_kbps: int = 2500,
    bufsize_kbps: int = 650,
    hd: bool = False,
) -> None:
    cmd = [
        ffmpeg_bin, "-y", "-framerate", str(fps), "-i", str(frames_dir / "%05d.png"),
        "-vf", "scale=out_range=tv,format=yuv420p", "-c:v", "libx264", "-profile:v", "high",
        "-pix_fmt", "yuv420p", "-color_range", "tv", "-b:v", f"{bitrate_kbps}k",
        "-maxrate", f"{maxrate_kbps}k", "-bufsize", f"{bufsize_kbps}k",
        "-x264-params", "vbv-init=0.5", "-an", "-movflags", "+faststart",
        "-movie_timescale", str(int(fps * 1000)), "-brand", "mp42", str(output),
    ]
    if hd:
        return _encode_hd(cmd, output)
    _encode_checked(cmd, output, story)


def _add_soft_dot(
    fx: np.ndarray,
    cx: float,
    cy: float,
    radius: float,
    color_rgb01: tuple[float, float, float],
    intensity: float,
) -> None:
    """Stamp a smooth radial glow dot directly into float32 (H, W, 3) fx buffer."""
    if intensity <= 0.01 or radius < 1.0:
        return
    h, w, _ = fx.shape
    pad = int(math.ceil(radius * 2.1))
    x0 = max(0, int(cx) - pad)
    x1 = min(w, int(cx) + pad + 1)
    y0 = max(0, int(cy) - pad)
    y1 = min(h, int(cy) + pad + 1)
    if x0 >= x1 or y0 >= y1:
        return
    xs = np.arange(x0, x1, dtype=np.float32) - np.float32(cx)
    ys = np.arange(y0, y1, dtype=np.float32) - np.float32(cy)
    dist2 = xs[None, :] ** 2 + ys[:, None] ** 2
    sigma2 = np.float32((radius * 0.60) ** 2)
    falloff = np.exp(-dist2 / (2.0 * sigma2)) * np.float32(intensity)
    fx[y0:y1, x0:x1, 0] += falloff * np.float32(color_rgb01[0])
    fx[y0:y1, x0:x1, 1] += falloff * np.float32(color_rgb01[1])
    fx[y0:y1, x0:x1, 2] += falloff * np.float32(color_rgb01[2])


def _add_star_glint(
    fx: np.ndarray,
    cx: float,
    cy: float,
    arm_len: float,
    color_rgb01: tuple[float, float, float],
    intensity: float,
) -> None:
    """Stamp a crisp 4-point star glint with soft core into float32 (H, W, 3) fx buffer."""
    if intensity <= 0.02 or arm_len < 3.0:
        return
    h, w, _ = fx.shape
    pad = int(math.ceil(arm_len * 1.15))
    x0 = max(0, int(cx) - pad)
    x1 = min(w, int(cx) + pad + 1)
    y0 = max(0, int(cy) - pad)
    y1 = min(h, int(cy) + pad + 1)
    if x0 >= x1 or y0 >= y1:
        return
    xs = np.abs(np.arange(x0, x1, dtype=np.float32) - np.float32(cx))[None, :]
    ys = np.abs(np.arange(y0, y1, dtype=np.float32) - np.float32(cy))[:, None]
    arm_h = np.exp(-xs / np.float32(arm_len * 0.36)) * np.exp(-(ys**2) / np.float32(3.2))
    arm_v = np.exp(-ys / np.float32(arm_len * 0.36)) * np.exp(-(xs**2) / np.float32(3.2))
    core = np.exp(-(xs**2 + ys**2) / np.float32((arm_len * 0.20) ** 2))
    glint = np.clip((arm_h + arm_v) * 0.85 + core * 0.7, 0.0, 1.2) * np.float32(intensity)
    fx[y0:y1, x0:x1, 0] += glint * np.float32(color_rgb01[0])
    fx[y0:y1, x0:x1, 1] += glint * np.float32(color_rgb01[1])
    fx[y0:y1, x0:x1, 2] += glint * np.float32(color_rgb01[2])


def _micro_zoom_shake_base(base_img: Image.Image, scale: float, dx: int, dy: int) -> np.ndarray:
    """Subtle camera impact zoom/shake returning float32 [0,1] RGB array at (tw, th)."""
    tw, th = base_img.size
    if abs(scale - 1.0) < 1e-4 and dx == 0 and dy == 0:
        return np.asarray(base_img, dtype=np.float32) / 255.0
    nw = max(tw, int(round(tw * scale)))
    nh = max(th, int(round(th * scale)))
    scaled = base_img.resize((nw, nh), Image.Resampling.LANCZOS)
    x0 = max(0, min(nw - tw, (nw - tw) // 2 + dx))
    y0 = max(0, min(nh - th, (nh - th) // 2 + dy))
    cropped = scaled.crop((x0, y0, x0 + tw, y0 + th))
    return np.asarray(cropped, dtype=np.float32) / 255.0


def render_quick_loop_video_from_static(
    cover_image_path: Path | str,
    out_mp4_path: Path | str,
    duration_sec: float = 2.5,
    fps: Optional[int] = None,
    preset: QuickVideoPreset = "ambient_light",
    protect_top_text: bool = True,
    mode: Literal["cover", "story"] = "cover",
    hd: Optional[bool] = None,
) -> dict:
    """
    Render a compliant seamless-loop MP4 from a static cover (3:4, 1080x1440, 1~3s)
    or story (3:5, 750x1250, 1~15s, <=1600kbps headroom for story-audio) image.
    Presets:
      - gold_bokeh / gold_sweep / firework_glow / breathing_rim (classic smooth loops)
      - burst_gold: 3D perspective rushing golden foil & coin explosion + volumetric god rays + shockwave
      - firework_blast: full-screen continuous silky multi-ring fireworks + ambient relighting (rock-steady base)
      - angel_radiance: high-saturation divine golden god rays + anamorphic flare + swirling sacred golden dust
    """
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        raise RuntimeError("未找到 ffmpeg，请先安装后再生成视频。")
    if preset not in QUICK_VIDEO_PRESET_CHOICES:
        raise ValueError(f"未知动态预设: {preset}，可选: {', '.join(QUICK_VIDEO_PRESET_CHOICES)}")
    if hd is None:
        hd = mode == "cover" and fps in (None, 30)
    fps = _hd_fps(mode, fps) if hd else (24 if fps is None else fps)
    if mode not in ("cover", "story"):
        raise ValueError(f"未知 quick-video 模式: {mode}，可选: cover, story")
    if mode == "cover":
        if not (1.0 <= duration_sec <= 3.0):
            raise ValueError(f"微信动态封面时长需在 1.0~3.0 秒之间（当前: {duration_sec}s）。")
        tw, th = HD_COVER_SIZE if hd else COVER_VIDEO_SPEC["recommended_size"]
        effective_protect_top = bool(protect_top_text)
        v_bitrate, v_maxrate, v_bufsize = 2150, 2500, 650
    else:
        max_story_dur = float(STORY_VIDEO_SPEC["max_duration"])
        if not (1.0 <= duration_sec <= max_story_dur):
            raise ValueError(f"微信封面故事视频时长需在 1.0~{max_story_dur:.0f} 秒之间（当前: {duration_sec}s）。")
        tw, th = STORY_VIDEO_SPEC["recommended_size"]
        effective_protect_top = False
        v_bitrate, v_maxrate, v_bufsize = 1150, 1300, 400
    if not (12 <= fps <= 30):
        raise ValueError(f"微信动态封面帧率需在 12~30fps 之间（当前: {fps}fps）。")

    delivery = tw, th
    src_rgba = load_rgba(cover_image_path)
    source_size = src_rgba.size
    if hd or mode == "story":
        # Keep the source at working resolution until after compositing.
        unit = 3
        vertical = 4 if hd else 5
        factor = max(math.ceil(3840 / vertical), math.ceil(src_rgba.height / vertical), math.ceil(src_rgba.width / unit))
        tw, th = unit * factor, vertical * factor
    scale_w = tw / 1080.0
    scale_h = th / 1440.0

    if src_rgba.size != (tw, th):
        src_rgba, _ = _fit_fullbleed_with_guard(src_rgba, (tw, th))
    base_rgb = src_rgba.convert("RGB")
    base_f = np.asarray(base_rgb, dtype=np.float32) / 255.0
    luma = 0.299 * base_f[:, :, 0] + 0.587 * base_f[:, :, 1] + 0.114 * base_f[:, :, 2]

    nx = np.linspace(0.0, 1.0, tw, dtype=np.float32)[None, :]
    ny = np.linspace(0.0, 1.0, th, dtype=np.float32)[:, None]
    text_gain = _top_text_fx_gain(nx, ny) if effective_protect_top else None

    total_frames = int(round(duration_sec * fps))
    rng = np.random.default_rng(42)

    n_particles = 34 if preset != "gold_bokeh" else 28
    px = rng.uniform(55.0 * scale_w, tw - 55.0 * scale_w, size=n_particles)
    py_start = rng.uniform(0.0, float(th), size=n_particles)
    pr = rng.uniform(5.0 * scale_w, 18.0 * scale_w, size=n_particles)
    p_phase = rng.random(size=n_particles)
    p_speed = rng.choice([1.0, 2.0], size=n_particles, p=[0.7, 0.3])

    diag_coord = nx * np.float32(0.84) + ny * np.float32(0.54)
    shimmer_gain = np.clip((luma - 0.12) * 1.45, 0.22, 1.0).astype(np.float32)

    edge_dist = np.minimum(np.minimum(nx, 1.0 - nx), np.minimum(ny, 1.0 - ny))
    rim_band = np.exp(-((edge_dist / np.float32(0.068)) ** 2))
    outer_hot = np.exp(-((edge_dist / np.float32(0.022)) ** 2))
    ang_grid = np.arctan2(ny - np.float32(0.5), nx - np.float32(0.5))

    # Polar grid centered at golden hero center (0.5, 0.56) for god rays & shockwaves
    dx_c = nx - np.float32(0.5)
    dy_c = (ny - np.float32(0.56)) * np.float32(th / float(tw))
    r_c = np.sqrt(dx_c**2 + dy_c**2) + np.float32(1e-5)
    ang_c = np.arctan2(dy_c, dx_c)

    # 3D perspective camera-rushing gold foil / coin burst particles (140 particles!)
    rng3d = np.random.default_rng(202799)
    n_3d = 140
    p3_ang = rng3d.uniform(0.0, 2.0 * math.pi, n_3d)
    p3_rad = rng3d.uniform(0.14, 0.92, n_3d)
    p3_phase = rng3d.random(n_3d)
    p3_size = rng3d.uniform(7.0 * scale_w, 19.0 * scale_w, n_3d)
    p3_spin = rng3d.uniform(-4.5, 4.5, n_3d)
    p3_flip = rng3d.uniform(4.0, 10.0, n_3d)

    # Full-screen continuous silk firework_blast clusters (11 overlapping double-ring bursts filling the ENTIRE sky!)
    fw_spec = (
        [
            {"cx": tw * 0.20, "cy": th * 0.27, "t0": 0.00, "r": 210.0 * scale_w, "ca": (1.00, 0.86, 0.42), "cb": (1.00, 0.56, 0.24), "n": 26},
            {"cx": tw * 0.81, "cy": th * 0.24, "t0": 0.34, "r": 225.0 * scale_w, "ca": (0.48, 0.92, 1.00), "cb": (0.88, 0.58, 1.00), "n": 28},
            {"cx": tw * 0.78, "cy": th * 0.62, "t0": 0.67, "r": 185.0 * scale_w, "ca": (1.00, 0.90, 0.52), "cb": (1.00, 0.48, 0.74), "n": 24},
        ]
        if preset == "firework_glow"
        else [
            {"cx": tw * 0.14, "cy": th * 0.14, "t0": 0.00, "r": 295.0 * scale_w, "ca": (1.00, 0.88, 0.34), "cb": (1.00, 0.50, 0.18), "pistil": (0.36, 0.94, 1.00), "n": 50, "launch_dur": 0.11, "launch_h": 170.0 * scale_h},
            {"cx": tw * 0.86, "cy": th * 0.15, "t0": 0.09, "r": 305.0 * scale_w, "ca": (0.30, 0.94, 1.00), "cb": (0.96, 0.36, 1.00), "pistil": (1.00, 0.88, 0.42), "n": 52, "launch_dur": 0.11, "launch_h": 175.0 * scale_h},
            {"cx": tw * 0.50, "cy": th * 0.12, "t0": 0.18, "r": 280.0 * scale_w, "ca": (1.00, 0.92, 0.44), "cb": (0.98, 0.42, 0.82), "pistil": (0.42, 0.94, 1.00), "n": 48},
            {"cx": tw * 0.13, "cy": th * 0.37, "t0": 0.27, "r": 290.0 * scale_w, "ca": (0.36, 0.94, 1.00), "cb": (1.00, 0.86, 0.36), "pistil": (0.98, 0.42, 1.00), "n": 48, "launch_dur": 0.10, "launch_h": 160.0 * scale_h},
            {"cx": tw * 0.87, "cy": th * 0.36, "t0": 0.36, "r": 300.0 * scale_w, "ca": (0.96, 0.40, 1.00), "cb": (1.00, 0.86, 0.34), "pistil": (0.34, 0.94, 1.00), "n": 50, "launch_dur": 0.10, "launch_h": 160.0 * scale_h},
            {"cx": tw * 0.34, "cy": th * 0.24, "t0": 0.45, "r": 265.0 * scale_w, "ca": (1.00, 0.90, 0.44), "cb": (0.38, 0.92, 1.00), "n": 44},
            {"cx": tw * 0.67, "cy": th * 0.25, "t0": 0.54, "r": 265.0 * scale_w, "ca": (1.00, 0.48, 0.78), "cb": (1.00, 0.88, 0.38), "n": 44},
            {"cx": tw * 0.16, "cy": th * 0.63, "t0": 0.63, "r": 265.0 * scale_w, "ca": (1.00, 0.88, 0.38), "cb": (1.00, 0.48, 0.22), "pistil": (0.40, 0.94, 1.00), "n": 44},
            {"cx": tw * 0.84, "cy": th * 0.62, "t0": 0.72, "r": 270.0 * scale_w, "ca": (0.34, 0.94, 1.00), "cb": (0.94, 0.42, 1.00), "pistil": (1.00, 0.90, 0.44), "n": 44},
            {"cx": tw * 0.24, "cy": th * 0.81, "t0": 0.81, "r": 235.0 * scale_w, "ca": (0.98, 0.44, 0.96), "cb": (1.00, 0.90, 0.46), "n": 38},
            {"cx": tw * 0.76, "cy": th * 0.80, "t0": 0.90, "r": 235.0 * scale_w, "ca": (1.00, 0.88, 0.40), "cb": (0.38, 0.94, 1.00), "n": 38},
        ]
    )

    glint_pts = [
        (tw * 0.22, th * 0.36, 28.0 * scale_w, 0.12),
        (tw * 0.78, th * 0.40, 32.0 * scale_w, 0.37),
        (tw * 0.32, th * 0.54, 24.0 * scale_w, 0.58),
        (tw * 0.71, th * 0.58, 26.0 * scale_w, 0.81),
        (tw * 0.50, th * 0.32, 30.0 * scale_w, 0.24),
        (tw * 0.18, th * 0.68, 22.0 * scale_w, 0.66),
    ]

    out_mp4 = Path(out_mp4_path)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        for i, t in enumerate(_loop_phases(total_frames), start=1):
            theta = 2.0 * math.pi * t
            frame_base = base_f
            fx = np.zeros_like(base_f)
            foil_overlay: Optional[Image.Image] = None

            if preset == "ambient_light":
                # Modulate existing values without adding objects or tinting the art.
                gain = 0.065 * (np.cos(theta - 3.0 * nx) - np.cos(3.0 * nx))
                fx = base_f * (1.0 - luma[:, :, None]) * gain[:, :, None]
            elif preset == "gold_bokeh":
                for k in range(n_particles):
                    local_t = (t + float(p_phase[k])) % 1.0
                    y = (py_start[k] - local_t * 240.0 * scale_h) % th
                    x = px[k] + 16.0 * scale_w * math.sin(2.0 * math.pi * local_t)
                    alpha = 0.68 * math.sin(math.pi * local_t)
                    _add_soft_dot(fx, x, y, float(pr[k]), (1.0, 0.91, 0.62), alpha)

            elif preset == "gold_sweep":
                pos = -0.35 + t * 2.08
                beam_core = np.exp(-(((diag_coord - np.float32(pos)) / np.float32(0.085)) ** 2))
                beam_wide = np.exp(-(((diag_coord - np.float32(pos - 0.04)) / np.float32(0.22)) ** 2))
                pos2 = -0.35 + ((t + 0.5) % 1.0) * 2.08
                beam2 = np.exp(-(((diag_coord - np.float32(pos2)) / np.float32(0.14)) ** 2)) * np.float32(0.32)

                sweep_field = (beam_core * np.float32(0.55) + beam_wide * np.float32(0.24) + beam2) * shimmer_gain
                fx[:, :, 0] += sweep_field * np.float32(1.00)
                fx[:, :, 1] += sweep_field * np.float32(0.84)
                fx[:, :, 2] += sweep_field * np.float32(0.42)

                for k in range(n_particles):
                    local_t = (t * float(p_speed[k]) + float(p_phase[k])) % 1.0
                    y = (py_start[k] - local_t * 260.0 * scale_h) % th
                    x = px[k] + 18.0 * scale_w * math.sin(2.0 * math.pi * local_t)
                    alpha = 0.72 * (math.sin(math.pi * local_t) ** 1.2)
                    col = (1.0, 0.90, 0.54) if k % 3 != 0 else (1.0, 0.97, 0.82)
                    _add_soft_dot(fx, x, y, float(pr[k]) * 0.9, col, alpha)
                for gx_p, gy_p, glen, gphase in glint_pts:
                    gt = (t + gphase) % 1.0
                    g_strength = max(0.0, math.sin(math.pi * gt)) ** 2.4
                    _add_star_glint(fx, gx_p, gy_p, glen * (0.6 + 0.5 * g_strength), (1.0, 0.94, 0.70), g_strength * 0.95)

            elif preset == "firework_glow":
                amb = np.float32(0.06 + 0.04 * math.sin(theta))
                corner_glow = np.exp(-((nx - np.float32(0.2)) ** 2 + (ny - np.float32(0.27)) ** 2) / np.float32(0.12))
                corner_glow2 = np.exp(-((nx - np.float32(0.8)) ** 2 + (ny - np.float32(0.24)) ** 2) / np.float32(0.12))
                fx[:, :, 0] += corner_glow * amb * np.float32(1.0) + corner_glow2 * amb * np.float32(0.45)
                fx[:, :, 1] += corner_glow * amb * np.float32(0.75) + corner_glow2 * amb * np.float32(0.85)
                fx[:, :, 2] += corner_glow * amb * np.float32(0.35) + corner_glow2 * amb * np.float32(1.0)
                fx += _render_silk_fireworks_hdr(
                    tw,
                    th,
                    fw_spec,
                    t,
                    gravity_scale=0.55 * scale_h,
                    line_scale=0.78 * scale_w,
                    seed=2027,
                ) * np.float32(0.72)

            elif preset == "breathing_rim":
                sweep1 = np.float32(0.5) + np.float32(0.5) * np.cos(ang_grid - np.float32(theta))
                sweep2 = np.float32(0.5) + np.float32(0.5) * np.cos(ang_grid - np.float32(theta + math.pi))
                breath = np.float32(0.70 + 0.30 * math.sin(theta))
                rim_a = (rim_band * np.float32(0.42) + outer_hot * np.float32(0.52)) * (sweep1**1.8) * breath
                rim_b = (rim_band * np.float32(0.36) + outer_hot * np.float32(0.44)) * (sweep2**1.8) * breath

                fx[:, :, 0] += rim_a * np.float32(1.00) + rim_b * np.float32(0.40)
                fx[:, :, 1] += rim_a * np.float32(0.80) + rim_b * np.float32(0.88)
                fx[:, :, 2] += rim_a * np.float32(0.36) + rim_b * np.float32(1.00)

                for k in range(24):
                    local_t = (t + float(p_phase[k])) % 1.0
                    y = (py_start[k] - local_t * 210.0 * scale_h) % th
                    x = px[k] + 12.0 * scale_w * math.sin(2.0 * math.pi * local_t)
                    alpha = 0.55 * math.sin(math.pi * local_t)
                    col = (1.0, 0.90, 0.58) if k % 3 != 0 else (0.62, 0.92, 1.0)
                    _add_soft_dot(fx, x, y, float(pr[k]) * 0.72, col, alpha)

            elif preset == "burst_gold":
                # Locked rock-steady base image (ZERO trembling/zoom!), pure 3D rushing gold explosion + volumetric rays!
                frame_base = base_f

                # 1. Rotating volumetric golden god rays radiating from hero center
                rays = np.power(
                    np.clip(0.5 + 0.5 * np.cos(ang_c * np.float32(14.0) - np.float32(theta)), 0.0, 1.0),
                    np.float32(3.2),
                )
                ray_mask = np.exp(-((r_c / np.float32(0.88)) ** 2)) * np.clip(r_c * np.float32(3.0), 0.0, 1.0)
                ray_str = rays * ray_mask * np.float32(0.24 + 0.12 * math.sin(theta))
                fx[:, :, 0] += ray_str * np.float32(1.00)
                fx[:, :, 1] += ray_str * np.float32(0.78)
                fx[:, :, 2] += ray_str * np.float32(0.28)

                # 2. Expanding golden energy shockwave ring twice per loop
                for w_off in (0.0, 0.5):
                    wt = (t + w_off) % 1.0
                    ring_r = np.float32(0.06 + wt * 0.88)
                    ring_band = np.exp(-(((r_c - ring_r) / np.float32(0.032)) ** 2)) * np.float32((1.0 - wt) * 0.48)
                    fx[:, :, 0] += ring_band * np.float32(1.00)
                    fx[:, :, 1] += ring_band * np.float32(0.84)
                    fx[:, :, 2] += ring_band * np.float32(0.36)

                # 3. 140 3D perspective rushing golden foil shards + glowing bokeh flying toward camera!
                foil_overlay = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
                f_draw = ImageDraw.Draw(foil_overlay)
                foil_cols = [(255, 224, 96), (255, 192, 42), (255, 248, 198), (255, 162, 34)]
                margin_3d_w = 40.0 * scale_w
                margin_3d_h = 40.0 * scale_h
                for k in range(n_3d):
                    lt = (t + float(p3_phase[k])) % 1.0
                    z = 1.05 - 0.91 * (lt**1.35)
                    proj = 0.58 / max(0.12, z)
                    sx = tw * 0.5 + math.cos(float(p3_ang[k])) * float(p3_rad[k]) * tw * 0.34 * proj
                    sy = th * 0.54 + math.sin(float(p3_ang[k])) * float(p3_rad[k]) * th * 0.28 * proj + 35.0 * scale_h * (lt**2)
                    if sx < -margin_3d_w or sx > tw + margin_3d_w or sy < -margin_3d_h or sy > th + margin_3d_h:
                        continue
                    fade = min(1.0, lt * 4.5) * min(1.0, (1.0 - lt) * 4.5)
                    sz = float(p3_size[k]) * (0.45 + 0.95 * (1.0 / max(0.22, z)))
                    if k % 3 == 0:
                        _add_soft_dot(fx, sx, sy, sz * 0.72, (1.0, 0.88, 0.45), fade * 0.82)
                    else:
                        ang = float(p3_ang[k]) + lt * float(p3_spin[k]) * math.pi
                        fc = math.cos(lt * float(p3_flip[k]) * math.pi)
                        col = (255, 254, 232) if abs(fc) > 0.86 else foil_cols[k % len(foil_cols)]
                        alp = int(min(255, 245 * fade))
                        _draw_rotated_foil(f_draw, sx, sy, sz, sz * 0.52, ang, fc, (col[0], col[1], col[2], alp))

            elif preset == "firework_blast":
                # Rock-steady locked camera (ZERO shake, ZERO scale bounce!) + FULL-SCREEN 11-cluster continuous silk fireworks!
                frame_base = base_f
                relight_rgb = np.zeros_like(base_f)

                for b in fw_spec:
                    dur = float(b.get("dur", 0.88))
                    lt = (t - float(b["t0"])) % 1.0
                    if lt > dur:
                        continue
                    prog = lt / dur
                    # Smooth subject highlight relighting (preserves deep velvet night-sky contrast, zero camera shake!)
                    if prog < 0.30:
                        flash = (1.0 - prog / 0.30) ** 1.55
                        bx_n, by_n = float(b["cx"]) / tw, float(b["cy"]) / th
                        light_fall = np.exp(-((nx - np.float32(bx_n)) ** 2 + (ny - np.float32(by_n)) ** 2) / np.float32(0.22))
                        lit = light_fall * np.float32(flash * 0.28) * np.power(shimmer_gain, np.float32(1.8))
                        relight_rgb[:, :, 0] += lit * np.float32(b["ca"][0])
                        relight_rgb[:, :, 1] += lit * np.float32(b["ca"][1])
                        relight_rgb[:, :, 2] += lit * np.float32(b["ca"][2])

                fx += _render_silk_fireworks_hdr(
                    tw,
                    th,
                    fw_spec,
                    t,
                    gravity_scale=0.95 * scale_h,
                    line_scale=0.86 * scale_w,
                    seed=2027,
                )

                # Soft falling embers & shimmering stardust across the whole night sky
                for k in range(38):
                    local_t = (t + float(p3_phase[k])) % 1.0
                    ex = (float(p3_ang[k]) / (2.0 * math.pi)) * tw
                    ey = (float(p3_rad[k]) * th + local_t * 210.0 * scale_h) % th
                    efade = math.sin(math.pi * local_t) ** 0.8
                    ecol = (1.0, 0.88, 0.42) if k % 3 == 0 else ((0.36, 0.94, 1.0) if k % 3 == 1 else (0.96, 0.44, 1.0))
                    _add_soft_dot(fx, ex, ey, 3.6 * scale_w, ecol, efade * 0.62)

                fx += relight_rgb

            elif preset == "angel_radiance":
                # Rock-steady locked camera (ZERO scale pulse!) + high-saturation divine rotating god rays & sacred dust
                frame_base = base_f

                # 1. Dual counter-rotating volumetric golden god rays
                r1 = np.power(np.clip(0.5 + 0.5 * np.cos(ang_c * np.float32(16.0) - np.float32(theta)), 0.0, 1.0), np.float32(3.4))
                r2 = np.power(np.clip(0.5 + 0.5 * np.cos(ang_c * np.float32(10.0) + np.float32(theta)), 0.0, 1.0), np.float32(2.6))
                rad_env = np.exp(-((r_c / np.float32(0.92)) ** 2))
                god_rays = (r1 * np.float32(0.34) + r2 * np.float32(0.20)) * rad_env * np.float32(0.82 + 0.24 * math.sin(theta))
                fx[:, :, 0] += god_rays * np.float32(1.00)
                fx[:, :, 1] += god_rays * np.float32(0.76)
                fx[:, :, 2] += god_rays * np.float32(0.22)

                # 2. High-saturation warm gold specular bloom on bright golden areas of cover
                gold_pulse = np.float32(0.18 + 0.16 * (0.5 + 0.5 * math.sin(theta))) * np.power(shimmer_gain, np.float32(1.6))
                fx[:, :, 0] += gold_pulse * np.float32(1.00)
                fx[:, :, 1] += gold_pulse * np.float32(0.78)
                fx[:, :, 2] += gold_pulse * np.float32(0.24)

                # 3. Sweeping cinematic anamorphic golden lens flare across upper-mid hero zone
                flare_strength = max(0.0, math.sin(theta)) ** 2.2
                if flare_strength > 0.02:
                    fy_band = np.exp(-(((ny - np.float32(0.46)) / np.float32(0.018)) ** 2))
                    fx_band = np.exp(-(((nx - np.float32(0.50)) / np.float32(0.46)) ** 2))
                    flare = fy_band * fx_band * np.float32(flare_strength * 0.72)
                    fx[:, :, 0] += flare * np.float32(1.00)
                    fx[:, :, 1] += flare * np.float32(0.90)
                    fx[:, :, 2] += flare * np.float32(0.56)

                # 4. 96 swirling sacred golden dust & rushing divine sparks + crisp star glints
                margin_ang_w = 30.0 * scale_w
                margin_ang_h = 30.0 * scale_h
                for k in range(96):
                    lt = (t + float(p3_phase[k])) % 1.0
                    z = 1.0 - 0.80 * (lt**1.2)
                    proj = 0.54 / max(0.18, z)
                    swirl = float(p3_ang[k]) + lt * 0.85
                    sx = tw * 0.5 + math.cos(swirl) * float(p3_rad[k]) * tw * 0.36 * proj
                    sy = th * 0.62 + math.sin(swirl) * float(p3_rad[k]) * th * 0.28 * proj - lt * 240.0 * scale_h
                    if sx < -margin_ang_w or sx > tw + margin_ang_w or sy < -margin_ang_h or sy > th + margin_ang_h:
                        continue
                    fade = math.sin(math.pi * lt) ** 0.75
                    rad = float(p3_size[k]) * (0.45 + 0.55 / max(0.25, z))
                    col = (1.0, 0.88, 0.40) if k % 3 != 0 else (1.0, 0.98, 0.84)
                    _add_soft_dot(fx, sx, sy, rad * 0.68, col, fade * 0.86)

                for gx_p, gy_p, glen, gphase in glint_pts:
                    gt = (t + gphase) % 1.0
                    gs = max(0.0, math.sin(math.pi * gt)) ** 2.0
                    _add_star_glint(fx, gx_p, gy_p, glen * (0.8 + 0.7 * gs), (1.0, 0.94, 0.62), gs * 1.05)

            elif preset == "studio_3d_sweep":
                # Rock-steady 3D studio enhancement for single-image 3D covers:
                # luma-weighted specular sweep + soft dual-side depth rim glow + clean studio star glints
                frame_base = base_f
                spec_gain = np.power(shimmer_gain, np.float32(1.25))

                pos1 = -0.35 + t * 2.08
                beam_hi = np.exp(-(((diag_coord - np.float32(pos1)) / np.float32(0.068)) ** 2)) * np.float32(0.62)
                beam_wide = np.exp(-(((diag_coord - np.float32(pos1 - 0.03)) / np.float32(0.19)) ** 2)) * np.float32(0.22)
                sweep = (beam_hi + beam_wide) * spec_gain
                fx[:, :, 0] += sweep * np.float32(1.00)
                fx[:, :, 1] += sweep * np.float32(0.95)
                fx[:, :, 2] += sweep * np.float32(0.84)

                # Subtle dual-side studio silhouette/depth breathing glow in the middle subject zone
                mid_y = np.exp(-(((ny - np.float32(0.58)) / np.float32(0.24)) ** 2))
                side_l = np.exp(-(((nx - np.float32(0.14)) / np.float32(0.16)) ** 2)) * mid_y
                side_r = np.exp(-(((nx - np.float32(0.86)) / np.float32(0.16)) ** 2)) * mid_y
                br = np.float32(0.12 + 0.08 * math.sin(theta))
                fx[:, :, 0] += (side_l + side_r) * br * np.float32(1.00)
                fx[:, :, 1] += (side_l + side_r) * br * np.float32(0.88)
                fx[:, :, 2] += (side_l + side_r) * br * np.float32(0.64)

                for k in range(22):
                    local_t = (t + float(p_phase[k])) % 1.0
                    y = (py_start[k] - local_t * 170.0 * scale_h) % th
                    x = px[k] + 10.0 * scale_w * math.sin(2.0 * math.pi * local_t)
                    alp = 0.42 * (math.sin(math.pi * local_t) ** 1.3)
                    _add_soft_dot(fx, x, y, float(pr[k]) * 0.65, (1.0, 0.96, 0.86), alp)

                for gx_p, gy_p, glen, gphase in glint_pts:
                    gt = (t + gphase) % 1.0
                    gs = max(0.0, math.sin(math.pi * gt)) ** 2.6
                    _add_star_glint(fx, gx_p, gy_p, glen * (0.55 + 0.45 * gs), (1.0, 0.97, 0.88), gs * 0.85)

            blended = _screen_blend(frame_base, fx, text_gain)
            out_u8 = np.clip(blended * 255.0 + 0.5, 0, 255).astype(np.uint8)
            frame_pil = Image.fromarray(out_u8)
            if foil_overlay is not None:
                if text_gain is not None:
                    alpha = np.asarray(foil_overlay.getchannel("A")) * text_gain
                    foil_overlay.putalpha(Image.fromarray(np.rint(alpha).astype(np.uint8)))
                frame_pil = Image.alpha_composite(frame_pil.convert("RGBA"), foil_overlay).convert("RGB")
            frame_pil = frame_pil.resize(delivery, Image.Resampling.LANCZOS)
            frame_pil.save(tmp_path / f"{i:05d}.png", compress_level=1)

        _encode_cover_png_frames(
            ffmpeg_bin,
            tmp_path,
            out_mp4,
            fps,
            story=mode == "story", bitrate_kbps=v_bitrate,
            maxrate_kbps=v_maxrate,
            bufsize_kbps=v_bufsize, hd=hd,
        )

    return {
        "path": str(out_mp4),
        "mode": mode,
        "resolution": list(delivery), "working_size": [tw, th], "source_size": list(source_size),
        "interpolation": source_size[1] < th,
        "preset": preset,
        "frames": total_frames,
        "fps": fps,
        "duration_sec": duration_sec,
        "bytes": out_mp4.stat().st_size,
        "size_kb": round(out_mp4.stat().st_size / 1024, 1),
    }


def generate_synced_cover_and_pendant(
    cover_path: Path | str,
    pendant_path: Path | str,
    out_cover_video: Path | str,
    out_pendant_zip: Path | str,
    cover_preset: QuickVideoPreset = "ambient_light",
    pendant_motion: PendantMotion = "plain_wave",
    duration_sec: float = 2.0,
    fps: int = 24,
    amplitude_px: float = 8.0,
    swing_deg: float = 2.2,
    protect_top_text: bool = True,
    hd: Optional[bool] = None,
) -> dict:
    """Render both layers on one period, keeping the pendant at 24fps."""
    if hd is None:
        hd = True
    if fps != SEQ_FPS:
        raise ValueError(f"动态挂件固定以 {SEQ_FPS}fps 播放，联动封面须使用同一帧率。")
    if not math.isfinite(duration_sec):
        raise ValueError("联动时长必须为有限数值。")
    frames = max(SEQ_MIN_FRAMES, min(SEQ_MAX_FRAMES, round(duration_sec * fps)))
    if hd:
        # 4 pendant frames and 5 HD frames share a 1/6 second period.
        frames = 4 * round(min(3.0, max(1.0, duration_sec)) * 6)
    eff_duration = frames / float(fps)
    cover_video, pendant_zip = Path(out_cover_video), Path(out_pendant_zip)
    if cover_video.resolve() == pendant_zip.resolve():
        raise ValueError("联动视频和挂件 ZIP 必须使用不同的输出路径。")
    cover_video.parent.mkdir(parents=True, exist_ok=True)
    pendant_zip.parent.mkdir(parents=True, exist_ok=True)

    # Stage both files before publishing the pair so a rendering failure leaves prior outputs intact.
    with tempfile.TemporaryDirectory(dir=cover_video.parent) as cover_dir, tempfile.TemporaryDirectory(
        dir=pendant_zip.parent
    ) as pendant_dir:
        staged_video = Path(cover_dir) / "cover.mp4"
        staged_zip = Path(pendant_dir) / "pendant.zip"
        render_quick_loop_video_from_static(
            cover_path, staged_video, duration_sec=eff_duration, fps=HD_COVER_FPS if hd else SEQ_FPS, hd=hd,
            preset=cover_preset, protect_top_text=protect_top_text,
        )
        generate_animated_pendant_zip(
            pendant_path, staged_zip, frames=frames, motion=pendant_motion,
            amplitude_px=amplitude_px, swing_deg=swing_deg,
            max_zip_bytes=HD_SAFE_BYTES["cover_pendant_seq"] if hd else None,
        )
        if hd:
            from .validator import validate_asset
            check = validate_asset(staged_zip, "cover_pendant_seq", require_hd=True)
            if not check["passed"]:
                raise ValueError("高清联动挂件校验失败：" + "；".join(check["errors"]))
        staged_video.replace(cover_video)
        staged_zip.replace(pendant_zip)

    return {
        "frames": frames,
        "fps": SEQ_FPS,
        "duration_sec": eff_duration,
        "cover_video": str(cover_video),
        "pendant_zip": str(pendant_zip),
        "phase_synced": True,
        **({"cover_fps": HD_COVER_FPS, "cover_frames": frames * 5 // 4} if hd else {}),
    }


def _living_motion_params(phi: float, motion: LivingMotion) -> dict[str, float]:
    """
    Compute seamless periodic elastic motion parameters.
    All offsets/angles/bends evaluate to 0 (and sy_el == 1.0) at phi == 0 so Frame 0 is 100% upright & centered.
    """
    if motion == "float_breath":
        return {
            "dx_sway": 8.0 * math.sin(2.0 * phi),
            "dy_hop": -18.0 * math.sin(2.0 * phi),
            "theta_rad": math.radians(3.5 * math.sin(2.0 * phi)),
            "sy_el": 1.0 + 0.030 * math.sin(2.0 * phi),
            "bend_amp": 10.0 * math.sin(2.0 * phi),
            "shear_amp": -6.0 * math.sin(2.0 * phi),
            "persp_amp": 0.015 * math.sin(2.0 * phi),
            "kick_amp": 4.0 * math.sin(2.0 * phi),
        }
    if motion == "excited_shimmy":
        return {
            "dx_sway": 18.0 * math.sin(2.0 * phi) + 8.0 * math.sin(6.0 * phi),
            "dy_hop": -14.0 * math.sin(4.0 * phi),
            "theta_rad": math.radians(7.5 * math.sin(2.0 * phi) + 4.5 * math.sin(6.0 * phi)),
            "sy_el": 1.0 + 0.060 * math.sin(4.0 * phi) + 0.020 * math.sin(8.0 * phi),
            "bend_amp": 24.0 * math.sin(2.0 * phi) + 12.0 * math.sin(6.0 * phi),
            "shear_amp": -16.0 * math.sin(2.0 * phi) + 8.0 * math.sin(6.0 * phi),
            "persp_amp": 0.038 * math.sin(2.0 * phi),
            "kick_amp": 12.0 * math.sin(2.0 * phi),
        }
    if motion == "swing_hop":
        return {
            "dx_sway": 24.0 * math.sin(2.0 * phi),
            "dy_hop": -20.0 * math.sin(4.0 * phi),
            "theta_rad": math.radians(11.0 * math.sin(2.0 * phi)),
            "sy_el": 1.0 + 0.055 * math.sin(4.0 * phi),
            "bend_amp": 18.0 * math.sin(2.0 * phi),
            "shear_amp": -18.0 * math.sin(2.0 * phi),
            "persp_amp": 0.035 * math.sin(2.0 * phi),
            "kick_amp": 14.0 * math.sin(2.0 * phi),
        }
    # Default: "wiggle_bounce" — joyous Pixar-style 2-cycle S-curve hip-wiggle + squash & stretch
    return {
        "dx_sway": 26.0 * math.sin(2.0 * phi),
        "dy_hop": -16.0 * math.sin(4.0 * phi) - 5.0 * math.sin(2.0 * phi),
        "theta_rad": math.radians(9.5 * math.sin(2.0 * phi) + 2.5 * math.sin(6.0 * phi)),
        "sy_el": 1.0 + 0.068 * math.sin(4.0 * phi),
        "bend_amp": 30.0 * math.sin(2.0 * phi) + 10.0 * math.sin(4.0 * phi),
        "shear_amp": -22.0 * math.sin(2.0 * phi),
        "persp_amp": 0.045 * math.sin(2.0 * phi),
        "kick_amp": 14.0 * math.sin(2.0 * phi),
    }


def _warp_subject_elastic(
    src_arr: np.ndarray,
    canvas_size: tuple[int, int],
    cx0: float,
    cy0: float,
    base_scale: float,
    p: dict[str, float],
) -> Image.Image:
    """Vectorized NumPy subpixel bilinear ROI warp with volume-preserving squash & stretch."""
    W, H = canvas_size
    sh, sw, _ = src_arr.shape
    scx = 0.5 * sw
    scy = 0.5 * sh
    half_h = max(1.0, 0.5 * sh)
    half_w = max(1.0, 0.5 * sw)

    sy_el = p["sy_el"]
    sx_el = 1.0 / math.sqrt(max(0.5, sy_el))
    sx = base_scale * sx_el
    sy = base_scale * sy_el

    cx = cx0 + p["dx_sway"]
    cy = cy0 + p["dy_hop"]
    cos_t = math.cos(p["theta_rad"])
    sin_t = math.sin(p["theta_rad"])

    pad_w = int(math.ceil(sw * base_scale * 0.80 + 130))
    pad_h = int(math.ceil(sh * base_scale * 0.78 + 110))
    rx0 = max(0, int(cx0) - pad_w)
    rx1 = min(W, int(cx0) + pad_w)
    ry0 = max(0, int(cy0) - pad_h)
    ry1 = min(H, int(cy0) + pad_h)
    if rx0 >= rx1 or ry0 >= ry1:
        return Image.new("RGBA", (W, H), (0, 0, 0, 0))

    yy, xx = np.mgrid[ry0:ry1, rx0:rx1].astype(np.float32)
    dx = xx - np.float32(cx)
    dy = yy - np.float32(cy)
    lx = np.float32(cos_t) * dx + np.float32(sin_t) * dy
    ly = np.float32(-sin_t) * dx + np.float32(cos_t) * dy

    u0 = lx / np.float32(sx)
    v0 = ly / np.float32(sy)
    vn = np.clip(v0 / np.float32(half_h), -1.25, 1.25)
    un = np.clip(u0 / np.float32(half_w), -1.25, 1.25)

    bend_x = np.float32(p["bend_amp"]) * (vn * vn - np.float32(0.36))
    shear_x = np.float32(p["shear_amp"]) * vn
    persp = np.float32(1.0) + np.float32(p["persp_amp"]) * vn
    kick_y = np.float32(p["kick_amp"]) * un * np.maximum(np.float32(0.0), vn)

    u = (u0 - bend_x - shear_x) / persp + np.float32(scx)
    v = (v0 - kick_y) + np.float32(scy)

    valid = (u >= 0.0) & (u <= sw - 1.001) & (v >= 0.0) & (v <= sh - 1.001)
    uc = np.clip(u, 0.0, sw - 1.001)
    vc = np.clip(v, 0.0, sh - 1.001)
    x_i = uc.astype(np.int32)
    y_i = vc.astype(np.int32)
    fx = (uc - x_i)[:, :, None]
    fy = (vc - y_i)[:, :, None]

    c00 = src_arr[y_i, x_i]
    c10 = src_arr[y_i, x_i + 1]
    c01 = src_arr[y_i + 1, x_i]
    c11 = src_arr[y_i + 1, x_i + 1]

    sampled = (
        c00 * (1.0 - fx) * (1.0 - fy)
        + c10 * fx * (1.0 - fy)
        + c01 * (1.0 - fx) * fy
        + c11 * fx * fy
    )
    sampled *= valid[:, :, None]

    out = np.zeros((H, W, 4), dtype=np.uint8)
    out[ry0:ry1, rx0:rx1] = np.clip(sampled + 0.5, 0, 255).astype(np.uint8)
    return Image.fromarray(out)


def _apply_3d_subject_lighting(
    sub_frame: Image.Image,
    cx: float,
    cy: float,
    half_w: float,
    half_h: float,
    phi: float,
    lighting: LivingLighting,
) -> Image.Image:
    """
    Inject real-time 3D directional rim light + luma-weighted surface specular sweep strictly inside
    the active subject alpha bbox (~6ms/frame), giving standalone 3D subjects true studio depth.
    """
    if lighting == "none":
        return sub_frame

    bbox = sub_frame.getbbox()
    if not bbox:
        return sub_frame
    pad = 8
    x0 = max(0, bbox[0] - pad)
    y0 = max(0, bbox[1] - pad)
    x1 = min(sub_frame.width, bbox[2] + pad)
    y1 = min(sub_frame.height, bbox[3] + pad)

    patch = sub_frame.crop((x0, y0, x1, y1))
    arr = np.asarray(patch, dtype=np.float32)
    alpha01 = arr[:, :, 3] / np.float32(255.0)
    a_blur = np.asarray(patch.getchannel("A").filter(ImageFilter.GaussianBlur(radius=6.0)), dtype=np.float32) / np.float32(255.0)
    rim = np.clip((alpha01 - a_blur) * np.float32(2.8), 0.0, 1.0) * (alpha01 > np.float32(0.12))

    ph, pw = arr.shape[:2]
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    nx = (xx - np.float32(cx)) / np.float32(max(1.0, half_w))
    ny = (yy - np.float32(cy)) / np.float32(max(1.0, half_h))

    rgb01 = arr[:, :, :3] / np.float32(255.0)
    luma = np.float32(0.299) * rgb01[:, :, 0] + np.float32(0.587) * rgb01[:, :, 1] + np.float32(0.114) * rgb01[:, :, 2]

    t_norm = phi / (2.0 * math.pi)
    sweep_pos = -1.6 + ((t_norm * 2.0 + 0.12) % 1.0) * 3.2
    diag = nx * np.float32(0.82) + ny * np.float32(0.57) - np.float32(sweep_pos)
    sweep_band = np.exp(-((diag / np.float32(0.22)) ** 2)) * (alpha01 > np.float32(0.15))
    spec = sweep_band * (np.float32(0.26) + np.float32(0.74) * luma)

    fx = np.zeros((ph, pw, 3), dtype=np.float32)
    if lighting == "warm_gold":
        dir_w = np.float32(0.55) + np.float32(0.45) * np.clip(
            nx * np.float32(math.cos(phi)) + ny * np.float32(-0.55), -0.4, 1.0
        )
        rim_str = rim * dir_w * np.float32(0.72)
        fx[:, :, 0] += rim_str * np.float32(1.00) + spec * np.float32(0.32)
        fx[:, :, 1] += rim_str * np.float32(0.86) + spec * np.float32(0.27)
        fx[:, :, 2] += rim_str * np.float32(0.42) + spec * np.float32(0.14)
    elif lighting == "studio_rim":
        side_w = np.clip(np.abs(nx) * np.float32(1.15) - ny * np.float32(0.25), 0.25, 1.0)
        rim_str = rim * side_w * np.float32(0.82)
        fx[:, :, 0] += rim_str * np.float32(1.00) + spec * np.float32(0.36)
        fx[:, :, 1] += rim_str * np.float32(0.97) + spec * np.float32(0.35)
        fx[:, :, 2] += rim_str * np.float32(0.90) + spec * np.float32(0.31)
    elif lighting == "cyber_neon":
        left_w = np.clip(-nx * np.float32(1.2) + np.float32(0.35), 0.0, 1.0)
        right_w = np.clip(nx * np.float32(1.2) + np.float32(0.35), 0.0, 1.0)
        pulse = np.float32(0.78 + 0.22 * math.sin(2.0 * phi))
        rim_l = rim * left_w * pulse * np.float32(0.95)
        rim_r = rim * right_w * pulse * np.float32(0.95)
        fx[:, :, 0] += rim_l * np.float32(0.22) + rim_r * np.float32(1.00) + spec * np.float32(0.22)
        fx[:, :, 1] += rim_l * np.float32(0.94) + rim_r * np.float32(0.30) + spec * np.float32(0.30)
        fx[:, :, 2] += rim_l * np.float32(1.00) + rim_r * np.float32(0.88) + spec * np.float32(0.36)
    else:  # dreamy_halo
        dir_w = np.float32(0.60) + np.float32(0.40) * np.clip(-ny * np.float32(0.75) + np.float32(0.35), 0.0, 1.0)
        rim_str = rim * dir_w * np.float32(0.68)
        fx[:, :, 0] += rim_str * np.float32(1.00) + spec * np.float32(0.28)
        fx[:, :, 1] += rim_str * np.float32(0.88) + spec * np.float32(0.24)
        fx[:, :, 2] += rim_str * np.float32(0.78) + spec * np.float32(0.20)

    blended = _screen_blend(rgb01, fx)
    mask_keep = (alpha01 > np.float32(0.01))[:, :, None]
    out_rgb = np.where(mask_keep, blended * np.float32(255.0), arr[:, :, :3])
    out_arr = np.dstack([np.clip(out_rgb + 0.5, 0, 255), arr[:, :, 3]]).astype(np.uint8)

    out_img = sub_frame.copy()
    out_img.paste(Image.fromarray(out_arr), (x0, y0))
    return out_img


def _add_volumetric_backlight_rays(
    bg_arr: np.ndarray,
    xx: np.ndarray,
    yy: np.ndarray,
    cx: float,
    cy: float,
    tw: int,
    th: int,
    phi: float,
    lighting: LivingLighting,
) -> None:
    """Add soft volumetric light rays BEHIND the foreground 3D subject to create instant depth occlusion."""
    if lighting == "none":
        return
    dx = (xx - np.float32(cx)) / np.float32(tw)
    dy = (yy - np.float32(cy)) / np.float32(tw)
    r = np.sqrt(dx * dx + dy * dy) + np.float32(1e-5)
    ang = np.arctan2(dy, dx)

    rays = np.power(
        np.clip(np.float32(0.5) + np.float32(0.5) * np.cos(ang * np.float32(12.0) - np.float32(phi)), 0.0, 1.0),
        np.float32(3.2),
    )
    top_protect = np.clip((yy - np.float32(th * 0.28)) / np.float32(th * 0.16), 0.12, 1.0)
    mask = np.exp(-((r / np.float32(0.52)) ** 2)) * np.clip(r * np.float32(3.2), 0.0, 1.0) * top_protect

    if lighting == "warm_gold":
        col, gain = (1.00, 0.82, 0.34), 0.16 + 0.06 * math.sin(2.0 * phi)
    elif lighting == "studio_rim":
        col, gain = (1.00, 0.96, 0.88), 0.10 + 0.04 * math.sin(2.0 * phi)
    elif lighting == "cyber_neon":
        col, gain = (0.28, 0.88, 1.00), 0.16 + 0.06 * math.sin(2.0 * phi)
    else:  # dreamy_halo
        col, gain = (1.00, 0.84, 0.72), 0.13 + 0.05 * math.sin(2.0 * phi)

    field = rays * mask * np.float32(gain)
    bg_arr[:, :, 0] += np.float32(255.0) * field * np.float32(col[0])
    bg_arr[:, :, 1] += np.float32(255.0) * field * np.float32(col[1])
    bg_arr[:, :, 2] += np.float32(255.0) * field * np.float32(col[2])


def render_living_subject_video(
    bg_path: Path | str,
    subject_path: Path | str,
    out_mp4_path: Path | str,
    bg_mode: Literal["auto", "keep", "black", "white", "edge", "chroma_blue", "chroma_green"] = "auto",
    motion: LivingMotion = "float_breath",
    lighting: LivingLighting = "none",
    parallax: bool = True,
    duration_sec: float = 3.0,
    fps: Optional[int] = None,
    subject_scale: float = 0.72,
    center_y: float = 0.61,
    with_ribbons: bool = True,
    with_stardust: bool = True,
    static_out_path: Optional[Path | str] = None,
    aligned: bool = False,
    hd: Optional[bool] = None,
) -> dict:
    """
    Universal 3D/layered living cover compositor:
    Extracts standalone subject (chroma-blue/green studio or transparent PNG), renders 2.5D depth parallax
    backdrop + behind-subject volumetric backlight + dynamic contact shadow, applies elastic whole-body motion,
    and injects real-time 3D directional rim light + surface specular sweep.
    Aligned layers retain their original placement at frame zero.
    """
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        raise RuntimeError("未找到 ffmpeg，请先安装后再生成视频。")
    if hd is None:
        hd = fps in (None, 30)
    fps = _hd_fps("cover", fps) if hd else (24 if fps is None else fps)
    if motion not in LIVING_MOTION_CHOICES:
        raise ValueError(f"未知整机动效模式: {motion}，可选: {', '.join(LIVING_MOTION_CHOICES)}")
    if lighting not in LIVING_LIGHTING_CHOICES:
        raise ValueError(f"未知 3D 光效预设: {lighting}，可选: {', '.join(LIVING_LIGHTING_CHOICES)}")
    if not (1.0 <= duration_sec <= 3.0):
        raise ValueError(f"微信动态封面时长需在 1.0~3.0 秒之间（当前: {duration_sec}s）。")
    if not (12 <= fps <= 30):
        raise ValueError(f"微信动态封面帧率需在 12~30fps 之间（当前: {fps}fps）。")

    tw, th = HD_COVER_SIZE if hd else COVER_VIDEO_SPEC["recommended_size"]
    raw_bg_rgb = load_rgba(bg_path).convert("RGB")
    delivery = tw, th
    sub_raw = load_rgba(subject_path)
    if hd:
        factor = max(960, math.ceil(raw_bg_rgb.height / 4), math.ceil(raw_bg_rgb.width / 3),
                     math.ceil(sub_raw.height / 4) if aligned else 0)
        tw, th = 3 * factor, 4 * factor
    if aligned:
        parallax = False
    if parallax:
        ow, oh = int(round(tw * 1.06)), int(round(th * 1.06))
        bg_overscan_f = np.asarray(ImageOps.fit(raw_bg_rgb, (ow, oh), method=Image.Resampling.LANCZOS), dtype=np.float32)
        ox0 = (ow - tw) // 2
        oy0 = (oh - th) // 2
    else:
        bg_overscan_f = np.asarray(ImageOps.fit(raw_bg_rgb, (tw, th), method=Image.Resampling.LANCZOS), dtype=np.float32)
        ow, oh, ox0, oy0 = tw, th, 0, 0

    if aligned:
        if any(abs(im.width / im.height - tw / th) > 0.01 for im in (sub_raw, raw_bg_rgb)):
            raise ValueError("--aligned 要求背景与主体都保留原画 3:4 画布")
        if sub_raw.getchannel("A").getextrema()[0] > 20:
            raise ValueError("--aligned 需要保留透明区域的主体 PNG")
        sub_raw = sub_raw.resize((tw, th), Image.Resampling.LANCZOS)
        bg_mode = "keep"
    sub_cut, bg_mode_resolved = cutout_solid_background(sub_raw, bg_mode=bg_mode)
    subject_clipping_warning = _detect_raw_input_edge_clipping(sub_cut)
    alpha_arr = np.asarray(sub_cut.getchannel("A"), dtype=np.uint8)
    ys, xs = np.where(alpha_arr > 20)
    if len(xs) == 0:
        raise ValueError(f"未能从主体图提取到前景像素（cutout_mode={bg_mode_resolved}），请检查原图或指定 --bg-mode。")

    pad = 6
    bx0 = max(0, int(xs.min()) - pad)
    by0 = max(0, int(ys.min()) - pad)
    bx1 = min(sub_cut.width, int(xs.max()) + 1 + pad)
    by1 = min(sub_cut.height, int(ys.max()) + 1 + pad)
    sub_cropped = sub_cut.crop((bx0, by0, bx1, by1))
    sub_arr = np.asarray(sub_cropped, dtype=np.float32)

    base_scale = min(
        (tw * subject_scale) / max(1.0, float(sub_cropped.width)),
        (tw - 128.0) / max(1.0, float(sub_cropped.width)),
        (th * 0.56) / max(1.0, float(sub_cropped.height)),
    )
    if aligned:
        base_scale = 1.0
    half_sub_w = 0.5 * sub_cropped.width * base_scale
    half_sub_h = 0.5 * sub_cropped.height * base_scale
    cx0 = tw * 0.5
    cy0 = th * center_y
    if aligned:
        cx0, cy0 = (bx0 + bx1) / 2, (by0 + by1) / 2
    shadow_y = min(th - 180.0, cy0 + sub_cropped.height * base_scale * 0.51)
    shadow_rx_base = max(120.0, sub_cropped.width * base_scale * 0.34)

    yy, xx = np.mgrid[0:th, 0:tw].astype(np.float32)
    x_norm = xx / np.float32(tw)
    v_fade = np.clip((yy - np.float32(540.0)) / np.float32(140.0), 0.0, 1.0) * np.clip(
        (np.float32(1220.0) - yy) / np.float32(140.0), 0.0, 1.0
    )

    rng = np.random.default_rng(202888)
    n_dust = 36
    dust_bx = np.empty(n_dust, dtype=np.float64)
    dust_by = np.empty(n_dust, dtype=np.float64)
    for k in range(n_dust):
        side = k % 3
        if side == 0:
            dust_bx[k] = float(rng.uniform(35, 285))
            dust_by[k] = float(rng.uniform(530, 1280))
        elif side == 1:
            dust_bx[k] = float(rng.uniform(795, 1045))
            dust_by[k] = float(rng.uniform(530, 1280))
        else:
            dust_bx[k] = float(rng.uniform(180, 900))
            dust_by[k] = float(rng.uniform(1120, 1340))
    dust_ph = rng.uniform(0.0, 1.0, n_dust)
    dust_r = rng.uniform(6.0, 15.0, n_dust)
    dust_dy = rng.uniform(80.0, 165.0, n_dust)
    dust_sx = rng.uniform(14.0, 32.0, n_dust)

    total_frames = int(round(duration_sec * fps))
    out_mp4 = Path(out_mp4_path)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    static_info: Optional[dict] = None

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        for i in range(total_frames):
            t_norm = i / float(total_frames)
            phi = 2.0 * math.pi * t_norm
            p = _living_motion_params(phi, motion)
            pulse4 = 0.5 * (1.0 + math.cos(4.0 * phi - 0.35))

            # 1. Dynamic 2.5D parallax backdrop + behind-subject volumetric rays + contact shadow
            if parallax:
                px_off = max(0, min(ow - tw, ox0 - int(round(p["dx_sway"] * 0.22))))
                py_off = max(0, min(oh - th, oy0 - int(round(p["dy_hop"] * 0.18))))
                bg_arr = bg_overscan_f[py_off : py_off + th, px_off : px_off + tw].copy()
            else:
                bg_arr = bg_overscan_f.copy()

            aura_cx = cx0 + p["dx_sway"] * 0.45
            aura_cy = cy0 + p["dy_hop"] * 0.45
            d_halo = ((xx - np.float32(aura_cx)) / np.float32(360.0)) ** 2 + (
                (yy - np.float32(aura_cy)) / np.float32(350.0)
            ) ** 2
            halo_boost = np.exp(-d_halo) * np.float32(0.06 + 0.10 * pulse4)
            if lighting == "cyber_neon":
                bg_arr[:, :, 0] += np.float32(255.0) * halo_boost * np.float32(0.32)
                bg_arr[:, :, 1] += np.float32(255.0) * halo_boost * np.float32(0.76)
                bg_arr[:, :, 2] += np.float32(255.0) * halo_boost * np.float32(0.95)
            elif lighting != "none":
                bg_arr[:, :, 0] += np.float32(255.0) * halo_boost * np.float32(0.70)
                bg_arr[:, :, 1] += np.float32(215.0) * halo_boost * np.float32(0.62)
                bg_arr[:, :, 2] += np.float32(140.0) * halo_boost * np.float32(0.42)

            _add_volumetric_backlight_rays(bg_arr, xx, yy, aura_cx, aura_cy, tw, th, phi, lighting)

            hop_norm = max(0.0, min(1.0, (-p["dy_hop"] + 22.0) / 44.0))
            sh_rx = shadow_rx_base * (1.0 - 0.18 * hop_norm)
            sh_ry = 32.0 - 7.0 * hop_norm
            sh_cx = cx0 + p["dx_sway"] * 0.80
            sh_d = ((xx - np.float32(sh_cx)) / np.float32(sh_rx)) ** 2 + (
                (yy - np.float32(shadow_y)) / np.float32(sh_ry)
            ) ** 2
            sh_val = 0 if aligned else np.exp(-sh_d) * np.float32(0.32 - 0.13 * hop_norm)
            bg_arr[:, :, 0] *= 1.0 - sh_val * np.float32(0.72)
            bg_arr[:, :, 1] *= 1.0 - sh_val * np.float32(0.82)
            bg_arr[:, :, 2] *= 1.0 - sh_val * np.float32(0.85)

            frame_rgba = Image.fromarray(np.clip(bg_arr, 0, 255).astype(np.uint8)).convert("RGBA")

            # 2. Optional flowing silk ribbons behind subject (warm_gold & dreamy_halo)
            if with_ribbons and lighting in ("warm_gold", "dreamy_halo"):
                y_c1 = cy0 - 45.0 + 135.0 * np.sin(x_norm * np.float32(4.4) - np.float32(phi * 2.0 + 0.4))
                y_c2 = cy0 + 40.0 + 115.0 * np.cos(x_norm * np.float32(3.8) + np.float32(phi * 2.0 - 0.8))
                d1 = np.abs(yy - y_c1)
                d2 = np.abs(yy - y_c2)
                w1 = np.exp(-((d1 / np.float32(26.0)) ** 2)) * np.float32(0.22) + np.exp(
                    -((d1 / np.float32(5.5)) ** 2)
                ) * np.float32(0.26)
                w2 = np.exp(-((d2 / np.float32(20.0)) ** 2)) * np.float32(0.16) + np.exp(
                    -((d2 / np.float32(5.0)) ** 2)
                ) * np.float32(0.20)
                r_alpha = np.clip((w1 + w2) * v_fade, 0.0, 0.42)
                rib = np.zeros((th, tw, 4), dtype=np.uint8)
                rib[:, :, 0] = 255
                rib[:, :, 1] = 228
                rib[:, :, 2] = 164
                rib[:, :, 3] = np.clip(r_alpha * 255.0, 0, 255).astype(np.uint8)
                frame_rgba.alpha_composite(Image.fromarray(rib))

            # 3. Warped living 3D subject + real-time 3D directional rim light & specular sweep
            sub_frame = sub_raw.copy() if aligned and i == 0 else _warp_subject_elastic(sub_arr, (tw, th), cx0, cy0, base_scale, p)
            sub_frame = _apply_3d_subject_lighting(
                sub_frame,
                cx0 + p["dx_sway"],
                cy0 + p["dy_hop"],
                half_sub_w,
                half_sub_h,
                phi,
                lighting,
            )
            frame_rgba.alpha_composite(sub_frame)

            # 4. Optional floating stardust / depth bokeh orbs (avoiding WeChat top text box y=260..535)
            if with_stardust and lighting != "none":
                fg_ov = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
                fg_draw = ImageDraw.Draw(fg_ov)
                for k in range(n_dust):
                    u = (t_norm + float(dust_ph[k])) % 1.0
                    env = math.sin(math.pi * u) ** 1.35
                    px = float(dust_bx[k]) + float(dust_sx[k]) * math.sin(2.0 * math.pi * u + k)
                    py = float(dust_by[k]) - float(dust_dy[k]) * u
                    if 140 <= px <= 940 and 260 <= py <= 535:
                        continue
                    alp = int(round((145 if lighting == "studio_rim" else 195) * env))
                    if alp < 8:
                        continue
                    if lighting == "cyber_neon":
                        star_col = (72, 240, 255, alp) if k % 2 == 0 else (255, 86, 224, alp)
                        orb_col = (72, 240, 255, int(alp * 0.45)) if k % 2 == 0 else (255, 86, 224, int(alp * 0.45))
                    elif lighting == "studio_rim":
                        star_col = (255, 250, 232, alp)
                        orb_col = (255, 242, 210, int(alp * 0.40))
                    else:
                        star_col = (255, 240, 185, alp)
                        orb_col = (255, 224, 152, int(alp * 0.52))

                    if k % 3 == 0 and lighting != "studio_rim":
                        r = max(2, int(round(float(dust_r[k]) * (0.45 + 0.55 * env))))
                        inn = max(1, r // 4)
                        pts = [
                            (px, py - r),
                            (px + inn, py - inn),
                            (px + r, py),
                            (px + inn, py + inn),
                            (px, py + r),
                            (px - inn, py + inn),
                            (px - r, py),
                            (px - inn, py - inn),
                        ]
                        fg_draw.polygon(pts, fill=star_col)
                    else:
                        r = max(2, int(round(float(dust_r[k]) * 0.72)))
                        fg_draw.ellipse((px - r, py - r, px + r, py + r), fill=orb_col)
                frame_rgba.alpha_composite(fg_ov)

            frame_rgb = frame_rgba.convert("RGB")
            if i == 0 and static_out_path:
                static_cover = frame_rgb.resize(COVER_SIZE, Image.Resampling.LANCZOS)
                static_info = save_jpeg_under_limit(static_cover, Path(static_out_path), max_bytes=COVER_SAFE_BYTES)
            frame_rgb = frame_rgb.resize(delivery, Image.Resampling.LANCZOS)
            frame_rgb.save(tmp_path / f"{i + 1:05d}.png", compress_level=1)

        _encode_cover_png_frames(ffmpeg_bin, tmp_path, out_mp4, fps, hd=hd)

    res = {
        "path": str(out_mp4),
        "motion": motion,
        "lighting": lighting,
        "aligned": aligned,
        "parallax": parallax,
        "bg_mode_resolved": bg_mode_resolved,
        "frames": total_frames,
        "fps": fps,
        "duration_sec": duration_sec,
        "bytes": out_mp4.stat().st_size,
        "size_kb": round(out_mp4.stat().st_size / 1024, 1),
    }
    if static_info is not None:
        res["static_cover"] = static_info
    if subject_clipping_warning:
        res["subject_clipping_warning"] = subject_clipping_warning
    return res
