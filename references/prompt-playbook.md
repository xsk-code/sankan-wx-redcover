# 安全区提示词工程与风格手册

---

## 一、反 UI 污染与反诱导操作违禁词表（写 Prompt 时必须剔除）

生图模型见到以下词时，极易把微信的红色弹窗、圆形「开」字按钮、截屏状态栏、鼠标手、播放键或指引箭头画进图里，导致提审直接被拒：

- **禁止中文词**：`红包封面`、`微信红包`、`拆红包`、`开字按钮`、`红包界面`、`红包弹窗`、`领红包`、`手机界面`、`mockup`、`样机`、`边框模板`、`截屏`、`手机状态栏`、`聊天界面`、`录屏框`、`鼠标指针`、`鼠标手`、`手指点击`、`播放按钮`、`三角播放键`、`进度条`、`指引箭头`、`假按钮`、`点击查看`、`点击领取`、`关注`、`二维码`、`小程序码`、`条形码`、`微信号`、`联系方式`、`商品实物照`、`促销价`
- **禁止英文词**：`red packet`、`red envelope`、`WeChat UI`、`open button`、`interface`、`app screenshot`、`card frame`、`mockup`、`gold coin button in center`、`screenshot`、`status bar`、`mouse cursor`、`hand pointer`、`play button`、`play triangle`、`progress bar`、`pointing arrow`、`CTA button`、`QR code`、`barcode`、`phone number`、`watermark`、`promotional price tag`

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
- 核心主体位于画面黄金全露出区（纵向 38%–82% 区间），表情生动清晰；**若要做聊天气泡右侧透出一体联动（双端一图通吃）**，把主角面部/花冠/道具（或「主体右偏面朝左、左手向左前方抛撒」的重心）安排在 **右侧黄金透明窗 `x=60%–97%, y=36.8%–63.7%`**（仅 23%–55% 极薄橙罩、零祝福语遮挡），而中央 `x=35%–60%` 为 65%–93% 重橙遮罩区；
- 底部 85%–100% 为系统红色弧线与圆形「開」字按钮区（按钮真实圆心在纵向 98.4% / 1258px，半径 149px），避开人脸与关键细节，或设计柔和同心装饰环做借位机关；
- 底图纹理与材质自然延续直达最底边，但**所有独立前景图案（角色、耳朵、祥云、花枝、两侧装饰）必须收束在左右 ≥8% 安全留白（`x=76..881`）以内**，严禁紧贴左右画布边缘出现半朵云、半只角等硬裁切痕迹；
- 绝不留白、不画边框、不画按钮、不出现任何文字或 UI 界面。
高清精细插画，sRGB 暖色调，色彩饱和通透，--ar 3:4
```

### 2. 破框异形挂件独立层 Prompt（配合 `hb.py assemble-pendant` / `prep-pendant` 一键对齐 `1053×1746` & `480×384`）

#### 2A. 三面外框 / 祥云 / 花边推荐：「模块化 1:1 零畸变元件组」（配合 `hb.py assemble-pendant`）
微信侧边可编辑通道单侧最大仅 `96px`（扣除外安全留白实际约 `86px`，占画宽 `8.2%`），AI 直接画整张 2:3 三面框往往侧边占 `15%–23%`（硬塞必压扁拉长、顶缝悬空）。改用 **先按裁切线约束独立生成 4 枚正常比例元件 + `hb.py assemble-pendant` 1:1 拼装**，可得 100% 圆润饱满、正常造型、零畸变、零裁切效果：
```text
1) 立体顶冠（1:1 或 4:3，纯黑 #000000 或纯白底，四周留白 ≥15%）：
   画有立体纵深的蛋糕顶冠、立体蝴蝶结或立体祥云拱冠。排版后主体明确向上探出卡片顶边 y=114 达 40–90px，中段下缘厚实平稳，压住顶边且无黑缝。轮廓完整闭合，无文字、无直角外框。避免细扁平直横条及中段下缘悬空的陡峭倒 V 尖拱。
2) 左上包角簇（1:1 正方图，纯黑 #000000 或纯白底，四周留白 ≥12%）：
   呈实心 L 形紧致包裹左上直角的饱满[祥云/羽翼/花卉]转角饰件，云团/花叶之间紧密重叠实心无缝（严禁云间夹出封闭黑洞或空隙！），左上角厚实饱满、向右和向下自然收细衔接顶冠与侧边，描边 100% 闭合，无裁切。
3) 侧边独立小单元（3:4 竖图 1~2 款，纯黑 #000000 或纯白底，四周留白 ≥18%）：
   单枚独立、比例正常自然（严禁提前拉扁压瘦）、上下左右轮廓 100% 完整闭合的竖向[祥云卷/灯笼穗/花串]挂饰单元，造型精巧修长，供脚本按 84px 合法通道 1:1 等比串联排布在左右侧边。
4) 独立气泡小徽章（1:1 正方图，纯黑 #000000 或纯白底，四周留白 ≥20%）：
   画紧凑饱满、有立体纵深的迷你主角探头头像或迷你[祥云+元宝]顶饰。排版后跨骑气泡顶边 y=60，下缘落在 y=66..92。高反差描边闭合、无细扁平直横条、无底座、无文字。
（拼装抠图与防裁切铁律：1. **严禁对 AI 挂件原图做手工 `im.crop()` 切主体**，去水印仅涂抹右下角局部色块，完整图交给 `assemble-pendant` 自动抠图裁边，否则底缘水平一刀切会被门禁阻断；2. 带蜡烛/火焰/光晕/金粉的黑底元件必须用 `--bg-mode auto` 或 `--bg-mode black` 避免光晕留黑斑；仅无光晕的纯硬边暗红实心件才用 `--bg-mode edge`。）
```

#### 2B. 单件跨坐破框 / 双翼 / 烟花 Prompt（配合 `hb.py prep-pendant`）
```text
纯黑背景（#000000，适合发光/羽翼/金属）或纯白背景（#FFFFFF，适合毛绒/零食实物）上独立孤立的破框装饰组件：
- 方式 A（角色/实物破框）：画跨坐在顶边中段的立体主体（如双爪扒边的探头萌宠、有夹层的蛋糕顶冠或厚实的立体蝴蝶结）。排版后主体从 y=114 向上探出 40–90px，下缘压边且无黑缝。轮廓饱满紧凑，避免细扁平直横条；
- 方式 B（对称双翼/细边整框）：若画整框必须用 **9:16 竖版构图**，左右侧边单侧占画宽 **≤8.5%**（确保形变压缩比 ≤1.15×，超标将被 `prep-pendant` 直接拦截），且顶部中段下缘须厚实饱满能压住 `y=114` 卡片顶边不留黑缝；
- 方式 C（暗夜烟花款）：无需 AI 生成静态顶部弧形烟花！直接运行 `hb.py animate-pendant none out.zip --motion firework_burst --static-out cover_pendant.png` 纯程序化生成全宽+三面连续拉丝真烟花；
- 气泡挂件 5 条生图与排版赛道（支持 **直裁延续破框**、**导图联动**、单顶饰 & **上下双侧贯通破框**）：
  - **Track D（`hb.py bubble-breakout`，直裁延续双破框首选）**：主封面按右侧黄金窗（`x=60%–97%, y=36.8%–63.7%`）构图后，直接将对齐的 `957×1278` / `1053×1746` 主前景（来自 `split-shaped --save-master-fg`）交给 `hb.py bubble-breakout <前景> out.png --cover <主封面>`。引擎以 `2×` 超采样投影、锁死 `y=60` / `y=324` 余弦渐隐接缝、软收束防压扁（`p<=1.8`）并支持 `--top-overlay`/`--bottom-overlay` 叠加迷你顶标或底角飞钞/饰件（内缘禁区清零、零硬切边、零白角）。
  - **Track S（`--layout bubble_linked`，一体穿框导图联动）**：先运行 `hb.py bubble-link-guide <主封面> --out-dir build` 导出精准映射的 `480×384` 底版与 `750×384` 预览参考，然后顺着主封面右透窗 (`x=60%–97%, y=36.8%–63.7%`) 里露出的头饰/花冠/道具/藤蔓向上（`y=0..96`）和向下（`y=312..384`）自然延展生长出一整套破框装饰（严禁在顶部另画第二只缩小版重复主角！），再用 `hb.py prep-pendant <原图> out.png --type bubble --layout bubble_linked --cover <主封面>` 原坐标保留处理，自动清空 `y=96..312` 并柔和羽化接缝。
  - **Track A（`--layout bubble_top`，单顶饰）**：用 **1:1 正方画幅** 独立小图标/角饰原图（四周留白 ≥20%）跑 `hb.py prep-pendant ... --type bubble --layout bubble_top`（或 `assemble-pendant --bubble-out`），跨骑顶边 `y=60`（严禁从宽幅三面封面挂件顶缘硬截成扁条）。
  - **Track B（`--layout bubble_through`，单图上下贯通破框）**：用 **1:1 或 4:5 立式完整主体**（如整盘砂糖橘、立式萌宠/玩偶、花篮等，上下两端都有丰富剪影、四周留白 ≥12%）跑 `hb.py prep-pendant <完整主体原图> out.png --type bubble --layout bubble_through`。脚本会等比将其纵贯 `y=4..380`，同时在顶部 `y=0..96` 和底部 `y=312..384` 实色破框，并在气泡内侧缘自动做平滑羽化接力、严格清空 `y=96..312`；配合 `preview --bubble-crop-y-ratio` 可把气泡底图中的主体与上下挂件对齐！
  - **Track C（`--layout bubble_wrap`，上下双配件成对破框）**：分别准备 1:1/4:3 的顶部饰件与底部小饰件（如顶花结 + 底祥云/橘瓣底座），跑 `hb.py prep-pendant <顶部原图> out.png --type bubble --layout bubble_wrap --bottom <底部原图>`，上下分别跨骑 `y=60` 与 `y=324` 双边破框。
风格与主画面的[风格关键词]完全一致，四边留出 ≥8%–10% 充足边距不裁切，无文字，无完整方框，只绘制轮廓完整闭合的装饰组件本身。
```

#### 2C. 无缝跨界连体破框（顶部/左右挂件与主封面联动，配合 `hb.py split-shaped`）
当设计思路是「**同一个完整主体（立体多层蛋糕、探头大主角、缠绕祥云/双翼/花蔓）横跨卡片顶边 `y=114` 和/或左右边 `x=48 / x=1005`，外侧在挂件破框、内侧自然延续进主封面**」时，走 **纯净底图 + 完整跨界前景 → `hb.py split-shaped` 自动像素对齐 + 羽化图层接力**：
```text
1) 封面背景底图（3:4 竖图，作为 --bg）：
   只画纯净氛围背景底纹与下段配角/留白，顶部 y=0..40% 保持干净纯色/暗纹（绝不在背景里重复画同一个蛋糕/主角，同时确保 y=250..465 白色昵称与祝福语区高反差清晰）。
2) 跨界破框前景（纯黑 #000000 或纯白底，四周留白 ≥15%，作为 --fg）：
   - 顶部跨界（--layout top_relay --protrude-ratio 0.35）：1:1 或 4:5 完整立体主体；切点 y=114 落在蜡烛/头冠/双耳等自然延展处，绝不拦腰切五官（确保在封面列表/聊天气泡单看 my_cover.jpg 时也完整自然）。
   - 顶+左右三面连体包裹（--layout full_wrap）：2:3 或 3:4 环绕式祥云/羽翼/飘带/龙身，左右与主图联动区收束在红盖上方（y=114..1200）；微信红盖区两侧（y≥1202）因主封面被原生红盖遮挡不可接力，下段侧饰改传 `--side` 独立收在 86px 通道内。
3) 动效防撕裂规范：
   跨界联动挂件严禁使用刚体位移动效（float/swing/bounce_peek/pulse 会撕裂接缝），主封面严禁走 `living-cover`；动态化请选无位移/锚定模式（顶跨用 `halo_breath`/`sparkle_breathe`/`ribbon_wave`/`firework_burst`；左右连体用 `halo_breath`/`sparkle_breathe`/`firework_burst`/`gold_explosion`）+ 底图稳固的 `quick-video`。
```

### 3. 封面故事通用结构（`750×1250` 3:5 竖屏双幕构图，严禁诱导操作元素）

```text
[画面风格与质感]，[核心主体与完整故事场景描述，如：角色在灯火暖意的新春市集或工作室中创作/送祝福]，
构图严格遵守 3:5 竖版双幕五段式真机坐标（750×1250px）：
- 0%–19.7% 顶部下拉顶幕彩蛋区：绘制天空、彩虹、云霞或飘浮点缀（未下拉时藏于屏外，下拉全屏完整展开）；
- 19.7%–28.0% 顶部柔和留白过渡带（全屏展示无黑框遮挡），保持通透干净背景；主角头顶稳落在 26%–30% 防贴顶，眼嘴核心区在 32%–48%，全身主体饱满呈现在 28%–72%（确保未下拉首屏一眼完整且不被底弧 72%–78.7% 的 ⌄ 胶囊压脸）；
- 78.7%–100% 底部前景收尾与纹理延伸至底边，88%–95% 居中区域保持均匀纹理以衬托白色品牌名；
- 画面主体与独立装饰（祥云、灯笼、花枝、道具）全部收束在左右 ≥8% 安全留白（x=60..690）以内，绝不把独立图案硬切在左右边缘；
- 纯粹的原创艺术场景表达，所有播放或跳转入口由微信客户端原生渲染，画面本身绝不模拟任何交互控件。
【绝对禁止（微信官方封面故事红线）】：
严禁出现任何诱导用户操作的元素——包括手机/电脑截屏、状态栏、聊天界面、录屏边框、鼠标指针/鼠标手、手指点击图标、播放按钮/三角形播放键、进度条、指引箭头、假按钮框、“点击/关注/长按/领取”引导文案；同时严禁出现二维码、小程序码、条形码、微信号/联系方式、商品实物直拍硬广、促销文案、水印或未授权第三方 Logo。
高清精细插画，sRGB 色彩通透，--ar 3:5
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
| **`packaging`** | 实物 / 零食包装破框拟态 | 把 3:4 主封面伪装成真实立体包装正面（须用原创插画/卡通化虚拟包装表现，严禁直接放真实在售商品实拍图或未授权品牌包装；袋身不重复画主角）；顶部净色袋面衬白字；唯一巨型立体零食/主角跨坐顶沿冲出破框；底部圆心 `98.4%` 留作借位封口贴。 | 挂件：`gold_explosion`<br>视频：`burst_gold` |
| **`obsidian_gold`** | 暗黑鎏金 / 3D 浮雕碎光 | 黑曜石纯黑暗底 + 3D 液态流动鎏金与冰蓝琉璃浮雕；三面外框挂件须在两顶角做实体羽翼/云角全包覆（零露方角）。 | 挂件：`gold_explosion` 或 `sparkle_breathe`<br>视频：`burst_gold` 或 `gold_sweep` |
| **`peek_interact`** | 萌宠探头破框 + 借位机关 | 顶盖挂件由主角扒边探头；主封面改为互动场景（如宽窗透明扭蛋球仓、满满元宝箱），底部 `98.4%` 配同心浅金槽环让「開」字严丝合缝变身旋钮。 | 挂件：`bounce_peek` 或 `gold_explosion`<br>视频：`burst_gold` |
| **`night_firework`** | 暗夜霓虹满屏真烟花 | 深墨蓝星空底衬托顶部白字，主体带强霓虹边缘光；**严禁生成静态顶部弧形烟花贴图**，直接用内置 `firework_burst` 纯程序化引擎输出覆盖顶宽两角+左右双侧瀑布的连续拉丝真烟花，配合 `firework_blast` 满屏稳固无抖动真烟花。 | 挂件：`firework_burst`（输 `none`）<br>视频：`firework_blast` |
| **`angel_wings`** | 高饱和神圣金光西方天使光翼 | 极高饱和度炽热流金 + 圣光体积射线 + 皇家深蓝/绯金天穹；一对巨大对称西方金光大天使翅膀从两顶角**完全包覆卡片方角**并向左右两侧霸气展开，纯脚本驱动翅膀真实优雅扇动。 | 挂件：`wing_flap`<br>视频：`angel_radiance` |
| **`dreamy_3d`** | 梦幻国风 / 3D 潮玩双层分离（整机 Q 弹） | **1_底幕**纯画深绯星夜与云海（不画本体）；**1b_独立3D主体**在纯蓝幕 `#0038FF` 棚拍高精 Octane 3D 潮玩/机台，配合 `hb.py living-cover` 实现整机悬浮 Q 弹扭动 + 轮廓光/扫光/2.5D 视差 + 第 0 帧端正静态图。 | 封面：`living-cover --motion wiggle_bounce --lighting warm_gold`<br>挂件：`float` / `bounce_peek` |
| **`studio_3d`** | 通用 3D 立体棚拍（潮玩/产品/雕塑/机甲/礼盒） | **1_底幕**纯画 3:4 棚拍舞台负空间；**1b_独立3D主体**在纯蓝/绿幕按「三点布光 + 3/4 微透视倒角」棚拍，配合 `living-cover --lighting studio_rim\|cyber_neon\|warm_gold` 叠加实时轮廓光、表面扫光与背后体积光。 | 封面：`living-cover --lighting studio_rim`<br>单图扫光：`quick-video --preset studio_3d_sweep` |

> **通用 3D 立体感与光效指南（仅 3D 立体风格适用；2D 扁平/工笔/插画/像素等风格完全跳过本节，不受影响）**：
>
> **一、三点棚拍布光公式（解决 3D 发平/贴纸感）**：
> - **主光 Key Light**：45° 顶部柔光箱打亮受光面与明暗交界线，建立体积厚度；
> - **轮廓光 Rim Light**：高反差背边缘轮廓光将主体与底幕彻底剥离（`living-cover --lighting studio_rim|warm_gold|cyber_neon` 可在视频期自动补强动态轮廓光与表面扫光）；
> - **环境反射 Fill + 背后体积光**：让底幕光色温柔漫反射到主体暗部，并在主体背后渲染体积光束（前景物理遮挡后方光柱，瞬间拉开景深）。
>
> **二、5 大通用 3D 材质光追关键词**：
> | 3D 题材 | 推荐材质与光效关键词 |
> | :--- | :--- |
> | 潮玩盲盒 / 植绒毛绒 | `Octane render, blind-box vinyl & soft flocked plush texture, subsurface scattering, 45-degree softbox key light, crisp rim highlight` |
> | 商业产品 / 3D 礼盒 / 机台 | `C4D Redshift studio product shot, beveled chamfered frame, subtle 3/4 perspective depth, brushed champagne metal, warm internal LED backlight` |
> | 陶瓷 / 琉璃 / 玉雕 | `translucent liuli glass & glazed ceramic, Fresnel rim reflections, caustic warm inner glow, studio softbox specular` |
> | 液态金属 / 鎏金雕塑 | `liquid 24K brushed gold relief, high-contrast studio specular, anisotropic metal reflections, deep velvet ambient occlusion` |
> | 赛博机甲 / 透明亚克力 | `frosted acrylic & anodized metal, split cyan-magenta neon rim light, crisp bevel highlights, deep dark studio stage` |
>
> **三、通用 3D 防翻车 5 条铁律（适用于一切 3D 角色、产品与装置）**：
> 1. **优先 AI 光追而非纯代码 WebGL 低模**：质感核心必须依赖 Octane/C4D 级离线光追，再由本地脚本注入动态光效与弹性运动。
> 2. **微透视 + 倒角 + 拒绝无意义圆柱/死平色块**：所有 3D 壳体/礼盒/产品须有厚实倒角与微透视受光面，机台/展柜类保持宽幅窗口（85%–94%）与实体微件细节。
> 3. **单图补光 vs 分层动效分清入口**：单张成品 3D 封面用 `quick-video --preset studio_3d_sweep`（锁机位加棚拍扫光与轮廓泛光）；要让主体「活起来」扭摆/悬浮并带 2.5D 景深视差，必须用 `studio_3d` / `dreamy_3d` 双层分离配 `living-cover`。
> 4. **双方案静帧择优再进动效**：复杂 3D 主体先并行出 2 版静帧对齐结构与布光，选定后再批量渲染 72 帧。
> 5. **满幅裁切必清四角白角**：原图生成或缩放裁切时核查四极角，确保无几像素白角残留。

---

## 五、分层母版同源派生法（一套设计出齐普通 + 异形）

1. **底层（背景氛围层 `957×1278`）**：独立生成纯氛围底图（无主体），保证四边纹理自然延续。
2. **中层（核心主体层，透明 PNG）**：摆放于 `y = 470 ~ 620 px` 黄金带，确保不撞「开」按钮圆心。
3. **顶层（破框延伸层，透明 PNG）**：将耳朵/帽檐/祥云/花枝放在超出 `957×1278` 的外沿，导出至 `1053×1746` 封面挂件；再抽一个轻巧角饰导出至 `480×384` 气泡挂件。
4. 合并「底层 + 中层」= **主封面图**；保留「顶层」= **异形挂件**，两层天然严丝合缝对齐。

---

## 六、2026 实机双端饱满构图法与 AI 防翻车三大铁律（v2.1 实战验证）

### 1. 解决“主图完整饱满”与“气泡高度仅 26.9%”的根本方案：全身统一透视 + 气泡主题溢出破框法

老版微信聊天气泡曾将整张封面大幅缩小并水平镜像置于右半侧；而 **2026 现行微信实机气泡采用等宽 `97.7%` 满幅裁切，纵向仅露出主封面 `y = 36.8%–63.7%`（仅 `26.9%` 高度）**。若为把全身塞进 `26.9%` 而缩小主角，会导致主图严重缩水；若把人拦腰截半再硬拼台阶，则会产生前后透视割裂、且与封面故事全身坐姿矛盾。最优工程美术解法：

1. **主封面坚持「单一统一透视大全身」（占主封面 `y = 31%–94%`）**：
   - 将主角上半胸肩、头部与招牌伸手动作尺度放大（约占角色总高 `55%`），摆入 `y = 36.8%–63.7%`（右侧黄金窗 `x = 56%–95%`，动作舒展铺向左侧 `x = 6%–54%`）；头冠/顶珠落在 `y = 30.6%–36.8%` 破顶窗口；
   - 龙袍下摆、完整座椅与底部金珠/飞钞自然向下垂落到 `開` 按钮后方（`y = 85%–94%`），**单画一气呵成、零拼接断层、与封面故事空间完全自洽**！
2. **气泡上下双破框兼顾“同源延续 + 故事延伸”**：
   - **顶部（直接同源延续）**：将主前景在 `cover y >= 814` 处裁净清零防止截断膝盖渗出气泡下缘，通过 `hb.py bubble-breakout` 仅保留顶部越过 `y=60` 的真实帽珠/头冠/飞钞，并贴边 `y=60` 叠放迷你手写艺术字（与顶珠水平错开不遮挡）；
   - **底部（同风格雕塑感主题溢出）**：围绕主图“撒钱/献礼/花海”动作，以同一 `anchor_hero` 画风单独生成 `4:1` **全有机轮廓**主题溢出浪潮（如金元宝+金砖+金币+飞钞浪，严格禁止方盒子/硬木条/直线边缘），经 `--bottom-overlay` 贴沿 `y=324` 破框——视觉仿佛礼盒与撒钱动作直接穿透红包边缘溢出气泡，主图与气泡双双满分！

### 2. AI 角色一致性与排版避坑三大铁律

1. **铁律一 · 串行定妆锚点铁律（先审 `A1` 再传图生 `A4`）**：
   - 先生成并视觉验收 `1` 张核心完整大主前景（`A1`），将其锁定为视觉参考图后，再串行传入 `generate_image` 生成双幕故事图（`A4`）与气泡主题溢出件；
   - ❌ **反面案例**：仅靠文字 Prompt 并行盲生主角与封面故事，极易出现主图明快潮玩风 vs 故事图厚重古画风、甚至完全变成两个人物的严重裂变。
2. **铁律二 · 气泡零硬边方盒与贴边铁律**：
   - 使用 `--bottom-overlay` 时，主题元件必须采用全有机弧线边界（如起伏元宝波浪/云朵/花簇），与气泡上方的动作产生强因果联系，禁止硬贴生硬矩形底座盒；气泡顶部迷你标题须压低 `anchor_y` 紧贴 `y=60` 顶边，避免悬空。
3. **铁律三 · 手写艺术字保味修字铁律**：
   - 遇到繁难汉字缺笔（如「福」缺笔、「财」左右黏连），必须把原俏皮手绘书法图作为参考图进行局部保风修正或重构字形；
   - ❌ **反面案例**：为图省事退回呆板系统粗黑体电脑字导致整套潮玩情绪降级；抠除白底艺术字后忘记清理 `日/口/贝/月` 等封闭白底内孔，贴在珊瑚红底上露出刺眼白块。

---

## 七、2.1 双轴正交风格提示词积木（轴 A 审美气质 6 组 × 轴 B 画面工艺 5 组）与参考图锁风写法

为解决“国风 / 极简素雅 / 电音狂欢 / 3D”混在同一个维度难以组合的问题，2.1 提供 `--style guofeng | minimal_elegant | cyber_edm | cute_healing` 等 **12 套预设**，并支持在 `hb.py prompts` / `hb.py blueprint` 中传入正交双轴参数 `--aesthetic <轴A> --craft <轴B>` 自动拼接提示词积木。

### 1. 轴 A｜审美气质与情绪氛围积木（6 组 + 参考锁风）

| `--aesthetic` 参数 | 气质名称 | 核心中文/英文风格积木 | 顶部衬白字要点 |
| :--- | :--- | :--- | :--- |
| **`guofeng`** | 东方国风 | `东方国风宋韵雅致、祥云折枝纹样、古法烫金点缀 / oriental Chinese Song-dynasty elegance, auspicious cloud and plum blossom motifs, subtle antique gold foil` | 顶区采用沉静朱砂或远山黛青留白 |
| **`minimal_elegant`** | 极简素雅 | `极简留白高定美学、大面积负空间与特种宣纸丝绸肌理 / minimalist contemporary aesthetic, generous negative space, restrained luxury, fine paper grain` | 顶部 37% 绝对平整纯净，衬字如烫银印刷 |
| **`cyber_edm`** | 潮流电音 / 赛博狂欢 | `赛博电音派对舞台、冷暖双色高反差霓虹光晕与能量光环 / cyberpunk EDM rave party, high-contrast cyan-magenta neon rim lighting, deep indigo stage depth` | 顶部维持深午夜电光蓝紫星空净面 |
| **`cute_healing`** | 萌趣治愈 | `软萌治愈系温暖氛围、圆润可爱比例、柔光星尘 / cozy heartwarming healing vibe, rounded adorable proportions, soft sunlit warmth` | 顶部使用奶油暖杏或浅珊瑚柔和渐层 |
| **`luxury_dark_gold`** | 奢华暗金 / 史诗光影 | `黑曜石暗调打底、液态 24K 鎏金金属高光与神圣体积光 / obsidian dark gold epic contrast, liquid 24K gold highlights, dramatic volumetric rays` | 黑曜石纯暗夜顶区让白色字体极锐利 |
| **`playful_creative`** | 趣味脑洞 / 创意互动 | `虚拟包装拟态或展示窗交互构思、高饱和明快撞色 / playful creative concept art, whimsical showcase framing, vibrant high-scroll-stop palette` | 包装顶盖/袋面顶部留出干净净色区 |
| **`reference_lock`** | 按参考图锁风 | `严格锁定参考图画风、色彩系统、主角五官与服饰特征 / strictly preserve reference image art style, character identity, proportions and palette` | 延伸参考图主色调并调暗或柔和顶部 37% |

### 2. 轴 B｜画面工艺与媒介积木（5 组）

| `--craft` 参数 | 画面工艺 | 核心中文/英文媒介积木 | 3D/分层联动提示 |
| :--- | :--- | :--- | :--- |
| **`illustration_2d`** | 2D 精致插画 / 国画 | `高精度 2D 艺术插画、细腻工笔或手绘厚涂笔触、通透光影 / refined 2D editorial illustration, crisp linework, layered hand-painted shading` | 常规 2D 链路，不触发 `1b` 纯色幕分离 |
| **`render_3d`** | 3D 立体渲染 | `Octane / C4D 离线光追 3D 渲染、45°柔光箱三点布光、倒角厚度与真实材质反射 / Octane Redshift 3D render, three-point softbox lighting, crisp rim light, chamfered bevels` | 自动追加 `1b` 纯蓝/绿幕 3D 主体提示词以支持 `living-cover` |
| **`physical_craft`** | 实体手工工艺 | `立体剪纸光影盒、刺绣织锦、软陶/羊毛毡微缩或实体特种纸压纹 / tactile handcrafted miniature craft, layered shadow-box paper-cut, felt or embroidery texture` | 强调物理投影厚度与材质肌理 |
| **`pixel_typography`** | 像素复古 / 平面排版 | `16-bit 精致像素点阵或当代平面构成，边界锐利、几何秩序感强 / crisp 16-bit pixel art or bold modern graphic composition, razor-sharp edges` | 禁止模糊渐变糊掉像素锐利边缘 |
| **`photography`** | 实拍写真 / 艺术摄影 | `电影感棚拍艺术摄影、大光圈柔焦、自然肤质毛发质感 / cinematic studio art photography, shallow depth of field bokeh, natural texture` | 真人肖像或实拍宠照须同步备妥肖像/版权说明 |

### 3. 参考图锁风与 A1 定妆串联铁律

- **带参考图时的 Prompt 头部写法**：生成 A1 主视觉图时，务必将参考图直接附入生图工具并写明：`以附件参考图作为唯一造型与画风基准，保持五官、毛色/发色、服饰细节与配色比例 100% 一致，重绘构图为 3:4 微信红包封面安全区布局（顶部 37% 留净空、主体重心顺应右侧黄金窗 x=56%–95%, y=37%–64%）。`
- **通过 CLI 一键组装双轴提示词**：
  ```bash
  uv run scripts/hb.py prompts \
    --mascot "戴金丝边眼镜的橘猫DJ正在打碟" \
    --theme "新年电音派对" \
    --style cyber_edm \
    --aesthetic cyber_edm \
    --craft render_3d \
    --composition golden_window \
    --pendant-layout wings_wrap \
    --bubble-layout breakout_dual \
    --story-mode dual_scene_video \
    --has-reference \
    --save work/prompts.md
  ```
