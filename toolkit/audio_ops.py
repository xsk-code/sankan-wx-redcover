"""Original NumPy story soundtracks, timed effects, and WeChat audio export."""

from __future__ import annotations

from functools import cache
import json
import math
from pathlib import Path
import shutil
import subprocess
import tempfile
from typing import Literal, Optional
import wave

import numpy as np

from .specs import STORY_VIDEO_SPEC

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
WECHAT_AUDIO_SAMPLE_RATE = int(STORY_VIDEO_SPEC["audio_sample_rate"])  # 44100 Hz
CUE_TYPES = ("pop", "whoosh", "chime", "sparkle")
TARGET_LUFS = -14
TARGET_TRUE_PEAK_DBTP = -1.0
LOUDNORM_FILTER = f"loudnorm=I={TARGET_LUFS}:TP={TARGET_TRUE_PEAK_DBTP}:LRA=11"

_PITCH_NAMES = (
    ("C",), ("C#", "Db"), ("D",), ("D#", "Eb"), ("E",), ("F",),
    ("F#", "Gb"), ("G",), ("G#", "Ab"), ("A",), ("A#", "Bb"), ("B",),
)
NOTE_FREQ: dict[str, float] = {
    f"{name}{octave}": round(440.0 * 2 ** ((12 * (octave - 4) + semitone - 9) / 12), 2)
    for octave in range(1, 8)
    for semitone, names in enumerate(_PITCH_NAMES)
    for name in names
}


def _validate_cue(time_sec: float, effect: str) -> None:
    if not math.isfinite(time_sec) or time_sec < 0:
        raise ValueError(f"卡点时间必须是有限的非负秒数: {time_sec}")
    if effect not in CUE_TYPES:
        raise ValueError(f"未知卡点音效: {effect}，可选: {', '.join(CUE_TYPES)}")


def parse_cues_spec(spec: str) -> list[tuple[float, str]]:
    """Parse a comma-separated cue timeline. Blank text represents an empty timeline."""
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
    """Find strong visual changes in the first 15 seconds of a story video."""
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


def _add_stereo(
    buf: np.ndarray,
    sig: np.ndarray,
    t_sec: float,
    sr: int,
    gain: float = 1.0,
    pan: float = 0.0,
) -> None:
    """Mix mono or stereo signal into stereo master buffer at t_sec with constant-power panning (-1..+1)."""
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


def _synth_guzheng(
    freq: float,
    dur: float = 0.95,
    brightness: float = 0.55,
    sr: int = WECHAT_AUDIO_SAMPLE_RATE,
    seed: int = 0,
) -> np.ndarray:
    """Physical-modeling Karplus-Strong silk-string Guzheng/Pipa pluck with warm body resonance."""
    n = max(16, int(round(sr * dur)))
    period = sr / max(40.0, freq)
    L = max(8, int(math.floor(period)))
    frac = period - L

    rng = np.random.default_rng(seed + int(freq * 100))
    noise = rng.standard_normal(L).astype(np.float64)
    noise = 0.5 * (noise + np.roll(noise, 1))
    noise = 0.5 * (noise + np.roll(noise, -1))
    t_init = np.arange(L, dtype=np.float64) / L
    ring = (
        0.50 * noise
        + 0.34 * np.sin(2.0 * math.pi * t_init)
        + 0.16 * np.sin(4.0 * math.pi * t_init + 0.3)
        + 0.08 * np.sin(6.0 * math.pi * t_init + 0.7)
    )
    ring -= np.mean(ring)

    decay = 0.9965 - 0.0014 * min(1.0, freq / 1800.0)
    b0 = 0.50 + 0.38 * brightness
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
    vib = 1.0 + 0.0020 * np.sin(2.0 * math.pi * 5.2 * t) * np.clip((t - 0.10) / 0.22, 0.0, 1.0)
    body = 0.14 * np.sin(2.0 * math.pi * freq * np.cumsum(vib) / sr) * np.exp(-t * 4.5)
    env = np.minimum(1.0, t / 0.0025) * np.clip((dur - t) / 0.045, 0.0, 1.0)
    sig = (out + body) * env
    return (sig / (np.max(np.abs(sig)) + 1e-9)).astype(np.float32)


def _synth_jade_bell(
    freq: float,
    dur: float = 0.90,
    shimmer: float = 1.0,
    sr: int = WECHAT_AUDIO_SAMPLE_RATE,
) -> np.ndarray:
    """Crystalline celesta / jade wind-chime bell with velvety overtone decay."""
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


def _synth_draw_tick(
    pitch_hz: float = 980.0,
    accent: bool = False,
    sr: int = WECHAT_AUDIO_SAMPLE_RATE,
) -> np.ndarray:
    """Crisp, round tactile jade/woodblock lucky-draw beat click (卡点音效)."""
    dur = 0.082 if accent else 0.062
    n = max(16, int(round(sr * dur)))
    t = np.arange(n, dtype=np.float64) / sr
    f_inst = pitch_hz * (1.0 + 0.32 * np.exp(-t * 220.0))
    phase = 2.0 * math.pi * np.cumsum(f_inst) / sr
    wood = np.sin(phase) * np.exp(-t * (48.0 if accent else 62.0))

    rng = np.random.default_rng(int(pitch_hz * 10))
    click_n = rng.standard_normal(n) * np.exp(-t * 420.0)
    click = np.sin(2.0 * math.pi * (pitch_hz * 2.65) * t) * np.exp(-t * 160.0) * 0.42 + click_n * 0.14
    sparkle = 0.28 * np.sin(2.0 * math.pi * (pitch_hz * 2.0) * t) * np.exp(-t * 28.0) if accent else 0.0

    env = np.minimum(1.0, t / 0.0012) * np.clip((dur - t) / 0.012, 0.0, 1.0)
    sig = (wood * 0.85 + click + sparkle) * env
    return (sig / (np.max(np.abs(sig)) + 1e-9)).astype(np.float32)


def _synth_pop_burst(sr: int = WECHAT_AUDIO_SAMPLE_RATE) -> np.ndarray:
    """Signature 'KADA-POP!' capsule/gift crack-open SFX."""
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


def _synth_bass_pluck(
    freq: float,
    dur: float = 0.48,
    sr: int = WECHAT_AUDIO_SAMPLE_RATE,
) -> np.ndarray:
    """Warm, bouncy low plucked bass note."""
    n = max(16, int(round(sr * dur)))
    t = np.arange(n, dtype=np.float64) / sr
    sig = (
        1.00 * np.sin(2.0 * math.pi * freq * t) * np.exp(-t * 4.5)
        + 0.42 * np.sin(4.0 * math.pi * freq * t) * np.exp(-t * 9.5)
        + 0.14 * np.sin(6.0 * math.pi * freq * t) * np.exp(-t * 16.0)
    )
    env = np.minimum(1.0, t / 0.004) * np.clip((dur - t) / 0.035, 0.0, 1.0)
    sig *= env
    return (sig / (np.max(np.abs(sig)) + 1e-9)).astype(np.float32)


def _synth_soft_drum(low: bool = True, sr: int = WECHAT_AUDIO_SAMPLE_RATE) -> np.ndarray:
    """Light festive frame-drum kick or gentle wood rim tap."""
    dur = 0.16 if low else 0.08
    n = max(16, int(round(sr * dur)))
    t = np.arange(n, dtype=np.float64) / sr
    if low:
        f_t = 66.0 + 78.0 * np.exp(-t * 58.0)
        ph = 2.0 * math.pi * np.cumsum(f_t) / sr
        sig = np.sin(ph) * np.exp(-t * 22.0)
    else:
        rng = np.random.default_rng(77)
        sig = (
            np.sin(2.0 * math.pi * 760.0 * t) * np.exp(-t * 75.0) * 0.55
            + rng.standard_normal(n) * np.exp(-t * 110.0) * 0.25
        )
    env = np.minimum(1.0, t / 0.002) * np.clip((dur - t) / 0.015, 0.0, 1.0)
    sig *= env
    return (sig / (np.max(np.abs(sig)) + 1e-9)).astype(np.float32)


def _synth_bamboo_shaker(sr: int = WECHAT_AUDIO_SAMPLE_RATE, seed: int = 0) -> np.ndarray:
    """Crisp light bamboo shaker for playful off-beat groove."""
    dur = 0.045
    n = max(16, int(round(sr * dur)))
    t = np.arange(n, dtype=np.float64) / sr
    rng = np.random.default_rng(500 + seed)
    raw = rng.standard_normal(n)
    hp = raw - np.roll(raw, 1)
    env = np.sin(math.pi * np.clip(t / dur, 0.0, 1.0)) ** 1.3
    sig = hp * env
    return (sig / (np.max(np.abs(sig)) + 1e-9)).astype(np.float32)


def _synth_airy_whoosh(
    dur: float = 0.55,
    rise: bool = True,
    sr: int = WECHAT_AUDIO_SAMPLE_RATE,
) -> np.ndarray:
    """Silky breeze sweep for intros and transitions."""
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


def _synth_warm_pad(chord: tuple[str, ...], dur: float, sr: int) -> np.ndarray:
    t = np.arange(round(dur * sr)) / sr
    pad = np.zeros((len(t), 2))
    for i, note in enumerate(chord):
        phase = 2.0 * math.pi * NOTE_FREQ[note] * t[:, None]
        detune = np.array([0.998, 1.002]) if i % 2 == 0 else np.array([1.002, 0.998])
        voice = np.sin(phase * detune) + 0.26 * np.sin(phase * 2.0 + i) + 0.11 * np.sin(phase * 3.0)
        pad += voice * (0.80 + 0.20 * np.sin(2.0 * math.pi * 0.63 * t[:, None] + i + np.array([0.0, 1.3])))
    env = np.sin(0.5 * math.pi * np.clip(np.minimum(t / 0.22, (dur - t) / 0.42), 0.0, 1.0)) ** 2
    return pad * (env[:, None] / len(chord))


def _synth_musicbox(freq: float, sr: int) -> np.ndarray:
    t = np.arange(round(0.85 * sr)) / sr
    phase = 2.0 * math.pi * freq * t
    sig = (
        0.72 * np.sin(phase) * np.exp(-4.0 * t)
        + 0.31 * np.sin(2.01 * phase) * np.exp(-8.0 * t)
        + 0.17 * np.sin(4.16 * phase) * np.exp(-16.0 * t)
        + 0.08 * np.sin(6.83 * phase) * np.exp(-34.0 * t)
    )
    return sig * np.minimum(1.0, t / 0.003) * np.clip((0.85 - t) / 0.07, 0.0, 1.0)


def _synth_tanggu(sr: int) -> np.ndarray:
    t = np.arange(round(0.48 * sr)) / sr
    phase = 2.0 * math.pi * (61.0 * t + 0.9 * (1.0 - np.exp(-72.0 * t)))
    head = np.sin(phase) * np.exp(-9.0 * t) + 0.34 * np.sin(1.56 * phase) * np.exp(-21.0 * t)
    strike = np.sin(2.0 * math.pi * 430.0 * t) * np.exp(-65.0 * t)
    return (head + 0.27 * strike) * np.minimum(1.0, t / 0.003) * np.clip((0.48 - t) / 0.05, 0.0, 1.0)


def _synth_warm_gong(sr: int) -> np.ndarray:
    t = np.arange(round(0.95 * sr)) / sr
    partials = ((145, 0.42, 2.8), (228, 0.27, 3.3), (376, 0.18, 5.7), (825, 0.12, 8.8), (1625, 0.06, 11.0))
    sig = sum(gain * np.sin(2.0 * math.pi * freq * t) * np.exp(-decay * t) for freq, gain, decay in partials)
    return sig * np.minimum(1.0, t / 0.032) * np.clip((0.95 - t) / 0.09, 0.0, 1.0)


def _synth_sub_bass(freq: float, dur: float, sr: int) -> np.ndarray:
    t = np.arange(max(1, round(dur * sr))) / sr
    phase = 2.0 * math.pi * freq * t
    pulse = 0.80 * np.sin(phase) + 0.20 * np.sin(2.0 * phase) * np.exp(-t * 9.0)
    return pulse * np.clip(np.minimum(t / 0.008, (dur - t) / 0.08), 0.0, 1.0) * np.exp(-t * 1.8)


def _synth_soft_pluck(freq: float, sr: int) -> np.ndarray:
    t = np.arange(round(0.55 * sr)) / sr
    phase = 2.0 * math.pi * freq * t
    sig = 0.72 * np.sin(phase + 0.50 * np.exp(-t * 17.0) * np.sin(2.0 * phase))
    sig += 0.16 * np.sin(2.004 * phase)
    return sig * np.exp(-t * 6.5) * np.clip(np.minimum(t / 0.009, (0.55 - t) / 0.10), 0.0, 1.0)


def _apply_stereo_reverb(
    stereo: np.ndarray,
    sr: int = WECHAT_AUDIO_SAMPLE_RATE,
    wet_mix: float = 0.22,
) -> np.ndarray:
    """Asymmetric early reflections and a quieter, low-pass-filtered room tail."""
    taps = (
        (0.019, 0.22, 0.09), (0.029, 0.12, 0.23), (0.043, 0.18, 0.12),
        (0.059, 0.09, 0.15), (0.077, 0.12, 0.07),
        (0.093, 0.06, 0.11), (0.111, 0.09, 0.05), (0.131, 0.04, 0.08),
        (0.157, 0.06, 0.04), (0.179, 0.035, 0.055), (0.203, 0.05, 0.03),
        (0.233, 0.024, 0.04), (0.269, 0.032, 0.020), (0.307, 0.015, 0.026),
        (0.349, 0.020, 0.012), (0.401, 0.008, 0.014),
    )
    n = stereo.shape[0]
    wet = np.zeros_like(stereo)
    damped = stereo.copy()
    delay = max(1, round(0.00012 * sr))
    damped[delay:] += stereo[:-delay] * 0.7
    damped[2 * delay:] += stereo[:-2 * delay] * 0.35
    damped /= 2.05
    for delay_s, gl, gr in taps:
        d = int(round(delay_s * sr))
        if 0 < d < n:
            source = stereo if delay_s < 0.09 else damped
            wet[d:, 0] += source[:-d, 0] * gl + source[:-d, 1] * (gr * 0.35)
            wet[d:, 1] += source[:-d, 1] * gr + source[:-d, 0] * (gl * 0.35)
    return stereo * (1.0 - wet_mix * 0.35) + wet * wet_mix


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
    cues: Optional[list[tuple[float, str]]] = None,
    auto_cues: bool = False,
    input_video: Optional[Path | str] = None,
    fade_in_sec: float = 0.03,
    fade_out_sec: float = 0.25,
) -> dict:
    """Synthesize an original 1–15 second stereo WAV with beat ticks and optional cues."""
    if style not in AUDIO_STYLE_CHOICES:
        raise ValueError(f"未知配乐风格: {style}，可选: {', '.join(AUDIO_STYLE_CHOICES)}")
    if not (1.0 <= duration_sec <= 15.0):
        raise ValueError(f"封面故事音频时长需在 1.0~15.0 秒之间（当前: {duration_sec}s）。")
    if any(not math.isfinite(fade) or fade < 0 for fade in (fade_in_sec, fade_out_sec)):
        raise ValueError("淡入淡出时间必须是有限的非负秒数。")
    for time_sec, effect in cues or ():
        _validate_cue(time_sec, effect)
    detected = detect_video_cues(input_video, max_cues=6) if auto_cues and input_video is not None else []
    timeline = sorted({(t, effect) for t, effect in [*(cues or ()), *detected] if t < duration_sec})

    sr = int(sample_rate)
    if sr <= 0:
        raise ValueError("采样率必须大于 0 Hz。")
    n_samples = int(round(sr * duration_sec))
    music_bus = np.zeros((n_samples, 2), dtype=np.float64)
    sfx_bus = np.zeros((n_samples, 2), dtype=np.float64)

    default_bpms = {
        "guofeng_lucky": 112.0, "festive_pop": 122.0, "cinematic_chime": 96.0,
        "sweet_musicbox": 96.0, "guochao_drum": 116.0, "cyber_groove": 120.0,
    }
    if beats_every_frames and beats_every_frames > 0:
        step_sec = beats_every_frames / float(max(1, fps))
        eff_bpm = 30.0 / step_sec  # 8th-note grid
    elif bpm and bpm > 0:
        eff_bpm = float(bpm)
        if not math.isfinite(eff_bpm):
            raise ValueError("BPM 必须为有限数值。")
        step_sec = 30.0 / eff_bpm
    else:
        eff_bpm = default_bpms[style]
        step_sec = 30.0 / eff_bpm

    # Reuse voices for repeated notes within a soundtrack.
    guzheng_cache: dict[tuple[float, float, float, int], np.ndarray] = {}
    bell_cache: dict[tuple[float, float, float], np.ndarray] = {}
    bass_cache: dict[tuple[float, float], np.ndarray] = {}

    def get_guzheng(note: str, dur: float = 0.85, bright: float = 0.58, seed: int = 0) -> np.ndarray:
        freq = NOTE_FREQ[note]
        key = (round(freq, 2), round(dur, 2), round(bright, 2), seed % 4)
        if key not in guzheng_cache:
            guzheng_cache[key] = _synth_guzheng(freq, dur=dur, brightness=bright, sr=sr, seed=seed)
        return guzheng_cache[key]

    def get_bell(note: str, dur: float = 0.85, shimmer: float = 1.0) -> np.ndarray:
        freq = NOTE_FREQ[note]
        key = (round(freq, 2), round(dur, 2), round(shimmer, 2))
        if key not in bell_cache:
            bell_cache[key] = _synth_jade_bell(freq, dur=dur, shimmer=shimmer, sr=sr)
        return bell_cache[key]

    def get_bass(note: str, dur: float = 0.45) -> np.ndarray:
        freq = NOTE_FREQ[note]
        key = (round(freq, 2), round(dur, 2))
        if key not in bass_cache:
            bass_cache[key] = _synth_bass_pluck(freq, dur=dur, sr=sr)
        return bass_cache[key]

    @cache
    def get_lead(note: str) -> np.ndarray:
        instrument = _synth_musicbox if style == "sweet_musicbox" else _synth_soft_pluck
        return instrument(NOTE_FREQ[note], sr)

    @cache
    def get_sub(note: str) -> np.ndarray:
        return _synth_sub_bass(NOTE_FREQ[note], min(0.40, 1.45 * step_sec), sr)

    @cache
    def get_pad(chord: tuple[str, ...]) -> np.ndarray:
        return _synth_warm_pad(chord, min(duration_sec, 4 * step_sec + 0.48), sr)

    gliss, pad_chords = {
        "sweet_musicbox": (
            ("F4", "G4", "A4", "C5", "D5", "F5", "A5", "C6"),
            (("F3", "A3", "C4"), ("D3", "F3", "A3"), ("Bb2", "D3", "F3"), ("C3", "E3", "G3")),
        ),
        "guochao_drum": (
            ("A3", "C4", "D4", "E4", "G4", "A4", "C5", "E5"),
            (("A2", "C3", "E3"), ("G2", "D3", "G3"), ("D3", "A3", "C4"), ("E3", "G3", "A3")),
        ),
        "cyber_groove": (
            ("C4", "Eb4", "G4", "Bb4", "C5", "Eb5", "G5", "Bb5"),
            (("C3", "Eb3", "G3"), ("Ab2", "C3", "Eb3"), ("Eb3", "G3", "Bb3"), ("Bb2", "D3", "F3")),
        ),
    }.get(style, (
        ("D4", "E4", "F#4", "A4", "B4", "D5", "F#5", "A5"),
        (("D3", "F#3", "A3"), ("B2", "D3", "F#3"), ("G2", "D3", "A3"), ("A2", "E3", "B3")),
    ))
    legacy_style = style in ("guofeng_lucky", "festive_pop", "cinematic_chime")
    keyboard_lead = style in ("sweet_musicbox", "cyber_groove")
    root, third, fifth = pad_chords[0]
    chord = tuple(note[:-1] + str(int(note[-1]) + 1) for note in (root, third, fifth))

    # 1. Optional Intro + Crack-Open Pop SFX
    has_pop = pop_at is not None and 0.05 < float(pop_at) < (duration_sec - 0.55)
    if has_pop:
        t_pop = float(pop_at)
        _add_stereo(music_bus, _synth_airy_whoosh(min(0.65, t_pop * 0.6), rise=True, sr=sr), 0.0, sr, gain=0.18, pan=0.0)
        intro_notes = (*chord, gliss[5]) if not legacy_style else ("D4", "F#4", "A4", "D5")
        for idx, nt in enumerate(intro_notes):
            t_n = max(0.0, t_pop - 0.42) + idx * 0.08
            if t_n < t_pop:
                _add_stereo(music_bus, get_bell(nt, dur=0.55, shimmer=1.0), t_n, sr, gain=0.16, pan=-0.3 + 0.2 * idx)

        _add_stereo(sfx_bus, _synth_pop_burst(sr=sr), t_pop, sr, gain=0.72, pan=0.0)
        for idx, nt in enumerate(gliss):
            t_g = t_pop + 0.02 + idx * 0.032
            pan = -0.55 + 1.1 * (idx / (len(gliss) - 1))
            lead = get_lead(nt) if keyboard_lead else get_guzheng(nt, dur=0.80, bright=0.68, seed=idx)
            _add_stereo(music_bus, lead, t_g, sr, gain=0.22, pan=pan)
            if idx % 2 == 0:
                _add_stereo(music_bus, get_bell(nt, dur=0.75, shimmer=1.2), t_g + 0.01, sr, gain=0.14, pan=-pan * 0.6)

    # 2. Main Beat-Synced Groove Window
    t_b0 = float(beat_start) if beat_start is not None else ((float(pop_at) + 0.65) if has_pop else 0.04)
    t_b0 = max(0.0, min(t_b0, duration_sec - step_sec * 2.0))
    t_b1 = float(beat_end) if beat_end is not None else max(t_b0 + step_sec, duration_sec - 0.72)
    t_b1 = min(duration_sec - 0.18, max(t_b0 + step_sec, t_b1))

    if style == "guofeng_lucky":
        melody = [
            "D5", "F#5", "A5", "F#5", "B5", "A5", "F#5", "E5",
            "D5", "E5", "F#5", "A5", "B5", "D6", "A5", None,
            "D6", "B5", "A5", "F#5", "E5", "F#5", "A5", "F#5",
            "B5", "A5", "F#5", "E5", "D5", "E5", "D5", None,
        ]
        bass_prog = ["D3", "A2", "B2", "F#2", "G2", "D2", "A2", "D3"]
        tick_pitch = 960.0
    elif style == "festive_pop":
        melody = [
            "D5", "A5", "F#5", "A5", "D6", "B5", "A5", "F#5",
            "E5", "F#5", "A5", "B5", "D6", "E6", "D6", None,
            "B5", "D6", "A5", "F#5", "E5", "A5", "F#5", "D5",
            "E5", "F#5", "A5", "B5", "A5", "F#5", "D5", None,
        ]
        bass_prog = ["D3", "D3", "B2", "G2", "A2", "A2", "E3", "D3"]
        tick_pitch = 1120.0
    elif style == "cinematic_chime":
        melody = [
            "D5", None, "A5", "F#5", "E5", None, "A5", None,
            "B5", None, "D6", "A5", "F#5", None, "E5", None,
            "D5", None, "F#5", "A5", "B5", None, "D6", None,
            "A5", "F#5", "E5", None, "D5", None, "A4", None,
        ]
        bass_prog = ["D3", "A2", "B2", "G2", "D3", "A2", "E2", "D3"]
        tick_pitch = 820.0
    elif style == "sweet_musicbox":
        melody = [
            "F5", None, "A5", "C6", "D6", "A5", None, "F5",
            "Bb5", "F5", "D5", "F5", "E5", "G5", "C6", None,
            "A5", "C6", "F6", None, "D6", "C6", "A5", None,
            "Bb5", "D6", "F6", "D6", "G5", "E5", "F5", None,
        ]
        bass_prog = ["F2", "C3", "D3", "A2", "Bb2", "F3", "C3", "G2"]
        tick_pitch = 1380.0
    elif style == "guochao_drum":
        melody = [
            "A4", None, "C5", "E5", "G5", None, "E5", "D5",
            "D5", "E5", None, "A5", "E5", "G5", "A4", None,
            "A4", "C5", "A4", "E5", "G5", "A5", None, "G5",
            "D5", None, "E5", "D5", "E5", "G5", "A5", None,
        ]
        bass_prog = ["A2", "E2", "G2", "D2", "D2", "A2", "E2", "G2"]
        tick_pitch = 760.0
    else:  # cyber_groove
        melody = [
            "C5", "G5", "Eb5", "Bb5", "Ab4", "Eb5", "C5", "G5",
            "Eb5", "Bb5", "G5", "D6", "Bb4", "F5", "D5", "Ab5",
            "C5", "Eb5", "G5", "C6", "Ab4", "C5", "Eb5", "Bb5",
            "Eb5", "G5", "Bb5", "G5", "Bb4", "D5", "F5", "Bb5",
        ]
        bass_prog = ["C2", "G1", "Ab1", "Eb2", "Eb2", "Bb1", "Bb1", "F2"]
        tick_pitch = 1520.0

    drum_low = _synth_soft_drum(low=True, sr=sr)
    drum_high = _synth_soft_drum(low=False, sr=sr)
    tick_acc = _synth_draw_tick(tick_pitch * 1.18, accent=True, sr=sr)
    tick_reg = _synth_draw_tick(tick_pitch, accent=False, sr=sr)
    tanggu = _synth_tanggu(sr) if style == "guochao_drum" else None
    tick_level = {"sweet_musicbox": 0.36, "guochao_drum": 0.82, "cyber_groove": 0.43}.get(style, 1.0)
    pad_level = {"sweet_musicbox": 0.25, "guochao_drum": 0.12, "cyber_groove": 0.24}.get(style, 0.11)

    beat_count = 0
    b = 0
    while True:
        t_b = t_b0 + b * step_sec
        if t_b >= t_b1 - 1e-4:
            break
        is_acc = (b % 4 == 0)
        pan_tick = 0.0 if is_acc else (-0.16 if b % 2 == 1 else 0.16)
        _add_stereo(sfx_bus, tick_acc if is_acc else tick_reg, t_b, sr, gain=tick_level * (0.40 if is_acc else 0.30), pan=pan_tick)
        if is_acc:
            _add_stereo(music_bus, get_pad(pad_chords[(b // 4) % len(pad_chords)]), t_b, sr, gain=pad_level)
        if tanggu is not None and b % 8 in (0, 3, 4, 6, 7):
            _add_stereo(music_bus, tanggu, t_b, sr, gain=0.53 if is_acc else 0.25, pan=pan_tick)
        if style == "cyber_groove" and b % 8 == 6:
            _add_stereo(music_bus, _synth_airy_whoosh(2 * step_sec, sr=sr), t_b, sr, gain=0.13, pan=0.28)

        nt = melody[b % len(melody)]
        if nt is not None:
            pan_m = -0.22 + 0.44 * ((b % 4) / 3.0)
            if keyboard_lead:
                _add_stereo(music_bus, get_lead(nt), t_b, sr, gain=0.39 if is_acc else 0.31, pan=pan_m)
                if style == "sweet_musicbox" and b % 4 == 2:
                    hi = nt if nt.endswith("6") else nt[:-1] + "6"
                    _add_stereo(music_bus, get_bell(hi, dur=0.55, shimmer=1.3), t_b + 0.012, sr, gain=0.17, pan=-pan_m)
            elif style == "cinematic_chime":
                _add_stereo(music_bus, get_bell(nt, dur=0.95, shimmer=1.15), t_b, sr, gain=0.34, pan=pan_m)
                _add_stereo(music_bus, get_guzheng(nt, dur=0.80, bright=0.45, seed=b), t_b, sr, gain=0.16, pan=-pan_m)
            else:
                _add_stereo(music_bus, get_guzheng(nt, dur=0.72, bright=0.60, seed=b), t_b, sr, gain=0.32 if is_acc else 0.25, pan=pan_m)
                if is_acc or (b % 4 == 2):
                    hi = nt if nt.endswith("6") else nt[:-1] + str(min(6, int(nt[-1]) + 1))
                    if hi in NOTE_FREQ:
                        _add_stereo(music_bus, get_bell(hi, dur=0.60, shimmer=1.05), t_b + 0.008, sr, gain=0.14, pan=-pan_m * 0.7)

        if b % 2 == 0:
            q = b // 2
            bass_nt = bass_prog[q % len(bass_prog)]
            bass = get_sub(bass_nt) if style == "cyber_groove" else get_bass(bass_nt, dur=0.44)
            _add_stereo(music_bus, bass, t_b, sr, gain=0.34 if is_acc else 0.24, pan=0.0)
            if style in ("guofeng_lucky", "festive_pop", "cyber_groove"):
                _add_stereo(music_bus, drum_low if is_acc else drum_high, t_b, sr, gain=0.26 if is_acc else 0.14, pan=0.0)
        elif style in ("guofeng_lucky", "festive_pop", "cyber_groove"):
            _add_stereo(sfx_bus, _synth_bamboo_shaker(sr=sr, seed=b), t_b, sr, gain=0.09, pan=0.28 if (b % 4 == 1) else -0.28)

        beat_count += 1
        b += 1

    # 3. Celebratory Finale Cadence + Loop-Safe Tail Fade
    t_fin = min(duration_sec - 0.28, t_b1)
    _add_stereo(sfx_bus, tick_acc, t_fin, sr, gain=0.44 * tick_level, pan=0.0)
    if tanggu is not None:
        _add_stereo(music_bus, tanggu, t_fin, sr, gain=0.48)
        _add_stereo(music_bus, _synth_warm_gong(sr), t_fin + 0.025, sr, gain=0.48)
    elif style != "sweet_musicbox":
        _add_stereo(music_bus, drum_low, t_fin, sr, gain=0.34, pan=0.0)
    bass_root = "D2" if legacy_style else bass_prog[0]
    bass = get_sub(bass_root) if style == "cyber_groove" else get_bass(bass_root, dur=0.65)
    _add_stereo(music_bus, bass, t_fin, sr, gain=0.42, pan=0.0)
    fin_notes = ("D4", "A4", "D5", "F#5", "A5", "D6") if legacy_style else (*chord, *gliss[5:])
    for idx, nt in enumerate(fin_notes):
        t_n = t_fin + idx * 0.026
        pan = -0.4 + 0.8 * (idx / (len(fin_notes) - 1))
        lead = get_lead(nt) if keyboard_lead else get_guzheng(nt, dur=0.72, bright=0.66, seed=700 + idx)
        _add_stereo(music_bus, lead, t_n, sr, gain=0.25, pan=pan)
        _add_stereo(music_bus, get_bell(nt, dur=0.75, shimmer=1.2), t_n + 0.01, sr, gain=0.16, pan=-pan * 0.8)

    @cache
    def cue_sample(effect: str) -> np.ndarray:
        if effect == "pop":
            return _synth_pop_burst(sr=sr)
        return _synth_airy_whoosh(dur=0.35, rise=False, sr=sr)

    for t_cue, effect in timeline:
        if effect in ("pop", "whoosh"):
            if effect == "pop" and has_pop and round(t_cue * sr) == round(float(pop_at) * sr):
                continue
            _add_stereo(sfx_bus, cue_sample(effect), t_cue, sr, gain=0.85 if effect == "pop" else 0.78)
        elif effect == "chime":
            for i, nt in enumerate((*chord, gliss[-1])):
                _add_stereo(sfx_bus, get_bell(nt, dur=0.75), t_cue + i * 0.018, sr, gain=0.36, pan=-0.45 + i * 0.30)
        else:  # sparkle
            for i, nt in enumerate((gliss[5], gliss[6], gliss[7], gliss[6], gliss[7])):
                high = nt[:-1] + str(int(nt[-1]) + 1)
                _add_stereo(sfx_bus, get_bell(high, dur=0.24, shimmer=1.4), t_cue + i * 0.028, sr, gain=0.38 - i * 0.04, pan=(-1)**i * 0.48)

    # Mix + stereo reverb + mobile loudness mastering (-14 dBFS RMS, -0.9 dBFS peak)
    music_wet = _apply_stereo_reverb(music_bus, sr=sr, wet_mix=0.24)
    sfx_wet = _apply_stereo_reverb(sfx_bus, sr=sr, wet_mix=0.08)
    master = music_wet + sfx_wet
    master -= np.mean(master, axis=0, keepdims=True)

    peak_raw = float(np.max(np.abs(master))) + 1e-9
    rms_raw = float(np.sqrt(np.mean(master**2))) + 1e-9
    gain = min(0.20 / rms_raw, 1.30 / peak_raw)
    driven = master * gain
    limited = np.where(
        np.abs(driven) <= 0.75,
        driven,
        np.sign(driven) * (0.75 + 0.15 * np.tanh((np.abs(driven) - 0.75) / 0.25)),
    )

    fi_n = min(n_samples // 4, int(round(fade_in_sec * sr)))
    fo_n = min(n_samples // 3, int(round(fade_out_sec * sr)))
    if fi_n > 1:
        limited[:fi_n] *= np.linspace(0.0, 1.0, fi_n)[:, None]
    if fo_n > 1:
        limited[-fo_n:] *= (np.linspace(1.0, 0.0, fo_n) ** 1.5)[:, None]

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
        "style": style,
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


def _probe_video_info(video_path: Path, *, total_bitrate: bool = False) -> tuple[Optional[float], Optional[float]]:
    """Probe the video stream by default, or the whole container when checking a mux."""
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
    """
    Losslessly copy video stream and mux a WeChat-compatible 44.1kHz stereo AAC-LC audio track,
    automatically budgeting audio bitrate so total story MP4 stays <= 1600 kbps.
    """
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
    max_total = int(STORY_VIDEO_SPEC["max_bitrate_kbps"])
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
                    f"混流总码率为 {total_kbps:.1f} kbps，超过 {max_total} kbps 上限。"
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
    style: AudioStyle = "guofeng_lucky",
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
    cues: Optional[list[tuple[float, str]]] = None,
    auto_cues: bool = False,
    normalize_loudness: bool = True,
    fade_in_sec: float = 0.03,
    fade_out_sec: float = 0.25,
) -> dict:
    """
    One-step orchestrator for `hb.py story-audio`:
    - If `input_video` is a video file: probes duration, synthesizes matched soundtrack, and muxes into `output_path`.
    - If `input_video` is None / 'none': exports standalone copyright-free `.wav` or `.m4a` audio.
    """
    is_standalone = input_video is None or str(input_video).strip().lower() in ("", "none", "standalone")
    out_p = Path(output_path)
    synth_options = {
        "style": style, "bpm": bpm, "fps": fps, "beats_every_frames": beats_every_frames,
        "beat_start": beat_start, "beat_end": beat_end, "pop_at": pop_at,
        "cues": cues, "auto_cues": auto_cues, "fade_in_sec": fade_in_sec, "fade_out_sec": fade_out_sec,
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
        "synthesis": synth_info, "mux": mux_info, **mux_info,
        "style": style, "cues_applied": synth_info["cues_applied"],
        "auto_cues_detected": synth_info["auto_cues_detected"],
    }
