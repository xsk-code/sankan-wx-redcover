# 安全区提示词工程与风格手册

---

## 一、反 UI 污染违禁词表（写 Prompt 时必须剔除）

生图模型见到以下词时，极易把微信的红色弹窗、圆形「开」字按钮、头像框画进图里，导致提审直接被拒：

- **禁止中文词**：`红包封面`、`微信红包`、`拆红包`、`开字按钮`、`红包界面`、`红包弹窗`、`领红包`、`手机界面`、`mockup`、`样机`、`边框模板`
- **禁止英文词**：`red packet`、`red envelope`、`WeChat UI`、`open button`、`interface`、`app screenshot`、`card frame`、`mockup`、`gold coin button in center`

**正确替代写法**：
- 用 `vertical 3:4 festive poster illustration` / `edge-to-edge full-bleed artwork` 描述画幅；
- 用 `clean uncluttered upper third with soft atmospheric background` 控制顶部留白；
- 用 `center-upper focal subject, calm continuous background texture extending cleanly to the bottom edge` 控制构图与底边延伸。

---

## 二、标准安全区通用 Prompt 骨架

### 1. 主封面通用结构（适配 GPT Image / Gemini / 即梦 / Midjourney / Seedream）

```text
[画面风格与质感]，[核心主体与动作描述，如：一只戴着红金丝绸围巾的圆润萌宠/瑞兽，微笑抱拳]，
构图严格遵守 3:4 竖版全画幅铺满（已校准 2026 官方像素坐标）：
- 顶部 37% 区域（y=0~468px）保持干净简洁的[深红/暖金/墨蓝]柔和渐变与极淡祥云暗纹，没有任何文字、Logo 或人物头部侵入（衬托微信白色昵称与祝福语）；
- 核心主体位于画面黄金全露出区（纵向 38%–82% 区间），表情生动清晰；
- 底部 85%–100% 为系统红色弧线与圆形「開」字按钮区（按钮真实圆心在纵向 98.4% / 1258px，半径 149px），避开人脸与关键细节，或设计柔和同心装饰环做借位机关；
- 背景纹理与材质自然延续直达最底边，绝不留白、不画边框、不画按钮、不出现任何文字或 UI 界面。
高清精细插画，sRGB 暖色调，色彩饱和通透，--ar 3:4
```

### 2. 破框异形挂件独立层 Prompt（配合 `hb.py prep-pendant` 一键抠图对齐 `1053×1746` / `480×384`）

```text
纯黑背景（#000000，适合发光/羽翼/金属）或纯白背景（#FFFFFF，适合毛绒/零食实物）上独立孤立的破框装饰组件：
- 方式 A（角色/实物破框）：跨坐在顶边中段的立体主体（如探头萌宠双爪扒边、从纸袋顶口冲出的巨型零食），轮廓饱满紧凑；
- 方式 B（三面光翼/华丽外框）：左右严格对称展开的双翼或华丽云纹外框，顶部左右两翼肩厚实饱满、完整包覆矩形左上/右上两顶角（严禁做成单薄圆拱切掉顶角导致露白方角！），中央留空；
- 方式 C（暗夜烟花款）：无需 AI 生成静态顶部弧形烟花！直接运行 `hb.py animate-pendant none out.zip --motion firework_burst --static-out cover_pendant.png` 纯程序化生成全宽+三面连续拉丝真烟花；
- 气泡挂件防残缺铁律：优先直接复用已定稿的完整封面挂件跑 `hb.py prep-pendant <封面挂件> out.png --type bubble --layout bubble_top`；若单独生图必须用 **1:1 正方画幅**、仅画探头头像/半身（不画全身底座）、四周留白 ≥20%，严禁手写盲裁脚本切片。
风格与主画面的[风格关键词]完全一致，四边留出充足边距不裁切，无文字，无完整方框，只绘制装饰组件本身。
```

---

## 三、6 套春节高频视觉风格配方

| 风格编号 | 风格名 | 关键词配方 | 顶部衬白字适配度 |
| :--- | :--- | :--- | :--- |
| **S1** | 国潮工笔烫金 | `modern Chinese gongbi illustration, crimson & antique gold foil accents, silk texture, fine ink linework, warm festive glow` | 极佳（深红底衬白字极清晰） |
| **S2** | 毛绒盲盒 3D | `cute blind-box 3D character, soft flocked plush & matte vinyl texture, studio rim lighting, clean warm vermilion gradient backdrop` | 极佳（注意顶部打光勿过曝） |
| **S3** | 剪纸光影立体 | `layered Chinese paper-cut shadow box art, backlit warm amber paper layers, delicate cloud silhouettes, clean upper negative space` | 极佳 |
| **S4** | 极简新中式留白 | `minimalist contemporary Oriental aesthetic, deep cinnabar red textured rice paper, subtle gold leaf splatter, restrained composition` | 极佳（商务/品牌客户首选） |
| **S5** | 像素复古电玩 | `16-bit cozy pixel art illustration, festive lantern night market vibe, crisp pixel edges, clean deep indigo night sky on top third` | 良好（顶部用深夜空） |
| **S6** | 个人 IP / 宠物定制 | `keep reference character/pet facial features, festive silk vest, warm studio portrait framing positioned in middle-upper zone` | 需手动确认顶部留空 ≥ 35% |

---

## 四、5 套高视觉冲击进阶构图范式（对应 `hb.py prompts --style`）

除上述基础画风外，以下 5 套经社媒实测具有极高停滑率与高级感的**通用结构范式**，均已内置进 `uv run scripts/hb.py prompts --style <风格名>`，可自由替换任意角色、IP、品牌或年份主题：

> **两条破框美学防坑铁律（写 Prompt 与选图必查）**：
> 1. **严禁顶部单薄圆拱露方角**：微信红包主体永远是实心圆角矩形（两顶角位于挂件画布 `(48,114)` 与 `(1005,114)`）。若挂件做拱形或三面外框，必须在左右两顶角用厚实羽翼/云纹/转角实体完全包覆方角，否则会在弧线外侧露出两个奇怪的硬方角；若做角色/实物破框，则紧凑跨坐在顶边中段。
> 2. **严禁上下重复双主角**：若顶部破框挂件已放主角头像，主封面不要再画一只一模一样的同款头像；改用「一体破框（如油纸袋身+破框巨型零食）」或「叙事分工（顶盖萌宠+透明扭蛋仓/借位机关）」。
> 3. **2026 官方精确借位坐标**：在 `957×1278` 主封面中，顶部系统文字占 `y = 19.6%–36.4%`；底部红色弧线起于 `y ≈ 86%`，金色「開」字按钮真实圆心在 **`y = 98.4%`（`1258px`，半径 `149px`）**。

| `--style` 参数 | 范式名称 | 核心视觉策略与安全区技巧 | 推荐零成本动效搭配 |
| :--- | :--- | :--- | :--- |
| **`packaging`** | 实物 / 零食包装破框拟态 | 把 3:4 主封面伪装成真实立体包装正面（袋身不重复画主角）；顶部净色袋面衬白字；唯一巨型立体零食/主角跨坐顶沿冲出破框；底部圆心 `98.4%` 留作借位封口贴。 | 挂件：`gold_explosion`<br>视频：`burst_gold` |
| **`obsidian_gold`** | 暗黑鎏金 / 3D 浮雕碎光 | 黑曜石纯黑暗底 + 3D 液态流动鎏金与冰蓝琉璃浮雕；三面外框挂件须在两顶角做实体羽翼/云角全包覆（零露方角）。 | 挂件：`gold_explosion` 或 `sparkle_breathe`<br>视频：`burst_gold` 或 `gold_sweep` |
| **`peek_interact`** | 萌宠探头破框 + 借位机关 | 顶盖挂件由主角扒边探头；主封面改为互动场景（如透明扭蛋球仓、满满元宝箱），底部 `98.4%` 配同心浅金槽环让「開」字严丝合缝变身旋钮。 | 挂件：`bounce_peek` 或 `gold_explosion`<br>视频：`burst_gold` |
| **`night_firework`** | 暗夜霓虹满屏真烟花 | 深墨蓝星空底衬托顶部白字，主体带强霓虹边缘光；**严禁生成静态顶部弧形烟花贴图**，直接用内置 `firework_burst` 纯程序化引擎输出覆盖顶宽两角+左右双侧瀑布的连续拉丝真烟花，配合 `firework_blast` 满屏稳固无抖动真烟花。 | 挂件：`firework_burst`（输 `none`）<br>视频：`firework_blast` |
| **`angel_wings`** | 高饱和神圣金光西方天使光翼 | 极高饱和度炽热流金 + 圣光体积射线 + 皇家深蓝/绯金天穹；一对巨大对称西方金光大天使翅膀从两顶角**完全包覆卡片方角**并向左右两侧霸气展开，纯脚本驱动翅膀真实优雅扇动。 | 挂件：`wing_flap`<br>视频：`angel_radiance` |

---

## 五、分层母版同源派生法（一套设计出齐普通 + 异形）

1. **底层（背景氛围层 `957×1278`）**：独立生成纯氛围底图（无主体），保证四边纹理自然延续。
2. **中层（核心主体层，透明 PNG）**：摆放于 `y = 470 ~ 620 px` 黄金带，确保不撞「开」按钮圆心。
3. **顶层（破框延伸层，透明 PNG）**：将耳朵/帽檐/祥云/花枝放在超出 `957×1278` 的外沿，导出至 `1053×1746` 封面挂件；再抽一个轻巧角饰导出至 `480×384` 气泡挂件。
4. 合并「底层 + 中层」= **主封面图**；保留「顶层」= **异形挂件**，两层天然严丝合缝对齐。
