"""Unit & CLI integration tests for v2.1.0 Creation Blueprint, Orthogonal Taxonomy, and Anti-Tear Guardrails."""

from __future__ import annotations

from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from toolkit.blueprint_ops import (  # noqa: E402
    AESTHETIC_CHOICES,
    CRAFT_CHOICES,
    get_allowed_pendant_motions,
    render_blueprint_markdown,
    resolve_blueprint,
)
from toolkit.cli import main as cli_main  # noqa: E402
from toolkit.image_ops import PROMPT_STYLE_CHOICES, build_gpt_layered_prompts  # noqa: E402


def _run_cli(argv: list[str]) -> tuple[int, dict]:
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = cli_main(argv)
    raw = buf.getvalue().strip()
    return code, json.loads(raw) if raw else {}


class BlueprintTestSuite(unittest.TestCase):
    def test_all_6x5_orthogonal_combinations(self) -> None:
        aesthetics = [a for a in AESTHETIC_CHOICES if a != "reference_lock"]
        crafts = [c for c in CRAFT_CHOICES if c != "reference_lock"]
        self.assertEqual(len(aesthetics), 6)
        self.assertEqual(len(crafts), 5)

        count = 0
        for aesthetic in aesthetics:
            for craft in crafts:
                count += 1
                bp = resolve_blueprint(
                    mascot="招财小锦鲤抱金元宝",
                    theme="春节福气到",
                    short_name="三看贺岁",
                    aesthetic=aesthetic,
                    craft=craft,
                )
                eff = bp["effective"]
                self.assertEqual(eff["aesthetic"], aesthetic)
                self.assertEqual(eff["craft"], craft)
                self.assertIn(bp["prompt_style"], PROMPT_STYLE_CHOICES)
                self.assertGreater(len(bp["pipeline_commands"]), 3)

                prompts = build_gpt_layered_prompts(
                    bp["meta"]["mascot"],
                    bp["meta"]["theme"],
                    bp["meta"]["color_palette"],
                    style=bp["prompt_style"],
                    aesthetic=aesthetic,
                    craft=craft,
                    composition=eff["composition"],
                    pendant_layout=eff["pendant_layout"],
                    bubble_layout=eff["bubble_layout"],
                    story_mode=eff["story_mode"],
                )
                self.assertGreaterEqual(len(prompts), 6)
                cov_key = next(k for k in prompts if k.startswith("1_"))
                self.assertIn("60%", prompts[cov_key])
                story_key = next(k for k in prompts if k.startswith("4_"))
                self.assertNotIn("灵动岛", prompts[story_key])
                for kw in ("截屏", "鼠标手", "播放按钮", "指引箭头", "二维码"):
                    self.assertIn(kw, prompts[story_key])
                self.assertIn("6_默认全配本地动静与有声工作流指令", prompts)
                if craft == "render_3d" or bp["prompt_style"] in ("studio_3d", "dreamy_3d"):
                    self.assertTrue(any(k.startswith("1b_") for k in prompts))
        self.assertEqual(count, 30)

    def test_reference_lock_enables_a1_anchor(self) -> None:
        bp = resolve_blueprint(
            mascot="穿红马甲的自家柯基",
            theme="旺财纳福",
            short_name="萌宠红包",
            aesthetic="reference_lock",
            craft="reference_lock",
            reference_images=["refs/corgi.jpg"],
        )
        self.assertTrue(bp["a1_anchor_gate"]["required"])
        self.assertTrue(bp["a1_anchor_gate"]["forced_by_reference"])
        self.assertTrue(any("参考素材" in n and "授权" in n for n in bp["entity_notes"]))
        prompts = build_gpt_layered_prompts(
            bp["meta"]["mascot"],
            bp["meta"]["theme"],
            style=bp["prompt_style"],
            aesthetic="reference_lock",
            craft="reference_lock",
            has_reference=True,
        )
        cov_key = next(k for k in prompts if k.startswith("1_"))
        self.assertIn("A1", prompts[cov_key])
        self.assertIn("参考图", prompts[cov_key])

    def test_anti_tear_motion_matrix(self) -> None:
        # top_relay forbids rigid bounce_peek / float
        bp_top = resolve_blueprint(
            mascot="探头福娃",
            pendant_layout="top_relay",
            pendant_motion="bounce_peek",
        )
        self.assertIn(bp_top["effective"]["pendant_motion"], get_allowed_pendant_motions("top_relay"))
        self.assertNotEqual(bp_top["effective"]["pendant_motion"], "bounce_peek")
        self.assertTrue(any("防撕裂护栏" in a for a in bp_top["auto_adjustments"]))

        # full_wrap_relay forbids ribbon_wave as well
        bp_wrap = resolve_blueprint(
            mascot="金龙缠绕",
            pendant_layout="full_wrap_relay",
            pendant_motion="ribbon_wave",
        )
        self.assertIn(bp_wrap["effective"]["pendant_motion"], get_allowed_pendant_motions("full_wrap_relay"))
        self.assertNotEqual(bp_wrap["effective"]["pendant_motion"], "ribbon_wave")
        self.assertTrue(any("防撕裂护栏" in a for a in bp_wrap["auto_adjustments"]))

        # firework_burst locks procedural firework_burst
        bp_fw = resolve_blueprint(
            mascot="霓虹电音狐",
            aesthetic="cyber_edm",
            pendant_layout="firework_burst",
            pendant_motion="float",
        )
        self.assertEqual(bp_fw["effective"]["pendant_motion"], "firework_burst")

        # living_3d + cross-boundary pendant triggers conflict warning and falls back to quick_video
        bp_3d_conflict = resolve_blueprint(
            mascot="3D盲盒小兔",
            aesthetic="cute_healing",
            craft="render_3d",
            motion_tier="living_3d",
            pendant_layout="top_relay",
        )
        self.assertEqual(bp_3d_conflict["effective"]["cover_motion_engine"], "quick_video")
        self.assertTrue(any("撕裂" in w for w in bp_3d_conflict["warnings"]))

    def test_audio_and_static_guards(self) -> None:
        # audio without story -> forces silent
        bp_no_story = resolve_blueprint(
            mascot="极简云纹",
            audio_mode="auto_synth",
            story_mode="none",
        )
        self.assertEqual(bp_no_story["effective"]["audio_mode"], "silent")
        self.assertTrue(any("声音×故事页护栏" in a for a in bp_no_story["auto_adjustments"]))

        # static_pure disables video/audio and ffmpeg requirement
        bp_static = resolve_blueprint(
            mascot="宋韵梅花折枝",
            aesthetic="minimal_elegant",
            craft="illustration_2d",
            motion_tier="static_pure",
            audio_mode="auto_synth",
            story_mode="dual_scene_video",
        )
        self.assertFalse(bp_static["requires_ffmpeg"])
        self.assertEqual(bp_static["effective"]["audio_mode"], "silent")
        self.assertEqual(bp_static["effective"]["story_mode"], "dual_scene_image")
        self.assertIsNone(bp_static["effective"]["pendant_motion"])
        pkg_cmd = next(c["command"] for c in bp_static["pipeline_commands"] if c["step"] == "Stage 5")
        self.assertIn("--prefer static", pkg_cmd)

    def test_compliance_preflight_checks(self) -> None:
        bp_bad = resolve_blueprint(
            mascot="点击领取二维码大礼包",
            short_name="超过八个字的封面简称",
            story_desc="太" * 41,
            entity_type="personal",
        )
        joined = "\n".join(bp_bad["compliance_warnings"])
        self.assertIn("8 字", joined)
        self.assertIn("40 字", joined)
        self.assertIn("诱导", joined)
        self.assertTrue(any("个人创作者" in n and "假按钮" in n for n in bp_bad["entity_notes"]))

        bp_ent = resolve_blueprint(
            mascot="品牌IP",
            short_name="三看实验室",
            entity_type="enterprise",
        )
        self.assertTrue(any("企业" in n and "微信认证" in n for n in bp_ent["entity_notes"]))

    def test_cli_blueprint_end_to_end_and_list_options(self) -> None:
        code_opts, catalog = _run_cli(["blueprint", "--list-options"])
        self.assertEqual(code_opts, 0)
        self.assertEqual(catalog["version"], "2.1.0")
        self.assertEqual(len(catalog["orthogonal_axes"]["axis_a_aesthetic"]), 7)
        self.assertEqual(len(catalog["orthogonal_axes"]["axis_b_craft"]), 6)
        self.assertIn("top_relay", catalog["step_3_story_and_motion"]["anti_tear_motion_matrix"])

        with tempfile.TemporaryDirectory() as td:
            work = Path(td) / "work_case"
            code, payload = _run_cli(
                [
                    "blueprint",
                    "--mascot",
                    "穿唐装的橘猫DJ",
                    "--theme",
                    "电音新春",
                    "--short-name",
                    "电音橘猫",
                    "--entity",
                    "enterprise",
                    "--aesthetic",
                    "cyber_edm",
                    "--craft",
                    "render_3d",
                    "--motion-tier",
                    "full_dynamic",
                    "--audio-mode",
                    "auto_synth",
                    "--composition",
                    "golden_window",
                    "--pendant-layout",
                    "wings_wrap",
                    "--bubble-layout",
                    "breakout_dual",
                    "--story-mode",
                    "dual_scene_video",
                    "--reference",
                    "refs/cat_dj.png",
                    "--work-dir",
                    str(work),
                ]
            )
            self.assertEqual(code, 0)
            bp_json = work / "blueprint.json"
            bp_md = work / "design_blueprint.md"
            prompts_md = work / "prompts.md"
            self.assertTrue(bp_json.is_file() and bp_json.stat().st_size > 100)
            self.assertTrue(bp_md.is_file() and bp_md.stat().st_size > 200)
            self.assertTrue(prompts_md.is_file() and prompts_md.stat().st_size > 200)

            self.assertEqual(payload["blueprint"]["effective"]["audio_style"], "cyber_groove")
            self.assertEqual(payload["blueprint"]["effective"]["pendant_motion"], "wing_flap")
            md_text = render_blueprint_markdown(payload["blueprint"])
            self.assertIn("《电音新春》微信红包封面 v2.1.0 创作总蓝图", md_text)
            self.assertIn("Gate 1.5", md_text)
            story_vid_cmd = next(
                c["command"] for c in payload["blueprint"]["pipeline_commands"] if c["step"] == "Stage 3.3b"
            )
            self.assertIn("--mode story", story_vid_cmd)

    def test_prompts_cli_all_12_styles_and_dual_axis(self) -> None:
        self.assertEqual(len(PROMPT_STYLE_CHOICES), 12)
        for new_style in ("guofeng", "minimal_elegant", "cyber_edm", "cute_healing"):
            self.assertIn(new_style, PROMPT_STYLE_CHOICES)

        code, prompts = _run_cli(
            [
                "prompts",
                "--mascot",
                "国风仙鹤",
                "--theme",
                "宋韵贺岁",
                "--style",
                "guofeng",
                "--aesthetic",
                "guofeng",
                "--craft",
                "render_3d",
                "--composition",
                "open_button_interact",
                "--pendant-layout",
                "three_sided_modular",
                "--bubble-layout",
                "top_badge",
                "--story-mode",
                "dual_scene_image",
                "--has-reference",
            ]
        )
        self.assertEqual(code, 0)
        self.assertTrue(any(k.startswith("1b_") for k in prompts))
        cov_key = next(k for k in prompts if k.startswith("1_"))
        self.assertIn("guofeng", prompts[cov_key])
        self.assertIn("render_3d", prompts[cov_key])
        self.assertIn("open_button_interact", prompts[cov_key])
        self.assertIn("A1", prompts[cov_key])


if __name__ == "__main__":
    unittest.main()
