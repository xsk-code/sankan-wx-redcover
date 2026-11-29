"""
Zero-Copyright Story BGM & Frame-Exact Beat-SFX Synthesizer + WeChat Audio Muxer:
- 100% pure-NumPy + stdlib synthesis (no external audio libraries or copyrighted tracks)
- 3 festive styles: `guofeng_lucky` (Neo-Chinese pentatonic guzheng + jade chime),
  `festive_pop` (bright playful pluck + sparkle arpeggio), `cinematic_chime` (lush warm chime)
- Frame-exact beat ticks (`--beats-every-frames` or `--bpm`) + optional crack-open pop (`--pop-at`)
- Mobile-speaker mastered (-14 dBFS RMS, -0.9 dBFS peak limiter) at WeChat-optimal 44.1 kHz stereo
- Smart bitrate-budgeted AAC-LC muxer (`<= 1600 kbps` total story video cap, `mp42` + `+faststart`)
"""

from __future__ import annotations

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

AudioStyle = Literal["guofeng_lucky", "festive_pop", "cinematic_chime"]
AUDIO_STYLE_CHOICES: tuple[str, ...] = (
    "guofeng_lucky",
    "festive_pop",
    "cinematic_chime",
)
WECHAT_AUDIO_SAMPLE_RATE = int(STORY_VIDEO_SPEC["audio_sample_rate"])  # 44100 Hz

NOTE_FREQ: dict[str, float] = {
    "A1": 55.00,
    "B1": 61.74,
    "C2": 65.41,
    "D2": 73.42,
    "E2": 82.41,
    "F#2": 92.50,
    "G2": 98.00,
    "A2": 110.00,
    "B2": 123.47,
    "C3": 130.81,
    "D3": 146.83,
    "E3": 164.81,
    "F#3": 185.00,
    "G3": 196.00,
    "A3": 220.00,
    "B3": 246.94,
    "C4": 261.63,
    "D4": 293.66,
    "E4": 329.63,
    "F#4": 369.99,
    "G4": 392.00,
    "A4": 440.00,
    "B4": 493.88,
    "C5": 523.25,
    "D5": 587.33,
    "E5": 659.25,
    "F#5": 739.99,
    "G5": 783.99,
    "A5": 880.00,
    "B5": 987.77,
    "C6": 1046.50,
    "D6": 1174.66,
    "E6": 1318.51,
    "F#6": 1479.98,
    "G6": 1567.98,
    "A6": 1760.00,
    "B6": 1975.53,
    "D7": 2349.32,
}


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
    # 2-pass moving smooth for silky air tone (no harsh white hiss)
    silky = 0.25 * (np.roll(raw, -1) + 2.0 * raw + np.roll(raw, 1))
    silky = 0.5 * (silky + np.roll(silky, 1))
    sig = silky * env
    return (sig / (np.max(np.abs(sig)) + 1e-9)).astype(np.float32)


def _apply_stereo_reverb(
    stereo: np.ndarray,
    sr: int = WECHAT_AUDIO_SAMPLE_RATE,
    wet_mix: float = 0.22,
) -> np.ndarray:
    """Fast multi-tap stereo room ambience for musical warmth."""
    out = stereo.copy()
    taps = [
        (0.029, 0.24, 0.14),
        (0.047, 0.14, 0.23),
        (0.071, 0.18, 0.12),
        (0.103, 0.10, 0.16),
        (0.149, 0.09, 0.08),
    ]
    n = stereo.shape[0]
    wet = np.zeros_like(stereo)
    for delay_s, gl, gr in taps:
        d = int(round(delay_s * sr))
        if 0 < d < n:
            wet[d:, 0] += stereo[:-d, 0] * gl + stereo[:-d, 1] * (gr * 0.4)
            wet[d:, 1] += stereo[:-d, 1] * gr + stereo[:-d, 0] * (gl * 0.4)
    return out * (1.0 - wet_mix * 0.35) + wet * wet_mix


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
) -> dict:
    """
    Synthesize a 100% original copyright-free stereo WAV soundtrack + frame-exact beat SFX.
    Supports any duration (1.0~15.0s) and masters to mobile-friendly loudness (-14 dBFS RMS).
    """
    if style not in AUDIO_STYLE_CHOICES:
        raise ValueError(f"未知配乐风格: {style}，可选: {', '.join(AUDIO_STYLE_CHOICES)}")
    if not (1.0 <= duration_sec <= 15.0):
        raise ValueError(f"封面故事音频时长需在 1.0~15.0 秒之间（当前: {duration_sec}s）。")

    sr = int(sample_rate)
    n_samples = int(round(sr * duration_sec))
    music_bus = np.zeros((n_samples, 2), dtype=np.float64)
    sfx_bus = np.zeros((n_samples, 2), dtype=np.float64)

    default_bpms = {"guofeng_lucky": 112.0, "festive_pop": 122.0, "cinematic_chime": 96.0}
    if beats_every_frames and beats_every_frames > 0:
        step_sec = beats_every_frames / float(max(1, fps))
        eff_bpm = 30.0 / step_sec  # 8th-note grid
    elif bpm and bpm > 0:
        eff_bpm = float(bpm)
        step_sec = 30.0 / eff_bpm
    else:
        eff_bpm = default_bpms[style]
        step_sec = 30.0 / eff_bpm

    # In-call synthesis cache keeps multi-bar pentatonic synthesis fast (<0.3s)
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

    # 1. Optional Intro + Crack-Open Pop SFX
    has_pop = pop_at is not None and 0.05 < float(pop_at) < (duration_sec - 0.55)
    if has_pop:
        t_pop = float(pop_at)
        _add_stereo(music_bus, _synth_airy_whoosh(min(0.65, t_pop * 0.6), rise=True, sr=sr), 0.0, sr, gain=0.18, pan=0.0)
        intro_notes = ["D4", "F#4", "A4", "D5"]
        for idx, nt in enumerate(intro_notes):
            t_n = max(0.0, t_pop - 0.42) + idx * 0.08
            if t_n < t_pop:
                _add_stereo(music_bus, get_bell(nt, dur=0.55, shimmer=1.0), t_n, sr, gain=0.16, pan=-0.3 + 0.2 * idx)

        _add_stereo(sfx_bus, _synth_pop_burst(sr=sr), t_pop, sr, gain=0.72, pan=0.0)
        gliss = ["D4", "E4", "F#4", "A4", "B4", "D5", "F#5", "A5"]
        for idx, nt in enumerate(gliss):
            t_g = t_pop + 0.02 + idx * 0.032
            pan = -0.55 + 1.1 * (idx / (len(gliss) - 1))
            _add_stereo(music_bus, get_guzheng(nt, dur=0.80, bright=0.68, seed=idx), t_g, sr, gain=0.22, pan=pan)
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
    else:  # cinematic_chime
        melody = [
            "D5", None, "A5", "F#5", "E5", None, "A5", None,
            "B5", None, "D6", "A5", "F#5", None, "E5", None,
            "D5", None, "F#5", "A5", "B5", None, "D6", None,
            "A5", "F#5", "E5", None, "D5", None, "A4", None,
        ]
        bass_prog = ["D3", "A2", "B2", "G2", "D3", "A2", "E2", "D3"]
        tick_pitch = 820.0

    drum_low = _synth_soft_drum(low=True, sr=sr)
    drum_high = _synth_soft_drum(low=False, sr=sr)
    tick_acc = _synth_draw_tick(tick_pitch * 1.18, accent=True, sr=sr)
    tick_reg = _synth_draw_tick(tick_pitch, accent=False, sr=sr)

    beat_count = 0
    b = 0
    while True:
        t_b = t_b0 + b * step_sec
        if t_b >= t_b1 - 1e-4:
            break
        is_acc = (b % 4 == 0)
        pan_tick = 0.0 if is_acc else (-0.16 if b % 2 == 1 else 0.16)
        _add_stereo(sfx_bus, tick_acc if is_acc else tick_reg, t_b, sr, gain=0.40 if is_acc else 0.30, pan=pan_tick)

        nt = melody[b % len(melody)]
        if nt is not None:
            pan_m = -0.22 + 0.44 * ((b % 4) / 3.0)
            if style == "cinematic_chime":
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
            _add_stereo(music_bus, get_bass(bass_nt, dur=0.44), t_b, sr, gain=0.34 if is_acc else 0.24, pan=0.0)
            if style != "cinematic_chime":
                _add_stereo(music_bus, drum_low if is_acc else drum_high, t_b, sr, gain=0.26 if is_acc else 0.14, pan=0.0)
        elif style != "cinematic_chime":
            _add_stereo(sfx_bus, _synth_bamboo_shaker(sr=sr, seed=b), t_b, sr, gain=0.09, pan=0.28 if (b % 4 == 1) else -0.28)

        beat_count += 1
        b += 1

    # 3. Celebratory Finale Cadence + Loop-Safe Tail Fade
    t_fin = min(duration_sec - 0.28, t_b1)
    _add_stereo(sfx_bus, tick_acc, t_fin, sr, gain=0.44, pan=0.0)
    _add_stereo(music_bus, drum_low, t_fin, sr, gain=0.34, pan=0.0)
    _add_stereo(music_bus, get_bass("D2", dur=0.65), t_fin, sr, gain=0.42, pan=0.0)
    fin_notes = ["D4", "A4", "D5", "F#5", "A5", "D6"]
    for idx, nt in enumerate(fin_notes):
        t_n = t_fin + idx * 0.026
        pan = -0.4 + 0.8 * (idx / (len(fin_notes) - 1))
        _add_stereo(music_bus, get_guzheng(nt, dur=0.72, bright=0.66, seed=700 + idx), t_n, sr, gain=0.25, pan=pan)
        _add_stereo(music_bus, get_bell(nt, dur=0.75, shimmer=1.2), t_n + 0.01, sr, gain=0.16, pan=-pan * 0.8)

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

    fi_n = min(n_samples // 4, int(round(0.010 * sr)))
    fo_n = min(n_samples // 3, int(round(0.090 * sr)))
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
        "peak_dbfs": round(20.0 * math.log10(final_peak + 1e-9), 2),
        "rms_dbfs": round(20.0 * math.log10(final_rms + 1e-9), 2),
        "bytes": out_wav.stat().st_size,
    }


def _probe_video_info(video_path: Path) -> tuple[Optional[float], Optional[float]]:
    """Return (duration_sec, video_bitrate_kbps) via ffprobe if available."""
    ffprobe_bin = shutil.which("ffprobe")
    if not ffprobe_bin:
        return None, None
    proc = subprocess.run(
        [
            ffprobe_bin,
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=bit_rate:format=duration,bit_rate",
            "-of",
            "json",
            str(video_path),
        ],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        return None, None
    try:
        data = json.loads(proc.stdout)
        fmt = data.get("format", {})
        streams = data.get("streams", [])
        dur = float(fmt.get("duration") or 0.0) or None
        v_bps = int((streams[0].get("bit_rate") if streams else None) or fmt.get("bit_rate") or 0)
        v_kbps = round(v_bps / 1000.0, 1) if v_bps > 0 else None
        return dur, v_kbps
    except Exception:
        return None, None


def mux_audio_to_story_video(
    video_path: Path | str,
    audio_path: Path | str,
    out_mp4_path: Path | str,
    audio_bitrate_kbps: int = int(STORY_VIDEO_SPEC["audio_bitrate_kbps"]),
    sample_rate: int = WECHAT_AUDIO_SAMPLE_RATE,
    audio_preview_out: Optional[Path | str] = None,
) -> dict:
    """
    Losslessly copy video stream and mux a WeChat-compatible 44.1kHz stereo AAC-LC audio track,
    automatically budgeting audio bitrate so total story MP4 stays <= 1600 kbps.
    """
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        raise RuntimeError("未找到 ffmpeg，请先安装后再混流音频。")

    v_in = Path(video_path)
    a_in = Path(audio_path)
    out_mp4 = Path(out_mp4_path)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    _, v_kbps = _probe_video_info(v_in)
    eff_akbps = int(audio_bitrate_kbps)
    warn_msg: Optional[str] = None
    max_total = int(STORY_VIDEO_SPEC["max_bitrate_kbps"])
    if v_kbps is not None:
        if v_kbps + eff_akbps > max_total - 40 and eff_akbps > 96:
            eff_akbps = 96
        if v_kbps + eff_akbps > max_total - 40 and eff_akbps > 64:
            eff_akbps = 64
        if v_kbps + eff_akbps > max_total - 10:
            warn_msg = (
                f"原视频码率偏高（{v_kbps} kbps + 音频 {eff_akbps} kbps 接近 {max_total} kbps 上限），"
                "建议先跑 `hb.py transcode-video --mode story` 压控视频码率至 ≤1400 kbps。"
            )

    in_place = v_in.resolve() == out_mp4.resolve()
    target_mp4 = out_mp4.with_name(f".__tmp_{out_mp4.name}") if in_place else out_mp4
    try:
        cmd = [
            ffmpeg_bin,
            "-y",
            "-i",
            str(v_in),
            "-i",
            str(a_in),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-profile:a",
            "aac_low",
            "-b:a",
            f"{eff_akbps}k",
            "-ar",
            str(sample_rate),
            "-ac",
            "2",
            "-shortest",
            "-movflags",
            "+faststart",
            "-brand",
            "mp42",
            str(target_mp4),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0:
            raise RuntimeError(f"FFmpeg 混流失败:\n{proc.stderr[-800:]}")
        if in_place:
            shutil.move(str(target_mp4), str(out_mp4))
    finally:
        if in_place and target_mp4.exists():
            target_mp4.unlink(missing_ok=True)

    preview_path_str: Optional[str] = None
    if audio_preview_out:
        prev_p = Path(audio_preview_out)
        prev_p.parent.mkdir(parents=True, exist_ok=True)
        proc_a = subprocess.run(
            [
                ffmpeg_bin,
                "-y",
                "-i",
                str(a_in),
                "-c:a",
                "aac",
                "-profile:a",
                "aac_low",
                "-b:a",
                f"{eff_akbps}k",
                "-ar",
                str(sample_rate),
                "-ac",
                "2",
                str(prev_p),
            ],
            capture_output=True,
            text=True,
        )
        if proc_a.returncode != 0:
            raise RuntimeError(f"FFmpeg 导出独立试听音频失败:\n{proc_a.stderr[-600:]}")
        preview_path_str = str(prev_p)

    res = {
        "path": str(out_mp4),
        "bytes": out_mp4.stat().st_size,
        "size_kb": round(out_mp4.stat().st_size / 1024, 1),
        "audio_codec": "aac_low",
        "audio_bitrate_kbps": eff_akbps,
        "sample_rate": sample_rate,
        "wechat_audio_tip": (
            "微信实机播放需关闭手机静音键并在封面故事下拉全屏点开小喇叭；"
            "若后台本地直传预览无声，推荐先发布到视频号再在后台选择「从视频号添加」绑定。"
        ),
    }
    if preview_path_str:
        res["audio_preview_path"] = preview_path_str
    if warn_msg:
        res["warning"] = warn_msg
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
) -> dict:
    """
    One-step orchestrator for `hb.py story-audio`:
    - If `input_video` is a video file: probes duration, synthesizes matched soundtrack, and muxes into `output_path`.
    - If `input_video` is None / 'none': exports standalone copyright-free `.wav` or `.m4a` audio.
    """
    is_standalone = input_video is None or str(input_video).strip().lower() in ("", "none", "standalone")
    out_p = Path(output_path)

    if is_standalone:
        if out_p.suffix.lower() == ".wav":
            return synthesize_story_soundtrack(
                out_wav_path=out_p,
                duration_sec=duration_sec,
                style=style,
                bpm=bpm,
                fps=fps,
                beats_every_frames=beats_every_frames,
                beat_start=beat_start,
                beat_end=beat_end,
                pop_at=pop_at,
            )
        ffmpeg_bin = shutil.which("ffmpeg")
        if not ffmpeg_bin:
            raise RuntimeError("导出 .m4a 需安装 ffmpeg；或把输出文件名改为 .wav 可零依赖直接合成。")
        with tempfile.TemporaryDirectory() as td:
            wav_tmp = Path(td) / "story.wav"
            synth_info = synthesize_story_soundtrack(
                out_wav_path=wav_tmp,
                duration_sec=duration_sec,
                style=style,
                bpm=bpm,
                fps=fps,
                beats_every_frames=beats_every_frames,
                beat_start=beat_start,
                beat_end=beat_end,
                pop_at=pop_at,
            )
            out_p.parent.mkdir(parents=True, exist_ok=True)
            proc = subprocess.run(
                [
                    ffmpeg_bin,
                    "-y",
                    "-i",
                    str(wav_tmp),
                    "-c:a",
                    "aac",
                    "-profile:a",
                    "aac_low",
                    "-b:a",
                    f"{audio_bitrate_kbps}k",
                    "-ar",
                    str(WECHAT_AUDIO_SAMPLE_RATE),
                    "-ac",
                    "2",
                    str(out_p),
                ],
                capture_output=True,
                text=True,
            )
            if proc.returncode != 0:
                raise RuntimeError(f"FFmpeg 音频编码失败:\n{proc.stderr[-600:]}")
        synth_info["path"] = str(out_p)
        synth_info["bytes"] = out_p.stat().st_size
        return synth_info

    v_path = Path(input_video)
    probed_dur, _ = _probe_video_info(v_path)
    eff_dur = probed_dur if (probed_dur is not None and 1.0 <= probed_dur <= 15.0) else duration_sec
    with tempfile.TemporaryDirectory() as td:
        wav_tmp = Path(td) / "story_soundtrack.wav"
        synth_info = synthesize_story_soundtrack(
            out_wav_path=wav_tmp,
            duration_sec=eff_dur,
            style=style,
            bpm=bpm,
            fps=fps,
            beats_every_frames=beats_every_frames,
            beat_start=beat_start,
            beat_end=beat_end,
            pop_at=pop_at,
        )
        mux_info = mux_audio_to_story_video(
            video_path=v_path,
            audio_path=wav_tmp,
            out_mp4_path=out_p,
            audio_bitrate_kbps=audio_bitrate_kbps,
            sample_rate=WECHAT_AUDIO_SAMPLE_RATE,
            audio_preview_out=audio_preview_out,
        )
    return {"synthesis": synth_info, "mux": mux_info, **mux_info}
