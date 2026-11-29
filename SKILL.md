---
name: sankan-wx-redcover
description: 三看·微信红包封面助手。用于设计、工程化处理与提审验收全形态微信红包封面（普通静态封面、破框异形封面挂件、气泡挂件、24fps 动态挂件序列帧 ZIP、动态视频封面、封面故事）。内置 2026 微信官方 1:1 真实 UI 遮罩与后台精确不可编辑禁区坐标，提供分层提示词、背景/前景像素拆分、越界品红诊断、零 AE 动态挂件、FFmpeg 合规转码、实机多景看板/GIF 预览、全量硬体检与纯净提审包一键打包。
---

# 三看·微信红包封面助手

> 作者：三看玩点AI ｜ 版本：V1.4.0（普通静态 / 破框异形 / 24fps 真动态挂件 / 3D 整机弹性动效 / 有声卡点封面故事 / 6 幕全流程手机实机演示版）

本 Skill 面向 **微信红包封面开放平台（`cover.weixin.qq.com`）**，内置从 2026 官方设计模板与前端上传校验逻辑拆解出的 **1:1 真实客户端 UI 遮罩与精确像素禁区坐标**，通过统一入口 `uv run scripts/hb.py <子命令>` 完成从创意提示词到过审交付包的全闭环。

---

## 核心原则（执行前必读）

1. **上传原图与预览图严格物理隔离**：任何叠加微信红底弧线、「开」按钮、气泡外框的预览图只允许写入 `preview/`，**绝对禁止**放入待上传 `dist/` 目录。
2. **不锁死单一画图/视频模型**：无论用户使用 GPT Image、Gemini、即梦、Midjourney、可灵、Rive、AE 还是手绘原图，均可从对应阶段直接切入。
3. **先过门禁再交付**：打包提审前必须通过 `uv run scripts/hb.py validate <素材目录> --short-name <简称>`（`all_passed: true`）；存在任意错误项时阻断打包并给出修复命令。
4. **2D 与 3D 路径互不干扰**：`dreamy_3d` 与 `living-cover` 仅用于显式需要「3D 立体质感 / 整机弹性扭摆」的风格；常规 2D 扁平/工笔/插画/像素/剪纸封面仍走标准流程，画风不受任何影响。

---

## 前置依赖与工具准备（按需预装）

| 依赖 / 工具 | 必须程度 | 用途说明（哪些功能会用到） | 缺省表现 / 替代方案 |
| :--- | :---: | :--- | :--- |
| **Python `>= 3.9`** | 必需 | 运行 `scripts/hb.py` 与 `toolkit/` 全部本地能力 | 系统无 Python 时需先安装 |
| **`uv`**（推荐） | 推荐 | 自动读取 `scripts/hb.py` 内联 PEP 723 声明并安装 `pillow>=10.0.0` + `numpy>=1.24.0`，零手动配虚拟环境 | 未装 `uv` 时可执行 `pip install -r requirements.txt` 后用 `python3 scripts/hb.py` |
| **`ffmpeg`（含自带 `ffprobe`）** | 音视频必需 | **需要用到**：`quick-video`、`living-cover`、`transcode-video`、`story-audio` 混流至 MP4 / 导出 `.m4a`、`mux-audio`、`preview --mp4-out`、`validate` 校验 MP4 视频/音轨流<br>**无需安装**：静态封面/挂件/故事图、24fps 动态挂件 ZIP（`animate-pendant`/`pack-sequence`）、静态看板与 GIF 预览、`story-audio` 导出纯 `.wav` | 未装时所有静态图、挂件 ZIP 与 `.wav` 纯音频合成仍可正常使用；视频导出与混流命令会提示先安装 `ffmpeg` |
| **中文字体** | 看板必需 | `guides` 安全区垫图与 `preview` 实机看板中文字渲染 | macOS / Windows 系统自带；Linux 建议预装 `fonts-noto-cjk` |
| **`imagequant`**（可选） | 可选 | `export-pendant` / `animate-pendant` 高质量 PNG 调色板量化 | 未装时自动平滑回退到 Pillow 内置 `FASTOCTREE`，无需编译环境 |

```bash
# 一键预装（按操作系统选一条）
brew install uv ffmpeg                              # macOS
winget install astral-sh.uv Gyan.FFmpeg             # Windows
sudo apt-get install -y ffmpeg fonts-noto-cjk       # Ubuntu / Debian

# 安装后快速自检
uv --version && ffmpeg -version | head -n 1 && ffprobe -version | head -n 1
```

---

## 五段式标准工作流

根据用户手头素材从对应阶段切入（已有原图/视频可直接从阶段 3 开始）：

### 阶段 1：需求收口与资质门禁（Gate 1）

先用简短清单确认 4 件事（用户已明确则跳过）：
1. **目标形态**：普通静态封面 / 破框异形套装（主封面 + 封面挂件 + 气泡挂件）/ 24fps 动态异形挂件 ZIP / 动态视频封面（MP4）/ 封面故事。
2. **素材起点**：从零生成（需角色/主题描述或参考图），还是已有原图/透明前景/视频/Rive 序列帧路径。
3. **品牌展示信息**：封面简称（须 `≤ 8` 字）、预览祝福语。
4. **资质核对（首次制作时提醒）**：开放平台需满足三选一（个人公众号/视频号有效粉 `≥ 100`、绑定表情专辑下载量 `≥ 200`、或企业认证主体），详见 [submission-checklist.md](references/submission-checklist.md)。

---

### 阶段 2：安全区垫图与防 UI 污染分层提示词

生成前先读 [wechat-spec.md](references/wechat-spec.md) 与 [prompt-playbook.md](references/prompt-playbook.md)，按需调用：

```bash
# 可选：导出 3 张官方像素级安全区对位参考垫图
uv run scripts/hb.py guides --out-dir <工作目录>/guides

# 生成全套 5~6 段防 UI 污染、防露方角分层提示词（底图 / 独立3D纯色幕主体 / 封面挂件 / 气泡挂件 / 封面故事 / 3秒无缝循环视频）
# 支持 --style: standard(标准2D/通用) | packaging(实物包装破框) | obsidian_gold(暗黑鎏金3D) | peek_interact(探头借位開) | night_firework(暗夜烟花) | angel_wings(高饱和金光天使双翼) | dreamy_3d(梦幻国风3D) | studio_3d(通用3D棚拍双层主体)
uv run scripts/hb.py prompts \
  --mascot "<主体/角色与动作描述>" \
  --theme "<节日或品牌主题>" \
  --style standard \
  --save <工作目录>/prompts.md
```
- **【仅 3D 立体风格适用 · 静帧双方案择优闸门】**（2D 扁平/工笔/插画/像素等风格跳过本条，不受影响）：制作 3D 机台/潮玩封面时，先用 AI 光追（Octane/C4D 质感）并行出 **2 版不同结构静帧**择优定型，再进动效流水线——切勿用纯代码 WebGL 低模硬建模替代光追质感，也勿把实体做成瘦长圆柱或单调平色块（详见 [prompt-playbook.md](references/prompt-playbook.md)「3D 立体质感防翻车 5 条铁律」）。

---

### 阶段 3：确定性本地工程处理（全形态统一入口 `scripts/hb.py`）

#### 3.1 普通静态封面与封面故事
```bash
# 主封面：957×1278, sRGB, ≤500KB
uv run scripts/hb.py export-cover <原图> <工作目录>/build/my_cover.jpg --center-y 0.5

# 封面故事（选填）：750×1250, sRGB, ≤300KB
uv run scripts/hb.py export-story <故事图> <工作目录>/build/my_story.jpg
```

#### 3.2 破框异形套装（通用抠图防露角排版 + 像素拆分 + 越界品红诊断）
```bash
# 方案 A（最常用 · 支持纯黑/纯白/纯蓝绿幕/纯色/透明 AI 原图直出）：一键抠底 + 防露角排版 + 顶缘羽化 + 禁区清理 + 压至 ≤300KB
# --bg-mode: auto | black | white | edge | chroma_blue(纯蓝幕光学抠图) | chroma_green(纯绿幕光学抠图) | keep
# --layout: top_center(萌宠/零食跨坐顶中) | wings_wrap(天使双翼全包两顶角+顶缘44px羽化) | three_sided(三面框) | bubble_top(气泡顶饰)
uv run scripts/hb.py prep-pendant <AI原图.jpg> <工作目录>/build/my_cover_pendant.png \
  --type cover --bg-mode auto --layout wings_wrap
# 【气泡挂件防残缺铁律】优先直接复用已定稿的完整封面挂件（或同源原图）生成气泡挂件，100% 画风一致且严禁手写脚本盲裁原图：
uv run scripts/hb.py prep-pendant <工作目录>/build/my_cover_pendant.png <工作目录>/build/my_bubble_pendant.png \
  --type bubble --bg-mode auto --layout bubble_top

# 方案 B：用「背景底图 + 透明破框前景」一键对齐拆分为严丝合缝的主封面 + 封面挂件
uv run scripts/hb.py split-shaped \
  --bg <背景底图> \
  --fg <透明破框前景PNG> \
  --out-dir <工作目录>/build \
  --prefix my

# 方案 C：已有整张 1053×1746 / 480×384 挂件，先看官方禁区品红诊断图，再清理压控至 ≤300KB
uv run scripts/hb.py diagnose-pendant --type cover --diag-out <工作目录>/preview/diag_cover.png <待检挂件PNG>
uv run scripts/hb.py export-pendant --type cover <封面挂件PNG> <工作目录>/build/my_cover_pendant.png
uv run scripts/hb.py export-pendant --type bubble <气泡挂件PNG> <工作目录>/build/my_bubble_pendant.png
```
- 官方精确禁区已硬编码对齐 2026 后台逻辑：
  - 封面挂件（`1053×1746`）：中央矩形 `x=96..957, y=342..1650`（`861×1308`）严禁 `Alpha > 1`；卡片两硬方顶角位于 `(48, 115)` 与 `(1005, 115)`；
  - 气泡挂件（`480×384`）：中部横带 `x=0..480, y=96..312`（高 `216px`）严禁 `Alpha > 1`。

#### 3.3 动态异形挂件 ZIP 与动态视频封面（进阶动效）
```bash
# 零 AE 门槛：24fps 无缝循环动态序列帧 ZIP（≤20MB，逐帧清禁区）
# 经典模式: float_sparkle | float | swing | pulse | bounce_peek | sparkle_breathe | elastic_swing
# V1.2 真爆发/非刚体模式: wing_flap(翅膀波浪真扇动) | firework_burst(满宽两角+左右瀑布连续拉丝烟花) | gold_explosion(3D金箔破框喷涌爆发)
uv run scripts/hb.py animate-pendant \
  <工作目录>/build/my_cover_pendant.png \
  <工作目录>/build/my_pendant_seq.zip \
  --motion wing_flap --frames 48 --amp 9

# 【暗夜烟花款专用铁律】不要传静态顶部弧形烟花图！直接传 `none` + `--static-out`，一键双出纯程序化三面真拉丝烟花 ZIP 与静态回退挂件：
uv run scripts/hb.py animate-pendant none \
  <工作目录>/build/my_pendant_seq.zip \
  --motion firework_burst --frames 48 \
  --static-out <工作目录>/build/my_cover_pendant.png

# 处理 Rive / AE 导出序列帧目录（可选 --fix-rive-1px 修复左侧 1px 偏移）
uv run scripts/hb.py pack-sequence <序列帧目录> <工作目录>/build/my_pendant_seq.zip --target cover_pendant --fix-rive-1px

# 可灵 / 即梦原视频一键转微信合规 MP4（H.264 / yuv420p / 24fps；cover 默认静音，story 默认保留 44.1kHz AAC-LC 音轨）
uv run scripts/hb.py transcode-video <原视频.mp4> <工作目录>/build/my_cover_video.mp4 --mode cover

# 或由静态主封面零成本直出 1~3s 无缝循环合规动态 MP4（全程锁定底图稳固无抖动）
# 经典预设: gold_bokeh | gold_sweep | firework_glow | breathing_rim
# 物理爆发与 3D 棚拍预设: burst_gold(3D扑面金箔大爆发+神光) | firework_blast(满屏11簇双环拉丝烟花+主体受光) | angel_radiance(高饱和神圣光翼体积射线) | studio_3d_sweep(通用3D单图棚拍高光扫光+轮廓光)
uv run scripts/hb.py quick-video <工作目录>/build/my_cover.jpg <工作目录>/build/my_cover_video.mp4 --preset studio_3d_sweep --duration 2.5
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
# 方式 1：零版权纯合成轻快配乐 + 帧级精准卡点音效，并无损混入故事 MP4（自动按视频时长对齐 & 预算压控总码率）
# --style: guofeng_lucky(轻快国风五声古筝+玉磬) | festive_pop(欢快节庆拨弦) | cinematic_chime(梦幻空灵仙铃)
uv run scripts/hb.py story-audio <工作目录>/build/my_story_video.mp4 <工作目录>/build/my_story_video.mp4 \
  --style guofeng_lucky --beats-every-frames 7 --pop-at 1.833 \
  --audio-out <工作目录>/preview/story_audio_preview.m4a

# 方式 2：若已有外部无版权配乐/音效（.wav/.mp3/.m4a），一键无损画面混流并重采样为微信最稳 44.1kHz AAC-LC
uv run scripts/hb.py mux-audio \
  --video <工作目录>/build/my_story_video.mp4 \
  --audio <外部配乐.wav> \
  --out <工作目录>/build/my_story_video.mp4
```

#### 3.5 官方 1:1 真实 UI 多景看板 + 全流程手机实机演示视频（`preview-flow`）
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
- **视觉验收闸门（必须亲自看图/抽帧核验全部 6 项，再进入阶段 4）**：
  1. **顶部文字清晰**：`y=250~465` 白色昵称与祝福语高反差清晰可读，无杂乱高光压字；
  2. **「開」按钮对位准确**：按钮位于主封面底中 `y=98.4%` (`1258px`)，不遮挡主角五官；借位旋钮/圆环严丝合缝居中；
  3. **深浅气泡完整无残缺**：必须核验 `suite_board.png` 中的**「气泡挂件放大特写」**（或直接读 `my_bubble_pendant.png`），确认角色双耳/全脸完整无平直切边残缺、浅/深双底边缘干净无白边杂点或未去背矩形块；
  4. **零露方角 / 零静态弧形假烟花**：宽幅/双翼/三面挂件必须完全包覆卡片左上 `(48,115)` 与右上 `(1005,115)` 两顶角（`validate` 若报顶角预警须用 `prep-pendant --layout wings_wrap` 修复）；烟花款必须用 `animate-pendant none --motion firework_burst` 铺满顶部全宽与左右两侧；
  5. **零重复双主角 & 零硬切黑线 & 零白角**：顶部破框挂件已有主角头时，主封面不可重复画同一张主角大头；双翼/外框在 `y=342` 禁区前须自然羽化过渡，无生硬水平截断线；裁切或生成满幅底图时四角严禁残留原图白角；
  6. **动效底图稳固 & 3D 独立主体无蓝绿边**：对 `live_open_1080p.mp4` 抽 2–3 帧检查，粒子模式底图主体须稳固不抖动缩放，`living-cover` 整机扭动时主体边缘干净无蓝/绿溢色，外框发光粒子清晰通透无发白成块；
  7. **封面故事音频与实机播放核验**：有声故事 MP4 须通过 `validate` 确认 `AAC 44.1kHz` 且总码率 `≤1600 kbps`；实机扫码无声时按 [submission-checklist.md](references/submission-checklist.md) 核查手机物理静音键、下拉全屏小喇叭与「先发视频号再从视频号添加」最稳链路。

---

### 阶段 4：提审前全量硬性体检（Gate 2）

```bash
uv run scripts/hb.py validate <工作目录>/build \
  --short-name "<封面简称≤8字>" \
  --report-out <工作目录>/preview/preflight_report.md
```
- 一次性自动识别并校验全部 9 种素材类型（静态封面、封面视频、封面序列帧、封面挂件、动态挂件序列帧 ZIP、气泡挂件、故事图片、故事视频、品牌 Logo）及简称字数。
- 存在任意 `passed: false` 红灯项时，先修复并复检直至 `all_passed: true`。

---

### 阶段 5：纯净提审交付包一键打包

```bash
uv run scripts/hb.py package \
  --source-dir <工作目录>/build \
  --out-dir <工作目录>/dist \
  --account "<封面简称≤8字>" \
  --title "<作品名称>"
```
- 内置体检门禁，仅复制纯净上传文件至 `dist/`（编号中文命名，绝不混入预览图），同步生成 `dist/提审操作清单.md`。
