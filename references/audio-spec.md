# 封面故事配乐设计与参数规格

主封面（拆红包页 `1~3s`）微信客户端强制静音，不得携带音轨。声音仅存在于下拉展开的**封面故事视频（`≤15s`）**。

每次制作有声故事时，**不套用固定曲目或预设模板**。助手须根据本次作品的主题、表现手法（`--style-brief`）、色彩情绪（`--emotion` / `--colors`）以及故事展开后的画面动作与实际时长，按本规格为当次作品专门编配 `build/story_music_spec.json`，交由 `hb.py story-audio --spec` 合成并混流。

---

## 一、平台硬性技术与合规规格（脚本自动收口）

| 检查项 | 硬性规格要求 |
| :--- | :--- |
| **主封面视频** | 必须无音轨（`has_audio = False`），避免白占 `3000 kbps` 视频码率 |
| **故事音频编码** | `AAC-LC` 立体声（`2 channels`），采样率固定 **`44100 Hz`**（`48 kHz` 在部分后台转码链路易被静默丢弃），容器 `mp42 (+faststart)` |
| **响度与峰值** | EBU R128 **`-14 LUFS`** 综合响度，真峰值 **`≤ -1.0 dBTP`**，首尾平滑淡入淡出防爆音 |
| **音视频总码率** | 视频流 + 音频流总码率 **`≤ 1600 kbps`**，文件总大小 **`≤ 10 MB`**（脚本超预算时自动在 `32~128 kbps` 间压控音频码率） |
| **版权合规** | 严禁未授权商业歌曲；内置多轨 DSP 引擎按本次规格实时合成，请核对输入素材及旋律的使用授权 |

---

## 二、按本次设计自主编配的 4 条创作准则

1. **音色材质对齐视觉表现手法**：
   - 画面质感决定四轨乐器搭配（四轨完全解耦，可自由跨界组合）。如传统工笔/水墨可用 `guzheng`、`dizi`、`xiao`；毛毡绘本/手作可用 `musicbox`、`felt_piano`、`ukulele_strum`；都市摩登/复古插画可用 `rhodes`、`brass_lead`、`funk_bass`；3D 潮玩/未来科技可用 `supersaw`、`pluck_synth`、`acid_synth`。
2. **为红包短视频建立清晰的律动锚点（Groove & Pocket）**：
   - 封面故事是拆开红包后的 `3~12s` 惊喜短片，配乐底盘不宜松散干飘。
   - 节庆、潮玩、国潮、轻快题材应通过 `108~132 BPM`、`drum_grid` 切分鼓点、`bass_mode` 弹性低音及适度 `sidechain`（`0.20~0.65`）建立抓耳节奏感；留白、静谧或极简高级题材可用 `heartbeat_minimal` 柔性心跳脉冲与 `ostinato` 持续钢琴音型稳住呼吸推进。
3. **调式、和声与旋律呼应故事转折（`--story-beat`）**：
   - 亲自编写 `chords` 与 `melody`，让起句、高潮与收尾贴合故事视频的实际画面节奏（如跃起/升空用四五度明亮跳进或 `^` 上滑音，花雪飘落用高位级进下行，俏皮互动加 `swing: 0.16~0.24` 摇摆感）。
4. **画面动作与音效卡点同步**：
   - 结合故事视频关键动作秒数配置 `cues`（`whoosh` / `pop` / `chime` / `sparkle`）或启用 `--auto-cues` 自动捕捉切镜高光。

---

## 三、`story_music_spec.json` 开放参数规格

可通过 `uv run scripts/hb.py story-audio --dump-spec-schema` 查看机器可读 Schema。完整结构如下：

```json
{
  "title": "本次作品配乐设计说明（音色、律动与故事画面的对应关系）",
  "key": "F",
  "scale": "dorian",
  "bpm": 120.0,
  "meter": "4/4",
  "swing": 0.0,
  "instruments": {
    "lead": "pluck_synth",
    "harmony": "rhodes_chord",
    "bass": "acid_synth",
    "drums": "edm_909"
  },
  "groove": {
    "harmony_mode": "offbeat_chop",
    "bass_mode": "syncopated_pocket",
    "drum_grid": {
      "kick":  "X..x..x.X...x...",
      "snare": "....X.......X...",
      "hat":   "x.x.x.o.x.x.x.ox",
      "perc":  "................"
    }
  },
  "mix": {
    "sidechain": 0.45,
    "reverb": 0.18,
    "room_size": 0.95
  },
  "chords": [
    ["F3", "Ab3", "C4", "Eb4"],
    ["Eb3", "G3", "Bb3", "D4"],
    ["Db3", "F3", "Ab3", "C4"],
    ["Eb3", "G3", "Bb3", "D4"]
  ],
  "melody": [
    "C5:2", "Eb5:1", "F5:2", "Ab5:1", "G5:2",
    "F5:1", "Eb5:1", "C5:2", "-:2", "Eb5^F5:2",
    "Ab5:2", "Bb5:1", "C6:2", "Bb5:1", "Ab5:2",
    "G5:2", "F5:3", "-:3"
  ],
  "counter": [],
  "ending": "auto",
  "cues": [
    {"time": 1.2, "effect": "whoosh"}
  ]
}
```

### 可选参数字典

- **`key`（调中心）**：`C`, `C#`/`Db`, `D`, `Eb`, `E`, `F`, `F#`/`Gb`, `G`, `Ab`, `A`, `Bb`, `B`（可带八度，如 `Eb4`）。
- **`scale`（音阶）**：
  - 东方音阶：`pentatonic_major`（五声宫调）、`pentatonic_minor`（五声羽调）、`yayue`（雅乐升四级）、`qingyue`（清乐七声）、`oriental_zen`（清冷五声 `[0,2,3,7,8]`）；
  - 现代与西洋音阶：`major`、`minor`、`dorian`（潮酷律动小调）、`lydian`（悬浮梦幻）、`mixolydian`（阳光放克）、`harmonic_minor`、`blues`；
  - 或直接传自定义半音数组，如 `[0, 2, 4, 7, 9]`。
- **`instruments`（四轨独立音色，任意混搭）**：
  - `lead`：`guzheng`、`dizi`、`xiao`、`felt_piano`、`bright_piano`、`rhodes`、`musicbox`、`marimba`、`celesta`、`supersaw`、`pluck_synth`、`brass_lead`
  - `harmony`：`none`、`ukulele_strum`、`guzheng_arp`、`felt_piano`、`rhodes_chord`、`strings_swell`、`synth_arp`、`musicbox`、`tingsha_bell`
  - `bass`：`none`、`acid_synth`、`sub_808`、`pizz_bass`、`funk_bass`、`guzheng_bass`
  - `drums`：`none`、`edm_909`、`modern_pocket`、`oriental_perc`、`taiko_war`、`pop_acoustic`、`heartbeat_minimal`
- **`groove`（伴奏与节奏编程）**：
  - `harmony_mode`：`none`、`offbeat_chop`（反拍切分）、`arp_8`（八分琶音）、`arp_16`（十六分穿梭琶音）、`ostinato`（持续脉冲音型）、`pad_swell`（长音呼吸）、`waltz_chord`（三拍子伴奏）
  - `bass_mode`：`none`、`octave_pump`（八度电子跳跃）、`syncopated_pocket`（短视频切分律动）、`walking`（行走弹跳）、`root_fifth`（根五交替）、`pedal`（长音踏板）
  - `drum_grid`：`4/4` 拍为每小节 `16` 个十六分音符字符，`3/4` 拍为 `12` 个字符；`X` 重音、`x` 普通击打、`o` 开镲/铜锣亮点、`.` 休止。未写 `drum_grid` 时可用 `drum_feel`（`four_on_floor` / `syncopated_pocket` / `breakbeat` / `martial_gallop` / `waltz_pulse` / `heartbeat`）。
- **`melody` / `counter`（记谱语法，以八分音符为单位步长）**：
  - `"音名:步数"`（如 `"G5:2"` 占 1 拍，`"A5"` 默认占半拍）；
  - `"起始音^目标音:步数"`（如 `"E5^G5:2"` 演奏揉弦/滑音）；
  - `"-:步数"` 或 `"-"` 表示留白休止；若 `melody` 留空 `[]`，脚本按 `chords`、`scale` 与 `contour`（`arch` / `leap` / `cascade` / `pendulum` / `fanfare`）自动补全旋律。
- **`ending`（收尾形态）**：`auto`、`chord_strum`、`taiko_gong_hit`、`ritardando_tines`、`edm_impact`、`warm_sustain`。
