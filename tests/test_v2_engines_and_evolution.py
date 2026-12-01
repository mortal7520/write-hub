"""Comprehensive unit & integration tests for WriteHub v2.0.0 engines and interfaces."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from scripts.sync_clients import merge_claude_settings_hooks
from writehub.auditor import run_unified_audit
from writehub.claim_graph import build_claim_evidence_graph
from writehub.cli import main as cli_main
from writehub.copy_arena import audit_funnel_completeness, compile_copy_funnel, rank_copy_variants
from writehub.degeneration_guard import audit_degeneration
from writehub.hooks import run_hook
from writehub.http_server import create_http_server
from writehub.hud import render_hud
from writehub.longform_planner import WEBNOVEL_SUBGENRES, plan_longform_document
from writehub.mcp_server import handle_jsonrpc_request, list_mcp_tools
from writehub.polisher import (
    compose_everyday_blueprint,
    extract_structural_invariants,
    normalize_cjk_typography,
    polish_text,
    verify_invariants_preserved,
)
from writehub.preference_learner import ingest_anchor_wheel_edits, learn_from_edit_diff, retrieve_cipher_preferences
from writehub.recipes import get_recipe, list_recipes, search_recipes
from writehub.store import WriteHubStore
from writehub.stylometry_v2 import analyze_stylometry_v2
from writehub.translationese_guard import audit_translationese


class V2EnginesAndEvolutionTests(unittest.TestCase):
    def test_01_degeneration_guard_traces_loops_and_acronyms(self) -> None:
        bad = (
            "第1章 夜雨\n"
            "<thinking>check beat</thinking>\n"
            "他走进门。\u200b此处待补。\n"
            "他在走廊里盯着终端屏幕看了三分钟。\n"
            "他在走廊里盯着终端屏幕看了三分钟。\n"
            "他在走廊里盯着终端屏幕看了三分钟。\n"
            "窗外下着雨"
        )
        rep = audit_degeneration(bad, "novel_male")
        ids = {f["rule_id"] for f in rep["findings"]}
        self.assertFalse(rep["passed"])
        self.assertIn("degen-zero-width-char", ids)
        self.assertIn("degen-reasoning-trace-leak", ids)
        self.assertIn("degen-placeholder-stub", ids)
        self.assertIn("degen-verbatim-loop", ids)
        self.assertIn("degen-eof-truncation", ids)

        # Acronym/unit false-positive immunity (VIP / 3cm / iPhone must NOT trigger censored-pinyin)
        clean_technical = "请携带 VIP 卡入场，机身厚度 3cm，兼容 iPhone 16 Pro。"
        fp_rep = audit_degeneration(clean_technical, "everyday_writing")
        fp_ids = {f["rule_id"] for f in fp_rep["findings"]}
        self.assertNotIn("degen-censored-pinyin", fp_ids)

        # Real censored pinyin evasion IS caught
        censored = "对方在暗巷实施了sha人并试图掩盖shi体。"
        cen_rep = audit_degeneration(censored, "novel_male")
        cen_ids = {f["rule_id"] for f in cen_rep["findings"]}
        self.assertIn("degen-censored-pinyin", cen_ids)

        # Quoted dialogue naming a word inside sci-fi narration vs plain narration meta-term
        meta_narration = "他在这一节思考，为什么作者在细纲里把主角写得这么被动。"
        meta_rep = audit_degeneration(meta_narration, "novel_male")
        meta_ids = {f["rule_id"] for f in meta_rep["findings"]}
        self.assertIn("degen-meta-tier1-leak", meta_ids)

    def test_02_translationese_guard_chains_and_formal_exemptions(self) -> None:
        heavy = (
            "我们需要对一个在分布式系统中非常关键的核心模块的稳定性进行的复杂评估处理，并且进行了一定的排查。\n"
            "这一方案被多个海外基础设施研发团队所广泛采用。\n"
            "需要特别说明的是，上述结论并不能完全适用于所有情景。"
        )
        rep = audit_translationese(heavy, "wechat_article")
        ids = {f["rule_id"] for f in rep["findings"]}
        self.assertIn("translationese-de-chain", ids)
        self.assertIn("translationese-light-verb-pad", ids)
        self.assertIn("translationese-double-passive", ids)
        self.assertIn("over-defensive-disclaimer", ids)

        # Technical compound & formal exemptions must pass cleanly
        formal = (
            "我们对系统核心组件的高可用的可观测性的稳定性进行了验证，"
            "按应急预案进行安全评估并予以处置，其余异常路径进行单元测试。"
        )
        formal_rep = audit_translationese(formal, "tech_security_report")
        formal_ids = {f["rule_id"] for f in formal_rep["findings"]}
        self.assertNotIn("translationese-light-verb-pad", formal_ids)

    def test_03_polisher_byte_identical_invariants_and_all_five_modes(self) -> None:
        doc = (
            "---\ntitle: \"Release Notes\"\nversion: \"2.0.0\"\n---\n\n"
            "# Overview Section\n\n"
            "Reference spec: https://en.wikipedia.org/wiki/Markdown_(markup_language) for markup syntax.\n\n"
            "| Metric | Value |\n| --- | --- |\n| Speed | 12ms |\n\n"
            "````markdown\n"
            "```python\n"
            "code = 'keep\u00b7exact'\n"
            "print('值得注意的是，这里不应被删改')\n"
            "```\n"
            "````\n\n"
            "行内代码 ``keep`backtick`\u00b7intact`` 必须原封不动。\n\n"
            "值得注意的是，总而言之这一步能赋能团队\u00b7提升 20% 效率。\n"
        )
        before_inv = extract_structural_invariants(doc)
        self.assertEqual(len(before_inv["frontmatter"]), 1)
        self.assertEqual(len(before_inv["fenced_code"]), 1)
        self.assertGreaterEqual(len(before_inv["inline_code"]), 1)
        self.assertGreaterEqual(len(before_inv["urls"]), 1)
        self.assertGreaterEqual(len(before_inv["tables"]), 1)

        for mode in ("subtle", "balanced", "full", "voice-match", "formal-safe"):
            res = polish_text(doc, domain_id="open_source_launch", mode=mode)
            self.assertTrue(res["invariants_verified"], f"Mode {mode} broke structural invariants")
            check = verify_invariants_preserved(doc, res["polished_text"])
            self.assertTrue(check["passed"], check)
            self.assertIn("keep\u00b7exact", res["polished_text"])
            self.assertIn("``keep`backtick`\u00b7intact``", res["polished_text"])
            self.assertIn("Markdown_(markup_language)", res["polished_text"])

        full_res = polish_text(doc, domain_id="wechat_article", mode="full")
        self.assertNotIn("总而言之", full_res["polished_text"])
        self.assertNotIn("赋能团队\u00b7提升", full_res["polished_text"])

        # Formal domain shields balanced mode by downgrading to formal-safe
        formal_doc = "根据合同条款规定，本协议用于双方权利义务的界定，值得注意的是各方应按约履约。"
        formal_res = polish_text(formal_doc, domain_id="general_prose_biz", mode="balanced")
        self.assertEqual(formal_res["mode"], "formal-safe")
        self.assertIn("值得注意的是", formal_res["polished_text"])

        # CJK typography spacing & middle-dot normalization
        cjk = normalize_cjk_typography("发布WriteHub2.0版本，甲\u00b7乙双方确认。")
        self.assertIn("发布 WriteHub2.0 版本", cjk["text"])
        self.assertNotIn("\u00b7", cjk["text"])

    def test_04_compose_everyday_blueprint_recipients_and_intents(self) -> None:
        bp = compose_everyday_blueprint(
            "这周排期已满，想礼貌推掉对方临时加的需求",
            recipient="client",
            key_points="核心接口还在回归;下周三可重启评审",
        )
        self.assertEqual(bp["domain_id"], "everyday_writing")
        self.assertEqual(bp["recipient"], "client")
        self.assertEqual(bp["intent"], "say_no_gracefully")
        self.assertGreaterEqual(len(bp["beats"]), 3)
        self.assertEqual(len(bp["key_points_locked"]), 2)

    def test_05_preference_learner_prelude_cipher_and_anchor_wheel(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = WriteHubStore(Path(tmp) / "wh.db")
            before = "综上所述，我们需要赋能基础设施——并且进行全面升级。\n此外，请大家知悉。"
            after = "我们本周完成核心网关升级，接口耗时降至 12ms。"

            for _ in range(3):
                # Force unique hunk hashes via unique source tag check? No: store skips duplicate hash!
                # First test exact duplicate idempotency:
                pass

            first = learn_from_edit_diff(before, after, domain_id="everyday_writing", store=store, hunk_sha256="hunk_1")
            self.assertFalse(first["duplicate_skipped"])
            self.assertGreaterEqual(len(first["extracted_rules"]), 1)

            dup = learn_from_edit_diff(before, after, domain_id="everyday_writing", store=store, hunk_sha256="hunk_1")
            self.assertTrue(dup["duplicate_skipped"])

            # 2 more distinct edit events with similar pattern promote rule speculative -> observed -> verified
            learn_from_edit_diff(before, after, domain_id="everyday_writing", store=store, hunk_sha256="hunk_2")
            learn_from_edit_diff(before, after, domain_id="everyday_writing", store=store, hunk_sha256="hunk_3")
            verified = store.list_learned_rules(domain_id="everyday_writing", min_tier="verified")
            self.assertGreaterEqual(len(verified), 1)
            self.assertEqual(verified[0]["trust_tier"], "verified")

            retrieved = retrieve_cipher_preferences("everyday_writing", store=store)
            self.assertGreaterEqual(retrieved["learned_rules_count"], 1)
            self.assertGreaterEqual(len(retrieved["learned_rules"]), 1)

            # AnchorWheel RECENT_USER_EDITS.md ingestion + duplicate idempotency
            aw_md = Path(tmp) / "RECENT_USER_EDITS.md"
            aw_md.write_text(
                "## Edit 1\n"
                "```diff\n"
                "--- a/draft.md\n"
                "+++ b/draft.md\n"
                "-总而言之，我们需要对此加以探讨——从而赋能未来。\n"
                "+本周完成并发限流改造，P99 降到 18ms。\n"
                "```\n",
                encoding="utf-8",
            )
            r1 = ingest_anchor_wheel_edits(edit_history_path=aw_md, domain_id="tech_security_report", store=store)
            self.assertTrue(r1["found"])
            self.assertEqual(r1["new_events"], 1)
            r2 = ingest_anchor_wheel_edits(edit_history_path=aw_md, domain_id="tech_security_report", store=store)
            self.assertEqual(r2["new_events"], 0)
            self.assertEqual(r2["skipped_duplicates"], 1)

    def test_06_claim_graph_safe_factscore_alignment(self) -> None:
        evidence = "v2.0.0 runs locally with 24 tests in 12ms across 11 modules. Cost is $0."
        draft = (
            "WriteHub v2.0.0 passes 24 tests in 12ms.\n"
            "Wait time is only 5ms across 99 modules.\n"
            "Local CLI tools simplify workflow control."
        )
        cg = build_claim_evidence_graph(draft, evidence_text=evidence, strict_provenance=True)
        self.assertGreaterEqual(cg["supported_count"], 1)
        self.assertGreaterEqual(cg["contradicted_count"] + cg["unverified_count"], 1)
        self.assertIn("factuality_precision", cg)
        self.assertIn("factuality_recall", cg)
        self.assertIn("factuality_f1", cg)
        self.assertFalse(cg["passed"])

    def test_07_longform_planner_storm_agentwrite_and_22_subgenres(self) -> None:
        self.assertEqual(len(WEBNOVEL_SUBGENRES), 22)
        for target in (1500, 4321, 8000):
            plan = plan_longform_document(
                "写一篇关于零依赖多代理写作系统的深度架构长文",
                domain_id="wechat_article",
                target_words=target,
                evidence_text="port 5292 SQLite WAL 11 plugins",
            )
            self.assertEqual(sum(s["word_budget"] for s in plan["sections"]), target)
            self.assertGreaterEqual(len(plan["perspectives"]), 3)
            self.assertIn("webnovel_subgenres_available", plan)
        novel_plan = plan_longform_document("都市冷冽系统文大纲", domain_id="novel_male", target_words=5000)
        self.assertEqual(len(novel_plan["webnovel_subgenres_available"]), 22)

    def test_08_copy_arena_funnel_14_modules_and_bradley_terry(self) -> None:
        funnel = compile_copy_funnel(
            "Zero-dependency local markdown sanitizer CLI",
            evidence_text="Python 3.10+ stdlib only, MIT license, exits 0 on pass",
            awareness_stage="solution_aware",
            target_channel="ecommerce_listing",
        )
        self.assertEqual(len(funnel["visual_5slide_deck"]), 5)
        self.assertEqual(len(funnel["funnel_modules"]), 14)

        v_bad = "全网最低！第一品牌绝绝子神器！错过后悔一生！闭眼入！"
        v_good = "实拍发货清单：基于 Python 3.10 标准库零依赖运行，MIT 开源，不适配旧版 2.7，仅发源码包不含代部署。"
        arena = rank_copy_variants(
            [v_bad, v_good],
            domain_id="ecommerce_listing",
            evidence_text="Python 3.10 标准库零依赖 MIT 开源 不适配旧版 2.7",
        )
        self.assertEqual(arena["winner_index"], 1)
        self.assertEqual(len(arena["pairwise_matches"]), 1)
        self.assertIn("reasoning_chain", arena["pairwise_matches"][0])

        long_no_boundary = (
            "这套整理好的自动化脚本集合提供批量处理模板、多平台导出预设以及命令行批处理配置文件，"
            "能够明显提升日常工作流的整理速度与输出稳定性，今天下单立刻自动发货，附带完整图文安装手册与常见故障排查清单，"
            "支持命令行一键批量运行并输出格式化审计报告，欢迎各位开发者和内容团队直接拍下下载体验完整流程。"
        )
        comp = audit_funnel_completeness(long_no_boundary, "ecommerce_listing")
        self.assertTrue(comp["passed"])
        self.assertTrue(any(f["rule_id"] == "funnel-missing-scope-boundary" for f in comp["findings"]))

        with_boundary = long_no_boundary + " 适合 Windows 本地命令行用户，不适合移动端零基础读者，包含基础源码，注意事项见仓库文档。"
        comp_ok = audit_funnel_completeness(with_boundary, "ecommerce_listing")
        self.assertEqual(comp_ok["findings"], [])

    def test_09_stylometry_edit_mode_and_auditor_surgical_brief(self) -> None:
        src = "我们在本地做了一次实验。实验记录了十二个步骤。结果比预期快，而且流程很短。"
        edited = "本地实证测量记录了核心指标变化并归档关键结论。"
        sty = analyze_stylometry_v2(edited, domain_id="wechat_article", context={"source_text": src, "edit_mode": True})
        self.assertEqual(sty["metrics"]["footprinting_mode"], "edit")
        self.assertIn("lexical_density", sty["metrics"])
        self.assertIn("char_entropy", sty["metrics"])
        self.assertIn("lexical_density_delta", sty["metrics"])

        rep = run_unified_audit(
            "需要特别说明的是，上述结论并不能完全代表全部场景。<thinking>leak</thinking>",
            domain_id="wechat_article",
            evidence_text="v2.0.0 port 5292",
        )
        self.assertGreaterEqual(len(rep.plugins), 11)
        self.assertGreaterEqual(rep.defensive_count, 1)
        self.assertTrue(len(rep.writer_surgical_brief) <= 5)

    def test_10_store_fts5_bm25_lineage_otlp_and_24_recipes(self) -> None:
        recipes = list_recipes()
        self.assertEqual(len(recipes), 24)
        self.assertIsNotNone(get_recipe("everyday-quick-reply"))
        self.assertGreaterEqual(len(search_recipes("reply")), 1)

        with tempfile.TemporaryDirectory() as tmp:
            store = WriteHubStore(Path(tmp) / "wh_v2.db")
            m1 = store.upsert_memory(
                slug="tone-policy-v1",
                kind="style_decision",
                domain_id="everyday_writing",
                title="Avoid stiff honorifics",
                body="Keep peer emails concise without robotic preamble.",
                trust_tier="observed",
            )
            self.assertEqual(m1["slug"], "tone-policy-v1")

            m2 = store.upsert_memory(
                slug="tone-policy-v2",
                kind="style_decision",
                domain_id="everyday_writing",
                title="Direct lead first",
                body="Start peer emails with exact decision and port 5292 timing.",
                trust_tier="verified",
                supersedes_slug="tone-policy-v1",
            )
            self.assertEqual(m2["supersedes_slug"], "tone-policy-v1")

            active = store.list_memories(active_only=True)
            self.assertEqual([m["slug"] for m in active], ["tone-policy-v2"])

            hits = store.search_memories("port 5292 emails")
            self.assertGreaterEqual(len(hits), 1)
            self.assertEqual(hits[0]["slug"], "tone-policy-v2")

            vp = store.save_voice_profile(name="vp-concise", domain_id="everyday_writing", metrics={"sentence_cv": 0.45})
            self.assertEqual(vp["name"], "vp-concise")
            self.assertTrue(vp["profile_id"].startswith("vp_"))
            self.assertEqual(len(store.list_voice_profiles()), 1)

            store.record_otlp_span(
                name="writehub.http.polish",
                start_ns=1000,
                end_ns=5000,
                attributes={"gen_ai.operation.name": "polish", "writehub.domain_id": "everyday_writing"},
            )
            otlp = store.export_otlp_traces()
            self.assertEqual(otlp["resourceSpans"][0]["scopeSpans"][0]["spans"][0]["name"], "writehub.http.polish")

    def test_11_hooks_hud_cli_mcp_profiles_and_http_v2_endpoints(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = WriteHubStore(Path(tmp) / "wh_hooks.db")
            h1 = run_hook("session-start", {}, store=store)
            self.assertTrue(h1["ok"])
            self.assertIn("[WriteHub v2.0.0 Brief]", h1["message"])

            bad_file = Path(tmp) / "draft.md"
            bad_file.write_text("测试\u00b7文本\n", encoding="utf-8")
            h2 = run_hook("post-tool-use", {"tool_input": {"file_path": str(bad_file)}}, store=store)
            self.assertIn("U+00B7", h2["message"])

            h3 = run_hook("stop", {}, store=store)
            self.assertTrue(h3["ok"])

            hud_json = json.loads(render_hud("json", store=store))
            self.assertEqual(hud_json["version"], "2.0.0")
            self.assertEqual(hud_json["plugins"], 11)
            self.assertEqual(hud_json["recipes"], 24)

        self.assertEqual(len(list_mcp_tools("core")), 10)
        self.assertEqual(len(list_mcp_tools("studio")), 16)
        self.assertEqual(len(list_mcp_tools("full")), 20)

        # HTTP v2 endpoints smoke test
        srv = create_http_server(host="127.0.0.1", port=0, with_store=False)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/llms.txt", timeout=3.0) as resp:
                self.assertEqual(resp.status, 200)
                self.assertIn("WriteHub", resp.read().decode("utf-8"))

            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/recipes", timeout=3.0) as resp:
                recs = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(recs["count"], 24)

            polish_req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/polish",
                data=json.dumps({"text": "值得注意的是`x`很稳", "mode": "balanced"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(polish_req, timeout=3.0) as resp:
                pol = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(pol["invariants_verified"])

            arena_req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/arena",
                data=json.dumps({"variants": ["全网最低！第一品牌神器！闭眼入！", "Python 3.10 零依赖清单，含源码包，不适配旧版。"], "domain_id": "ecommerce_listing"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(arena_req, timeout=3.0) as resp:
                ar = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(ar["winner_index"], 1)

            for ep, body, key in (
                ("/api/everyday", {"prompt": "确认周五发版时间", "recipient": "peer"}, "social_calibration"),
                ("/api/plan-longform", {"prompt": "写架构长文", "target_words": 2000}, "sections"),
                ("/api/claim-graph", {"draft_text": "Port is 5292.", "evidence_text": "port 5292"}, "supported_count"),
                ("/api/learn-diff", {"before": "综上所述，赋能团队。", "after": "本周降低接口耗时 20%。", "domain_id": "everyday_writing"}, "extracted_rules"),
            ):
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}{ep}",
                    data=json.dumps(body).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=3.0) as resp:
                    obj = json.loads(resp.read().decode("utf-8"))
                    self.assertIn(key, obj)

            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/traces/otlp", timeout=3.0) as resp:
                otlp = json.loads(resp.read().decode("utf-8"))
                self.assertIn("resourceSpans", otlp)
        finally:
            srv.shutdown()
            srv.server_close()
            t.join(timeout=2.0)

        # CLI recipes & hud smoke check
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = cli_main(["recipes", "--json"])
            self.assertEqual(rc, 0)
            rc_hud = cli_main(["hud", "--format", "json"])
            self.assertEqual(rc_hud, 0)
        self.assertIn('"count": 24', buf.getvalue())

    def test_12_merge_claude_settings_preserves_existing_collabhub_hooks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            settings_path = td / "settings.json"
            existing = {
                "enableWorkflows": True,
                "statusLine": {"type": "command", "command": "node collab-hub.mjs hud --format statusline"},
                "hooks": {
                    "SessionStart": [
                        {
                            "hooks": [
                                {"type": "command", "command": "node collab-hub.mjs hook session-start", "timeout": 5},
                                {"type": "command", "command": "node ultra-burn-advisor.mjs --hook", "timeout": 4},
                            ]
                        }
                    ],
                    "Stop": [{"hooks": [{"type": "command", "command": "node collab-hub.mjs hook stop", "timeout": 5}]}],
                },
            }
            settings_path.write_text(json.dumps(existing, indent=2), encoding="utf-8")

            merge_claude_settings_hooks(
                settings_path,
                python_exe="python",
                repo_dir=str(_REPO_ROOT),
                home_dir=str(td / "wh_home"),
                backup_dir=td / "bak",
            )
            after = json.loads(settings_path.read_text(encoding="utf-8"))
            self.assertEqual(after["statusLine"]["command"], existing["statusLine"]["command"])

            ss_cmds = [h["command"] for e in after["hooks"]["SessionStart"] for h in e["hooks"]]
            self.assertIn("node collab-hub.mjs hook session-start", ss_cmds)
            self.assertIn("node ultra-burn-advisor.mjs --hook", ss_cmds)
            self.assertTrue(any("writehub.cli" in c and "session-start" in c for c in ss_cmds))

            # Idempotent second run does not duplicate WriteHub entries
            merge_claude_settings_hooks(
                settings_path,
                python_exe="python",
                repo_dir=str(_REPO_ROOT),
                home_dir=str(td / "wh_home"),
            )
            after2 = json.loads(settings_path.read_text(encoding="utf-8"))
            ss_wh = [h["command"] for e in after2["hooks"]["SessionStart"] for h in e["hooks"] if "writehub.cli" in h["command"]]
            self.assertEqual(len(ss_wh), 1)

    def test_13_goldfish_review_regressions_high_and_medium(self) -> None:
        import os
        import http.client
        from writehub.hooks import _read_stdin_json

        # H-1: 4-space indented code block & <pre> HTML block preserved byte-identically under full polish
        md_h1 = (
            "正文开头值得注意的是需要精简。\n\n"
            "    value = 1\u00b72  # keep_indented_intact\n"
            "    total = 3\n\n"
            "<pre>\n值得注意的是 pre\u00b7keep\n</pre>\n\n"
            "结尾正文\u00b7需要去除。\n"
        )
        res_h1 = polish_text(md_h1, domain_id="wechat_article", mode="full")
        self.assertTrue(res_h1["invariants_verified"])
        self.assertIn("    value = 1\u00b72  # keep_indented_intact", res_h1["polished_text"])
        self.assertIn("<pre>\n值得注意的是 pre\u00b7keep\n</pre>", res_h1["polished_text"])
        self.assertNotIn("正文\u00b7需要", res_h1["polished_text"])

        # H-2: Pre-existing PUA icon characters never crash polisher with ValueError
        pua_txt = "图标 \ue123 值得注意的是正文内容。"
        res_h2 = polish_text(pua_txt, domain_id="everyday_writing", mode="balanced")
        self.assertTrue(res_h2["invariants_verified"])
        self.assertIn("\ue123", res_h2["polished_text"])
        self.assertNotIn("值得注意的是", res_h2["polished_text"])

        # M-8: URL directly glued to Chinese punctuation/text stops cleanly before CJK chars
        url_doc = "见 https://example.com/x。中a\u00b7b文 结束"
        res_m8 = polish_text(url_doc, domain_id="everyday_writing", mode="balanced")
        self.assertIn("https://example.com/x", res_m8["polished_text"])
        self.assertNotIn("\u00b7", res_m8["polished_text"])

        # L-2 / R-B: Trailing 'seamlessly.' at sentence end leaves no orphan space before punctuation
        en_doc = "We connect workflows seamlessly."
        res_l2 = polish_text(en_doc, domain_id="overseas_en_copy", mode="balanced")
        self.assertEqual(res_l2["polished_text"], "We connect workflows.")

        # R-C: 4-space indented list continuation paragraph IS polished rather than skipped as code
        list_doc = "- 第一条说明\n\n    值得注意的是这段列表续写应该被精简。\n"
        res_rc = polish_text(list_doc, domain_id="wechat_article", mode="balanced")
        self.assertNotIn("值得注意的是", res_rc["polished_text"])

        # H-3 & M-2: Chinese sentences split into separate claims & open-unit forged number fails strictly
        cg_split = build_claim_evidence_graph("测试通过 10 项。耗时 5ms。内存 12MB。", "10 项 5ms 12MB")
        self.assertEqual(cg_split["claims_count"], 3)

        cg_forge = build_claim_evidence_graph("共 9000 字，分 24 章。", "共 3000 字，分 24 章。", strict_provenance=True)
        self.assertFalse(cg_forge["passed"])
        self.assertGreaterEqual(cg_forge["contradicted_count"], 1)
        self.assertEqual(cg_forge["factuality_precision"], 0.0)

        # M-1: SQLite FTS5 active search recalls entry beyond >200 rows
        with tempfile.TemporaryDirectory() as tmp:
            st = WriteHubStore(Path(tmp) / "fts_recall.db")
            st.upsert_memory(
                slug="oldest-marker",
                kind="glossary",
                domain_id="everyday_writing",
                title="Legacy zzmark001 entry",
                body="Keep zzmark001 concise rule intact.",
            )
            for idx in range(255):
                st.upsert_memory(
                    slug=f"filler-{idx:03d}",
                    kind="glossary",
                    domain_id="everyday_writing",
                    title=f"Filler {idx}",
                    body="Unrelated generic memo entry text.",
                )
            hits = st.search_memories("zzmark001")
            self.assertGreaterEqual(len(hits), 1)
            self.assertEqual(hits[0]["slug"], "oldest-marker")

        # M-3: MCP profile validation rejects bogus profile & out-of-profile tools/call
        bad_prof = handle_jsonrpc_request({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}, profile="bogus")
        self.assertEqual(bad_prof["error"]["code"], -32602)
        disallowed = handle_jsonrpc_request(
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "writehub_memory", "arguments": {"action": "list"}}},
            profile="core",
        )
        self.assertEqual(disallowed["error"]["code"], -32602)

        # M-4: Bounded non-blocking stdin read returns {} cleanly on unclosed pipe
        r_fd, w_fd = os.pipe()
        old_stdin = sys.stdin
        try:
            sys.stdin = os.fdopen(r_fd, "r", encoding="utf-8")
            self.assertEqual(_read_stdin_json(timeout=0.08), {})
        finally:
            try:
                os.close(w_fd)
            except Exception as exc:
                _ = exc
            try:
                sys.stdin.close()
            except Exception as exc:
                _ = exc
            sys.stdin = old_stdin

        # M-5: Non-dict 'hooks' refuses destructive wipe without deleting user hooks
        with tempfile.TemporaryDirectory() as tmp:
            malformed = Path(tmp) / "settings.json"
            raw_mal = json.dumps({"hooks": [{"command": "my-other-tool --hook x"}], "model": "opus"})
            malformed.write_text(raw_mal, encoding="utf-8")
            with self.assertRaises(ValueError):
                merge_claude_settings_hooks(malformed, python_exe="python", repo_dir=".", home_dir=tmp)
            self.assertEqual(malformed.read_text(encoding="utf-8"), raw_mal)

        # M-6: Untrusted Host header rejected with 403 on GET /api/memories
        srv = create_http_server(host="127.0.0.1", port=0, with_store=False)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            try:
                conn.putrequest("GET", "/api/memories", skip_host=True)
                conn.putheader("Host", "attacker.example:5292")
                conn.endheaders()
                r = conn.getresponse()
                self.assertEqual(r.status, 403)
                r.read()
            finally:
                conn.close()

            # R-A: GET /mcp?profile=bogus returns clean 400 JSON instead of dropping connection
            import urllib.error
            with self.assertRaises(urllib.error.HTTPError) as ctx_mcp:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/mcp?profile=bogus", timeout=5)
            self.assertEqual(ctx_mcp.exception.code, 400)
            ctx_mcp.exception.close()
        finally:
            srv.shutdown()
            srv.server_close()
            t.join(timeout=2.0)


if __name__ == "__main__":
    unittest.main()
