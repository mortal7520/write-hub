"""Unit tests for Track 08 compliance_guard, conversion_engine, span_lock, script_bridge, and blueprints."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from writehub import auditor
from writehub.blueprints import compile_writing_brief
from writehub.compliance_guard import check_compliance
from writehub.contracts import discover_plugins
from writehub.conversion_engine import (
    classify_hook_type,
    evaluate_three_question_gate,
    extract_need_unlocks,
    scan_material_density,
    score_conversion,
)
from writehub.rule_engine import lint_text
from writehub.sanitize_audit import audit_repo_sanitization
from writehub.script_bridge import detect_script_leak_in_prose, lint_script_bridge
from writehub.span_lock import (
    SpanAlreadyEditedError,
    SpanEdit,
    reconcile_agent_proposals,
    reconcile_span_edits,
    resolve_matched_span,
    validate_editor_category,
)


class ComplianceConversionSpanTests(unittest.TestCase):
    def test_01_compliance_catches_ad_law_homophone_and_internal_leak(self) -> None:
        bad = "全网最低价！加V联系拿资料，内部文案草稿请勿外传。"
        res = check_compliance(bad, domain_id="ecommerce_listing")
        self.assertFalse(res["passed"])
        ids = {f["rule_id"] for f in res["findings"]}
        self.assertIn("adlaw-absolute-claim", ids)
        self.assertIn("platform-homophone-diversion", ids)
        self.assertIn("internal-draft-qa-leak", ids)

    def test_02_compliance_passes_clean_builder_listing_and_fiction(self) -> None:
        clean_listing = "包含 6 个 Python 脚本和 2 份配置模板，已在 Windows 11 本地验证通过，拍下后按平台规则发送网盘链接。"
        self.assertTrue(check_compliance(clean_listing, domain_id="ecommerce_listing")["passed"])
        fiction = "柜台后面的店主冷笑一声，吹嘘自己手里的是全网最低的旧货。"
        self.assertTrue(check_compliance(fiction, domain_id="novel_male")["passed"])

    def test_03_conversion_scores_spoken_cpm_xhs_and_swap_test(self) -> None:
        video = (
            "[特写报错日志 | 3s | 别再用正则硬洗文章了]\n"
            "[终端跑分 | 8s | 昨天我把 12 个模块拆成独立门禁后，耗时降到 1.4 秒]\n"
        )
        res = score_conversion(video, domain_id="short_video_script")
        self.assertTrue(res["passed"])
        self.assertGreater(res["pacing"]["estimated_duration_sec"], 0.0)

        generic = "这是专为现代团队打造的一站式解决方案，让你的效率实现质的飞跃。"
        res_gen = score_conversion(generic, domain_id="overseas_en_copy")
        ids = {f["rule_id"] for f in res_gen["findings"]}
        self.assertIn("cro-swap-test-generic", ids)
        self.assertIn("cro-missing-concrete-proof", ids)

    def test_04_span_lock_prevents_overlap_and_protected_mutation(self) -> None:
        src = "Alpha Beta Gamma Delta"
        ok = reconcile_span_edits(
            src,
            [
                SpanEdit("e1", "structural", 0, 5, "One"),
                SpanEdit("e2", "line_editor", 11, 16, "Three"),
            ],
        )
        self.assertTrue(ok["passed"])
        self.assertEqual(ok["text"], "One Beta Three Delta")

        with self.assertRaises(SpanAlreadyEditedError):
            reconcile_span_edits(
                src,
                [
                    SpanEdit("e1", "structural", 0, 8, "OverlapA"),
                    SpanEdit("e2", "line_editor", 5, 11, "OverlapB"),
                ],
            )

        with self.assertRaises(SpanAlreadyEditedError):
            reconcile_span_edits(
                src,
                [SpanEdit("e3", "line_editor", 6, 10, "Mutate")],
                protected_spans=[{"start": 5, "end": 12, "kind": "voice_anchor"}],
            )

    def test_05_script_bridge_enforces_shootable_cues_and_blocks_interiority(self) -> None:
        bad_script = "【第1场】\n她内心涌起一阵难以言说的复杂情绪，这一刻仿佛成了命运的拐点。\n林川：一切都结束了。"
        res_bad = lint_script_bridge(bad_script, domain_id="drama_vertical")
        self.assertFalse(res_bad["passed"])
        ids = {f["rule_id"] for f in res_bad["findings"]}
        self.assertIn("script-unfilmable-interiority", ids)

        good_script = (
            "△ 咖啡杯在桌角磕出轻响，纸质发票推到屏幕前。\n"
            "林川：签字之前，先把这三条对账差额看清楚。\n"
            "△ 对方手指停在笔帽上方，没有立刻去拿。\n"
        )
        res_good = lint_script_bridge(good_script, domain_id="drama_vertical")
        self.assertTrue(res_good["passed"])
        self.assertEqual(res_good["metrics"]["action_cues"], 2)

    def test_06_new_packs_and_blueprints_compile_cleanly(self) -> None:
        pack_rep = lint_text(
            "I hope this email finds you well. Please do not hesitate to reach out.",
            "general_prose_biz",
            extra_packs=("everyday_writing",),
        )
        self.assertFalse(pack_rep.passed)

        brief = compile_writing_brief(
            "Write an open-source GitHub README for a Python CLI with 0 dependencies and 52 tests.",
            domain_id="overseas_en_copy",
            evidence_text="Python 3.10+, 0 runtime dependencies, 52 unit tests passing in 0.4s.",
        )
        self.assertEqual(brief["domain_id"], "overseas_en_copy")
        self.assertGreaterEqual(brief["locked_evidence_count"], 2)
        self.assertTrue(len(brief["structural_beats"]) >= 3)

    def test_07_track08_plugins_all_discovered(self) -> None:
        caps = {c.module: c for c in discover_plugins()}
        for mod in (
            "writehub.compliance_guard",
            "writehub.conversion_engine",
            "writehub.span_lock",
            "writehub.script_bridge",
        ):
            self.assertIn(mod, caps)
            self.assertTrue(caps[mod].loaded, msg=f"{mod} failed to load: {caps[mod].error}")

    def test_08_compliance_catches_spaced_homophones_medical_financial_overlay_and_aigc(self) -> None:
        spaced = "微 X 联系拿福利，保证消炎杀菌、月入十万，点击一键三连。"
        res = check_compliance(spaced, domain_id="xhs_cards")
        self.assertFalse(res["passed"])
        ids = {f["rule_id"] for f in res["findings"]}
        self.assertIn("platform-homophone-diversion", ids)
        self.assertIn("adlaw-medical-cosmetic-claim", ids)
        self.assertIn("adlaw-financial-inducement", ids)
        self.assertIn("platform-engagement-bait", ids)

        # Fiction exempt from boasts, but NEVER exempt from internal QA draft leak
        fiction_leak = "他拿起桌上的纸条，上面写着：内部文案草稿请勿外传。"
        res_fic = check_compliance(fiction_leak, domain_id="novel_female")
        self.assertFalse(res_fic["passed"])
        self.assertIn("internal-draft-qa-leak", {f["rule_id"] for f in res_fic["findings"]})

        # Runtime overlay blacklist & AIGC disclosure checks
        ov = {"blacklist_rules": [{"id": "retired-kit", "reason": "retired", "patterns": ["retired-sample-token"]}]}
        res_ov = check_compliance(
            "Check retired-sample-token now.",
            domain_id="drama_vertical",
            context={"overlay": ov, "require_aigc_disclosure": True},
        )
        ov_ids = {f["rule_id"] for f in res_ov["findings"]}
        self.assertFalse(res_ov["passed"])
        self.assertIn("overlay-blacklist:retired-kit", ov_ids)
        self.assertIn("aigc-disclosure-missing", ov_ids)

    def test_09_conversion_hook_taxonomy_material_slides_cover_and_need_unlocks(self) -> None:
        self.assertEqual(classify_hook_type("为什么同样写了200行代码，别人不卡死？"), "WHY")
        self.assertEqual(classify_hook_type("如果把本地检验放进发布门禁，会发生什么？"), "WHAT_IF")
        self.assertEqual(classify_hook_type("三步学会结构化排版"), "HOW")

        mat = scan_material_density("之前经常踩坑返工，现在通过实测把耗时从 12 秒降到 2.4 秒，唯一标准就是看日志。")
        self.assertGreaterEqual(mat["hit_count"], 4)

        gate = evaluate_three_question_gate("包含 6 个 Python 脚本与配置模板，耗时 1.2 秒。", swap_hits=0, has_proof=True)
        self.assertEqual(gate["score_out_of_3"], 3)

        # Unsourced metric without nearby source marker emits [NEED: ...]
        unsourced = "本方案实现客户转化率提升 380% 并且团队满意度达到顶峰。"
        need = extract_need_unlocks(unsourced)
        self.assertEqual(len(need), 1)
        self.assertIn("[NEED:", need[0]["need_tag"])

        # Long beat (>12s) and thin short-video material flagged cleanly
        overlong_video = (
            "[特写镜头 | 15s | " + "今天我们把全套自动化配置步骤慢慢拆开一条一条全部演示完一共七十多个汉字测试读秒上限了哦" + "]\n"
            + ("这是一段没有具体场景和数字支撑的空泛口水总结内容用来测试素材稀疏提醒。" * 3)
        )
        v_res = score_conversion(overlong_video, domain_id="short_video_script")
        v_ids = {f["rule_id"] for f in v_res["findings"]}
        self.assertIn("spoken-beat-over-12s", v_ids)
        self.assertIn("spoken-thin-material", v_ids)

        # XHS multi-slide > 55 chars and > 8 hashtags, plus Xianyu hero cover > 14 Hanzi
        xhs = (
            "卡片一短标题\n---\n"
            + "这张图文卡片刻意塞进远超六十个汉字的冗长废话与重复参数说明，导致手机竖屏三比四画面上下拥挤不堪完全丧失快速浏览与收藏阅读的干净留白结构。\n"
            + "---\n"
            + "#a #b #c #d #e #f #g #h #i"
        )
        x_ids = {f["rule_id"] for f in score_conversion(xhs, domain_id="xhs_cards")["findings"]}
        self.assertIn("xhs-slide-over-55-chars", x_ids)
        self.assertIn("xhs-hashtag-overload", x_ids)

        hero = "[主图1] 这是一句故意写得非常啰嗦且超过十四个汉字的封面长标语用来触发预警\n包含 4 个脚本，适合本地测试。"
        h_ids = {f["rule_id"] for f in score_conversion(hero, domain_id="ecommerce_listing")["findings"]}
        self.assertIn("ecom-hero-image-text-overlong", h_ids)

    def test_10_span_lock_matched_text_categories_and_cross_agent_overlap(self) -> None:
        src = "Fast local tool cuts review time. Second claim repeats Fast local tool."
        s, e = resolve_matched_span(src, "Fast local tool", occurrence=2)
        self.assertGreater(s, 10)
        self.assertEqual(src[s:e], "Fast local tool")

        with self.assertRaises(ValueError):
            resolve_matched_span(src, "Fast local tool", strict_unique=True)

        self.assertEqual(validate_editor_category("structural", "cta_cadence"), "cta_cadence")
        self.assertEqual(validate_editor_category("structural", "tone_drift"), "uncategorized")

        merged = reconcile_agent_proposals(
            src,
            [
                {
                    "edit_id": "s1",
                    "editor": "structural",
                    "category": "hook_placement",
                    "matched_text": "cuts review time",
                    "replacement": "cuts manual QA time",
                },
                {
                    "edit_id": "l1",
                    "editor": "line_editor",
                    "category": "readability",
                    "matched_text": "Second claim",
                    "replacement": "Next point",
                },
            ],
        )
        self.assertTrue(merged["passed"])
        self.assertIn("cuts manual QA time", merged["text"])
        self.assertIn("Next point", merged["text"])

        conflict = reconcile_agent_proposals(
            src,
            [
                {"edit_id": "s2", "editor": "structural", "matched_text": "cuts review time", "replacement": "A"},
                {"edit_id": "l2", "editor": "line_editor", "matched_text": "review time", "replacement": "B"},
            ],
            raise_on_conflict=False,
        )
        self.assertFalse(conflict["passed"])
        self.assertEqual(len(conflict["cross_agent_overlaps"]), 1)

    def test_11_script_bridge_pacing_passive_opening_and_full_canon_manifest(self) -> None:
        manifest = {
            "enforced_target_substyle": "female_high_tension_photoreal",
            "adaptation_constraints": {
                "prop_locks": [
                    {"prop_id": "P1", "name": "Old Steel Key", "active_from_unit": 1, "forbidden_materials": ["金钥匙"]}
                ],
                "injury_locks": [
                    {
                        "char_id": "lead",
                        "name": "Heroine",
                        "injuries": [
                            {"body_part": "left palm scrape", "onset_unit": 2, "active_until_unit": 4, "forbidden_body_parts": ["右手背烫伤"]}
                        ],
                    }
                ],
                "knowledge_guards": [
                    {"fact_id": "F1", "reveal_floor_unit": 4, "forbidden_premature_leak_patterns": ["2018档案编号"]}
                ],
            },
        }
        bad = (
            "[视觉 | 2s | 这一句二十多个汉字的台词绝对超出四点二字每秒的语速限制了]\n"
            "△ 清晨阳光照进来，她拿着金钥匙摸着右手背烫伤看到2018档案编号。\n"
            "反派：跪下叫一声战神归来！\n"
        )
        res = lint_script_bridge(
            bad,
            domain_id="drama_vertical",
            context={"canon_manifest": manifest, "source_unit": 2},
        )
        self.assertFalse(res["passed"])
        codes = {f["rule_id"] for f in res["findings"]}
        self.assertIn("script-passive-opening", codes)
        self.assertIn("script-pacing-over-4.2-cps", codes)
        self.assertIn("script-canon-prop-drift", codes)
        self.assertIn("script-canon-injury-drift", codes)
        self.assertIn("script-canon-premature-leak", codes)
        self.assertIn("script-substyle-firewall-breach", codes)

        prose_leak = detect_script_leak_in_prose("她推门走出去，LOCK-CHAR-LEAD [SFX] 忽然响了。")
        self.assertEqual(len(prose_leak), 2)

        top_level_manifest = {
            "enforced_target_substyle": "female_high_tension_photoreal",
            "locked_props": [
                {"prop_id": "P2", "name": "Old Bell", "active_from_unit": 1, "forbidden_materials": ["塑料哨"]}
            ],
            "locked_characters": {
                "lead": {
                    "name": "Heroine",
                    "injuries": [
                        {"body_part": "right eye patch", "onset_unit": 5, "active_until_unit": 5, "forbidden_body_parts": ["左眼纱布"]}
                    ],
                }
            },
            "knowledge_floors": [
                {"fact_id": "F2", "reveal_floor_unit": 8, "forbidden_premature_leak_patterns": ["隐秘底牌揭示"]}
            ],
        }
        tl_res = lint_script_bridge(
            "△ 她低头吹响塑料哨，抬起左眼纱布并提起隐秘底牌揭示。\n台词：继续。",
            domain_id="drama_vertical",
            context={"canon_manifest": top_level_manifest, "source_unit": 5},
        )
        tl_codes = {f["rule_id"] for f in tl_res["findings"]}
        self.assertIn("script-canon-prop-drift", tl_codes)
        self.assertIn("script-canon-injury-drift", tl_codes)
        self.assertIn("script-canon-premature-leak", tl_codes)

    def test_12_unified_audit_and_track08_repo_sanitization_clean(self) -> None:
        rep = auditor.run_unified_audit(
            "包含 8 个 Python 脚本和 3 套本地模板，已在 Windows 11 验证，拍下后按平台规则发送。",
            "ecommerce_listing",
        )
        self.assertTrue(rep.passed, f"Unexpected failure: {rep.blocking_reasons}")
        plugin_mods = {p["module"] for p in rep.plugins}
        self.assertIn("writehub.compliance_guard", plugin_mods)
        self.assertIn("writehub.conversion_engine", plugin_mods)
        self.assertIn("writehub.span_lock", plugin_mods)
        self.assertIn("writehub.script_bridge", plugin_mods)

        san = audit_repo_sanitization(_REPO_ROOT)
        self.assertTrue(san["passed"], f"Sanitization findings: {san['findings']}")

        track08_files = [
            _REPO_ROOT / "writehub" / "compliance_guard.py",
            _REPO_ROOT / "writehub" / "conversion_engine.py",
            _REPO_ROOT / "writehub" / "span_lock.py",
            _REPO_ROOT / "writehub" / "script_bridge.py",
            _REPO_ROOT / "packs" / "ad_law_cn.json",
            _REPO_ROOT / "packs" / "conversion_cro.json",
            _REPO_ROOT / "packs" / "drama_vertical.json",
            _REPO_ROOT / "packs" / "short_video_spoken.json",
            _REPO_ROOT / "tests" / "test_compliance_conversion_span.py",
        ]
        for fp in track08_files:
            txt = fp.read_text(encoding="utf-8")
            self.assertNotIn("\u00b7", txt, f"U+00B7 found in {fp}")
            self.assertNotIn("\u30fb", txt, f"U+30FB found in {fp}")


if __name__ == "__main__":
    unittest.main()
