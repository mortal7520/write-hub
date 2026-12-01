"""Unit tests for Track 09 reserved WriteHub modules and rule packs."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from writehub import auditor, contracts, editorial_council, rule_engine, sanitize_audit, stylometry_v2, voice_dna


def _clean_female_fiction_sample() -> str:
    return (
        "# 第三章 雨停后的药盒\n\n"
        "走廊尽头的日光灯管嗡嗡作响，灯罩边缘积着一层细灰。\n"
        "林晚把撕开半边的铝箔药板搁回桌面，指腹触到杯壁外凝出的水珠，凉得指节发木。窗外的梧桐叶子还往下滴着隔夜雨，"
        "敲在铁皮雨棚上啪嗒两声。过了很久，里屋传出轮椅刹车的轻响。\n"
        "“药在第二格。”她没抬头，手指顺着桌沿抹平了收据折角。\n"
        "门缝里透进一丝陈旧的樟脑味，桌上的电子表跳到七点零三分，她拎起玄关那把坏了伞骨的折叠伞出了门。"
    )


def _clean_en_landing_sample() -> str:
    return (
        "# Clear Local Checkpoints Before Deploying\n\n"
        "WriteHub validates draft files offline before you ship a commit or release archive.\n"
        "You keep exact prices such as $29.00, CLI flags like `writehub audit`, and build numbers unchanged while cutting filler phrasing.\n"
        "Teams review blind rubric scores from four separate lenses instead of trusting a single pass.\n"
        "Pick two candidate drafts, run the verifier, and merge the stronger file."
    )


def _clean_security_report_sample() -> str:
    return (
        "# IDOR on Order Invoice Export Endpoint\n\n"
        "Summary: Authenticated user A can read PDF invoices owned by user B by incrementing `invoice_id`.\n"
        "Proof of Concept:\n"
        "1. Authenticate as account A and send GET https://example.test/api/v1/invoices/1042.\n"
        "2. Change `1042` to `1041`; HTTP 200 returns account B billing address.\n"
        "Remediation: Enforce ownership check comparing session user ID against `invoice.owner_id` before rendering."
    )


class TestPluginDiscoveryAndUnifiedAudit(unittest.TestCase):
    def test_discover_plugins_loads_track09_modules(self) -> None:
        caps = {c.module: c for c in contracts.discover_plugins()}
        for mod in ("writehub.stylometry_v2", "writehub.voice_dna", "writehub.editorial_council"):
            self.assertIn(mod, caps)
            self.assertTrue(caps[mod].loaded, f"Expected {mod} loaded, got error={caps[mod].error}")
            self.assertEqual(caps[mod].entrypoint, "run_plugin_audit")

    def test_unified_audit_zero_false_positives_across_clean_domains(self) -> None:
        samples = [
            ("novel_female", _clean_female_fiction_sample()),
            ("overseas_en_copy", _clean_en_landing_sample()),
            ("tech_security_report", _clean_security_report_sample()),
            ("general_prose_biz", "Q4 launch readiness stands at 92% with 3 open QA tickets tracked in GitHub."),
            ("ecommerce_listing", "纯手工棉麻围巾，长度180厘米，克重210克，冷水轻柔手洗即可。"),
        ]
        for dom_id, txt in samples:
            rep = auditor.run_unified_audit(txt, dom_id)
            self.assertTrue(rep.passed, f"Clean sample failed on {dom_id}: {rep.blocking_reasons}")
            plugin_mods = {p["module"] for p in rep.plugins}
            self.assertIn("writehub.stylometry_v2", plugin_mods)
            self.assertIn("writehub.voice_dna", plugin_mods)
            self.assertIn("writehub.editorial_council", plugin_mods)


class TestStylometryV2(unittest.TestCase):
    def test_protected_spans_exempt_from_stylometry_flags(self) -> None:
        code_and_quote = (
            "```python\n"
            "# seamlesly delve tapestry 不是A而是B 不是C而是D 不是E而是F\n"
            "```\n\n"
            "> 不是工作而是生活。并不是失败而是重来。与其说等待不如说逃避。\n\n"
            "她把茶杯放在桌角，转身关上了门。"
        )
        res = stylometry_v2.analyze_stylometry_v2(code_and_quote, domain_id="novel_female")
        self.assertEqual(res["metrics"]["contrast_cluster_count"], 0)
        self.assertTrue(res["passed"])

    def test_chinese_compound_de_nouns_not_flagged_as_adverbs(self) -> None:
        txt = (
            "雪地很厚。他在原地站了半晌，看了眼潮湿的地面，又拐回常去的工地旁。"
            "当地的老住户指着空地边那块土地说，这地方早年是林地，旁边留有余地。"
            "她踩在草地上没作声，沙地尽头只剩几棵树。" * 4
        )
        res = stylometry_v2.analyze_stylometry_v2(txt, domain_id="novel_female")
        self.assertEqual(res["metrics"]["de_adverb_count"], 0)

    def test_detects_uniform_rhythm_contrast_cluster_and_reflection_tail(self) -> None:
        flat_sent = "她站在窗边看着冷冷的街头。"
        slop = (
            "\n".join([flat_sent for _ in range(16)])
            + "\n"
            + "这并不是一次普通的告别，而是彻底切断过去。那并不是沉默，而是隐忍。\n"
            + "不是她不想回头，而是她早就明白前路无光。并非他狠心，而是现实逼人。\n"
            + "归根结底，或许人生总要学会独自前行，时间教会了我们沉默。"
        )
        res = stylometry_v2.analyze_stylometry_v2(slop, domain_id="novel_female", context={"author_model": "claude"})
        rule_ids = {f["rule_id"] for f in res["findings"]}
        self.assertIn("stylometry-flat-sentence-rhythm", rule_ids)
        self.assertIn("stylometry-contrast-symmetry-cluster", rule_ids)
        self.assertIn("qud-unearned-reflection-tail", rule_ids)
        self.assertIn("model_calibration", res["metrics"])
        self.assertEqual(res["metrics"]["model_calibration"]["author_model"], "claude")
        self.assertEqual(res["diagnosis"]["diagnosis"], "A_REBUILD")

    def test_single_contrast_pair_not_flagged(self) -> None:
        txt = "这钥匙不是门房老周送来的，而是物业上个月换锁后统一塞进信箱的。"
        res = stylometry_v2.analyze_stylometry_v2(txt, domain_id="novel_female")
        rule_ids = {f["rule_id"] for f in res["findings"]}
        self.assertNotIn("stylometry-contrast-symmetry-cluster", rule_ids)

    def test_english_ai_cliches_flagged_while_clinical_exempt(self) -> None:
        hype = (
            "We delve into a rich tapestry to elevate your workflow seamlessly. "
            "It's not just a tool, it's a revolution. More than just software, it is a testament to speed. "
        ) * 6
        res_landing = stylometry_v2.analyze_stylometry_v2(hype, domain_id="overseas_en_copy", context={"author_model": "gpt"})
        rule_ids = {f["rule_id"] for f in res_landing["findings"]}
        self.assertIn("stylometry-en-ai-cliche", rule_ids)
        self.assertIn("stylometry-en-contrast-cluster", rule_ids)

        clinical = stylometry_v2.analyze_stylometry_v2(_clean_security_report_sample(), domain_id="tech_security_report")
        self.assertTrue(clinical["passed"])
        self.assertEqual(clinical["findings"], [])

    def test_classify_diagnosis_tiers(self) -> None:
        self.assertEqual(stylometry_v2.classify_diagnosis([], {}, "fiction_angst")["diagnosis"], "PASS")
        self.assertEqual(
            stylometry_v2.classify_diagnosis([{"severity": "advisory"}], {}, "fiction_angst")["diagnosis"],
            "C_MICRO_EDIT",
        )
        self.assertEqual(
            stylometry_v2.classify_diagnosis([{"severity": "review_required"}], {"sentence_count": 10, "sentence_cv": 0.45}, "fiction_angst")["diagnosis"],
            "B_PROTECT_VOICE_TRIM",
        )
        self.assertEqual(
            stylometry_v2.classify_diagnosis(
                [{"severity": "blocking"}],
                {"sentence_count": 12, "sentence_cv": 0.15, "uniform_length_runs": 3},
                "fiction_angst",
            )["diagnosis"],
            "A_REBUILD",
        )

    def test_detects_nested_modifiers_and_half_quantifiers(self) -> None:
        txt = (
            "那张在北方潮湿冬天里褪了色的旧塑料薄膜背后的铁皮通知书在桌上卷着边。"
            "她眼神里透出一丝苦涩，指尖传来一抹冰凉，胸口涌上一缕失落，胃里泛起一阵酸意。"
        ) * 5
        res = stylometry_v2.analyze_stylometry_v2(txt, domain_id="novel_female", context={"author_model": "deepseek"})
        rids = {f["rule_id"] for f in res["findings"]}
        self.assertGreater(res["metrics"]["modifier_stacking_count"], 0)
        self.assertGreater(res["metrics"]["nested_modifier_count"], 0)
        self.assertIn("stylometry-modifier-stacking", rids)
        self.assertIn("stylometry-half-quantifier-cliche", rids)
        self.assertEqual(res["metrics"]["model_calibration"]["author_model"], "deepseek")

    def test_detects_disyllabic_padding_and_conjunction_stacking_in_nonfiction(self) -> None:
        txt = (
            "我们开展讨论并实施改革。随后进行评估并加以落实。此外进行复盘并予以推广。"
            "因此应当推进项目。所以必须紧盯目标。然而现实并不轻松。换言之进度受阻。"
            "不仅如此团队还要加班。与此同时成本上升。总而言之必须加紧修复问题。"
        ) * 4
        res = stylometry_v2.analyze_stylometry_v2(txt, domain_id="wechat_article", context={"author_model": "qwen"})
        rids = {f["rule_id"] for f in res["findings"]}
        self.assertIn("stylometry-disyllabic-padding", rids)
        self.assertIn("stylometry-conjunction-stacking", rids)
        self.assertIn("stylometry-flat-particle-deficit", rids)
        self.assertEqual(res["metrics"]["model_calibration"]["author_model"], "qwen")

    def test_english_passive_nominalization_and_monotony(self) -> None:
        para = (
            "The implementation of optimization was completed by engineering. "
            "The verification of configuration was performed by automation. "
        ) * 5
        txt = "\n".join([f"The system module section {i} guarantees validation of integration and stabilization." for i in range(8)]) + "\n" + para
        res = stylometry_v2.analyze_stylometry_v2(txt, domain_id="overseas_en_copy", context={"author_model": "gemini"})
        rids = {f["rule_id"] for f in res["findings"]}
        self.assertIn("qud-en-outline-monotony", rids)
        self.assertIn("stylometry-en-passive-overload", rids)
        self.assertIn("stylometry-en-nominalization-heavy", rids)

    def test_spoken_video_and_drama_exempt_from_literary_stylometry(self) -> None:
        spoken = "兄弟们看好了！第一步拧松这里，第二步拔掉插头，第三步插紧新线。" * 10
        res = stylometry_v2.analyze_stylometry_v2(spoken, domain_id="short_video_script")
        self.assertTrue(res["passed"])
        self.assertEqual(res["findings"], [])


class TestVoiceDNAAndSpanLock(unittest.TestCase):
    def test_extract_voice_dna_metrics(self) -> None:
        profile = voice_dna.extract_voice_dna([_clean_female_fiction_sample()], profile_name="quiet_angst", domain_id="novel_female")
        self.assertEqual(profile["profile_name"], "quiet_angst")
        self.assertEqual(profile["sample_count"], 1)
        self.assertGreater(profile["sentence_mean"], 5.0)
        self.assertGreater(profile["dialogue_ratio"], 0.0)
        self.assertTrue(profile["signature_terms"])

    def test_voice_dissolver_blocks_mutated_hard_anchors(self) -> None:
        original = (
            "查看文档 https://example.org/docs 了解更多，当前版本 v2.4.1 定价 ¥199。\n"
            "他低声说：“明天上午十点老地方见，千万别迟到。”\n"
            "产品编号 SKU-ALPHA-09 保持不变。"
        )
        intact = (
            "详看说明 https://example.org/docs ，版本为 v2.4.1 ，价格仍为 ¥199。\n"
            "他轻声道：“明天上午十点老地方见，千万别迟到。”\n"
            "编号 SKU-ALPHA-09 无改动。"
        )
        ok = voice_dna.audit_voice_dna(
            intact,
            domain_id="ecommerce_listing",
            original_text=original,
            extra_anchors=("SKU-ALPHA-09",),
        )
        self.assertTrue(ok["passed"])
        self.assertEqual(ok["findings"], [])

        mutated = (
            "详看说明 https://example.org/other ，版本为 v3.0.0 ，价格仅为 ¥99。\n"
            "他轻声道：“改天再联系吧，今天先这样。”\n"
            "编号已经更换。"
        )
        bad = voice_dna.audit_voice_dna(
            mutated,
            domain_id="ecommerce_listing",
            original_text=original,
            extra_anchors=("SKU-ALPHA-09",),
        )
        self.assertFalse(bad["passed"])
        rule_ids = {f["rule_id"] for f in bad["findings"]}
        self.assertIn("voice-dissolver-anchor-mutated", rule_ids)
        self.assertIn("voice-dissolver-quote-mutated", rule_ids)

    def test_voice_drift_detection(self) -> None:
        exemplar = (
            "她没把伞撑开，只是攥紧伞柄走在屋檐阴影里。地砖积水映出路灯淡淡的黄光。"
            "我数着台阶往下走，鞋跟踩在湿石阶上几乎没有声音。他也没有再追出来。"
        )
        profile = voice_dna.extract_voice_dna([exemplar], profile_name="quiet_first_person", domain_id="novel_female")
        drifted = (
            "“天啊！快看这个爆炸消息！！！”\n"
            "“真的吗？！太厉害了吧！”\n"
            "“快点冲啊！绝对不能错过这次奇迹！一定要转发给所有人！”\n"
            "“太震撼了！你们都看见了吗？！”"
        ) * 2
        rep = voice_dna.audit_voice_dna(drifted, domain_id="novel_female", voice_profile=profile, max_drift=20.0)
        self.assertIn("drift", rep["metrics"])
        self.assertGreater(rep["metrics"]["drift"]["drift_score"], 20.0)
        self.assertTrue(any(f["rule_id"] == "voice-dna-cadence-drift" for f in rep["findings"]))

    def test_build_protected_spans_captures_code_url_number_quote_and_custom_anchors(self) -> None:
        sample = (
            "# Title Anchor\n\n"
            "Call `writehub audit` at https://example.dev/spec for v1.2.0 ($49.00, 99.5%).\n"
            "She whispered: \"Keep PROP-007 locked.\"\n"
            "```python\nprint(123)\n```\n"
        )
        spans = voice_dna.build_protected_spans(sample, extra_anchors=("PROP-007",))
        kinds = {s["kind"] for s in spans}
        for k in ("heading", "inline_code", "url", "number_anchor", "quote", "fenced_code", "extra_anchor"):
            self.assertIn(k, kinds)

    def test_voice_dna_multi_sample_extraction_and_context_exemplars(self) -> None:
        s1 = "我把旧钥匙丢进铁皮盒里，咔哒一声锁好。外头起风了。"
        s2 = "我蹲在门槛边系鞋带，没抬头看他。走廊灯闪了两下灭了。"
        profile = voice_dna.extract_voice_dna([s1, s2], profile_name="quiet_2sample", domain_id="novel_female")
        self.assertEqual(profile["sample_count"], 2)
        plug = voice_dna.run_plugin_audit(s1, "novel_female", {"exemplars": [s1, s2]})
        self.assertTrue(plug["passed"])
        self.assertIn("drift", plug["metrics"])
        self.assertGreater(plug["metrics"]["drift"]["voice_fit_score"], 75.0)


class TestEditorialCouncil(unittest.TestCase):
    def test_rubrics_cover_all_domains_with_four_personas(self) -> None:
        for dom in ("novel_female", "novel_male", "drama_vertical", "wechat_article", "overseas_en_copy", "tech_security_report"):
            rubric = editorial_council.build_council_rubric(dom)
            self.assertEqual(len(rubric["personas"]), 4)
            self.assertEqual(len({p["id"] for p in rubric["personas"]}), 4)

    def test_cold_read_panel_validates_quotes_and_mines_disagreements(self) -> None:
        draft = _clean_female_fiction_sample()
        panel = {
            "reviews": [
                {"persona": "emotional_subtext_reader", "score": 9.0, "verdict": "PASS", "quotes": ["药在第二格"], "weaknesses": ["节奏偏慢"]},
                {"persona": "serial_retention_reader", "score": 6.5, "verdict": "REVISE", "quotes": ["敲在铁皮雨棚上啪嗒两声"], "weaknesses": ["钩子力度偏弱"]},
                {"persona": "acoustic_cadence_editor", "score": 8.5, "verdict": "PASS", "quotes": ["手指顺着桌沿抹平了收据折角"], "weaknesses": ["尾句可再压短"]},
                {"persona": "hostile_continuity_auditor", "score": 8.2, "verdict": "PASS", "quotes": ["七点零三分"], "weaknesses": ["未交代伞骨为何坏"]},
            ]
        }
        rep = editorial_council.validate_cold_read_panel(panel, draft)
        self.assertTrue(rep["passed"])
        self.assertEqual(rep["quote_verified_count"], 4)
        types = {d["type"] for d in rep["disagreements"]}
        self.assertIn("score_spread", types)
        self.assertIn("verdict_split", types)

        bad_panel = {
            "reviews": [
                {"persona": "emotional_subtext_reader", "score": 9.5, "verdict": "PASS", "quotes": ["这段台词原文根本不存在"], "notes": "masterpiece"},
                {"persona": "emotional_subtext_reader", "score": 9.0, "verdict": "PASS", "quotes": []},
            ]
        }
        bad = editorial_council.validate_cold_read_panel(bad_panel, draft)
        self.assertFalse(bad["passed"])
        rids = {f["rule_id"] for f in bad["findings"]}
        self.assertIn("council-insufficient-personas", rids)
        self.assertIn("council-duplicate-persona", rids)
        self.assertIn("hallucinated-review-quote", rids)
        self.assertIn("council-empty-sycophancy", rids)

    def test_eco_gate_blocks_self_certification_and_same_family(self) -> None:
        self_cert = editorial_council.evaluate_eco_gate("agent-claude-1", "agent-claude-1")
        self.assertFalse(self_cert["passed"])
        self.assertEqual(self_cert["findings"][0]["rule_id"], "eco-self-certification-forbidden")

        same_fam = editorial_council.evaluate_eco_gate(
            "claude-opus",
            "claude-sonnet",
            require_cross_family=True,
        )
        self.assertFalse(same_fam["passed"])
        self.assertEqual(same_fam["findings"][0]["rule_id"], "eco-same-family-critic")

        cross = editorial_council.evaluate_eco_gate(
            "gemini-writer",
            "claude-critic",
            orchestrator_id="gpt-orchestrator",
            require_cross_family=True,
        )
        self.assertTrue(cross["passed"])
        self.assertTrue(cross["cross_family"])

    def test_need_tag_publish_gate_and_elo_ranking(self) -> None:
        draft = "We achieved [NEED: exact P99 latency benchmark] in Q3 rollout."
        soft = editorial_council.run_editorial_council(draft, domain_id="overseas_en_copy", context={"publish_gate": False})
        self.assertTrue(soft["passed"])
        self.assertEqual(len(soft["need_tags"]), 1)
        self.assertEqual(soft["findings"][0]["severity"], "review_required")

        strict = editorial_council.run_editorial_council(draft, domain_id="overseas_en_copy", context={"publish_gate": True})
        self.assertFalse(strict["passed"])
        self.assertEqual(strict["findings"][0]["severity"], "blocking")

        elo = editorial_council.rank_candidates_elo(
            [
                {"a": "draft_v2", "b": "draft_v1", "winner": "a"},
                {"a": "draft_v2", "b": "draft_v3", "winner": "a"},
                {"a": "draft_v1", "b": "draft_v3", "winner": "draw"},
            ]
        )
        self.assertEqual(elo[0]["candidate_id"], "draft_v2")
        self.assertGreater(elo[0]["rating"], elo[1]["rating"])

    def test_elo_handles_draws_and_upset_gains(self) -> None:
        elo = editorial_council.rank_candidates_elo(
            [
                {"a": "strong", "b": "underdog", "winner": "a"},
                {"a": "strong", "b": "underdog", "winner": "a"},
                {"a": "underdog", "b": "strong", "score_a": 9.2, "score_b": 7.5},
            ]
        )
        ratings = {row["candidate_id"]: row for row in elo}
        self.assertEqual(ratings["strong"]["wins"], 2)
        self.assertEqual(ratings["underdog"]["wins"], 1)
        self.assertEqual(sum(r["rating"] for r in elo), 3000.0)

    def test_council_diagnose_revision_tier_branches(self) -> None:
        self.assertEqual(editorial_council.diagnose_revision_tier([], {})["diagnosis"], "PASS")
        self.assertEqual(
            editorial_council.diagnose_revision_tier([{"severity": "advisory"}], {})["diagnosis"],
            "C_MICRO_EDIT",
        )
        self.assertEqual(
            editorial_council.diagnose_revision_tier(
                [{"severity": "blocking"}],
                {"disagreements_count": 1, "need_tags_count": 0},
            )["diagnosis"],
            "A_REBUILD",
        )

    def test_council_integrated_with_panel_and_eco_in_plugin_audit(self) -> None:
        draft = _clean_female_fiction_sample()
        res = editorial_council.run_plugin_audit(
            draft,
            "novel_female",
            {
                "producer_id": "gemini-writer",
                "critic_id": "gemini-critic",
                "require_cross_family": True,
            },
        )
        self.assertFalse(res["passed"])
        self.assertEqual(res["findings"][0]["rule_id"], "eco-same-family-critic")


class TestRulePacksAndSanitization(unittest.TestCase):
    def test_novel_female_and_literary_packs_load_and_catch_tells(self) -> None:
        melodrama = "他薄唇轻启，猩红着眼眶说道，其实她心里早明白这一场相遇教会了她归根结底，我们都在原地打转。"
        rep = rule_engine.lint_text(melodrama, "novel_female", packs_dir=ROOT / "packs")
        self.assertFalse(rep.passed)
        rids = {f.rule_id for f in rep.findings}
        self.assertIn("female-subtext-over-explain", rids)
        self.assertIn("female-ceo-melodrama-cliche", rids)
        self.assertIn("lit-reflection-tail-filler", rids)

        clinical = rule_engine.lint_text(_clean_security_report_sample(), "tech_security_report", packs_dir=ROOT / "packs")
        self.assertTrue(clinical.passed)
        self.assertEqual(clinical.findings, [])

    def test_literary_editorial_pack_catches_translationese_and_passive_nouns(self) -> None:
        draft = (
            "一种难以言喻的孤独涌上心头，仿佛被什么抽空了一样，空气仿佛凝固了。"
            "沟通的缺失导致了误解，冷漠的存在使得两人越走越远。"
        ) * 2
        rep = rule_engine.lint_text(draft, "novel_female", packs_dir=ROOT / "packs")
        rids = {f.rule_id for f in rep.findings}
        self.assertIn("lit-translationese-connective", rids)
        self.assertIn("lit-passive-noun-bloat", rids)

    def test_pack_exempt_registers_isolate_formal_and_script_domains(self) -> None:
        text_with_lit_tells = "空气仿佛凝固了，薄唇轻启，其实他心里早明白归根结底，我们都在告别。"
        script_rep = rule_engine.lint_text(
            text_with_lit_tells,
            "general_prose_biz",
            packs_dir=ROOT / "packs",
            extra_packs=("literary_editorial", "novel_female"),
        )
        rids = {f.rule_id for f in script_rep.findings}
        self.assertNotIn("female-ceo-melodrama-cliche", rids)
        self.assertNotIn("lit-reflection-tail-filler", rids)

    def test_repo_sanitization_clean_after_track09_additions(self) -> None:
        res = sanitize_audit.audit_repo_sanitization(ROOT)
        self.assertTrue(res["passed"], f"Sanitization findings: {res['findings']}")
        for rel in (
            "writehub/stylometry_v2.py",
            "writehub/voice_dna.py",
            "writehub/editorial_council.py",
            "packs/novel_female.json",
            "packs/literary_editorial.json",
            "tests/test_stylometry_voice_council.py",
        ):
            raw = (ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn("\u00b7", raw, f"Found middle dot in {rel}")


if __name__ == "__main__":
    unittest.main()
