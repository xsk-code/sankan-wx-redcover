<div align="center">

# 三看·微信红包封面助手 (`sankan-wx-redcover`)

**说说这次想把红包送给谁、想表达什么。只有一个主题也能开始。**

[![Release](https://img.shields.io/badge/Release-v2.6.0-f59e0b?style=flat-square)](CHANGELOG.md)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3b82f6?style=flat-square)](requirements.txt)
[![License](https://img.shields.io/badge/License-MIT-10b981?style=flat-square)](LICENSE)
[![CI](https://img.shields.io/github/actions/workflow/status/xsk-code/sankan-wx-redcover/ci.yml?style=flat-square&label=CI)](https://github.com/xsk-code/sankan-wx-redcover/actions/workflows/ci.yml)

<br/>

[能做出什么](#能做出什么) · [核心效果](#核心效果) · [怎么用](#怎么用) · [详细文档](#详细文档)

</div>

---

## 能做出什么

主图先讲清心意，聊天气泡保留辨识度，展开故事再看到新细节。可以做整套，也可以只改一处、检查已有素材或整理提审包。预览由本地程序模拟，最终效果请在平台用手机复核。以下为不同版本的作品示例。

![四大核心场景实测作品展示：锦鲤瑞金（新春国潮烫金）、福气柴宝（个人宠物定制）、鎏金臻礼（品牌礼盒破框）、宋韵折梅（极简新中式留白）](docs/showcase/hero_4styles.jpg)

| 锦鲤瑞金 · 新春国潮烫金 | 福气柴宝 · 个人宠物定制 | 鎏金臻礼 · 品牌礼盒破框 | 宋韵折梅 · 极简新中式留白 |
| :--- | :--- | :--- | :--- |
| **工笔漆器三面破框**<br/>朱红云锦底配跃波双锦鲤与荷莲，顶设鎏金飞檐拱冠与双侧卷草边框，气泡上下配小金鲤与红莲 | **3D 暖光宠物实景**<br/>萌柴坐稳暖阳窗台抱元宝，配中国结爪印顶饰，气泡上探戴帽小柴、下托元宝金橘 | **高定实物礼盒拟态**<br/>祖母绿荔枝纹盒盖搭配竖条纹盾徽，香槟金缎带蝴蝶结与茶罐松露从盒顶破框而出 | **水墨留白折枝破框**<br/>烟雨青黛天青宣纸衬远山孤舟，朱砂红梅折枝轻跨卡顶，气泡上下缀梅枝与飘落花瓣 |

---

## 核心效果

### 1. 主封面和聊天气泡用同一张图预览

先看拆红包时的表情和动作，再看气泡能否通过局部特写传达主题。气泡挂件可做独立顶饰或上下两件完整装饰，合成前后分别核对。

![金橘好运羊三合一模拟效果展示：三面破框拆红包页、气泡上下无缝破框与封面故事](docs/showcase/preview_4in1_loupe.jpg)

### 2. 在本地制作动效和故事配乐

可以用本地脚本制作分层运动、环境光效、动态挂件和故事配乐。表情、独立动作和遮挡变化需要相应分件或视频素材。绘画和原生视频生成依赖宿主能力。

<div align="center">
<table>
  <tr>
    <td align="center" width="42%">
      <img src="docs/showcase/full_flow_preview.gif" alt="手机点开红包全流程模拟" width="260" />
    </td>
    <td align="center" width="58%">
      <img src="docs/showcase/live_motion_dual.gif" alt="草莓郁金香羊与蓝调海边烟花羊动态破框同步演示" width="100%" />
    </td>
  </tr>
  <tr>
    <td align="center">
      <b>手机点开全流程模拟</b><br/>
      气泡弹出 → 破框拆红包 → 转动「開」字 → 下拉看有声故事 · <a href="docs/showcase/full_flow_preview.mp4">高清有声版</a>
    </td>
    <td align="center">
      <b>会动的破框花环与烟花</b><br/>
      花瓣轻摆、烟花闪烁与主封面动态同频循环，流畅不卡顿
    </td>
  </tr>
</table>
</div>

### 3. 告别常见翻车：不露方角、不被遮挡

常见 AI 生图直接拿来做封面，很容易在花环边露出两个难看方角、气泡挂件变成生硬小方块、或者故事顶部的元素被挡住；可以用对照预览逐项检查并修正。

![常见翻车效果与助手成品效果对比](docs/showcase/compare_fail_vs_skill.jpg)

### 4. 双幕封面故事：不下拉就好看，下拉更有惊喜

好友点进红包详情还没下拉时，主角小羊已经完整站在画面正中，不会截头切脚；轻轻往下拉展开全屏，顶部枝头和底部花路随之完整铺开。

<div align="center">
  <img src="docs/showcase/story_fold_compare.jpg" alt="封面故事未下拉与下拉展开全屏效果对比" width="88%" />
</div>

---

## 怎么用

### 1. 直接说想做什么

- **只给主题**　“给我做个羊年微信红包封面。” 从三个画面方向中选一个，或点「交给 AI」。
- **直接委托**　“朋友刚搬家，想让他觉得新家很暖，你来定。” 助手自行选择动静和画风，直接做预览。
- **改已有作品**　“主图别动，只修遮住脸的气泡挂件。” 保留主图，在原气泡、独立挂件和合成图之间核对。
- **检查和打包**　“检查这批素材，列出需要修复的文件。” 只做约定范围，不启动创作问卷。

整套包含主图、三面破框封面挂件、气泡挂件和故事。先看拆红包页和气泡，动态先看短片。确认后再完成约定的故事、配乐和交付。故事视频的折叠对比取自成片首帧，无故事时只展示拆红包和聊天效果。

<details>
<summary>开发者 / 本地命令行用法（展开查看）</summary>

> 只做静态封面、三面破框挂件、动态挂件序列帧 ZIP 与 GIF 预览**无需安装 FFmpeg**；导出 MP4 动态封面或有声故事视频时才需要 `ffmpeg`。

| 依赖项 | 是否必需 | 说明 |
| :--- | :---: | :--- |
| **Python `>= 3.10`** | 必需 | 全流程核心运行环境 |
| **`uv`**（或 `pip install -r requirements.txt`） | 推荐 | 自动解析精确锁定的 `pillow==11.3.0` + `numpy==2.2.6`（纯 NumPy 音频合成，无需 DAW/音源库） |
| **`ffmpeg` / `ffprobe`** | 音视频必需 | 用于 `quick-video` / `living-cover` / `transcode-video` / `story-audio` / `mux-audio` / MP4 `validate` |
| **中文字体** | Linux 必需 | macOS / Windows 自带；Linux 建议安装 `fonts-noto-cjk` 用于标注引导线与预览 UI |

```bash
# 按系统自行准备环境依赖（macOS / Windows）
brew install uv ffmpeg
winget install astral-sh.uv Gyan.FFmpeg

git clone --branch v2.6.0 --depth 1 https://github.com/xsk-code/sankan-wx-redcover.git
cd sankan-wx-redcover

# 查看命令与开发参数目录
uv run scripts/hb.py --help
uv run scripts/hb.py blueprint --list-options

# 生成创作蓝图与定制提示词
uv run scripts/hb.py blueprint --mascot "<主体与动作>" --theme "<主题>" --detail "<要看清的细节>" --story-beat "<展开后的新发现>" --motion-tier static_pure --work-dir work
# 由绘图工具按 A1 提示生成原画，保存为 work/raw/A1.png
uv run scripts/hb.py compare work/raw/A1.png --out work/preview/对照.png

# 对照原气泡、独立装饰与合成效果
uv run scripts/hb.py bubble-check build/my_cover.jpg build/my_bubble_pendant.png --out preview/bubble_check.png

# 一键导出全套 1:1 商业 3 合 1 展板、双模式气泡、折叠对比与全流程模拟视频
uv run scripts/hb.py preview --cover build/cover.jpg --cover-pendant build/cover_pendant.png \
  --bubble-pendant build/bubble_pendant.png --story build/story_1.jpg \
  --out preview/suite_board.png --flow-mp4-out preview/full_flow.mp4 --flow-frame iphone
```

</details>

---

## 高清动态主封面

默认保留 3:4、长边至少 3840 的工作母稿，主视频输出 1440×1920、30fps 的静音 MP4。静态、故事、透明挂件与预览见[高清制作与上传限制](references/production.md#默认高清制作)。旧视频规格用 `--legacy`。

## 详细文档

- [SKILL.md](SKILL.md) — v2.6.0 入口与任务选择
- [制作手册](references/production.md) — 蓝图参数、现有素材处理与交付命令
- [创作流程](references/creation-wizard.md) — 看图确认与主图、气泡验收
- [references/wechat-spec.md](references/wechat-spec.md) — 微信红包封面各尺寸、禁区与像素规范
- [references/prompt-playbook.md](references/prompt-playbook.md) — 创作构思与视觉验收标准
- [references/review-rules.md](references/review-rules.md) — 官方审核规范与材料要求
- [references/submission-checklist.md](references/submission-checklist.md) — 提审前复查与避坑清单
- [CHANGELOG.md](CHANGELOG.md) · [CONTRIBUTING.md](CONTRIBUTING.md)

### 开源协议与免责声明

- 本仓库源代码、程序化预览 UI 渲染器、提示词模板与文档基于 [MIT License](LICENSE) 开源（不捆绑任何微信官方图像素材，详见 [NOTICE](NOTICE)）。
- 本项目为独立社区开源工具，**与腾讯公司及微信团队无任何官方关联或背书**，“微信”“微信红包封面”及相关商标归腾讯公司所有。
- 本工具仅提供规格体检、本地动效渲染、离线预览与打包辅助；最终审核结果以微信红包封面开放平台为准。
