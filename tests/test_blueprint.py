"""Unit & CLI integration tests for Creation Blueprint, Orthogonal Taxonomy, and Anti-Tear Guardrails."""

from __future__ import annotations

from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import shlex
import sys
import tempfile
import unittest

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from toolkit import __version__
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
    directions = [v for n in range(3) for v in ("--style-option", f"方向{n}", f"本次构思{n}")]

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
                self.assertNotIn("黄金透出窗", prompts[cov_key])
                self.assertNotIn("气泡", prompts["A1_主封面完整效果图"])
                story_key = next(k for k in prompts if k.startswith("4_"))
                self.assertNotIn("灵动岛", prompts[story_key])
                for kw in ("截屏", "鼠标手", "播放按钮", "指引箭头", "二维码"):
                    self.assertIn(kw, prompts[story_key])
                self.assertIn("6_按蓝图制作与验收", prompts)
                if craft == "render_3d" or bp["prompt_style"] in ("studio_3d", "dreamy_3d"):
                    self.assertTrue(any(k.startswith("1b_") for k in prompts))
        self.assertEqual(count, 30)

    def test_style_direction_is_independent_of_bubble(self) -> None:
        directions = set()
        for style in PROMPT_STYLE_CHOICES:
            def cover(layout):
                return build_gpt_layered_prompts("跃起的小鹿", style=style, bubble_layout=layout)["A1_主封面完整效果图"]
            main = cover("none")
            self.assertEqual(main, cover("breakout_dual"))
            self.assertNotIn("喜悦", main)
            directions.add(main.split("定格最有张力的一拍。")[1].split("有角色时")[0])
        self.assertEqual(len(directions), len(PROMPT_STYLE_CHOICES))

    def test_direction_dialog_omits_known_fields(self) -> None:
        from itertools import combinations
        keys = ["theme", "style", "emotion", "motion"]
        headers = ["主题与参考图", "画风", "情绪", "动静"]
        for n in range(5):
            for known in combinations(keys, n):
                _, payload = _run_cli(["dialog", "direction", "--detailed", "--context", "朋友生日", *self.directions, "--known", *known])
                questions = payload["questions"]
                self.assertEqual([q["header"] for q in questions],
                                 [h for k, h in zip(keys, headers) if k not in known])
                for q in questions:
                    self.assertEqual(q["options"][0]["label"], "AI 推荐")
                    self.assertTrue(all(o["description"] for o in q["options"]))

    def test_simple_direction_has_at_most_one_question(self):
        from itertools import combinations
        keys = ["theme", "style", "emotion", "motion"]
        for n in range(5):
            for known in combinations(keys, n):
                choices = self.directions if "theme" in known else []
                _, result = _run_cli(["dialog", "direction", *choices, "--known", *known])
                self.assertEqual(len(result["questions"]), int(not {"theme", "style", "motion"}.issubset(known)))
        _, result = _run_cli(["dialog", "direction", "--theme", "春节", *self.directions, "--known", "motion"])
        question, = result["questions"]
        self.assertEqual(question["options"][0]["label"], "交给 AI")
        self.assertNotIn("静态", str(question))
        _, result = _run_cli(["dialog", "direction", "--theme", "春节", "--known", "style", "motion", "emotion"])
        self.assertEqual(result["questions"], [])

    def test_no_filler_question_or_duplicate_directions(self):
        args = ["dialog", "direction", "--theme", "搬家"]
        _, result = _run_cli(args + ["--known", "motion", "style"])
        self.assertEqual(result["questions"], [])
        _, detailed = _run_cli(args + ["--known", "motion", "style", "--detailed"])
        self.assertEqual([q["header"] for q in detailed["questions"]], ["情绪"])
        with self.assertRaises(ValueError):
            _run_cli(args + [v for label in ("甲", "乙", "丙") for v in ("--style-option", label, "开门")])

    def test_open_art_direction(self):
        for theme in ("羊年新年", "商务品牌", "冷月白鹤"):
            with self.assertRaisesRegex(ValueError, "助手须先"):
                _run_cli(["dialog", "direction", "--theme", theme])
            _, dialog = _run_cli(["dialog", "direction", "--theme", theme, *self.directions])
            self.assertEqual(len(dialog["questions"][0]["options"]), 4)
            _, data = _run_cli(["blueprint", "--mascot", theme, "--scene", "侧向构图",
                                "--movement", "分时移动", "--extension", "呼应曲线"])
            bp = data["blueprint"]
            for key in ("craft", "aesthetic"):
                self.assertEqual(bp["effective"][key], "open")
            art = data["prompts"]["A1_主封面完整效果图"]
            self.assertIn("侧向构图", art)
            for token in ("国风", "羊从", "礼盒", "烫金", "呼应曲线", "分时移动", "气泡", "y=468", "957×1278"):
                self.assertNotIn(token, art)
            self.assertIn("分时移动", data["prompts"]["5_动态设计"])
            self.assertIn("呼应曲线", data["prompts"]["2_封面挂件"])
            cmds = bp["pipeline_commands"]
            self.assertIn("--aligned", next(c["command"] for c in cmds if "living-cover" in c["command"]))
            self.assertEqual(cmds[next(i for i,c in enumerate(cmds) if c["step"]=="Review")-1]["step"], "Continuity")

    def test_host_style_choices_reach_artwork(self) -> None:
        args = ["dialog", "direction", "--theme", "深海潜航"]
        for label, desc in [("蓝晒拼贴", "叠印水母轮廓"), ("铅笔素描", "用排线画出水流"), ("珐琅", "釉色表现珊瑚")]:
            args.extend(["--style-option", label, desc])
        _, payload = _run_cli(args)
        question, = payload["questions"]
        self.assertEqual(len(question["options"]), 4)
        self.assertEqual(question["options"][0]["label"], "交给 AI")
        selected = question["options"][1]
        brief = selected["label"] + "，" + selected["description"]
        _, data = _run_cli(["blueprint", "--mascot", "水母", "--theme", "深海潜航",
                            "--style-brief", brief, "--reference", "jelly.png"])
        self.assertEqual(data["blueprint"]["meta"]["style_brief"], brief)
        self.assertIn(brief, render_blueprint_markdown(data["blueprint"]))
        self.assertNotIn("锁风", render_blueprint_markdown(data["blueprint"]))
        self.assertNotIn("沿用参考图配色", str(data["prompts"]))
        for prefix in ("A1_", "2_", "4_", "5_"):
            prompt = next(v for k, v in data["prompts"].items() if k.startswith(prefix))
            self.assertIn(brief, prompt)
        self.assertNotIn("烫金", data["prompts"]["A1_主封面完整效果图"])
        with self.assertRaises(ValueError):
            _run_cli(args + ["--style-option", "重复", "多余选项"])

    def test_detail_survives_motion_and_story_is_a_separate_reveal(self):
        detail, reveal = "两只碗的碗沿有相同的蓝色缺口", "桌下并排的两双拖鞋"
        greeting = "到家啦"
        args = ["blueprint", "--mascot", "一桌晚饭", "--theme", "团聚", "--detail", detail,
                "--story-beat", reveal, "--greeting", greeting, "--short-name", "家"]
        _, data = _run_cli(args)
        bp, prompts = data["blueprint"], data["prompts"]
        self.assertEqual(bp["meta"]["story_desc"], "")
        self.assertIn(detail, render_blueprint_markdown(bp))
        self.assertIn(reveal, prompts["4_封面故事"])
        for key, prompt in prompts.items():
            if key.startswith(("A1_", "5_")):
                self.assertIn(detail, prompt)
            if not key.startswith("4_"):
                self.assertNotIn(reveal, prompt)
            self.assertNotIn(greeting, prompt)
        self.assertNotIn(detail, prompts["3_气泡挂件"])
        for step in bp["pipeline_commands"]:
            tokens = shlex.split(step["command"])
            if step["step"] in ("Main", "Stage 2.3", "BubbleCheck", "Review", "Stage 3.6"):
                self.assertEqual(tokens[tokens.index("--greeting") + 1], greeting)
            if step["step"] == "Stage 3.6":
                self.assertIn("--story-video", tokens)
                self.assertNotIn("--story", tokens)
            if step["step"] in ("Stage 4", "Stage 5"):
                self.assertNotIn(greeting, tokens)
        _, bare = _run_cli(args + ["--story-mode", "none", "--motion-tier", "static_pure"])
        self.assertNotIn(reveal, str(bare))
        self.assertEqual(prompts["A1_主封面完整效果图"], bare["prompts"]["A1_主封面完整效果图"])

    def test_story_does_not_repeat_a_conflicting_cover_state(self):
        args = ["--mascot", "近处的蛋糕上有两颗草莓。", "--scene", "烛火亮着。",
                "--emotion", "两颗挤在一起的小得意。", "--detail", "空出的奶油窝。",
                "--story-beat", "蜡烛已灭，展开后两块蛋糕各一颗草莓。"]
        for command in (["blueprint", "--style-brief", "粗纸蜡笔。"], ["prompts", "--style", "standard"]):
            _, result = _run_cli(command + args)
            prompts = result.get("prompts", result)
            story = next(value for key, value in prompts.items() if key.startswith("4_"))
            self.assertIn("各一颗", story)
            for state in ("两颗", "烛火亮着", "奶油窝"):
                self.assertNotIn(state, story)
            if command[0] == "blueprint":
                self.assertIn("粗纸蜡笔", story)
                self.assertNotIn("。。", str(prompts))

    def test_prompts_command_omits_unrequested_modules(self):
        _, prompts = _run_cli(["prompts", "--mascot", "桌上的花", "--story-beat", "未选的故事",
                               "--story-mode", "none", "--bubble-layout", "none", "--pendant-layout", "none"])
        self.assertFalse(any(k.startswith(("2_", "3_", "4_")) for k in prompts))
        self.assertNotIn("未选的故事", str(prompts))

    def test_independent_bubble_art(self):
        for layout in ("top_badge", "wrap_pair", "breakout_dual", "link_guide", "through", "none"):
            _, data = _run_cli(["blueprint", "--mascot", "回头的小羊", "--style-brief", "纸雕羊角",
                                "--theme", "羊年", "--emotion", "小羊微笑", "--colors", "羊毛白 #FFFEEF",
                                "--extension", "封面挂件：卷边。气泡挂件：羊耳探出。故事延续吉羊",
                                "--bubble-layout", layout, "--short-name", "测试"])
            bp = data["blueprint"]
            cmds = {c["step"]: c["command"] for c in bp["pipeline_commands"]}
            self.assertNotIn("羊耳", str(data))
            if layout == "none":
                self.assertNotIn("BubbleCheck", cmds)
                continue
            bubble = data["prompts"]["3_气泡挂件"]
            self.assertNotIn("羊", bubble)
            self.assertIn("#FFFEEF", bubble)
            self.assertIn("独立", bubble)
            self.assertIn("bubble-check", cmds["BubbleCheck"])
            self.assertIn("prep-pendant", cmds["Stage 3.2"])
            pair = layout in ("wrap_pair", "breakout_dual", "through")
            self.assertEqual("--bottom" in cmds["Stage 3.2"], pair)
            for step in ("Review", "Stage 4", "Stage 5"):
                self.assertEqual("--require-bubble-pair" in cmds[step], pair)
        for style in PROMPT_STYLE_CHOICES:
            prompts = build_gpt_layered_prompts("独特的主角", style=style, bubble_layout="wrap_pair")
            self.assertNotIn("独特的主角", prompts["3_气泡挂件"])

    def test_review_dialog_preserves_four_actions(self) -> None:
        _, payload = _run_cli(["dialog", "review", "--known", "theme", "motion"])
        question, = payload["questions"]
        self.assertEqual([o["label"] for o in question["options"]],
                         ["满意，继续制作", "调整画面", "更换画风", "重新设计"])

    def test_suite_restores_both_sides_even_with_old_top_flag(self):
        for tier in ("static_pure", "full_dynamic"):
            args = ["blueprint", "--mascot", "测试", "--short-name", "测试", "--motion-tier", tier]
            for extra in ([], ["--pendant-layout", "top_center"]):
                _, data = _run_cli(args + extra)
                bp = data["blueprint"]
                self.assertEqual(bp["effective"]["pendant_layout"], "three_sided_modular")
                self.assertIn("pendant_side.png", data["prompts"]["2_封面挂件"])
                cmds = {c["step"]: c["command"] for c in bp["pipeline_commands"]}
                self.assertIn("assemble-pendant", cmds["Stage 3.1b"])
                for stage in ("Review", "Stage 4", "Stage 5"):
                    self.assertIn("--require-three-sides", cmds[stage])
            _, only = _run_cli(args + ["--top-only"])
            self.assertEqual(only["blueprint"]["effective"]["pendant_layout"], "top_center")
            self.assertNotIn("--require-three-sides", str(only["blueprint"]["pipeline_commands"]))

    def test_complete_review_before_story(self) -> None:
        for tier in ("static_pure", "full_dynamic", "light_dynamic"):
            commands = resolve_blueprint(mascot="小羊跳出礼盒", motion_tier=tier,
                                         short_name="三看")["pipeline_commands"]
            idx = next(i for i, c in enumerate(commands) if c["step"] == "Review")
            steps = [c["step"] for c in commands]
            self.assertLess(steps.index("Main"), steps.index("Stage 2.3"))
            self.assertIn("--main-only", commands[steps.index("Main")]["command"])
            self.assertEqual("--video" in commands[steps.index("Continuity")]["command"], tier != "static_pure")
            cmd = commands[idx]["command"]
            previous = [c["command"] for c in commands[:idx]]
            self.assertTrue(any("my_cover_pendant.png" in part for part in previous))
            self.assertTrue(any("my_bubble_pendant.png" in part for part in previous))
            self.assertFalse(any("my_story" in part for part in previous))
            self.assertIn("--cover-pendant", cmd)
            self.assertIn("--bubble-pendant", cmd)
            self.assertEqual("--pendant-zip" in cmd, tier != "static_pure")
            self.assertEqual("--video" in cmd, tier != "static_pure")
            self.assertEqual(commands[-1]["command"].count("--require-asset"), 4)
        bare = resolve_blueprint(mascot="小羊", pendant_layout="none", bubble_layout="none",
                                 short_name="三看")["pipeline_commands"]
        self.assertNotIn("pendant", next(c["command"] for c in bare if c["step"] == "Review"))
        self.assertNotIn("pendant", bare[-1]["command"])

    def test_delivery_invariants(self):
        for tier in ("static_pure", "full_dynamic", "light_dynamic"):
            for mode in ("dual_scene_image", "dual_scene_video", "brand_story_video", "gallery_images", "none"):
                bp = resolve_blueprint(mascot="测试", short_name="测试", motion_tier=tier, story_mode=mode)
                video = tier != "static_pure" and mode in ("dual_scene_video", "brand_story_video")
                for entry in bp["pipeline_commands"][-2:]:
                    cmd = entry["command"]
                    self.assertIn("--exact-assets", cmd)
                    self.assertIn("--require-asset cover " if tier == "static_pure" else "--require-asset cover_video ", cmd)
                    self.assertEqual("--require-asset story_video" in cmd, video)
                    self.assertEqual("--story-audio required" in cmd, video)
                    self.assertEqual("--require-asset story_image" in cmd, not video and mode != "none")
        bp = resolve_blueprint(mascot="测试", short_name="测试", cover_preset="gold_sweep",
                               audio_mode="silent", story_mode="brand_story_video")
        self.assertEqual(bp["effective"]["cover_motion_engine"], "living_cover")
        self.assertIn("--story-audio silent", bp["pipeline_commands"][-1]["command"])
        self.assertIn("--mute", next(c["command"] for c in bp["pipeline_commands"] if c["step"]=="Stage 3.3b"))
        self.assertEqual(resolve_blueprint(mascot="测试", custom_audio="user.wav")["effective"]["audio_mode"], "custom_audio")
        self.assertNotIn("Stage 5", [c["step"] for c in resolve_blueprint(mascot="测试", short_name="一二三四五六七八九")["pipeline_commands"]])

    def test_minimal_draft_and_compare(self) -> None:
        from PIL import Image
        _, draft = _run_cli(["blueprint", "--mascot", "小羊"])
        bp = draft["blueprint"]
        self.assertEqual(bp["meta"]["entity_type"], "individual_business")
        self.assertEqual(bp["effective"]["composition"], "open")
        self.assertEqual(bp["effective"]["bubble_layout"], "top_badge")
        self.assertTrue(any("hb.py compare " in c["command"] for c in bp["pipeline_commands"]))
        self.assertFalse(any(c["step"] == "Stage 5" for c in bp["pipeline_commands"]))
        self.assertNotIn("预览祝福语", render_blueprint_markdown(bp))
        with tempfile.TemporaryDirectory() as td:
            src, out = Path(td) / "src.png", Path(td) / "out.png"
            Image.new("RGB", (957, 1278), "red").save(src)
            code, _ = _run_cli(["compare", str(src), str(src), "--out", str(out)])
            self.assertEqual(code, 0)
            with Image.open(out) as board:
                self.assertEqual(board.size, (720, 938))
                self.assertNotEqual(board.crop((0, 594, 360, 756)).tobytes(),
                                    board.crop((0, 758, 360, 920)).tobytes())

    def test_intent_and_video_delivery(self) -> None:
        for craft in ("illustration_2d", "render_3d", "physical_craft"):
            _, data = _run_cli(["blueprint", "--mascot", "山巅松树", "--emotion", "肃穆坚韧",
                                "--short-name", "三看", "--craft", craft])
            bp = data["blueprint"]
            self.assertIn("肃穆坚韧", data["prompts"]["A1_主封面完整效果图"])
            self.assertEqual(bp["effective"]["cover_motion_engine"], "living_cover")
            commands = [c["command"] for c in bp["pipeline_commands"]]
            self.assertTrue(any("living-cover" in c and "--static-out" in c for c in commands))
            self.assertTrue(any("--cover-video " in c and "--gif-out" in c for c in commands))
            self.assertIn("--require-cover-video", commands[-1])
        light = resolve_blueprint(mascot="松树", motion_tier="light_dynamic")
        self.assertEqual(light["effective"]["cover_motion_engine"], "quick_video")

    def test_cover_only_intent(self) -> None:
        _, data = _run_cli(["blueprint", "--mascot", "冷月下的白鹤", "--emotion", "孤独",
                            "--aesthetic", "minimal_elegant", "--story-mode", "none",
                            "--pendant-layout", "none", "--bubble-layout", "none"])
        self.assertFalse(any(k.startswith(("2_", "3_", "4_")) for k in data["prompts"]))
        main = data["prompts"]["A1_主封面完整效果图"]
        self.assertIn("孤独", main)
        self.assertIn("cover_bg.png", data["prompts"]["分层_背景与主体"])
        self.assertNotIn("朱砂红", main)
        self.assertNotIn("手中道具", main)
        steps = data["blueprint"]["pipeline_commands"]
        self.assertTrue(any("compare " in c["command"] and "--video " in c["command"] for c in steps))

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
            short_name="梅花",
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
        self.assertEqual(catalog["version"], __version__)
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
            self.assertIn(f"《电音新春》微信红包封面 v{__version__} 创作总蓝图", md_text)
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
