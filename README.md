<div align="center">

# 三看·微信红包封面助手 (`sankan-wx-redcover`)

**一句话或一张图，让 AI 帮你做出能破框、会动、带配乐、直接能提审的微信红包封面**

[![Release](https://img.shields.io/badge/Release-v2.1.0-f59e0b?style=flat-square)](CHANGELOG.md)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3b82f6?style=flat-square)](requirements.txt)
[![License](https://img.shields.io/badge/License-MIT-10b981?style=flat-square)](LICENSE)
[![CI](https://img.shields.io/github/actions/workflow/status/xsk-code/sankan-wx-redcover/ci.yml?style=flat-square&label=CI)](https://github.com/xsk-code/sankan-wx-redcover/actions/workflows/ci.yml)

<br/>

[能做出什么](#能做出什么) · [核心效果](#核心效果) · [怎么用](#怎么用) · [详细文档](#详细文档)

</div>

---

## 能做出什么

从静动态主封面、三面破框挂件、聊天气泡挂件，到带配乐的封面故事与可直接上传平台的全套物料，全部一站生成并按真实微信效果预览好再打包交给你。

![四大核心场景实测作品展示：锦鲤瑞金（新春国潮烫金）、福气柴宝（个人宠物定制）、鎏金臻礼（品牌礼盒破框）、宋韵折梅（极简新中式留白）](docs/showcase/hero_4styles.jpg)

| 锦鲤瑞金 · 新春国潮烫金 | 福气柴宝 · 个人宠物定制 | 鎏金臻礼 · 品牌礼盒破框 | 宋韵折梅 · 极简新中式留白 |
| :--- | :--- | :--- | :--- |
| **工笔漆器三面破框**<br/>朱红云锦底配跃波双锦鲤与荷莲，顶设鎏金飞檐拱冠与双侧卷草边框，气泡上下配小金鲤与红莲 | **3D 暖光宠物实景**<br/>萌柴坐稳暖阳窗台抱元宝，配中国结爪印顶饰，气泡上探戴帽小柴、下托元宝金橘 | **高定实物礼盒拟态**<br/>祖母绿荔枝纹盒盖搭配竖条纹盾徽，香槟金缎带蝴蝶结与茶罐松露从盒顶破框而出 | **水墨留白折枝破框**<br/>烟雨青黛天青宣纸衬远山孤舟，朱砂红梅折枝轻跨卡顶，气泡上下缀梅枝与飘落花瓣 |

---

## 核心效果

### 1. 主图与聊天气泡真正联动，不压脸、不生硬

告别发红包时气泡只剩纯色或文字盖住主角脸的尴尬：画面主角刚好落在气泡右侧清晰透出的位置，祝福语不挡脸，头饰和手里抱的装饰还能直接从气泡上下边缘自然伸出来。

![金橘好运羊三合一实机效果展示：三面破框拆红包页、气泡上下无缝破框与封面故事](docs/showcase/preview_4in1_loupe.jpg)

### 2. 不用学 AE，免费自动出动效与配乐

不用折腾专业剪辑软件，也不用烧钱用视频大模型：发出去就会动的三面破框挂件、带氛围微光的动态封皮，以及自带治愈配乐的封面故事一次配齐，还能直接看一遍在手机上的完整点开流程。

<div align="center">
<table>
  <tr>
    <td align="center" width="42%">
      <img src="docs/showcase/full_flow_preview.gif" alt="手机真机点开红包全流程效果演示" width="260" />
    </td>
    <td align="center" width="58%">
      <img src="docs/showcase/live_motion_dual.gif" alt="草莓郁金香羊与蓝调海边烟花羊动态破框同步演示" width="100%" />
    </td>
  </tr>
  <tr>
    <td align="center">
      <b>手机点开全流程实况</b><br/>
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

常见 AI 生图直接拿来做封面，很容易在花环边露出两个难看方角、气泡挂件变成生硬小方块、或者故事顶部的元素被挡住；这套工具在生成阶段就把这些问题避开，直接对标真实手机呈现。

![常见翻车效果与助手成品效果对比](docs/showcase/compare_fail_vs_skill.jpg)

### 4. 双幕封面故事：不下拉就好看，下拉更有惊喜

好友点进红包详情还没下拉时，主角小羊已经完整站在画面正中，不会截头切脚；轻轻往下拉展开全屏，顶部枝头和底部花路随之完整铺开。

<div align="center">
  <img src="docs/showcase/story_fold_compare.jpg" alt="封面故事未下拉与下拉展开全屏效果对比" width="88%" />
</div>

---

## 怎么用

### 1. 装上直接开聊：2.1 跨 Agent 弹窗向导一步到位（推荐）

在 **WorkBuddy / SkillHub / Claude Code / Cursor / Antigravity / Codex** 安装或引入本仓库后，哪怕你是第一次做红包封面，只需说一句「帮我做一个微信红包封面」，AI 就会通过 **4~5 轮渐进式弹窗（不支持弹窗的终端会自动转为编号选择）** 带你依次确定：

1. **起点与素材**：从零共创 / 丢给它参考图、宠物照或品牌 IP 锁风 / 或直接拿现成原图加工
2. **双轴风格 × 动静 × 声音**：先选「审美气质」（东方国风 / 极简素雅 / 潮流电音 / 萌趣治愈 / 奢华暗金 / 趣味脑洞）再选「画面工艺」（2D 插画 / 3D 渲染 / 实体手工 / 像素排版 / 实拍写真），搭配动静形态与声音方案
3. **主图与破框结构**：主图黄金窗构图、封面挂件摆放（顶跨连体 / 三面全包 / 双翼 / 真烟花 / 纯净不做）与聊天气泡双破框方式
4. **故事与防撕裂动效**：封面故事形态与安全动效自动过滤 → 固化 `design_blueprint.md` → **先出 A1 效果图让你点头定妆**，随后一条龙自动做完合成、动效、配乐、实机预览、过审体检和纯净 `dist/` 上传包

```text
请先学习这个开源 Skill 仓库：https://github.com/xsk-code/sankan-wx-redcover

我想做一套微信红包封面（主题：新年潮流电音派对，简称：电音派对），请启动 2.1 交互式创作向导一步步带我确认风格、动静、声音、挂件与故事；如果有需要我发参考图的地方再向我索要。
```

也支持直接一句话给足需求按老手快轨直出：

```text
请先学习这个开源 Skill 仓库：https://github.com/xsk-code/sankan-wx-redcover

帮我做一套「金橘好运羊」三面破框动态微信红包封面，祝福语用「大吉大利」：
1. 主封面走温柔油画棒绘本风，左下放装满金橘的小竹篮，主角小羊戴着红金蝴蝶结、抱紧金橘站在画面右侧，确保聊天发出去时气泡右侧能清晰露出小羊笑脸，头上和手里的金橘还能从气泡上下破框伸出来；
2. 配齐动态封面、会轻柔飘动的花环破框挂件，以及同款小羊带配乐的封面故事；
3. 做好手机全流程预览图和视频让我看看，确认合规没问题再整理成上传包交给我。
```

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

git clone --depth 1 https://github.com/xsk-code/sankan-wx-redcover.git
cd sankan-wx-redcover

# 查看完整命令手册与 2.1 向导选项树
uv run scripts/hb.py --help
uv run scripts/hb.py blueprint --list-options

# 生成 2.1 创作总蓝图 + 防撕裂校验 + 定制提示词
uv run scripts/hb.py blueprint --mascot "戴金丝边眼镜的橘猫DJ" --theme "新年电音派对" \
  --short-name "电音猫DJ" --aesthetic cyber_edm --craft render_3d \
  --pendant-layout wings_wrap --bubble-layout breakout_dual --work-dir work

# 从对齐主前景直裁生成 1:1 双破框气泡挂件 + 实机对比图
uv run scripts/hb.py bubble-breakout raw/fg_aligned.png build/bubble_pendant.png \
  --cover build/cover.jpg --greeting "大吉大利" --short-name "金橘好运羊"

# 一键导出全套 1:1 商业 3 合 1 展板、双模式气泡、折叠对比与全流程实机视频
uv run scripts/hb.py preview --cover build/cover.jpg --cover-pendant build/cover_pendant.png \
  --bubble-pendant build/bubble_pendant.png --story build/story_1.jpg \
  --out preview/suite_board.png --flow-mp4-out preview/full_flow.mp4 --flow-frame iphone
```

</details>

---

## 详细文档

- [SKILL.md](SKILL.md) — v2.1.0 完整制作流程与工具命令说明
- [references/creation-wizard.md](references/creation-wizard.md) — 2.1 跨 Agent 弹窗向导题库、双轴组合表与防撕裂矩阵
- [references/wechat-spec.md](references/wechat-spec.md) — 微信红包封面各尺寸、禁区与像素规范
- [references/prompt-playbook.md](references/prompt-playbook.md) — AI 绘画分层、双轴风格积木与防翻车提示词指南
- [references/review-rules.md](references/review-rules.md) — 官方审核规范与材料要求
- [references/submission-checklist.md](references/submission-checklist.md) — 提审前复查与避坑清单
- [CHANGELOG.md](CHANGELOG.md) · [CONTRIBUTING.md](CONTRIBUTING.md)

### 开源协议与免责声明

- 本仓库源代码、程序化预览 UI 渲染器、提示词模板与文档基于 [MIT License](LICENSE) 开源（不捆绑任何微信官方图像素材，详见 [NOTICE](NOTICE)）。
- 本项目为独立社区开源工具，**与腾讯公司及微信团队无任何官方关联或背书**，“微信”“微信红包封面”及相关商标归腾讯公司所有。
- 本工具仅提供规格体检、本地动效渲染、离线预览与打包辅助；最终审核结果以微信红包封面开放平台为准。
