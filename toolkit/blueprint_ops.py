"""
Interactive Creation Blueprint Engine & Anti-Tear Compatibility Matrix.

Provides the orthogonal 2-axis visual taxonomy (Aesthetic Temperament x Visual Craft),
plus motion/audio/layout choices, cross-agent wizard catalog export, deterministic
anti-tear & compliance guardrails, and runnable CLI pipeline synthesis.
"""

from __future__ import annotations

import shlex

from typing import Any, Optional

from . import __version__
from .art_direction import cover_extension

from .audio_ops import AUDIO_STYLE_CHOICES, build_commission_spec_template, infer_audio_style_from_text
from .motion_ops import (
    LIVING_LIGHTING_CHOICES,
    LIVING_MOTION_CHOICES,
    PENDANT_MOTION_CHOICES,
    QUICK_VIDEO_PRESET_CHOICES,
)
from .specs import BRAND_NAME_MAX_CHARS, STORY_DESC_MAX_CHARS
from .validator import check_compliance_text

# ============================================================================
# 1. Core Orthogonal Taxonomy & Wizard Option Choices
# ============================================================================

AESTHETIC_CHOICES: tuple[str, ...] = (
    "guofeng",
    "minimal_elegant",
    "cyber_edm",
    "cute_healing",
    "luxury_dark_gold",
    "playful_creative",
    "reference_lock",
)

CRAFT_CHOICES: tuple[str, ...] = (
    "illustration_2d",
    "render_3d",
    "physical_craft",
    "pixel_typography",
    "photography",
    "reference_lock",
)

MOTION_TIER_CHOICES: tuple[str, ...] = (
    "full_dynamic",
    "light_dynamic",
    "static_pure",
    "living_3d",
)

AUDIO_MODE_CHOICES: tuple[str, ...] = (
    "auto_synth",
    "custom_audio",
    "silent",
)

COVER_COMPOSITION_CHOICES: tuple[str, ...] = (
    "open",
    "hero",
    "golden_window",
    "open_button_interact",
    "minimal_zen",
    "calligraphy_hero",
)

PENDANT_LAYOUT_CHOICES: tuple[str, ...] = (
    "top_relay",
    "three_sided_modular",
    "full_wrap_relay",
    "top_center",
    "wings_wrap",
    "firework_burst",
    "none",
)

BUBBLE_LAYOUT_CHOICES: tuple[str, ...] = (
    "breakout_dual",
    "link_guide",
    "top_badge",
    "through",
    "wrap_pair",
    "none",
)

STORY_MODE_CHOICES: tuple[str, ...] = (
    "dual_scene_video",
    "dual_scene_image",
    "brand_story_video",
    "gallery_images",
    "none",
)

ENTITY_TYPE_CHOICES: tuple[str, ...] = (
    "individual_business",
    "personal",
    "enterprise",
)

# ============================================================================
# 2. Rich Metadata Catalogs (Bilingual Prompt Keywords + UI Labels)
# ============================================================================

AESTHETIC_CATALOG: dict[str, dict[str, str]] = {
    "guofeng": {
        "label": "东方国风",
        "summary": "传统东方美学、新中式、宋韵、祥云瑞兽与传统节庆韵味",
        "default_colors": "朱砂红、古法鎏金、远山黛青与宣纸暖白",
        "prompt_zh": "东方国风韵味、宋韵雅致构图与传统瑞意纹样（祥云/花枝/灯笼点缀），顶区沉静稳重衬托白字",
        "prompt_en": "oriental Chinese aesthetics, Song-dynasty elegance, auspicious cloud and lantern motifs, calm upper gradient",
    },
    "minimal_elegant": {
        "label": "极简素雅",
        "summary": "大面积留白、低饱和宣纸或纯色肌理、克制耐看（商务/高定/长辈首选）",
        "default_colors": "正朱砂红、温润米白宣纸肌理与极微哑光金",
        "prompt_zh": "极简素雅高定气质，大面积克制留白与高级纸墨肌理，构图干净克制不堆砌",
        "prompt_en": "minimalist contemporary aesthetic, generous negative space, restrained luxury, fine paper grain texture",
    },
    "cyber_edm": {
        "label": "潮流电音 / 赛博狂欢",
        "summary": "霓虹撞色、高能派对、街头潮酷、烟花电音冲撞感",
        "default_colors": "深午夜电光紫蓝、激光青、赛博洋红与炽热金光",
        "prompt_zh": "潮流电音派对与赛博霓虹狂欢氛围，强烈冷暖霓虹轮廓光、能量光环与高反差舞台纵深",
        "prompt_en": "cyberpunk EDM rave party atmosphere, high-contrast neon cyan and magenta rim lighting, deep indigo stage",
    },
    "cute_healing": {
        "label": "萌趣治愈",
        "summary": "软萌亲和、童话绘本、温暖日常、萌宠与 Q 萌 IP",
        "default_colors": "暖阳奶油杏、珊瑚橘红、柔粉与蜂蜜暖金",
        "prompt_zh": "软萌治愈系温暖氛围，圆润可爱的角色神态、柔和暖光与治愈细节",
        "prompt_en": "cozy heartwarming healing vibe, adorable rounded proportions, soft warm sunlight and gentle palette",
    },
    "luxury_dark_gold": {
        "label": "奢华暗金 / 史诗光影",
        "summary": "黑金或深空高对比、金属雕塑质感、宏大仪式感与破框视觉冲击",
        "default_colors": "黑曜石纯黑、24K 液态鎏金、香槟金与冰蓝微光",
        "prompt_zh": "暗黑鎏金史诗级高对比光影，深邃暗调打底衬托锐利金属雕塑高光与神圣体积光",
        "prompt_en": "obsidian dark gold epic contrast, liquid 24K gold specular highlights, dramatic volumetric god rays",
    },
    "playful_creative": {
        "label": "趣味脑洞 / 创意互动",
        "summary": "幽默搞怪、包装袋/扭蛋机拟态、复古波普与社交整活爆款",
        "default_colors": "高饱和复古糖果红、奶油白、明快暖黄与撞色点缀",
        "prompt_zh": "趣味脑洞创意互动玩法（虚拟包装/展示窗/借位机关构思），色彩明快有网感与高停滑率",
        "prompt_en": "playful creative concept art, whimsical interactive showcase framing, vibrant eye-catching colors",
    },
    "reference_lock": {
        "label": "按参考图锁风",
        "summary": "忠实继承用户提供的参考图/IP 角色画风、配色与核心造型特征",
        "default_colors": "严格沿用参考图主色调并强化顶部净空对比",
        "prompt_zh": "严格锁定参考图原有的视觉风格、色彩体系、笔触材质与主角五官服饰特征",
        "prompt_en": "strictly preserve reference image art style, character identity, proportions and color palette",
    },
}

CRAFT_CATALOG: dict[str, dict[str, str]] = {
    "illustration_2d": {
        "label": "2D 精致插画 / 手绘国画",
        "summary": "工笔、水彩、厚涂、扁平矢量或手绘绘本画风",
        "prompt_zh": "高精度 2D 艺术插画/手绘笔触，线条清晰流畅、色彩通透有层次",
        "prompt_en": "refined 2D editorial illustration, crisp linework, layered hand-painted shading, clean flat-free depth",
    },
    "render_3d": {
        "label": "3D 立体渲染",
        "summary": "C4D / Octane 光追、盲盒搪胶、植绒毛绒、玉雕或液态金属质感",
        "prompt_zh": "Octane / C4D 离线光线追踪级 3D 立体渲染，45° 柔光箱三点布光、清晰轮廓光与真实材质反射（非廉价低模）",
        "prompt_en": "Octane Redshift 3D studio render, 45-degree softbox key light, crisp rim light, subsurface scattering and chamfered bevels",
    },
    "physical_craft": {
        "label": "实体手工工艺",
        "summary": "立体剪纸光影盒、刺绣织锦、黏土/羊毛毡微缩质感或包装材质",
        "prompt_zh": "逼真实体手工微缩工艺质感（立体剪纸叠层/织锦刺绣/软陶羊毛毡/特种纸压纹），有真实物理阴影厚度",
        "prompt_en": "tactile handcrafted miniature craft texture, layered shadow-box paper-cut, felt or embroidery micro-fibers, real depth shadows",
    },
    "pixel_typography": {
        "label": "像素复古 / 现代平面排版",
        "summary": "16-bit 精致像素艺术、当代纯书法艺术字或包豪斯几何图形",
        "prompt_zh": "精良 16-bit 像素点阵或现代主义平面构成，边界锐利不糊边、几何秩序感强",
        "prompt_en": "crisp 16-bit pixel art or bold modern graphic composition, razor-sharp edges, rhythmic geometric layout",
    },
    "photography": {
        "label": "实拍写真 / 艺术摄影",
        "summary": "棚拍艺术静物、风景光影、真实萌宠或个人授权人像精修",
        "prompt_zh": "电影感专业棚拍艺术摄影风格，柔美大光圈景深虚化、真实自然肤质/毛发纹理与通透光影",
        "prompt_en": "cinematic studio art photography, shallow depth of field bokeh, natural skin/fur detail, clean editorial color grading",
    },
    "reference_lock": {
        "label": "沿用参考图原工艺",
        "summary": "直接维持参考图的渲染媒介与笔触质感",
        "prompt_zh": "忠实延续参考图本身的画面工艺与渲染媒介质感",
        "prompt_en": "keep the exact rendering medium and surface craftsmanship of the reference image",
    },
}

MOTION_TIER_CATALOG: dict[str, dict[str, str]] = {
    "full_dynamic": {
        "label": "主体动态",
        "summary": "动态主封面 MP4 + 24fps 动态破框挂件 ZIP + 有声故事视频（最高吸睛度）",
    },
    "light_dynamic": {
        "label": "轻动态优雅",
        "summary": "克制流光扫光/呼吸微动，不喧宾夺主、耐看高级",
    },
    "static_pure": {
        "label": "纯粹静态素雅",
        "summary": "零视频依赖、无需 ffmpeg，极致清晰稳重且全平台丝滑加载",
    },
    "living_3d": {
        "label": "3D 整机弹性活起来",
        "summary": "双层分离 + 纯蓝/绿幕光学去背 + 3D 实时轮廓光与 2.5D 视差（适合 3D 主体）",
    },
}

AUDIO_MODE_CATALOG: dict[str, dict[str, str]] = {
    "auto_synth": {
        "label": "按本次设计自主编配专属配乐 + 卡点音效",
        "summary": "仅在封面故事视频中发声（主封面拆红包强制静音），依 references/audio-spec.md 按本次主题与故事画面编写 story_music_spec.json 合成，44.1kHz AAC-LC -14 LUFS",
    },
    "custom_audio": {
        "label": "自带无版权外部配乐混流",
        "summary": "提供 .wav/.mp3/.m4a（需确认版权覆及提审后 >=6 个月），自动标准化至 -14 LUFS 混入故事视频",
    },
    "silent": {
        "label": "全套静音",
        "summary": "主封面与封面故事均不加音轨，安静素雅且零音频版权顾虑",
    },
}

COMPOSITION_CATALOG: dict[str, dict[str, str]] = {
    "open": {"label": "自由构图", "summary": "依本次场景组织画面"},
    "hero": {
        "label": "主角近景",
        "summary": "先验收静帧的情绪表达、动势与层次，再看聊天气泡",
    },
    "golden_window": {
        "label": "右窗联动（仅指定时）",
        "summary": "保留主图动势，仅让自然延伸的细节进入右侧透窗",
    },
    "open_button_interact": {
        "label": "借位「開」按钮机关构图",
        "summary": "底部 98.4% 圆心预留浅金环槽/封口贴/扭蛋旋钮造型，让原生「開」字按钮严丝合缝变身互动机关",
    },
    "minimal_zen": {
        "label": "极简留白意境构图",
        "summary": "大面积呼吸留白与净面肌理，聚焦一处点睛主体，凸显沉稳与高级质感",
    },
    "calligraphy_hero": {
        "label": "手写艺术字 + 主体组合",
        "summary": "主图融入保风格手写/烫金艺术字（严格避开顶部 y=250..465 与底弧），传递强情绪祝愿",
    },
}

PENDANT_LAYOUT_CATALOG: dict[str, dict[str, str]] = {
    "top_relay": {
        "label": "顶部跨界连体（split-shaped top_relay）",
        "summary": "同一主体上部冲出 y=114 挂件区、下部无缝羽化接力进主封面，避免重复双主角",
    },
    "three_sided_modular": {
        "label": "三面模块化 1:1 全包框（assemble-pendant）",
        "summary": "顶冠 + 实心 L 形包角（死包两硬方角）+ 独立侧边单元收在 96px 合法通道，零压扁变形",
    },
    "full_wrap_relay": {
        "label": "顶 + 左右三面连体包裹（split-shaped full_wrap）",
        "summary": "祥云/羽翼/花蔓同时跨过顶部与左右侧接力主封面，在红盖 y=1202 上方优雅收束",
    },
    "top_center": {
        "label": "顶部挂件（prep-pendant top_center）",
        "summary": "独立元素跨过卡片顶边中段，向上探出 y=114 达 40–90px",
    },
    "wings_wrap": {
        "label": "对称双翼包角（prep-pendant wings_wrap）",
        "summary": "对称大翅膀从两顶角完整包覆卡片硬方角并向外展开，支持扇动",
    },
    "firework_burst": {
        "label": "暗夜纯程序化真烟花（firework_burst）",
        "summary": "无需 AI 画静态顶花，直跑内置引擎生成顶宽+左右瀑布 24fps 真拉丝烟花与静态回退图",
    },
    "none": {
        "label": "纯净封面不做挂件",
        "summary": "保留普通封面的干净完整轮廓，宁缺毋滥，零破框裁切风险",
    },
}

BUBBLE_LAYOUT_CATALOG: dict[str, dict[str, str]] = {
    "breakout_dual": {
        "label": "同源直裁延续双破框（bubble-breakout）",
        "summary": "从主前景按 2x 实机坐标提取顶/底延续元素，可叠加迷你顶标与底部主题有机浪潮",
    },
    "link_guide": {
        "label": "导图生长联动（bubble-link-guide + bubble_linked）",
        "summary": "先反推 480x384 对齐底版，再顺着气泡右侧透出窗向上下生长一体装饰",
    },
    "top_badge": {
        "label": "顶部气泡挂件（bubble_top）",
        "summary": "独立装饰跨顶边，不能依赖底图补全",
    },
    "through": {
        "label": "单图上下贯通破框（bubble_through）",
        "summary": "1:1/4:5 立式完整主体纵贯上下可编辑区，中段自动清空",
    },
    "wrap_pair": {
        "label": "上下双配件成对破框（bubble_wrap）",
        "summary": "上下两件各自完整，移除底图后仍然成立",
    },
    "none": {
        "label": "不做气泡挂件",
        "summary": "聊天气泡保持微信原生纯净样式",
    },
}

STORY_MODE_CATALOG: dict[str, dict[str, str]] = {
    "dual_scene_video": {
        "label": "主图同场景双幕延展视频（推荐）",
        "summary": "基于主图 A1 锚点串行生成 3:5 无黑框双幕故事（0–19.7% 下拉彩蛋），动效化并支持有声",
    },
    "dual_scene_image": {
        "label": "主图同场景双幕延展静图",
        "summary": "3:5 双幕五段式无黑框高清静图（≤300KB），适合纯静态或轻量方案",
    },
    "brand_story_video": {
        "label": "IP / 品牌独立叙事视频",
        "summary": "围绕角色或品牌策划独立故事微片（≤15s、≤10MB，严格规避诱导操作元素）",
    },
    "gallery_images": {
        "label": "多图叙事画廊（2~5 张静图）",
        "summary": "最多 5 张 750x1250 故事图轮播呈现多场景，每张均严格避开诱导按钮/截屏",
    },
    "none": {
        "label": "不做封面故事",
        "summary": "仅交付红包封面与挂件，下拉详情保持简洁",
    },
}

ENTITY_TYPE_CATALOG: dict[str, dict[str, str]] = {
    "individual_business": {
        "label": "个体户",
        "summary": "名称请与所用公众号或视频号的平台名称保持一致。",
    },
    "personal": {
        "label": "个人创作者主体",
        "summary": "需公众号/视频号有效粉 >=100 或绑定表情下载 >=200；故事跳转受限，严禁画假按钮/二维码",
    },
    "enterprise": {
        "label": "企业 / 组织认证主体",
        "summary": "需完成微信认证；故事支持原生跳转小程序/公众号/视频号/表情，商标与 IP 需附有效授权",
    },
}

# ============================================================================
# 3. Anti-Tear Motion Matrix & Deterministic Inference Helpers
# ============================================================================

_ANTI_TEAR_MOTION_MATRIX: dict[str, tuple[str, ...]] = {
    "top_relay": ("plain_wave", "ribbon_wave", "halo_breath", "sparkle_breathe", "firework_burst", "gold_explosion"),
    "full_wrap_relay": ("halo_breath", "sparkle_breathe", "firework_burst", "gold_explosion"),
    "firework_burst": ("firework_burst",),
    "wings_wrap": ("wing_flap", "halo_breath", "sparkle_breathe", "gold_explosion"),
    "three_sided_modular": ("plain_wave", "ribbon_wave", "halo_breath", "sparkle_breathe", "gold_explosion", "float_sparkle"),
    "top_center": (
        "bounce_peek",
        "float_sparkle",
        "elastic_swing",
        "float",
        "swing",
        "pulse",
        "halo_breath",
        "gold_explosion",
    ),
    "none": (),
}

_PENDANT_MOTION_REASON: dict[str, str] = {
    "top_relay": "顶部跨界连体必须禁用刚体整体位移（float/swing/bounce_peek/pulse 会撕裂 y=114/y=342 接缝），仅允许底边锚定或光效模式。",
    "full_wrap_relay": "顶+左右三面连体包裹接缝覆盖三面边界，严禁任何刚体位移或侧边摆动，仅允许轮廓光/粒子爆发类无位移动效。",
    "firework_burst": "暗夜烟花挂件采用程序化连续拉丝烟花引擎，锁定 firework_burst。",
    "wings_wrap": "对称双翼包角推荐非刚体真实扇翅（wing_flap）或无位移流光/金箔模式。",
    "three_sided_modular": "三面模块化挂件需锚定 L 形硬方角，优先柔波/流光/粒子爆发等非撕裂模式。",
    "top_center": "独立跨坐挂件无左右长接力边，全系列经典与爆发模式均安全。",
    "none": "未启用封面挂件，无需生成挂件动效。",
}


def get_allowed_pendant_motions(pendant_layout: str) -> tuple[str, ...]:
    """Return anti-tear safe pendant motion modes for a given pendant layout."""
    if pendant_layout not in _ANTI_TEAR_MOTION_MATRIX:
        raise ValueError(f"未知挂件布局: {pendant_layout}，可选: {', '.join(PENDANT_LAYOUT_CHOICES)}")
    return _ANTI_TEAR_MOTION_MATRIX[pendant_layout]


def infer_prompt_style(
    aesthetic: str,
    craft: str,
    composition: str = "open",
    pendant_layout: str = "three_sided_modular",
) -> str:
    """Map orthogonal (aesthetic x craft) + structural choices to the best prompts preset."""
    if aesthetic not in AESTHETIC_CHOICES:
        raise ValueError(f"未知审美气质: {aesthetic}")
    if craft not in CRAFT_CHOICES:
        raise ValueError(f"未知画面工艺: {craft}")

    if aesthetic == "guofeng":
        return "dreamy_3d" if craft == "render_3d" else "guofeng"
    if aesthetic == "minimal_elegant":
        return "minimal_elegant"
    if aesthetic == "cyber_edm":
        return "cyber_edm"
    if aesthetic == "cute_healing":
        return "studio_3d" if craft == "render_3d" else "cute_healing"
    if aesthetic == "luxury_dark_gold":
        if pendant_layout == "wings_wrap":
            return "angel_wings"
        if pendant_layout == "firework_burst":
            return "night_firework"
        return "obsidian_gold"
    if aesthetic == "playful_creative":
        if craft == "physical_craft":
            return "packaging"
        if composition == "open_button_interact" or pendant_layout == "top_center":
            return "peek_interact"
        if craft == "render_3d":
            return "studio_3d"
        return "standard"
    # reference_lock
    return "studio_3d" if craft == "render_3d" else "standard"


def infer_default_audio_style(aesthetic: str, craft: str) -> str:
    """Legacy preset mapping used only when an explicit orthogonal aesthetic preset is requested."""
    if aesthetic == "guofeng":
        return "guochao_drum" if craft == "render_3d" else "guofeng_lucky"
    if aesthetic == "minimal_elegant":
        return "cinematic_chime"
    if aesthetic == "cyber_edm":
        return "cyber_groove"
    if aesthetic == "cute_healing":
        return "sweet_musicbox"
    if aesthetic == "luxury_dark_gold":
        return "cinematic_chime"
    if aesthetic == "playful_creative":
        return "festive_pop"
    return "custom_spec"


def _infer_default_cover_preset(
    aesthetic: str,
    craft: str,
    motion_tier: str,
    pendant_layout: str,
) -> str:
    if pendant_layout == "firework_burst":
        return "firework_blast"
    if pendant_layout == "wings_wrap":
        return "angel_radiance"
    if aesthetic == "open":
        return "ambient_light"
    if aesthetic == "cyber_edm":
        return "firework_blast" if motion_tier == "full_dynamic" else "firework_glow"
    if craft == "render_3d":
        return "studio_3d_sweep" if motion_tier == "light_dynamic" else "burst_gold"
    if aesthetic == "minimal_elegant":
        return "breathing_rim" if motion_tier == "light_dynamic" else "gold_sweep"
    if aesthetic == "luxury_dark_gold":
        return "burst_gold" if motion_tier == "full_dynamic" else "gold_sweep"
    if motion_tier == "light_dynamic":
        return "gold_bokeh"
    return "gold_sweep" if pendant_layout in ("top_relay", "full_wrap_relay") else "burst_gold"


def _infer_default_living_params(aesthetic: str, craft: str) -> tuple[str, str]:
    if aesthetic == "cyber_edm":
        return "excited_shimmy", "cyber_neon"
    if aesthetic == "minimal_elegant":
        return "float_breath", "dreamy_halo"
    if aesthetic in ("guofeng", "luxury_dark_gold"):
        return "float_breath", "warm_gold"
    if aesthetic in ("cute_healing", "playful_creative"):
        return "wiggle_bounce", "studio_rim"
    return "float_breath", "none"


def _infer_default_pendant_motion(pendant_layout: str, aesthetic: str, motion_tier: str) -> str:
    allowed = get_allowed_pendant_motions(pendant_layout)
    if not allowed:
        return ""
    if pendant_layout == "wings_wrap":
        return "wing_flap"
    if pendant_layout == "firework_burst":
        return "firework_burst"
    if pendant_layout == "top_center":
        if aesthetic in ("cute_healing", "playful_creative"):
            return "bounce_peek"
        return "float" if aesthetic == "open" else "float_sparkle"
    if pendant_layout == "three_sided_modular":
        return "plain_wave"
    if pendant_layout == "top_relay":
        return "plain_wave"
    if pendant_layout == "full_wrap_relay":
        return "halo_breath" if motion_tier == "light_dynamic" else "sparkle_breathe"
    return allowed[0]


def get_wizard_options_catalog() -> dict[str, Any]:
    """Developer catalog for legacy integrations. Use dialog for user prompts."""
    return {
        "version": __version__,
        "orthogonal_axes": {
            "axis_a_aesthetic": AESTHETIC_CATALOG,
            "axis_b_craft": CRAFT_CATALOG,
        },
        "step_0_context": {
            "entity_type": {"individual_business": ENTITY_TYPE_CATALOG["individual_business"]},
            "required_inputs": [
                "theme (主题或参考图，已有则跳过)",
            ],
            "before_submission": ["short_name (与所用公众号或视频号名称一致，最多8字)"],
            "optional_inputs": [
                "reference_images (参考图/IP照/Logo路径，按用户指定范围使用)",
                "story_desc (封面故事描述 <= 40 字)",
            ],
        },
        "step_1_core_tone": {
            "aesthetic": AESTHETIC_CATALOG,
            "craft": CRAFT_CATALOG,
            "motion_tier": MOTION_TIER_CATALOG,
            "audio_mode": AUDIO_MODE_CATALOG,
        },
        "step_2_structure_breakout": {
            "composition": COMPOSITION_CATALOG,
            "pendant_layout": PENDANT_LAYOUT_CATALOG,
            "bubble_layout": BUBBLE_LAYOUT_CATALOG,
        },
        "step_3_story_and_motion": {
            "story_mode": STORY_MODE_CATALOG,
            "anti_tear_motion_matrix": {
                layout: {
                    "allowed_pendant_motions": list(motions),
                    "reason": _PENDANT_MOTION_REASON[layout],
                }
                for layout, motions in _ANTI_TEAR_MOTION_MATRIX.items()
            },
            "cover_video_presets": list(QUICK_VIDEO_PRESET_CHOICES),
            "living_motions": list(LIVING_MOTION_CHOICES),
            "living_lightings": list(LIVING_LIGHTING_CHOICES),
        },
    }


def _validate_choice(name: str, value: str, choices: tuple[str, ...]) -> None:
    if value not in choices:
        raise ValueError(f"非法参数 {name}={value!r}，可选: {', '.join(choices)}")


def _q(val: str) -> str:
    return shlex.quote(val)


def _build_pipeline_commands(bp: dict[str, Any]) -> list[dict[str, str]]:
    work_dir = bp["work_dir"].rstrip("/") or "work"
    build_dir = f"{work_dir}/build"
    preview_dir = f"{work_dir}/preview"
    dist_dir = f"{work_dir}/dist"
    raw_dir = f"{work_dir}/raw"

    eff = bp["effective"]
    meta = bp["meta"]

    ui = f" --greeting {_q(meta['greeting'])}"
    if meta["short_name"]:
        ui += f" --short-name {_q(meta['short_name'])}"
    commands: list[dict[str, str]] = [
        {
            "step": "Stage 2.1",
            "title": "导出 2026 官方安全区对齐垫图（可选）",
            "command": f"uv run scripts/hb.py guides --out-dir {_q(work_dir + '/guides')}",
            "note": "含主封面安全区与故事参考线。",
        },
        {
            "step": "Main",
            "title": "独立验收主图，先不显示气泡",
            "command": (f"uv run scripts/hb.py compare {_q(raw_dir + '/A1.png')} "
                        f"--main-only{ui} --out {_q(preview_dir + '/main.png')}"),
            "note": "先看实际成像。主图不成立时保留首稿，针对问题另出候选，并排选优后才进入气泡适配。",
        },
        {
            "step": "Stage 2.3",
            "title": "主图优先，同图检查短长两种文案",
            "command": (
                f"uv run scripts/hb.py compare {_q(raw_dir + '/A1.png')} "
                f"--out {_q(preview_dir + '/compare.png')}"
                + ui
            ),
            "note": "仅内部自检，不在此处弹窗。主图未达标先重做动作与层次。主图通过后只优化局部，气泡改善不能抵消主图退步。",
        },
    ]

    pendant_layout = eff["pendant_layout"]
    bubble_layout = eff["bubble_layout"]
    motion_tier = eff["motion_tier"]
    story_mode = eff["story_mode"]
    audio_mode = eff["audio_mode"]
    cover_engine = eff["cover_motion_engine"]

    motion_source = (build_dir + "/my_relay_master.png" if pendant_layout in ("top_relay", "full_wrap_relay")
                     else raw_dir + "/cover.png")
    # Stage 3.1: Cover & Cover Pendant
    if pendant_layout in ("top_relay", "full_wrap_relay"):
        relay_flag = "top_relay" if pendant_layout == "top_relay" else "full_wrap"
        commands.append(
            {
                "step": "Stage 3.1",
                "title": f"跨界连体图层接力导出主封面与封面挂件（{relay_flag}）",
                "command": (
                    f"uv run scripts/hb.py split-shaped "
                    f"--bg {_q(raw_dir + '/cover_bg.png')} "
                    f"--fg {_q(raw_dir + '/cover_fg.png')} "
                    f"--bg-mode auto --layout {relay_flag} "
                    f"--save-master-fg --out-dir {_q(build_dir)} --prefix my"
                ),
                "note": "保留对齐前景母版，不改变定稿构图。",
            }
        )
    elif pendant_layout == "three_sided_modular":
        commands.append(
            {
                "step": "Stage 3.1a",
                "title": "导出静态主封面（957x1278 sRGB <=500KB）",
                "command": f"uv run scripts/hb.py export-cover {_q(raw_dir + '/cover.png')} {_q(build_dir + '/my_cover.jpg')} --fit-mode auto",
                "note": "自动保护左右边缘独立前景不被裁切。",
            }
        )
        commands.append(
            {
                "step": "Stage 3.1b",
                "title": "1:1 模块化拼装三面破框挂件（零压扁/零露方角）",
                "command": (
                    f"uv run scripts/hb.py assemble-pendant "
                    f"--top {_q(raw_dir + '/pendant_top.png')} "
                    f"--corner {_q(raw_dir + '/pendant_corner.png')} "
                    f"--side {_q(raw_dir + '/pendant_side.png')} "
                    f"--out {_q(build_dir + '/my_cover_pendant.png')} --bg-mode auto"
                ),
                "note": "严禁对挂件原图手工 crop 切边，交由脚本自动抠图裁边。",
            }
        )
    elif pendant_layout in ("top_center", "wings_wrap"):
        commands.append(
            {
                "step": "Stage 3.1a",
                "title": "导出静态主封面（957x1278 sRGB <=500KB）",
                "command": f"uv run scripts/hb.py export-cover {_q(raw_dir + '/cover.png')} {_q(build_dir + '/my_cover.jpg')} --fit-mode auto",
                "note": "保留左右 >=8% 安全边距。",
            }
        )
        commands.append(
            {
                "step": "Stage 3.1b",
                "title": f"处理独立破框封面挂件（{pendant_layout}）",
                "command": (
                    f"uv run scripts/hb.py prep-pendant "
                    f"{_q(raw_dir + '/pendant_raw.png')} {_q(build_dir + '/my_cover_pendant.png')} "
                    f"--type cover --bg-mode auto --layout {pendant_layout}"
                ),
                "note": "自动清除 y=342..1650 官方中央禁区并校验破框覆盖率。",
            }
        )
    elif pendant_layout == "firework_burst":
        commands.append(
            {
                "step": "Stage 3.1",
                "title": "导出静态主封面（烟花挂件由下步程序化直出）",
                "command": f"uv run scripts/hb.py export-cover {_q(raw_dir + '/cover.png')} {_q(build_dir + '/my_cover.jpg')} --fit-mode auto",
                "note": "暗夜烟花挂件不要用静态弧形图，下一步直接纯程序化双出动静挂件。",
            }
        )
    else:
        commands.append(
            {
                "step": "Stage 3.1",
                "title": "导出纯净静态主封面（无封面挂件）",
                "command": f"uv run scripts/hb.py export-cover {_q(raw_dir + '/cover.png')} {_q(build_dir + '/my_cover.jpg')} --fit-mode auto",
                "note": "宁缺毋滥策略：保持普通封面干净轮廓。",
            }
        )

    # Stage 3.2: Bubble Pendant
    if bubble_layout in ("top_badge", "wrap_pair"):
        b_layout = "bubble_wrap" if bubble_layout == "wrap_pair" else "bubble_top"
        extra = f" --bottom {_q(raw_dir + '/bubble_bottom.png')}" if bubble_layout == "wrap_pair" else ""
        commands.append(
            {
                "step": "Stage 3.2",
                "title": f"导出聊天气泡破框挂件（{b_layout}）",
                "command": (
                    f"uv run scripts/hb.py prep-pendant "
                    f"{_q(raw_dir + '/bubble_raw.png')} {_q(build_dir + '/my_bubble_pendant.png')} "
                    f"--type bubble --bg-mode auto --layout {b_layout}{extra} --cover {_q(build_dir + '/my_cover.jpg')}"
                ),
                "note": "自动拦截扁条裁切并确保浅/深聊天背景边缘干净。",
            }
        )

    # Stage 3.4: Motion Engine
    if motion_tier != "static_pure":
        if pendant_layout == "firework_burst" and cover_engine != "living_cover":
            commands.append(
                {
                    "step": "Stage 3.4a",
                    "title": "纯程序化双出 24fps 连续拉丝烟花挂件 ZIP 与静态回退图",
                    "command": (
                        f"uv run scripts/hb.py animate-pendant none {_q(build_dir + '/my_pendant_seq.zip')} "
                        f"--motion firework_burst --frames 48 --static-out {_q(build_dir + '/my_cover_pendant.png')}"
                    ),
                    "note": "满宽两顶角+左右瀑布真烟花，零露方角。",
                }
            )
            commands.append(
                {
                    "step": "Stage 3.4b",
                    "title": "生成烟花受光无缝循环动态主封面 MP4（无音轨）",
                    "command": f"uv run scripts/hb.py quick-video {_q(motion_source)} {_q(build_dir + '/my_cover_video.mp4')} --preset firework_blast --duration 2.0",
                    "note": "底图主体锁定不颤动，顶部白字区自动柔化保护。",
                }
            )
        elif cover_engine == "living_cover":
            relay = pendant_layout in ("top_relay", "full_wrap_relay")
            bg = motion_source if relay else raw_dir + "/cover_bg.png"
            subject = raw_dir + ("/subject_3d.png" if eff["craft"] == "render_3d" else "/subject.png")
            flags = " --no-ribbons --no-stardust" if eff["living_lighting"] == "none" else ""
            if relay:
                flags += " --no-parallax"
            flags += " --aligned"
            commands.append(
                {
                    "step": "Stage 3.4a",
                    "title": "主封面分层主体运动 MP4",
                    "command": (
                        f"uv run scripts/hb.py living-cover "
                        f"--bg {_q(bg)} --subject {_q(subject)} "
                        f"--out {_q(build_dir + '/my_cover_video.mp4')} --static-out {_q(build_dir + '/my_cover.jpg')} "
                        f"--motion {_q(eff['living_motion'])} --lighting {_q(eff['living_lighting'])} --duration 2.0{flags}"
                    ),
                    "note": "用定稿拆出干净背景和独立主体，接缝装饰留在底层。整层运动不等同于表情动作，复杂动作需用原生视频。",
                }
            )
            if pendant_layout == "firework_burst":
                commands.append({
                    "step": "Stage 3.4b",
                    "title": "独立烟花挂件",
                    "command": (f"uv run scripts/hb.py animate-pendant none {_q(build_dir + '/my_pendant_seq.zip')} "
                                f"--motion firework_burst --frames 48 --static-out {_q(build_dir + '/my_cover_pendant.png')}"),
                    "note": "烟花只负责挂件。",
                })
            elif pendant_layout != "none":
                commands.append(
                    {
                        "step": "Stage 3.4b",
                        "title": f"生成 24fps 透明动态挂件序列帧 ZIP（{eff['pendant_motion']}）",
                        "command": (
                            f"uv run scripts/hb.py animate-pendant {_q(build_dir + '/my_cover_pendant.png')} "
                            f"{_q(build_dir + '/my_pendant_seq.zip')} --motion {_q(eff['pendant_motion'])} --frames 48"
                        ),
                        "note": "逐帧清除官方禁区并压控至 <=20MB。",
                    }
                )
        elif pendant_layout != "none":
            commands.append(
                {
                    "step": "Stage 3.4",
                    "title": f"主封面与挂件 30/24fps 同周期联动（{eff['cover_preset']} + {eff['pendant_motion']}）",
                    "command": (
                        f"uv run scripts/hb.py sync-motion "
                        f"--cover {_q(motion_source)} "
                        f"--pendant {_q(build_dir + '/my_cover_pendant.png')} "
                        f"--cover-video-out {_q(build_dir + '/my_cover_video.mp4')} "
                        f"--pendant-zip-out {_q(build_dir + '/my_pendant_seq.zip')} "
                        f"--cover-preset {_q(eff['cover_preset'])} --pendant-motion {_q(eff['pendant_motion'])} --duration 2.0"
                    ),
                    "note": "按 30/24fps 同周期同步生成，循环零脱节且严格遵守防撕裂矩阵。",
                }
            )
        else:
            commands.append(
                {
                    "step": "Stage 3.4",
                    "title": f"生成无缝循环动态主封面 MP4（{eff['cover_preset']}）",
                    "command": (
                        f"uv run scripts/hb.py quick-video {_q(motion_source)} "
                        f"{_q(build_dir + '/my_cover_video.mp4')} --preset {_q(eff['cover_preset'])} --duration 2.5"
                    ),
                    "note": "拆红包页强制静音，保持纯无音轨 MP4。",
                }
            )

    if cover_engine == "living_cover":
        # The first video frame supplies the still. Generate it before bubble projection.
        commands = [c for c in commands if "hb.py export-cover " not in c["command"]]
        video_step = next(c for c in commands if "hb.py living-cover " in c["command"])
        commands.remove(video_step)
        idx = next(i for i, c in enumerate(commands) if c["step"] == "Stage 2.3") + 1
        if pendant_layout in ("top_relay", "full_wrap_relay"):
            idx += 1
        commands.insert(idx, video_step)

    dynamic = motion_tier != "static_pure"
    proof = ["uv run scripts/hb.py compare", _q(build_dir + "/my_cover.jpg")]
    required_assets = ["cover_video" if dynamic else "cover"]
    video_story = story_mode in ("dual_scene_video", "brand_story_video")
    if story_mode != "none":
        required_assets.append("story_video" if video_story else "story_image")
    sides = pendant_layout in ("three_sided_modular", "full_wrap_relay", "wings_wrap", "firework_burst")
    side_flag = " --require-three-sides" if sides else ""
    if sides:
        proof.append("--require-three-sides")
    if dynamic:
        proof.extend(["--video", _q(build_dir + "/my_cover_video.mp4")])
    if pendant_layout != "none":
        proof.extend(["--cover-pendant", _q(build_dir + "/my_cover_pendant.png")])
        if dynamic:
            proof.extend(["--pendant-zip", _q(build_dir + "/my_pendant_seq.zip")])
        required_assets.append("cover_pendant_seq" if dynamic else "cover_pendant")
    if bubble_layout != "none":
        proof.extend(["--bubble-pendant", _q(build_dir + "/my_bubble_pendant.png")])
        required_assets.append("bubble_pendant")
        if bubble_layout == "wrap_pair":
            proof.append("--require-bubble-pair")
    proof.append(ui.strip())
    proof.extend(["--out", _q(preview_dir + "/review.png")])
    if bubble_layout != "none":
        commands.append({
            "step": "BubbleCheck",
            "title": "独立看气泡挂件，再检查合成",
            "command": (f"uv run scripts/hb.py bubble-check {_q(build_dir + '/my_cover.jpg')} "
                        f"{_q(build_dir + '/my_bubble_pendant.png')} --out {_q(preview_dir + '/bubble_check.png')}"
                        + (" --pair" if bubble_layout == "wrap_pair" else "")
                        + ui),
            "note": "必须打开看图。单层需独立完整，叠加不能出现重复部位或错接。有问题只重做气泡装饰。",
        })
    commands.append({
        "step": "Continuity",
        "title": "核对原画、交付静帧及实际视频",
        "command": (f"uv run scripts/hb.py continuity {_q(raw_dir + '/A1.png')} "
                    f"{_q(build_dir + '/my_cover.jpg')} --out {_q(preview_dir + '/continuity.png')}"
                    + (f" --video {_q(build_dir + '/my_cover_video.mp4')}" if dynamic else "")),
        "note": "查看原图和模拟界面。处理差异提醒，播放核对设计动作。变化最大帧可能只是光效。",
    })
    commands.append({
        "step": "Review",
        "title": "第二轮确认：展示全部已选挂件的合成效果",
        "command": " ".join(proof),
        "note": ("先播放 review.gif，再展示 review.png。" if dynamic else "展示 review.png。")
                + "确认所有已选挂件可见后弹窗，用户满意后再做故事和打包。",
    })

    # Stage 3.3: Cover Story
    if story_mode in ("dual_scene_video", "dual_scene_image", "gallery_images"):
        commands.append(
            {
                "step": "Stage 3.3a",
                "title": "导出无黑框双幕封面故事静图（750x1250 <=300KB）",
                "command": f"uv run scripts/hb.py export-story {_q(raw_dir + '/story.png')} {_q(build_dir + '/my_story.jpg')} --fit-mode auto",
                "note": "遵守 0–19.7% 下拉彩蛋、26–30% 头顶与 32–48% 眼嘴避让 ⌄ 胶囊规范。",
            }
        )
    if story_mode in ("dual_scene_video", "brand_story_video"):
        if story_mode == "brand_story_video":
            commands.append(
                {
                    "step": "Stage 3.3b",
                    "title": "转码品牌/IP 封面故事视频为微信合规 MP4",
                    "command": f"uv run scripts/hb.py transcode-video {_q(raw_dir + '/story_raw.mp4')} {_q(build_dir + '/my_story_video.mp4')} --mode story --fit-mode auto" + (" --mute" if audio_mode == "silent" else ""),
                    "note": "严禁截屏、鼠标手、播放键、进度条、指引箭头及假按钮。",
                }
            )
        else:
            commands.append(
                {
                    "step": "Stage 3.3b",
                    "title": "生成封面故事动态视频 MP4（或转码可灵/即梦故事视频）",
                    "command": (
                        f"uv run scripts/hb.py quick-video {_q(raw_dir + '/story.png')} {_q(build_dir + '/my_story_video.mp4')} "
                        f"--mode story --preset {_q(eff['cover_preset'] or 'ambient_light')} --duration 3.0"
                    ),
                    "note": "若有外部 AI 生成的 3:5 故事视频，可改用 `transcode-video <原视频.mp4> ... --mode story`。",
                }
            )

    # Stage 3.5: Story Audio
    if audio_mode == "auto_synth" and story_mode in ("dual_scene_video", "brand_story_video"):
        spec_file = f"{build_dir}/story_music_spec.json"
        if eff["audio_style"] == "custom_spec":
            commands.append(
                {
                    "step": "Stage 3.5",
                    "title": "按本次主题、画风与故事画面编配专属音频规格并混流（story_music_spec.json）",
                    "command": (
                        f"uv run scripts/hb.py story-audio "
                        f"{_q(build_dir + '/my_story_video.mp4')} {_q(build_dir + '/my_story_video.mp4')} "
                        f"--spec {_q(spec_file)} --auto-cues "
                        f"--audio-out {_q(preview_dir + '/story_audio_preview.m4a')}"
                    ),
                    "note": "先依 references/audio-spec.md 结合本次表现手法与故事动作定制 story_music_spec.json（调式、四轨乐器、16步鼓点与旋律），不套固定模板；自动 -14 LUFS 与 <=1600kbps 混流。",
                }
            )
        else:
            commands.append(
                {
                    "step": "Stage 3.5",
                    "title": f"合成故事配乐 + 自动卡点并混入故事 MP4（{eff['audio_style']}）",
                    "command": (
                        f"uv run scripts/hb.py story-audio "
                        f"{_q(build_dir + '/my_story_video.mp4')} {_q(build_dir + '/my_story_video.mp4')} "
                        f"--style {_q(eff['audio_style'])} --auto-cues "
                        f"--audio-out {_q(preview_dir + '/story_audio_preview.m4a')}"
                    ),
                    "note": "默认 EBU R128 -14 LUFS 标准化并编码 44.1kHz AAC-LC <=1600kbps。",
                }
            )
    elif audio_mode == "custom_audio" and story_mode in ("dual_scene_video", "brand_story_video"):
        custom_path = meta.get("custom_audio") or f"{raw_dir}/custom_bgm.wav"
        commands.append(
            {
                "step": "Stage 3.5",
                "title": "外部无版权配乐 -14 LUFS 标准化混流至故事 MP4",
                "command": (
                    f"uv run scripts/hb.py mux-audio "
                    f"--video {_q(build_dir + '/my_story_video.mp4')} "
                    f"--audio {_q(custom_path)} "
                    f"--out {_q(build_dir + '/my_story_video.mp4')} "
                    f"--audio-out {_q(preview_dir + '/story_audio_preview.m4a')}"
                ),
                "note": "请同步备好覆盖提审后 >=6 个月的音乐授权证明。",
            }
        )

    # Stage 3.6: Preview & Flow
    preview_parts = [
        "uv run scripts/hb.py preview",
        f"--cover {_q(build_dir + '/my_cover.jpg')}",
    ]
    if pendant_layout != "none":
        preview_parts.append(f"--cover-pendant {_q(build_dir + '/my_cover_pendant.png')}")
    if bubble_layout != "none":
        preview_parts.append(f"--bubble-pendant {_q(build_dir + '/my_bubble_pendant.png')}")
    if story_mode in ("dual_scene_image", "gallery_images"):
        preview_parts.append(f"--story {_q(build_dir + '/my_story.jpg')}")
    preview_parts.extend(
        [
            f"--sender {_q(meta['short_name'] or '好友')}",
            f"--greeting {_q(meta['greeting'])}",
            f"--short-name {_q(meta['short_name'])}",
            "--chat-theme both",
            f"--out {_q(preview_dir + '/suite_board.png')}",
        ]
    )
    if motion_tier != "static_pure":
        preview_parts.append(f"--cover-video {_q(build_dir + '/my_cover_video.mp4')}")
        if pendant_layout != "none":
            preview_parts.append(f"--pendant-zip {_q(build_dir + '/my_pendant_seq.zip')}")
        if story_mode in ("dual_scene_video", "brand_story_video"):
            preview_parts.append(f"--story-video {_q(build_dir + '/my_story_video.mp4')}")
        preview_parts.append(f"--gif-out {_q(preview_dir + '/live_open.gif')}")
        preview_parts.append(f"--mp4-out {_q(preview_dir + '/live_open_1080p.mp4')}")
        preview_parts.append(f"--flow-mp4-out {_q(preview_dir + '/full_flow_phone.mp4')}")

    commands.append(
        {
            "step": "Stage 3.6",
            "title": "按约定模块生成本地模拟预览",
            "command": " ".join(preview_parts),
            "note": ("先展示 live_open.gif 或 live_open_1080p.mp4，播放核对主体动作、循环和气泡。"
                     if motion_tier != "static_pure" else "检查拆红包页与气泡。"),
        }
    )

    # Stage 4: Gate 2 Validate
    if not meta["short_name"] or bp["compliance_errors"]:
        return commands
    requirements = side_flag + " --exact-assets" + "".join(f" --require-asset {kind}" for kind in required_assets)
    if dynamic:
        requirements += " --hd"
    if bubble_layout == "wrap_pair":
        requirements += " --require-bubble-pair"
    if video_story:
        requirements += " --story-audio " + ("silent" if audio_mode == "silent" else "required")
    val_cmd = (
        f"uv run scripts/hb.py validate {_q(build_dir)} "
        f"--short-name {_q(meta['short_name'])}"
        + (f" --story-desc {_q(meta['story_desc'])}" if meta["story_desc"] else "")
        + requirements
        + f" --report-out {_q(preview_dir + '/preflight_report.md')}"
    )
    commands.append(
        {
            "step": "Stage 4",
            "title": "提审前本地规格与文本检查",
            "command": val_cmd,
            "note": "all_passed 必须为 true，存在任意红灯项时阻断打包并按提示修复。",
        }
    )

    # Stage 5: Clean dist/ Package
    prefer_flag = "static" if motion_tier == "static_pure" else "dynamic"
    pkg_cmd = (
        f"uv run scripts/hb.py package "
        f"--source-dir {_q(build_dir)} --out-dir {_q(dist_dir)} "
        f"--account {_q(meta['short_name'])} --title {_q(meta['theme'])}"
        + (f" --story-desc {_q(meta['story_desc'])}" if meta["story_desc"] else "")
        + requirements
        + f" --prefer {prefer_flag}"
        + (" --require-cover-video" if dynamic else "")
    )
    commands.append(
        {
            "step": "Stage 5",
            "title": "打包纯净 dist/ 提审交付包与外置《提审操作清单.md》",
            "command": pkg_cmd,
            "note": "dist/ 仅保留直接上传文件，自动按动态优先去重（静态保留在 build/）。",
        }
    )

    return commands


def resolve_blueprint(
    *,
    mascot: str,
    theme: str = "主题创作",
    emotion: str = "",
    style_brief: str = "",
    short_name: str = "",
    greeting: str = "恭喜发财，大吉大利",
    story_desc: str = "",
    entity_type: str = "individual_business",
    detail: str = "",
    story_beat: str = "",
    scene: str = "",
    movement: str = "",
    extension: str = "",
    aesthetic: str = "open",
    craft: str = "open",
    motion_tier: str = "full_dynamic",
    audio_mode: str = "auto_synth",
    audio_style: Optional[str] = None,
    custom_audio: Optional[str] = None,
    composition: str = "open",
    pendant_layout: str = "three_sided_modular",
    bubble_layout: str = "top_badge",
    story_mode: str = "dual_scene_video",
    pendant_motion: Optional[str] = None,
    cover_preset: Optional[str] = None,
    living_motion: Optional[str] = None,
    living_lighting: Optional[str] = None,
    color_palette: Optional[str] = None,
    reference_images: Optional[list[str]] = None,
    work_dir: str = "work",
) -> dict[str, Any]:
    """Validate wizard selections, apply anti-tear & compliance guardrails, and emit a deterministic blueprint."""
    _validate_choice("entity_type", entity_type, ENTITY_TYPE_CHOICES)
    _validate_choice("aesthetic", aesthetic, (*AESTHETIC_CHOICES, "open"))
    _validate_choice("craft", craft, (*CRAFT_CHOICES, "open"))
    _validate_choice("motion_tier", motion_tier, MOTION_TIER_CHOICES)
    _validate_choice("audio_mode", audio_mode, AUDIO_MODE_CHOICES)
    _validate_choice("composition", composition, COVER_COMPOSITION_CHOICES)
    _validate_choice("pendant_layout", pendant_layout, PENDANT_LAYOUT_CHOICES)
    _validate_choice("bubble_layout", bubble_layout, BUBBLE_LAYOUT_CHOICES)
    _validate_choice("story_mode", story_mode, STORY_MODE_CHOICES)
    if audio_style is not None:
        _validate_choice("audio_style", audio_style, AUDIO_STYLE_CHOICES)
    if cover_preset is not None:
        _validate_choice("cover_preset", cover_preset, QUICK_VIDEO_PRESET_CHOICES)
    if living_motion is not None:
        _validate_choice("living_motion", living_motion, LIVING_MOTION_CHOICES)
    if living_lighting is not None:
        _validate_choice("living_lighting", living_lighting, LIVING_LIGHTING_CHOICES)

    refs = [str(x).strip() for x in (reference_images or []) if str(x).strip()]
    auto_adjustments: list[str] = []
    warnings: list[str] = []
    compliance_errors: list[str] = []
    compliance_review_warnings: list[str] = []
    synergy_notes: list[str] = []

    eff_story_mode = story_mode
    eff_audio_mode = "custom_audio" if custom_audio and audio_mode == "auto_synth" else audio_mode
    eff_pendant_motion: Optional[str] = pendant_motion
    eff_cover_preset: Optional[str] = cover_preset
    eff_living_motion: Optional[str] = None
    eff_living_lighting: Optional[str] = None
    eff_audio_style: Optional[str] = None

    # An original direction supersedes inherited aesthetic presets, including auto effects.
    input_aesthetic, input_craft = aesthetic, craft
    if style_brief.strip():
        aesthetic = craft = "open"

    # 1. Static mode guardrail
    if motion_tier == "static_pure":
        if pendant_layout == "firework_burst":
            raise ValueError("程序烟花仅支持动态模式。静态请用 three_sided_modular 三面挂件。")
        if eff_story_mode in ("dual_scene_video", "brand_story_video"):
            eff_story_mode = "dual_scene_image"
            auto_adjustments.append(
                f"静态模式护栏：您选择了纯静态形态（static_pure），已自动将封面故事从 {story_mode} 调整为双幕静图（dual_scene_image）。"
            )
        if eff_audio_mode != "silent":
            eff_audio_mode = "silent"
            auto_adjustments.append(
                "静态模式护栏：纯静态图片封面不包含视频音轨，已自动将声音方案调整为全套静音（silent），全程无需安装 ffmpeg。"
            )
        if pendant_motion is not None:
            auto_adjustments.append(
                f"静态模式护栏：已忽略挂件动效参数 {pendant_motion}，仅导出合规静态 PNG 挂件。"
            )
        eff_pendant_motion = None
        eff_cover_preset = None
    else:
        # 2. Audio x Story guardrail
        if eff_audio_mode != "silent" and eff_story_mode == "none":
            eff_audio_mode = "silent"
            auto_adjustments.append(
                "声音×故事页护栏：微信主封面拆红包页强制静音，声音仅在封面故事视频中播放；您关闭了封面故事（none），已自动将有效声音调整为静音（silent）。"
            )
        elif eff_audio_mode != "silent" and eff_story_mode in ("dual_scene_image", "gallery_images"):
            eff_audio_mode = "silent"
            warnings.append(
                "音频提示：当前封面故事选择的是静态图模式，静态图无法携带音轨；建议将故事升级为 dual_scene_video，或在 Stage 3.3 使用 `quick-video --mode story` / 外部视频生成故事 MP4 后再混流配乐。"
            )

        # 3. Anti-tear pendant motion guardrail
        allowed_motions = get_allowed_pendant_motions(pendant_layout)
        if pendant_layout == "none":
            if eff_pendant_motion is not None:
                auto_adjustments.append(
                    f"挂件动效护栏：当前未启用封面挂件（none），已忽略挂件动效 {eff_pendant_motion}。"
                )
            eff_pendant_motion = None
        else:
            if eff_pendant_motion is not None and eff_pendant_motion not in allowed_motions:
                fallback = _infer_default_pendant_motion(pendant_layout, aesthetic, motion_tier)
                auto_adjustments.append(
                    f"防撕裂护栏：挂件布局「{pendant_layout}」禁止使用会破坏接缝的动效 {eff_pendant_motion!r}（{_PENDANT_MOTION_REASON[pendant_layout]}），已自动替换为安全动效 {fallback!r}。"
                )
                eff_pendant_motion = fallback
            elif eff_pendant_motion is None:
                eff_pendant_motion = _infer_default_pendant_motion(pendant_layout, aesthetic, motion_tier)

    # 4. Cover motion engine & living_3d x cross-boundary pendant conflict guardrail
    if motion_tier == "static_pure":
        cover_motion_engine = "none"
    elif motion_tier == "full_dynamic":
        if cover_preset:
            auto_adjustments.append("主体动态保留运动层，环境光效不能代替主体动作，已忽略环境预设。")
            eff_cover_preset = None
        cover_motion_engine = "living_cover"
        default_motion, default_light = _infer_default_living_params(aesthetic, craft)
        eff_living_motion = living_motion or default_motion
        eff_living_lighting = living_lighting or (default_light if craft == "render_3d" else "none")
    elif motion_tier == "living_3d":
        if craft not in ("render_3d", "reference_lock"):
            warnings.append(
                "3D 分层提示：living_3d 整机弹性动效依赖纯蓝/绿幕独立 3D 分层主体（1_纯底幕 + 1b_3D主体）；当前工艺并非 render_3d，请确认能够提供分离底图与纯色幕主体，否则建议改用 full_dynamic。"
            )
        if pendant_layout in ("top_relay", "full_wrap_relay"):
            cover_motion_engine = "quick_video"
            eff_cover_preset = eff_cover_preset or _infer_default_cover_preset(aesthetic, craft, motion_tier, pendant_layout)
            msg = (
                f"防撕裂冲突预警：3D 整机扭动（living_3d）会移动主封面主体，与跨界连体挂件「{pendant_layout}」"
                "在 y=114/y=342/两侧接缝处必然发生错位撕裂！流水线已自动把主封面动效引擎回退为底图稳固的 quick-video；"
                "若坚持要整机 Q 弹扭动，请把封面挂件改为独立的 three_sided_modular。"
            )
            warnings.append(msg)
            auto_adjustments.append(
                f"防撕裂联动回退：因选用跨界连体挂件「{pendant_layout}」，主封面动态引擎已由 living-cover 自动切换为稳固的 quick-video（{eff_cover_preset}）。"
            )
        else:
            cover_motion_engine = "living_cover"
            def_lm, def_ll = _infer_default_living_params(aesthetic, craft)
            eff_living_motion = living_motion or def_lm
            eff_living_lighting = living_lighting or def_ll
            eff_cover_preset = eff_cover_preset or _infer_default_cover_preset(aesthetic, craft, motion_tier, pendant_layout)
    else:
        cover_motion_engine = "quick_video"
        eff_cover_preset = eff_cover_preset or _infer_default_cover_preset(aesthetic, craft, motion_tier, pendant_layout)

    music_spec_template: Optional[dict[str, Any]] = None
    if eff_audio_mode == "auto_synth" and motion_tier != "static_pure":
        eff_audio_style = audio_style or infer_default_audio_style(aesthetic, craft)
        if eff_story_mode in ("dual_scene_video", "brand_story_video"):
            music_spec_template = build_commission_spec_template(
                theme=theme,
                mascot=mascot,
                style_brief=style_brief,
                emotion=emotion,
                color_palette=color_palette or "",
                story_beat=story_beat if eff_story_mode != "none" else "",
                movement=movement,
            )
    elif eff_audio_mode == "custom_audio":
        eff_audio_style = None

    # Geometry from the cover is never assumed to carry over to the chat crop.
    requested_bubble = bubble_layout
    requested_composition = composition
    if bubble_layout in ("link_guide", "through", "breakout_dual"):
        bubble_layout = "top_badge" if bubble_layout == "link_guide" else "wrap_pair"
        auto_adjustments.append("气泡采用独立完整装饰，主图构图保持不变。")
    if composition == "golden_window":
        composition = "open"
    extension = cover_extension(extension)

    # 6. Compliance preflight checks
    clean_short = short_name.strip()
    if len(clean_short) > BRAND_NAME_MAX_CHARS:
        compliance_errors.append(
            f"封面简称「{clean_short}」共 {len(clean_short)} 字，超出微信官方上限 {BRAND_NAME_MAX_CHARS} 字，请精简至 <=8 字（限主体字号或注册商标）。"
        )
    if not clean_short:
        warnings.append("预览草稿，完成打包前请提供与公众号或视频号一致的名称。")

    clean_story_desc = story_desc.strip()
    if len(clean_story_desc) > STORY_DESC_MAX_CHARS:
        compliance_errors.append(
            f"封面故事描述共 {len(clean_story_desc)} 字，超出微信官方上限 {STORY_DESC_MAX_CHARS} 字，请精简至 <=40 字。"
        )

    for label, value in (
        ("主体/画面描述", mascot),
        ("主题名称", theme),
        ("封面简称", clean_short),
        ("封面故事描述", clean_story_desc),
    ):
        if value:
            errs, warns = check_compliance_text(value, label)
            compliance_errors.extend(errs)
            compliance_review_warnings.extend(warns)

    compliance_warnings = compliance_errors + compliance_review_warnings

    entity_notes = [
        f"{ENTITY_TYPE_CATALOG[entity_type]['label']}：{ENTITY_TYPE_CATALOG[entity_type]['summary']}",
        "审核与有效期提醒：同一主体同时最多 3 个封面在审（其余存草稿），审核 1~3 个工作日，过审即锁定不可修改；版权/商标/肖像/外部配乐授权有效期须覆盖提审后 >=6 个月。",
    ]
    if entity_type == "personal":
        entity_notes.append(
            "个人定制原创证明与格式兼容：留存完整图层与线稿的 PSD 源文件（`06_证明材料`）；因官方网页部分入口仅支持 JPG/PNG/PDF 不直接收 .psd，请同步导出含图层面板的工程截图或 PDF；若提审账号名与身份证实名不一致，务必提前备齐版权自证三件套（官方版权授权书本人授本人 + 个人原创声明 + 防伪水印身份证）。"
        )

    if refs:
        entity_notes.append(
            f"已挂载 {len(refs)} 份参考素材：仅沿用用户指定特征，若参考图含第三方 IP/商标/真人肖像，提审前须备齐授权证明。"
        )

    free = "open" in (aesthetic, craft) or any(x.strip() for x in (style_brief, scene, movement, extension))
    prompt_style = "open" if free else infer_prompt_style(aesthetic, craft, composition, pendant_layout)
    resolved_colors = color_palette or (
        "按主题和情绪决定色温、明暗与主色" if free or emotion.strip()
        else AESTHETIC_CATALOG[aesthetic]["default_colors"]
    )
    requires_ffmpeg = (
        (motion_tier != "static_pure")
        or (eff_story_mode in ("dual_scene_video", "brand_story_video"))
        or (eff_audio_mode != "silent")
    )

    blueprint: dict[str, Any] = {
        "schema_version": __version__,
        "work_dir": work_dir,
        "meta": {
            "mascot": mascot,
            "theme": theme,
            "emotion": emotion.strip(),
            "style_brief": style_brief.strip(),
            "detail": detail.strip(),
            "story_beat": story_beat.strip() if eff_story_mode != "none" else "",
            "scene": scene.strip(),
            "movement": movement.strip(),
            "extension": extension.strip(),
            "short_name": clean_short,
            "greeting": greeting,
            "story_desc": clean_story_desc,
            "entity_type": entity_type,
            "color_palette": resolved_colors,
            "raw_color_palette": (color_palette or "").strip(),
            "reference_images": refs,
            "custom_audio": custom_audio,
        },
        "requested": {
            "aesthetic": input_aesthetic,
            "craft": input_craft,
            "motion_tier": motion_tier,
            "audio_mode": audio_mode,
            "audio_style": audio_style,
            "composition": requested_composition,
            "pendant_layout": pendant_layout,
            "bubble_layout": requested_bubble,
            "story_mode": story_mode,
            "pendant_motion": pendant_motion,
            "cover_preset": cover_preset,
            "living_motion": living_motion,
            "living_lighting": living_lighting,
        },
        "effective": {
            "aesthetic": aesthetic,
            "craft": craft,
            "motion_tier": motion_tier,
            "audio_mode": eff_audio_mode,
            "audio_style": eff_audio_style,
            "composition": composition,
            "pendant_layout": pendant_layout,
            "bubble_layout": bubble_layout,
            "story_mode": eff_story_mode,
            "pendant_motion": eff_pendant_motion,
            "cover_preset": eff_cover_preset,
            "cover_motion_engine": cover_motion_engine,
            "living_motion": eff_living_motion,
            "living_lighting": eff_living_lighting,
            "allowed_pendant_motions": list(get_allowed_pendant_motions(pendant_layout)),
        },
        "prompt_style": prompt_style,
        "requires_ffmpeg": requires_ffmpeg,
        "delivery": {
            "preview": "suite_board.png" if motion_tier == "static_pure" else "live_open.gif",
            "upload": "my_cover.jpg" if motion_tier == "static_pure" else "my_cover_video.mp4",
            "motion_scope": {"none": "静态", "living_cover": "主体分层运动", "quick_video": "环境光效"}[cover_motion_engine],
        },
        "a1_anchor_gate": {
            "required": True,
            "forced_by_reference": bool(refs),
            "rule": "先保留 3:4 长边至少 3840 的母稿或更高原稿，插值与授权重建分开标注。先独立看拆红包页的焦点与情绪，再核对同图气泡。只合成已选模块，动态先播放预览。按用户约定确认后继续。",
            "detail": detail.strip(),
        },
        "auto_adjustments": auto_adjustments,
        "warnings": warnings,
        "compliance_errors": compliance_errors,
        "compliance_warnings": compliance_warnings,
        "synergy_notes": synergy_notes,
        "entity_notes": entity_notes,
        "music_spec_template": music_spec_template,
    }
    blueprint["pipeline_commands"] = _build_pipeline_commands(blueprint)
    return blueprint


def render_blueprint_markdown(bp: dict[str, Any]) -> str:
    """Render a human-readable Creation Blueprint Markdown document."""
    meta = bp["meta"]
    eff = bp["effective"]
    motion_info = MOTION_TIER_CATALOG[eff["motion_tier"]]
    audio_info = AUDIO_MODE_CATALOG[eff["audio_mode"]]
    comp_info = COMPOSITION_CATALOG[eff["composition"]]
    pend_info = PENDANT_LAYOUT_CATALOG[eff["pendant_layout"]]
    bub_info = BUBBLE_LAYOUT_CATALOG[eff["bubble_layout"]]
    story_info = STORY_MODE_CATALOG[eff["story_mode"]]
    ent_info = ENTITY_TYPE_CATALOG[meta["entity_type"]]

    lines: list[str] = [
        f"# 《{meta['theme']}》微信红包封面 v{__version__} 创作总蓝图",
        "",
        "## 1. 核心定位与身份卡",
        "",
        "| 字段 | 确认值 | 说明 |",
        "| :--- | :--- | :--- |",
        f"| **主角 / 画面描述** | {meta['mascot']} | A1 定妆锚点核心描述 |",
        f"| **选定画风** | {meta.get('style_brief') or '按本次意图设计'} | 用于主图与衍生素材 |",
        f"| **表达意图** | {meta.get('emotion') or '依主题与参考推断'} | 静帧与动作保持一致 |",
        f"| **作品主题** | {meta['theme']} | 用作作品名称与场景基调 |",
        f"| **封面简称** | {meta['short_name']} (`{len(meta['short_name'])}/8` 字) | 与平台名称核对 |",
        f"| **主体类型** | {ent_info['label']} (`{meta['entity_type']}`) | {ent_info['summary']} |",
        f"| **参考素材** | {', '.join(meta['reference_images']) if meta['reference_images'] else '无（纯创意共创）'} | {'按用户指定范围使用' if meta['reference_images'] else '先出 A1 定妆图再串行延展'} |",
        "",
        "## 2. 本次创作设计",
        "",
        f"- 场景与构图　{meta.get('scene') or '依据本次主体与环境关系设计'}",
        *([f"- 主图需保留　{meta['detail']}"] if meta.get("detail") else []),
        *([f"- 动作分工　{meta.get('movement') or '按表达意图决定'}"] if eff["motion_tier"] != "static_pure" else []),
        *([f"- 故事新画面　{meta['story_beat']}"] if meta.get("story_beat") else []),
        f"- 封面挂件　{meta.get('extension') or '按实际模块设计'}",
        f"- 配色　{meta['color_palette']}",
        "",
        "## 3. 模块结构与破框摆放方案",
        "",
        f"- **主图构图**：{comp_info['label']}（`{eff['composition']}`）— {comp_info['summary']}",
        f"- **封面挂件摆放**：{pend_info['label']}（`{eff['pendant_layout']}`）— {pend_info['summary']}",
        f"- **聊天气泡挂件**：{bub_info['label']}（`{eff['bubble_layout']}`）— {bub_info['summary']}",
        f"- **封面故事形态**：{story_info['label']}（`{eff['story_mode']}`）— {story_info['summary']}",
        "",
        "## 4. 动效、声音与防撕裂联动策略",
        "",
        f"- **动静形态**：{motion_info['label']}（`{eff['motion_tier']}`）— 需 `ffmpeg`: `{'是' if bp['requires_ffmpeg'] else '否'}`",
        f"- **主封面动态引擎**：`{eff['cover_motion_engine']}`"
        + (f"（预设 `{eff['cover_preset']}`）" if eff["cover_preset"] else "")
        + (
            f"（分层运动 `{eff['living_motion']}` + 光效 `{eff['living_lighting']}`）"
            if eff["cover_motion_engine"] == "living_cover"
            else ""
        ),
        f"- **挂件 24fps 动效**：`{eff['pendant_motion'] or '无'}`"
        + (
            f"（当前布局合法白名单：`{', '.join(eff['allowed_pendant_motions'])}`）"
            if eff["allowed_pendant_motions"]
            else ""
        ),
        f"- **声音方案**：{audio_info['label']}（`{eff['audio_mode']}`）"
        + (
            " — 按 `build/story_music_spec.json` 开放规格为本次设计定制"
            if eff["audio_style"] == "custom_spec"
            else (f" — 配乐曲风 `{eff['audio_style']}`" if eff["audio_style"] else "")
        ),
        "> **声音铁律**：微信拆红包主封面强制静音；声音仅存在于下拉全屏播放的封面故事视频。",
        "",
    ]

    if bp["auto_adjustments"] or bp["warnings"] or bp["synergy_notes"]:
        lines.extend(["## 5. 自动纠偏、防撕裂校验与协同提示", ""])
        for item in bp["auto_adjustments"]:
            lines.append(f"- **[自动纠偏]** {item}")
        for item in bp["warnings"]:
            lines.append(f"- **[风险提醒]** {item}")
        for item in bp["synergy_notes"]:
            lines.append(f"- **[构图协同]** {item}")
        lines.append("")

    lines.extend(["## 6. 前置合规与资质核对", ""])
    comp_errs = bp.get("compliance_errors") or []
    comp_all = bp.get("compliance_warnings") or []
    comp_warns = [w for w in comp_all if w not in comp_errs]
    if comp_errs or comp_warns:
        for ce in comp_errs:
            lines.append(f"- **[硬阻断红线]** {ce}")
        for cw in comp_warns:
            lines.append(f"- **[人工复核提醒]** {cw}")
    else:
        lines.append("- **文本合规自检**：简称、描述与主体关键词暂未检出诱导/引流/绝对化广告/超长红线风险。")
    for en in bp["entity_notes"]:
        lines.append(f"- {en}")
    lines.append("")

    lines.extend(
        [
            "## 7. A1 效果图定妆闸门与一条龙执行流水线",
            "",
            f"> **Gate 1.5｜A1 效果图定妆**：{bp['a1_anchor_gate']['rule']}",
            "",
        ]
    )
    for item in bp["pipeline_commands"]:
        lines.append(f"### {item['step']}｜{item['title']}")
        lines.append("")
        lines.append("```bash")
        lines.append(item["command"])
        lines.append("```")
        lines.append(f"- 说明：{item['note']}")
        lines.append("")

    lines.extend(
        [
            "## 8. 交付前硬闸门",
            "",
            "1. 查看本次返回的看板、拆红包页与深浅气泡。先描述实际看见的细节，再核对设计意图。",
            *(["- 核对挂件轮廓和遮挡，确认没有重复、错接或硬切。"] if eff["pendant_layout"] != "none" or eff["bubble_layout"] != "none" else []),
            *(["- 播放视频，核对关键动作和回环。"] if eff["motion_tier"] != "static_pure" else []),
            *(["- 查看故事折叠与展开对照，确认展开后有新内容。"] if eff["story_mode"] != "none" else []),
            "2. 提审时核对授权与画面内容，确保 validate 返回 all_passed 为 true 后再打包。",
            "",
        ]
    )
    return "\n".join(lines)
