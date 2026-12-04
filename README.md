# 三看·微信红包封面助手 (`sankan-wx-redcover`)

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](requirements.txt)
[![Version](https://img.shields.io/badge/Release-v1.5.1-orange.svg)](CHANGELOG.md)
[![CI](https://github.com/xsk-code/sankan-wx-redcover/actions/workflows/ci.yml/badge.svg)](https://github.com/xsk-code/sankan-wx-redcover/actions/workflows/ci.yml)

> **给一张图或一句话，做出不压脸、不露角、带免费动效的合规微信红包封面。**
>
> 微信红包封面全流程制作助手：精准避开官方禁区，本地直出动效、实机演示与提审素材包。支持 WorkBuddy / Claude Code / Cursor / Antigravity。

![全流程手机实机模拟演示：气泡弹出→拆红包→3D「開」旋转裂开→半折叠→下拉有声全屏故事](docs/showcase/full_flow_preview.gif)

> 上图演示全程由内置本地脚本自动渲染，无需 AE 或付费视频模型；完整有声高清版见 [full_flow_preview.mp4](docs/showcase/full_flow_preview.mp4)。

---

## 它帮你省掉哪 3 件事？

- **不翻车，少被驳回**：内置 2026 微信官方像素坐标与禁区体检，自动对位、抠图破框、打包纯净上传目录，告别文字压脸、露方角和反复返工。
- **不花钱，也能出动效**：不用学 AE，也不烧付费视频模型，纯本地脚本直出 24fps 动态挂件、3D 光效动态封面和零版权有声封面故事。
- **没上传，先看真机效果**：一键生成「聊天气泡 → 弹出拆红包 → 下拉看故事」手机全流程演示视频，看着顺眼再去提审。

![AI 裸图翻车 vs 官方禁区诊断 vs Skill 修复对比](docs/showcase/compare_fail_vs_skill.jpg)

<details>
<summary>查看更多实机样式与本地动效</summary>

![四款高冲击风格实机总览](docs/showcase/hero_4styles.jpg)

![纯本地脚本动态效果：金光天使真扇翅 vs 暗夜赛博满屏拉丝烟花](docs/showcase/live_motion_dual.gif)

![官方 1:1 UI 四景实机模拟总览](docs/showcase/preview_4in1_loupe.jpg)

</details>

---

## 怎么用？

### 方式一：直接交给 AI（推荐 · WorkBuddy / Claude Code / Cursor 等）

在 **WorkBuddy / SkillHub** 中搜索安装后直接使用；也可以把本仓库链接和你的想法发给任意 AI Agent，它会自动按工作流开工：

```text
请先学习这个开源 Skill 仓库：https://github.com/xsk-code/sankan-wx-redcover

帮我做一套「暴富柴犬扭蛋机」破框动态微信红包封面：
顶部一只毛绒小柴犬扒边探头，主图做成红白糖果扭蛋机，让「開」字刚好落在旋钮上，
用本地脚本加上免费动效并补齐聊天气泡挂件，
做好手机全流程预览和体检后再打包交给我。
```

> **环境小提示**：做静态封面、破框异形挂件、24fps 动态挂件和 GIF 预览**不需要装 FFmpeg**；只有导出 MP4 动态封面或有声故事视频时才需要 `ffmpeg`。

### 方式二：本地命令行 / 环境准备

<details>
<summary>展开查看本地依赖安装与 CLI 用法</summary>

| 依赖项 | 是否必需 | 覆盖范围 |
| :--- | :---: | :--- |
| **Python `>= 3.10`** | 必需 | 全流程运行环境 |
| **`uv`**（或 `pip install -r requirements.txt`） | 推荐 | 自动解析并安装核心 Python 依赖（精确锁定 `pillow==11.3.0` + `numpy==2.2.6`，**配乐合成也是纯 NumPy 实现，无需装任何 DAW/音源库**） |
| **`ffmpeg`（含 `ffprobe`）** | 音视频必需 | 动态封面 MP4（`quick-video`/`living-cover`/`transcode-video`）、故事配乐混流进 MP4 / 导出 `.m4a`（`story-audio`/`mux-audio`）、1080p 预览及 MP4 音视频体检（`validate`）；静态图、挂件 ZIP、GIF 预览与纯 `.wav` 音频合成无需 `ffmpeg` |
| **中文字体** | Linux 必需 | macOS/Windows 自带；Linux 建议装 `fonts-noto-cjk` 用于生成中文安全区与预览看板 |

```bash
# 由用户按系统自行准备依赖（以下均为用户侧手动安装参考，不要求 AI 提权安装）
brew install uv ffmpeg                              # macOS（Homebrew）
winget install astral-sh.uv Gyan.FFmpeg             # Windows（winget）
# Linux（Ubuntu / Debian 等）：请用户自行通过系统包管理器或官方静态包准备 uv、ffmpeg 与 fonts-noto-cjk 字体

git clone --branch v1.5.1 --depth 1 https://github.com/xsk-code/sankan-wx-redcover.git
cd sankan-wx-redcover

# 查看全部子命令（uv 会自动解析脚本内联依赖）
uv run scripts/hb.py --help

# 一键导出任意套件的全流程手机实机演示视频
uv run scripts/hb.py preview-flow --source-dir <工作目录>/build --out preview/full_flow.mp4 --frame iphone
```

</details>

---

## 详细文档与能力清单

- [SKILL.md](SKILL.md)：给 AI 看的完整工作流与全部子命令手册
- [references/review-rules.md](references/review-rules.md)：微信红包封面官方审核红线、防诱导规范、证明材料与平台设定全手册
- [references/wechat-spec.md](references/wechat-spec.md)：2026 微信红包封面全形态像素规范与禁区坐标
- [references/prompt-playbook.md](references/prompt-playbook.md)：防 UI 污染、防露方角的分层提示词范式
- [references/submission-checklist.md](references/submission-checklist.md)：前置资质与平台设定核对、内容合规自查、真机复查与常见驳回避坑清单
- [CHANGELOG.md](CHANGELOG.md) · [CONTRIBUTING.md](CONTRIBUTING.md)

---

## 开源协议与免责声明

- 本仓库源代码、1:1 原创程序化预览 UI 渲染器、提示词模板与文档全部基于 [MIT License](LICENSE) 开源（不捆绑任何微信官方图像文件，详见 [NOTICE](NOTICE)）。
- 本项目为独立社区开源工具，**与腾讯公司及微信团队无任何官方关联或背书**，“微信”“微信红包封面”及相关商标归腾讯公司所有。
- 本工具仅提供规格体检、本地动效渲染、离线 UI 预览与纯净素材打包等工程辅助；最终审核标准与结果以微信红包封面开放平台为准。
