"""
Unified CLI for 三看·微信红包封面助手 (`uv run scripts/hb.py <command>`).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from . import __version__
from .interaction import DIRECTION, dialog
from .audio_ops import (
    AUDIO_STYLE_CHOICES,
    generate_story_audio,
    get_music_spec_schema,
    mux_audio_to_story_video,
    parse_cues_spec,
)
from .blueprint_ops import (
    AESTHETIC_CHOICES,
    AUDIO_MODE_CHOICES,
    BUBBLE_LAYOUT_CHOICES,
    COVER_COMPOSITION_CHOICES,
    CRAFT_CHOICES,
    ENTITY_TYPE_CHOICES,
    MOTION_TIER_CHOICES,
    PENDANT_LAYOUT_CHOICES,
    STORY_MODE_CHOICES,
    get_wizard_options_catalog,
    render_blueprint_markdown,
    resolve_blueprint,
)
from .image_ops import (
    PROMPT_STYLE_CHOICES,
    assemble_modular_pendant,
    build_bubble_link_guide,
    build_gpt_layered_prompts,
    diagnose_pendant_violations,
    export_bubble_pendant,
    export_cover_pendant,
    export_static_cover,
    export_story_image,
    extract_bubble_breakout_pendant,
    generate_alignment_guides,
    prepare_pendant_from_raw,
    split_layered_shaped_master,
)
from .motion_ops import (
    LIVING_LIGHTING_CHOICES,
    LIVING_MOTION_CHOICES,
    PENDANT_MOTION_CHOICES,
    QUICK_VIDEO_PRESET_CHOICES,
    generate_animated_pendant_zip,
    generate_synced_cover_and_pendant,
    pack_external_sequence_frames,
    render_living_subject_video,
    render_quick_loop_video_from_static,
    transcode_video_for_wechat,
)
from .flow_preview import (
    FLOW_FRAME_CHOICES,
    FLOW_PRESET_CHOICES,
    render_full_flow_preview_mp4,
)
from .preview_ops import (
    render_candidate_board,
    render_bubble_check,
    render_continuity,
    generate_suite_preview_board,
    render_animated_open_preview_gif,
    render_animated_open_preview_mp4,
)
from .specs import GUIDES_DIR
from .validator import (
    DELIVERY_TYPES,
    check_cover_motion,
    package_submission_kit,
    render_validation_markdown,
    validate_asset,
    validate_directory,
)


def _print_json(data: dict | list) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2))


def _selected_prompts(prompts: dict[str, str], pendant: str | None, bubble: str | None,
                      story: str | None, *, static: bool = False) -> dict[str, str]:
    disabled = tuple(prefix for layout, prefix in (
        (pendant, "2_"), (bubble, "3_"), (story, "4_"),
    ) if layout == "none")
    if static:
        disabled += ("5_", "1b_")
    return {key: value for key, value in prompts.items() if not key.startswith(disabled)}


def _format_prompts_markdown(theme: str, style: str, prompts: dict[str, str]) -> str:
    md_lines = [f"# 《{theme}》微信红包封面全套 AI 提示词（style={style}）\n"]
    for k, v in prompts.items():
        md_lines.append(f"## {k}\n\n```text\n{v}\n```\n")
    return "\n".join(md_lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="uv run scripts/hb.py",
        description="三看·微信红包封面助手｜主图与气泡对照 / 破框异形 / 24fps动态挂件 / 动态视频全形态本地制作与质检工具箱",
    )
    parser.add_argument("-V", "--version", action="version", version=f"sankan-wx-redcover {__version__}")
    sub = parser.add_subparsers(dest="cmd", required=True)

    wizard = sub.add_parser("dialog", help="生成宿主 AskUserQuestion 弹窗参数")
    wizard.add_argument("stage", choices=("direction", "review"))
    wizard.add_argument("--known", nargs="*", choices=tuple(DIRECTION), default=[])

    wizard.add_argument("--detailed", action="store_true", help="仅用户要求逐项选择时展开，默认只问一题")
    wizard.add_argument("--theme", default="", help="已知主题")
    wizard.add_argument("--context", default="", help="场景、对象、情绪或参考图的视觉特征")
    wizard.add_argument("--style-option", nargs=2, action="append", metavar=("画风", "画面描述"),
                        help="宿主结合主题拟定的候选，重复三次")

    # 1. guides
    p_guides = sub.add_parser("guides", help="生成 2026 官方像素级安全区与异形挂件禁区对位垫图")
    p_guides.add_argument("--out-dir", default=str(GUIDES_DIR), help="输出目录")

    # 2. prompts
    p_prompts = sub.add_parser("prompts", help="生成防 UI 污染的全套 AI 分层提示词（支持双轴正交风格与构图参数）")
    p_prompts.add_argument("--mascot", required=True, help="主体/角色与动作描述")
    p_prompts.add_argument("--style-brief", default="", help="选定画风的名称与具体画面表现，支持自定义")
    p_prompts.add_argument("--emotion", default="", help="可选：情绪与动作意图")
    p_prompts.add_argument("--theme", default="主题创作", help="节日/品牌主题氛围")
    p_prompts.add_argument("--colors", default=None, help="色彩搭配方案（省略时根据意图决定）")
    p_prompts.add_argument(
        "--style",
        choices=list(PROMPT_STYLE_CHOICES),
        default=None,
        help="仅兼容显式指定的旧预设，新作使用 --style-brief",
    )
    p_prompts.add_argument("--aesthetic", choices=list(AESTHETIC_CHOICES), default=None, help="可选：轴A 审美气质")
    p_prompts.add_argument("--craft", choices=list(CRAFT_CHOICES), default=None, help="可选：轴B 画面工艺")
    p_prompts.add_argument("--composition", choices=list(COVER_COMPOSITION_CHOICES), default=None, help="可选：主图构图样式")
    p_prompts.add_argument("--pendant-layout", choices=list(PENDANT_LAYOUT_CHOICES), default=None, help="可选：封面挂件摆放方式")
    p_prompts.add_argument("--bubble-layout", choices=list(BUBBLE_LAYOUT_CHOICES), default=None, help="可选：气泡挂件模式")
    p_prompts.add_argument("--story-mode", choices=list(STORY_MODE_CHOICES), default=None, help="可选：封面故事形态")
    p_prompts.add_argument("--has-reference", action="store_true", help="是否附带用户参考图（仅沿用指定特征）")
    p_prompts.add_argument("--save", help="可选：保存为 Markdown 文件路径")

    # 2b. blueprint
    p_bp = sub.add_parser("blueprint", help="生成创作蓝图、分步制作命令与提示词")
    p_bp.add_argument("--list-options", action="store_true", help="仅供开发查询，不作为用户弹窗。输出参数目录与防撕裂矩阵 JSON")
    for creative in (p_bp, p_prompts):
        creative.add_argument("--detail", default="", help="主图在手机尺寸仍要看得见的具体细节")
        creative.add_argument("--story-beat", default="", help="故事展开后新增的画面，不写进主图或提审文案")
        creative.add_argument("--scene", default="", help="本次场景空间、视线与构图")
        creative.add_argument("--movement", default="", help="各元素动作和时序")
        creative.add_argument("--extension", default="", help="仅描述封面挂件，气泡装饰单独构思")
    p_bp.add_argument("--mascot", help="主体/角色与画面描述（非 --list-options 时必填）")
    p_bp.add_argument("--style-brief", default="", help="选定画风的名称与具体画面表现，支持自定义")
    p_bp.add_argument("--emotion", default="", help="可选：情绪与动作意图")
    p_bp.add_argument("--theme", default="主题创作", help="节日/品牌主题")
    p_bp.add_argument("--short-name", default="", help="封面简称 (≤8字)")
    p_bp.add_argument("--greeting", default="恭喜发财，大吉大利", help="预览祝福语")
    p_bp.add_argument("--story-desc", default="", help="可选：封面故事描述 (≤40字)")
    p_bp.add_argument("--entity", choices=list(ENTITY_TYPE_CHOICES), default="individual_business", help="主体类型：individual_business | personal | enterprise")
    p_bp.add_argument("--aesthetic", choices=[*AESTHETIC_CHOICES, "open"], default="open", help="轴A 审美气质")
    p_bp.add_argument("--craft", choices=[*CRAFT_CHOICES, "open"], default="open", help="轴B 画面工艺")
    p_bp.add_argument("--motion-tier", choices=list(MOTION_TIER_CHOICES), default="full_dynamic", help="动静形态")
    p_bp.add_argument("--audio-mode", choices=list(AUDIO_MODE_CHOICES), default="auto_synth", help="声音方案")
    p_bp.add_argument("--audio-style", choices=list(AUDIO_STYLE_CHOICES), default=None, help="可选：显式指定原创配乐曲风")
    p_bp.add_argument("--custom-audio", default=None, help="可选：已授权的外部音频路径")
    p_bp.add_argument("--composition", choices=list(COVER_COMPOSITION_CHOICES), default="open", help="主图构图样式")
    p_bp.add_argument("--top-only", action="store_true", help="仅用户明确要求只做顶饰时使用")
    p_bp.add_argument("--pendant-layout", choices=list(PENDANT_LAYOUT_CHOICES), default="three_sided_modular", help="整套默认顶部及左右三面破框")
    p_bp.add_argument("--bubble-layout", choices=list(BUBBLE_LAYOUT_CHOICES), default="top_badge", help="气泡挂件模式")
    p_bp.add_argument("--story-mode", choices=list(STORY_MODE_CHOICES), default="dual_scene_video", help="封面故事形态")
    p_bp.add_argument("--pendant-motion", choices=list(PENDANT_MOTION_CHOICES), default=None, help="可选：封面挂件动效")
    p_bp.add_argument("--cover-preset", choices=list(QUICK_VIDEO_PRESET_CHOICES), default=None, help="可选：主封面视频动效预设")
    p_bp.add_argument("--living-motion", choices=list(LIVING_MOTION_CHOICES), default=None, help="可选：3D 整机弹性动效")
    p_bp.add_argument("--living-lighting", choices=list(LIVING_LIGHTING_CHOICES), default=None, help="可选：3D 立体光效")
    p_bp.add_argument("--colors", default=None, help="可选：自定义主色调")
    p_bp.add_argument("--reference", action="append", default=None, help="可选：用户参考图路径（可重复传入）")
    p_bp.add_argument("--work-dir", default=None, help="可选：工作目录路径（传入后自动落盘 blueprint.json / design_blueprint.md / prompts.md）")
    p_bp.add_argument("--json-out", default=None, help="可选：blueprint.json 输出路径")
    p_bp.add_argument("--md-out", default=None, help="可选：design_blueprint.md 输出路径")
    p_bp.add_argument("--prompts-out", default=None, help="可选：prompts.md 输出路径")

    # 3. export-cover
    p_cover = sub.add_parser("export-cover", help="导出合规普通静态封面图 (957x1278, sRGB, <=500KB)")
    p_cover.add_argument("input", help="输入原图路径")
    p_cover.add_argument("output", help="输出封面路径 (.jpg 或 .png)")
    p_cover.add_argument("--center-y", type=float, default=0.5, help="纵向裁切重心 0.0(顶)~1.0(底)，默认 0.5")
    p_cover.add_argument(
        "--fit-mode",
        choices=["auto", "crop", "extend"],
        default="auto",
        help="比例适配模式：auto(默认，检测到边缘含图案被裁切时自动无裁切延展) | crop(中心裁切) | extend(强制无裁切无缝延展)",
    )

    # 4. export-pendant
    p_pend = sub.add_parser("export-pendant", help="导出合规静态异形挂件（自动清空 2026 官方禁区并压至 <=300KB）")
    p_pend.add_argument("--type", choices=["cover", "bubble"], default="cover", help="cover(1053x1746) 或 bubble(480x384)")
    p_pend.add_argument("--feather", type=int, default=0, help="禁区外侧柔和羽化像素（默认 0）")
    p_pend.add_argument("input", help="输入透明 PNG 路径")
    p_pend.add_argument("output", help="输出透明 PNG 路径")

    # 4b. prep-pendant
    p_prep = sub.add_parser(
        "prep-pendant",
        help="【通用抠图+防露角排版】从纯黑/纯白/透明 AI 前景图一键生成合规封面挂件(1053x1746)或气泡挂件(480x384)",
    )
    p_prep.add_argument("input", help="输入原始前景图路径（支持纯黑底/纯白底/纯色底/透明底 JPG/PNG）")
    p_prep.add_argument("output", help="输出合规透明 PNG 路径")
    p_prep.add_argument("--type", choices=["cover", "bubble"], default="cover", help="cover(1053x1746) 或 bubble(480x384)")
    p_prep.add_argument(
        "--bg-mode",
        choices=["auto", "keep", "black", "white", "edge", "chroma_blue", "chroma_green"],
        default="auto",
        help="背景抠除模式：auto(自动判别) | black(黑底发光无灰边) | white(白底边缘防误抠) | edge(纯色边缘漫水) | chroma_blue(纯蓝幕光学抠图) | chroma_green(纯绿幕光学抠图) | keep(已有透明)",
    )
    p_prep.add_argument(
        "--layout",
        choices=["auto", "keep", "top_center", "three_sided", "wings_wrap", "bubble_top", "bubble_through", "bubble_wrap", "bubble_linked"],
        default="auto",
        help="排版构图：top_center(主角跨坐顶中) | wings_wrap(双翼全包两顶角+顶缘羽化) | three_sided(三面框+顶缘羽化) | bubble_top(气泡顶饰) | bubble_through(气泡上下贯通破框) | bubble_wrap(气泡上下双元件成对破框) | bubble_linked(保坐标一体穿框联动，对齐bubble-link-guide底版)",
    )
    p_prep.add_argument("--bottom", default=None, help="仅 bubble_wrap / bubble_linked 模式下可选：独立的底部破框元件图路径")
    p_prep.add_argument("--cover", default=None, help="气泡挂件用主封面模拟实际底色，靠右择位并检查轮廓对比")
    p_prep.add_argument(
        "--bubble-seam-feather",
        type=int,
        default=-1,
        help="仅 bubble_through / bubble_linked 模式：气泡内缘禁区接缝羽化像素，-1=自动 12px/6px",
    )
    p_prep.add_argument("--scale", type=float, default=1.0, help="缩放系数（默认 1.0）")
    p_prep.add_argument("--dx", type=int, default=0, help="水平微调像素（默认 0）")
    p_prep.add_argument("--dy", type=int, default=0, help="垂直微调像素（默认 0）")
    p_prep.add_argument("--feather-top", type=int, default=-1, help="禁区顶边 y=342 上方柔和羽化高度（-1=自动，wings_wrap/three_sided默认44px）")
    p_prep.add_argument("--feather-side", type=int, default=-1, help="禁区左右及底边柔和羽化像素（-1=自动，wings_wrap/three_sided默认18px）")
    p_prep.add_argument("--outer-margin", type=int, default=-1, help="外围画布安全留白像素（-1=自动，封面挂件默认12px/气泡14px，防画布外边硬裁切）")

    # 4c. assemble-pendant
    p_asm = sub.add_parser(
        "assemble-pendant",
        help="【三面/云纹/花边挂件首选】用独立完整元件（顶冠+转角+侧边单元）严格 1:1 等比拼装 1053x1746 封面挂件（零压扁/零裁切/零悬空缝隙）",
    )
    p_asm.add_argument("--top", help="可选：独立顶部冠饰/横幅云纹原图路径")
    p_asm.add_argument("--corner", help="可选：左上角包角装饰原图路径（自动镜像至右上角）")
    p_asm.add_argument("--corner-right", help="可选：单独指定右上角装饰（不传则镜像 --corner）")
    p_asm.add_argument("--side", action="append", help="可选：侧边独立完整小图案单元（可重复传入多次轮换，自动 1:1 排入 96px 侧边带并镜像到右侧）")
    p_asm.add_argument("--side-strip", help="可选：竖条状侧边完整装饰原图路径（与 --side 二选一）")
    p_asm.add_argument("--bottom", help="可选：底部装饰原图路径（y=1654..1738）")
    p_asm.add_argument("--out", required=True, help="输出 1053x1746 透明封面挂件 PNG 路径")
    p_asm.add_argument("--bubble-out", help="可选：同步导出 480x384 气泡挂件 PNG 路径")
    p_asm.add_argument("--bubble-src", help="可选：指定独立气泡徽章原图（不传则自动从角饰/侧边独立元件选取）")
    p_asm.add_argument(
        "--bubble-layout",
        choices=["bubble_top", "bubble_through", "bubble_wrap"],
        default="bubble_top",
        help="气泡挂件排版：bubble_top(默认仅顶部) | bubble_through(单图上下贯通) | bubble_wrap(上下成对破框)",
    )
    p_asm.add_argument("--bubble-bottom", default=None, help="仅 bubble_wrap 模式可选：独立的底部破框元件图路径")
    p_asm.add_argument(
        "--bg-mode",
        choices=["auto", "keep", "black", "white", "edge", "chroma_blue", "chroma_green"],
        default="auto",
        help="背景抠除模式（默认 auto）",
    )
    p_asm.add_argument("--top-width", type=int, default=860, help="顶冠等比最大宽度（默认 860；无 --corner 时自动放宽至全宽）")
    p_asm.add_argument("--top-seat-y", type=int, default=160, help="顶冠中段底缘目标压边 y 坐标（主卡顶边在 y=114，默认 160 稳固压边消黑缝）")
    p_asm.add_argument("--corner-size", type=int, default=260, help="左上/右上包角元件等比最大尺寸（默认 260）")
    p_asm.add_argument("--side-width", type=int, default=84, help="单侧元件最大宽度（受 96px 禁区约束，自动限幅 <= 94-outer_margin，默认 84）")
    p_asm.add_argument("--side-start-y", type=int, default=318, help="侧边链起始 y 坐标（默认 318，自然衔接转角后方）")
    p_asm.add_argument("--side-end-y", type=int, default=1646, help="侧边链结束 y 坐标（默认 1646，刚好收在禁区底缘上方防截断）")
    p_asm.add_argument("--side-overlap", type=float, default=0.14, help="侧边相邻独立元件纵向搭接比例（0.0~0.45，默认 0.14）")
    p_asm.add_argument("--no-taper", action="store_true", help="关闭侧边最末 2 枚元件的渐细收尾缩放")
    p_asm.add_argument("--outer-margin", type=int, default=8, help="外围画布安全留白像素（默认 8，留足 86px 侧边合规通道）")

    # 4d. bubble-link-guide
    p_blg = sub.add_parser(
        "bubble-link-guide",
        help="从主封面反推生成 1:1 对齐的 480x384 气泡联动对齐底版与 750x384 实机参考图（用于一体穿框联动挂件）",
    )
    p_blg.add_argument("cover", help="主封面路径 (957x1278)")
    p_blg.add_argument("--out-dir", required=True, help="输出参考图目录")
    p_blg.add_argument("--prefix", default="bubble", help="输出文件名前缀（默认 bubble）")
    p_blg.add_argument(
        "--bubble-crop-y-ratio",
        type=float,
        default=0.503,
        help="主封面纵向裁切比例 0.0~1.0（默认 0.503，对应真机 y≈36.8%%~63.7%%）",
    )
    p_blg.add_argument("--greeting", default="恭喜发财，大吉大利", help="参考气泡预览祝福语")
    p_blg.add_argument("--short-name", default="", help="可选：参考气泡右下角封面简称 (≤8字)")

    # 4e. bubble-breakout
    p_bb = sub.add_parser(
        "bubble-breakout",
        help="【直裁延续破框首选】将 957x1278 或 1053x1746 主前景按 2x 实机气泡坐标直接投影提取顶/底破框元素 (480x384)",
    )
    p_bb.add_argument("fg", help="对齐的主前景层路径 (957x1278 或 1053x1746)")
    p_bb.add_argument("output", help="输出 480x384 合规透明 PNG 路径")
    p_bb.add_argument(
        "--bg-mode",
        choices=["auto", "keep", "black", "white", "edge", "chroma_blue", "chroma_green"],
        default="auto",
        help="背景抠除模式（默认 auto）",
    )
    p_bb.add_argument("--bubble-crop-y-ratio", type=float, default=0.503, help="与预览对齐的纵向裁切比例（默认 0.503）")
    p_bb.add_argument("--seam-feather-top", type=int, default=12, help="气泡顶内缘 y=60 往下余弦渐隐像素（默认 12）")
    p_bb.add_argument("--seam-feather-bottom", type=int, default=12, help="气泡底内缘 y=324 往上余弦渐隐像素（默认 12）")
    p_bb.add_argument("--squeeze-power", type=float, default=1.8, help="边缘轻度非线性收束指数 1.0~2.0（默认 1.8）")
    p_bb.add_argument("--top-overlay", default=None, help="可选：顶部叠加装饰路径（如迷你顶标/横幅）")
    p_bb.add_argument("--top-scale", type=float, default=1.0, help="top-overlay 缩放系数")
    p_bb.add_argument("--top-dx", type=int, default=0, help="top-overlay 水平偏移 px")
    p_bb.add_argument("--top-dy", type=int, default=0, help="top-overlay 垂直偏移 px")
    p_bb.add_argument("--top-max-h", type=int, default=74, help="top-overlay 最大高度 px（默认 74）")
    p_bb.add_argument("--top-anchor-y", type=int, default=4, help="top-overlay 顶边起始 y（默认 4）")
    p_bb.add_argument("--bottom-overlay", default=None, help="可选：底部叠加装饰路径（如独立底台/金珠/飞钞）")
    p_bb.add_argument("--bottom-scale", type=float, default=1.0, help="bottom-overlay 缩放系数")
    p_bb.add_argument("--bottom-dx", type=int, default=0, help="bottom-overlay 水平偏移 px")
    p_bb.add_argument("--bottom-dy", type=int, default=0, help="bottom-overlay 垂直偏移 px")
    p_bb.add_argument("--bottom-max-h", type=int, default=66, help="bottom-overlay 最大高度 px（默认 66）")
    p_bb.add_argument("--cover", default=None, help="可选：同步生成 750x384 合成实机对比预览图的主封面路径")
    p_bb.add_argument("--greeting", default="恭喜发财，大吉大利", help="校验图气泡祝福语")
    p_bb.add_argument("--short-name", default=None, help="校验图气泡右下简称 (≤8字)")

    # 5. diagnose-pendant
    p_diag = sub.add_parser("diagnose-pendant", help="扫描异形挂件官方不可编辑禁区越界像素并输出品红标红诊断图")
    p_diag.add_argument("--type", choices=["cover", "bubble"], default="cover", help="cover 或 bubble")
    p_diag.add_argument("--diag-out", required=True, help="输出品红标红诊断图 PNG 路径")
    p_diag.add_argument("--alpha-threshold", type=int, default=1, help="透明度判定阈值（微信官方为 1）")
    p_diag.add_argument("input", help="待诊断的透明 PNG 路径")

    # 6. split-shaped
    p_split = sub.add_parser(
        "split-shaped",
        help="【无缝跨界联动神器】将『封面底图 + 破框前景（支持纯黑/白/蓝绿幕自动抠图）』像素对齐拆分为 挂件显示上半 + 封面延续下半 的无缝联动套装",
    )
    p_split.add_argument("--bg", required=True, help="封面背景底图路径")
    p_split.add_argument("--fg", required=True, help="跨界破框前景路径（支持透明 PNG 或纯黑/纯白/蓝绿幕 AI 原图）")
    p_split.add_argument("--out-dir", required=True, help="输出目录")
    p_split.add_argument("--prefix", default="shaped", help="输出文件名前缀")
    p_split.add_argument(
        "--bg-mode",
        choices=["auto", "keep", "black", "white", "edge", "chroma_blue", "chroma_green"],
        default="auto",
        help="前景去背模式：auto(默认自动识别透明/黑/白/蓝绿幕) | black(黑底发光) | white | edge | chroma_blue | chroma_green | keep",
    )
    p_split.add_argument(
        "--layout",
        choices=["auto", "top_relay", "full_wrap"],
        default="auto",
        help="跨界联动排布：auto(默认) | top_relay(顶部跨界如蛋糕/角色上半挂件+下半封面) | full_wrap(顶+左右三面跨界连体包裹，自动收束在红盖上方)",
    )
    p_split.add_argument(
        "--protrude-ratio",
        type=float,
        default=None,
        help="顶部跨界探出比例（0.15~0.75，例如 0.35 表示约 35%% 露在挂件破框、65%% 无缝延续到主封面）",
    )
    p_split.add_argument(
        "--seam-feather",
        type=int,
        default=36,
        help="前景越过禁区交接时的平滑羽化接力像素（默认 36；左右侧自动限幅 ≤32px 防止虚化出卡片外）",
    )
    p_split.add_argument("--scale", type=float, default=1.0, help="前景缩放比例（默认 1.0）")
    p_split.add_argument("--dx", type=int, default=0, help="前景水平微调像素")
    p_split.add_argument("--dy", type=int, default=0, help="前景垂直微调像素")
    p_split.add_argument(
        "--fit-mode",
        choices=["auto", "crop", "extend"],
        default="auto",
        help="背景底图比例适配模式：auto | crop | extend",
    )
    p_split.add_argument("--corner", default=None, help="可选：叠加左上实心 L 形包角原图路径（自动镜像右角并锚定卡片顶角）")
    p_split.add_argument("--corner-right", default=None, help="可选：单独指定右上包角原图路径")
    p_split.add_argument("--side", action="append", default=None, help="可选：叠加侧边装饰小单元原图路径（可重复传入，适合红盖区下段侧饰）")
    p_split.add_argument("--corner-size", type=int, default=260, help="包角最大尺寸 px（默认 260）")
    p_split.add_argument("--side-width", type=int, default=84, help="侧边单元素宽度 px（默认 84，最大 84）")
    p_split.add_argument("--bubble-src", default=None, help="可选：独立 1:1 气泡徽章原图路径")
    p_split.add_argument("--bubble-out", default=None, help="可选：同步导出 480x384 气泡挂件 PNG 路径")
    p_split.add_argument("--save-master-fg", action="store_true", help="同步导出对齐的 1053x1746 前景母版供 bubble-breakout 直裁衔接")
    p_split.add_argument(
        "--bubble-layout",
        choices=["bubble_top", "bubble_through", "bubble_wrap"],
        default="bubble_top",
        help="气泡挂件排版：bubble_top(默认仅顶部) | bubble_through(单图上下贯通) | bubble_wrap(上下成对破框)",
    )
    p_split.add_argument("--bubble-bottom", default=None, help="仅 bubble_wrap 模式可选：独立的底部破框元件图路径")

    # 7. export-story
    p_story = sub.add_parser("export-story", help="导出合规封面故事静态图 (750x1250, <=300KB)")
    p_story.add_argument("input", help="输入原图路径")
    p_story.add_argument("output", help="输出路径 (.jpg 或 .png)")
    p_story.add_argument(
        "--fit-mode",
        choices=["auto", "crop", "extend"],
        default="auto",
        help="比例适配模式：auto(默认，检测到边缘含图案被裁切时自动无裁切延展) | crop(中心裁切) | extend(强制无裁切无缝延展)",
    )

    # 8. animate-pendant
    p_anim = sub.add_parser("animate-pendant", help="【零AE门槛】静态透明封面挂件（或 none 纯程序化烟花）一键渲染 24fps 无缝循环动态序列帧 ZIP (<=20MB)")
    p_anim.add_argument("input", help="输入 1053x1746 透明封面挂件 PNG；`--motion firework_burst` 强烈推荐传 `none` 纯程序化生成")
    p_anim.add_argument("output", help="输出 .zip 路径")
    p_anim.add_argument(
        "--motion",
        choices=list(PENDANT_MOTION_CHOICES),
        default="plain_wave",
        help="动效模式：plain_wave(无闪点柔波)|float|swing|pulse|float_sparkle|bounce_peek|sparkle_breathe|elastic_swing | ribbon_wave(非刚体底锚柔波) | halo_breath(流光轮廓呼吸不缩水) | wing_flap(非刚体真扇翅) | firework_burst(满宽+三面连续拉丝烟花) | gold_explosion(3D金箔破框大爆发)",
    )
    p_anim.add_argument("--frames", type=int, default=48, help="总帧数 (24~72，默认 48 = 2.0s @ 24fps)")
    p_anim.add_argument("--amp", type=float, default=8.0, help="悬浮/弹跳振幅像素（默认 8）")
    p_anim.add_argument("--swing-deg", type=float, default=2.5, help="摇摆/歪头基准角度（默认 2.5）")
    p_anim.add_argument("--static-out", help="可选：同步导出合规静态回退封面挂件 PNG (1053x1746, <=300KB，适合配合 firework_burst + none 一键双出)")

    # 9. pack-sequence
    p_seq = sub.add_parser("pack-sequence", help="处理 Rive / AE 导出序列帧目录（修边/清禁区/量化/00001.png 重命名打包 ZIP）")
    p_seq.add_argument("input_dir", help="包含导出 PNG 帧的目录")
    p_seq.add_argument("output_zip", help="输出 .zip 路径")
    p_seq.add_argument("--target", choices=["cover_pendant", "cover"], default="cover_pendant")
    p_seq.add_argument("--fix-rive-1px", action="store_true", help="修复 Rive 导出左侧 1px 偏移")

    # 10. transcode-video
    p_vid = sub.add_parser("transcode-video", help="将即梦/可灵/AE 原视频一键转码为微信合规 MP4 (H.264 + yuv420p)")
    p_vid.add_argument("input", help="原始视频路径")
    p_vid.add_argument("output", help="输出合规 .mp4 路径")
    p_vid.add_argument("--mode", choices=["cover", "story"], default="cover")
    p_vid.add_argument("--duration", type=float, help="截取时长秒数")
    p_vid.add_argument("--mute", action="store_true", help="强制导出静音视频（cover 模式默认静音）")
    p_vid.add_argument("--keep-audio", action="store_true", help="强制保留 44.1kHz AAC-LC 音轨（story 模式默认保留）")
    p_vid.add_argument(
        "--fit-mode",
        choices=["auto", "crop", "extend"],
        default="auto",
        help="比例适配模式：auto(默认，横向裁切 >6%% 时自动柔焦延展防切边) | crop(中心裁切) | extend(强制无裁切延展)",
    )
    p_vid.add_argument("--fps", type=float, help="可选：目标帧率（主视频默认 30fps，故事保留源帧率至多 30fps）")
    p_vid.add_argument(
        "--loop-mode",
        choices=["cut", "crossfade", "pingpong", "auto"],
        default="cut",
        help="循环衔接模式：cut(默认直截) | crossfade(首尾平滑叠化无缝循环) | pingpong(正放+倒放无缝循环) | auto(按首尾帧差自动选择)",
    )

    # 11. quick-video
    p_qvid = sub.add_parser(
        "quick-video",
        help="由静态图直出微信合规无缝循环动态 MP4（cover=3:4 1~3s / story=3:5 1~15s 含音频码率余量）",
    )
    p_qvid.add_argument("input", help="输入静态封面图或封面故事图路径")
    p_qvid.add_argument("output", help="输出 .mp4 路径")
    p_qvid.add_argument(
        "--mode",
        choices=["cover", "story"],
        default="cover",
        help="输出模式：cover(默认 1440x1920 主封面 1~3s) | story(750x1250 3:5 故事视频 1~15s，低码率预留音轨空间)",
    )
    p_qvid.add_argument(
        "--preset",
        choices=list(QUICK_VIDEO_PRESET_CHOICES),
        default="ambient_light",
        help="动效预设：gold_bokeh|gold_sweep|firework_glow|breathing_rim | burst_gold(3D扑面金箔大爆发) | firework_blast(物理拉丝烟花+受光照明) | angel_radiance(高饱和神圣光翼射线) | studio_3d_sweep(通用3D单图棚拍扫光)",
    )
    p_qvid.add_argument("--duration", type=float, default=2.5, help="时长秒数 (cover: 1.0~3.0, story: 1.0~15.0，默认 2.5)")
    p_qvid.add_argument("--fps", type=int, default=None, help="帧率 (12~30，主封面默认 30，故事 24)")
    p_qvid.add_argument("--no-protect-top-text", action="store_true", help="关闭顶部微信白字安全区特效柔化保护")

    # 11a. sync-motion
    p_sync = sub.add_parser(
        "sync-motion",
        help="【主封面+破框联动】以同一周期输出主封面 MP4（默认 30fps）与 24fps 挂件 ZIP",
    )
    p_sync.add_argument("--cover", required=True, help="输入静态主封面图路径")
    p_sync.add_argument("--pendant", required=True, help="输入 1053x1746 真破框透明封面挂件 PNG 路径")
    p_sync.add_argument("--cover-video-out", required=True, help="输出主封面动态 MP4 路径")
    p_sync.add_argument("--pendant-zip-out", required=True, help="输出同相位 24fps 挂件序列帧 ZIP 路径")
    p_sync.add_argument(
        "--cover-preset",
        choices=list(QUICK_VIDEO_PRESET_CHOICES),
        default="ambient_light",
        help="主封面动态预设（默认 ambient_light）",
    )
    p_sync.add_argument(
        "--pendant-motion",
        choices=list(PENDANT_MOTION_CHOICES),
        default="plain_wave",
        help="破框挂件动效模式（默认 plain_wave）",
    )
    p_sync.add_argument("--duration", type=float, default=2.0, help="联动循环时长秒数（1.0~3.0，默认 2.0，主视频 60 帧，挂件 48 帧）")
    p_sync.add_argument("--amp", type=float, default=8.0, help="挂件振幅像素（默认 8.0）")
    p_sync.add_argument("--swing-deg", type=float, default=2.2, help="挂件摆角（默认 2.2）")
    p_sync.add_argument("--no-protect-top-text", action="store_true", help="关闭主封面顶部白字安全区特效柔化保护")

    # 11b. living-cover
    p_living = sub.add_parser("living-cover", help="背景和运动层合成动态主图")
    p_living.add_argument("--bg", required=True, help="3:4 静止场景层路径")
    p_living.add_argument("--subject", required=True, help="独立运动层路径（纯蓝幕 #0038FF / 纯绿幕 / 纯黑白 / 透明 PNG）")
    p_living.add_argument("--out", required=True, help="输出动态封面 .mp4 路径")
    p_living.add_argument(
        "--bg-mode",
        choices=["auto", "keep", "black", "white", "edge", "chroma_blue", "chroma_green"],
        default="auto",
        help="主体抠图模式（默认 auto 自动识别蓝幕/绿幕/透明/黑白底）",
    )
    p_living.add_argument(
        "--motion",
        choices=list(LIVING_MOTION_CHOICES),
        default="float_breath",
        help="整机弹性动效：wiggle_bounce(Q弹扭摆) | float_breath(仙气悬浮) | excited_shimmy(蓄力微颤) | swing_hop(欢快摇跳)",
    )
    p_living.add_argument(
        "--lighting",
        choices=list(LIVING_LIGHTING_CHOICES),
        default="none",
        help="3D 实时立体光效：warm_gold(暖金轮廓光+体积背光) | studio_rim(商业棚拍双侧轮廓光) | cyber_neon(赛博青紫双色霓虹边光) | dreamy_halo(梦幻柔光晕) | none(无额外光效)",
    )
    p_living.add_argument("--aligned", action="store_true", help="保留透明整幅图层的原始位置和比例，关闭视差，忽略 scale 与 center-y")
    p_living.add_argument("--no-parallax", action="store_true", help="关闭背景 2.5D 景深视差微移")
    for video_parser in (p_vid, p_qvid, p_sync, p_living):
        quality = video_parser.add_mutually_exclusive_group()
        quality.add_argument("--legacy", dest="hd", action="store_false", default=None, help="沿用旧版主视频规格")
        quality.add_argument("--hd", action="store_true", default=None,
                                  help="高清主封面 1440×1920，30fps，目标 2900kbps，静音，自动校验降码率")
    p_living.add_argument("--duration", type=float, default=3.0, help="时长秒数 (1.0~3.0，默认 3.0)")
    p_living.add_argument("--fps", type=int, default=None, help="帧率 (12~30，主封面默认 30，故事 24)")
    p_living.add_argument("--scale", type=float, default=0.72, help="主体占画宽比例（默认 0.72）")
    p_living.add_argument("--center-y", type=float, default=0.61, help="主体纵向中心比例（默认 0.61，避开顶字与底按钮）")
    p_living.add_argument("--no-ribbons", action="store_true", help="关闭背景流动金纱飘带")
    p_living.add_argument("--no-stardust", action="store_true", help="关闭前景升腾金粉星尘")
    p_living.add_argument("--static-out", help="可选：同步导出第 0 帧端正对齐的 957x1278 静态主封面 JPG")

    # 11c. story-audio
    p_saud = sub.add_parser("story-audio", help="按本次设计定制开放式多轨配乐规格（--spec）合成原创故事音频并混流（兼容旧 --style）")
    p_saud.add_argument("input", nargs="?", default="none", help="故事视频 MP4 路径；填 `none` 则直接导出独立音频 (.wav/.m4a)")
    p_saud.add_argument("output", nargs="?", default=None, help="输出路径（带音轨的 .mp4，或独立 .wav/.m4a）")
    p_saud.add_argument(
        "--spec",
        default=None,
        help="推荐：传入为本次主题与画面专门编写的配乐规格 JSON 文件路径或内联 JSON 字符串（详见 references/audio-spec.md）",
    )
    p_saud.add_argument(
        "--dump-spec-schema",
        action="store_true",
        help="输出开放式配乐规格（Music Spec）完整字段 Schema 与可用音色/节奏清单",
    )
    p_saud.add_argument(
        "--style",
        choices=[*AUDIO_STYLE_CHOICES, "auto"],
        default="auto",
        help="兼容旧版预设名（未传 --spec 时生效）",
    )
    p_saud.add_argument("--theme", default="", help="可选：未传 --spec 时的主题描述")
    p_saud.add_argument("--emotion", default="", help="可选：未传 --spec 时的情绪描述")
    p_saud.add_argument("--style-brief", default="", help="可选：未传 --spec 时的表现手法描述")
    p_saud.add_argument("--movement", default="", help="可选：未传 --spec 时的动作描述")
    p_saud.add_argument("--seed", type=int, default=None, help="可选：作曲变奏种子")
    p_saud.add_argument("--duration", type=float, default=12.0, help="独立导出时的时长秒数 (1.0~15.0，传视频时自动按视频时长对齐)")
    p_saud.add_argument("--bpm", type=float, help="可选：指定节拍速度 BPM")
    p_saud.add_argument("--fps", type=int, default=24, help="配合 --beats-every-frames 使用的帧率（默认 24）")
    p_saud.add_argument("--beats-every-frames", type=int, help="可选：每隔 N 帧精准打一次卡点音效（如 7 帧 = 102.86 BPM）")
    p_saud.add_argument("--beat-start", type=float, help="可选：卡点主律动开始时间（秒）")
    p_saud.add_argument("--beat-end", type=float, help="可选：卡点主律动结束时间（秒）")
    p_saud.add_argument("--pop-at", type=float, help="可选：在指定秒数插入清脆开盒/开蛋高光音效")
    p_saud.add_argument("--cues", help="可选：多时间点卡点序列，格式如 `0.6:whoosh,1.8:pop,3.5:chime,5.0:sparkle`")
    p_saud.add_argument("--auto-cues", action="store_true", help="自动分析输入故事视频画面切镜/高光峰值并配卡点音效")
    p_saud.add_argument("--no-loudnorm", action="store_true", help="关闭 EBU R128 (-14 LUFS / -1 dBTP) 响度标准化")
    p_saud.add_argument("--bitrate", type=int, default=96, help="AAC 音轨码率 kbps（默认 96k，超 1600k 总码率预算时自动降档）")
    p_saud.add_argument("--audio-out", help="可选：额外导出独立 .m4a 试听文件")

    # 11d. mux-audio
    p_mux = sub.add_parser("mux-audio", help="【更新点二】将外部配乐/WAV/MP3 无损画面混流进封面故事 MP4（强制 44.1kHz AAC-LC + mp42 + -14 LUFS 响度标准化 + 总码率预算护栏）")
    p_mux.add_argument("--video", required=True, help="封面故事视频 MP4 路径")
    p_mux.add_argument("--audio", required=True, help="外部音频路径（.wav / .mp3 / .m4a）")
    p_mux.add_argument("--out", required=True, help="输出带音轨的 MP4 路径（支持与 --video 同路径原地更新）")
    p_mux.add_argument("--bitrate", type=int, default=96, help="AAC 音轨码率 kbps（默认 96k）")
    p_mux.add_argument("--no-loudnorm", action="store_true", help="关闭 EBU R128 (-14 LUFS / -1 dBTP) 响度标准化")
    p_mux.add_argument("--audio-out", help="可选：同步导出独立 .m4a 试听文件")

    # 12. preview
    bubble_check = sub.add_parser("bubble-check", help="比较气泡底图、独立挂件及叠加效果")
    bubble_check.add_argument("cover", type=Path)
    bubble_check.add_argument("pendant", type=Path)
    bubble_check.add_argument("--out", required=True, type=Path)
    bubble_check.add_argument("--pair", action="store_true")
    bubble_check.add_argument("--short-name", default="")
    compare = sub.add_parser("compare", help="同图对照拆红包页和长短文案气泡")
    for view in (compare, bubble_check):
        view.add_argument("--greeting", default="", help="仅用于预览的模拟祝福语")
    compare.add_argument("--main-only", action="store_true", help="仅看拆红包页，用于原画选稿")
    continuity = sub.add_parser("continuity", help="对照原画、交付静帧与实际视频关键帧")
    continuity.add_argument("original", type=Path)
    continuity.add_argument("still", type=Path)
    continuity.add_argument("--video", type=Path)
    continuity.add_argument("--out", type=Path, required=True)
    compare.add_argument("covers", type=Path, nargs="+")
    compare.add_argument("--out", required=True, type=Path)
    compare.add_argument("--short-name", default="")
    compare.add_argument("--cover-pendant", type=Path)
    compare.add_argument("--pendant-zip", type=Path)
    compare.add_argument("--bubble-pendant", type=Path)
    compare.add_argument("--video", type=Path, help="同步输出单个主封面视频的同名 GIF 预览")

    p_prev = sub.add_parser("preview", help="本地模拟多场景预览看板（浅/深色气泡）+ 动态拆红包 GIF / 高清 1080p MP4")
    p_prev.add_argument("--cover", required=True, help="封面图路径")
    p_prev.add_argument("--cover-pendant", help="可选：异形封面挂件 PNG 路径")
    p_prev.add_argument("--bubble-pendant", help="可选：异形气泡挂件 PNG 路径")
    p_prev.add_argument("--story", help="可选：封面故事图路径")
    p_prev.add_argument("--sender", help="可选：预览发红包人昵称")
    p_prev.add_argument("--greeting", help="可选：预览祝福语")
    p_prev.add_argument("--short-name", help="可选：封面简称 (≤8字)")
    p_prev.add_argument("--chat-theme", choices=["light", "dark", "both"], default="both", help="聊天气泡浅/深色预览")
    p_prev.add_argument(
        "--bubble-crop-y-ratio",
        type=float,
        default=0.503,
        help="聊天气泡底图取自封面图的纵向裁切位置比例 0.0~1.0（默认 0.503，对应真机 y≈36.8%%~63.7%%）",
    )
    p_prev.add_argument("--out", required=True, help="输出总览预览图路径")
    p_prev.add_argument("--gif-out", help="可选：动态拆红包预览 GIF 输出路径")
    p_prev.add_argument("--mp4-out", help="可选：高清 1080p 实机拆红包动态预览 MP4 输出路径")
    p_prev.add_argument("--mp4-loops", type=int, default=2, help="高清预览 MP4 循环遍数（1~6，默认 2）")
    p_prev.add_argument("--mp4-height", type=int, default=1920, help="高清预览 MP4 纵向分辨率（默认 1920 = 1080x1920）")
    p_prev.add_argument("--cover-video", help="可选：用于动态预览的 MP4 封面视频")
    p_prev.add_argument("--pendant-zip", help="可选：用于动态预览的 24fps 挂件序列帧 ZIP")
    p_prev.add_argument("--story-video", help="优先以故事 MP4 首帧制作看板，全流程演示播放该视频")
    p_prev.add_argument("--flow-mp4-out", help="可选：一并导出全流程手机模拟高清演示 MP4（气泡→拆红包→转「開」→故事下拉）")
    p_prev.add_argument(
        "--flow-preset",
        choices=list(FLOW_PRESET_CHOICES),
        default="review",
        help="全流程视频文案预设：review(工作台预览/默认) | showcase(发圈宣发)",
    )
    p_prev.add_argument(
        "--flow-frame",
        choices=list(FLOW_FRAME_CHOICES),
        default="screen",
        help="全流程视频边框：screen(纯净全面屏/默认) | iphone(钛金属iPhone机模棚拍框)",
    )
    p_prev.add_argument("--no-touch", action="store_true", help="关闭全流程演示视频中的轻触/下拉手势提示")

    # 12b. preview-flow
    p_flow = sub.add_parser(
        "preview-flow",
        help="【全流程高清模拟演示视频】气泡弹出→拆红包→3D「開」旋转裂开→半折叠→下拉有声全屏故事",
    )
    p_flow.add_argument("--source-dir", help="可选：自动嗅探素材目录（如 build/ 或 dist/），缺省单文件参数自动补全")
    p_flow.add_argument("--cover", help="可选：主封面路径（传 --source-dir 时可省略）")
    p_flow.add_argument("--cover-video", help="可选：动态封面视频 MP4 路径")
    p_flow.add_argument("--cover-pendant", help="可选：静态封面挂件 PNG 路径")
    p_flow.add_argument("--pendant-zip", help="可选：24fps 动态挂件序列帧 ZIP 路径")
    p_flow.add_argument("--bubble-pendant", help="可选：聊天气泡挂件 PNG 路径")
    p_flow.add_argument("--story", help="可选：静态封面故事图路径")
    p_flow.add_argument("--story-video", help="可选：封面故事视频 MP4 路径（含音轨将在下拉全屏瞬间同步出声）")
    p_flow.add_argument("--out", required=True, help="输出全流程高清演示 .mp4 路径")
    p_flow.add_argument("--sender", help="可选：发红包人昵称")
    p_flow.add_argument("--greeting", help="可选：红包祝福语（默认：恭喜发财，大吉大利）")
    p_flow.add_argument("--short-name", help="可选：封面简称 (≤8字；不传则不显示品牌来源)")
    p_flow.add_argument("--amount", default="8.88", help="详情页展示金额（默认 8.88）")
    p_flow.add_argument("--chat-theme", choices=["light", "dark"], default="light", help="聊天背景模式：light | dark")
    p_flow.add_argument(
        "--bubble-crop-y-ratio",
        type=float,
        default=0.503,
        help="聊天气泡底图取自封面图的纵向裁切位置比例 0.0~1.0（默认 0.503，对应真机 y≈36.8%%~63.7%%）",
    )
    p_flow.add_argument(
        "--preset",
        choices=list(FLOW_PRESET_CHOICES),
        default="review",
        help="界面文案预设：review(工作台审核预览/默认) | showcase(对外展示宣发)",
    )
    p_flow.add_argument(
        "--frame",
        choices=list(FLOW_FRAME_CHOICES),
        default="screen",
        help="输出画面边框：screen(纯净全面屏/默认) | iphone(钛金属iPhone机模棚拍框，9:16)",
    )
    p_flow.add_argument("--no-touch", action="store_true", help="关闭轻微点击/下拉手势提示（默认开启）")
    p_flow.add_argument("--fps", type=int, default=30, help="输出帧率 (24~30，默认 30)")
    p_flow.add_argument("--height", type=int, default=1920, help="纵向分辨率（默认 1920，输出 888x1920 实机比例）")

    # 13. validate
    p_val = sub.add_parser("validate", help="按本地规则检查单个文件或素材目录")
    p_val.add_argument("target", help="待检测的文件路径或目录路径")
    p_val.add_argument(
        "--type",
        choices=[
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
        ],
    )
    p_val.add_argument("--short-name", help="可选：同时校验封面简称字数（≤8字）")
    p_val.add_argument("--story-desc", help="可选：同时校验封面故事描述字数（≤40字）与诱导/引流风险词")
    p_val.add_argument("--report-out", help="可选：输出 Markdown 体检报告路径")

    # 14. package
    p_pkg = sub.add_parser("package", help="先过全量硬体检，再打包纯上传 dist/（最多6类，默认动态优先去重，清单写到dist/外侧）")
    p_pkg.add_argument("--source-dir", required=True, help="已导出的合规素材目录（含预览与中间静态图）")
    p_pkg.add_argument("--out-dir", required=True, help="输出纯上传成品目录（如 dist/，仅放待上传文件）")
    p_pkg.add_argument("--account", required=True, help="封面简称（≤8字）")
    p_pkg.add_argument("--title", help="可选：作品名称（默认同封面简称）")
    p_pkg.add_argument("--story-desc", help="可选：封面故事描述（≤40字，一并校验并写入提审操作清单）")
    p_pkg.add_argument(
        "--prefer",
        choices=["dynamic", "static", "all"],
        default="dynamic",
        help="同槽位动静并存时策略：dynamic(默认，仅放动态版入 dist/ 防误传静态图) | static(仅放静态图) | all(全部保留)",
    )
    p_pkg.add_argument(
        "--story-mode",
        choices=["auto", "all", "video", "image"],
        default="auto",
        help="封面故事同时含视频与图片时策略：auto(跟随 --prefer) | all(视频+图片都保留) | video(只放视频) | image(只放图片)",
    )
    p_pkg.add_argument(
        "--proof",
        action="append",
        help="可选：额外打包进 06_证明材料 的文件（如 .psd 源文件 / .pdf / 授权图，可重复传入）",
    )
    p_pkg.add_argument(
        "--checklist-out",
        help="可选：提审操作清单.md 输出路径（默认生成在 out-dir 的父目录，不占用 dist/）",
    )
    for command in (p_val, p_pkg):
        command.add_argument("--hd", action="store_true", help="按高清交付规格复测，目录必须含高清主视频")
        command.add_argument("--require-asset", action="append", choices=DELIVERY_TYPES, help="蓝图要求的交付素材，可重复")
        command.add_argument("--exact-assets", action="store_true", help="按蓝图核对交付模块与格式")
        command.add_argument("--story-audio", choices=("required", "silent"), help="核对蓝图指定的故事音轨")
    p_pkg.add_argument("--require-cover-video", action="store_true", help="动态任务缺少主封面 MP4 时阻断打包")
    p_pkg.add_argument("--force", action="store_true", help="旧版兼容开关，不能跳过硬校验")

    for command in (compare, p_val, p_pkg):
        command.add_argument("--require-bubble-pair", action="store_true", help="校验上下两个气泡挂件均跨边")
        command.add_argument("--require-three-sides", action="store_true", help="核验封面挂件顶部和左右两侧均有实际破框")
    args = parser.parse_args(argv)

    if args.cmd in ("validate", "package"):
        if args.story_audio and (not args.exact_assets or "story_video" not in (args.require_asset or [])):
            parser.error("故事音轨检查须指定 --exact-assets --require-asset story_video")
        if args.cmd == "validate" and (args.require_asset or args.exact_assets):
            if not args.exact_assets or not Path(args.target).is_dir():
                parser.error("蓝图交付检查须对素材目录使用 --exact-assets")
    if args.cmd == "dialog":
        _print_json(dialog(args.stage, args.known, theme=args.theme, context=args.context,
                           styles=args.style_option, detailed=args.detailed))
    elif args.cmd == "bubble-check":
        check = validate_asset(args.pendant, "bubble_pendant", require_bubble_pair=args.pair)
        if not check["passed"]:
            raise ValueError("；".join(check["errors"]))
        _print_json(render_bubble_check(args.cover, args.pendant, args.out, args.short_name, args.pair, args.greeting))
    elif args.cmd == "continuity":
        _print_json(render_continuity(args.original, args.still, args.out, args.video))
    elif args.cmd == "compare":
        result = {"board": str(args.out)}
        if args.require_three_sides and not args.cover_pendant:
            parser.error("三面预览缺少封面挂件")
        if args.cover_pendant:
            for path, kind in [(args.cover_pendant, "cover_pendant"), (args.pendant_zip, "cover_pendant_seq")]:
                if path:
                    check = validate_asset(path, kind, require_three_sides=args.require_three_sides)
                    if not check["passed"]:
                        raise ValueError("；".join(check["errors"]))
        if args.require_bubble_pair and not args.bubble_pendant:
            parser.error("缺少上下独立气泡挂件")
        if args.bubble_pendant:
            bubble_check = validate_asset(args.bubble_pendant, "bubble_pendant",
                                          require_bubble_pair=args.require_bubble_pair)
            if not bubble_check["passed"]:
                raise ValueError("；".join(bubble_check["errors"]))
        if args.pendant_zip and not (args.video and args.cover_pendant):
            parser.error("动态挂件对照需要 --video 和 --cover-pendant")
        if args.video:
            if len(args.covers) != 1 or args.out.suffix.lower() != ".png":
                parser.error("动态对照需要一张首帧，--out 使用 PNG")
            check_cover_motion(args.video)
            result["preview"] = render_animated_open_preview_gif(
                out_gif_path=args.out.with_suffix(".gif"), cover_video_path=args.video,
                sender_name=args.short_name or "好友", greeting=args.greeting, max_frames=72,
                pendant_zip_path=args.pendant_zip, static_pendant_path=args.cover_pendant,
            )["path"]
        result["warnings"] = render_candidate_board(args.covers, args.out, args.short_name, args.bubble_pendant, args.cover_pendant, main_only=args.main_only, greeting=args.greeting)
        _print_json(result)
    elif args.cmd == "guides":
        _print_json({"generated_guides": generate_alignment_guides(Path(args.out_dir))})
    elif args.cmd == "prompts":
        prompts = build_gpt_layered_prompts(
            args.mascot,
            args.theme,
            args.colors,
            style=args.style,
            aesthetic=args.aesthetic,
            craft=args.craft,
            composition=args.composition,
            pendant_layout=args.pendant_layout,
            bubble_layout=args.bubble_layout,
            story_mode=args.story_mode,
            emotion=args.emotion,
            style_brief=args.style_brief,
            detail=args.detail, story_beat=args.story_beat,
            scene=args.scene, movement=args.movement, extension=args.extension,
            has_reference=args.has_reference,
        )
        prompts = _selected_prompts(prompts, args.pendant_layout, args.bubble_layout, args.story_mode)
        if args.save:
            save_p = Path(args.save)
            save_p.parent.mkdir(parents=True, exist_ok=True)
            save_p.write_text(_format_prompts_markdown(args.theme, args.style or "open", prompts), encoding="utf-8")
        _print_json(prompts)
    elif args.cmd == "blueprint":
        if args.list_options:
            _print_json(get_wizard_options_catalog())
            return 0
        if not args.mascot:
            parser.error("blueprint 需要提供 --mascot（或使用 --list-options 查看完整向导选项）")

        eff_work_dir = args.work_dir or "work"
        if args.top_only:
            if args.pendant_layout != "top_relay":
                args.pendant_layout = "top_center"
        elif args.pendant_layout in ("top_center", "top_relay"):
            args.pendant_layout = "three_sided_modular"
        bp = resolve_blueprint(
            mascot=args.mascot,
            theme=args.theme,
            emotion=args.emotion,
            style_brief=args.style_brief,
            detail=args.detail, story_beat=args.story_beat,
            scene=args.scene, movement=args.movement, extension=args.extension,
            short_name=args.short_name,
            greeting=args.greeting,
            story_desc=args.story_desc,
            entity_type=args.entity,
            aesthetic=args.aesthetic,
            craft=args.craft,
            motion_tier=args.motion_tier,
            audio_mode=args.audio_mode,
            audio_style=args.audio_style,
            custom_audio=args.custom_audio,
            composition=args.composition,
            pendant_layout=args.pendant_layout,
            bubble_layout=args.bubble_layout,
            story_mode=args.story_mode,
            pendant_motion=args.pendant_motion,
            cover_preset=args.cover_preset,
            living_motion=args.living_motion,
            living_lighting=args.living_lighting,
            color_palette=args.colors,
            reference_images=args.reference,
            work_dir=eff_work_dir,
        )
        eff = bp["effective"]
        prompts = build_gpt_layered_prompts(
            args.mascot,
            args.theme,
            bp["meta"]["color_palette"],
            style=bp["prompt_style"],
            aesthetic=eff["aesthetic"],
            craft=eff["craft"],
            composition=eff["composition"],
            pendant_layout=eff["pendant_layout"],
            bubble_layout=eff["bubble_layout"],
            story_mode=eff["story_mode"],
            emotion=args.emotion,
            style_brief=args.style_brief,
            detail=args.detail, story_beat=args.story_beat,
            scene=args.scene, movement=args.movement, extension=args.extension,
            has_reference=bool(bp["meta"]["reference_images"]),
        )

        prompts = _selected_prompts(prompts, eff["pendant_layout"], eff["bubble_layout"], eff["story_mode"],
                                    static=eff["motion_tier"] == "static_pure")
        if eff["cover_motion_engine"] == "living_cover":
            # Production layers must reproduce the approved frame without a duplicate subject.
            prompts = {k: v for k, v in prompts.items() if not k.startswith(("1_", "1b_"))}
            prompts["分层_背景与主体"] = (
                "按 A1 的原画布拆层。cover_bg.png 保留所有静止内容、遮挡关系、空间细节与光影，只补全运动区域背后，不留重影。"
                + ("subject_3d.png" if eff["craft"] == "render_3d" else "subject.png")
                + " 保持原位原比例，整幅透明 PNG，不裁紧。只有同步运动的部分可放同层。"
                "需要独立动作时另拆分件或用原生视频。对照 A1 验收首帧和整个周期。"
            )
        files: dict[str, str] = {}
        json_out = Path(args.json_out) if args.json_out else (Path(args.work_dir) / "blueprint.json" if args.work_dir else None)
        md_out = Path(args.md_out) if args.md_out else (Path(args.work_dir) / "design_blueprint.md" if args.work_dir else None)
        prompts_out = Path(args.prompts_out) if args.prompts_out else (Path(args.work_dir) / "prompts.md" if args.work_dir else None)

        if json_out is not None:
            json_out.parent.mkdir(parents=True, exist_ok=True)
            json_out.write_text(json.dumps(bp, ensure_ascii=False, indent=2), encoding="utf-8")
            files["blueprint_json"] = str(json_out)
        if md_out is not None:
            md_out.parent.mkdir(parents=True, exist_ok=True)
            md_out.write_text(render_blueprint_markdown(bp), encoding="utf-8")
            files["design_blueprint_md"] = str(md_out)
        if prompts_out is not None:
            prompts_out.parent.mkdir(parents=True, exist_ok=True)
            prompts_out.write_text(_format_prompts_markdown(args.theme, bp["prompt_style"], prompts), encoding="utf-8")
            files["prompts_md"] = str(prompts_out)
        if args.work_dir and bp.get("music_spec_template") is not None:
            spec_out = Path(args.work_dir) / "build" / "story_music_spec.json"
            if not spec_out.exists():
                spec_out.parent.mkdir(parents=True, exist_ok=True)
                spec_out.write_text(json.dumps(bp["music_spec_template"], ensure_ascii=False, indent=2), encoding="utf-8")
            files["music_spec_json"] = str(spec_out)

        _print_json(
            {
                "files": files,
                "blueprint": bp,
                "prompts": prompts,
                "auto_adjustments": bp["auto_adjustments"],
                "warnings": bp["warnings"],
                "compliance_warnings": bp["compliance_warnings"],
            }
        )
    elif args.cmd == "export-cover":
        _print_json(export_static_cover(args.input, args.output, centering=(0.5, args.center_y), fit_mode=args.fit_mode))
    elif args.cmd == "export-pendant":
        fn = export_cover_pendant if args.type == "cover" else export_bubble_pendant
        res = fn(args.input, args.output, feather_px=args.feather)
        _print_json(res)
        if res.get("passed") is False or res.get("geometry_error"):
            return 1
    elif args.cmd == "prep-pendant":
        res = prepare_pendant_from_raw(
            args.input,
            args.output,
            pendant_type=args.type,
            bg_mode=args.bg_mode,
            layout=args.layout,
            scale=args.scale,
            dx=args.dx,
            dy=args.dy,
            feather_top=args.feather_top,
            feather_side=args.feather_side,
            outer_margin=args.outer_margin,
            bottom_src_path=args.bottom,
            bubble_seam_feather=args.bubble_seam_feather,
            cover_path=args.cover,
        )
        _print_json(res)
        if res.get("passed") is False or res.get("geometry_error"):
            return 1
    elif args.cmd == "bubble-link-guide":
        _print_json(
            build_bubble_link_guide(
                args.cover,
                args.out_dir,
                prefix=args.prefix,
                bubble_crop_y_ratio=args.bubble_crop_y_ratio,
                greeting=args.greeting,
                short_name=args.short_name,
            )
        )
    elif args.cmd == "bubble-breakout":
        res = extract_bubble_breakout_pendant(
            args.fg,
            args.output,
            bg_mode=args.bg_mode,
            bubble_crop_y_ratio=args.bubble_crop_y_ratio,
            seam_feather_top=args.seam_feather_top,
            seam_feather_bottom=args.seam_feather_bottom,
            squeeze_power=args.squeeze_power,
            top_overlay=args.top_overlay,
            top_scale=args.top_scale,
            top_dx=args.top_dx,
            top_dy=args.top_dy,
            top_max_h=args.top_max_h,
            top_anchor_y=args.top_anchor_y,
            bottom_overlay=args.bottom_overlay,
            bottom_scale=args.bottom_scale,
            bottom_dx=args.bottom_dx,
            bottom_dy=args.bottom_dy,
            bottom_max_h=args.bottom_max_h,
            cover_path=args.cover,
            greeting=args.greeting,
            short_name=args.short_name,
        )
        _print_json(res)
        if res.get("passed") is False:
            return 1
    elif args.cmd == "assemble-pendant":
        res = assemble_modular_pendant(
            out_path=args.out,
            top_path=args.top,
            corner_path=args.corner,
            corner_right_path=args.corner_right,
            side_paths=args.side,
            side_strip_path=args.side_strip,
            bottom_path=args.bottom,
            bg_mode=args.bg_mode,
            top_width=args.top_width,
            top_seat_y=args.top_seat_y,
            corner_size=args.corner_size,
            side_width=args.side_width,
            side_start_y=args.side_start_y,
            side_end_y=args.side_end_y,
            side_overlap_ratio=args.side_overlap,
            side_taper_bottom=not args.no_taper,
            outer_margin=args.outer_margin,
            bubble_out=args.bubble_out,
            bubble_src=args.bubble_src,
            bubble_layout=args.bubble_layout,
            bubble_bottom_src=args.bubble_bottom,
        )
        _print_json(res)
        if not res.get("passed", False):
            return 1
    elif args.cmd == "diagnose-pendant":
        res = diagnose_pendant_violations(
            args.input,
            pendant_type=args.type,
            diag_out=args.diag_out,
            alpha_threshold=args.alpha_threshold,
        )
        _print_json(res)
        return 0 if res["passed"] else 1
    elif args.cmd == "split-shaped":
        res = split_layered_shaped_master(
            args.bg,
            args.fg,
            args.out_dir,
            prefix=args.prefix,
            fg_scale=args.scale,
            fg_offset=(args.dx, args.dy),
            fit_mode=args.fit_mode,
            bg_mode=args.bg_mode,
            layout=args.layout,
            protrude_ratio=args.protrude_ratio,
            seam_feather_px=args.seam_feather,
            corner_path=args.corner,
            corner_right_path=args.corner_right,
            side_paths=args.side,
            corner_size=args.corner_size,
            side_width=args.side_width,
            bubble_src=args.bubble_src,
            bubble_out=args.bubble_out,
            bubble_layout=args.bubble_layout,
            bubble_bottom_src=args.bubble_bottom,
            save_master_fg=args.save_master_fg,
        )
        _print_json(res)
        return 0 if res.get("passed", True) else 1
    elif args.cmd == "export-story":
        _print_json(export_story_image(args.input, args.output, fit_mode=args.fit_mode))
    elif args.cmd == "animate-pendant":
        _print_json(
            generate_animated_pendant_zip(
                args.input,
                args.output,
                frames=args.frames,
                motion=args.motion,
                amplitude_px=args.amp,
                swing_deg=args.swing_deg,
                static_out_path=args.static_out,
            )
        )
    elif args.cmd == "pack-sequence":
        _print_json(
            pack_external_sequence_frames(
                args.input_dir,
                args.output_zip,
                target_type=args.target,
                fix_rive_1px=args.fix_rive_1px,
            )
        )
    elif args.cmd == "transcode-video":
        keep_audio = False if args.mute else (True if args.keep_audio else None)
        _print_json(
            transcode_video_for_wechat(
                args.input,
                args.output,
                mode=args.mode,
                duration_sec=args.duration,
                keep_audio=keep_audio,
                fit_mode=args.fit_mode,
                fps=args.fps,
                loop_mode=args.loop_mode,
                hd=args.hd,
            )
        )
    elif args.cmd == "quick-video":
        _print_json(
            render_quick_loop_video_from_static(
                args.input,
                args.output,
                duration_sec=args.duration,
                fps=args.fps,
                preset=args.preset,
                protect_top_text=not args.no_protect_top_text,
                mode=args.mode,
                hd=args.hd,
            )
        )
    elif args.cmd == "sync-motion":
        _print_json(
            generate_synced_cover_and_pendant(
                cover_path=args.cover,
                pendant_path=args.pendant,
                out_cover_video=args.cover_video_out,
                out_pendant_zip=args.pendant_zip_out,
                cover_preset=args.cover_preset,
                pendant_motion=args.pendant_motion,
                duration_sec=args.duration,
                amplitude_px=args.amp,
                swing_deg=args.swing_deg,
                protect_top_text=not args.no_protect_top_text,
                hd=args.hd,
            )
        )
    elif args.cmd == "living-cover":
        _print_json(
            render_living_subject_video(
                bg_path=args.bg,
                subject_path=args.subject,
                out_mp4_path=args.out,
                bg_mode=args.bg_mode,
                motion=args.motion,
                lighting=args.lighting,
                parallax=not args.no_parallax,
                duration_sec=args.duration,
                fps=args.fps,
                subject_scale=args.scale, aligned=args.aligned,
                center_y=args.center_y,
                with_ribbons=not args.no_ribbons,
                with_stardust=not args.no_stardust,
                static_out_path=args.static_out,
                hd=args.hd,
            )
        )
    elif args.cmd == "story-audio":
        if args.dump_spec_schema:
            _print_json(get_music_spec_schema())
            return 0
        if not args.output:
            raise ValueError("story-audio 需要提供输出路径 output（或使用 --dump-spec-schema 查看配乐规格）。")
        parsed_cues = parse_cues_spec(args.cues) if args.cues else None
        _print_json(
            generate_story_audio(
                input_video=args.input,
                output_path=args.output,
                style=None if args.style == "auto" else args.style,
                duration_sec=args.duration,
                bpm=args.bpm,
                fps=args.fps,
                beats_every_frames=args.beats_every_frames,
                beat_start=args.beat_start,
                beat_end=args.beat_end,
                pop_at=args.pop_at,
                audio_bitrate_kbps=args.bitrate,
                audio_preview_out=args.audio_out,
                spec=args.spec,
                theme=args.theme,
                emotion=args.emotion,
                style_brief=args.style_brief,
                movement=args.movement,
                seed=args.seed,
                cues=parsed_cues,
                auto_cues=args.auto_cues,
                normalize_loudness=not args.no_loudnorm,
            )
        )
    elif args.cmd == "mux-audio":
        _print_json(
            mux_audio_to_story_video(
                video_path=args.video,
                audio_path=args.audio,
                out_mp4_path=args.out,
                audio_bitrate_kbps=args.bitrate,
                audio_preview_out=args.audio_out,
                normalize_loudness=not args.no_loudnorm,
            )
        )
    elif args.cmd == "preview":
        res = generate_suite_preview_board(
            cover_path=args.cover,
            out_board_path=args.out,
            cover_pendant_path=args.cover_pendant,
            bubble_pendant_path=args.bubble_pendant,
            story_path=args.story,
            story_video_path=args.story_video,
            sender_name=args.sender,
            greeting=args.greeting,
            short_name=args.short_name,
            chat_theme=args.chat_theme,
            bubble_crop_y_ratio=args.bubble_crop_y_ratio,
        )
        if args.gif_out:
            res["animated_gif"] = render_animated_open_preview_gif(
                out_gif_path=args.gif_out,
                cover_path=args.cover,
                cover_video_path=args.cover_video,
                pendant_zip_path=args.pendant_zip,
                static_pendant_path=args.cover_pendant,
                sender_name=args.sender,
                greeting=args.greeting,
            )
        if args.mp4_out:
            res["animated_mp4"] = render_animated_open_preview_mp4(
                out_mp4_path=args.mp4_out,
                cover_path=args.cover,
                cover_video_path=args.cover_video,
                pendant_zip_path=args.pendant_zip,
                static_pendant_path=args.cover_pendant,
                sender_name=args.sender,
                greeting=args.greeting,
                loops=args.mp4_loops,
                height=args.mp4_height,
            )
        if args.flow_mp4_out:
            res["flow_mp4"] = render_full_flow_preview_mp4(
                out_mp4_path=args.flow_mp4_out,
                cover_path=args.cover,
                cover_video_path=args.cover_video,
                cover_pendant_path=args.cover_pendant,
                pendant_zip_path=args.pendant_zip,
                bubble_pendant_path=args.bubble_pendant,
                story_path=args.story,
                story_video_path=args.story_video,
                sender_name=args.sender,
                greeting=args.greeting,
                short_name=args.short_name,
                chat_theme="dark" if args.chat_theme == "dark" else "light",
                preset=args.flow_preset,
                frame=args.flow_frame,
                show_touch=not args.no_touch,
                height=args.mp4_height,
                bubble_crop_y_ratio=args.bubble_crop_y_ratio,
            )
        _print_json(res)
    elif args.cmd == "preview-flow":
        _print_json(
            render_full_flow_preview_mp4(
                out_mp4_path=args.out,
                cover_path=args.cover,
                cover_video_path=args.cover_video,
                cover_pendant_path=args.cover_pendant,
                pendant_zip_path=args.pendant_zip,
                bubble_pendant_path=args.bubble_pendant,
                story_path=args.story,
                story_video_path=args.story_video,
                source_dir=args.source_dir,
                sender_name=args.sender,
                greeting=args.greeting,
                short_name=args.short_name,
                amount=args.amount,
                chat_theme=args.chat_theme,
                preset=args.preset,
                frame=args.frame,
                show_touch=not args.no_touch,
                fps=args.fps,
                height=args.height,
                bubble_crop_y_ratio=args.bubble_crop_y_ratio,
            )
        )
    elif args.cmd == "validate":
        target = Path(args.target)
        if target.is_dir():
            res = validate_directory(target, require_hd=args.hd, short_name=args.short_name, story_desc=args.story_desc,
                                     require_three_sides=args.require_three_sides,
                                     require_bubble_pair=args.require_bubble_pair,
                                     exact_assets=(args.require_asset or []) if args.exact_assets else None,
                                     story_audio=args.story_audio)
            if args.report_out:
                rp = Path(args.report_out)
                rp.parent.mkdir(parents=True, exist_ok=True)
                rp.write_text(render_validation_markdown(res), encoding="utf-8")
            _print_json(res)
            return 0 if res["all_passed"] else 1
        if not args.type:
            sys.exit("检测单个文件时请附加 --type 指定素材类型（例如 --type cover_pendant）")
        res = validate_asset(target, args.type, require_hd=args.hd, require_three_sides=args.require_three_sides,
                             require_bubble_pair=args.require_bubble_pair)
        _print_json(res)
        return 0 if res["passed"] else 1
    elif args.cmd == "package":
        _print_json(
            package_submission_kit(
                source_dir=args.source_dir,
                out_dir=args.out_dir,
                account_name=args.account,
                work_title=args.title,
                force=args.force, require_hd=args.hd,
                require_cover_video=args.require_cover_video,
                required_assets=args.require_asset, require_three_sides=args.require_three_sides,
                require_bubble_pair=args.require_bubble_pair,
                exact_assets=args.exact_assets, story_audio=args.story_audio,
                story_desc=args.story_desc,
                prefer=args.prefer,
                story_mode=args.story_mode,
                proof_files=args.proof,
                checklist_out=args.checklist_out,
            )
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
