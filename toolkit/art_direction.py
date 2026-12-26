"""Design intent for a single commission. No theme lookup or preset selection."""
from __future__ import annotations

import re


def cover_extension(text: str) -> str:
    """Discard mixed legacy instructions before writing the cover brief."""
    return re.split(r"(?:聊天)?气泡|封面故事|故事延续", text, maxsplit=1)[0].strip(" 。；，、")


def bubble_prompt(layout: str | None, colors: str | None) -> str:
    """Only color swatches cross the boundary. No subject or mixed scene text."""
    if layout == "none":
        return "本次不制作气泡挂件。"
    palette = list(dict.fromkeys(re.findall(r"#[0-9a-fA-F]{6}(?![0-9a-fA-F])", colors or "")))
    media = "。可用色值 " + " ".join(palette) if palette else ""
    parts = ("分别制作顶部 bubble_raw.png 和底部 bubble_bottom.png，各自独立完整，禁止将同一物体拆成上下两半。"
             if layout in ("wrap_pair", "through", "breakout_dual") else "制作顶部 bubble_raw.png。")
    return (f"{parts}只沿用本次作品的配色与材质{media}。以至少两倍交付尺寸制作独立装饰，轮廓完整，缩小可辨，"
            "贴边处有足够宽的实体，靠右放置后轮廓与气泡底色清晰分开，不靠细线或阴影连接。透明背景，四周有余量。移到空白背景仍能独立成立。不要画主角或身体局部，不补全底图，"
            "不依赖下方物体的位置、动作或接缝，不画界面与文字。")


def _phrase(text: str | None) -> str:
    return (text or "").strip().rstrip("。").rstrip()


def _join(*parts: str | None) -> str:
    return "。".join(filter(None, map(_phrase, parts)))


def story_prompt(style: str, colors: str | None, beat: str) -> str:
    # A1 describes an earlier instant. Its poses, counts and lighting can contradict this frame.
    moment = _phrase(beat) or "另构一个时刻，展开后增加与主图有关的新发现"
    return _join(
        "3:5 竖幅（至少 2304×3840），沿用定稿 A1 的主体造型和材质", style, colors, moment,
        "折叠时主体独立成立，首屏焦点放在画高 32%–48%，把展开后的新发现留在首屏以外",
        "不得含截屏、鼠标手、播放按钮、指引箭头、二维码。",
    ) + "。"


def compose_prompts(subject: str, theme: str, colors: str | None, *,
                    style_brief: str, emotion: str, scene: str, movement: str,
                    extension: str, has_reference: bool, bubble_layout: str | None = None,
                    detail: str = "", story_beat: str = "") -> dict[str, str]:
    identity = _join(theme, subject, style_brief, emotion, colors)
    if has_reference:
        identity += "。只沿用用户指定的参考图特征，其余按本次构思处理"
    space = _phrase(scene) or "从主体与环境的关系组织空间，明确视线落点、远近与主次"
    action = _phrase(movement) or "根据表达意图设计变化的起点、关键时刻和回环，区分运动与静止的部分"
    motif = cover_extension(extension) or "延续主视觉中的形状、方向或叙事关系，保持材质与光源一致"
    focus = f"缩小后仍须看清{_phrase(detail)}。" if _phrase(detail) else ""
    art = (f"3:4 竖版满幅原画（至少 2880×3840）。{identity}。{space}。{focus}"
           "让缩小后的轮廓、光影与空间关系仍然传达情绪。"
           "上部自然延续场景，保持局部明暗平稳，"
           "关键细节放在中部至中下部，避开两侧和底缘，四边自然延伸。"
           "不绘制界面、按钮、边框或水印。")
    return {
        "A1_主封面完整效果图": art,
        "1_主图制作": "沿用已验收的 A1，保留构图、空间和材质，不重新排版。",
        "2_封面挂件": _join(style_brief, colors, motif, "与 A1 的主视觉衔接，按实际可编辑区域生成至少两倍目标尺寸的完整独立透明元件，各处主体跨边压实，动态全程保持接触") + "。",
        "3_气泡挂件": bubble_prompt(bubble_layout, colors),
        "4_封面故事": story_prompt(style_brief, colors, story_beat),
        "5_动态设计": f"{identity}。{action}。{focus}保持关键姿态和空间层次，首尾自然衔接。",
        "6_按蓝图制作与验收": "先独立查看主图的焦点与情绪，再核对约定模块。动态另看视频首帧、关键动作与回环。",
    }
