# 三看·微信红包封面助手 (`sankan-wx-redcover`)

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-blue.svg)](requirements.txt)
[![Version](https://img.shields.io/badge/Release-v1.2.0-orange.svg)](CHANGELOG.md)
[![CI](https://github.com/xsk-code/sankan-wx-redcover/actions/workflows/ci.yml/badge.svg)](https://github.com/xsk-code/sankan-wx-redcover/actions/workflows/ci.yml)

> 把微信红包封面从 **创意生图 → 抠图破框 → 零成本真动效 → 1:1 实机预览 → 合规硬体检 → 纯净提审包打包** 的整条流程，封装成一个可跨 Claude Code / Cursor / Workbuddy / Antigravity 复用的开源 Agent Skill 与本地 CLI 工具箱。

![四款高冲击风格实机总览](docs/showcase/hero_4styles.jpg)

---

## 解决什么问题？

![AI 裸图翻车 vs 官方禁区诊断 vs Skill 修复对比](docs/showcase/compare_fail_vs_skill.jpg)

- **精准对位不压脸**：内置 2026 官方像素坐标，顶字清晰、「開」字借位严丝合缝
- **自动抠图不露角**：黑/白底一键去背，双翼全包顶角，彻底告别露方角与切残气泡
- **零成本出真动效**：不靠 AE、不买 AI 视频模型，纯本地脚本直出 24fps 动态挂件与无缝循环视频
- **提审前硬体检**：品红定位禁区越界，自动拦截残缺/白块，一键打包纯净上传包与提审清单

---

## 纯本地脚本直出真动效

![纯本地脚本动态效果：金光天使真扇翅 vs 暗夜赛博满屏拉丝烟花](docs/showcase/live_motion_dual.gif)

---

## 1:1 官方 UI 实机预览（含 2.4× 气泡放大验边）

![官方 1:1 UI 四景实机模拟总览](docs/showcase/preview_4in1_loupe.jpg)

---

## 快速上手

### 方式一：直接交给 AI Agent（推荐）

把本仓库链接和你的想法一起发给任意 AI Agent 工具（Claude Code / Cursor / Workbuddy / Antigravity 等）即可自动学习并开工：

```text
请先学习这个开源 Skill 仓库：https://github.com/xsk-code/sankan-wx-redcover

按它的工作流帮我做一套「暴富柴犬扭蛋机」破框动态微信红包封面：
顶部毛绒小柴犬扒边探头，本体做成红白糖果扭蛋机并把「開」字借位成旋钮，
用内置本地脚本加上金箔爆发动态效果（不调用外部付费视频模型），补齐聊天气泡挂件，
出完四景实机预览图、1080p 动态预览视频并通过全部体检后交给我。
```

> 也可以改换成「高饱和金光天使双翼」「暗夜赛博满屏烟花」「实物零食袋破框」等任意主题。

### 方式二：本地命令行直接使用

- **环境要求**：Python `>= 3.9`；推荐安装 [`uv`](https://docs.astral.sh/uv/) 实现零配置运行（或使用 `pip install -r requirements.txt`）；如需导出 MP4 动态封面/转码/1080p 预览，需本机安装 `ffmpeg`（Linux 建议同时安装中文字体包如 `fonts-noto-cjk`）。

```bash
git clone https://github.com/xsk-code/sankan-wx-redcover.git
cd sankan-wx-redcover

# 查看全部子命令（uv 会自动解析脚本内联依赖）
uv run scripts/hb.py --help

# 用内置示例目录一键体验全量硬体检
uv run scripts/hb.py validate examples/demo-spring-2027/dist --short-name "三看玩点AI"
```

---

## 文档与目录导航

- [SKILL.md](SKILL.md)：Agent Skill 主工作流与全子命令调用手册
- [references/wechat-spec.md](references/wechat-spec.md)：2026 微信红包封面全形态像素规范与禁区坐标
- [references/prompt-playbook.md](references/prompt-playbook.md)：防 UI 污染、防露方角的 6 大高冲击分层提示词范式
- [references/submission-checklist.md](references/submission-checklist.md)：前置资质核对、真机复查与常见技术驳回避坑清单
- [examples/demo-spring-2027/](examples/demo-spring-2027/)：全形态端到端脱敏演示样例
- [CHANGELOG.md](CHANGELOG.md) · [CONTRIBUTING.md](CONTRIBUTING.md)

---

## 开源协议与免责声明

- 本仓库源代码、脚本、提示词模板与文档基于 [MIT License](LICENSE) 开源。
- 本项目为独立社区开源工具，**与腾讯公司及微信团队无任何官方关联或背书**。“微信”及相关官方界面元素归腾讯所有；[assets/masks/](assets/masks/) 中的参考遮罩仅用于本地离线预览模拟与开发对位学习，不包含在 MIT 再分发授权范围内，详见 [NOTICE](NOTICE)。
- 本工具仅提供规格体检、本地动效渲染、离线 UI 预览与纯净素材打包等工程辅助；最终审核标准与结果以微信红包封面开放平台为准。
