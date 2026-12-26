import contextlib
import io
import itertools
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from time import perf_counter
import unittest
from unittest.mock import patch
import wave

import numpy as np

from toolkit.audio_ops import (
    AUDIO_STYLE_CHOICES,
    BASS_INSTRUMENTS,
    DRUM_KITS,
    HARMONY_INSTRUMENTS,
    LEAD_INSTRUMENTS,
    detect_video_cues,
    generate_story_audio,
    get_music_spec_schema,
    mux_audio_to_story_video,
    parse_cues_spec,
    synthesize_from_music_spec,
    synthesize_story_soundtrack,
)
from toolkit.blueprint_ops import resolve_blueprint
from toolkit.cli import main as cli_main
from toolkit.validator import validate_asset


SAMPLE_RATE = 44100


def read_wav(path: Path) -> tuple[tuple[int, int, int], np.ndarray]:
    with wave.open(str(path), "rb") as wav:
        fmt = wav.getframerate(), wav.getnchannels(), wav.getsampwidth()
        pcm = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2")
    return fmt, pcm.reshape(-1, fmt[1]) / 32768.0


class AudioSynthesisTests(unittest.TestCase):
    def test_six_styles_are_distinct_and_clip_free(self) -> None:
        self.assertEqual(set(AUDIO_STYLE_CHOICES), {
            "guofeng_lucky", "festive_pop", "cinematic_chime",
            "sweet_musicbox", "guochao_drum", "cyber_groove",
        })
        spectra = {}
        with tempfile.TemporaryDirectory() as td:
            for style in AUDIO_STYLE_CHOICES:
                with self.subTest(style=style):
                    path = Path(td) / f"{style}.wav"
                    synthesize_story_soundtrack(path, duration_sec=4.0, style=style)
                    fmt, samples = read_wav(path)
                    self.assertEqual(fmt, (SAMPLE_RATE, 2, 2))
                    self.assertEqual(samples.shape, (4 * SAMPLE_RATE, 2))
                    self.assertTrue(np.isfinite(samples).all())
                    self.assertGreater(np.max(np.abs(samples)), 0.15)
                    self.assertLessEqual(np.max(np.abs(samples)), 0.96)
                    self.assertGreater(np.std(samples[:, 0] - samples[:, 1]), 0.005)
                    self.assertFalse(samples[[0, -1]].any())
                    fft = np.abs(np.fft.rfft(samples.mean(axis=1) * np.hanning(len(samples))))
                    spectra[style] = fft / np.linalg.norm(fft)

        for left, right in itertools.combinations(spectra, 2):
            with self.subTest(left=left, right=right):
                self.assertGreater(np.linalg.norm(spectra[left] - spectra[right]), 0.55)

    def test_parse_cues_spec(self) -> None:
        self.assertEqual(
            parse_cues_spec(" 5:sparkle, 1.8:pop, 0.6:whoosh, 3.5:chime "),
            [(0.6, "whoosh"), (1.8, "pop"), (3.5, "chime"), (5.0, "sparkle")],
        )
        self.assertEqual(parse_cues_spec("  "), [])
        for spec in (
            "1 pop", "1:boom", "-0.2:chime", "nan:pop", "inf:whoosh", "1:pop,",
            "1::sparkle", ":chime", "soon:pop", "1:",
        ):
            with self.subTest(spec=spec), self.assertRaisesRegex(ValueError, "卡点"):
                parse_cues_spec(spec)

    def test_manual_cues_increase_local_energy_with_legacy_pop(self) -> None:
        cues = parse_cues_spec("1.45:whoosh,2.35:pop,3.28:chime,4.26:sparkle")
        options = dict(duration_sec=5.4, style="cinematic_chime", pop_at=0.55, beat_start=0.06)
        with tempfile.TemporaryDirectory() as td:
            plain = Path(td) / "plain.wav"
            mixed = Path(td) / "mixed.wav"
            synthesize_story_soundtrack(plain, **options)
            info = synthesize_story_soundtrack(mixed, cues=[*cues, (5.4, "pop")], **options)
            _, baseline = read_wav(plain)
            _, with_cues = read_wav(mixed)

        self.assertEqual(info["cues_applied"], 4)
        self.assertEqual(info["auto_cues_detected"], 0)
        for time_sec, effect in cues:
            with self.subTest(effect=effect):
                start = round(time_sec * SAMPLE_RATE)
                region = slice(start, start + round(0.12 * SAMPLE_RATE))
                base_rms = np.sqrt(np.mean(baseline[region] ** 2))
                cue_rms = np.sqrt(np.mean(with_cues[region] ** 2))
                self.assertGreater(cue_rms, base_rms * 1.25)
        pop_start = round(0.55 * SAMPLE_RATE)
        pop = with_cues[pop_start:pop_start + 2000]
        legacy_pop = baseline[pop_start:pop_start + 2000]
        self.assertGreater(np.corrcoef(pop.ravel(), legacy_pop.ravel())[0, 1], 0.98)

    def test_missing_ffmpeg_still_allows_standalone_wav(self) -> None:
        with tempfile.TemporaryDirectory() as td, patch("toolkit.audio_ops.shutil.which", return_value=None):
            self.assertEqual(detect_video_cues(Path(td) / "missing.mp4"), [])
            output = Path(td) / "story.wav"
            info = generate_story_audio(None, output, duration_sec=1.5, auto_cues=True)
            self.assertFalse(info["loudness_normalized"])
            self.assertEqual(info["auto_cues_detected"], 0)
            self.assertIn("ffmpeg", info["warning"])
            self.assertEqual(read_wav(output)[0], (SAMPLE_RATE, 2, 2))

    def test_open_music_spec_custom_orchestration_and_notation(self) -> None:
        schema = get_music_spec_schema()
        self.assertEqual(set(schema["fields"]["instruments"]["lead"]), set(LEAD_INSTRUMENTS))
        self.assertEqual(set(schema["fields"]["instruments"]["harmony"]), set(HARMONY_INSTRUMENTS))
        self.assertEqual(set(schema["fields"]["instruments"]["bass"]), set(BASS_INSTRUMENTS))
        self.assertEqual(set(schema["fields"]["instruments"]["drums"]), set(DRUM_KITS))

        # 4 completely custom per-commission Music Specs beyond any fixed 6 presets
        custom_specs = {
            "dimsum_jazz_swing": {
                "title": "岭南早茶推车·复古爵士摇摆",
                "key": "F",
                "scale": "mixolydian",
                "bpm": 118.0,
                "meter": "4/4",
                "swing": 0.22,
                "instruments": {"lead": "rhodes", "harmony": "ukulele_strum", "bass": "funk_bass", "drums": "modern_pocket"},
                "groove": {
                    "harmony_mode": "offbeat_chop",
                    "bass_mode": "walking",
                    "drum_grid": {
                        "kick":  "X.....x.X...x...",
                        "snare": "....X.......X...",
                        "hat":   "x..xx..xx..xx.ox",
                        "perc":  "..x.......x.....",
                    },
                },
                "mix": {"sidechain": 0.15, "reverb": 0.18, "room_size": 0.90},
                "chords": [["F3", "A3", "C4", "Eb4"], ["Bb2", "D3", "F3", "A3"], ["G3", "Bb3", "D4", "F4"], ["C3", "E3", "G3", "Bb3"]],
                "melody": ["C5:2", "D5:1", "F5:2", "G5^A5:2", "F5:1", "Eb5:2", "D5:2", "C5:2", "-:2"],
                "counter": ["-:6", "A5:2", "-:6", "G5:2"],
            },
            "dunhuang_desert_war": {
                "title": "大漠飞天·西域琵琶战鼓破阵",
                "key": "D",
                "scale": [0, 1, 4, 5, 7, 8, 10],  # Custom Phrygian-dominant exotic scale
                "bpm": 128.0,
                "meter": "4/4",
                "instruments": {"lead": "guzheng", "harmony": "guzheng_arp", "bass": "sub_808", "drums": "taiko_war"},
                "groove": {
                    "harmony_mode": "arp_16",
                    "bass_mode": "syncopated_pocket",
                    "drum_grid": {
                        "kick":  "X..x..x.X...x...",
                        "snare": "....x.......x.xx",
                        "hat":   "................",
                        "perc":  "o.......x...x...",
                    },
                },
                "mix": {"sidechain": 0.30, "reverb": 0.14, "room_size": 0.85},
                "chords": [1, 2, 7, 1],
                "melody": ["D5:1", "Eb5:1", "F#5^A5:2", "G5:1", "F#5:1", "Eb5:2", "D5:3", "-:1"],
                "ending": "taiko_gong_hit",
            },
            "cyber_night_market": {
                "title": "霓虹夜市·机械招财猫电音脉冲",
                "key": "Bb",
                "scale": "dorian",
                "bpm": 126.0,
                "meter": "4/4",
                "instruments": {"lead": "pluck_synth", "harmony": "synth_arp", "bass": "acid_synth", "drums": "edm_909"},
                "groove": {"harmony_mode": "arp_16", "bass_mode": "octave_pump", "drum_feel": "four_on_floor"},
                "mix": {"sidechain": 0.65, "reverb": 0.16, "room_size": 0.95},
                "chords": ["i", "VII", "IV", "VII"],
                "melody": ["Bb5:2", "F5:1", "Ab5:2", "C6:1", "D6:2", "C6:1", "Bb5:2", "-:1"],
                "ending": "edm_impact",
            },
            "deep_sea_jellyfish": {
                "title": "深海发光水母·三拍子微光漂浮",
                "key": "Ab",
                "scale": "lydian",
                "bpm": 102.0,
                "meter": "3/4",
                "instruments": {"lead": "celesta", "harmony": "strings_swell", "bass": "pizz_bass", "drums": "none"},
                "groove": {"harmony_mode": "waltz_chord", "bass_mode": "pedal"},
                "mix": {"reverb": 0.42, "room_size": 1.80},
                "chords": [1, 2, 6, 5],
                "melody": ["Eb6:2", "C6:1", "Ab5:2", "G5:1", "F5:3", "-:3"],
                "ending": "warm_sustain",
            },
        }

        spectra: dict[str, np.ndarray] = {}
        with tempfile.TemporaryDirectory() as td:
            for name, spec_obj in custom_specs.items():
                wav_p = Path(td) / f"{name}.wav"
                info = synthesize_from_music_spec(wav_p, spec_obj, duration_sec=3.6)
                fmt, samples = read_wav(wav_p)
                self.assertEqual(fmt, (SAMPLE_RATE, 2, 2))
                self.assertTrue(np.isfinite(samples).all())
                self.assertGreater(np.max(np.abs(samples)), 0.20)
                self.assertLessEqual(np.max(np.abs(samples)), 0.96)
                self.assertEqual(info["instruments"]["lead"], spec_obj["instruments"]["lead"])
                mono = samples.mean(axis=1)
                fft = np.abs(np.fft.rfft(mono * np.hanning(len(mono))))
                spectra[name] = fft / np.linalg.norm(fft)

        for left, right in itertools.combinations(spectra, 2):
            with self.subTest(left=left, right=right):
                self.assertGreater(float(np.linalg.norm(spectra[left] - spectra[right])), 0.45)

    def test_blueprint_work_dir_emits_music_spec_and_cli_renders_it(self) -> None:
        buf_schema = io.StringIO()
        with contextlib.redirect_stdout(buf_schema):
            rc_s = cli_main(["story-audio", "--dump-spec-schema"])
        self.assertEqual(rc_s, 0)
        self.assertIn("drum_grid", json.loads(buf_schema.getvalue())["fields"]["groove"])

        with tempfile.TemporaryDirectory() as td:
            work = Path(td) / "commission"
            buf_bp = io.StringIO()
            with contextlib.redirect_stdout(buf_bp):
                rc_bp = cli_main([
                    "blueprint",
                    "--work-dir", str(work),
                    "--theme", "夏日海风冲浪",
                    "--mascot", "踩冲浪板的橘猫",
                    "--style-brief", "明快复古丝网印刷",
                    "--story-beat", "浪尖跃起甩出水珠",
                ])
            self.assertEqual(rc_bp, 0)
            payload = json.loads(buf_bp.getvalue())
            self.assertEqual(payload["blueprint"]["effective"]["audio_style"], "custom_spec")
            spec_path = Path(payload["files"]["music_spec_json"])
            self.assertTrue(spec_path.is_file())
            stage35 = next(c["command"] for c in payload["blueprint"]["pipeline_commands"] if c["step"] == "Stage 3.5")
            self.assertIn("--spec", stage35)
            self.assertIn("story_music_spec.json", stage35)

            # Simulate the AI agent customizing story_music_spec.json for this specific surf design
            authored_spec = json.loads(spec_path.read_text(encoding="utf-8"))
            authored_spec.update({
                "title": "夏日海风冲浪橘猫 — 明快铜管与尤克里里切分浪花律动",
                "key": "A",
                "scale": "mixolydian",
                "bpm": 124.0,
                "instruments": {"lead": "brass_lead", "harmony": "ukulele_strum", "bass": "funk_bass", "drums": "pop_acoustic"},
                "melody": ["E5:1", "F#5:1", "A5^B5:2", "C#6:2", "B5:1", "A5:2", "-:1"],
                "cues": [{"time": 1.1, "effect": "sparkle"}],
            })
            spec_path.write_text(json.dumps(authored_spec, ensure_ascii=False, indent=2), encoding="utf-8")

            out_wav = work / "surf_story.wav"
            buf_aud = io.StringIO()
            with contextlib.redirect_stdout(buf_aud):
                rc_aud = cli_main([
                    "story-audio", "none", str(out_wav),
                    "--spec", str(spec_path),
                    "--duration", "3.0", "--no-loudnorm",
                ])
            self.assertEqual(rc_aud, 0)
            aud_res = json.loads(buf_aud.getvalue())
            self.assertEqual(aud_res["style"], "custom_spec")
            self.assertEqual(aud_res["musical_key"], "A_mixolydian")
            self.assertEqual(aud_res["instruments"]["lead"], "brass_lead")
            self.assertEqual(aud_res["cues_applied"], 1)
            self.assertEqual(read_wav(out_wav)[0], (SAMPLE_RATE, 2, 2))


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg and ffprobe required")
class AudioExportTests(unittest.TestCase):
    def setUp(self) -> None:
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)

    def run_media(self, program: str, *args: str) -> subprocess.CompletedProcess:
        result = subprocess.run([program, *args], capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr.decode(errors="replace"))
        return result

    def make_video(self, cuts: bool = False, high_bitrate: bool = False) -> Path:
        video = self.root / "source.mp4"
        source = "color=c=black:s=750x1250:r=24:d=4"
        change_colors = [
            "-vf", "drawbox=c=white:t=fill:enable='gte(n,32)',drawbox=c=0x527500:t=fill:enable='gte(n,64)'",
        ] if cuts else []
        cbr = [
            "-b:v", "2000k", "-minrate", "2000k", "-maxrate", "2000k", "-bufsize", "600k",
            "-x264-params", "nal-hrd=cbr",
        ] if high_bitrate else []
        self.run_media(
            "ffmpeg", "-v", "error", "-f", "lavfi", "-i", source, *change_colors,
            "-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset", "ultrafast", *cbr, str(video),
        )
        return video

    def make_quiet_audio(self) -> Path:
        output = self.root / "quiet.wav"
        t = np.arange(4 * SAMPLE_RATE) / SAMPLE_RATE
        signal = np.sin(2 * np.pi * 523.25 * t) * (10 ** (-34 / 20)) * np.sqrt(2)
        pcm = np.round(np.column_stack((signal, signal)) * 32767).astype("<i2")
        with wave.open(str(output), "wb") as wav:
            wav.setparams((2, 2, SAMPLE_RATE, 0, "NONE", "not compressed"))
            wav.writeframes(pcm.tobytes())
        return output

    def test_detect_cuts_and_export_compatible_story(self) -> None:
        source = self.make_video(cuts=True)
        start = perf_counter()
        cues = detect_video_cues(source)
        self.assertLess(perf_counter() - start, 0.5)
        self.assertEqual([effect for _, effect in cues], ["whoosh", "chime"])
        for (actual, _), expected in zip(cues, (32 / 24, 64 / 24)):
            self.assertAlmostEqual(actual, expected, delta=0.35)
        self.assertEqual(len(detect_video_cues(source, max_cues=1)), 1)
        self.assertEqual(len(detect_video_cues(source, min_gap_sec=1.5)), 1)

        output = self.root / "story.mp4"
        info = generate_story_audio(source, output, style="cyber_groove", cues=[(0.5, "pop")], auto_cues=True)
        self.assertEqual(info["style"], "cyber_groove")
        self.assertEqual(info["auto_cues_detected"], 2)
        self.assertEqual(info["cues_applied"], 3)
        self.assertTrue(info["loudness_normalized"])
        report = validate_asset(output, "story_video")
        self.assertTrue(report["passed"], report)
        self.assertEqual(report["warnings"], [])
        self.assertEqual(report["meta"]["audio_sample_rate"], SAMPLE_RATE)
        self.assertEqual(report["meta"]["audio_channels"], 2)
        self.assertLessEqual(report["meta"]["bitrate_kbps"], 1600)
        streams = self.run_media(
            "ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=codec_name,profile",
            "-of", "json", str(output),
        )
        self.assertEqual(json.loads(streams.stdout)["streams"], [{"codec_name": "aac", "profile": "LC"}])

    def test_normalization_raises_quiet_track_without_clipping(self) -> None:
        source = self.make_video()
        self.assertEqual(detect_video_cues(source), [])
        quiet = self.make_quiet_audio()
        output = self.root / "normalized.mp4"
        info = mux_audio_to_story_video(source, quiet, output)
        self.assertTrue(info["loudness_normalized"])
        self.assertEqual(info["target_lufs"], -14)
        self.assertEqual(info["target_true_peak_dbtp"], -1.0)

        loudness = self.run_media(
            "ffmpeg", "-hide_banner", "-nostats", "-i", str(output), "-map", "0:a:0", "-af", "ebur128=peak=true",
            "-f", "null", "-",
        ).stderr.decode()
        integrated = float(re.findall(r"I:\s*(-?[\d.]+) LUFS", loudness)[-1])
        true_peak = float(re.findall(r"Peak:\s*(-?[\d.]+) dBFS", loudness)[-1])
        self.assertAlmostEqual(integrated, -14, delta=2)
        self.assertLess(true_peak, 0)
        self.assertGreater(integrated - (-34), 15)

    def test_loudnorm_failure_falls_back_and_opt_out_is_quiet(self) -> None:
        source = self.make_video()
        quiet = self.make_quiet_audio()
        with patch("toolkit.audio_ops.LOUDNORM_FILTER", "nonexistent_loudnorm_filter"):
            fallback = mux_audio_to_story_video(source, quiet, self.root / "fallback.mp4")
        self.assertFalse(fallback["loudness_normalized"])
        self.assertIn("回退", fallback["warning"])
        skipped = mux_audio_to_story_video(source, quiet, self.root / "skipped.mp4", normalize_loudness=False)
        self.assertFalse(skipped["loudness_normalized"])
        self.assertNotIn("warning", skipped)
        for info in (fallback, skipped):
            decoded = self.run_media(
                "ffmpeg", "-v", "error", "-i", info["path"], "-map", "0:a:0", "-f", "f32le", "-",
            ).stdout
            self.assertLess(np.max(np.abs(np.frombuffer(decoded, dtype="<f4"))), 0.06)

    def test_standalone_wav_and_m4a_normalize_by_default(self) -> None:
        for suffix in (".wav", ".m4a"):
            with self.subTest(suffix=suffix):
                output = self.root / f"standalone{suffix}"
                info = generate_story_audio(None, output, duration_sec=2.0, style="sweet_musicbox", cues=[(0.7, "chime")])
                self.assertTrue(info["loudness_normalized"])
                self.assertEqual(info["style"], "sweet_musicbox")
                self.assertEqual(info["cues_applied"], 1)
                self.assertEqual(info["bytes"], output.stat().st_size)
                if suffix == ".wav":
                    self.assertEqual(read_wav(output)[0], (SAMPLE_RATE, 2, 2))
                else:
                    self.assertEqual(info["path"], str(output))

    def test_over_budget_in_place_mux_leaves_source_intact(self) -> None:
        source = self.make_video(high_bitrate=True)
        original = source.read_bytes()
        with self.assertRaisesRegex(RuntimeError, "1600 kbps"):
            mux_audio_to_story_video(source, self.make_quiet_audio(), source, normalize_loudness=False)
        self.assertEqual(source.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
