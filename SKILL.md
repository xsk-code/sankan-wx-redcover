---
name: sankan-wx-redcover
version: 2.1.0
description: 三看·微信红包封面助手 2.1。内置跨 Agent/跨模型渐进式弹窗创作向导（审美气质×画面工艺双轴分类、动静/声音、参考图锁风、主图/破框挂件/气泡/故事/防撕裂动效一步步确认并落盘蓝图），先出 A1 效果图定妆，再一条龙完成不压脸、不露角破框合成、零 AE 动效、原创配乐、1:1 iOS 实机预览、物理与文本红线硬体检与纯净 dist 上传包。
---

# 三看·微信红包封面助手

> 作者：三看玩点AI ｜ 版本：V2.1.0（跨 Agent 交互式弹窗创作向导 / 审美气质×画面工艺双轴正交体系 / 参考图锁风 A1 定妆闭环 / 1:1 iOS 真机 UI 精准复刻 / 气泡右侧黄金窗直裁延续破框 / 24fps 非刚体同频动态 / 无黑框双幕有声故事）

本 Skill 面向 **微信红包封面开放平台（`cover.weixin.qq.com`）**，内置基于公开像素规范与纯代码原创绘制的 **1:1 模拟预览 UI、精确像素禁区坐标与 2.1 防撕裂创作蓝图引擎**，通过统一入口 `uv run scripts/hb.py <子命令>` 完成从交互式定调、创意提示词到提审交付包的全闭环。

---

## 核心原则（执行前必读）

1. **生成目录与纯净上传目录严格物理隔离**：所有生成素材、中间静帧（如用来转动态序列帧/视频的静态原图）保存在 `<工作目录>/build/`，所有预览渲染（含叠加微信红底弧线、「开」按钮、气泡外框的看板与演示视频）以 `build/` 为源并只允许写入 `preview/`。待上传目录 `dist/` 为**纯上传成品专用目录**，仅存放最终需要上传至开放平台网页的最多 6 类纯净成品文件（`01_主封面`、`02_封面挂件`、`03_气泡挂件`、`04_封面故事`、`05_品牌Logo`、`06_证明材料`），默认自动按「动态优先于静态」去重并将《提审操作清单.md》生成在 `dist/` 外侧——**绝对禁止**将预览图、静态替代重复文件或清单文档混入 `dist/`，避免网页上传时误选静态图导致审核锁定。
2. **不锁死单一画图/视频模型**：无论用户使用 GPT Image、Gemini、即梦、Midjourney、可灵、Rive、AE 还是手绘原图，均可从对应阶段直接切入。
3. **先过门禁再交付**：打包提审前必须通过 `uv run scripts/hb.py validate <素材目录> --short-name <简称>`（`all_passed: true`）；存在任意错误项时阻断打包并给出修复命令。
4. **2D 与 3D 路径互不干扰**：`dreamy_3d` 与 `living-cover` 仅用于显式需要「3D 立体质感 / 整机弹性扭摆」的风格；常规 2D 扁平/工笔/插画/像素/剪纸封面仍走标准流程，画风不受任何影响。
5. **先定裁切线再生图（禁止先画满再硬裁/压扁）**：调用任何画图模型前，必须先把下表「官方裁切线与安全区内边距」写入 Prompt 与构图规划，确保**所有独立图案在原图阶段就处于合法范围内、呈 1:1 自然正常造型且轮廓 100% 完整闭合**——严禁靠后期压扁变形（`>1.15×`）或一刀切半来凑尺寸。
6. **内容合规前置拦截（先过官方红线再生成/提审）**：生成与审片全链路严格遵守 [review-rules.md](references/review-rules.md)——**封面故事素材严禁出现截屏、鼠标手/光标、播放按钮、进度条、指引箭头、假按钮等诱导用户操作的元素**；全套素材严禁二维码、小程序码、条形码、联系方式、商品实物直拍硬广、促销广告词及未授权第三方版权/肖像元素。
7. **跨 Agent 交互向导与蓝图驱动（先定调确认 + A1 定妆锚点，再一条龙闭环）**：新创意或自带参考图起步时，必须先按 [creation-wizard.md](references/creation-wizard.md) 完成 4~5 轮交互确认（具备弹窗能力用原生弹窗，纯文本端降级为编号选项卡），通过 `hb.py blueprint` 将配置固化为 `design_blueprint.md` / `blueprint.json` 并过防撕裂校验；**先生成 1 张 A1 主视觉定妆图给用户确认风格效果**，定型后锁定锚点再一条龙完成其余出图、工程合成、实机预览、体检与打包。

---

## 前置依赖与工具准备（按需预装）

| 依赖 / 工具 | 必须程度 | 用途说明（哪些功能会用到） | 缺省表现 / 替代方案 |
| :--- | :---: | :--- | :--- |
| **Python `>= 3.10`** | 必需 | 运行 `scripts/hb.py` 与 `toolkit/` 全部本地能力 | 系统无 Python 时需先安装 |
| **`uv`**（推荐） | 推荐 | 自动读取 `scripts/hb.py` 内联 PEP 723 声明并安装 `pillow==11.3.0` + `numpy==2.2.6`，零手动配虚拟环境 | 未装 `uv` 时可执行 `pip install -r requirements.txt` 后用 `python3 scripts/hb.py` |
| **`ffmpeg`（含自带 `ffprobe`）** | 音视频必需 | **需要用到**：`quick-video`、`living-cover`、`transcode-video`、`story-audio` 混流至 MP4 / 导出 `.m4a`、`mux-audio`、`preview --mp4-out`、`validate` 校验 MP4 视频/音轨流<br>**无需安装**：静态封面/挂件/故事图、24fps 动态挂件 ZIP（`animate-pendant`/`pack-sequence`）、静态看板与 GIF 预览、`story-audio` 导出纯 `.wav` | 未装时所有静态图、挂件 ZIP 与 `.wav` 纯音频合成仍可正常使用；视频导出与混流命令会提示先安装 `ffmpeg` |
| **中文字体** | 看板必需 | `guides` 安全区垫图与 `preview` 实机看板中文字渲染 | macOS / Windows 系统自带；Linux 建议预装 `fonts-noto-cjk` |
| **`imagequant`**（可选） | 可选 | `export-pendant` / `animate-pendant` 高质量 PNG 调色板量化 | 未装时自动平滑回退到 Pillow 内置 `FASTOCTREE`，无需编译环境 |

> **环境准备与权限边界**：本 Skill **仅执行只读环境检测**，严禁宿主 AI 自动执行提权安装命令或系统级软件包安装操作。若检测到缺少 `uv`、`ffmpeg` 或中文字体，请提示用户由其本人按下方指引自行准备后重试：
> - **macOS**：用户可自行通过 Homebrew 安装（如 `brew install uv ffmpeg`）或从官方渠道下载
> - **Windows**：用户可自行通过 winget 安装（如 `winget install astral-sh.uv Gyan.FFmpeg`）或从官方渠道下载
> - **Linux（Ubuntu / Debian 等）**：用户可自行通过系统包管理器或官方免提权二进制包准备 `uv`、`ffmpeg` 与 `fonts-noto-cjk` 中文字体

```bash
# 环境只读检测（本 Skill 仅检测是否就绪，不自动提权安装）
uv --version && ffmpeg -version | head -n 1 && ffprobe -version | head -n 1
```

---

## 五段式标准工作流

根据用户手头素材从对应阶段切入（已有成品原图/视频可直接切入阶段 3；新创意或提供参考图按阶段 1 交互向导推进）：

### 阶段 1：2.1 跨 Agent 交互式弹窗向导与蓝图落盘（Gate 1）

完整题库、双轨分支、热风格组合表与防撕裂约束见 [creation-wizard.md](references/creation-wizard.md)。**交互规范**：具备原生弹窗工具（如 `ask_question` / `AskUserQuestion`）的 Agent **必须优先调用原生弹窗**（推荐项置顶）；纯文本/轻量 Agent **自动降级为编号选项卡**（支持回复数字或“全按推荐”）。

1. **Step 0｜起点侦测、参考素材接管与主体身份**
   - 确认起步方式：`从零创意共创（推荐）` / `自带参考图·IP照·Logo锁风` / `已有成品原图直接加工（直切阶段 3）` / `老手极速一键全配（跳过逐项询问直接全配动静有声套）`；
   - 确认主体类型（`personal` 个人创作者 vs `enterprise` 企业认证主体，前置规避个人跳转/假按钮雷区）、主题/主角描述、封面简称（`≤ 8` 字）与祝福语；若提供参考图，直接收入 `--reference`。
2. **Step 1｜核心四维定调（双轴正交风格 × 动静 × 声音）**
   - **轴 A｜审美气质（6 项互斥）**：`guofeng`（东方国风）/ `minimal_elegant`（极简素雅）/ `cyber_edm`（潮流电音·赛博狂欢）/ `cute_healing`（萌趣治愈）/ `luxury_dark_gold`（奢华暗金·史诗光影）/ `playful_creative`（趣味脑洞·创意互动）*(有参考图时首位提供 `reference_lock` 锁风)*；
   - **轴 B｜画面工艺（5 项互斥）**：`illustration_2d`（2D 插画·国画）/ `render_3d`（3D 立体渲染）/ `physical_craft`（实体手工工艺）/ `pixel_typography`（像素复古·平面排版）/ `photography`（实拍写真·艺术摄影）*(有参考图时可沿用原工艺)*；
   - **轴 C｜动静形态**：`full_dynamic`（全动态高冲击）/ `light_dynamic`（轻动态优雅）/ `static_pure`（纯粹静态素雅）/ `living_3d`（3D 整机弹性活起来）；
   - **轴 D｜声音方案**：`auto_synth`（零版权原创配乐+卡点）/ `custom_audio`（外部无版权音频混流）/ `silent`（静音）。*明确提示：主封面拆红包页强制静音，声音仅在下拉封面故事播放。*
3. **Step 2｜视觉结构与破框摆放**
   - **主图构图**：`golden_window`（双端满幅黄金窗）/ `open_button_interact`（借位「開」按钮机关）/ `minimal_zen`（极简留白）/ `calligraphy_hero`（手写艺术字+主体）；
   - **封面挂件摆放**：`top_relay`（顶部跨界连体）/ `three_sided_modular`（三面 1:1 模块拼装）/ `full_wrap_relay`（顶+左右连体包裹）/ `top_center`（顶部跨坐扒边）/ `wings_wrap`（对称双翼包角）/ `firework_burst`（暗夜程序化真烟花）/ `none`（纯净不做挂件）；
   - **气泡挂件**：`breakout_dual`（直裁延续双破框）/ `link_guide`（导图生长联动）/ `top_badge`（顶部迷你徽章）/ `through`（上下贯通）/ `wrap_pair`（上下双配件）/ `none`（不做）。
4. **Step 3｜封面故事与防撕裂动效/配乐细选（智能裁剪，跳过无关问题）**
   - 确认故事形态（`dual_scene_video` / `dual_scene_image` / `brand_story_video` / `gallery_images` / `none`）；非纯静态时，按前序挂件布局**仅列出防撕裂白名单动效**供微调，并确认配乐曲风。
5. **Step 4｜蓝图编译落盘 + Gate 1.5 总蓝图与 A1 效果图定妆确认**

```bash
# 可选：打印 2.1 交互向导全部结构化选项树与防撕裂白名单
uv run scripts/hb.py blueprint --list-options

# 向导收口后必跑：生成防撕裂总蓝图 + 定制提示词（持久化防切换模型丢失参数）
uv run scripts/hb.py blueprint \
  --mascot "<主体/角色与动作描述>" \
  --theme "<节日或品牌主题>" \
  --short-name "<封面简称≤8字>" \
  --greeting "恭喜发财，大吉大利" \
  --entity personal \
  --aesthetic guofeng --craft illustration_2d \
  --motion-tier full_dynamic --audio-mode auto_synth \
  --composition golden_window --pendant-layout top_relay \
  --bubble-layout breakout_dual --story-mode dual_scene_video \
  --work-dir <工作目录>
```
- **Gate 1.5｜先确认总蓝图 → 再出 A1 主视觉效果图定妆**：向用户展示生成的《创作总蓝图》（含自动防撕裂纠偏与前置合规提醒），确认后**先结合用户参考图只出 1 张核心主视觉图 A1**给用户确认风格；用户点头后再锁定 A1 为强制视觉参考图，串行出图并一条龙执行阶段 3~5。
- **资质与证明材料底线**：个人主体须满足公众号/视频号有效粉 `≥100` 或绑定表情下载 `≥200`；企业主体须完成微信认证并支持封面故事原生跳转；涉及注册商标、真人肖像、外文/少数民族文字、第三方 IP 或配乐时授权有效期须覆盖提审后 `≥6` 个月；原创 PSD 源文件在个人定制红包封面已实测过审（付费定制测试中），且因网页部分入口仅支持图片/PDF，须同步导出带完整图层面板的截图或 PDF；若提审账号名与实名不一致，务必备齐「本人授本人版权授权书 + 个人原创声明 + 防伪水印身份证」三件套；审核通常 `1~3` 个工作日，**同一主体同时最多 3 个在审（其余存草稿）**，通过后锁定。详见 [review-rules.md](references/review-rules.md) 与 [submission-checklist.md](references/submission-checklist.md)。

---

### 阶段 2：安全区垫图与防 UI 污染分层提示词

生成前先读 [review-rules.md](references/review-rules.md)、[wechat-spec.md](references/wechat-spec.md) 与 [prompt-playbook.md](references/prompt-playbook.md)，按需调用（已运行 `hb.py blueprint --work-dir` 时会自动生成定制版 `prompts.md`）：

```bash
# 可选：导出 4 张官方像素级安全区对位参考垫图（含主封面气泡右透窗与封面故事五段式参考线）
uv run scripts/hb.py guides --out-dir <工作目录>/guides

# 独立生成全套防 UI 污染、防露方角分层提示词（支持 12 种风格预设 + 2.1 双轴参数）
# --style: standard | guofeng | minimal_elegant | cyber_edm | cute_healing | packaging | obsidian_gold | peek_interact | night_firework | angel_wings | dreamy_3d | studio_3d
uv run scripts/hb.py prompts \
  --mascot "<主体/角色与动作描述>" \
  --theme "<节日或品牌主题>" \
  --style guofeng \
  --aesthetic guofeng --craft illustration_2d \
  --composition golden_window --pendant-layout top_relay \
  --bubble-layout breakout_dual --story-mode dual_scene_video \
  --save <工作目录>/prompts.md
```
- **【仅 3D 立体风格适用 · 静帧双方案择优闸门】**（2D 扁平/工笔/插画/像素等风格跳过本条，不受影响）：制作 3D 机台/潮玩封面时，先用 AI 光追（Octane/C4D 质感）并行出 **2 版不同结构静帧**择优定型，再进动效流水线——切勿用纯代码 WebGL 低模硬建模替代光追质感，也勿把实体做成瘦长圆柱或单调平色块（详见 [prompt-playbook.md](references/prompt-playbook.md)「3D 立体质感防翻车 5 条铁律」）。

#### 生图前强制裁切线与正常造型约束（Agent 执行生图必读）

| 素材类型 | 合法图案可编辑边界（裁切线内） | 正常造型与防裁切硬约束 |
| :--- | :--- | :--- |
| **主封面 (`957×1278`)** | 前景图案收在 `x=76..881, y=468..1088`；顶部 `y=0..468` 保持净面衬白字；**右侧黄金透出窗 `x=60%–97%, y=36.8%–63.7%`** 仅 `23%–55%` 极薄橙罩且无字遮挡（而中部 `x=35%–60%` 仍有 `65%–93%` 重橙+祝福语遮挡）；上下 `y=30.6%–36.8%` 与 `63.7%–69.9%` 为直裁延续接力带 | 底纹铺满四边不留白，**严禁在左右边缘出现半朵云/半只角**；非 3:4 原图自动走 `--fit-mode auto` 无裁切延展；建议将主角头脸/道具或「主体右偏面朝左、左手左伸」的重心布局于 `x=56%–95%, y=37%–64%`，实现拆红包与聊天气泡双端一图通吃 |
| **封面挂件 (`1053×1746`)** | 外框安全边距 `x=8..1045, y=8..1738`；中央禁区 `x=96..957, y=342..1650` (`Alpha=0`)；**单侧合法通道最大仅 `86px` (`x=8..94` / `x=959..1045`)** | 1. **跨界连体主体首选 `split-shaped --save-master-fg` 图层接力**：底图只画纯净背景（不重复画同一主角），前景自动去背并按 `--protrude-ratio` 跨骑 `y=114`、越过 `y=342` 前自动平滑羽化交接给主封面，同步保留 `1053×1746` 前景母版供 `bubble-breakout` 一键提取气泡双破框；<br>2. **独立三面外框/祥云/花边首选 `assemble-pendant` 模块化 1:1 拼装**，顶饰向上探出 `y=114` 达 `40–90px`，包角满包 `(48,114)` 与 `(1005,114)`；<br>3. **严禁对挂件原图做手工 `im.crop()` 切主体**（去右下角水印只能局部抹黑/白块，完整图交给脚本自动抠图裁边；否则底缘水平一刀切会被 `assemble-pendant` 与 `validate` 双重阻断）；<br>4. 若画整框必须用 `9:16` 细边（单侧 `≤8.5%`，形变 `≤1.15×`）；**带蜡烛/火焰/光晕的黑底元件用 `--bg-mode auto` 或 `black`**（防光晕留黑斑），仅无光晕的纯硬边实心插画才用 `--bg-mode edge` |
| **气泡挂件 (`480×384`)** | 顶部可编辑带 `x=14..466, y=4..95`（跨顶边 `y=60`）与底部可编辑带 `x=14..466, y=312..380`（跨底边 `y=324`）；中部 `y=96..312` 禁区 `Alpha=0`；在 `750×384` 气泡画布中置于 `(258,0)`，右界内缩 `12px` 不可右破框 | 1. **直裁延续双破框首选（`hb.py bubble-breakout`）**：直接把对齐的 `957×1278` 或 `1053×1746` 主前景（来自 `split-shaped --save-master-fg`）按 2× 实机坐标投影到气泡，在 `y=60`/`y=324` 内侧做余弦渐隐衔接，自动提取顶/底延续元素破框并叠加可选 `--top-overlay`/`--bottom-overlay`（严禁另画重复小主角）；<br>2. **导图生长联动（`bubble-link-guide` + `--layout bubble_linked`）**：对齐主封面右透窗坐标，顺主图元素向上下生长破框；<br>3. **上下贯通（`--layout bubble_through`）** / **双配件（`--layout bubble_wrap --bottom`）** / **顶部单饰（`--layout bubble_top`）**：按需选 1:1/4:5 完整独立图，**严禁从宽幅三面挂件顶缘硬截扁条** |
| **封面故事 (`750×1250`)** | 无黑框全屏双幕五段式：`0–19.7%` 下拉顶幕彩蛋（未下拉藏出屏顶）、`19.7–28.0%` 未下拉顶部留白过渡带、`28.0–72.0%` 未下拉首屏主舞台（推荐**头顶 `26–30%`** / **眼嘴 `32–48%`**）、`72.0–78.7%` 未下拉弧底与 `⌄` 胶囊区、`78.7–100%` 下拉底幕展开（`88–95%` 居中简称）；前景收在 `x=60..690` | 顶部预留 20% 绚丽天空/飞檐/云霞彩蛋，头顶压在 `26–30%` 防未下拉时贴死屏幕上沿（实机与预览均全屏展示，**无顶部黑框/灵动岛遮挡**），眼嘴稳居 `32–48%` 防被 `⌄` 胶囊遮挡；非 3:5 原图自动走 `--fit-mode auto` 延展防裁切；**严禁出现截屏、鼠标手/光标、播放按钮、进度条、指引箭头、假按钮、二维码及诱导点击/关注文案** |

#### 2026 双端饱满「大全身统一透视 + 气泡主题溢出破框法」与 AI 防翻车三大铁律（v2.1 实战沉淀）

> **核心物理真相**：老版微信气泡曾将整张封面大幅缩小并镜像摆放，而 **2026 现行微信实机气泡将 `957×1278` 主封面按 `97.7%` 宽等比铺开，纵向仅截取中段 `26.9%` 高度（`y = 36.8%–63.7%`）**。**切忌**为迁就气泡把全身缩成小人，也**切忌**把人物拦腰截半再硬拼底座！正确解法是让主图与气泡各司其职、强强联动：
> - **主封面完整满幅第一（单一统一透视 `y=31%–94%`）**：保持完整大全身或完整半身大透视自然构图（如人物坐姿+座椅完整直抵 `開` 按钮后方，与封面故事 100% 同空间逻辑）；同时将**头冠/顶饰落在 `y=30.6%–36.8%`**，**大特写人脸+招牌动作落在气泡右侧黄金窗（`x=60%–97%, y=36.8%–63.7%`）**；
> - **气泡双破框黄金组合**：顶部由 `hb.py bubble-breakout` 从完整主前景同源直投头冠/帽珠/飞钞并紧贴 `y=60` 叠放迷你艺术字；底部则遮罩剔除被裁膝盖/躯干（避免截断穿帮），改由 `--bottom-overlay` 叠加**与主图核心动作强联动的同画风无方框有机雕塑元件**（如金元宝与飞钞浪潮、花簇、祥云等沿 `y=324` 自然溢出）——兼顾拆红包页 100% 自然饱满与聊天气泡强吸引力！

1. **铁律一 · 串行定妆锚点铁律**：先出并视觉验收 `1` 张核心主前景（`A1`），再把已锁定原图作为**强制视觉参考图**串行驱动封面故事（`A4`）、气泡底部溢出主题挂件与派生部件，**严禁纯靠文本描述并行盲生多张关联图**（防止画风跑偏、服色/帽饰不一致）。
2. **铁律二 · 气泡零割裂联动与贴边铁律**：若主图恰好止于中段天然边框可直接由 `hb.py bubble-breakout` 原生直投底破框；若主图为满幅大全身，必须截断清零中下腿脚后再用风格锁定的**全有机雕塑感溢出元素**（禁止方盒子/硬红条）接管 `y=324` 底沿；气泡顶部迷你标题必须**紧贴 `y=60` 气泡顶边**，禁止悬空。
3. **铁律三 · 手写艺术字保味修字铁律**：若生图标题出现单个汉字缺笔/黏连（如「福」缺笔、「财」黏连），必须在原手绘艺术字风格锚点上做保风格重绘或传入参考字形，**严禁**为省事退回呆板电脑黑体；白底艺术字抠图后务必清除「`日/口/贝/月`」封闭白底内孔（Alpha 置 `0`）。

---

### 阶段 3：确定性本地工程处理（全形态统一入口 `scripts/hb.py`）

#### 3.1 普通静态封面与封面故事
```bash
# 主封面：957×1278, sRGB, ≤500KB（--fit-mode auto 检测到非 3:4 原图边缘含图案时自动无裁切无缝延展）
uv run scripts/hb.py export-cover <原图> <工作目录>/build/my_cover.jpg --center-y 0.5 --fit-mode auto

# 封面故事（选填）：750×1250, sRGB, ≤300KB（--fit-mode auto 自动保护左右侧边图案不被切平）
uv run scripts/hb.py export-story <故事图> <工作目录>/build/my_story.jpg --fit-mode auto
```

#### 3.2 破框异形套装（模块化 1:1 零畸变拼装 + 通用抠图排版 + 像素拆分 + 越界诊断）
```bash
# 方案 A1（三面外框 / 祥云 / 花边挂件首选 · 严禁压扁变形！）：
# 用独立完整元件（立体顶冠 + 实心L形转角 + 侧边独立小图案单元）严格 1:1 等比拼装 1053×1746 封面挂件，
# 自动压住卡片顶边 y=114（零悬空黑缝）、满包两顶角、侧边完整落入 96px 合法通道，并同步生成独立饱满的气泡挂件；
# 注：纯黑底带火焰/蜡烛/光晕/金粉发光的元件必须用 `--bg-mode auto` 或 `black`（防火焰外围留黑斑）；仅无光晕的纯硬边暗红实心件才用 `--bg-mode edge`：
# 严禁对原图手工 `im.crop()` 切主体！只需抹掉右下角水印后整张交给脚本自动抠图裁边：
uv run scripts/hb.py assemble-pendant \
  --top <立体顶冠原图> \
  --corner <左上实心L形包角原图> \
  --side <侧边独立小单元A> --side <侧边独立小单元B> \
  --bubble-src <1:1气泡小徽章原图> \
  --out <工作目录>/build/my_cover_pendant.png \
  --bubble-out <工作目录>/build/my_bubble_pendant.png \
  --bg-mode auto

# 方案 A2（单件破框主角/双翼 · 支持纯黑/纯白/纯蓝绿幕/透明 AI 原图直出）：
# --bg-mode: auto | black | white | edge | chroma_blue | chroma_green | keep
# --layout: top_center(萌宠/零食跨坐顶中) | wings_wrap(双翼全包两顶角) | three_sided(仅限<=1.15x细边9:16整框，宽边整框会被直接拦截并引导用 assemble-pendant) | bubble_top(气泡顶饰) | bubble_through(气泡上下贯通破框) | bubble_wrap(气泡上下双元件成对破框)
uv run scripts/hb.py prep-pendant <AI原图.jpg> <工作目录>/build/my_cover_pendant.png \
  --type cover --bg-mode auto --layout top_center
# 【气泡挂件 5 种模式】
# 0) 直裁延续破框（推荐首选 · 从对齐主前景按 2x 实机坐标直接投影提取顶/底延续元素，余弦渐隐零接缝）：
uv run scripts/hb.py bubble-breakout <工作目录>/build/my_fg_master_1053x1746.png <工作目录>/build/my_bubble_pendant.png \
  --bg-mode auto --cover <工作目录>/build/my_cover.jpg \
  --top-overlay <可选迷你顶标> --bottom-overlay <可选底角饰件> \
  --greeting "恭喜发财，大吉大利" --short-name "<封面简称≤8字>"
# 1) 导图生长联动（依据 480x384 对齐底版手动/AI 沿右透窗向上下生长，严禁大小双主角割裂）：
uv run scripts/hb.py bubble-link-guide <工作目录>/build/my_cover.jpg --out-dir <工作目录>/build --prefix my
uv run scripts/hb.py prep-pendant <依据480x384底版延展的一体破框原图> <工作目录>/build/my_bubble_pendant.png \
  --type bubble --bg-mode auto --layout bubble_linked --cover <工作目录>/build/my_cover.jpg
# 2) 上下贯通破框（单张 1:1 / 4:5 完整主体同时探出顶区 y=0..96 与底区 y=312..384，内缘平滑羽化）：
uv run scripts/hb.py prep-pendant <完整1:1或4:5立式主体原图> <工作目录>/build/my_bubble_pendant.png \
  --type bubble --bg-mode auto --layout bubble_through
# 3) 上下双元件成对破框（顶部 + --bottom 底部两枚小装饰）：
uv run scripts/hb.py prep-pendant <顶部小件原图> <工作目录>/build/my_bubble_pendant.png \
  --type bubble --bg-mode auto --layout bubble_wrap --bottom <底部小件原图>
# 4) 仅顶部迷你徽章（严禁从宽幅三面封面挂件顶缘硬截成扁条！）：
uv run scripts/hb.py prep-pendant <独立1:1气泡徽章或角饰原图> <工作目录>/build/my_bubble_pendant.png \
  --type bubble --bg-mode auto --layout bubble_top

# 方案 B（【跨界连体破框首选 · 顶部/左右挂件与主封面无缝图层接力】）：
# 适用场景：同一个主体（大蛋糕/探头角色/祥云双翼/缠绕花蔓）希望「外侧破框在挂件、内侧无缝延续进主封面」而不被禁区硬切，
# 同时避免"顶上一个小蛋糕 + 封面又一个大蛋糕"的双主角重复感！
# - `--layout top_relay`（配合 `--protrude-ratio 0.30~0.45`）：顶部跨界（如蛋糕/角色上半挂件 + 下半封面）；
# - `--layout full_wrap`：顶 + 左右三面跨界连体包裹（左右侧祥云/羽翼/飘带跨 `x=48 / x=1005` 接入主封面，自动收束在微信红盖 y=1202 上方）；
# - 支持 `--bubble-src` / `--bubble-out` 同步生成独立饱满的气泡挂件，也可叠加 `--corner` / `--side`；
# ⚠️ 跨界联动 4 条硬注意：
#   1. 红盖底区限制：y≥1202（主封面底 15% 与下方红盖区）会被微信原生红盖遮挡，左右侧与主图联动只做在 y=114..1200，红盖两侧装饰须用 `--side` 独立收在 86px 通道内；
#   2. 单看封面也完整：封面列表/聊天气泡/领取详情页只显示主封面不叠挂件，跨界切点 y=114 须落在蜡烛/耳朵/头冠/祥云/翅膀尖，严禁拦腰切过五官正中；
#   3. 动效防撕裂矩阵：跨界联动挂件严禁加刚体位移动效（float/swing/bounce_peek/pulse 会撕裂接缝），主封面严禁走 `living-cover`；动态化请配无位移/锚定模式（顶跨用 `halo_breath`/`sparkle_breathe`/`ribbon_wave`/`firework_burst`；左右连体用 `halo_breath`/`sparkle_breathe`/`firework_burst`/`gold_explosion`）+ 底图稳固的 `quick-video`；
#   4. 羽化接力：默认 `--seam-feather 36`（左右侧自动限幅 ≤32px，绝不虚化到卡片外侧 x<48 / x>1005）。
uv run scripts/hb.py split-shaped \
  --bg <纯净封面底图（不重复画同一主角）> \
  --fg <完整跨界破框前景图（支持黑/白/蓝绿幕/透明PNG）> \
  --bg-mode auto \
  --layout top_relay \
  --protrude-ratio 0.35 \
  --seam-feather 36 \
  --corner <可选：左上实心L形包角原图> \
  --side <可选：侧边独立小单元（负责红盖区下段侧饰）> \
  --bubble-src <可选：1:1独立气泡徽章原图> \
  --bubble-out <工作目录>/build/my_bubble_pendant.png \
  --save-master-fg \
  --out-dir <工作目录>/build \
  --prefix my

# 方案 C：已有整张 1053×1746 / 480×384 挂件，先看官方禁区品红诊断图，再清理压控至 ≤300KB
uv run scripts/hb.py diagnose-pendant --type cover --diag-out <工作目录>/preview/diag_cover.png <待检挂件PNG>
uv run scripts/hb.py export-pendant --type cover <封面挂件PNG> <工作目录>/build/my_cover_pendant.png
uv run scripts/hb.py export-pendant --type bubble <气泡挂件PNG> <工作目录>/build/my_bubble_pendant.png
```
- 官方精确禁区已硬编码对齐 2026 后台逻辑：
  - 封面挂件（`1053×1746`）：中央矩形 `x=96..957, y=342..1650`（`861×1308`）严禁 `Alpha > 1`；卡片两硬方顶角位于 `(48, 114)` 与 `(1005, 114)`；
  - 气泡挂件（`480×384`）：中部横带 `x=0..480, y=96..312`（高 `216px`）严禁 `Alpha > 1`；顶部 `y=0..96` 与底部 `y=312..384` 双侧均可编辑破框（`assemble-pendant` / `split-shaped` 亦支持 `--bubble-layout bubble_through|bubble_wrap` 与 `--bubble-bottom`）。

#### 3.3 动态异形挂件 ZIP 与动态视频封面（进阶动效）
```bash
# 零 AE 门槛：24fps 无缝循环动态序列帧 ZIP（≤20MB，逐帧清禁区，不缩水破框）
# 经典模式: float_sparkle | float | swing | pulse | bounce_peek | sparkle_breathe | elastic_swing
# 非刚体与真爆发模式: ribbon_wave(底边锚定柔波飘动) | halo_breath(流光轮廓呼吸不缩水) | wing_flap(翅膀波浪真扇动) | firework_burst(满宽两角+左右瀑布连续拉丝烟花) | gold_explosion(3D金箔破框喷涌爆发)
uv run scripts/hb.py animate-pendant \
  <工作目录>/build/my_cover_pendant.png \
  <工作目录>/build/my_pendant_seq.zip \
  --motion ribbon_wave --frames 48 --amp 8

# 【主封面视频 + 动态破框挂件同相位联动首选】同一 24fps 帧数与循环周期同步导出主封面 MP4 + 动态挂件 ZIP（循环零脱节）：
uv run scripts/hb.py sync-motion \
  --cover <工作目录>/build/my_cover.jpg \
  --pendant <工作目录>/build/my_cover_pendant.png \
  --cover-video-out <工作目录>/build/my_cover_video.mp4 \
  --pendant-zip-out <工作目录>/build/my_pendant_seq.zip \
  --cover-preset gold_sweep --pendant-motion ribbon_wave --duration 2.0

# 【暗夜烟花款专用铁律】不要传静态顶部弧形烟花图！直接传 `none` + `--static-out`，一键双出纯程序化三面真拉丝烟花 ZIP 与静态回退挂件：
uv run scripts/hb.py animate-pendant none \
  <工作目录>/build/my_pendant_seq.zip \
  --motion firework_burst --frames 48 \
  --static-out <工作目录>/build/my_cover_pendant.png

# 处理 Rive / AE 导出序列帧目录（超 20MB 自动多档降色压控；可选 --fix-rive-1px 修复左侧 1px 偏移）
uv run scripts/hb.py pack-sequence <序列帧目录> <工作目录>/build/my_pendant_seq.zip --target cover_pendant --fix-rive-1px

# 可灵 / 即梦原视频一键转微信合规 MP4（保留合规 ≤30fps；--loop-mode auto|crossfade|pingpong|cut 实现 3 秒无缝循环；--fit-mode auto 横向裁切 >6% 时自动柔焦延展防切边）
uv run scripts/hb.py transcode-video <原视频.mp4> <工作目录>/build/my_cover_video.mp4 --mode cover --fit-mode auto --loop-mode auto

# 或由静态图零成本直出无缝循环合规动态 MP4（cover=3:4 1~3s / story=3:5 1~15s；全程锁定底图稳固无抖动）
# 经典预设: gold_bokeh | gold_sweep | firework_glow | breathing_rim
# 物理爆发与 3D 棚拍预设: burst_gold(3D扑面金箔大爆发+神光) | firework_blast(满屏11簇双环拉丝烟花+主体受光) | angel_radiance(高饱和神圣光翼体积射线) | studio_3d_sweep(通用3D单图棚拍高光扫光+轮廓光)
uv run scripts/hb.py quick-video <工作目录>/build/my_cover.jpg <工作目录>/build/my_cover_video.mp4 --preset studio_3d_sweep --duration 2.5
# 若用于 3:5 封面故事静态图转动态 MP4（保持 750x1250 比例与低码率音频余量），必须传 --mode story：
uv run scripts/hb.py quick-video <工作目录>/build/my_story.jpg <工作目录>/build/my_story_video.mp4 --mode story --preset gold_sweep --duration 3.0
```

#### 3.3b 更新点一：通用 3D 立体光效与整机弹性动效（`living-cover`，可选 · 专为一切 3D/分层主体设计）
若客户做常规 2D 封面/挂件/粒子动效，继续用上方 `3.1~3.3` 即可，完全不受本命令影响；当客户做 **任意 3D 题材**（潮玩盲盒、商业产品礼盒、金属/玉雕、赛博机甲、萌宠手办、扭蛋/抽奖机台）且需要**强立体光效 + 整机弹性动态**时，配合 `studio_3d` / `dreamy_3d` 双层分离图，一条命令同步导出 3 秒无缝动态封面 MP4 与第 0 帧端正对齐的静态封面：
```bash
# --motion: wiggle_bounce(Q弹扭摆) | float_breath(仙气悬浮) | excited_shimmy(蓄力微颤) | swing_hop(欢快摇跳)
# --lighting: warm_gold(暖金轮廓光+背后体积光) | studio_rim(商业棚拍双侧轮廓光) | cyber_neon(赛博青紫双色边光) | dreamy_halo(梦幻柔光晕) | none
uv run scripts/hb.py living-cover \
  --bg <氛围底幕.jpg> \
  --subject <纯蓝或绿幕3D主体.jpg> \
  --out <工作目录>/build/my_cover_video.mp4 \
  --static-out <工作目录>/build/my_cover.jpg \
  --motion wiggle_bounce --lighting studio_rim --duration 3.0
```
- 内置自动蓝/绿幕光学去背（仅边缘去溢色保护内部高亮）、**实时 3D 定向轮廓光与材质扫光**、**前景物理遮挡的背后体积光**、**2.5D 背景景深视差**、动态接触阴影，第 0 帧严格端正居中。

#### 3.4 更新点二：封面故事原创零版权配乐与卡点音效（`story-audio` / `mux-audio`）
- **依赖说明**：内置配乐合成器基于纯 `NumPy` + Python 标准库实现，**无需安装任何 DAW、音源包或额外第三方音频库**；直接导出 `.wav` 零系统依赖，仅在**把音频混流进故事 `.mp4` 或导出 `.m4a` 试听**时需要本机预装 **`ffmpeg`**。
- **规则差异**：微信**主封面视频**拆红包页强制静音（保持无音轨）；**封面故事视频**支持有声播放，但须使用**无版权/原创配乐**、总码率 `≤ 1600 kbps`、推荐 **`44.1 kHz` 立体声 `AAC-LC` + `mp42` 封装**。
```bash
# 方式 1：零版权纯合成多调式配乐 + 多时间点/自动切镜卡点音效 + -14 LUFS 响度标准化，并无损混入故事 MP4
# --style: guofeng_lucky(轻快国风古筝+玉磬) | festive_pop(欢快节庆拨弦) | cinematic_chime(梦幻空灵仙铃) | sweet_musicbox(F大调清甜八音盒) | guochao_drum(A小调国潮大鼓) | cyber_groove(C小调赛博电子律动)
uv run scripts/hb.py story-audio <工作目录>/build/my_story_video.mp4 <工作目录>/build/my_story_video.mp4 \
  --style sweet_musicbox --auto-cues --cues "0.6:whoosh,1.8:pop,3.5:chime" \
  --audio-out <工作目录>/preview/story_audio_preview.m4a

# 方式 2：若已有外部无版权配乐/音效（.wav/.mp3/.m4a），一键无损画面混流 + -14 LUFS 标准化并重采样为微信最稳 44.1kHz AAC-LC
uv run scripts/hb.py mux-audio \
  --video <工作目录>/build/my_story_video.mp4 \
  --audio <外部配乐.wav> \
  --out <工作目录>/build/my_story_video.mp4
```

#### 3.5 官方 1:1 真实 UI 多景看板 + 全流程手机实机演示视频（`preview-flow`）
> 预览统一基于 `<工作目录>/build` 中的完整素材执行，产物只输出到 `<工作目录>/preview`，保持 `<工作目录>/dist` 纯净仅作网页上传。
```bash
# 静态四景看板 + 动态拆红包 GIF / 1080p MP4
uv run scripts/hb.py preview \
  --cover <工作目录>/build/my_cover.jpg \
  --cover-pendant <工作目录>/build/my_cover_pendant.png \
  --bubble-pendant <工作目录>/build/my_bubble_pendant.png \
  --story <工作目录>/build/my_story.jpg \
  --sender "<发红包人昵称>" \
  --greeting "恭喜发财，大吉大利" \
  --short-name "<封面简称≤8字>" \
  --chat-theme both \
  --out <工作目录>/preview/suite_board.png \
  --cover-video <工作目录>/build/my_cover_video.mp4 \
  --pendant-zip <工作目录>/build/my_pendant_seq.zip \
  --gif-out <工作目录>/preview/live_open.gif \
  --mp4-out <工作目录>/preview/live_open_1080p.mp4 \
  --flow-mp4-out <工作目录>/preview/full_flow_phone.mp4

# 独立一键全流程高清手机演示视频（自动嗅探 build/ 全套素材：聊天气泡→点击弹出→动态拆红包→3D「開」字旋转裂开→半折叠详情→下拉有声全屏故事→回弹）
# 默认干净手机界面 + 轻微手势触控提示（可用 --no-touch 关闭）；--preset 支持 review(工作台预览)/showcase(对外宣发)；--frame 支持 screen(全面屏)/iphone(钛金属iPhone机模)
uv run scripts/hb.py preview-flow \
  --source-dir <工作目录>/build \
  --out <工作目录>/preview/full_flow_phone.mp4 \
  --short-name "<可选封面简称≤8字>" \
  --preset review --frame screen
```
- **视觉验收闸门（必须亲自看图/抽帧核验全部 8 项，再进入阶段 4）**：
  1. **顶部文字清晰**：`y=250~465` 白色昵称与祝福语高反差清晰可读，无杂乱高光压字；
  2. **「開」按钮对位准确**：按钮位于主封面底中 `y=98.4%` (`1258px`)，不遮挡主角五官；借位旋钮/圆环严丝合缝居中；
  3. **深浅气泡完整无残缺（含右透视窗与上下双区特写）**：核验 `suite_board_聊天气泡页.png` 与 `suite_board_聊天气泡深色页.png`，确认 1:1 实机左实右透橙色渐变（右侧主封面 `y≈36.8%–63.7%` 清晰透出、左侧 114×134 红包图标与「红包」/白色祝福语高反差可读），同时核验**「气泡挂件全景特写（含上下破框）」**（或 `my_bubble_pendant.png`），确认与主封面右透内容联动一体（无多余重复小主角）、造型饱满立体（高度 `≥44px`、非宽扁硬截残条）、顶部稳压 `y=60`、底部稳压 `y=324`、浅/深双底边缘干净无白边杂点；
  4. **零露方角 / 零畸变 / 零顶缝 / 零底缘一刀切（须同时查看独立透明挂件 PNG + 拆红包页预览）**：除看 `suite_board_拆红包页.png` 外，**必须单独打开 `build/*_cover_pendant.png` 核验**（深色背景会掩盖火焰黑斑与水平切线）：确认顶冠底缘自然完整闭环无水平一刀切、火焰/发光边缘无暗色黑斑、宽幅/双翼/三面挂件完全包覆卡片左上 `(48,114)` 与右上 `(1005,114)` 两顶角、**顶部中段下缘稳稳压住 `y=114`（无悬空黑缝）**、侧边 1:1 自然比例（形变 `≤ 1.15×`）收在 `x=8..94` / `x=959..1045` 且不侵越 `x=96..957` 禁区；主图（`957×1278`）与故事图（`750×1250`）独立前景左右留白 ≥8%；烟花款直接用 `animate-pendant none --motion firework_burst`；
  5. **零重复双主角 & 零硬切黑线 & 零白角**：顶部破框挂件已有主角头时，主封面不可重复画同一张主角大头；双翼/外框在 `y=342` 禁区前须自然羽化过渡，无生硬水平截断线；裁切或生成满幅底图时四角严禁残留原图白角；
  6. **动效底图稳固 & 3D 独立主体无蓝绿边**：对 `live_open_1080p.mp4` 抽 2–3 帧检查，粒子模式底图主体须稳固不抖动缩放，`living-cover` 整机扭动时主体边缘干净无蓝/绿溢色，外框发光粒子清晰通透无发白成块；
  7. **封面故事无黑框折叠自检与音频核验**：必须打开 `preview` 自动生成的 **`*_封面故事_折叠对比.png`** 完成未下拉首屏与下拉全屏双联自检（确认左机未下拉态头顶落在 `26–30%` 防贴顶、顶部全屏展开无黑框遮挡、眼嘴完整居于 `32–48%` 黄金区且不被 `⌄` 胶囊压脸，右机下拉态 `0–19.7%` 顶幕彩蛋与居中简称过渡自然），并同步核验纯白商业 3 合 1 `suite_board.png`（`1680×1740`）；有声故事 MP4 须通过 `validate` 确认 `AAC 44.1kHz` 且总码率 `≤1600 kbps`；实机扫码无声时按 [submission-checklist.md](references/submission-checklist.md) 核查手机物理静音键、下拉全屏小喇叭与「先发视频号再从视频号添加」最稳链路；
  8. **内容合规与防诱导人工目检**：逐项复查主封面与封面故事每一帧，确认**无**截屏/手机状态栏、鼠标手/光标、播放按钮、进度条、指引箭头、假按钮、二维码/小程序码/微信号/网址、商品实物直拍硬广及多余宣传文字；并确保 `preview-flow` 演示视频（含触控手势与手机框）仅存于 `preview/`，绝不误传为封面故事素材。

---

### 阶段 4：提审前物理规格与文本红线硬体检（Gate 2）

```bash
uv run scripts/hb.py validate <工作目录>/build \
  --short-name "<封面简称≤8字>" \
  --story-desc "<可选封面故事描述≤40字>" \
  --report-out <工作目录>/preview/preflight_report.md
```
- **脚本确定性硬拦截范围**：自动识别并校验全部 9 类素材（尺寸、体积、sRGB、后缀、ZIP 安全、透明禁区 `Alpha=0`、防裁切、宽幅露方角硬拦截、`cover_video` 3:4 宽高比、`story_video` `44.1kHz AAC`；缺失 `ffprobe` 时阻断 MP4 放行），以及**封面简称（`≤ 8` 字）、故事数量（`≤ 5` 个）、故事描述（`≤ 40` 字）与 7 大类文本红线词（诱导引流、广告法绝对化/促销硬广、金融借贷/虚拟币、医美、烟酒营销、涉赌/货币图样、封建迷信）硬阻断** + 临界词复核预警。
- **机检边界声明（须配合阶段 3.5 的 8 项视觉目检）**：脚本不跑画面内部 OCR 或二维码扫描，图片/视频帧内是否出现二维码、鼠标手、播放键、假「開」字、商品实物硬广或未授权 IP 仍须人工看图/抽帧确认。存在任意 `passed: false` 红灯项时，先修复并复检直至 `all_passed: true`。

---

### 阶段 5：纯净提审交付包一键打包（独立纯上传 `dist/`）

```bash
uv run scripts/hb.py package \
  --source-dir <工作目录>/build \
  --out-dir <工作目录>/dist \
  --account "<封面简称≤8字>" \
  --title "<作品名称>" \
  --story-desc "<可选封面故事描述≤40字>" \
  --proof <可选PSD源文件或授权证明路径>
```
- **纯上传专用 `dist/`（最多 6 个模块，绝不混入预览图/静态废稿/操作文档）**：
  - 最多对应微信后台 6 类上传项：`01_主封面...`、`02_封面挂件...`、`03_气泡挂件...`、`04_封面故事...`、`05_品牌Logo...`、`06_证明材料...`（自动扫描 `build/` 中的 `.psd` / `*证明材料*` / `*proof*`，或通过 `--proof` 传入）。
  - **动态优先自动去重（防误传静态图）**：若 `build/` 中同时存在主封面动态视频/序列帧与静态图、或封面挂件 24fps 序列帧 ZIP 与静态 PNG，`package` 默认（`--prefer dynamic`）**只把动态文件放入 `dist/`**，静态图留在 `build/` 供预览；如需静态版可传 `--prefer static`，需保留全部版本可传 `--prefer all`；故事混排可用 `--story-mode auto|all|video|image` 控制。
  - **独立清单不占 `dist/` 目录**：《提审操作清单.md》默认生成在 `dist/` 外侧（`<工作目录>/提审操作清单.md`，可用 `--checklist-out` 自定义路径），确保网页传图时打开 `dist/` 看到的 100% 是直接上传文件；内置体检门禁，并会自动清理 `dist/` 内上次打包遗留的同类旧文件。
