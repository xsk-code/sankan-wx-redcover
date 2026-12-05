"""
Strict Pre-Upload Validator (replicating cover.weixin.qq.com frontend + backend rules),
Markdown Audit Report Renderer, and Clean Submission Kit Packager (`package`).
"""

from __future__ import annotations

from io import BytesIO
import json
from pathlib import Path
import shutil
import subprocess
from typing import Literal, Optional
import zipfile

import numpy as np
from PIL import Image, ImageCms

from .image_ops import (
    check_fullbleed_edge_clipping,
    check_pendant_breakout_effect,
    check_pendant_clipping_defect,
    check_pendant_corner_coverage,
    check_pendant_top_seating,
)
from .zip_safety import validate_zip_archive
from .specs import (
    BRAND_NAME_MAX_CHARS,
    BUBBLE_PENDANT_FORBIDDEN_RECT,
    BUBBLE_PENDANT_MAX_BYTES,
    BUBBLE_PENDANT_SIZE,
    COVER_MAX_BYTES,
    COVER_PENDANT_FORBIDDEN_RECT,
    COVER_PENDANT_MAX_BYTES,
    COVER_PENDANT_SEQ_MAX_ZIP_BYTES,
    COVER_PENDANT_SIZE,
    COVER_SEQ_MAX_ZIP_BYTES,
    COVER_SIZE,
    COVER_VIDEO_SPEC,
    LOGO_MAX_BYTES,
    LOGO_MAX_SIZE,
    SEQ_MAX_FRAMES,
    SEQ_MIN_FRAMES,
    STORY_DESC_MAX_CHARS,
    STORY_IMAGE_MAX_BYTES,
    STORY_IMAGE_SIZE,
    STORY_MAX_ITEMS,
    STORY_VIDEO_SPEC,
    Rect,
)

AssetType = Literal[
    "cover",
    "cover_video",
    "cover_seq",
    "cover_pendant",
    "cover_pendant_seq",
    "bubble_pendant",
    "story_image",
    "story_video",
    "logo",
    "proof",
]

NON_FILE_ASSET_TYPES = {"brand_short_name", "story_description", "story_item_count"}
PROOF_ALLOWED_SUFFIXES = {".psd", ".pdf", ".jpg", ".jpeg", ".png", ".zip"}
MANAGED_DIST_PREFIXES = (
    "01_主封面",
    "02_封面挂件",
    "03_气泡挂件",
    "04_封面故事",
    "05_品牌Logo",
    "06_证明材料",
)

_INDUCEMENT_OR_DIVERSION_KEYWORDS = (
    "点击下方",
    "点击查看",
    "点击领取",
    "点击关注",
    "点这里",
    "戳这里",
    "戳下方",
    "长按",
    "扫码",
    "二维码",
    "小程序码",
    "条形码",
    "微信号",
    "加微信",
    "加群",
    "关注领",
    "分享解锁",
    "转发领",
    "http://",
    "https://",
    "www.",
)


def _check_compliance_text_warnings(text: str, field_label: str) -> list[str]:
    """Check text fields for high-confidence inducement or external diversion keywords."""
    low = text.strip().lower()
    hits = [kw for kw in _INDUCEMENT_OR_DIVERSION_KEYWORDS if kw in low]
    if not hits:
        return []
    return [
        f"{field_label}包含疑似诱导操作或引流风险词（{', '.join(hits)}），极易触犯微信审核红线并被驳回，建议改为客观简洁描述。"
    ]


def _count_forbidden_violations(img: Image.Image, rect: Rect) -> int:
    arr = np.array(img.convert("RGBA"), dtype=np.uint8)
    alpha_sub = arr[rect.y : rect.bottom, rect.x : rect.right, 3]
    return int(np.count_nonzero(alpha_sub > 1))


def _check_srgb(im: Image.Image) -> tuple[bool, str]:
    icc_raw = im.info.get("icc_profile")
    if not icc_raw:
        return (im.mode in ("RGB", "RGBA", "P")), f"{im.mode}（无内嵌ICC，按sRGB兼容）"
    try:
        profile = ImageCms.ImageCmsProfile(BytesIO(icc_raw))
        desc = (ImageCms.getProfileDescription(profile) or "").strip()
        if "srgb" in desc.lower() or "iec61966" in desc.lower():
            return True, f"sRGB ({desc})"
        return False, f"非 sRGB 配置 ({desc or 'Unknown'})"
    except Exception:
        return False, "无法解析 ICC 配置"


def validate_asset(file_path: Path | str, asset_type: AssetType) -> dict:
    """Validate a single upload file against 100% of official WeChat platform constraints."""
    p = Path(file_path)
    errors: list[str] = []
    warnings: list[str] = []
    meta: dict = {"file": str(p), "asset_type": asset_type}

    if not p.is_file():
        return {"passed": False, "errors": [f"文件不存在: {p}"], "warnings": [], "meta": meta}

    fsize = p.stat().st_size
    meta["bytes"] = fsize
    meta["size_kb"] = round(fsize / 1024, 2)

    if asset_type == "cover":
        if p.suffix.lower() not in (".jpg", ".jpeg", ".png"):
            errors.append(f"封面图格式必须为 PNG/JPG/JPEG，当前: {p.suffix}")
        if fsize > COVER_MAX_BYTES:
            errors.append(f"封面图大小 ({meta['size_kb']} KB) 超过 500 KB 上限")
        with Image.open(p) as im:
            meta["dimensions"] = f"{im.width}x{im.height}"
            ok_srgb, srgb_desc = _check_srgb(im)
            meta["color_space"] = srgb_desc
            if not ok_srgb:
                errors.append(f"色彩空间异常：{srgb_desc}，请重新导出为 sRGB")
            if im.size != COVER_SIZE:
                errors.append(f"封面图尺寸应为 957x1278，当前: {im.width}x{im.height}")
            else:
                edge_chk = check_fullbleed_edge_clipping(im, asset_type="cover")
                meta["edge_clipping_check"] = edge_chk
                if edge_chk["error"]:
                    errors.append(edge_chk["error"])
                elif edge_chk["warning"]:
                    warnings.append(edge_chk["warning"])

    elif asset_type in ("cover_pendant", "bubble_pendant"):
        expected_size = COVER_PENDANT_SIZE if asset_type == "cover_pendant" else BUBBLE_PENDANT_SIZE
        max_b = COVER_PENDANT_MAX_BYTES if asset_type == "cover_pendant" else BUBBLE_PENDANT_MAX_BYTES
        forb = COVER_PENDANT_FORBIDDEN_RECT if asset_type == "cover_pendant" else BUBBLE_PENDANT_FORBIDDEN_RECT

        if p.suffix.lower() != ".png":
            errors.append(f"挂件必须为透明 PNG 格式，当前: {p.suffix}")
        if fsize > max_b:
            errors.append(f"挂件大小 ({meta['size_kb']} KB) 超过 300 KB 上限")
        with Image.open(p) as im:
            meta["dimensions"] = f"{im.width}x{im.height}"
            if im.size != expected_size:
                errors.append(f"挂件尺寸必须严格为 {expected_size[0]}x{expected_size[1]}，当前: {im.width}x{im.height}")
            else:
                bad_px = _count_forbidden_violations(im, forb)
                meta["forbidden_violation_pixels"] = bad_px
                if bad_px > 0:
                    errors.append(
                        f"挂件不可编辑禁区 {forb.box} 内检测到 {bad_px} 个非透明像素 (Alpha > 1)，上传后台将直接报错！"
                    )
                ptype_short: Literal["cover", "bubble"] = "cover" if asset_type == "cover_pendant" else "bubble"
                breakout = check_pendant_breakout_effect(im, pendant_type=ptype_short)
                meta["breakout_check"] = breakout
                if breakout["error"]:
                    errors.append(breakout["error"])
                elif breakout["warning"]:
                    warnings.append(breakout["warning"])
                if breakout["visible_pixels"]:
                    clip_chk = check_pendant_clipping_defect(im, pendant_type=ptype_short)
                    meta["edge_cliff_pct"] = clip_chk["edge_cliff_pct"]
                    meta["canvas_border_hits"] = clip_chk.get("canvas_border_hits")
                    if clip_chk["error"]:
                        errors.append(clip_chk["error"])
                    elif clip_chk["warning"]:
                        warnings.append(clip_chk["warning"])
                    if clip_chk.get("inner_cliff_warning"):
                        warnings.append(clip_chk["inner_cliff_warning"])
                    if asset_type == "cover_pendant":
                        cc = check_pendant_corner_coverage(im)
                        meta["corner_coverage_pct"] = [cc["left_corner_pct"], cc["right_corner_pct"]]
                        if cc["bare_corner_warning"]:
                            warnings.append(cc["bare_corner_warning"])
                        seat_chk = check_pendant_top_seating(im)
                        meta["top_seating_check"] = seat_chk
                        if seat_chk.get("error"):
                            errors.append(seat_chk["error"])
                        elif seat_chk.get("warning"):
                            warnings.append(seat_chk["warning"])

    elif asset_type in ("cover_seq", "cover_pendant_seq"):
        expected_size = COVER_PENDANT_SIZE if asset_type == "cover_pendant_seq" else COVER_SIZE
        max_zip = COVER_PENDANT_SEQ_MAX_ZIP_BYTES if asset_type == "cover_pendant_seq" else COVER_SEQ_MAX_ZIP_BYTES
        if p.suffix.lower() != ".zip":
            errors.append("动态序列帧必须打包为 .zip 格式")
        if fsize > max_zip:
            errors.append(f"序列帧 ZIP 大小 ({fsize / 1024 / 1024:.2f} MB) 超过上限 ({max_zip // 1024 // 1024} MB)")
        if zipfile.is_zipfile(p):
            with zipfile.ZipFile(p, "r") as zf:
                zip_safe = True
                try:
                    safe_infos = validate_zip_archive(zf)
                    names = sorted([info.filename for info in safe_infos])
                except ValueError as exc:
                    errors.append(f"ZIP 存在安全风险: {exc}")
                    names = []
                    zip_safe = False
                meta["frame_count"] = len(names)
                if zip_safe and not (SEQ_MIN_FRAMES <= len(names) <= SEQ_MAX_FRAMES):
                    errors.append(f"序列帧张数必须在 {SEQ_MIN_FRAMES}~{SEQ_MAX_FRAMES} 张之间，当前: {len(names)}")
                expected_names = [f"{i + 1:05d}.png" for i in range(len(names))]
                if zip_safe and [Path(n).name for n in names] != expected_names:
                    errors.append(
                        f"序列帧命名必须为 00001.png~{len(names):05d}.png（当前首尾: {names[:2]} .. {names[-2:]}）"
                    )
                if any("/" in n for n in names):
                    warnings.append("建议将 PNG 直接打包在 ZIP 根目录，避免嵌套子文件夹。")
                total_bad_frames = 0
                clipped_frames: list[str] = []
                breakout_samples: dict[str, dict] = {}
                sample_indices: set[int] = set()
                if zip_safe and names:
                    n_cnt = len(names)
                    sample_count = min(12, n_cnt)
                    sample_indices = {int(round(k * (n_cnt - 1) / max(1, sample_count - 1))) for k in range(sample_count)}
                for idx, n in enumerate(names):
                    with zf.open(n) as fp:
                        with Image.open(fp) as fim:
                            if fim.size != expected_size:
                                errors.append(f"帧 {n} 尺寸异常: {fim.size} != {expected_size}")
                                break
                            if asset_type == "cover_pendant_seq":
                                violates_forbidden = _count_forbidden_violations(fim, COVER_PENDANT_FORBIDDEN_RECT) > 0
                                if violates_forbidden:
                                    total_bad_frames += 1
                                if idx in sample_indices:
                                    breakout_samples[n] = check_pendant_breakout_effect(fim)
                                    if not violates_forbidden:
                                        f_clip = check_pendant_clipping_defect(fim, pendant_type="cover")
                                        if not f_clip["passed"]:
                                            clipped_frames.append(Path(n).name)
                if total_bad_frames > 0:
                    errors.append(f"动态挂件共有 {total_bad_frames} 帧侵入了中央不可编辑禁区！")
                if clipped_frames:
                    meta["clipped_frames"] = clipped_frames
                    errors.append(
                        f"动态挂件抽检帧 {clipped_frames[:4]} 检测到外框边缘裁切截断（紧贴画布外边），"
                        "请先修复静帧挂件外边距后重跑 `animate-pendant`！"
                    )
                if breakout_samples:
                    failed_samples = [name for name, check in breakout_samples.items() if not check["passed"]]
                    weak_samples = [name for name, check in breakout_samples.items() if check["warning"]]
                    meta["breakout_check"] = {
                        "passed": len(failed_samples) < len(breakout_samples),
                        "sampled_frames": breakout_samples,
                        "failed_frames": failed_samples,
                        "weak_frames": weak_samples,
                    }
                    if len(failed_samples) == len(breakout_samples):
                        errors.append(f"动态挂件抽检的 {len(failed_samples)} 帧均为假破框。{breakout_samples[failed_samples[0]]['error']}")
                    elif failed_samples or weak_samples:
                        warnings.append(
                            f"动态挂件抽检中有 {len(failed_samples)} 帧假破框、{len(weak_samples)} 帧破框偏弱。"
                            "请调整静帧压边或动效位移，保留稳定的破框幅度。"
                        )
        else:
            errors.append("无效的 ZIP 压缩文件")

    elif asset_type in ("cover_video", "story_video"):
        spec = COVER_VIDEO_SPEC if asset_type == "cover_video" else STORY_VIDEO_SPEC
        if p.suffix.lower() != ".mp4":
            errors.append("动态视频必须为 .mp4 格式")
        if fsize > spec["max_bytes"]:
            errors.append(f"视频文件超过 {spec['max_bytes'] // 1024 // 1024} MB 上限")

        ffprobe_bin = shutil.which("ffprobe")
        if ffprobe_bin:
            proc = subprocess.run(
                [
                    ffprobe_bin,
                    "-v",
                    "error",
                    "-show_entries",
                    "stream=codec_type,codec_name,profile,pix_fmt,width,height,r_frame_rate,bit_rate,sample_rate,channels:format=duration,bit_rate",
                    "-of",
                    "json",
                    str(p),
                ],
                capture_output=True,
                text=True,
            )
            if proc.returncode == 0:
                info = json.loads(proc.stdout)
                streams = info.get("streams", [])
                v_streams = [s for s in streams if s.get("codec_type") == "video"]
                a_streams = [s for s in streams if s.get("codec_type") == "audio"]
                fmt = info.get("format", {})
                if not v_streams:
                    errors.append("MP4 中未检测到视频流")
                else:
                    st = v_streams[0]
                    codec = st.get("codec_name", "")
                    pix_fmt = st.get("pix_fmt", "")
                    w, h = int(st.get("width", 0)), int(st.get("height", 0))
                    dur = float(fmt.get("duration") or 0.0)
                    br_bps = int(fmt.get("bit_rate") or st.get("bit_rate") or 0)
                    br_kbps = round(br_bps / 1000.0, 1)
                    fps_str = st.get("r_frame_rate", "0/1")
                    num, den = (fps_str.split("/") + ["1"])[:2]
                    fps = round(float(num) / max(1.0, float(den)), 2)

                    meta.update(
                        {
                            "codec": codec,
                            "pix_fmt": pix_fmt,
                            "dimensions": f"{w}x{h}",
                            "duration_sec": round(dur, 2),
                            "bitrate_kbps": br_kbps,
                            "fps": fps,
                            "has_audio": len(a_streams) > 0,
                        }
                    )
                    if codec != "h264":
                        errors.append(f"视频编码必须为 H.264 (h264)，当前: {codec}")
                    if pix_fmt != "yuv420p":
                        errors.append(f"YUV 像素格式必须为 yuv420p，当前: {pix_fmt}")
                    if br_kbps > spec["max_bitrate_kbps"]:
                        errors.append(f"视频总码率 ({br_kbps} kbps) 超过官方上限 ({spec['max_bitrate_kbps']} kbps)")
                    if asset_type == "cover_video":
                        if not (0.95 <= dur <= 3.08):
                            errors.append(f"动态封面时长应在 1~3 秒之间，当前: {dur:.2f}s")
                        if fps > 30.1:
                            errors.append(f"动态封面帧率需 ≤30fps，当前: {fps}fps")
                        if w >= 2160 or h >= 3840:
                            errors.append(f"动态封面分辨率需低于 4K (2160x3840)，当前: {w}x{h}")
                    else:
                        if dur > 15.1:
                            errors.append(f"封面故事视频时长需 ≤15 秒，当前: {dur:.2f}s")
                        if w < 720:
                            errors.append(f"封面故事视频宽度需 ≥720px，当前: {w}px")

                    if a_streams:
                        ast = a_streams[0]
                        a_codec = ast.get("codec_name", "")
                        a_sr = int(ast.get("sample_rate") or 0)
                        a_ch = int(ast.get("channels") or 0)
                        a_br = round(int(ast.get("bit_rate") or 0) / 1000.0, 1)
                        meta.update(
                            {
                                "audio_codec": a_codec,
                                "audio_sample_rate": a_sr,
                                "audio_channels": a_ch,
                                "audio_bitrate_kbps": a_br,
                            }
                        )
                        if asset_type == "cover_video":
                            warnings.append(
                                "动态主封面在微信拆红包页强制静音，检测到音轨会白占码率；建议用 transcode-video --mode cover --mute 去音轨。"
                            )
                        else:
                            if a_codec != "aac":
                                errors.append(f"封面故事音轨编码必须为 AAC (aac)，当前: {a_codec}")
                            if a_sr and a_sr != 44100:
                                warnings.append(
                                    f"封面故事音轨采样率为 {a_sr} Hz；微信后台转码对 44100 Hz (44.1 kHz) AAC-LC 兼容最稳，建议用 hb.py mux-audio 重新封装。"
                                )
                            meta["audio_delivery_tip"] = (
                                "微信实机播放需关闭手机静音键并下拉全屏点小喇叭；若后台本地直传预览无声，最稳方案是先发视频号再在后台选择「从视频号添加」。"
                            )
        else:
            warnings.append("未找到 ffprobe，跳过视频编码与码率深度检查。")

    elif asset_type == "story_image":
        if fsize > STORY_IMAGE_MAX_BYTES:
            errors.append(f"封面故事图片大小 ({meta['size_kb']} KB) 超过 300 KB 上限")
        with Image.open(p) as im:
            meta["dimensions"] = f"{im.width}x{im.height}"
            if im.size != STORY_IMAGE_SIZE:
                errors.append(f"封面故事图片尺寸应为 750x1250，当前: {im.width}x{im.height}")
            else:
                edge_chk = check_fullbleed_edge_clipping(im, asset_type="story_image")
                meta["edge_clipping_check"] = edge_chk
                if edge_chk["error"]:
                    errors.append(edge_chk["error"])
                elif edge_chk["warning"]:
                    warnings.append(edge_chk["warning"])

    elif asset_type == "logo":
        if fsize > LOGO_MAX_BYTES:
            errors.append(f"品牌 Logo 超过 100 KB 上限 ({meta['size_kb']} KB)")
        with Image.open(p) as im:
            meta["dimensions"] = f"{im.width}x{im.height}"
            if im.width > LOGO_MAX_SIZE[0] or im.height > LOGO_MAX_SIZE[1]:
                errors.append(f"品牌 Logo 尺寸需 ≤200x200，当前: {im.width}x{im.height}")

    elif asset_type == "proof":
        suf = p.suffix.lower()
        if suf not in PROOF_ALLOWED_SUFFIXES:
            allowed_str = "/".join(sorted(PROOF_ALLOWED_SUFFIXES))
            errors.append(f"证明材料格式暂不支持 {p.suffix or '（无后缀）'}，支持: {allowed_str}")
        if fsize == 0:
            errors.append("证明材料文件为空 (0 字节)")
        if not errors:
            if suf == ".psd":
                with p.open("rb") as fp:
                    sig = fp.read(4)
                if sig != b"8BPS":
                    errors.append(f"无效的 PSD 源文件头（期望 8BPS，实际: {sig!r}）")
                else:
                    meta["format"] = "PSD (8BPS)"
            elif suf == ".pdf":
                with p.open("rb") as fp:
                    sig = fp.read(5)
                if sig != b"%PDF-":
                    errors.append(f"无效的 PDF 文件头（期望 %PDF-，实际: {sig!r}）")
                else:
                    meta["format"] = "PDF"
            elif suf in (".jpg", ".jpeg", ".png"):
                with Image.open(p) as im:
                    meta["dimensions"] = f"{im.width}x{im.height}"
            elif suf == ".zip":
                if not zipfile.is_zipfile(p):
                    errors.append("证明材料 ZIP 压缩包无效")
                else:
                    with zipfile.ZipFile(p, "r") as zf:
                        try:
                            safe_infos = validate_zip_archive(zf)
                            meta["file_count"] = len(safe_infos)
                        except ValueError as exc:
                            errors.append(f"证明材料 ZIP 存在安全风险: {exc}")

    return {"passed": len(errors) == 0, "errors": errors, "warnings": warnings, "meta": meta}


def validate_directory(
    bundle_dir: Path | str,
    short_name: Optional[str] = None,
    story_desc: Optional[str] = None,
) -> dict:
    """Auto-detect and validate all standard red packet cover files inside a directory."""
    bdir = Path(bundle_dir)
    results = []
    mapping: list[tuple[str, AssetType]] = [
        ("*cover.jpg", "cover"),
        ("*cover.jpeg", "cover"),
        ("*cover.png", "cover"),
        ("*主封面*.jpg", "cover"),
        ("*主封面*.png", "cover"),
        ("*cover_video*.mp4", "cover_video"),
        ("*封面视频*.mp4", "cover_video"),
        ("*cover_seq*.zip", "cover_seq"),
        ("*主封面序列帧*.zip", "cover_seq"),
        ("*封面序列帧*.zip", "cover_seq"),
        ("*cover_pendant.png", "cover_pendant"),
        ("*封面挂件*.png", "cover_pendant"),
        ("*pendant_seq*.zip", "cover_pendant_seq"),
        ("*挂件*序列帧*.zip", "cover_pendant_seq"),
        ("*bubble_pendant.png", "bubble_pendant"),
        ("*气泡挂件*.png", "bubble_pendant"),
        ("*story*.jpg", "story_image"),
        ("*story*.png", "story_image"),
        ("*封面故事*.jpg", "story_image"),
        ("*封面故事*.png", "story_image"),
        ("*story_video*.mp4", "story_video"),
        ("*封面故事视频*.mp4", "story_video"),
        ("*logo*.png", "logo"),
        ("*Logo*.png", "logo"),
        ("*logo*.jpg", "logo"),
        ("*Logo*.jpg", "logo"),
        ("*logo*.jpeg", "logo"),
        ("*Logo*.jpeg", "logo"),
        ("*.psd", "proof"),
        ("*证明材料*.*", "proof"),
        ("*proof*.*", "proof"),
    ]
    seen = set()
    for pattern, atype in mapping:
        for p in sorted(bdir.glob(pattern)):
            if not p.is_file():
                continue
            low = p.name.lower()
            if "preview" in low or "diag" in low or "suite_board" in low:
                continue
            if atype != "proof" and ("证明材料" in p.name or "proof" in low):
                continue
            if atype == "cover" and (
                "pendant" in low
                or "挂件" in p.name
                or "story" in low
                or "故事" in p.name
                or "logo" in low
            ):
                continue
            if atype == "proof" and p.suffix.lower() not in PROOF_ALLOWED_SUFFIXES:
                continue
            if p in seen:
                continue
            seen.add(p)
            results.append(validate_asset(p, atype))

    # Cross-asset check: when cover + cover_pendant coexist and pendant intentionally relays across
    # left/right card edges (x=48 / x=1005), suppress false-positive "sliced side edge" cover warnings.
    cover_items = [r for r in results if r["meta"].get("asset_type") == "cover" and r["passed"]]
    pendant_items = [r for r in results if r["meta"].get("asset_type") == "cover_pendant" and r["passed"]]
    if cover_items and pendant_items:
        p_path = Path(pendant_items[0]["meta"]["file"])
        if p_path.exists():
            try:
                with Image.open(p_path) as p_img:
                    pa = np.asarray(p_img.convert("RGBA"), dtype=np.uint8)[:, :, 3]
                if pa.shape == (COVER_PENDANT_SIZE[1], COVER_PENDANT_SIZE[0]):
                    y_s, y_e = 114, 1202
                    p_left_relays = int(np.count_nonzero((pa[y_s:y_e, 44:48] > 45) & (pa[y_s:y_e, 48:52] > 45))) > 60
                    p_right_relays = int(np.count_nonzero((pa[y_s:y_e, 1001:1005] > 45) & (pa[y_s:y_e, 1005:1009] > 45))) > 60
                    if p_left_relays or p_right_relays:
                        for c_item in cover_items:
                            edge_chk = c_item["meta"].get("edge_clipping_check") or {}
                            ed = edge_chk.get("edge_detail_pct") or {}
                            l_warn_ok = (ed.get("left", 0.0) < 20.0) or p_left_relays
                            r_warn_ok = (ed.get("right", 0.0) < 20.0) or p_right_relays
                            if l_warn_ok and r_warn_ok and c_item["warnings"]:
                                c_item["warnings"] = [
                                    w for w in c_item["warnings"] if "边缘存在高反差图案被直接贴边截断的风险" not in w
                                ]
                                c_item["meta"]["side_relay_linked_with_pendant"] = {
                                    "left": p_left_relays,
                                    "right": p_right_relays,
                                }
            except Exception:
                pass

    story_count = sum(1 for r in results if r["meta"]["asset_type"] in ("story_image", "story_video"))
    if story_count > STORY_MAX_ITEMS:
        results.append(
            {
                "passed": False,
                "errors": [f"封面故事素材共 {story_count} 个，超过微信官方最多 {STORY_MAX_ITEMS} 个的上限"],
                "warnings": [],
                "meta": {"file": "封面故事素材总数", "asset_type": "story_item_count", "count": story_count},
            }
        )

    if short_name is not None:
        blen = len(short_name.strip())
        ok = 1 <= blen <= BRAND_NAME_MAX_CHARS
        results.append(
            {
                "passed": ok,
                "errors": [] if ok else [f"封面简称「{short_name}」共 {blen} 字，超过 {BRAND_NAME_MAX_CHARS} 字上限"],
                "warnings": _check_compliance_text_warnings(short_name, "封面简称"),
                "meta": {"file": f"简称：{short_name}", "asset_type": "brand_short_name", "length": blen},
            }
        )

    if story_desc is not None:
        dtext = story_desc.strip()
        dlen = len(dtext)
        ok = dlen <= STORY_DESC_MAX_CHARS
        results.append(
            {
                "passed": ok,
                "errors": [] if ok else [f"封面故事描述共 {dlen} 字，超过 {STORY_DESC_MAX_CHARS} 字上限"],
                "warnings": _check_compliance_text_warnings(dtext, "封面故事描述") if dtext else [],
                "meta": {"file": f"故事描述：{dtext or '（空）'}", "asset_type": "story_description", "length": dlen},
            }
        )

    all_passed = len(results) > 0 and all(r["passed"] for r in results)
    return {"bundle_dir": str(bdir), "total_checked": len(results), "all_passed": all_passed, "results": results}


def render_validation_markdown(report: dict) -> str:
    """Render directory validation report as clean Markdown table."""
    lines = [
        "# 微信红包封面提审前硬性体检报告",
        "",
        f"- **检测目录**：`{report['bundle_dir']}`",
        f"- **综合结论**：{'🟢 全部通过（可进入提审打包）' if report['all_passed'] else '🔴 存在阻断项（须先修复）'}",
        f"- **检测项数**：{report['total_checked']} 项",
        "",
        "| 文件 / 项目 | 模块类型 | 结论 | 规格摘要 | 错误 / 提醒 |",
        "| :--- | :--- | :--- | :--- | :--- |",
    ]
    for r in report["results"]:
        m = r["meta"]
        name = Path(m["file"]).name if "/" in m["file"] else m["file"]
        badge = "🟢 PASS" if r["passed"] else "🔴 FAIL"
        parts = []
        if "dimensions" in m:
            parts.append(str(m["dimensions"]))
        if "format" in m:
            parts.append(str(m["format"]))
        if "size_kb" in m:
            parts.append(f"{m['size_kb']} KB")
        if "frame_count" in m:
            parts.append(f"{m['frame_count']} 帧")
        if "duration_sec" in m:
            parts.append(f"{m['duration_sec']}s / {m.get('bitrate_kbps', '?')} kbps")
        if m["asset_type"] in ("cover_video", "story_video"):
            if m.get("has_audio"):
                sr_khz = round(float(m.get("audio_sample_rate") or 0) / 1000.0, 1)
                parts.append(f"{str(m.get('audio_codec', '?')).upper()} {sr_khz}kHz")
            elif "has_audio" in m:
                parts.append("静音")
        if "forbidden_violation_pixels" in m:
            parts.append(f"禁区越界 {m['forbidden_violation_pixels']}px")
        if "count" in m:
            parts.append(f"{m['count']} 个")
        if "length" in m:
            parts.append(f"{m['length']} 字")
        summary = " · ".join(parts) or "—"
        msgs = "; ".join(r["errors"] + r["warnings"]) or "—"
        lines.append(f"| `{name}` | `{m['asset_type']}` | {badge} | {summary} | {msgs} |")
    lines.append("")
    return "\n".join(lines)


def _pick_by_priority(
    items: list[dict],
    priority: tuple[AssetType, ...],
    reason_template: str,
) -> tuple[list[dict], list[dict]]:
    """Keep only items matching the highest-priority AssetType present; return (kept, skipped)."""
    present_types = {r["meta"]["asset_type"] for r in items}
    chosen_type: Optional[AssetType] = next((t for t in priority if t in present_types), None)
    if chosen_type is None:
        return items, []
    kept = [r for r in items if r["meta"]["asset_type"] == chosen_type]
    chosen_names = ", ".join(Path(r["meta"]["file"]).name for r in kept)
    skipped = [
        {
            "file": Path(r["meta"]["file"]).name,
            "asset_type": r["meta"]["asset_type"],
            "reason": reason_template.format(chosen_type=chosen_type, chosen_names=chosen_names),
        }
        for r in items
        if r["meta"]["asset_type"] != chosen_type
    ]
    return kept, skipped


def _select_upload_items(
    file_results: list[dict],
    prefer: Literal["dynamic", "static", "all"],
    story_mode: Literal["auto", "all", "video", "image"],
) -> tuple[list[dict], list[dict]]:
    """
    Deduplicate mutually exclusive upload slots so dist/ never mixes static fallback images
    with dynamic videos/sequences for the same slot unless explicitly requested.
    """
    cover_items = [r for r in file_results if r["meta"]["asset_type"] in ("cover", "cover_video", "cover_seq")]
    pendant_items = [r for r in file_results if r["meta"]["asset_type"] in ("cover_pendant", "cover_pendant_seq")]
    bubble_items = [r for r in file_results if r["meta"]["asset_type"] == "bubble_pendant"]
    story_items = [r for r in file_results if r["meta"]["asset_type"] in ("story_image", "story_video")]
    logo_items = [r for r in file_results if r["meta"]["asset_type"] == "logo"]
    proof_items = [r for r in file_results if r["meta"]["asset_type"] == "proof"]
    other_items = [
        r
        for r in file_results
        if r["meta"]["asset_type"]
        not in (
            "cover",
            "cover_video",
            "cover_seq",
            "cover_pendant",
            "cover_pendant_seq",
            "bubble_pendant",
            "story_image",
            "story_video",
            "logo",
            "proof",
        )
    ]

    skipped: list[dict] = []

    if prefer == "dynamic":
        kept_cover, sk = _pick_by_priority(
            cover_items,
            ("cover_video", "cover_seq", "cover"),
            "同槽位已有动态主封面（{chosen_names}），默认动态优先未放入 dist/ 以防误传（保留在生成目录预览）",
        )
        skipped.extend(sk)
        kept_pendant, sk = _pick_by_priority(
            pendant_items,
            ("cover_pendant_seq", "cover_pendant"),
            "同槽位已有动态挂件序列帧（{chosen_names}），默认动态优先未放入 dist/ 以防误传（保留在生成目录预览）",
        )
        skipped.extend(sk)
    elif prefer == "static":
        kept_cover, sk = _pick_by_priority(
            cover_items,
            ("cover", "cover_video", "cover_seq"),
            "按 --prefer static 仅保留静态主封面（{chosen_names}）",
        )
        skipped.extend(sk)
        kept_pendant, sk = _pick_by_priority(
            pendant_items,
            ("cover_pendant", "cover_pendant_seq"),
            "按 --prefer static 仅保留静态封面挂件（{chosen_names}）",
        )
        skipped.extend(sk)
    else:
        kept_cover = cover_items
        kept_pendant = pendant_items

    if story_mode == "all" or (story_mode == "auto" and prefer == "all"):
        kept_story = story_items
    elif story_mode == "video" or (story_mode == "auto" and prefer == "dynamic"):
        kept_story, sk = _pick_by_priority(
            story_items,
            ("story_video", "story_image"),
            "封面故事已有视频素材（{chosen_names}），默认动态优先未放入静态故事图（如需混排可传 --story-mode all）",
        )
        skipped.extend(sk)
    else:
        kept_story, sk = _pick_by_priority(
            story_items,
            ("story_image", "story_video"),
            "按静态优先仅保留封面故事图片（{chosen_names}）",
        )
        skipped.extend(sk)

    selected = kept_cover + kept_pendant + bubble_items + kept_story + logo_items + proof_items + other_items
    return selected, skipped


def package_submission_kit(
    source_dir: Path | str,
    out_dir: Path | str,
    account_name: str,
    work_title: Optional[str] = None,
    force: bool = False,
    story_desc: Optional[str] = None,
    prefer: Literal["dynamic", "static", "all"] = "dynamic",
    story_mode: Literal["auto", "all", "video", "image"] = "auto",
    proof_files: Optional[list[Path | str]] = None,
    checklist_out: Optional[Path | str] = None,
) -> dict:
    """
    Gate-enforced packager: validates source_dir (plus optional proof_files), copies ONLY
    directly uploadable files (up to 6 WeChat slots, dynamic-over-static deduplicated by default)
    into out_dir (`dist/`), and writes 提审操作清单.md outside `dist/` so dist/ stays 100% upload-only.
    """
    report = validate_directory(source_dir, short_name=account_name, story_desc=story_desc)

    file_results = [r for r in report["results"] if r["meta"]["asset_type"] not in NON_FILE_ASSET_TYPES]
    seen_resolved = {Path(r["meta"]["file"]).resolve() for r in file_results}
    extra_proof_results: list[dict] = []
    for pf in proof_files or []:
        pf_path = Path(pf)
        if pf_path.exists() and pf_path.resolve() in seen_resolved:
            continue
        extra_res = validate_asset(pf_path, "proof")
        extra_proof_results.append(extra_res)
        if pf_path.exists():
            seen_resolved.add(pf_path.resolve())

    failed = [r for r in (report["results"] + extra_proof_results) if not r["passed"]]
    if (not report["all_passed"] or failed) and not force:
        raise ValueError("提审前硬体检未通过，已阻断打包：\n" + json.dumps(failed, ensure_ascii=False, indent=2))

    dst_root = Path(out_dir)
    dst_root.mkdir(parents=True, exist_ok=True)
    title_label = (work_title or account_name).strip()

    all_file_results = file_results + extra_proof_results
    selected_results, skipped = _select_upload_items(all_file_results, prefer=prefer, story_mode=story_mode)

    # Clear previously packaged managed files inside dst_root when source != dst so stale
    # static files never linger next to newly generated dynamic files.
    src_root_resolved = Path(source_dir).resolve()
    dst_root_resolved = dst_root.resolve()
    if dst_root.is_dir() and src_root_resolved != dst_root_resolved:
        for existing in dst_root.iterdir():
            if (
                not existing.is_symlink()
                and existing.is_file()
                and (
                    existing.name.startswith(MANAGED_DIST_PREFIXES)
                    or existing.name == "提审操作清单.md"
                )
            ):
                existing.unlink()

    label_map = {
        "cover": ("01_主封面_957x1278", "封面图（静态）"),
        "cover_video": ("01_主封面视频_MP4", "封面图（动态视频）"),
        "cover_seq": ("01_主封面序列帧_ZIP", "封面图（动态序列帧）"),
        "cover_pendant": ("02_封面挂件_1053x1746", "封面挂件（静态异形）"),
        "cover_pendant_seq": ("02_封面挂件动态序列帧_ZIP", "封面挂件（24fps 动态异形）"),
        "bubble_pendant": ("03_气泡挂件_480x384", "气泡挂件（聊天气泡异形）"),
        "story_image": ("04_封面故事_750x1250", "封面故事（图片）"),
        "story_video": ("04_封面故事视频_MP4", "封面故事（视频）"),
        "logo": ("05_品牌Logo", "品牌 Logo"),
        "proof": ("06_证明材料", "证明材料（版权/PSD/授权）"),
    }

    type_totals: dict[str, int] = {}
    for r in selected_results:
        atype = r["meta"]["asset_type"]
        type_totals[atype] = type_totals.get(atype, 0) + 1

    type_counters: dict[str, int] = {}
    used_dst_names: set[str] = set()
    copied: list[tuple[str, str]] = []

    for r in selected_results:
        atype = r["meta"]["asset_type"]
        src_p = Path(r["meta"]["file"])
        ext = src_p.suffix.lower()
        prefix, cn_label = label_map.get(atype, (src_p.stem, atype))
        type_counters[atype] = type_counters.get(atype, 0) + 1
        idx = type_counters[atype]
        total = type_totals[atype]

        if atype == "proof":
            stem = src_p.stem
            if stem.startswith("06_证明材料_"):
                stem = stem[len("06_证明材料_") :]
            base_name = f"06_证明材料_{stem}" if stem else "06_证明材料"
            dst_name = f"{base_name}{ext}"
        elif atype == "story_image" and total > 1:
            dst_name = f"04_封面故事_{idx:02d}_750x1250{ext}"
        elif atype == "story_video" and total > 1:
            dst_name = f"04_封面故事视频_{idx:02d}_MP4{ext}"
        elif total > 1:
            dst_name = f"{prefix}_{idx:02d}{ext}"
        else:
            dst_name = f"{prefix}{ext}"

        if dst_name in used_dst_names:
            stem_part = Path(dst_name).stem
            n = 2
            while f"{stem_part}_{n:02d}{ext}" in used_dst_names:
                n += 1
            dst_name = f"{stem_part}_{n:02d}{ext}"

        used_dst_names.add(dst_name)
        dst_p = dst_root / dst_name
        if src_p.resolve() != dst_p.resolve():
            shutil.copy2(src_p, dst_p)
        copied.append((cn_label, dst_name))

    checklist_path = Path(checklist_out) if checklist_out else (dst_root.parent / "提审操作清单.md")
    checklist_path.parent.mkdir(parents=True, exist_ok=True)

    checklist = [
        f"# 提审操作清单 · {title_label}",
        "",
        f"- **封面简称**：`{account_name}`",
    ]
    if story_desc and story_desc.strip():
        checklist.append(f"- **封面故事描述**：`{story_desc.strip()}`")
    checklist.extend(
        [
            f"- **纯上传成品目录**：`{dst_root}`（仅含可直接上传微信后台的纯净成品文件，最多 6 类）",
            f"- **生成与预览源目录**：`{source_dir}`（预览与静态备查图保留在此目录，不混入 `dist/`）",
            "- **开放平台地址**：`https://cover.weixin.qq.com/`（上传动态素材建议使用 Chrome / Edge）",
            "",
            "## 待上传文件对照表（`dist/` 纯上传目录，不含预览 UI 与重复静态图）",
            "",
            "| 平台模块 | `dist/` 对应上传文件 |",
            "| :--- | :--- |",
        ]
    )
    for cn_label, fname in copied:
        checklist.append(f"| {cn_label} | `{fname}` |")

    if skipped:
        checklist.extend(
            [
                "",
                "## 已自动过滤的静态/低优先级重复文件（未放入 `dist/` 防误传）",
                "",
                "| 原文件（保留在生成目录） | 过滤原因 |",
                "| :--- | :--- |",
            ]
        )
        for item in skipped:
            checklist.append(f"| `{item['file']}` | {item['reason']} |")

    checklist.extend(
        [
            "",
            "## 提交前真机复核",
            "1. 直接打开 `dist/` 目录按上表顺序拖入待上传文件（`dist/` 内已剔除静态重复稿与预览图，防止网页误传导致审核锁定）。",
            "2. 如需查看合成效果，请在生成目录下的 `preview/`（或运行 `preview-flow`）预览，切勿把预览图或 `preview-flow` 演示视频传进后台。",
            "3. 在开放平台点击「手机预览」扫码，切一次微信**深色模式**与**浅色模式**检查挂件边缘有无杂边，确认顶部白色昵称/祝福语清晰可读且「开」字按钮不遮挡主角核心细节。",
            "",
            "## 内容合规与官方设定终检（防驳回红线）",
            "1. **封面故事严禁诱导操作元素**：确认故事图/视频每一帧均**无**截屏、手机状态栏、聊天界面、鼠标手/光标、播放按钮（三角播放键）、进度条、指引箭头、假按钮及「点击/关注/长按」引导文案；故事素材最多 5 个。",
            "2. **严禁引流触点与商品实物硬广**：全套素材**无**二维码、小程序码、条形码、口令、微信号/手机号/网址，**无**商品实物实拍图或服务实景、促销价及违反《广告法》的夸大宣传。",
            "3. **文案与命名合规**：封面简称（`≤ 8` 字）仅限主体字号或注册商标；故事描述（`≤ 40` 字）客观简洁无诱导词；主封面无多余广告字；含外文或少数民族文字须附完整中文翻译。",
            "4. **证明材料齐全**：按需备好原创 **PSD 源文件**（实测进度：个人定制红包封面已测试通过，付费定制红包封面测试中）/《作品登记证书》、《商标注册证》、真人肖像身份证+授权书、第三方 IP/配乐授权书（有效期需覆盖提审后 ≥ 6 个月）及宗教/民族特殊元素说明。",
            "5. **平台生命周期提醒**：**审核通过即锁定，不可直接在线修改**封面、故事或跳转链接（修改须重提审）；常规审核 `1~3` 工作日；官方定价 `1 元/个` 且严禁向用户收费售卖；购买后 6 个月内须发放完毕，用户领取后 3 个月有效。",
            "",
        ]
    )
    has_story_audio = any(
        r["meta"].get("asset_type") == "story_video" and r["meta"].get("has_audio")
        for r in selected_results
    )
    if has_story_audio:
        checklist.extend(
            [
                "## 有声封面故事实机播放与发布建议",
                "1. **实机播放排查**：测试微信手机端有声故事时，请先关闭手机侧边物理静音键，拆开红包后将封面故事**下拉至全屏**并点击角落的小喇叭图标开启声音。",
                "2. **本地直传 vs 视频号绑定**：开放平台对本地直接上传的 MP4 有时会在扫码预览链路默认静音；若希望粉丝收听最稳，建议先将该故事视频发布到**视频号**，再在后台「封面故事 → 从视频号添加」绑定（还能顺带引流）。",
                "3. **版权合规**：确保所用配乐与音效为原创或已取得商用授权，避免因商业歌曲版权被驳回。",
                "",
            ]
        )
    checklist_path.write_text("\n".join(checklist), encoding="utf-8")

    return {
        "out_dir": str(dst_root),
        "uploaded_files": [f for _, f in copied],
        "skipped_superseded_files": [item["file"] for item in skipped],
        "checklist": str(checklist_path),
        "prefer": prefer,
    }
