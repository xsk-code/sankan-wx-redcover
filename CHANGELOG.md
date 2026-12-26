# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [2.6.0] - 2026-12-26

- 默认从高清工作母图制作静态、动态与故事。保留旧档参数。
- 挂件和序列优先无损，预览按真实帧率同步，增加候选文件复检。
- 故事支持按蓝图定制配乐和混音，复核混流后的音视频总码率。

## [2.1.1] - 2026-12-18

- 简化新作流程。默认用一次弹窗补齐创作方向，展示实际预览后再确认。已有信息不重复询问，提审名称延后填写，故事配乐自动选择。
- 按主题和使用场景推荐画风，优先使用用户指定的风格和表达意图。支持单独描述场景、动作、关键细节和故事内容。
- 先按手机尺寸验收主图，再用同图检查聊天气泡。统一主视觉安全区和绘图参考线，提示系统文字对比度与遮挡风险。
- 整套默认检查封面顶部和左右两侧挂件。气泡挂件独立设计，优先靠右，按实际气泡底色检查轮廓。检查各处主体压边，动态挂件逐帧检查接边和禁区。
- 动态方案对照原画、视频首帧、主体动作与回环，拦截缺失或静止的主图视频。预览按所选模块展示，支持查看挂件单层与合成效果。
- 预览、校验和打包共用蓝图清单。加强图片与序列帧格式、视频时长、帧率、比例及故事音轨检查。

## [2.1.0] - 2026-12-17

围绕「**跨 Agent 交互式弹窗向导、正交双轴视觉风格、A1 定妆蓝图防撕裂引擎、1:1 iOS 微信真机复刻、气泡右侧黄金窗直裁破框、无灵动岛双幕故事与合规/物理硬门禁**」完成全面升级。

### Added（新增特性）
- **跨 Agent 交互式创作向导手册（[references/creation-wizard.md](references/creation-wizard.md)）**：
  - 定义 Tier 1 原生弹窗（`ask_question` / `AskUserQuestion`）优先与 Tier 2 纯文本编号选项卡无损降级协议，确保不同模型、不同 Agent 工具都能丝滑带用户一步步定稿；
  - 建立 **4~5 轮渐进式向导**（`Step 0` 起点与参考图/主体身份 → `Step 1` 核心四维定调 → `Step 2` 主图/挂件/气泡结构 → `Step 3` 故事与防撕裂动效/配乐 → `Step 4` 总蓝图与 A1 效果图定妆确认），同时保留“老手极速一键全配”和“已有原图直切阶段 3”快捷入口。
- **正交双轴视觉风格分类（MECE 零交叉）**：
  - **轴 A｜审美气质（6+1）**：东方国风 `guofeng`、极简素雅 `minimal_elegant`、潮流电音/赛博狂欢 `cyber_edm`、萌趣治愈 `cute_healing`、奢华暗金 `luxury_dark_gold`、趣味脑洞 `playful_creative` 及参考图锁风 `reference_lock`；
  - **轴 B｜画面工艺（5+1）**：2D 精致插画/国画 `illustration_2d`、3D 立体渲染 `render_3d`、实体手工工艺 `physical_craft`、像素复古/平面排版 `pixel_typography`、实拍写真/艺术摄影 `photography` 及沿用参考图 `reference_lock`。
- **2.1 蓝图编译与防撕裂护栏引擎（`toolkit/blueprint_ops.py` & `hb.py blueprint`）**：
  - 新增 `uv run scripts/hb.py blueprint --list-options` 返回完整结构化选项树与防撕裂动效白名单；
  - 新增 `uv run scripts/hb.py blueprint ... --work-dir <dir>` 自动执行 6 重确定性护栏（静态模式关闭音视频且 `requires_ffmpeg=False`、无故事页自动切回静音、跨界挂件禁用刚体位移自动改用安全动效、跨界挂件 × `living_3d` 撕裂冲突自动回退提示、气泡黄金窗协同提示、简称/故事字数与诱导词前置合规体检），并持久化 `design_blueprint.md`、`blueprint.json` 与定制版 `prompts.md`。
- **`prompts` 风格矩阵扩展与 `quick-video --mode story`（`toolkit/image_ops.py` / `toolkit/motion_ops.py` / `toolkit/cli.py`）**：
  - 保留原有 8 个风格预设并新增 `guofeng`、`minimal_elegant`、`cyber_edm`、`cute_healing`（共 12 个 `--style` 预设），同时支持 `--aesthetic`、`--craft`、`--composition`、`--pendant-layout`、`--bubble-layout`、`--story-mode`、`--has-reference` 精确组合；当 `craft == "render_3d"` 时动态补齐 `1b` 纯色幕独立 3D 主体提示词；
  - `quick-video` 新增 `--mode cover | story`：`story` 模式原生输出 `750×1250`（3:5）比例并预设低码率编码余量（`1150k / max 1300k`），确保叠加 `story-audio` 96kbps AAC 音轨后总码率稳定 `≤ 1600 kbps` 一次过审。
- **自动化测试套件扩展（`tests/test_blueprint.py`、`tests/test_validator_hardening.py`、`tests/test_motion_video_sync.py`、`tests/test_smoke.py`）**：
  - 覆盖 6×5 全组合（30 组）提示词与蓝图生成、参考图锁风与 A1 定妆门禁、跨界防撕裂矩阵、声音/静态联动护栏、7 类红线词与物理硬校验、`bubble-link-guide` / `bubble-breakout`、`1680×1740` 纯白展示板与零灵动岛像素回归、`quick-video --mode story` 混流回归及 `hb.py blueprint` / `prompts` CLI 端到端落盘。
- **直裁延续气泡破框引擎（`hb.py bubble-breakout`）**：
  - 将对齐的 `957×1278` 或 `1053×1746` 主前景（配合 `split-shaped --save-master-fg` 一键输出母版）按 `2×` 超采样投影到微信实机气泡坐标，在 `y=60` 顶内缘与 `y=324` 底内缘做平滑余弦渐隐衔接，自动清除中部禁区 `y=96..312`，严格保护外缘并避免硬切边，同时支持叠加可选顶部迷你徽章/底角饰件与同步导出 `750×384` 实机预览检验图。
- **气泡右侧黄金透明窗（`x=60%–97%`）+ 大全身统一透视 & 4 字短祝福构图法则**：
  - 基于真机像素测绘更新 `guide_cover_957x1278.png` 与 `hb.py prompts`：明确区分「中部重橙+祝福语遮挡区（`x=35%–60%`，`65–93%` 橙罩）」与「★ 右侧黄金透出窗（`x=60%–97%, y=36.8%–63.7%`，仅 `23–55%` 橙罩且无字遮挡）」，确立「**2026 大全身统一透视 + 气泡主题溢出破框法**」——保持主封面完整自然构图不缩水、不强行腰斩，借助右侧黄金窗与 `bubble-breakout` 上下有机溢出实现双端一致体验；配合 **4 字短祝福语**（气泡文本右界止于 `x≤372px`，将中线右侧 100% 留给微笑主角，实测零文字压脸）。
- **AI 生图防翻车三大铁律与提示词范式升级（`SKILL.md` / `references/prompt-playbook.md`）**：
  - 固化并落地「① 串行锚定原图参考确保跨端角色零走形」「② 气泡挂件零硬框悬空、有机轮廓贴合接缝与防裁切边距」「③ 俏皮风格书法字保真与闭合白腔清透防黏连」三大铁律。
- **Gate 1 默认全配极简上手（`SKILL.md`）**：
  - 确认主题/角色、封面简称（`≤8` 字）与祝福语且用户未指定精简项时，默认直出「快车道 A｜一键全配极致动静有声套」（破框主图+动态封面 MP4 + 三面/顶跨破框+24fps 同频挂件 ZIP + 直裁延续气泡破框 + 双幕无灵动岛有声封面故事 + 1:1 纯白 3 合 1 预览板 + 6 幕真机 `preview-flow` + Gate 2 零错体检 + 纯净 `dist/` 上传包）。

### Changed & Fixed（工作流重构、合规加固、1:1 UI 精准复刻与缺陷修复）
- **`SKILL.md` v2.1.0 重构**：新增核心原则第 7 条「跨 Agent 交互向导与蓝图驱动（先定调确认 + A1 定妆锚点，再一条龙闭环）」，重构阶段 1 为 2.1 弹窗向导 + Gate 1.5 总蓝图与 A1 定妆确认，明确脚本机检边界并完整保留阶段 2~5 全部破框裁切线、官方尺寸、审核红线、8 项视觉验收与纯净 `dist/` 打包。
- **合规硬拦截、5 处物理校验补漏与自证指南加固（`validator.py` / `review-rules.md` / `submission-checklist.md`）**：
  - 将文本合规词库扩展至 7 大类硬阻断红线（诱导引流、广告法绝对化与促销硬广、金融借贷/虚拟币、医美特效、烟酒营销、货币图样与涉赌博彩、封建迷信）+ 临界人工复核词，命中红线词直接阻断 `validate` 与 `package`；
  - 补齐 5 处物理校验漏点：`cover_video` 新增 3:4 宽高比校验、`story_image` 与 `logo` 补齐后缀与 `sRGB` 校验、`cover_pendant` 与 `cover_pendant_seq` 宽幅露方角升级为硬阻断、`story_video` 非 `44.1kHz` 采样率升级为硬阻断、缺失或无法解析 `ffprobe` 时阻断 MP4 放行；
  - 明确「脚本机检边界（不跑图像 OCR/二维码识别）vs 人工 8 项目检」职责，并补齐「提审账号名与实名不一致版权自证三件套（本人授本人版权授权书 + 个人原创声明 + 防伪水印身份证）」与「部分网页入口不直接收 `.psd` 时同步导出带图层面板截图/PDF」实战指引。
- **修复 `quick-video` 生成 3:5 故事视频横向拉伸与码率超标**：修复 `blueprint_ops.py` 与全配流在 Stage 3.3b 将 `750×1250`（3:5）封面故事图按封面 `1080×1440`（3:4）固定编码导致的 25% 画面畸变与混流后总码率超出 `1600 kbps` 的问题。
- **`references/prompt-playbook.md` & `README.md` & `manifest.json`**：补齐双轴正交提示词积木与参考图锁风写法，更新版本元数据至 `2.1.0`。
- **1:1 复刻 iOS 微信全套真机 UI（`toolkit/ui_procedural.py`、`preview_ops.py`、`flow_preview.py`）**：
  - **拆红包页**：浅色磨砂真机底栏、`#07C160` 4× 超采样原生微信双气泡角标、306px 哑光香槟金 `#EBCD9A` 立体「開」字按钮（移除冗余双线外环）、`#F35543` 珊瑚红弧盖与 `#FFF6E5` 暖白文字。
  - **聊天气泡**：2D 左实右透斜向橙色遮罩（`alpha = clip(1.27 - 0.98·nx - 0.10·ny, 0.23, 1.00)`）、真实 `114×134` 双色小红包图标、移除过期横分割线，精准对齐主封面 `y=36.8%–63.7%`。
  - **封面故事与折叠对比**：彻底移除 `render_story_scene`、`render_story_fold_compare_scene`、`guide_story_750x1250.png` 及全流程视频第 4–6 幕中的黑色灵动岛遮挡，实现无黑框全屏折叠（`top_offset=19.7%`, `arc=45.4%`）与下拉展开（`arc=76.1%`）真实还原。
  - **纯白商业 3 合 1 `suite_board.png` 与极简画廊 Showcase 重塑**：重绘为 `1680×1740` 纯白商业展板（左 `948×1572` 破框拆红包页、右上 `604×300` 悬浮双破框气泡、右下 `566×1208` 极窄银边真机无遮挡故事页）；并按顶级开源画廊风全面重做 `docs/showcase/` 全部 7 项素材（去除硬编码 PPT 顶栏、胶囊标与多层灰框套娃，新增 `story_fold_compare.jpg`，基于 2027 羊年与右窗联动示范重排 `README.md`）。
- **测试套件扩展**：在 `tests/test_smoke.py` 新增 `bubble-link-guide` / `bubble_linked`、`bubble-breakout` 直裁延续双破框、1680×1740 纯白展示板与零灵动岛像素回归单测（全套 61 项单测全部通过）。

## [2.0.0] - 2026-12-05

围绕「**真破框、无缝跨界联动、非刚体动效、同频视频循环、6 风格卡点音效**」五大核心体验完成大版本升级，彻底告别「既不像普通封面、又不像异形封面」的半吊子效果与硬裁切穿帮。

### Added（新增特性）
- **封面 + 挂件无缝跨界图层接力（`split-shaped` 全面升级）**：
  - 支持 AI 原图（纯黑/纯白/蓝绿幕/透明 PNG）自动抠图（`--bg-mode auto`），不再要求提前手动抠透明底。
  - 新增 `--layout top_relay | full_wrap` 与 `--protrude-ratio`（如 `0.30~0.45`）：支持「**挂件显示上半破框 + 封面延续下半**」（如大蛋糕/探头角色跨骑 `y=114`）以及「**顶 + 左右三面跨界连体包裹**」（祥云/羽翼/飘带跨 `x=48 / x=1005` 延续进主封面）。
  - 新增 `--seam-feather`（默认 `36px`，左右侧自动限幅 `≤32px` 防虚化出卡片外），在禁区外缘采用 `smoothstep` 平滑羽化交接给像素对齐的主封面，实现零接缝、零硬切线、零禁区越界。
  - 支持在 `split-shaped` 中一步叠加 `--corner` / `--side` 与 `--bubble-src` / `--bubble-out`；自动检测下半部是否进入 `y=250..465` 白色昵称区，并对红盖底区（`y≥1202`）跨界发出 `lower_flap_relay_warning` 预警，同时输出动效防撕裂建议。
- **Gate 1 双轨分流工作流（`SKILL.md`）**：
  - 新增 **快车道 A（一键全套极致动态异形）** 与 **定制路线 B（分步逐项自选）**，用户可按需单独决定主封面、封面挂件、气泡挂件与封面故事/音效是否制作及具体样式。
- **非刚体动态挂件 & 封面挂件同频同步（`sync-motion` / `animate-pendant`）**：
  - `animate-pendant` 新增 `ribbon_wave`（底边锚定 `y=114` 柔波飘动，破框不缩水、接缝不撕裂）与 `halo_breath`（零缩水轮廓呼吸流光）；移除旧刚体动效的 `pre_scale` 缩水，改为幅度限幅并补齐禁区边线羽化；`pack-sequence` 支持多档色数自适应压控（`192→128→96→64`）。
  - 新增 `hb.py sync-motion` 子命令，让主封面动态视频 MP4 与 24fps 动态挂件 ZIP 共享严格一致的帧数与循环周期，实现同相位联动。
- **视频无缝循环与顶部文字保护（`transcode-video` / `quick-video`）**：
  - `transcode-video` 保留合规 `≤30fps` 高帧率（不再硬压 24fps），新增 `--loop-mode cut | crossfade | pingpong | auto` 无缝闭环导出。
  - `quick-video` 新增 `protect_top_text=True`（自动衰减 `y=250..465` 白色昵称/祝福语区特效亮度，含金箔爆发模式），并将内部临时帧管道从有损 JPEG 升级为无损 PNG。
- **6 风格零版权配乐 + 自动切镜卡点 + 响度标准化（`story-audio` / `mux-audio`）**：
  - 配乐风格由 3 种扩展至 6 种（新增 `sweet_musicbox` F 大调清甜八音盒、`guochao_drum` A 小调国潮大鼓、`cyber_groove` C 小调赛博电子律动），并升级立体声暖铺底与平滑淡入淡出。
  - 新增 `--cues "0.6:whoosh,1.8:pop,3.5:chime"` 多时间点多音色卡点（`pop / whoosh / chime / sparkle`）与 `--auto-cues` 自动切镜检测；默认接入 EBU R128 响度标准化（`-14 LUFS / -1.0 dBTP`，失败自动回退）与 `≤1600 kbps` 码率自适应重试。

### Fixed（针对性问题修复）
- **根治「扁平顶饰假破框」与「气泡图标拦腰截半」**：修复 `prep-pendant` 在 `top_center` 下对宽扁顶饰缩在 `y=114` 以内未探出的几何缺陷（放宽宽限至 `880px`，采用 30 分位贴合算法）；统一气泡挂件跨骑 `y=60`，并将自动半身裁切阈值从 `1.15` 提高至 `1.65`，避免 4:5 紧凑图标被拦腰切平。
- **补齐「真破框」与「底缘水平一刀切」双硬门禁**：`validate` 与导出链路新增 `check_pendant_breakout_effect`（封面须框外 `≥8%` 且探出 `≥18px`，气泡须框外 `≥10%` 且探出 `≥14px`，动态序列帧抽样全检）；`_detect_raw_input_edge_clipping` 与 `check_pendant_clipping_defect` 补齐底边硬截断检测并升级为硬阻断，杜绝手工 `im.crop()` 盲裁导致的一刀切挂件混过体检。
- **修复模块化拼装包角拉飞与顶冠悬空误报**：`assemble-pendant` 改为将 L 形包角直接锚定卡片顶角 `(48, 114) / (1005, 114)`（不再被高顶冠拉飞悬空）；`check_pendant_top_seating` 优先按中央顶冠主跨判定压边，消除「高顶冠 + L 形包角」组合的假悬空误报。
- **目录交叉体检去误报 & Pillow 13 兼容**：`validate` 目录扫描自动识别左右侧与挂件联动的主封面，消除误导性贴边告警；清理 `flow_preview.py` 与 `ui_procedural.py` 全部 Pillow 13 弃用警告并统一顶角坐标为 `(48, 114)`。
- **新增 33 项专项回归单测**：新增 `tests/test_breakout_pendant.py`、`tests/test_motion_video_sync.py`、`tests/test_audio_upgrade.py`，全套 52 项回归单测全部通过。

## [1.5.1] - 2026-12-04

### Security & Documentation
- **文档只读安全边界加固**：移除 `SKILL.md`、`README.md` 与 `CONTRIBUTING.md` 中的提权安装命令示例，明确本工具仅执行只读环境检测、系统依赖由用户自行准备。
- **防软链接清理测试与版本同步**：完善 `dist/` 清理旧托管文件的防软链接保护单测并同步发行版本至 `v1.5.1`。

## [1.5.0] - 2026-12-04

### Added & Changed
- **模块化 1:1 零畸变拼装与防裁切延展**：新增 `assemble-pendant` 子命令，支持用独立顶冠、实心 L 形转角与侧边单元按 1:1 等比拼装 `1053×1746` 封面挂件与独立饱满气泡挂件，消除压扁变形与顶边黑缝；`export-cover` 与 `export-story` 新增 `--fit-mode auto` 边缘检测无裁切无缝延展；`SKILL.md` 新增生图前强制裁切线与正常造型约束。
- **官方审核红线与封面故事防诱导校验**：新增 [references/review-rules.md](references/review-rules.md) 官方审核规范与平台设定全手册；`validate` 与 `package` 新增封面简称（`≤ 8` 字）、封面故事素材总数（`≤ 5` 个）、故事描述（`≤ 40` 字）及诱导/引流风险词校验，并在文档与提审清单中如实标注 PSD 原创证明实测进度（个人定制已实测通过，付费定制测试中）。
- **纯上传专用 6 槽位 `dist/` 打包与安全加固**：`package` 默认按 `--prefer dynamic` 自动去重（防止网页误传静态重复稿），将《提审操作清单.md》外置至 `dist/` 目录外侧，并在清理 `dist/` 内旧托管文件时显式跳过符号链接（防软链接越界删除）。

## [1.4.2] - 2026-11-30

### Security & Packaging
- **加固挂件 ZIP 安全解压（`toolkit/zip_safety.py`）**：新增 `safe_extract_zip` 与 `validate_zip_archive`，在解压与校验用户提供的动态挂件 ZIP 前逐项拦截绝对路径、`..` 路径穿越段、Windows 反斜杠/盘符、符号链接/特殊设备文件与目标目录越界，并移除 `toolkit/preview_ops.py` 与 `toolkit/flow_preview.py` 中全部 `extractall` 调用。
- **补齐负向安全测试用例**：在 `tests/test_smoke.py` 新增 `test_safe_extract_zip_rejects_malicious_archives`，端到端验证绝对路径、路径穿越与符号链接 ZIP 在 `safe_extract_zip`、`render_animated_open_preview_gif`、`render_full_flow_preview_mp4` 及 `validate_asset` 中均被安全阻断。
- **同步锁定贡献文档版本**：更新 `CONTRIBUTING.md` 中的 Python 版本要求、克隆分支标签（`v1.4.2`）及精确测试依赖版本号。

## [1.4.1] - 2026-11-30

### Changed & Fixed
- **100% 原创纯代码 1:1 模拟预览 UI（`toolkit/ui_procedural.py`）**：彻底移除 `assets/masks/` 下第三方官方衍生遮罩图，改由 Pillow + NumPy 按数学几何坐标原创绘制拆红包底栏弧线、「開」字圆币、聊天气泡渐变覆盖层与封面故事底栏渐变，全仓代码与资源可完整按 MIT 协议分发。
- **锁定精确依赖与发行版本**：将 `requirements.txt` 与 `scripts/hb.py` 的核心依赖固定为 `pillow==11.3.0`、`numpy==2.2.6`（Python `>= 3.10`），并将 `README.md` 中的仓库克隆指令锁定至发行标签 `v1.4.1`。
- **发布包文档对齐**：在发布包内补齐 `CONTRIBUTING.md` 并确保包内文档引用的全部相对路径均存在于发行包内。

## [1.4.0] - 2026-11-29

### Added
- **6 幕全流程手机实机高清演示引擎（`preview-flow` & `preview --flow-mp4-out`）**：无需上传微信红包封面开放平台，本地直接渲染完整的真机体验视频（聊天气泡弹出 → 拆红包动态封面与 24fps 挂件 → 3D「開」字旋转与上下裂开 → 详情页半折叠静音预播 → 下拉全屏有声故事并帧级同步出声 → 平滑回弹）。
  - 支持 `--source-dir` 自动嗅探 `build/` / `dist/` 全套素材，支持 `--preset review | showcase`、`--frame screen | iphone`（钛金属 iPhone 机模棚拍框）、`--chat-theme light | dark` 及轻量点击/滑动手势提示（`--no-touch` 可关闭）。
- **Studio-Grade iPhone / 微信 UI 精修**：引入系统 `PingFang SC`（Regular / Medium / Semibold）与 `DIN Alternate Bold` 金额字体，4× 超采样原生微信图标与状态栏、气泡角标无缝渐变重绘、iOS 高斯磨砂遮罩、卡片悬浮环境阴影及详情页香槟金弧线描边。
- **README 展示升级**：新增 `docs/showcase/full_flow_preview.gif`（480×854 高清调色板优化）与 `docs/showcase/full_flow_preview.mp4`（1080×1920 钛金属机模有声成片）。

### Removed & Refactored
- 移除早期占位样例目录 `examples/demo-spring-2027/`，并将 `tests/test_smoke.py` 与 `.github/workflows/ci.yml` 全面重构为临时夹具自包含测试，保持仓库纯净零冗余。

## [1.3.0] - 2026-11-29

围绕「玄门有鲤扭蛋机」实战创作沉淀，拆分落地 **两大独立核心更新点**：

### 更新点一：通用 3D 立体质感/光效升级与独立主体整机弹性动效（2D 流程完全隔离不受影响）
- **纯蓝/绿幕光学抠图（`chroma_blue` / `chroma_green`）**：`cutout_solid_background` 与 `prep-pendant` 新增高保真色键抠图，采用边界漫水填充保护主体内部高光 + 仅边缘带光学去溢色（despill），并在 `auto` 模式下自动识别纯蓝/绿棚拍背景。
- **通用 3D 实时立体光效与整机弹性动效引擎（`living-cover` + `quick-video --preset studio_3d_sweep`）**：适用于一切 3D 题材（潮玩盲盒、产品礼盒、金属玉雕、赛博机甲、装置机台）：
  - `living-cover` 支持 `wiggle_bounce` / `float_breath` / `excited_shimmy` / `swing_hop` 弹性动效，并注入**实时 3D 定向轮廓光（`--lighting warm_gold|studio_rim|cyber_neon|dreamy_halo|none`）、亮度加权表面扫光、前景遮挡式背后体积光与 2.5D 背景景深视差**，支持 `--static-out` 同步导出第 0 帧端正对齐的静态封面；
  - `quick-video` 新增 `studio_3d_sweep` 预设，支持单图 3D 封面一键补充棚拍扫光与双侧轮廓泛光。
- **通用 3D 棚拍范式 & 三点布光词库（`studio_3d` / `dreamy_3d`）**：新增 `prompts --style studio_3d` 与通用 3D 五大材质光追词库，沉淀「三点布光公式 + 3D 防翻车五条铁律」（显式标注仅 3D 风格适用，2D 客户流程零侵入）。

### 更新点二：封面故事原创零版权配乐/卡点音效与微信音频合规链路
- **零版权原创故事配乐与帧级卡点合成器（`story-audio`）**：内置纯 NumPy 物理建模/泛音合成器（`guofeng_lucky` / `festive_pop` / `cinematic_chime`），支持 `--beats-every-frames` / `--bpm` 精准帧级卡点滴答与 `--pop-at` 开盒爆音，按移动端外放响度（`-14 dBFS RMS`）母带处理并自动混入故事视频。
- **微信 44.1 kHz AAC-LC 无损混流与码率护栏（`mux-audio`）**：支持任意外部配乐（`.wav/.mp3/.m4a`）无损复制视频流混入故事 MP4，强制导出微信最稳的 **`44.1 kHz` 立体声 `AAC-LC` + `-movflags +faststart` + `-brand mp42`**，并自动预算控制总码率 `≤ 1600 kbps`；`transcode-video` 同步升级为 `cover` 默认静音、`story` 默认保留 `44.1 kHz` 音轨。
- **音视频全流硬体检与实机音频避坑清单（`validate` / `package`）**：`ffprobe` 升级检测音频流，`cover_video` 含音轨触发冗余警告，`story_video` 校验 `AAC` 编码与 `44.1 kHz` 采样率；提审清单自动附加「关闭物理静音键下拉点小喇叭」及「先发视频号再『从视频号添加』绑定（最稳有声方案）」实机指南。

## [1.2.0] - 2026-11-28

### Added
- **Universal Pendant Cutout & Layout (`prep-pendant`)**: Pillow>=10-safe black/white/edge auto background removal, `wings_wrap` anti-bare-corner layout with automatic `y=342` top-edge feathering, and clamped `bubble_top` layout.
- **High-Impact Pure-Script Motion (Zero AE / Zero Paid Video Model)**:
  - `animate-pendant` adds `wing_flap` (non-rigid mesh wing flapping), procedural `firework_burst` (`none` + `--static-out` dual output for 3-sided full-width silk fireworks), and `gold_explosion` (3D out-of-frame gold foil burst).
  - `quick-video` adds `burst_gold`, rock-steady full-screen `firework_blast` with subject relighting, and `angel_radiance` volumetric light rays.
- **5 High-Impact Prompt Playbook Styles**: `packaging`, `obsidian_gold`, `peek_interact`, `night_firework`, and `angel_wings`.
- **1080p MP4 Live Preview & 2.4× Bubble Loupe**: Added `--mp4-out` to `preview`, fixed transparent outer-glow backdrop compositing, and added zoomed bubble-pendant inspection panel to the 4-in-1 board.
- **Stricter QA Validation Gates**: Added automated bare-corner warnings and hard-blocking checks for severed edges or unremoved background blocks in pendants.
- **Open-Source Readiness**: Added MIT `LICENSE`, third-party `NOTICE`, `CHANGELOG.md`, `CONTRIBUTING.md`, GitHub issue templates, CLI `--version`, smoke test suite (`tests/`), and GitHub Actions CI.

### Changed
- Calibrated 2026 official open-packet coordinates (`y=98.4%` / `1258px` "開" button center, top text band `y=250~465`, and top corner markers).
- Streamlined `README.md` into a visual-first showcase landing page with direct Agent prompt usage.

## [1.1.0] - 2026-11-27

### Added
- Unified CLI entry point `scripts/hb.py` (PEP 723 zero-setup `uv run`) backed by modular `toolkit/` package (`specs`, `image_ops`, `motion_ops`, `preview_ops`, `validator`, `cli`).
- Official 2026 1:1 UI masks (`assets/masks/`) and alignment guides (`assets/guides/`).
- Full-modality workflow supporting static cover, shaped cover/bubble pendants, 24fps animated pendant ZIP (`animate-pendant`, `pack-sequence`), FFmpeg compliant video transcoding (`transcode-video`), and quick static-to-video generation (`quick-video`).
- 9-modality `validate` preflight scanner and one-click `package` builder for clean `dist/` submission bundles and upload checklists.

### Removed
- Superseded v0 standalone scripts in favor of unified `scripts/hb.py` CLI.

## [1.0.0] - 2026-11-27

### Added
- Initial release of 三看·微信红包封面助手 (`sankan-wx-redcover`) Agent Skill, reference specifications, and `examples/demo-spring-2027` end-to-end sample.
