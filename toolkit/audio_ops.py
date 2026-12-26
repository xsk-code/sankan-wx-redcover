"""Open parametric multi-track music synthesizer driven by per-commission Music Specs, plus WeChat audio export."""

from __future__ import annotations

from functools import cache
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from typing import Any, Literal, Optional
import wave

import numpy as np

from .specs import STORY_VIDEO_SPEC

# Legacy preset identifiers kept for backward compatibility with older CLI/tests;
# New commissions should design a per-project Music Spec (`--spec`) matched to the specific artwork & story.
AudioStyle = Literal[
    "guofeng_lucky", "festive_pop", "cinematic_chime",
    "sweet_musicbox", "guochao_drum", "cyber_groove",
]
AUDIO_STYLE_CHOICES: tuple[str, ...] = (
    "guofeng_lucky",
    "festive_pop",
    "cinematic_chime",
    "sweet_musicbox",
    "guochao_drum",
    "cyber_groove",
)

LEAD_INSTRUMENTS: tuple[str, ...] = (
    "guzheng", "dizi", "xiao", "felt_piano", "bright_piano", "rhodes",
    "musicbox", "marimba", "celesta", "supersaw", "pluck_synth", "brass_lead",
)
HARMONY_INSTRUMENTS: tuple[str, ...] = (
    "none", "ukulele_strum", "guzheng_arp", "felt_piano", "rhodes_chord",
    "strings_swell", "synth_arp", "musicbox", "tingsha_bell",
)
HARMONY_MODES: tuple[str, ...] = (
    "none", "offbeat_chop", "arp_8", "arp_16", "ostinato", "pad_swell", "waltz_chord",
)
BASS_INSTRUMENTS: tuple[str, ...] = (
    "none", "acid_synth", "sub_808", "pizz_bass", "funk_bass", "guzheng_bass",
)
BASS_MODES: tuple[str, ...] = (
    "none", "octave_pump", "syncopated_pocket", "walking", "root_fifth", "pedal",
)
DRUM_KITS: tuple[str, ...] = (
    "none", "edm_909", "modern_pocket", "oriental_perc", "taiko_war", "pop_acoustic", "heartbeat_minimal",
)
DRUM_FEELS: tuple[str, ...] = (
    "none", "four_on_floor", "syncopated_pocket", "breakbeat", "martial_gallop", "waltz_pulse", "heartbeat",
)
SCALE_LIBRARY: dict[str, tuple[int, ...]] = {
    "pentatonic_major": (0, 2, 4, 7, 9),
    "pentatonic_minor": (0, 3, 5, 7, 10),
    "yayue": (0, 2, 4, 6, 7, 9, 11),
    "qingyue": (0, 2, 4, 5, 7, 9, 11),
    "oriental_zen": (0, 2, 3, 7, 8),
    "major": (0, 2, 4, 5, 7, 9, 11),
    "minor": (0, 2, 3, 5, 7, 8, 10),
    "dorian": (0, 2, 3, 5, 7, 9, 10),
    "lydian": (0, 2, 4, 6, 7, 9, 11),
    "mixolydian": (0, 2, 4, 5, 7, 9, 10),
    "harmonic_minor": (0, 2, 3, 5, 7, 8, 11),
    "blues": (0, 3, 5, 6, 7, 10),
}
ENDING_STYLES: tuple[str, ...] = (
    "auto", "chord_strum", "taiko_gong_hit", "ritardando_tines", "edm_impact", "warm_sustain",
)

WECHAT_AUDIO_SAMPLE_RATE = int(STORY_VIDEO_SPEC["audio_sample_rate"])  # 44100 Hz
CUE_TYPES = ("pop", "whoosh", "chime", "sparkle")
TARGET_LUFS = -14
TARGET_TRUE_PEAK_DBTP = -1.0
LOUDNORM_FILTER = f"loudnorm=I={TARGET_LUFS}:TP={TARGET_TRUE_PEAK_DBTP}:LRA=11"

_PITCH_NAMES = (
    ("C",), ("C#", "Db"), ("D",), ("D#", "Eb"), ("E",), ("F",),
    ("F#", "Gb"), ("G",), ("G#", "Ab"), ("A",), ("A#", "Bb"), ("B",),
)
_CANONICAL_PITCH = ("C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B")
_PITCH_TO_SEMITONE: dict[str, int] = {
    name.upper(): semi
    for semi, names in enumerate(_PITCH_NAMES)
    for name in names
}
NOTE_FREQ: dict[str, float] = {
    f"{name}{octave}": round(440.0 * 2 ** ((12 * (octave - 4) + semitone - 9) / 12), 2)
    for octave in range(1, 9)
    for semitone, names in enumerate(_PITCH_NAMES)
    for name in names
}


def _midi_to_freq(midi: int) -> float:
    clipped = max(24, min(108, int(midi)))
    return round(440.0 * (2.0 ** ((clipped - 69) / 12.0)), 3)


def parse_note_to_midi(token: str | int, default_octave: int = 4) -> int:
    """Parse 'C4', 'Eb5', 'F#', or integer MIDI number into a safe MIDI integer (24..108)."""
    if isinstance(token, (int, np.integer)):
        return max(24, min(108, int(token)))
    s = str(token).strip()
    if s.lstrip("-").isdigit():
        return max(24, min(108, int(s)))
    m = re.fullmatch(r"([A-Ga-g][#bB]?)(-?\d+)?", s)
    if not m:
        raise ValueError(f"无法识别的音名格式: {token!r}（示例: 'D4', 'Eb5', 'F#3', 'G'）")
    pitch_raw = m.group(1)
    pitch_key = (pitch_raw[0].upper() + ("B" if pitch_raw[1:].lower() == "b" else pitch_raw[1:])).upper()
    if pitch_key not in _PITCH_TO_SEMITONE:
        raise ValueError(f"未知音高: {token!r}")
    octave = int(m.group(2)) if m.group(2) is not None else default_octave
    midi = 12 * (octave + 1) + _PITCH_TO_SEMITONE[pitch_key]
    return max(24, min(108, midi))


def _stable_hash32(text: str) -> int:
    digest = hashlib.blake2b(text.encode("utf-8"), digest_size=8).digest()
    return int.from_bytes(digest, "little") & 0x7FFFFFFF


def get_music_spec_schema() -> dict[str, Any]:
    """Return the open parametric Music Spec schema reference for AI-authored soundtracks."""
    return {
        "description": "微信红包封面故事开放式配乐规格（由助手根据本次主题、画风材质、故事画面动作与时长自主定制）",
        "wechat_hard_constraints": {
            "cover_video": "主封面（拆红包页 1~3s）微信强制静音，严禁带音轨",
            "story_video": "仅封面故事视频（<=15s）发声，强制 44100Hz 立体声 AAC-LC，-14 LUFS / -1.0 dBTP，音视频总码率 <=1600kbps，严禁商业侵权歌曲",
        },
        "fields": {
            "title": "本次配乐设计简述（说明配器、律动与故事画面的对应关系）",
            "key": "调中心根音，如 'C', 'D', 'Eb', 'E', 'F', 'F#', 'G', 'Ab', 'A', 'Bb', 'B'（可带八度如 'D4'）",
            "scale": f"音阶名称 {list(SCALE_LIBRARY.keys())}，或自定义半音数组如 [0, 2, 4, 7, 9]",
            "bpm": "节拍速度 65.0 ~ 155.0（红包短视频推荐 100~132 保持清晰律动感）",
            "meter": "'4/4'（默认 8 个八分步/小节，鼓机 16 步/小节）或 '3/4'（6 个八分步/小节，鼓机 12 步/小节）",
            "swing": "0.0 ~ 0.35（0.0 精准现代卡点；0.15~0.26 轻快摇摆/爵士步伐感）",
            "instruments": {
                "lead": list(LEAD_INSTRUMENTS),
                "harmony": list(HARMONY_INSTRUMENTS),
                "bass": list(BASS_INSTRUMENTS),
                "drums": list(DRUM_KITS),
            },
            "groove": {
                "harmony_mode": list(HARMONY_MODES),
                "bass_mode": list(BASS_MODES),
                "drum_feel": f"预设鼓型 {list(DRUM_FEELS)}，或通过 drum_grid 自定义每一步鼓点",
                "drum_grid": {
                    "kick": "16步（4/4）或12步（3/4）字符串，'x'触发 / 'X'重音 / '.'休止，如 'x..x..x.x...x...'",
                    "snare": "拍手/军鼓/竹扣反拍网格，如 '....x.......x...'",
                    "hat": "闭镲/沙锤网格（'o'为开镲亮点），如 'x.x.x.x.x.x.x.xo'",
                    "perc": "附加堂鼓击边/碰铃/铜锣点缀，如 'o...............'",
                },
            },
            "mix": {
                "sidechain": "0.0 ~ 0.75（底鼓触发和声与贝斯的侧链抽吸呼吸感，现代电音/卡点国潮推荐 0.35~0.68）",
                "reverb": "0.08 ~ 0.45（空间混响湿度）",
                "room_size": "0.6 ~ 2.0（空间尺寸：紧凑棚内 0.8 / 大厅山谷 1.6）",
            },
            "chords": "和弦序列（每小节1个和弦），可写音阶级数 [1, 5, 6, 4] 或具体音名数组 [['D3','F#3','A3','E4'], ...]",
            "melody": "主旋律序列，元素格式 '音名[:八分步数]'，支持 '^' 滑音与 '-' 休止，如 ['A5:2', 'B5:1', 'D6^E6:2', '-:1', 'A5:2']；省略时按 contour 与和弦自动谱曲",
            "counter": "可选：副旋律/留白对位序列（语法同 melody，由副音色或笛/箫/风铃演奏）",
            "contour": "当未手写 melody 时的旋律运动形态：'arch' | 'leap' | 'cascade' | 'pendulum' | 'fanfare'",
            "ending": list(ENDING_STYLES),
        },
    }


# ============================================================================
# 1. Cue Parsing & Video Cut Detection
# ============================================================================


def _validate_cue(time_sec: float, effect: str) -> None:
    if not math.isfinite(time_sec) or time_sec < 0:
        raise ValueError(f"卡点时间必须是有限的非负秒数: {time_sec}")
    if effect not in CUE_TYPES:
        raise ValueError(f"未知卡点音效: {effect}，可选: {', '.join(CUE_TYPES)}")


def parse_cues_spec(spec: str) -> list[tuple[float, str]]:
    if not spec.strip():
        return []
    cues = []
    for entry in spec.split(","):
        try:
            time_text, effect = (part.strip() for part in entry.split(":"))
            time_sec = float(time_text)
        except ValueError as exc:
            raise ValueError(f"卡点格式无效，应为 秒数:音效: {entry!r}") from exc
        _validate_cue(time_sec, effect)
        cues.append((time_sec, effect))
    return sorted(cues, key=lambda cue: cue[0])


def detect_video_cues(
    video_path: Path | str, max_cues: int = 6, min_gap_sec: float = 0.7,
) -> list[tuple[float, str]]:
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin or max_cues <= 0:
        return []
    size, fps = 64, 6
    try:
        proc = subprocess.run(
            [
                ffmpeg_bin, "-v", "error", "-nostdin", "-threads", "2", "-i", str(video_path),
                "-map", "0:v:0", "-an", "-sn", "-dn", "-filter_threads", "1",
                "-vf", f"fps={fps}:start_time=0,scale={size}:{size}:flags=area,format=gray",
                "-t", str(STORY_VIDEO_SPEC["max_duration"]), "-c:v", "rawvideo", "-threads:v", "1",
                "-f", "rawvideo", "pipe:1",
            ],
            capture_output=True, timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    if proc.returncode or len(proc.stdout) < 2 * size**2 or len(proc.stdout) % size**2:
        return []

    frames = np.frombuffer(proc.stdout, dtype=np.uint8).reshape(-1, size**2)
    changes = np.abs(np.diff(frames.astype(np.int16), axis=0)).mean(axis=1)
    median = np.median(changes)
    deviation = np.median(np.abs(changes - median))
    threshold = max(5.0, median * 1.65, median + 4.0 * deviation)
    selected: list[float] = []
    for index in np.argsort(-changes, kind="stable"):
        if changes[index] <= threshold:
            break
        time_sec = (int(index) + 1) / fps
        if all(abs(time_sec - other) >= min_gap_sec for other in selected):
            selected.append(time_sec)
            if len(selected) == max_cues:
                break
    effects = ("whoosh", "chime", "sparkle")
    return [(round(t, 3), effects[i % len(effects)]) for i, t in enumerate(sorted(selected))]


# ============================================================================
# 2. Modular Multi-Timbre DSP Instrument Rack
# ============================================================================


def _add_stereo(
    buf: np.ndarray,
    sig: np.ndarray,
    t_sec: float,
    sr: int,
    gain: float = 1.0,
    pan: float = 0.0,
) -> None:
    if gain <= 1e-6:
        return
    n_total = buf.shape[0]
    idx0 = int(round(t_sec * sr))
    if idx0 >= n_total:
        return
    src_off = -idx0 if idx0 < 0 else 0
    dst_off = 0 if idx0 < 0 else idx0

    if sig.ndim == 1:
        n = min(len(sig) - src_off, n_total - dst_off)
        if n <= 0:
            return
        angle = (max(-1.0, min(1.0, pan)) + 1.0) * 0.25 * math.pi
        g_l = gain * math.cos(angle)
        g_r = gain * math.sin(angle)
        chunk = sig[src_off : src_off + n]
        buf[dst_off : dst_off + n, 0] += chunk * g_l
        buf[dst_off : dst_off + n, 1] += chunk * g_r
    else:
        n = min(sig.shape[0] - src_off, n_total - dst_off)
        if n <= 0:
            return
        buf[dst_off : dst_off + n] += sig[src_off : src_off + n] * gain


def _one_pole_lowpass(x: np.ndarray, cutoff_hz: np.ndarray | float, sr: int) -> np.ndarray:
    y = np.empty_like(x, dtype=np.float64)
    if isinstance(cutoff_hz, (int, float)):
        alpha = min(0.99, max(0.005, 1.0 - math.exp(-2.0 * math.pi * float(cutoff_hz) / sr)))
        acc = 0.0
        for i in range(len(x)):
            acc += alpha * (float(x[i]) - acc)
            y[i] = acc
        return y
    alphas = np.clip(1.0 - np.exp(-2.0 * math.pi * cutoff_hz / sr), 0.005, 0.99)
    acc = 0.0
    for i in range(len(x)):
        acc += float(alphas[i]) * (float(x[i]) - acc)
        y[i] = acc
    return y


def _synth_guzheng(
    freq: float,
    dur: float = 0.90,
    brightness: float = 0.66,
    bend_semitones: float = 0.0,
    sr: int = WECHAT_AUDIO_SAMPLE_RATE,
    seed: int = 0,
) -> np.ndarray:
    n = max(16, int(round(sr * dur)))
    period = sr / max(40.0, freq)
    L = max(8, int(math.floor(period)))
    frac = period - L

    rng = np.random.default_rng(seed + int(freq * 100))
    noise = rng.standard_normal(L).astype(np.float64)
    noise = 0.5 * (noise + np.roll(noise, 1))
    t_init = np.arange(L, dtype=np.float64) / L
    ring = (
        0.54 * noise
        + 0.30 * np.sin(2.0 * math.pi * t_init)
        + 0.18 * np.sin(4.0 * math.pi * t_init + 0.3)
        + 0.10 * np.sin(6.0 * math.pi * t_init + 0.7)
    )
    ring -= np.mean(ring)

    decay = 0.9968 - 0.0013 * min(1.0, freq / 1800.0)
    b0 = 0.52 + 0.40 * brightness
    b1 = 1.0 - b0

    out = np.zeros(n, dtype=np.float64)
    buf = ring.copy()
    idx = 0
    prev = buf[-1]
    for i in range(n):
        cur = buf[idx]
        nxt = buf[(idx + 1) % L]
        out[i] = cur * (1.0 - frac) + nxt * frac
        filt = decay * (b0 * cur + b1 * prev)
        prev = cur
        buf[idx] = filt
        idx = (idx + 1) % L

    t = np.arange(n, dtype=np.float64) / sr
    if abs(bend_semitones) > 0.01:
        bend_curve = 2.0 ** ((bend_semitones * (1.0 - np.exp(-t * 9.0))) / 12.0)
        warped_pos = np.clip(np.cumsum(bend_curve), 0.0, n - 1.001)
        i0 = warped_pos.astype(np.int64)
        fr = warped_pos - i0
        out = out[i0] * (1.0 - fr) + out[i0 + 1] * fr

    pick = 0.18 * brightness * rng.standard_normal(n) * np.exp(-t * 320.0)
    vib = 1.0 + 0.0028 * np.sin(2.0 * math.pi * 5.4 * t) * np.clip((t - 0.10) / 0.20, 0.0, 1.0)
    body = 0.13 * np.sin(2.0 * math.pi * freq * np.cumsum(vib) / sr) * np.exp(-t * 4.2)
    env = np.minimum(1.0, t / 0.0020) * np.clip((dur - t) / 0.045, 0.0, 1.0)
    sig = (out + body + pick) * env
    return (sig / (np.max(np.abs(sig)) + 1e-9)).astype(np.float32)


def _synth_bamboo_flute(
    freq: float,
    dur: float = 0.85,
    bright_membrane: bool = True,
    bend_semitones: float = 0.0,
    sr: int = WECHAT_AUDIO_SAMPLE_RATE,
    seed: int = 0,
) -> np.ndarray:
    n = max(16, int(round(sr * dur)))
    t = np.arange(n, dtype=np.float64) / sr
    scoop = 1.0 - (0.024 if bright_membrane else 0.015) * np.exp(-t * (45.0 if bright_membrane else 24.0))
    glide = 2.0 ** ((bend_semitones * (1.0 - np.exp(-t * 10.0))) / 12.0) if abs(bend_semitones) > 0.01 else 1.0
    vib_rate = 5.6 if bright_membrane else 4.5
    vib_depth = (0.0055 if bright_membrane else 0.0035) * np.clip((t - 0.10) / 0.18, 0.0, 1.0)
    f_inst = freq * scoop * glide * (1.0 + vib_depth * np.sin(2.0 * math.pi * vib_rate * t))
    ph = 2.0 * math.pi * np.cumsum(f_inst) / sr

    if bright_membrane:
        tone = (
            0.78 * np.sin(ph)
            + 0.42 * np.sin(2.0 * ph + 0.3)
            + 0.34 * np.sin(3.0 * ph + 0.8)
            + 0.18 * np.sin(4.0 * ph + 0.2) * np.exp(-t * 1.6)
            + 0.11 * np.sin(5.0 * ph + 1.1) * np.exp(-t * 2.2)
        )
        attack_t = 0.022
    else:
        tone = (
            0.92 * np.sin(ph)
            + 0.16 * np.sin(2.0 * ph + 0.4) * np.exp(-t * 1.8)
            + 0.22 * np.sin(3.0 * ph + 0.9) * np.exp(-t * 1.5)
        )
        attack_t = 0.062

    rng = np.random.default_rng(1300 + seed + int(freq))
    raw_n = rng.standard_normal(n)
    smooth_n = 0.25 * (np.roll(raw_n, -1) + 2.0 * raw_n + np.roll(raw_n, 1))
    chiff = smooth_n * ((0.058 if not bright_membrane else 0.040) * np.exp(-t * 28.0) + 0.018)

    attack = np.sin(0.5 * math.pi * np.clip(t / attack_t, 0.0, 1.0))
    release = np.clip((dur - t) / min(0.15, dur * 0.35), 0.0, 1.0)
    sig = (tone + chiff) * attack * release * np.exp(-t * 0.60)
    return (sig / (np.max(np.abs(sig)) + 1e-9)).astype(np.float32)


def _synth_mechanical_musicbox(freq: float, dur: float = 0.95, sr: int = WECHAT_AUDIO_SAMPLE_RATE) -> np.ndarray:
    n = max(16, int(round(sr * dur)))
    t = np.arange(n, dtype=np.float64) / sr
    sig = (
        0.84 * np.sin(2.0 * math.pi * freq * t) * np.exp(-t * 3.4)
        + 0.24 * np.sin(2.0 * math.pi * (freq * 2.002) * t + 0.3) * np.exp(-t * 6.5)
        + 0.28 * np.sin(2.0 * math.pi * min(sr * 0.44, freq * 2.756) * t + 0.7) * np.exp(-t * 12.5)
        + 0.14 * np.sin(2.0 * math.pi * min(sr * 0.45, freq * 5.404) * t + 1.2) * np.exp(-t * 26.0)
    )
    pin_click = 0.20 * np.sin(2.0 * math.pi * min(7800.0, freq * 4.2) * t) * np.exp(-t * 260.0)
    env = np.minimum(1.0, t / 0.0014) * np.clip((dur - t) / 0.06, 0.0, 1.0)
    out = (sig + pin_click) * env
    return (out / (np.max(np.abs(out)) + 1e-9)).astype(np.float32)


def _synth_felt_piano(
    freq: float,
    dur: float = 1.20,
    soft_felt: bool = True,
    sr: int = WECHAT_AUDIO_SAMPLE_RATE,
) -> np.ndarray:
    n = max(16, int(round(sr * dur)))
    t = np.arange(n, dtype=np.float64) / sr
    inharm = 0.00032 * max(0.4, (freq / 261.63) ** 0.75)
    sig = np.zeros(n, dtype=np.float64)
    partials = (
        (1, 1.00, 1.85),
        (2, 0.40 if soft_felt else 0.58, 3.0),
        (3, 0.16 if soft_felt else 0.32, 4.4),
        (4, 0.07 if soft_felt else 0.18, 6.2),
        (5, 0.025 if soft_felt else 0.10, 8.5),
    )
    for k, amp, decay in partials:
        fk = freq * k * math.sqrt(1.0 + inharm * (k**2))
        if fk >= sr * 0.44:
            break
        detune = 1.0 + 0.00065 * (1 if k % 2 == 0 else -1)
        voice = 0.5 * (
            np.sin(2.0 * math.pi * fk * t)
            + np.sin(2.0 * math.pi * (fk * detune) * t + 0.18 * k)
        )
        sig += amp * voice * np.exp(-t * (decay + freq / 1150.0))

    hammer_freq = min(1800.0 if soft_felt else 3400.0, freq * (2.3 if soft_felt else 3.6))
    hammer = (0.09 if soft_felt else 0.17) * np.sin(2.0 * math.pi * hammer_freq * t) * np.exp(-t * 90.0)
    attack_t = 0.006 if soft_felt else 0.0024
    env = np.minimum(1.0, t / attack_t) * np.clip((dur - t) / 0.08, 0.0, 1.0)
    out = (sig + hammer) * env
    return (out / (np.max(np.abs(out)) + 1e-9)).astype(np.float32)


def _synth_rhodes_ep(freq: float, dur: float = 0.90, sr: int = WECHAT_AUDIO_SAMPLE_RATE) -> np.ndarray:
    """Warm urban FM Rhodes electric piano with bell tine & subtle tremolo."""
    n = max(16, int(round(sr * dur)))
    t = np.arange(n, dtype=np.float64) / sr
    mod_idx = 1.45 * np.exp(-t * 8.0) + 0.18 * np.exp(-t * 1.6)
    mod = mod_idx * np.sin(2.0 * math.pi * (freq * 2.0) * t)
    tine = 0.24 * np.sin(2.0 * math.pi * min(sr * 0.43, freq * 7.0) * t) * np.exp(-t * 24.0)
    trem = 0.90 + 0.10 * np.sin(2.0 * math.pi * 4.8 * t)
    body = np.sin(2.0 * math.pi * freq * t + mod) * np.exp(-t * 2.6) * trem
    env = np.minimum(1.0, t / 0.003) * np.clip((dur - t) / 0.06, 0.0, 1.0)
    sig = (body + tine) * env
    return (sig / (np.max(np.abs(sig)) + 1e-9)).astype(np.float32)


def _synth_marimba_pop_lead(freq: float, dur: float = 0.46, sr: int = WECHAT_AUDIO_SAMPLE_RATE) -> np.ndarray:
    n = max(16, int(round(sr * dur)))
    t = np.arange(n, dtype=np.float64) / sr
    wood = (
        0.90 * np.sin(2.0 * math.pi * freq * t) * np.exp(-t * 7.8)
        + 0.48 * np.sin(2.0 * math.pi * min(sr * 0.44, freq * 3.98) * t + 0.4) * np.exp(-t * 22.0)
        + 0.16 * np.sin(2.0 * math.pi * min(sr * 0.44, freq * 9.2) * t) * np.exp(-t * 65.0)
    )
    ep = 0.42 * np.sin(2.0 * math.pi * freq * t + 0.90 * np.exp(-t * 10.0) * np.sin(4.0 * math.pi * freq * t)) * np.exp(-t * 4.2)
    env = np.minimum(1.0, t / 0.0020) * np.clip((dur - t) / 0.04, 0.0, 1.0)
    sig = (wood + ep) * env
    return (sig / (np.max(np.abs(sig)) + 1e-9)).astype(np.float32)


def _synth_brass_lead(freq: float, dur: float = 0.55, sr: int = WECHAT_AUDIO_SAMPLE_RATE) -> np.ndarray:
    """Festive punchy brass / synth-horn lead with warm lip-swell filter opening."""
    n = max(16, int(round(sr * dur)))
    t = np.arange(n, dtype=np.float64) / sr
    f_lip = freq * (1.0 - 0.015 * np.exp(-t * 55.0))
    ph = 2.0 * math.pi * np.cumsum(f_lip) / sr
    saw = np.zeros(n, dtype=np.float64)
    max_k = min(14, int((sr * 0.42) // max(40.0, freq)))
    for k in range(1, max(2, max_k + 1)):
        saw += (1.0 / (k ** 0.85)) * np.sin(k * ph)
    swell = np.clip(t / 0.035, 0.0, 1.0) * np.exp(-t * 1.6)
    cutoff = 500.0 + 3800.0 * swell
    filtered = _one_pole_lowpass(saw, cutoff, sr)
    env = np.sin(0.5 * math.pi * np.clip(t / 0.022, 0.0, 1.0)) * np.clip((dur - t) / 0.055, 0.0, 1.0)
    sig = np.tanh(1.35 * filtered) * env
    return (sig / (np.max(np.abs(sig)) + 1e-9)).astype(np.float32)


def _synth_pluck_synth(freq: float, dur: float = 0.38, sr: int = WECHAT_AUDIO_SAMPLE_RATE) -> np.ndarray:
    """Crisp modern EDM / Future-Pop poly-pluck synth."""
    n = max(16, int(round(sr * dur)))
    t = np.arange(n, dtype=np.float64) / sr
    raw = np.zeros(n, dtype=np.float64)
    max_k = min(16, int((sr * 0.42) // max(40.0, freq)))
    for k in range(1, max(2, max_k + 1)):
        raw += (1.0 / k) * (np.sin(2.0 * math.pi * freq * k * t) + 0.7 * np.sin(2.0 * math.pi * (freq * 1.003) * k * t + 0.4))
    cutoff = 380.0 + 5200.0 * np.exp(-t * 18.0)
    sig = _one_pole_lowpass(raw, cutoff, sr) * np.exp(-t * 3.8)
    env = np.minimum(1.0, t / 0.002) * np.clip((dur - t) / 0.035, 0.0, 1.0)
    out = sig * env
    return (out / (np.max(np.abs(out)) + 1e-9)).astype(np.float32)


def _synth_supersaw_lead(
    freq: float,
    dur: float = 0.48,
    bend_semitones: float = 0.0,
    sr: int = WECHAT_AUDIO_SAMPLE_RATE,
) -> np.ndarray:
    n = max(16, int(round(sr * dur)))
    t = np.arange(n, dtype=np.float64) / sr
    glide = 2.0 ** ((bend_semitones * (1.0 - np.exp(-t * 12.0))) / 12.0) if abs(bend_semitones) > 0.01 else np.ones(n)
    detunes = ((-0.0075, -0.0032, -0.0008), (0.0008, 0.0032, 0.0075))
    stereo = np.zeros((n, 2), dtype=np.float64)
    max_k = min(14, int((sr * 0.42) // max(40.0, freq * 1.15)))
    for ch in (0, 1):
        acc = np.zeros(n, dtype=np.float64)
        for d_idx, det in enumerate(detunes[ch]):
            ph = 2.0 * math.pi * np.cumsum(freq * (1.0 + det) * glide) / sr
            for k in range(1, max(2, max_k + 1)):
                acc += (1.0 / k) * np.sin(k * ph + 0.7 * d_idx + 0.2 * k)
        cutoff = 650.0 + 4600.0 * np.exp(-t * 5.5)
        stereo[:, ch] = _one_pole_lowpass(acc, cutoff, sr)
    env = np.minimum(1.0, t / 0.005) * np.clip((dur - t) / 0.045, 0.0, 1.0) * np.exp(-t * 1.4)
    stereo *= env[:, None]
    peak = float(np.max(np.abs(stereo))) + 1e-9
    return (stereo / peak).astype(np.float32)


def _synth_bowed_strings_swell(chord_midis: tuple[int, ...], dur: float, sr: int = WECHAT_AUDIO_SAMPLE_RATE) -> np.ndarray:
    n = max(32, int(round(dur * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    out = np.zeros((n, 2), dtype=np.float64)
    for idx, midi in enumerate(chord_midis):
        freq = _midi_to_freq(midi)
        vib = 1.0 + 0.0030 * np.sin(2.0 * math.pi * (4.4 + 0.35 * idx) * t + idx) * np.clip((t - 0.25) / 0.4, 0.0, 1.0)
        ph_l = 2.0 * math.pi * (freq * 0.9985) * np.cumsum(vib) / sr
        ph_r = 2.0 * math.pi * (freq * 1.0015) * np.cumsum(vib) / sr
        voice_l = np.zeros(n, dtype=np.float64)
        voice_r = np.zeros(n, dtype=np.float64)
        for k in range(1, 7):
            if freq * k >= sr * 0.40:
                break
            w = 1.0 / (k ** 1.35)
            voice_l += w * np.sin(k * ph_l + 0.2 * k)
            voice_r += w * np.sin(k * ph_r + 0.5 * k)
        pan_l = 0.65 if idx % 2 == 0 else 0.35
        out[:, 0] += voice_l * pan_l
        out[:, 1] += voice_r * (1.0 - pan_l)

    att = np.sin(0.5 * math.pi * np.clip(t / min(0.50, dur * 0.30), 0.0, 1.0)) ** 1.5
    rel = np.sin(0.5 * math.pi * np.clip((dur - t) / min(0.70, dur * 0.38), 0.0, 1.0)) ** 1.3
    out *= (att * rel)[:, None] / max(1, len(chord_midis))
    peak = float(np.max(np.abs(out))) + 1e-9
    return (out / peak).astype(np.float32)


def _synth_ukulele_strum(chord_midis: tuple[int, ...], dur: float = 0.36, sr: int = WECHAT_AUDIO_SAMPLE_RATE, seed: int = 0) -> np.ndarray:
    n = max(32, int(round(sr * dur)))
    out = np.zeros((n, 2), dtype=np.float64)
    for i, midi in enumerate(chord_midis):
        freq = _midi_to_freq(midi)
        s_sig = _synth_guzheng(freq, dur=max(0.20, dur - i * 0.010), brightness=0.84, sr=sr, seed=seed + i * 7)
        _add_stereo(out, s_sig, i * 0.010, sr, gain=0.45, pan=-0.28 + 0.18 * i)
    peak = float(np.max(np.abs(out))) + 1e-9
    return (out / peak).astype(np.float32)


def _synth_rhodes_chord_stab(chord_midis: tuple[int, ...], dur: float = 0.45, sr: int = WECHAT_AUDIO_SAMPLE_RATE) -> np.ndarray:
    n = max(32, int(round(sr * dur)))
    out = np.zeros((n, 2), dtype=np.float64)
    for i, midi in enumerate(chord_midis):
        sig = _synth_rhodes_ep(_midi_to_freq(midi), dur=dur, sr=sr)
        _add_stereo(out, sig, i * 0.004, sr, gain=0.42, pan=-0.24 + 0.16 * i)
    peak = float(np.max(np.abs(out))) + 1e-9
    return (out / peak).astype(np.float32)


def _synth_acid_synth_bass(freq: float, dur: float = 0.28, cutoff_peak: float = 1900.0, sr: int = WECHAT_AUDIO_SAMPLE_RATE) -> np.ndarray:
    n = max(16, int(round(sr * dur)))
    t = np.arange(n, dtype=np.float64) / sr
    saw = np.zeros(n, dtype=np.float64)
    max_k = min(22, int((sr * 0.42) // max(25.0, freq)))
    for k in range(1, max(2, max_k + 1)):
        saw += ((-1) ** (k + 1)) * (1.0 / k) * np.sin(2.0 * math.pi * freq * k * t)
    sub = 0.55 * np.tanh(2.2 * np.sin(2.0 * math.pi * freq * t))
    cutoff_env = 140.0 + (cutoff_peak - 140.0) * np.exp(-t * 15.0)
    filtered = _one_pole_lowpass(saw, cutoff_env, sr)
    driven = np.tanh(1.8 * (filtered + sub))
    env = np.minimum(1.0, t / 0.0035) * np.clip((dur - t) / 0.025, 0.0, 1.0)
    sig = driven * env
    return (sig / (np.max(np.abs(sig)) + 1e-9)).astype(np.float32)


def _synth_sub_808(freq: float, dur: float = 0.45, sr: int = WECHAT_AUDIO_SAMPLE_RATE) -> np.ndarray:
    """Clean modern 808 sub-bass with punchy pitch envelope and warm second harmonic."""
    n = max(16, int(round(sr * dur)))
    t = np.arange(n, dtype=np.float64) / sr
    f_t = freq * (1.0 + 0.85 * np.exp(-t * 58.0))
    ph = 2.0 * math.pi * np.cumsum(f_t) / sr
    sig = np.tanh(1.5 * (0.90 * np.sin(ph) + 0.22 * np.sin(2.0 * ph) * np.exp(-t * 6.0))) * np.exp(-t * 3.0)
    env = np.minimum(1.0, t / 0.003) * np.clip((dur - t) / 0.035, 0.0, 1.0)
    out = sig * env
    return (out / (np.max(np.abs(out)) + 1e-9)).astype(np.float32)


def _synth_bass_pluck(freq: float, dur: float = 0.40, slap_bright: bool = False, sr: int = WECHAT_AUDIO_SAMPLE_RATE) -> np.ndarray:
    n = max(16, int(round(sr * dur)))
    t = np.arange(n, dtype=np.float64) / sr
    sig = (
        1.00 * np.sin(2.0 * math.pi * freq * t) * np.exp(-t * 5.6)
        + (0.68 if slap_bright else 0.46) * np.sin(4.0 * math.pi * freq * t + 0.2) * np.exp(-t * 10.5)
        + (0.42 if slap_bright else 0.18) * np.sin(6.0 * math.pi * freq * t + 0.5) * np.exp(-t * 17.0)
    )
    if slap_bright:
        sig += 0.25 * np.sin(2.0 * math.pi * min(2600.0, freq * 9.0) * t) * np.exp(-t * 95.0)
    env = np.minimum(1.0, t / 0.003) * np.clip((dur - t) / 0.03, 0.0, 1.0)
    sig *= env
    return (sig / (np.max(np.abs(sig)) + 1e-9)).astype(np.float32)


def _synth_heartbeat_sub_kick(warm_soft: bool = True, sr: int = WECHAT_AUDIO_SAMPLE_RATE) -> np.ndarray:
    dur = 0.22 if warm_soft else 0.18
    n = int(round(sr * dur))
    t = np.arange(n, dtype=np.float64) / sr
    f_start = 115.0 if warm_soft else 148.0
    f_end = 50.0 if warm_soft else 56.0
    f_t = f_end + (f_start - f_end) * np.exp(-t * 42.0)
    ph = 2.0 * math.pi * np.cumsum(f_t) / sr
    body = np.sin(ph) * np.exp(-t * (15.0 if warm_soft else 19.0))
    thump = (0.10 if warm_soft else 0.24) * np.sin(2.0 * math.pi * 620.0 * t) * np.exp(-t * 160.0)
    env = np.minimum(1.0, t / 0.003) * np.clip((dur - t) / 0.03, 0.0, 1.0)
    sig = (body + thump) * env
    return (sig / (np.max(np.abs(sig)) + 1e-9)).astype(np.float32)


def _synth_finger_snap(bamboo_tone: bool = False, sr: int = WECHAT_AUDIO_SAMPLE_RATE) -> np.ndarray:
    dur = 0.085
    n = int(round(sr * dur))
    t = np.arange(n, dtype=np.float64) / sr
    rng = np.random.default_rng(204 if bamboo_tone else 102)
    f1, f2 = (1180.0, 2360.0) if bamboo_tone else (1680.0, 2940.0)
    pop = (
        0.65 * np.sin(2.0 * math.pi * (f1 + 320.0 * np.exp(-t * 260.0)) * t) * np.exp(-t * 95.0)
        + 0.40 * np.sin(2.0 * math.pi * f2 * t) * np.exp(-t * 145.0)
    )
    flam_noise = _one_pole_lowpass(rng.standard_normal(n), 5200.0, sr) * (
        0.25 * np.exp(-t * 240.0) + 0.38 * (t >= 0.007) * np.exp(-np.maximum(0.0, t - 0.007) * 85.0)
    )
    sig = (pop + flam_noise) * np.minimum(1.0, t / 0.001)
    return (sig / (np.max(np.abs(sig)) + 1e-9)).astype(np.float32)


def _synth_edm_kick(sr: int = WECHAT_AUDIO_SAMPLE_RATE) -> np.ndarray:
    dur = 0.24
    n = int(round(sr * dur))
    t = np.arange(n, dtype=np.float64) / sr
    f_t = 47.0 + 135.0 * np.exp(-t * 48.0) + 420.0 * np.exp(-t * 280.0)
    ph = 2.0 * math.pi * np.cumsum(f_t) / sr
    body = np.tanh(1.45 * np.sin(ph)) * np.exp(-t * 13.5)
    click = 0.32 * np.sin(2.0 * math.pi * 2400.0 * t) * np.exp(-t * 320.0)
    env = np.minimum(1.0, t / 0.001) * np.clip((dur - t) / 0.025, 0.0, 1.0)
    sig = (body + click) * env
    return (sig / (np.max(np.abs(sig)) + 1e-9)).astype(np.float32)


def _synth_edm_snare_clap(sr: int = WECHAT_AUDIO_SAMPLE_RATE, seed: int = 0) -> np.ndarray:
    dur = 0.20
    n = int(round(sr * dur))
    t = np.arange(n, dtype=np.float64) / sr
    rng = np.random.default_rng(808 + seed)
    noise = rng.standard_normal(n)
    bp = _one_pole_lowpass(noise - 0.82 * np.roll(noise, 1), 4800.0, sr)
    flam = (
        0.55 * np.exp(-np.maximum(0.0, t) * 180.0)
        + 0.65 * (t >= 0.009) * np.exp(-np.maximum(0.0, t - 0.009) * 160.0)
        + 0.85 * (t >= 0.018) * np.exp(-np.maximum(0.0, t - 0.018) * 26.0)
    )
    punch = 0.42 * np.sin(2.0 * math.pi * (195.0 + 90.0 * np.exp(-t * 80.0)) * t) * np.exp(-t * 36.0)
    sig = (bp * flam + punch) * np.clip((dur - t) / 0.02, 0.0, 1.0)
    return (sig / (np.max(np.abs(sig)) + 1e-9)).astype(np.float32)


def _synth_edm_hihat(open_hat: bool = False, sr: int = WECHAT_AUDIO_SAMPLE_RATE, seed: int = 0) -> np.ndarray:
    dur = 0.19 if open_hat else 0.055
    n = int(round(sr * dur))
    t = np.arange(n, dtype=np.float64) / sr
    rng = np.random.default_rng(909 + seed)
    metal = sum(np.sign(np.sin(2.0 * math.pi * f * t)) for f in (3140.0, 4290.0, 5810.0, 7430.0)) * 0.15
    noise = rng.standard_normal(n)
    hp = noise - 1.5 * np.roll(noise, 1) + 0.6 * np.roll(noise, 2)
    decay = 16.0 if open_hat else 78.0
    sig = (0.45 * metal + 0.55 * hp) * np.exp(-t * decay) * np.minimum(1.0, t / 0.001)
    return (sig / (np.max(np.abs(sig)) + 1e-9)).astype(np.float32)


def _synth_tanggu(sr: int, rim_hit: bool = False) -> np.ndarray:
    if rim_hit:
        dur = 0.075
        t = np.arange(round(dur * sr)) / sr
        rng = np.random.default_rng(303)
        wood = (
            0.65 * np.sin(2.0 * math.pi * 1340.0 * t) * np.exp(-t * 85.0)
            + 0.45 * np.sin(2.0 * math.pi * 2180.0 * t) * np.exp(-t * 130.0)
            + 0.30 * rng.standard_normal(len(t)) * np.exp(-t * 210.0)
        )
        out = wood * np.minimum(1.0, t / 0.001)
        return (out / (np.max(np.abs(out)) + 1e-9)).astype(np.float32)

    t = np.arange(round(0.52 * sr)) / sr
    f_t = 52.0 + 96.0 * np.exp(-t * 55.0)
    ph = 2.0 * math.pi * np.cumsum(f_t) / sr
    head = np.tanh(1.45 * (np.sin(ph) * np.exp(-7.0 * t) + 0.36 * np.sin(1.58 * ph) * np.exp(-18.0 * t)))
    slap = 0.32 * np.sin(2.0 * math.pi * 390.0 * t) * np.exp(-68.0 * t)
    out = (head + slap) * np.minimum(1.0, t / 0.002) * np.clip((0.52 - t) / 0.05, 0.0, 1.0)
    return (out / (np.max(np.abs(out)) + 1e-9)).astype(np.float32)


def _synth_warm_gong(sr: int, bright_cymbal: bool = False) -> np.ndarray:
    if bright_cymbal:
        dur = 1.05
        t = np.arange(round(dur * sr)) / sr
        partials = ((2640.0, 0.55, 2.8), (3975.0, 0.32, 4.0), (5890.0, 0.18, 6.5), (7620.0, 0.10, 9.8))
        sig = sum(g * np.sin(2.0 * math.pi * f * t) * np.exp(-d * t) for f, g, d in partials)
        out = sig * np.minimum(1.0, t / 0.002) * np.clip((dur - t) / 0.08, 0.0, 1.0)
        return (out / (np.max(np.abs(out)) + 1e-9)).astype(np.float32)

    t = np.arange(round(1.15 * sr)) / sr
    rng = np.random.default_rng(606)
    shimmer_noise = _one_pole_lowpass(rng.standard_normal(len(t)), 2800.0, sr) * 0.12 * np.exp(-t * 4.5)
    partials = ((138, 0.45, 2.2), (218, 0.30, 2.9), (364, 0.22, 4.8), (790, 0.15, 7.2), (1580, 0.08, 9.5))
    sig = sum(gain * np.sin(2.0 * math.pi * freq * t) * np.exp(-decay * t) for freq, gain, decay in partials)
    out = (sig + shimmer_noise) * np.minimum(1.0, t / 0.018) * np.clip((1.15 - t) / 0.09, 0.0, 1.0)
    return (out / (np.max(np.abs(out)) + 1e-9)).astype(np.float32)


def _synth_jade_bell(freq: float, dur: float = 0.90, shimmer: float = 1.0, sr: int = WECHAT_AUDIO_SAMPLE_RATE) -> np.ndarray:
    n = max(16, int(round(sr * dur)))
    t = np.arange(n, dtype=np.float64) / sr
    s = (
        1.00 * np.sin(2.0 * math.pi * freq * t) * np.exp(-t * 3.9)
        + 0.36 * np.sin(2.0 * math.pi * freq * 2.0015 * t + 0.2) * np.exp(-t * 7.2)
        + 0.16 * shimmer * np.sin(2.0 * math.pi * freq * 2.997 * t + 0.8) * np.exp(-t * 11.5)
        + 0.09 * shimmer * np.sin(2.0 * math.pi * freq * 4.008 * t) * np.exp(-t * 16.0)
    )
    mallet = 0.14 * np.sin(2.0 * math.pi * min(9000.0, freq * 3.2) * t) * np.exp(-t * 180.0)
    env = np.minimum(1.0, t / 0.0020) * np.clip((dur - t) / 0.04, 0.0, 1.0)
    sig = (s + mallet) * env
    return (sig / (np.max(np.abs(sig)) + 1e-9)).astype(np.float32)


def _synth_draw_tick(pitch_hz: float = 980.0, accent: bool = False, sr: int = WECHAT_AUDIO_SAMPLE_RATE) -> np.ndarray:
    dur = 0.082 if accent else 0.062
    n = max(16, int(round(sr * dur)))
    t = np.arange(n, dtype=np.float64) / sr
    f_inst = pitch_hz * (1.0 + 0.32 * np.exp(-t * 220.0))
    phase = 2.0 * math.pi * np.cumsum(f_inst) / sr
    wood = np.sin(phase) * np.exp(-t * (48.0 if accent else 62.0))
    rng = np.random.default_rng(int(pitch_hz * 10))
    click_n = rng.standard_normal(n) * np.exp(-t * 420.0)
    click = np.sin(2.0 * math.pi * (pitch_hz * 2.65) * t) * np.exp(-t * 160.0) * 0.42 + click_n * 0.14
    env = np.minimum(1.0, t / 0.0012) * np.clip((dur - t) / 0.012, 0.0, 1.0)
    sig = (wood * 0.85 + click) * env
    return (sig / (np.max(np.abs(sig)) + 1e-9)).astype(np.float32)


def _synth_pop_burst(sr: int = WECHAT_AUDIO_SAMPLE_RATE) -> np.ndarray:
    dur = 0.24
    n = max(16, int(round(sr * dur)))
    t = np.arange(n, dtype=np.float64) / sr
    snap = np.sin(2.0 * math.pi * 2100.0 * t) * np.exp(-t * 240.0) * 0.55
    f_pop = 190.0 + 500.0 * (1.0 - np.exp(-t * 68.0))
    ph_pop = 2.0 * math.pi * np.cumsum(f_pop) / sr
    pop_body = np.sin(ph_pop) * np.exp(-t * 22.0)
    rng = np.random.default_rng(88)
    puff = rng.standard_normal(n) * np.exp(-t * 42.0) * 0.22
    env = np.minimum(1.0, t / 0.0015) * np.clip((dur - t) / 0.03, 0.0, 1.0)
    sig = (snap + pop_body + puff) * env
    return (sig / (np.max(np.abs(sig)) + 1e-9)).astype(np.float32)


def _synth_bamboo_shaker(sr: int = WECHAT_AUDIO_SAMPLE_RATE, seed: int = 0) -> np.ndarray:
    dur = 0.040
    n = max(16, int(round(sr * dur)))
    t = np.arange(n, dtype=np.float64) / sr
    rng = np.random.default_rng(500 + seed)
    raw = rng.standard_normal(n)
    hp = raw - np.roll(raw, 1)
    env = np.sin(math.pi * np.clip(t / dur, 0.0, 1.0)) ** 1.4
    sig = hp * env
    return (sig / (np.max(np.abs(sig)) + 1e-9)).astype(np.float32)


def _synth_airy_whoosh(dur: float = 0.55, rise: bool = True, sr: int = WECHAT_AUDIO_SAMPLE_RATE) -> np.ndarray:
    n = max(16, int(round(sr * dur)))
    t = np.arange(n, dtype=np.float64) / sr
    u = t / dur
    env = (u**1.3 * (1.0 - u) ** 0.7) if rise else ((1.0 - u) ** 1.3 * u**0.4)
    rng = np.random.default_rng(91 if rise else 92)
    raw = rng.standard_normal(n)
    silky = 0.25 * (np.roll(raw, -1) + 2.0 * raw + np.roll(raw, 1))
    silky = 0.5 * (silky + np.roll(silky, 1))
    mellow = 0.25 * (np.roll(silky, -2) + 2.0 * silky + np.roll(silky, 2))
    brightness = u if rise else 1.0 - u
    sig = ((1.0 - brightness) * mellow + brightness * silky) * env
    return (sig / (np.max(np.abs(sig)) + 1e-9)).astype(np.float32)


def _apply_stereo_reverb(
    stereo: np.ndarray,
    sr: int = WECHAT_AUDIO_SAMPLE_RATE,
    wet_mix: float = 0.20,
    room_scale: float = 1.0,
) -> np.ndarray:
    if wet_mix <= 0.01:
        return stereo
    base_taps = (
        (0.019, 0.22, 0.09), (0.029, 0.12, 0.23), (0.043, 0.18, 0.12),
        (0.059, 0.09, 0.15), (0.077, 0.12, 0.07), (0.093, 0.06, 0.11),
        (0.119, 0.09, 0.05), (0.149, 0.05, 0.08), (0.187, 0.06, 0.04),
        (0.233, 0.04, 0.055), (0.289, 0.045, 0.03), (0.359, 0.028, 0.038),
        (0.443, 0.026, 0.018), (0.547, 0.016, 0.022), (0.673, 0.014, 0.010),
    )
    n = stereo.shape[0]
    wet = np.zeros_like(stereo)
    damped = stereo.copy()
    delay = max(1, round(0.00014 * sr))
    damped[delay:] += stereo[:-delay] * 0.72
    damped[2 * delay:] += stereo[:-2 * delay] * 0.36
    damped /= 2.08
    for delay_s, gl, gr in base_taps:
        d = int(round(delay_s * room_scale * sr))
        if 0 < d < n:
            source = stereo if delay_s < 0.08 else damped
            wet[d:, 0] += source[:-d, 0] * gl + source[:-d, 1] * (gr * 0.38)
            wet[d:, 1] += source[:-d, 1] * gr + source[:-d, 0] * (gl * 0.38)
    return stereo * (1.0 - wet_mix * 0.32) + wet * wet_mix


# ============================================================================
# 3. Open Music Spec Parser, Score Notation Compiler & Sequencer
# ============================================================================

_ROMAN_DEGREE_MAP: dict[str, int] = {
    "i": 0, "ii": 1, "iii": 2, "iv": 3, "v": 4, "vi": 5, "vii": 6,
}

_PRESET_DRUM_GRIDS_16: dict[str, dict[str, str]] = {
    "four_on_floor": {
        "kick":  "X...x...X...x...",
        "snare": "....X.......X...",
        "hat":   "x.o.x.o.x.o.x.ox",
        "perc":  "................",
    },
    "syncopated_pocket": {
        "kick":  "X.....x.X...x...",
        "snare": "....X.......X...",
        "hat":   "..x...x...x...xx",
        "perc":  "o...............",
    },
    "breakbeat": {
        "kick":  "X.....x...x.....",
        "snare": "....X.......X..x",
        "hat":   "x.x.x.o.x.x.x.o.",
        "perc":  "................",
    },
    "martial_gallop": {
        "kick":  "X.....x.X.......",
        "snare": "....x.......x...",
        "hat":   "..............xx",
        "perc":  "o.....x.....x.xx",
    },
    "heartbeat": {
        "kick":  "X.......x.....x.",
        "snare": "................",
        "hat":   "................",
        "perc":  "................",
    },
}
_PRESET_DRUM_GRIDS_12: dict[str, dict[str, str]] = {
    "waltz_pulse": {
        "kick":  "X...........",
        "snare": "....x...x...",
        "hat":   "..x...x...x.",
        "perc":  "o...........",
    },
}


def load_music_spec(spec_input: dict[str, Any] | Path | str) -> dict[str, Any]:
    """Load a Music Spec from a dict, a JSON file path, or an inline JSON string."""
    if isinstance(spec_input, dict):
        return dict(spec_input)
    raw = str(spec_input).strip()
    if raw.startswith("{"):
        parsed = json.loads(raw)
        if not isinstance(parsed, dict):
            raise ValueError("Music Spec 内联 JSON 顶层必须是对象 (dict)。")
        return parsed
    spec_path = Path(raw)
    if not spec_path.is_file():
        raise FileNotFoundError(f"未找到配乐规格文件: {spec_path}")
    parsed = json.loads(spec_path.read_text(encoding="utf-8"))
    if not isinstance(parsed, dict):
        raise ValueError(f"配乐规格文件顶层必须是 JSON 对象: {spec_path}")
    return parsed


def _parse_melody_sequence(tokens: list[Any]) -> list[Optional[tuple[int, int, float]]]:
    """
    Compile readable melody notation into 8th-note grid events:
    Each grid slot holds `(midi_pitch, duration_in_8th_steps, pitch_bend_semitones)` or `None` (rest/hold).
    Examples:
      "A5:2"      -> play A5 for 2 eighth-steps
      "E5^G5:2"   -> play E5 bending +3 semitones up to G5 over 2 eighth-steps
      "-:2" / "-" -> rest for 2 (or 1) eighth-steps
      72          -> play MIDI 72 for 1 eighth-step
    """
    timeline: list[Optional[tuple[int, int, float]]] = []
    for item in tokens:
        if item is None:
            timeline.append(None)
            continue
        if isinstance(item, (int, np.integer)):
            timeline.append((max(24, min(108, int(item))), 1, 0.0))
            continue
        text = str(item).strip()
        if not text:
            timeline.append(None)
            continue
        if ":" in text:
            note_part, dur_part = (p.strip() for p in text.split(":", 1))
            steps = max(1, min(16, int(round(float(dur_part)))))
        else:
            note_part, steps = text, 1

        if note_part in ("-", "rest", "R", "r", "_", "~"):
            timeline.extend([None] * steps)
            continue

        if "^" in note_part:
            src_txt, dst_txt = (p.strip() for p in note_part.split("^", 1))
            m_src = parse_note_to_midi(src_txt, default_octave=5)
            m_dst = parse_note_to_midi(dst_txt, default_octave=5)
            bend = float(max(-12, min(12, m_dst - m_src)))
            timeline.append((m_src, steps, bend))
        else:
            m_val = parse_note_to_midi(note_part, default_octave=5)
            timeline.append((m_val, steps, 0.0))
        if steps > 1:
            timeline.extend([None] * (steps - 1))
    return timeline


def _compile_chords_and_bass(
    raw_chords: Any,
    root_midi: int,
    scale_intervals: tuple[int, ...],
) -> tuple[list[tuple[int, int, int, int]], list[tuple[int, int]]]:
    """Compile degree numbers/roman numerals OR explicit note lists into 4-voice chords & bass root/fifth pairs."""
    # Build a full 7-note harmonic scale if a 5-note pentatonic scale was chosen
    if len(scale_intervals) >= 7:
        harm_scale = scale_intervals[:7]
    elif 3 in scale_intervals or 10 in scale_intervals:
        harm_scale = SCALE_LIBRARY["minor"]
    else:
        harm_scale = SCALE_LIBRARY["major"]

    def deg_midi(base: int, deg: int) -> int:
        oct_s, idx = divmod(deg, len(harm_scale))
        return base + 12 * oct_s + harm_scale[idx]

    entries = raw_chords if (isinstance(raw_chords, (list, tuple)) and len(raw_chords) > 0) else [1, 5, 6, 4]
    voicings: list[tuple[int, int, int, int]] = []
    bass_pairs: list[tuple[int, int]] = []

    for entry in entries:
        if isinstance(entry, (list, tuple)) and len(entry) >= 2:
            midis = [parse_note_to_midi(n, default_octave=3) for n in entry]
            while len(midis) < 4:
                midis.append(midis[0] + 12)
            r_m, t_m, f_m, top_m = midis[0], midis[1], midis[2], midis[3]
        else:
            if isinstance(entry, (int, np.integer)):
                deg = int(entry) - 1 if int(entry) >= 1 else int(entry)
            else:
                clean_r = re.sub(r"[^ivIV0-9-]", "", str(entry).strip())
                if clean_r.lstrip("-").isdigit():
                    v = int(clean_r)
                    deg = v - 1 if v >= 1 else v
                else:
                    deg = _ROMAN_DEGREE_MAP.get(clean_r.lower(), 0)
            base_3 = root_midi - 12
            r_m = deg_midi(base_3, deg)
            t_m = deg_midi(base_3, deg + 2)
            f_m = deg_midi(base_3, deg + 4)
            top_m = deg_midi(base_3, deg + 7)
            while r_m > 56:
                r_m, t_m, f_m, top_m = r_m - 12, t_m - 12, f_m - 12, top_m - 12
            while r_m < 43:
                r_m, t_m, f_m, top_m = r_m + 12, t_m + 12, f_m + 12, top_m + 12

        voicings.append((r_m, t_m, f_m, top_m))
        b_root = r_m - 12 if r_m - 12 >= 34 else r_m
        b_fifth = f_m - 12 if f_m - 12 >= 36 else f_m
        bass_pairs.append((b_root, b_fifth))

    return voicings, bass_pairs


def _auto_generate_melody_from_spec(
    root_midi: int,
    scale_intervals: tuple[int, ...],
    chord_voicings: list[tuple[int, int, int, int]],
    meter_steps: int,
    contour: str,
    lead_inst: str,
    seed: int,
) -> tuple[list[Optional[tuple[int, int, float]]], list[Optional[tuple[int, int, float]]]]:
    """Fallback melody composer when a Music Spec defines instruments/groove/chords without explicit note tokens."""
    reg_shift = 17 if lead_inst == "musicbox" else 12
    lead_base = root_midi + reg_shift
    lo_cap = 62 if lead_inst == "musicbox" else 57
    hi_cap = 94 if lead_inst == "musicbox" else 88
    ladder: list[int] = []
    for oct_i in range(-1, 2):
        for semi in scale_intervals:
            m = lead_base + 12 * oct_i + semi
            if lo_cap <= m <= hi_cap:
                ladder.append(m)
    ladder = sorted(set(ladder))
    mid = len(ladder) // 2

    def nearest_to_chord(hint_idx: int, chord: tuple[int, int, int, int], root_only: bool = False) -> int:
        pcs = {chord[0] % 12} if root_only else {c % 12 for c in chord[:3]}
        cands = [i for i, m in enumerate(ladder) if (m % 12) in pcs]
        if not cands:
            return max(0, min(len(ladder) - 1, hint_idx))
        return min(cands, key=lambda i: abs(i - hint_idx))

    contours: dict[str, tuple[tuple[int, ...], int]] = {
        "arch": ((1, 1, 2, -1, -1, 1), -2),
        "leap": ((3, -1, -1, 1, -2, 1), -1),
        "cascade": ((-1, -1, 1, -2, -1, 1), 3),
        "pendulum": ((2, -2, 1, -1, 2, -2), 0),
        "fanfare": ((2, 2, -1, 1, -2, -1), -2),
    }
    deltas, init_off = contours.get(contour, contours["arch"])
    inflects = ((0, 0, 0, 0, 0, 0), (0, 1, 0, -1, 0, 0), (1, 0, -1, 0, 1, 0))
    inf = inflects[seed % len(inflects)]

    if meter_steps == 6:
        rhythm = (1, 0, 1, 1, 0, 1)
        strong_2 = 3
    elif lead_inst in ("felt_piano", "xiao"):
        rhythm = (1, 0, 0, 1, 1, 0, 1, 0)
        strong_2 = 4
    else:
        rhythms_8 = (
            (1, 0, 1, 1, 0, 1, 1, 0),
            (1, 1, 0, 1, 1, 0, 1, 0),
            (1, 0, 1, 1, 1, 0, 1, 0),
        )
        rhythm = rhythms_8[seed % len(rhythms_8)]
        strong_2 = 4

    n_bars = max(4, len(chord_voicings))
    melody: list[Optional[tuple[int, int, float]]] = []
    counter: list[Optional[tuple[int, int, float]]] = []

    for bar_i in range(n_bars):
        chord = chord_voicings[bar_i % len(chord_voicings)]
        is_climax = (bar_i % 4 == 2)
        is_cadence = (bar_i % 4 == 3)
        start_hint = (mid + 3) if is_climax else (mid + init_off + (1 if bar_i % 4 == 1 else 0))
        cur = nearest_to_chord(start_hint, chord, root_only=(contour == "fanfare" and bar_i == 0))
        active = [s for s, on in enumerate(rhythm) if on]
        bar_slots: list[Optional[int]] = [None] * meter_steps
        for pos, s in enumerate(active):
            if pos > 0:
                if is_cadence and pos == len(active) - 1:
                    cur = nearest_to_chord(mid, chord_voicings[0], root_only=True)
                else:
                    mv = deltas[(pos - 1) % len(deltas)] + inf[(pos - 1) % len(inf)]
                    cur = max(0, min(len(ladder) - 1, cur + mv))
                    if s == strong_2:
                        cur = nearest_to_chord(cur, chord)
            bar_slots[s] = ladder[cur]

        for s in range(meter_steps):
            m_val = bar_slots[s]
            if m_val is None:
                melody.append(None)
            else:
                hold = 1
                while s + hold < meter_steps and bar_slots[s + hold] is None:
                    hold += 1
                bend = 1.5 if (lead_inst == "guzheng" and s == 3 and bar_i % 2 == 0) else 0.0
                melody.append((m_val, hold, bend))

            if s == meter_steps - 2 and bar_slots[s] is None and bar_i % 2 == 1:
                ans_idx = nearest_to_chord(mid + 2, chord)
                counter.append((ladder[ans_idx], 2, 0.0))
            else:
                counter.append(None)

    return melody, counter


def normalize_music_spec(raw_spec: dict[str, Any]) -> dict[str, Any]:
    """Validate and normalize an open Music Spec dictionary into executable synthesis parameters."""
    title = str(raw_spec.get("title") or "自定义故事配乐").strip()
    key_str = str(raw_spec.get("key") or "D4").strip()
    root_midi = parse_note_to_midi(key_str, default_octave=4)
    # Keep root reference centered near C4 (55..69)
    while root_midi < 55:
        root_midi += 12
    while root_midi > 69:
        root_midi -= 12

    raw_scale = raw_spec.get("scale", "major")
    if isinstance(raw_scale, (list, tuple)):
        scale_intervals = tuple(sorted({int(x) % 12 for x in raw_scale})) or (0, 2, 4, 7, 9)
        scale_name = "custom"
    else:
        scale_name = str(raw_scale).strip().lower()
        if scale_name not in SCALE_LIBRARY:
            raise ValueError(f"未知音阶 scale={scale_name!r}，可选: {', '.join(SCALE_LIBRARY)} 或自定义半音数组")
        scale_intervals = SCALE_LIBRARY[scale_name]

    bpm = float(raw_spec.get("bpm", 116.0))
    if not math.isfinite(bpm) or not (50.0 <= bpm <= 180.0):
        raise ValueError(f"BPM 需在 50~180 之间（当前: {bpm}）")

    meter = str(raw_spec.get("meter") or "4/4").strip()
    meter_steps = 6 if meter in ("3/4", "6/8") else 8
    sub_steps_per_bar = meter_steps * 2  # 16th-note resolution (16 for 4/4, 12 for 3/4)
    swing = float(np.clip(float(raw_spec.get("swing", 0.0)), 0.0, 0.36))

    inst = raw_spec.get("instruments") or {}
    lead_inst = str(inst.get("lead") or raw_spec.get("lead") or "felt_piano").strip()
    harmony_inst = str(inst.get("harmony") or raw_spec.get("harmony") or "strings_swell").strip()
    bass_inst = str(inst.get("bass") or raw_spec.get("bass") or "pizz_bass").strip()
    drum_kit = str(inst.get("drums") or raw_spec.get("drums") or "modern_pocket").strip()

    for val, choices, label in (
        (lead_inst, LEAD_INSTRUMENTS, "lead"),
        (harmony_inst, HARMONY_INSTRUMENTS, "harmony"),
        (bass_inst, BASS_INSTRUMENTS, "bass"),
        (drum_kit, DRUM_KITS, "drums"),
    ):
        if val not in choices:
            raise ValueError(f"未知 {label} 乐器 {val!r}，可选: {', '.join(choices)}")

    grv = raw_spec.get("groove") or {}
    harmony_mode = str(grv.get("harmony_mode") or raw_spec.get("harmony_mode") or (
        "none" if harmony_inst == "none" else ("waltz_chord" if meter_steps == 6 else "arp_8")
    )).strip()
    bass_mode = str(grv.get("bass_mode") or raw_spec.get("bass_mode") or (
        "none" if bass_inst == "none" else "syncopated_pocket"
    )).strip()
    drum_feel = str(grv.get("drum_feel") or raw_spec.get("drum_feel") or (
        "none" if drum_kit == "none" else ("waltz_pulse" if meter_steps == 6 else "syncopated_pocket")
    )).strip()

    if harmony_mode not in HARMONY_MODES:
        raise ValueError(f"未知 harmony_mode={harmony_mode!r}，可选: {', '.join(HARMONY_MODES)}")
    if bass_mode not in BASS_MODES:
        raise ValueError(f"未知 bass_mode={bass_mode!r}，可选: {', '.join(BASS_MODES)}")
    if drum_feel not in DRUM_FEELS:
        raise ValueError(f"未知 drum_feel={drum_feel!r}，可选: {', '.join(DRUM_FEELS)}")

    raw_grid = grv.get("drum_grid") or raw_spec.get("drum_grid")
    if isinstance(raw_grid, dict) and raw_grid:
        drum_grid = {
            lane: str(raw_grid.get(lane) or "." * sub_steps_per_bar).replace(" ", "")
            for lane in ("kick", "snare", "hat", "perc")
        }
    elif drum_kit == "none" or drum_feel == "none":
        drum_grid = {lane: "." * sub_steps_per_bar for lane in ("kick", "snare", "hat", "perc")}
    elif meter_steps == 6:
        drum_grid = dict(_PRESET_DRUM_GRIDS_12["waltz_pulse"])
    else:
        drum_grid = dict(_PRESET_DRUM_GRIDS_16.get(drum_feel, _PRESET_DRUM_GRIDS_16["syncopated_pocket"]))

    mix = raw_spec.get("mix") or {}
    sidechain = float(np.clip(float(mix.get("sidechain", raw_spec.get("sidechain", 0.0))), 0.0, 0.80))
    reverb = float(np.clip(float(mix.get("reverb", raw_spec.get("reverb", 0.20))), 0.0, 0.50))
    room_size = float(np.clip(float(mix.get("room_size", raw_spec.get("room_size", 1.05))), 0.5, 2.2))

    chord_voicings, bass_pairs = _compile_chords_and_bass(raw_spec.get("chords"), root_midi, scale_intervals)
    contour = str(raw_spec.get("contour") or "arch").strip()
    seed = int(raw_spec["seed"]) if raw_spec.get("seed") is not None else _stable_hash32(json.dumps(raw_spec, sort_keys=True, ensure_ascii=False))

    raw_melody = raw_spec.get("melody")
    raw_counter = raw_spec.get("counter")
    if isinstance(raw_melody, list) and len(raw_melody) > 0:
        melody_events = _parse_melody_sequence(raw_melody)
        counter_events = _parse_melody_sequence(raw_counter) if isinstance(raw_counter, list) and raw_counter else [None] * len(melody_events)
    else:
        melody_events, counter_events = _auto_generate_melody_from_spec(
            root_midi, scale_intervals, chord_voicings, meter_steps, contour, lead_inst, seed,
        )

    ending = str(raw_spec.get("ending") or "auto").strip()
    if ending not in ENDING_STYLES:
        raise ValueError(f"未知 ending={ending!r}，可选: {', '.join(ENDING_STYLES)}")

    spec_cues: list[tuple[float, str]] = []
    for item in raw_spec.get("cues") or ():
        if isinstance(item, dict):
            t_c, eff_c = float(item["time"]), str(item["effect"]).strip()
            _validate_cue(t_c, eff_c)
            spec_cues.append((t_c, eff_c))

    return {
        "title": title,
        "root_midi": root_midi,
        "musical_key": f"{_CANONICAL_PITCH[root_midi % 12]}_{scale_name}",
        "scale_intervals": scale_intervals,
        "bpm": bpm,
        "meter": "3/4" if meter_steps == 6 else "4/4",
        "meter_steps": meter_steps,
        "sub_steps_per_bar": sub_steps_per_bar,
        "swing": swing,
        "lead_inst": lead_inst,
        "harmony_inst": harmony_inst,
        "bass_inst": bass_inst,
        "drum_kit": drum_kit,
        "harmony_mode": harmony_mode,
        "bass_mode": bass_mode,
        "drum_feel": drum_feel,
        "drum_grid": drum_grid,
        "sidechain": sidechain,
        "reverb": reverb,
        "room_size": room_size,
        "chord_voicings": chord_voicings,
        "bass_pairs": bass_pairs,
        "melody_events": melody_events,
        "counter_events": counter_events,
        "contour": contour,
        "ending": ending,
        "spec_cues": spec_cues,
        "seed": seed,
    }


def build_commission_spec_template(
    *,
    theme: str = "",
    mascot: str = "",
    style_brief: str = "",
    emotion: str = "",
    color_palette: str = "",
    story_beat: str = "",
    movement: str = "",
) -> dict[str, Any]:
    """
    Create an editable per-commission `story_music_spec.json` skeleton for `hb.py blueprint --work-dir`.
    The AI agent should customize `key`, `scale`, `bpm`, `instruments`, `drum_grid`, `chords`, and `melody`
    to match the specific visual design and story video action before running Stage 3.5.
    """
    summary = " · ".join(p.strip() for p in (theme if theme != "主题创作" else "", mascot, story_beat) if p and p.strip()) or "封面故事配乐"
    return {
        "title": f"{summary} — 待按故事定稿画面与动作节奏定制（参考 references/audio-spec.md）",
        "design_context": {
            "visual_style": style_brief.strip() or "按本次表现手法选配器",
            "emotion_and_colors": " · ".join(p.strip() for p in (emotion, color_palette) if p and p.strip()) or "按本次情绪定调式与速度",
            "story_action": " · ".join(p.strip() for p in (story_beat, movement) if p and p.strip()) or "按故事展开动作编排旋律与卡点",
        },
        "key": "D",
        "scale": "pentatonic_major",
        "bpm": 116.0,
        "meter": "4/4",
        "swing": 0.0,
        "instruments": {
            "lead": "felt_piano",
            "harmony": "ukulele_strum",
            "bass": "pizz_bass",
            "drums": "modern_pocket",
        },
        "groove": {
            "harmony_mode": "offbeat_chop",
            "bass_mode": "syncopated_pocket",
            "drum_grid": {
                "kick":  "X.....x.X...x...",
                "snare": "....X.......X...",
                "hat":   "..x...x...x...xx",
                "perc":  "o...............",
            },
        },
        "mix": {
            "sidechain": 0.20,
            "reverb": 0.20,
            "room_size": 1.05,
        },
        "chords": [1, 5, 6, 4],
        "contour": "arch",
        "melody": [],
        "cues": [],
    }


def _legacy_style_to_spec(
    style: AudioStyle,
    *,
    theme: str = "",
    emotion: str = "",
    style_brief: str = "",
    movement: str = "",
    seed: Optional[int] = None,
) -> dict[str, Any]:
    """Translate legacy 6-style enum calls into open Music Specs so all existing CLI/tests remain 100% compatible."""
    ctx = " ".join(p.strip() for p in (theme, emotion, style_brief, movement) if p and p.strip() and p.strip() != "主题创作")
    fp = _stable_hash32(f"{style}|{ctx}") if ctx else 0
    eff_seed = ((int(seed) ^ fp) & 0x7FFFFFFF) if (seed is not None and ctx) else (
        int(seed) & 0x7FFFFFFF if seed is not None else fp
    )
    contours = ("arch", "leap", "cascade", "pendulum", "fanfare")
    contour = contours[eff_seed % len(contours)] if (ctx or seed is not None) else "arch"

    presets: dict[AudioStyle, dict[str, Any]] = {
        "guofeng_lucky": {
            "keys": ("D", "G", "A", "C", "F"),
            "scales": ("pentatonic_major", "yayue"),
            "bpm": 114.0,
            "meter": "4/4",
            "instruments": {"lead": "guzheng", "harmony": "guzheng_arp", "bass": "guzheng_bass", "drums": "oriental_perc"},
            "groove": {"harmony_mode": "arp_8", "bass_mode": "syncopated_pocket", "drum_feel": "syncopated_pocket"},
            "mix": {"sidechain": 0.0, "reverb": 0.22, "room_size": 1.12},
            "chords_pool": ([1, 5, 6, 4], [4, 5, 3, 6], [1, 3, 4, 5]),
            "ending": "chord_strum",
        },
        "guochao_drum": {
            "keys": ("A", "E", "G", "D", "C"),
            "scales": ("pentatonic_minor", "dorian"),
            "bpm": 126.0,
            "meter": "4/4",
            "instruments": {"lead": "dizi", "harmony": "guzheng_arp", "bass": "sub_808", "drums": "taiko_war"},
            "groove": {"harmony_mode": "offbeat_chop", "bass_mode": "syncopated_pocket", "drum_feel": "martial_gallop"},
            "mix": {"sidechain": 0.25, "reverb": 0.13, "room_size": 0.80},
            "chords_pool": ([1, 7, 6, 7], [6, 7, 1, 1], [1, 4, 7, 3]),
            "ending": "taiko_gong_hit",
        },
        "sweet_musicbox": {
            "keys": ("F", "C", "G", "D", "A"),
            "scales": ("major", "lydian"),
            "bpm": 110.0,
            "meter": "3/4",
            "instruments": {"lead": "musicbox", "harmony": "felt_piano", "bass": "pizz_bass", "drums": "none"},
            "groove": {"harmony_mode": "waltz_chord", "bass_mode": "pedal", "drum_feel": "none"},
            "mix": {"sidechain": 0.0, "reverb": 0.24, "room_size": 1.05},
            "chords_pool": ([1, 6, 4, 5], [1, 5, 6, 4]),
            "ending": "ritardando_tines",
        },
        "cinematic_chime": {
            "keys": ("Eb", "C", "F", "Bb", "G"),
            "scales": ("lydian", "minor"),
            "bpm": 100.0,
            "meter": "4/4",
            "instruments": {"lead": "felt_piano", "harmony": "strings_swell", "bass": "pizz_bass", "drums": "heartbeat_minimal"},
            "groove": {"harmony_mode": "ostinato", "bass_mode": "pedal", "drum_feel": "heartbeat"},
            "mix": {"sidechain": 0.0, "reverb": 0.36, "room_size": 1.60},
            "chords_pool": ([6, 4, 1, 5], [1, 6, 3, 7]),
            "ending": "warm_sustain",
        },
        "festive_pop": {
            "keys": ("G", "Bb", "F", "C", "D"),
            "scales": ("major", "mixolydian"),
            "bpm": 122.0,
            "meter": "4/4",
            "swing": 0.18,
            "instruments": {"lead": "marimba", "harmony": "ukulele_strum", "bass": "funk_bass", "drums": "pop_acoustic"},
            "groove": {"harmony_mode": "offbeat_chop", "bass_mode": "walking", "drum_feel": "four_on_floor"},
            "mix": {"sidechain": 0.15, "reverb": 0.15, "room_size": 0.85},
            "chords_pool": ([1, 5, 6, 4], [1, 3, 4, 5]),
            "ending": "chord_strum",
        },
        "cyber_groove": {
            "keys": ("C", "Bb", "Eb", "G", "F"),
            "scales": ("dorian", "minor"),
            "bpm": 126.0,
            "meter": "4/4",
            "instruments": {"lead": "supersaw", "harmony": "synth_arp", "bass": "acid_synth", "drums": "edm_909"},
            "groove": {"harmony_mode": "arp_16", "bass_mode": "octave_pump", "drum_feel": "four_on_floor"},
            "mix": {"sidechain": 0.65, "reverb": 0.18, "room_size": 0.95},
            "chords_pool": ([1, 7, 6, 7], [1, 4, 1, 7]),
            "ending": "edm_impact",
        },
    }
    p = presets[style]
    keys = p["keys"]
    scales = p["scales"]
    progs = p["chords_pool"]
    has_var = bool(ctx or seed is not None)
    bpm_offset = ((eff_seed % 9) - 4) * 1.4 if has_var else 0.0
    return {
        "title": f"{style} ({ctx or 'default'})",
        "key": keys[eff_seed % len(keys)] if has_var else keys[0],
        "scale": scales[(eff_seed // 7) % len(scales)] if has_var else scales[0],
        "bpm": round(p["bpm"] + bpm_offset, 2),
        "meter": p["meter"],
        "swing": p.get("swing", 0.0),
        "instruments": dict(p["instruments"]),
        "groove": dict(p["groove"]),
        "mix": dict(p["mix"]),
        "chords": list(progs[(eff_seed // 11) % len(progs)] if has_var else progs[0]),
        "contour": contour,
        "ending": p["ending"],
        "seed": eff_seed,
    }


def infer_audio_style_from_text(text: str, fallback: Optional[AudioStyle] = None) -> AudioStyle:
    """Lightweight legacy helper preserved for backward compatibility."""
    cleaned = text.strip().lower()
    if not cleaned or cleaned == "主题创作":
        return fallback or "cinematic_chime"
    if any(k in cleaned for k in ("炭笔", "素描", "水墨", "留白", "极简", "黑白", "远山", "雪", "星空")):
        return "cinematic_chime"
    if any(k in cleaned for k in ("醒狮", "舞狮", "舞龙", "战鼓", "锣鼓", "国潮", "破阵", "武侠")):
        return "guochao_drum"
    if any(k in cleaned for k in ("赛博", "霓虹", "电音", "像素", "街机", "机甲", "太空", "cyber")):
        return "cyber_groove"
    if any(k in cleaned for k in ("毛毡", "绘本", "猫", "柴犬", "小狗", "小羊", "小兔", "蛋糕", "萌", "治愈", "八音盒")):
        return "sweet_musicbox"
    if any(k in cleaned for k in ("古风", "国风", "工笔", "敦煌", "锦鲤", "桃花", "江南", "飞天", "汉服")):
        return "guofeng_lucky"
    if any(k in cleaned for k in ("除夕", "暴富", "烟花", "鞭炮", "喜庆", "热闹", "派对", "财神")):
        return "festive_pop"
    return fallback or "festive_pop"


# ============================================================================
# 4. Universal Multi-Track Sequencer & Mastering Renderer
# ============================================================================


def _render_lead_voice(inst: str, midi: int, dur: float, bend: float, sr: int, variant: int = 0) -> np.ndarray:
    freq = _midi_to_freq(midi)
    if inst == "guzheng":
        return _synth_guzheng(freq, dur=max(0.45, dur), brightness=0.72, bend_semitones=bend, sr=sr, seed=variant)
    if inst == "dizi":
        return _synth_bamboo_flute(freq, dur=max(0.38, dur), bright_membrane=True, bend_semitones=bend, sr=sr, seed=variant)
    if inst == "xiao":
        return _synth_bamboo_flute(freq, dur=max(0.55, dur), bright_membrane=False, bend_semitones=bend, sr=sr, seed=variant)
    if inst == "felt_piano":
        return _synth_felt_piano(freq, dur=max(0.75, dur), soft_felt=True, sr=sr)
    if inst == "bright_piano":
        return _synth_felt_piano(freq, dur=max(0.65, dur), soft_felt=False, sr=sr)
    if inst == "rhodes":
        return _synth_rhodes_ep(freq, dur=max(0.65, dur), sr=sr)
    if inst == "musicbox":
        return _synth_mechanical_musicbox(freq, dur=max(0.75, dur), sr=sr)
    if inst == "marimba":
        return _synth_marimba_pop_lead(freq, dur=max(0.36, dur), sr=sr)
    if inst == "celesta":
        return _synth_jade_bell(freq, dur=max(0.65, dur), shimmer=1.1, sr=sr)
    if inst == "supersaw":
        return _synth_supersaw_lead(freq, dur=max(0.32, dur), bend_semitones=bend, sr=sr)
    if inst == "pluck_synth":
        return _synth_pluck_synth(freq, dur=max(0.30, dur), sr=sr)
    if inst == "brass_lead":
        return _synth_brass_lead(freq, dur=max(0.40, dur), sr=sr)
    return _synth_felt_piano(freq, dur=max(0.70, dur), soft_felt=True, sr=sr)


def _render_bass_voice(inst: str, midi: int, dur: float, accent: bool, sr: int) -> np.ndarray:
    freq = _midi_to_freq(midi)
    if inst == "acid_synth":
        return _synth_acid_synth_bass(freq, dur=dur, cutoff_peak=2300.0 if not accent else 1300.0, sr=sr)
    if inst == "sub_808":
        return _synth_sub_808(freq, dur=max(0.35, dur), sr=sr)
    if inst == "funk_bass":
        return _synth_bass_pluck(freq, dur=max(0.32, dur), slap_bright=True, sr=sr)
    if inst == "guzheng_bass":
        return _synth_guzheng(_midi_to_freq(midi + 12), dur=max(0.55, dur), brightness=0.76, sr=sr, seed=19)
    return _synth_bass_pluck(freq, dur=max(0.36, dur), slap_bright=False, sr=sr)


def synthesize_from_music_spec(
    out_wav_path: Path | str,
    spec: dict[str, Any] | Path | str,
    duration_sec: float = 12.0,
    *,
    bpm_override: Optional[float] = None,
    fps: int = 24,
    beats_every_frames: Optional[int] = None,
    beat_start: Optional[float] = None,
    beat_end: Optional[float] = None,
    pop_at: Optional[float] = None,
    sample_rate: int = WECHAT_AUDIO_SAMPLE_RATE,
    cues: Optional[list[tuple[float, str]]] = None,
    auto_cues: bool = False,
    input_video: Optional[Path | str] = None,
    fade_in_sec: float = 0.03,
    fade_out_sec: float = 0.25,
) -> dict[str, Any]:
    """Render any custom Music Spec into a 1–15s stereo 44.1kHz WAV with timed visual cues."""
    if not (1.0 <= duration_sec <= 15.0):
        raise ValueError(f"封面故事音频时长需在 1.0~15.0 秒之间（当前: {duration_sec}s）。")
    if any(not math.isfinite(fade) or fade < 0 for fade in (fade_in_sec, fade_out_sec)):
        raise ValueError("淡入淡出时间必须是有限的非负秒数。")

    cfg = normalize_music_spec(load_music_spec(spec))
    for time_sec, effect in cues or ():
        _validate_cue(time_sec, effect)
    detected = detect_video_cues(input_video, max_cues=6) if auto_cues and input_video is not None else []
    timeline = sorted({
        (t, effect)
        for t, effect in [*cfg["spec_cues"], *(cues or ()), *detected]
        if t < duration_sec
    })

    sr = int(sample_rate)
    if sr <= 0:
        raise ValueError("采样率必须大于 0 Hz。")
    n_samples = int(round(sr * duration_sec))
    music_bus = np.zeros((n_samples, 2), dtype=np.float64)
    sfx_bus = np.zeros((n_samples, 2), dtype=np.float64)

    explicit_frame_sync = bool(beats_every_frames and beats_every_frames > 0)
    if explicit_frame_sync:
        step8_sec = int(beats_every_frames) / float(max(1, fps))
        eff_bpm = 30.0 / step8_sec
    elif bpm_override and bpm_override > 0:
        eff_bpm = float(bpm_override)
        if not math.isfinite(eff_bpm):
            raise ValueError("BPM 必须为有限数值。")
        step8_sec = 30.0 / eff_bpm
    else:
        eff_bpm = float(cfg["bpm"])
        step8_sec = 30.0 / eff_bpm
    step16_sec = 0.5 * step8_sec

    meter_steps: int = cfg["meter_steps"]
    sub_steps_bar: int = cfg["sub_steps_per_bar"]
    swing: float = 0.0 if explicit_frame_sync else cfg["swing"]
    lead_inst: str = cfg["lead_inst"]
    harmony_inst: str = cfg["harmony_inst"]
    bass_inst: str = cfg["bass_inst"]
    drum_kit: str = cfg["drum_kit"]
    harmony_mode: str = cfg["harmony_mode"]
    bass_mode: str = cfg["bass_mode"]
    drum_grid: dict[str, str] = cfg["drum_grid"]
    chord_voicings: list[tuple[int, int, int, int]] = cfg["chord_voicings"]
    bass_pairs: list[tuple[int, int]] = cfg["bass_pairs"]
    melody_events = cfg["melody_events"]
    counter_events = cfg["counter_events"]
    home_chord = tuple(m + 12 for m in chord_voicings[0][:3])

    has_pop = pop_at is not None and 0.05 < float(pop_at) < (duration_sec - 0.55)
    if has_pop:
        t_pop = float(pop_at)
        _add_stereo(music_bus, _synth_airy_whoosh(min(0.65, t_pop * 0.6), rise=True, sr=sr), 0.0, sr, gain=0.18, pan=0.0)
        _add_stereo(sfx_bus, _synth_pop_burst(sr=sr), t_pop, sr, gain=0.72, pan=0.0)

    t_b0 = float(beat_start) if beat_start is not None else ((float(pop_at) + 0.42) if has_pop else 0.04)
    t_b0 = max(0.0, min(t_b0, duration_sec - step8_sec * 2.0))
    t_b1 = float(beat_end) if beat_end is not None else max(t_b0 + step8_sec, duration_sec - 0.60)
    t_b1 = min(duration_sec - 0.16, max(t_b0 + step8_sec, t_b1))

    cache_box: dict[tuple[Any, ...], np.ndarray] = {}

    def cached(tag: str, *args: Any, fn: Any) -> np.ndarray:
        key = (tag, *args)
        if key not in cache_box:
            cache_box[key] = fn()
        return cache_box[key]

    # --- A. 16th-Note Programmable Drum Sequencer ---
    kick_times: list[float] = []
    if drum_kit != "none":
        if drum_kit == "edm_909":
            k_sig = _synth_edm_kick(sr)
            s_sig = _synth_edm_snare_clap(sr, seed=1)
            hc_sig = _synth_edm_hihat(open_hat=False, sr=sr)
            ho_sig = _synth_edm_hihat(open_hat=True, sr=sr)
            p_sig = _synth_airy_whoosh(dur=0.25, rise=True, sr=sr)
        elif drum_kit == "taiko_war":
            k_sig = _synth_tanggu(sr, rim_hit=False)
            s_sig = _synth_tanggu(sr, rim_hit=True)
            hc_sig = _synth_tanggu(sr, rim_hit=True)
            ho_sig = _synth_warm_gong(sr, bright_cymbal=False)
            p_sig = _synth_warm_gong(sr, bright_cymbal=False)
        elif drum_kit == "oriental_perc":
            k_sig = _synth_heartbeat_sub_kick(warm_soft=True, sr=sr)
            s_sig = _synth_finger_snap(bamboo_tone=True, sr=sr)
            hc_sig = _synth_bamboo_shaker(sr=sr, seed=21)
            ho_sig = _synth_warm_gong(sr, bright_cymbal=True)
            p_sig = _synth_warm_gong(sr, bright_cymbal=True)
        elif drum_kit == "pop_acoustic":
            k_sig = _synth_heartbeat_sub_kick(warm_soft=False, sr=sr)
            s_sig = _synth_edm_snare_clap(sr, seed=17)
            hc_sig = _synth_bamboo_shaker(sr=sr, seed=5)
            ho_sig = _synth_edm_hihat(open_hat=True, sr=sr)
            p_sig = _synth_finger_snap(bamboo_tone=False, sr=sr)
        elif drum_kit == "heartbeat_minimal":
            k_sig = _synth_heartbeat_sub_kick(warm_soft=True, sr=sr)
            s_sig = _synth_finger_snap(bamboo_tone=True, sr=sr)
            hc_sig = _synth_bamboo_shaker(sr=sr, seed=9)
            ho_sig = _synth_warm_gong(sr, bright_cymbal=True)
            p_sig = ho_sig
        else:  # modern_pocket
            k_sig = _synth_heartbeat_sub_kick(warm_soft=True, sr=sr)
            s_sig = _synth_finger_snap(bamboo_tone=False, sr=sr)
            hc_sig = _synth_bamboo_shaker(sr=sr, seed=12)
            ho_sig = _synth_warm_gong(sr, bright_cymbal=True)
            p_sig = _synth_finger_snap(bamboo_tone=True, sr=sr)

        sub_idx = 0
        while True:
            t_16 = t_b0 + sub_idx * step16_sec
            if t_16 >= t_b1 - 1e-4:
                break
            pos16 = sub_idx % sub_steps_bar
            # Apply swing to off-beat 8ths (pos16 % 4 == 2)
            sw_off = (swing * step8_sec) if (pos16 % 4 == 2) else 0.0
            t_hit = min(duration_sec - 0.10, t_16 + sw_off)

            k_ch = drum_grid["kick"][pos16 % len(drum_grid["kick"])]
            if k_ch in ("x", "X"):
                k_gain = (0.62 if drum_kit in ("edm_909", "taiko_war") else 0.40) * (1.15 if k_ch == "X" else 0.88)
                _add_stereo(sfx_bus, k_sig, t_hit, sr, gain=k_gain, pan=0.0)
                if drum_kit == "taiko_war" and k_ch == "X":
                    _add_stereo(sfx_bus, cached("tk_sub", fn=lambda: _synth_sub_808(55.0, dur=0.35, sr=sr)), t_hit, sr, gain=0.32, pan=0.0)
                kick_times.append(t_hit)

            s_ch = drum_grid["snare"][pos16 % len(drum_grid["snare"])]
            if s_ch in ("x", "X"):
                s_gain = (0.42 if drum_kit in ("edm_909", "pop_acoustic") else 0.26) * (1.12 if s_ch == "X" else 0.90)
                _add_stereo(sfx_bus, s_sig, t_hit, sr, gain=s_gain, pan=0.08 if (pos16 // 4) % 2 == 0 else -0.08)

            h_ch = drum_grid["hat"][pos16 % len(drum_grid["hat"])]
            if h_ch in ("x", "X", "o"):
                is_open = (h_ch == "o")
                base_hg = 0.14 if drum_kit in ("edm_909", "taiko_war") else 0.065
                _add_stereo(sfx_bus, ho_sig if is_open else hc_sig, t_hit, sr, gain=base_hg * (1.25 if is_open or h_ch == "X" else 1.0), pan=0.28 if pos16 % 2 == 0 else -0.28)

            p_ch = drum_grid["perc"][pos16 % len(drum_grid["perc"])]
            if p_ch in ("x", "X", "o"):
                p_gain = 0.28 if drum_kit == "taiko_war" else 0.12
                _add_stereo(music_bus, p_sig, t_hit, sr, gain=p_gain, pan=0.30)

            sub_idx += 1

    # --- B. 8th-Note Melodic, Harmonic & Bass Sequencer ---
    tick_acc = _synth_draw_tick(1080.0, accent=True, sr=sr) if explicit_frame_sync else None
    tick_reg = _synth_draw_tick(920.0, accent=False, sr=sr) if explicit_frame_sync else None

    beat_count = 0
    b = 0
    while True:
        t_8 = t_b0 + b * step8_sec
        if t_8 >= t_b1 - 1e-4:
            break
        bar_i = (b // meter_steps) % len(chord_voicings)
        s_in_bar = b % meter_steps
        sw_off = (swing * step8_sec) if (s_in_bar % 2 == 1) else 0.0
        t_step = min(duration_sec - 0.12, t_8 + sw_off)

        chord = chord_voicings[bar_i]
        b_root, b_fifth = bass_pairs[bar_i]

        if explicit_frame_sync and tick_acc is not None and tick_reg is not None:
            _add_stereo(sfx_bus, tick_acc if s_in_bar == 0 else tick_reg, t_8, sr, gain=0.34 if s_in_bar == 0 else 0.22)

        # 1. Harmony / Accompaniment Track
        if harmony_inst != "none" and harmony_mode != "none":
            if harmony_mode == "pad_swell" and s_in_bar == 0:
                sw_dur = min(duration_sec, meter_steps * step8_sec + 0.45)
                if harmony_inst == "strings_swell":
                    pad_s = cached("str_sw", chord[:3], round(sw_dur, 2), fn=lambda c=chord[:3], d=sw_dur: _synth_bowed_strings_swell(c, d, sr=sr))
                else:
                    pad_s = cached("rh_sw", chord[:3], round(sw_dur, 2), fn=lambda c=chord[:3], d=sw_dur: _synth_rhodes_chord_stab(tuple(m + 12 for m in c), dur=d, sr=sr))
                _add_stereo(music_bus, pad_s, t_8, sr, gain=0.25)

            elif harmony_mode == "offbeat_chop" and s_in_bar % 2 == 1:
                up_c = tuple(m + 12 for m in chord)
                if harmony_inst == "ukulele_strum":
                    h_sig = cached("uke_c", up_c, s_in_bar % 3, fn=lambda c=up_c, sd=s_in_bar % 3: _synth_ukulele_strum(c, dur=0.32, sr=sr, seed=sd))
                elif harmony_inst == "rhodes_chord":
                    h_sig = cached("rh_c", up_c, fn=lambda c=up_c: _synth_rhodes_chord_stab(c, dur=0.36, sr=sr))
                else:
                    h_sig = cached("gen_c", up_c[s_in_bar % 3], fn=lambda m=up_c[s_in_bar % 3]: _render_lead_voice(
                        "guzheng" if harmony_inst == "guzheng_arp" else ("musicbox" if harmony_inst == "musicbox" else "felt_piano"),
                        m, 0.40, 0.0, sr,
                    ))
                _add_stereo(music_bus, h_sig, t_step, sr, gain=0.24, pan=0.22 if s_in_bar % 4 == 1 else -0.22)

            elif harmony_mode in ("arp_8", "ostinato"):
                if harmony_inst == "strings_swell" and s_in_bar == 0:
                    sw_dur = min(duration_sec, meter_steps * step8_sec + 0.45)
                    pad_s = cached("str_ost", chord[:3], round(sw_dur, 2), fn=lambda c=chord[:3], d=sw_dur: _synth_bowed_strings_swell(c, d, sr=sr))
                    _add_stereo(music_bus, pad_s, t_8, sr, gain=0.22)
                ost_order = (0, 2, 1, 2, 0, 2, 3, 2)
                note_m = chord[ost_order[s_in_bar % len(ost_order)] % len(chord)] + 12
                h_voice = "guzheng" if harmony_inst == "guzheng_arp" else (
                    "pluck_synth" if harmony_inst == "synth_arp" else (
                        "musicbox" if harmony_inst == "musicbox" else (
                            "celesta" if harmony_inst == "tingsha_bell" else "felt_piano"
                        )
                    )
                )
                arp_s = cached("h_arp8", h_voice, note_m, fn=lambda v=h_voice, m=note_m: _render_lead_voice(v, m, 0.52, 0.0, sr))
                _add_stereo(music_bus, arp_s, t_step, sr, gain=0.20 if s_in_bar in (0, 4) else 0.14, pan=-0.28 + 0.18 * (s_in_bar % 4))

            elif harmony_mode == "arp_16":
                n_a = chord[s_in_bar % 4] + 12
                n_b = chord[(s_in_bar + 2) % 4] + 24
                h_voice = "pluck_synth" if harmony_inst == "synth_arp" else "guzheng"
                sa = cached("arp16", h_voice, n_a, fn=lambda v=h_voice, m=n_a: _render_lead_voice(v, m, 0.20, 0.0, sr))
                sb = cached("arp16", h_voice, n_b, fn=lambda v=h_voice, m=n_b: _render_lead_voice(v, m, 0.18, 0.0, sr))
                _add_stereo(music_bus, sa, t_8, sr, gain=0.16, pan=-0.42 if s_in_bar % 2 == 0 else 0.42)
                if t_8 + step16_sec < t_b1:
                    _add_stereo(music_bus, sb, t_8 + step16_sec, sr, gain=0.14, pan=0.42 if s_in_bar % 2 == 0 else -0.42)

            elif harmony_mode == "waltz_chord" and s_in_bar in (2, 4):
                ch_m = (chord[1] if s_in_bar == 2 else chord[2]) + 12
                hv = "musicbox" if harmony_inst == "musicbox" else "felt_piano"
                ws = cached("waltz_h", hv, ch_m, fn=lambda v=hv, m=ch_m: _render_lead_voice(v, m, 0.55, 0.0, sr))
                _add_stereo(music_bus, ws, t_step, sr, gain=0.20, pan=0.24 if s_in_bar == 2 else -0.20)

        # 2. Bass Track
        if bass_inst != "none" and bass_mode != "none":
            trigger_bass = False
            bm = b_root
            b_dur = step8_sec * 0.95
            if bass_mode == "octave_pump":
                trigger_bass = True
                bm = b_root if s_in_bar % 2 == 0 else (b_root + 12)
            elif bass_mode == "syncopated_pocket" and s_in_bar in (0, 3, 4, 6):
                trigger_bass = True
                bm = b_root if s_in_bar in (0, 3) else b_fifth
                b_dur = 0.42
            elif bass_mode == "walking" and s_in_bar in (0, 2, 4, 6, 7):
                trigger_bass = True
                walk_seq = (b_root, b_fifth, b_root + 12, b_fifth)
                bm = walk_seq[(s_in_bar // 2) % 4]
                b_dur = 0.36
            elif bass_mode == "root_fifth" and s_in_bar in (0, 4):
                trigger_bass = True
                bm = b_root if s_in_bar == 0 else b_fifth
                b_dur = 0.55
            elif bass_mode == "pedal" and s_in_bar == 0:
                trigger_bass = True
                bm = b_root + (12 if lead_inst == "musicbox" else 0)
                b_dur = min(1.6, meter_steps * step8_sec)

            if trigger_bass:
                bsig = cached("bass", bass_inst, bm, round(b_dur, 2), s_in_bar == 0, fn=lambda m=bm, d=b_dur, ac=(s_in_bar == 0): _render_bass_voice(bass_inst, m, d, ac, sr))
                _add_stereo(music_bus, bsig, t_step if bass_mode != "octave_pump" else t_8, sr, gain=0.38 if s_in_bar == 0 else 0.28, pan=0.0)

        # 3. Lead Melody Track
        ev = melody_events[b % len(melody_events)]
        if ev is not None:
            mel_midi, hold_steps, bend_semi = ev
            ndur = min(1.80, max(0.32, hold_steps * step8_sec * 1.12))
            lsig = cached("lead", lead_inst, mel_midi, round(ndur, 2), bend_semi, b % 3, fn=lambda m=mel_midi, d=ndur, bd=bend_semi, vr=b % 3: _render_lead_voice(lead_inst, m, d, bd, sr, variant=vr))
            _add_stereo(music_bus, lsig, t_step, sr, gain=0.45 if s_in_bar == 0 else 0.38, pan=0.15 if (b % 2 == 0) else -0.15)

        # 4. Counter-Melody / Conversational Response Track
        cev = counter_events[b % len(counter_events)] if counter_events else None
        if cev is not None:
            c_midi, c_hold, c_bend = cev
            cdur = min(1.50, max(0.40, c_hold * step8_sec * 1.10))
            c_voice = "dizi" if lead_inst == "guzheng" else ("xiao" if lead_inst == "felt_piano" else ("celesta" if lead_inst != "celesta" else "felt_piano"))
            csig = cached("cnt", c_voice, c_midi, round(cdur, 2), c_bend, fn=lambda v=c_voice, m=c_midi, d=cdur, bd=c_bend: _render_lead_voice(v, m, d, bd, sr))
            _add_stereo(music_bus, csig, t_step + 0.008, sr, gain=0.25, pan=-0.28)

        beat_count += 1
        b += 1

    # --- C. Tailored Ending Cadence ---
    t_fin = min(duration_sec - 0.30, t_b1)
    end_mode = cfg["ending"]
    if end_mode == "auto":
        if drum_kit == "taiko_war":
            end_mode = "taiko_gong_hit"
        elif lead_inst == "musicbox":
            end_mode = "ritardando_tines"
        elif drum_kit == "edm_909" or lead_inst == "supersaw":
            end_mode = "edm_impact"
        elif lead_inst in ("felt_piano", "xiao"):
            end_mode = "warm_sustain"
        else:
            end_mode = "chord_strum"

    if end_mode == "taiko_gong_hit":
        _add_stereo(sfx_bus, _synth_tanggu(sr, rim_hit=False), t_fin, sr, gain=0.64, pan=0.0)
        _add_stereo(music_bus, _synth_warm_gong(sr, bright_cymbal=False), t_fin + 0.015, sr, gain=0.50, pan=0.10)
        _add_stereo(music_bus, _render_lead_voice(lead_inst, home_chord[0], 0.70, 0.0, sr), t_fin, sr, gain=0.38, pan=-0.20)
    elif end_mode == "ritardando_tines":
        for i, (dt, mn) in enumerate(((0.0, home_chord[0] + 12), (0.09, home_chord[1] + 12), (0.20, home_chord[2] + 12))):
            if t_fin + dt < duration_sec - 0.10:
                _add_stereo(music_bus, _synth_mechanical_musicbox(_midi_to_freq(mn), dur=0.75, sr=sr), t_fin + dt, sr, gain=0.34 - 0.04 * i, pan=-0.24 + 0.24 * i)
    elif end_mode == "edm_impact":
        _add_stereo(sfx_bus, _synth_edm_kick(sr), t_fin, sr, gain=0.66, pan=0.0)
        kick_times.append(t_fin)
        _add_stereo(music_bus, _synth_acid_synth_bass(_midi_to_freq(bass_pairs[0][0]), dur=0.55, cutoff_peak=2600.0, sr=sr), t_fin, sr, gain=0.44, pan=0.0)
        _add_stereo(music_bus, _render_lead_voice(lead_inst, home_chord[0] + 12, 0.55, 0.0, sr), t_fin, sr, gain=0.38)
    elif end_mode == "warm_sustain":
        _add_stereo(music_bus, _synth_felt_piano(_midi_to_freq(bass_pairs[0][0] + 12), dur=1.1, soft_felt=True, sr=sr), t_fin, sr, gain=0.32, pan=-0.18)
        _add_stereo(music_bus, _render_lead_voice(lead_inst, home_chord[2], 1.0, 0.0, sr), t_fin + 0.025, sr, gain=0.36, pan=0.18)
    else:  # chord_strum
        if drum_kit != "none":
            _add_stereo(sfx_bus, _synth_heartbeat_sub_kick(warm_soft=False, sr=sr), t_fin, sr, gain=0.38, pan=0.0)
        for i, mn in enumerate((*home_chord, home_chord[0] + 12)):
            _add_stereo(music_bus, _render_lead_voice(lead_inst, mn, 0.65, 0.0, sr, variant=i), t_fin + i * 0.026, sr, gain=0.28, pan=-0.30 + 0.20 * i)

    # --- D. Optional Sidechain Compression Pump ---
    if cfg["sidechain"] > 0.01 and kick_times:
        sc_depth = cfg["sidechain"]
        sc_env = np.ones(n_samples, dtype=np.float64)
        duck_len = min(n_samples, int(round(0.20 * sr)))
        t_duck = np.arange(duck_len, dtype=np.float64) / sr
        duck_curve = 1.0 - sc_depth * np.exp(-t_duck * 16.0) * np.minimum(1.0, t_duck / 0.004)
        for kt in kick_times:
            k_idx = int(round(kt * sr))
            if 0 <= k_idx < n_samples:
                end_i = min(n_samples, k_idx + duck_len)
                sc_env[k_idx:end_i] = np.minimum(sc_env[k_idx:end_i], duck_curve[: end_i - k_idx])
        music_bus *= sc_env[:, None]

    # --- E. Timed Visual Cues on Dedicated Bus ---
    cue_bus = np.zeros((n_samples, 2), dtype=np.float64)

    @cache
    def cue_sample(effect: str) -> np.ndarray:
        if effect == "pop":
            return _synth_pop_burst(sr=sr)
        return _synth_airy_whoosh(dur=0.35, rise=False, sr=sr)

    sparkle_base = (*home_chord, home_chord[0] + 12, home_chord[1] + 12)
    for t_cue, effect in timeline:
        if effect in ("pop", "whoosh"):
            if effect == "pop" and has_pop and round(t_cue * sr) == round(float(pop_at) * sr):
                continue
            _add_stereo(cue_bus, cue_sample(effect), t_cue, sr, gain=1.05 if effect == "pop" else 0.92)
        elif effect == "chime":
            for i, mn in enumerate(sparkle_base[:4]):
                _add_stereo(cue_bus, _synth_jade_bell(_midi_to_freq(mn), dur=0.75, sr=sr), t_cue + i * 0.018, sr, gain=0.48, pan=-0.45 + i * 0.30)
        else:  # sparkle
            for i, mn in enumerate(sparkle_base):
                high_m = min(96, mn + 12)
                _add_stereo(cue_bus, _synth_jade_bell(_midi_to_freq(high_m), dur=0.24, shimmer=1.4, sr=sr), t_cue + i * 0.028, sr, gain=0.48 - i * 0.04, pan=(-1) ** i * 0.48)

    # --- F. Spatial Reverb & Mobile Loudness Mastering (-14 dBFS RMS, -0.9 dBFS peak) ---
    music_wet = _apply_stereo_reverb(music_bus, sr=sr, wet_mix=cfg["reverb"], room_scale=cfg["room_size"])
    sfx_wet = _apply_stereo_reverb(sfx_bus, sr=sr, wet_mix=0.06, room_scale=0.8)
    base_master = music_wet + sfx_wet
    base_master -= np.mean(base_master, axis=0, keepdims=True)

    peak_raw = float(np.max(np.abs(base_master))) + 1e-9
    rms_raw = float(np.sqrt(np.mean(base_master**2))) + 1e-9
    target_rms = 0.17 if drum_kit in ("none", "heartbeat_minimal") else 0.20
    gain = min(target_rms / rms_raw, 1.32 / peak_raw)
    cue_wet = _apply_stereo_reverb(cue_bus, sr=sr, wet_mix=0.06, room_scale=0.8) if timeline else 0.0
    cue_scale = max(1.30, gain * 1.05)
    driven = base_master * gain + cue_wet * cue_scale

    limited = np.where(
        np.abs(driven) <= 0.75,
        driven,
        np.sign(driven) * (0.75 + 0.15 * np.tanh((np.abs(driven) - 0.75) / 0.25)),
    )

    fi_n = min(n_samples // 4, int(round(fade_in_sec * sr)))
    fo_n = min(n_samples // 3, int(round(fade_out_sec * sr)))
    if fi_n > 1:
        limited[:fi_n] *= np.linspace(0.0, 1.0, fi_n)[:, None]
    else:
        limited[0] = 0.0
    if fo_n > 1:
        limited[-fo_n:] *= (np.linspace(1.0, 0.0, fo_n) ** 1.5)[:, None]
    else:
        limited[-1] = 0.0

    final_peak = float(np.max(np.abs(limited)))
    final_rms = float(np.sqrt(np.mean(limited**2)))

    out_wav = Path(out_wav_path)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    pcm16 = np.clip(np.round(limited * 32767.0), -32768, 32767).astype(np.int16)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm16.tobytes())

    return {
        "wav_path": str(out_wav),
        "title": cfg["title"],
        "musical_key": cfg["musical_key"],
        "meter": cfg["meter"],
        "lead_instrument": f"{lead_inst}+{harmony_inst}+{bass_inst}+{drum_kit}",
        "instruments": {
            "lead": lead_inst,
            "harmony": harmony_inst,
            "bass": bass_inst,
            "drums": drum_kit,
        },
        "groove_pattern": f"{harmony_mode}/{bass_mode}/{cfg['drum_feel']}",
        "composition_seed": cfg["seed"],
        "duration_sec": round(duration_sec, 3),
        "sample_rate": sr,
        "effective_bpm": round(eff_bpm, 2),
        "beat_count": beat_count,
        "cues_applied": len(timeline),
        "auto_cues_detected": len(detected),
        "peak_dbfs": round(20.0 * math.log10(final_peak + 1e-9), 2),
        "rms_dbfs": round(20.0 * math.log10(final_rms + 1e-9), 2),
        "bytes": out_wav.stat().st_size,
    }


def synthesize_story_soundtrack(
    out_wav_path: Path | str,
    duration_sec: float = 12.0,
    style: AudioStyle = "guofeng_lucky",
    bpm: Optional[float] = None,
    fps: int = 24,
    beats_every_frames: Optional[int] = None,
    beat_start: Optional[float] = None,
    beat_end: Optional[float] = None,
    pop_at: Optional[float] = None,
    sample_rate: int = WECHAT_AUDIO_SAMPLE_RATE,
    *,
    spec: Optional[dict[str, Any] | Path | str] = None,
    theme: str = "",
    emotion: str = "",
    style_brief: str = "",
    movement: str = "",
    seed: Optional[int] = None,
    cues: Optional[list[tuple[float, str]]] = None,
    auto_cues: bool = False,
    input_video: Optional[Path | str] = None,
    fade_in_sec: float = 0.03,
    fade_out_sec: float = 0.25,
) -> dict[str, Any]:
    """Synthesize a story soundtrack either from an open Music Spec (`spec`) or a legacy style fallback."""
    if spec is not None:
        res = synthesize_from_music_spec(
            out_wav_path,
            spec,
            duration_sec=duration_sec,
            bpm_override=bpm,
            fps=fps,
            beats_every_frames=beats_every_frames,
            beat_start=beat_start,
            beat_end=beat_end,
            pop_at=pop_at,
            sample_rate=sample_rate,
            cues=cues,
            auto_cues=auto_cues,
            input_video=input_video,
            fade_in_sec=fade_in_sec,
            fade_out_sec=fade_out_sec,
        )
        res["style"] = "custom_spec"
        return res

    if style not in AUDIO_STYLE_CHOICES:
        raise ValueError(f"未知配乐风格: {style}，可选: {', '.join(AUDIO_STYLE_CHOICES)}（或传入自定义 --spec）")
    derived_spec = _legacy_style_to_spec(
        style, theme=theme, emotion=emotion, style_brief=style_brief, movement=movement, seed=seed,
    )
    res = synthesize_from_music_spec(
        out_wav_path,
        derived_spec,
        duration_sec=duration_sec,
        bpm_override=bpm,
        fps=fps,
        beats_every_frames=beats_every_frames,
        beat_start=beat_start,
        beat_end=beat_end,
        pop_at=pop_at,
        sample_rate=sample_rate,
        cues=cues,
        auto_cues=auto_cues,
        input_video=input_video,
        fade_in_sec=fade_in_sec,
        fade_out_sec=fade_out_sec,
    )
    res["style"] = style
    return res


# ============================================================================
# 5. WeChat Compliance Audio Encoding & Story MP4 Muxing
# ============================================================================


def _probe_video_info(video_path: Path, *, total_bitrate: bool = False) -> tuple[Optional[float], Optional[float]]:
    ffprobe_bin = shutil.which("ffprobe")
    if not ffprobe_bin:
        return None, None
    try:
        proc = subprocess.run(
            [
                ffprobe_bin, "-v", "error", "-select_streams", "v:0", "-show_entries",
                "stream=duration,bit_rate:format=duration,bit_rate", "-of", "json", str(video_path),
            ],
            capture_output=True, text=True,
        )
        if proc.returncode != 0:
            return None, None
        data = json.loads(proc.stdout)
        fmt = data.get("format", {})
        streams = data.get("streams", [])
        stream = streams[0] if streams and not total_bitrate else {}
        duration = stream.get("duration")
        if duration in (None, "N/A"):
            duration = fmt.get("duration")
        bitrate = stream.get("bit_rate")
        if bitrate in (None, "N/A"):
            bitrate = fmt.get("bit_rate")
        dur = float(duration) if duration not in (None, "N/A") else 0.0
        bps = int(bitrate) if bitrate not in (None, "N/A") else 0
        return dur if dur > 0 else None, bps / 1000.0 if bps > 0 else None
    except (OSError, ValueError, TypeError):
        return None, None


def _aac_options(bitrate_kbps: int) -> list[str]:
    return [
        "-c:a", "aac", "-profile:a", "aac_low", "-b:a", f"{bitrate_kbps}k",
        "-ar", str(WECHAT_AUDIO_SAMPLE_RATE), "-ac", str(STORY_VIDEO_SPEC["audio_channels"]),
    ]


def _encode_audio(
    cmd: list[str], output: Path, normalize: bool, error_label: str,
    duration: Optional[float] = None,
) -> tuple[bool, Optional[str]]:
    if normalize:
        filters = f"aformat=channel_layouts=stereo,{LOUDNORM_FILTER}"
        if duration is not None:
            filters = f"atrim=duration={duration:.6f},{filters}"
        result = subprocess.run([*cmd, "-af", filters, str(output)], capture_output=True, text=True)
        if result.returncode == 0:
            return True, None
    result = subprocess.run([*cmd, str(output)], capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"{error_label}:\n{result.stderr[-800:]}")
    return False, "FFmpeg loudnorm 执行失败，已回退为无滤镜编码。" if normalize else None


def _loudness_summary(normalized: bool) -> dict:
    return {
        "loudness_normalized": normalized,
        "target_lufs": TARGET_LUFS,
        "target_true_peak_dbtp": TARGET_TRUE_PEAK_DBTP,
    }


def mux_audio_to_story_video(
    video_path: Path | str,
    audio_path: Path | str,
    out_mp4_path: Path | str,
    audio_bitrate_kbps: int = int(STORY_VIDEO_SPEC["audio_bitrate_kbps"]),
    sample_rate: int = WECHAT_AUDIO_SAMPLE_RATE,
    audio_preview_out: Optional[Path | str] = None,
    *,
    normalize_loudness: bool = True,
) -> dict:
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        raise RuntimeError("未找到 ffmpeg，请先安装后再混流音频。")
    if sample_rate != WECHAT_AUDIO_SAMPLE_RATE:
        raise ValueError(f"微信封面故事音轨采样率必须为 {WECHAT_AUDIO_SAMPLE_RATE} Hz。")
    if audio_bitrate_kbps <= 0:
        raise ValueError("音频码率必须大于 0 kbps。")

    v_in = Path(video_path)
    a_in = Path(audio_path)
    out_mp4 = Path(out_mp4_path)
    preview = Path(audio_preview_out) if audio_preview_out else None
    if preview is not None and preview.resolve() == out_mp4.resolve():
        raise ValueError("独立试听音频与混流 MP4 必须使用不同的输出路径。")
    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    video_duration, v_kbps = _probe_video_info(v_in)
    eff_akbps = min(int(audio_bitrate_kbps), int(STORY_VIDEO_SPEC["audio_max_bitrate_kbps"]))
    max_total = min(1580, int(STORY_VIDEO_SPEC["max_bitrate_kbps"]))
    warnings: list[str] = []
    if v_kbps is not None:
        eff_akbps = min(eff_akbps, max(64, max_total - 40 - math.ceil(v_kbps)))
    with tempfile.TemporaryDirectory(dir=out_mp4.parent) as td:
        target_mp4 = Path(td) / "story.mp4"
        normalize = normalize_loudness
        while True:
            cmd = [
                ffmpeg_bin, "-y", "-i", str(v_in), "-i", str(a_in), "-map", "0:v:0", "-map", "1:a:0",
                "-c:v", "copy", *_aac_options(eff_akbps), "-shortest", "-movflags", "+faststart", "-brand", "mp42",
            ]
            normalized, warning = _encode_audio(cmd, target_mp4, normalize, "FFmpeg 混流失败", video_duration)
            if warning:
                warnings.append(warning)
                normalize = False
            _, total_kbps = _probe_video_info(target_mp4, total_bitrate=True)
            if total_kbps is None:
                raise RuntimeError("无法核实混流后的总码率，请检查 ffprobe 是否可用。")
            if total_kbps <= max_total:
                target_mp4.replace(out_mp4)
                break
            if eff_akbps <= 32:
                raise RuntimeError(
                    f"混流总码率为 {total_kbps:.1f} kbps，超过 {max_total} kbps 安全预算（平台 1600 kbps）。"
                    "请先用 `hb.py transcode-video --mode story` 压低原视频码率。"
                )
            eff_akbps = max(32, eff_akbps - max(16, math.ceil(total_kbps - max_total)))

    if preview is not None:
        preview.parent.mkdir(parents=True, exist_ok=True)
        preview_cmd = [ffmpeg_bin, "-y", "-i", str(a_in), *_aac_options(eff_akbps)]
        _, warning = _encode_audio(
            preview_cmd, preview, normalized, "FFmpeg 导出独立试听音频失败",
        )
        if warning:
            warnings.append(f"独立试听音频：{warning}")

    res = {
        "path": str(out_mp4),
        "bytes": out_mp4.stat().st_size,
        "size_kb": round(out_mp4.stat().st_size / 1024, 1),
        "audio_codec": "aac_low",
        "audio_bitrate_kbps": eff_akbps,
        "sample_rate": sample_rate,
        "total_bitrate_kbps": round(total_kbps, 3),
        **_loudness_summary(normalized),
        "wechat_audio_tip": (
            "微信实机播放需关闭手机静音键并在封面故事下拉全屏点开小喇叭；"
            "若后台本地直传预览无声，推荐先发布到视频号再在后台选择「从视频号添加」绑定。"
        ),
    }
    if preview is not None:
        res["audio_preview_path"] = str(preview)
    if warnings:
        res["warning"] = " ".join(warnings)
    return res


def generate_story_audio(
    input_video: Optional[Path | str],
    output_path: Path | str,
    style: Optional[AudioStyle] = None,
    duration_sec: float = 12.0,
    bpm: Optional[float] = None,
    fps: int = 24,
    beats_every_frames: Optional[int] = None,
    beat_start: Optional[float] = None,
    beat_end: Optional[float] = None,
    pop_at: Optional[float] = None,
    audio_bitrate_kbps: int = int(STORY_VIDEO_SPEC["audio_bitrate_kbps"]),
    audio_preview_out: Optional[Path | str] = None,
    *,
    spec: Optional[dict[str, Any] | Path | str] = None,
    theme: str = "",
    emotion: str = "",
    style_brief: str = "",
    movement: str = "",
    seed: Optional[int] = None,
    cues: Optional[list[tuple[float, str]]] = None,
    auto_cues: bool = False,
    normalize_loudness: bool = True,
    fade_in_sec: float = 0.03,
    fade_out_sec: float = 0.25,
) -> dict[str, Any]:
    """
    One-step orchestrator for `hb.py story-audio`:
    - Primary mode: takes an AI-designed per-commission `spec` (JSON path, inline JSON, or dict) and synthesizes/muxes it.
    - Legacy fallback: accepts `style` if no `spec` was provided.
    """
    resolved_style: AudioStyle = style or infer_audio_style_from_text(f"{theme} {emotion} {style_brief}")
    is_standalone = input_video is None or str(input_video).strip().lower() in ("", "none", "standalone")
    out_p = Path(output_path)
    synth_options: dict[str, Any] = {
        "style": resolved_style,
        "spec": spec,
        "bpm": bpm,
        "fps": fps,
        "beats_every_frames": beats_every_frames,
        "beat_start": beat_start,
        "beat_end": beat_end,
        "pop_at": pop_at,
        "theme": theme,
        "emotion": emotion,
        "style_brief": style_brief,
        "movement": movement,
        "seed": seed,
        "cues": cues,
        "auto_cues": auto_cues,
        "fade_in_sec": fade_in_sec,
        "fade_out_sec": fade_out_sec,
    }
    if is_standalone:
        is_wav = out_p.suffix.lower() == ".wav"
        ffmpeg_bin = shutil.which("ffmpeg")
        if is_wav and (not normalize_loudness or not ffmpeg_bin):
            result = synthesize_story_soundtrack(out_p, duration_sec, **synth_options)
            result.update(_loudness_summary(False))
            if normalize_loudness:
                result["warning"] = "未找到 ffmpeg，已导出未经 loudnorm 处理的合成 WAV。"
            return result
        if not ffmpeg_bin:
            raise RuntimeError("导出 .m4a 需安装 ffmpeg；或把输出文件名改为 .wav 可零依赖直接合成。")
        out_p.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=out_p.parent) as td:
            wav_tmp = Path(td) / "story.wav"
            synth_info = synthesize_story_soundtrack(wav_tmp, duration_sec, **synth_options)
            encoded = Path(td) / f"encoded{out_p.suffix}"
            rate_options = ["-c:a", "pcm_s16le", "-ar", str(WECHAT_AUDIO_SAMPLE_RATE), "-ac", "2"]
            if not is_wav:
                rate_options = _aac_options(audio_bitrate_kbps)
            normalized, warning = _encode_audio(
                [ffmpeg_bin, "-y", "-i", str(wav_tmp), *rate_options],
                encoded, normalize_loudness, "FFmpeg 音频编码失败",
            )
            if is_wav:
                with wave.open(str(encoded), "rb") as wf:
                    samples = np.frombuffer(wf.readframes(wf.getnframes()), dtype="<i2") / 32768.0
                synth_info["peak_dbfs"] = round(20 * math.log10(float(np.max(np.abs(samples))) + 1e-9), 2)
                synth_info["rms_dbfs"] = round(20 * math.log10(float(np.sqrt(np.mean(samples**2))) + 1e-9), 2)
                synth_info["wav_path"] = str(out_p)
            else:
                synth_info["path"] = str(out_p)
            encoded.replace(out_p)
        synth_info["bytes"] = out_p.stat().st_size
        synth_info.update(_loudness_summary(normalized))
        if warning:
            synth_info["warning"] = warning
        return synth_info

    v_path = Path(input_video)
    probed_dur, _ = _probe_video_info(v_path)
    eff_dur = probed_dur if (probed_dur is not None and 1.0 <= probed_dur <= 15.0) else duration_sec
    with tempfile.TemporaryDirectory() as td:
        wav_tmp = Path(td) / "story_soundtrack.wav"
        synth_info = synthesize_story_soundtrack(
            wav_tmp, eff_dur, input_video=v_path, **synth_options,
        )
        mux_info = mux_audio_to_story_video(
            video_path=v_path,
            audio_path=wav_tmp,
            out_mp4_path=out_p,
            audio_bitrate_kbps=audio_bitrate_kbps,
            sample_rate=WECHAT_AUDIO_SAMPLE_RATE,
            audio_preview_out=audio_preview_out,
            normalize_loudness=normalize_loudness,
        )
    return {
        "synthesis": synth_info,
        "mux": mux_info,
        **mux_info,
        "style": synth_info["style"],
        "title": synth_info["title"],
        "musical_key": synth_info["musical_key"],
        "meter": synth_info["meter"],
        "lead_instrument": synth_info["lead_instrument"],
        "instruments": synth_info["instruments"],
        "groove_pattern": synth_info["groove_pattern"],
        "composition_seed": synth_info["composition_seed"],
        "cues_applied": synth_info["cues_applied"],
        "auto_cues_detected": synth_info["auto_cues_detected"],
    }
