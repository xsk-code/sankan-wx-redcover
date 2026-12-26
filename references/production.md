# 制作手册

从 Skill 根目录运行，工作目录用独立绝对路径。依赖 Python 3.10+ 与 uv，音视频另需 ffmpeg、ffprobe。命令只负责生成制作说明、处理已有素材和校验，绘画与原生视频由宿主工具完成。

## 已有素材或只做一项

仅修改时先保留原稿与已通过的版本，使用新的输出目录。按需选择命令，无需先建整套蓝图。

- 单文件检查用 `uv run scripts/hb.py validate "<文件>" --type cover`，按实际类型替换 cover。目录检查用 `uv run scripts/hb.py validate "<目录>"`，核对 results 中的文件名与用户提供的清单，未识别的文件逐个指定类型复查。
- 静态预览用 `uv run scripts/hb.py preview --cover "<主图>" --out "<预览目录>/board.png"`，已有挂件加 `--cover-pendant`、`--bubble-pendant`。有故事时按交付格式传 `--story` 或 `--story-video`。动态主图用同步首帧作主图，追加 `--cover-video` 和 `--gif-out`，有动态挂件再传 `--pendant-zip`。只认本次返回的文件。
- 仅做气泡挂件时可以先制作独立装饰，已有主图再合成。缺少底图时标明未验证遮挡。仅打包已有合格套件时按实有约定列清单，用 `package --help` 核对参数，不新增模块。
- 只要创意或提示词时直接给约定的内容。只需原画提示词就取 A1 段，不把文件名、工程说明或尚未执行的验收写成成果。

## 默认高清制作

新作把原始 A1 和分层原件放在 raw/，交付版放在 build/，模拟与原尺寸局部放在 preview/，最终候选只放在独立的空 dist/。保留更高原稿。3:4 主图优先 2880×3840 以上，3:5 故事优先 2304×3840 以上。记录原生尺寸、生成或修改来源、授权和工作尺寸。低清输入自动本地 Lanczos 插值，不能恢复原细节。重建会改变画面，须另行获得授权并保留重建前后两版，不主动发送原稿给外部服务。

| 入口 | 画质与复核 |
| --- | --- |
| dialog、guides、prompts、blueprint | 参考线使用目标坐标。提示词和蓝图按高清原画制作，交付尺寸仅供对位 |
| export-cover、export-story | 工作母图等比裁切或延展后 Lanczos 缩至固定规格。JPEG 从质量 100 递减，保留 4:4:4。PNG 先无损再尝试调色板 |
| export-pendant、prep-pendant、assemble-pendant、split-shaped、bubble-breakout | 尽量提供至少 2 倍大小的透明元件。整幅等比对位层与独立图案分开处理。优先无损 RGBA 或精确索引色，再尝试保留完整 alpha 的压缩。最终回读检查透明禁区和接边。连体方案保留 relay_master.png 合成稿 |
| bubble-link-guide、diagnose-pendant、bubble-check | 按微信目标坐标检查气泡、透明边和安全区，亮暗背景均看一次 |
| animate-pendant、pack-sequence | 优先无损，返回 quantize_colors=0 表示未减色。超限按色数重试。逐帧清空挂件禁区并在打包时检查，24 帧每秒 |
| quick-video、living-cover、sync-motion、transcode-video | 从原图、图层或源视频直接生成。程序动效先合成再缩小，转码从原视频直接缩放。主视频和故事分开编码 |
| story-audio、mux-audio | 给音轨留出空间，混流复制视频流并复测总码率，超限降音频码率重试。故事视频默认 750×1250，目标 1400 kbit/s，超预算按 1300、1150、950 重试。含封装上限 1580 kbit/s |
| compare、continuity、preview、preview-flow | 看板和单页 PNG 检查构图。拆红包和流程 MP4 默认 30fps、长边 1920、CRF 13，挂件按 24fps 时钟取帧。展示尺寸受模拟界面限制，另看母稿、提审文件原尺寸及同相位局部 |
| validate、package | 所有类型使用十进制安全预算，复查候选副本后再交付。保留蓝图 exact-assets 和挂件约束。证明材料最多 10 件，每件 99 MB、合计 297 MB 以内。Logo 和证明由用户提供，超限拦截，不改原件。不可用 force 跳过硬校验 |


主视频默认高清。动态蓝图自动在校验与打包时加 `--hd`，手工命令可用它强制验证主视频档位。优先直接使用最终定稿原画或分层源文件。放大低像素图片无法恢复缺失的细节。所有预览、对比图和中间文件留在提审目录外。

```bash
uv run scripts/hb.py quick-video raw/A1.png hd/build/my_cover_video.mp4 --preset firework_glow --duration 1.5 --hd
uv run scripts/hb.py validate hd/build --hd --exact-assets --require-asset cover_video
uv run scripts/hb.py package --source-dir hd/build --out-dir hd/dist --account "<封面简称>" --hd --exact-assets --require-asset cover_video
uv run scripts/hb.py validate hd/dist --hd --exact-assets --require-asset cover_video
```

上例只交付主封面。整套保留蓝图全部素材和验收参数。高清模式要求 ffmpeg、ffprobe，主视频为 1440×1920、30fps、静音 H.264 yuv420p，目标 2900 kbit/s。支持 `quick-video`、`living-cover`、`sync-motion` 和 `transcode-video --mode cover`。不适用于故事、保留音轨或自定义其他帧率。转码低帧率源会补重复帧。联动时挂件维持 24fps，时长就近对齐至 1/6 秒的整数倍，使两轨循环周期相同。单独指定 `preview --mp4-height` 或 `preview-flow --height` 只影响预览。

按[微信开放平台制作规范](https://cover.weixin.qq.com/#/doc?page=design#%E5%88%B6%E4%BD%9C%E8%A7%84%E8%8C%83)（2026-12-26 核对），主封面视频为 MP4、H.264/AVC、YUV 420，建议 3:4，低于 2160×3840，1–3 秒，最多 30fps、3000 kbit/s、20 MB。高清模式内部保守限制为 19,000,000 字节和含封装 2950 kbit/s。每次编码后实测文件字节和媒体流，超预算时从原始帧或源视频依次按 2600、2200、1800 kbit/s 重试，仍失败则报错并保留原输出。其余素材按类型复检并留余量，超限须重做相应模块。高清打包禁止 `--force`。本地校验不代表官网实传或审核通过。

主视频生成用 `--legacy` 可回到 1080×1440、24fps，旧档转码保留合规帧率。显式指定其他帧率或保留主封面音轨时沿用旧尺寸。静态、故事和旧档交付校验省略 `--hd`。

## 1. 记录本次设计

按已选范围传参，省略无关项。只填写实际设计决定。默认自由构图，旧工程的画风参数仅供明确复用时调用。客户指定表现手法时使用 --style-brief，不再补选相近的预设。配色、纹样、装饰和光效仅按当次意图选择。默认三面挂件柔波不增添闪点。没有明确要求时不要为扩充效果额外叠加滤镜。

```bash
uv run scripts/hb.py blueprint --work-dir "<工作目录>" \
  --theme "<主题>" --mascot "<主体与关键瞬间>" \
  --emotion "<想传达的感受>" --detail "<主图要看清的细节>" --style-brief "<本次表现手法>" \
  --scene "<空间关系与视觉重点>" --colors "<本次色彩关系>" \
  --story-beat "<展开才看见的新内容>" --motion-tier "<已选模式>" \
  --movement "<动作分工与时序>" --extension "<仅封面三面挂件的设计>"
```

- 有指定参考时传 `--reference` 并实际附给绘图工具。整套使用默认 three_sided_modular，另配气泡挂件与故事。仅用户明确只要顶部挂件时用 --top-only。无需让用户选择布局。
- 旧版 CLI 省略动静参数时默认主体动态。新作按创意显式传参，静态用 `--motion-tier static_pure`，主体动态用 `--motion-tier full_dynamic`，明确只要环境微动才用 `light_dynamic`。仅主图追加 `--pendant-layout none --bubble-layout none --story-mode none`。部分模块按需关闭。静态整套含图片故事，不需要音频。视频故事按 [配乐规格](audio-spec.md) 为当次设计定制配乐，明确静音时用 `--audio-mode silent`，有指定外部音频时用 `--custom-audio`。
- 已有提审名称传 `--short-name`。祝福语仅用于遮挡预览，可按场合用简短的 `--greeting`，不收集、不入画。
- 读取 `blueprint.json` 的 pipeline_commands、警告和自动调整。先处理 compliance_errors，勿绕过阻断自行拼接打包命令。按步骤执行，不能整批越过确认。工具参数可用相应子命令的 `--help` 查询。无需把技术选项展示给用户。

## 2. 原画与制作层

按 prompts.md 的 A1 段生成 raw/A1.png。按 [创作与验收](prompt-playbook.md) 先执行 Main 查看 preview/main.png。Main、Review 的 warnings 根据模拟文字实际位置提示背景过亮和挂件遮挡。此项仅用于内部排查，不是平台驳回依据。复看实际模拟结果，优先调整局部亮度或挂件位置，保留画风与主要构图。多稿时用 compare 加 --main-only 并列输入候选路径，保留各稿副本，选定后将胜出原稿复制为 raw/A1.png，再执行普通 compare 查看气泡。静态或环境微动需要 raw/cover.png 时使用通过的原画副本。按命令要求准备独立挂件和图层。

- 单一运动层适合整体动作。living-cover --aligned 需要相同坐标的 3:4 静止场景 cover_bg.png 与全画布透明运动层 subject.png，具体文件名以蓝图为准。静止层保留原有环境，只补全运动后露出的区域。禁止裁紧运动层。对齐模式忽略缩放和中心参数，关闭视差。接缝保持固定。
- 需要独立运动、局部表演或遮挡变化时，优先按动作设计做原生视频或分件动画。用 transcode-video 转换，替代蓝图中不适用的整层运动步骤，保持输出路径，从成片首帧同步制作 my_cover.jpg。能力不足时说明未实现的动作，不能用整层晃动冒充完成。
- 封面挂件分别生成 raw/pendant_top.png、raw/pendant_corner.png、raw/pendant_side.png，使用 assemble-pendant 拼装成一个透明挂件。脚本镜像转角与侧件，左右都要延伸到顶角以下。侧件的形态、疏密和节奏随创意设计，无需铺满边缘。动态封面挂件另生成序列。核对禁区透明度、接缝与全周期裁切。主图、挂件与背景保持各自角色。
- 气泡底图沿用系统对定稿的裁切。看过底图后，取 prompts.md 第 3 段作为约束，另写明单件装饰的具体形状、主辅色与材质表现。单独交给绘图工具时，应无需看主图就能理解。只要提示词且还没有底图时，说明这是待适配的构思。不要附带主角参考图、动作、身体描述或封面挂件方案。顶饰为 raw/bubble_raw.png，上下双饰另做 raw/bubble_bottom.png，两个文件各有完整轮廓。上、下位置仅用于排版。
- 封面顶、左右和可选底饰、气泡上下各件分别看接边，主体必须跨过卡片轮廓。放大检查透明缝和浅色杂边，缩回手机尺寸确认贴合，动态回放检查运动途中是否离边。不能用细吊线、散点或阴影代替实体接触。允许设计内部有镂空。
- 制作独立气泡挂件时，给 prep-pendant 传入 --cover 和最终主图路径。先从安全区最右侧试排，若与底色相近，在右侧小范围寻找更清晰的位置。上下件一起移动。仍不清楚时只改挂件局部明暗或轮廓，沿用客户画风，不加固定描边。自动检查是内部质检，不能替代合成复核。
- 执行 BubbleCheck，打开 preview/bubble_check.png。先看中栏，两件装饰各自放在空白处是否成立？再比较左右两栏的长短文案、深浅背景。有部位重复、悬空错接、误认成第二个主体或遮挡时，保留主图，仅改挂件并复检。不把内部看板变成用户选择题。
- 执行 Continuity，打开 preview/continuity.png 查看原画与成片差异。动态会直接解码主图 MP4。警告仅提示大面积变化、首帧不一致或变化微弱，无法判断情绪和动作质量。执行 Review，检查实际预览后进入第二轮。只有原画或主图视频时不得宣称整套预览完成。

## 3. 确认后

按蓝图制作故事、配乐与最终预览。故事段使用定稿 A1 作造型参考。写 `--story-beat` 时描述故事此刻的完整画面，区分首屏所见和展开后新增的细节，`--style-brief` 只写跨画面不变的画法，避免把主图的状态复制进故事。制作有声故事时，依 [配乐规格](audio-spec.md) 结合本次表现手法、故事动作与实际视频时长编写 `build/story_music_spec.json`（定制调性音阶、四轨乐器、节奏鼓点网格与旋律乐句，不套固定曲目），用 `story-audio ... --spec "<工作目录>/build/story_music_spec.json" --auto-cues` 合成混流。看板优先解码实际故事 MP4 的首帧，另需播放全片。核对折叠及展开状态，试听律动与混音。主封面静音。原稿放 raw/，制作素材放 build/，模拟界面与演示视频只进 preview/。

## 4. 校验

备齐名称后沿用原设计参数加 `--short-name` 更新蓝图，复核气泡与预览。执行蓝图 validate，检查 all_passed 为 true，另行目检画面、动作、内容合规与授权。修复后复检。无法验证的项目必须明确说明。

## 5. 打包

在全新交付目录执行本次蓝图的 package 命令，整套在 Review、validate、package 都保留 --require-three-sides。validate 和 package 使用同一份交付清单，原样保留 --exact-assets、所有 --require-asset 及适用的 --require-bubble-pair、--story-audio。普通单项检查不能替代蓝图验收。主图视频须有画面变化且无音轨。故事按约定核对图片或视频及音轨，另试听内容和音量。若缺侧件，补齐相应元件后重新拼装、导出序列并复检。动态使用 --prefer dynamic --require-cover-video，核对无声主封面 MP4 与约定的挂件序列。静态使用 --prefer static。不得强制跳过校验。dist/ 只放应上传的文件，GIF 仅供预览。
