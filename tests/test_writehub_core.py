"""Comprehensive unit and integration test suite for WriteHub standalone core."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import threading
import types
import unittest
import urllib.request
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from writehub.auditor import run_unified_audit
from writehub.canon_engine import CanonStateEngine, audit_name_hygiene, validate_canon_consistency
from writehub.cli import main as cli_main
from writehub.collab_bridge import (
    build_handoff_contract,
    format_cross_family_blind_review_prompt,
    probe_collabhub,
)
from writehub.contracts import load_local_overlay, repo_root
from writehub.deriver import derive_multi_views
from writehub.evidence_lock import extract_evidence_ledger, format_data_gaps_markdown, verify_against_evidence
from writehub.http_server import create_http_server
from writehub.mcp_server import handle_jsonrpc_request
from writehub.registry import check_firewalls_and_blacklist, list_domains, route_task
from writehub.rule_engine import lint_text, mask_protected_spans
from writehub.sanitize_audit import audit_repo_sanitization
from writehub.store import WriteHubStore


class WriteHubCoreTests(unittest.TestCase):
    def test_01_ten_domains_registered_and_routing(self) -> None:
        doms = list_domains()
        self.assertGreaterEqual(len(doms), 10)
        dom_ids = {d.domain_id for d in doms}
        for core_id in (
            "novel_male",
            "novel_female",
            "drama_vertical",
            "wechat_article",
            "xhs_cards",
            "short_video_script",
            "ecommerce_listing",
            "overseas_en_copy",
            "tech_security_report",
            "general_prose_biz",
        ):
            self.assertIn(core_id, dom_ids)
        self.assertEqual(route_task("写一个闲鱼商品文案带清单一览")["domain_id"], "ecommerce_listing")
        self.assertEqual(route_task("IDOR bug bounty report HTTP 200 proof")["domain_id"], "tech_security_report")
        self.assertEqual(route_task("SaaS pricing landing page copy")["domain_id"], "overseas_en_copy")
        self.assertEqual(route_task("抖音3秒钩子短视频口播脚本")["domain_id"], "short_video_script")
        self.assertEqual(route_task("写一段常规工作说明")["domain_id"], "general_prose_biz")

    def test_02_cross_domain_firewalls_and_overlay_blacklist(self) -> None:
        fw_bad = check_firewalls_and_blacklist("沈砚抬头看见 LOCK-CHR 提示。", "novel_male")
        self.assertFalse(fw_bad["passed"])
        self.assertEqual(fw_bad["findings"][0]["code"], "cross-domain-bleed")

        fw_ecom = check_firewalls_and_blacklist("本脚本包含清单，内部复核：免责声明。", "ecommerce_listing")
        self.assertFalse(fw_ecom["passed"])

        overlay = {
            "blacklist_rules": [
                {"id": "retired-kit", "reason": "Vetoed SKU", "patterns": ["retired-guide-kit"]}
            ],
            "domain_overrides": {},
        }
        fw_blk = check_firewalls_and_blacklist("上架 retired-guide-kit 教程", "ecommerce_listing", overlay=overlay)
        self.assertFalse(fw_blk["passed"])
        self.assertEqual(fw_blk["findings"][0]["code"], "stop-loss-blacklist:retired-kit")

    def test_03_protected_span_masking_preserves_line_numbers(self) -> None:
        src = (
            "---\ntitle: demo\n---\n\n"
            "Line 5 normal prose.\n"
            "```python\n"
            "# 在当今数字化时代\n"
            "x = 1\n"
            "```\n"
            "Line 10 在当今数字化时代 here.\n"
        )
        masked = mask_protected_spans(src)
        self.assertEqual(src.count("\n"), masked.count("\n"))
        rep = lint_text(src, "wechat_article")
        self.assertFalse(rep.passed)
        hits = [f for f in rep.findings if f.rule_id == "zh-grandiose-opener"]
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0].line, 10)

    def test_04_secret_and_middle_dot_hygiene_blockers(self) -> None:
        fake_key = "sk-" + "AbCdEf1234567890123456"
        rep_sec = lint_text(f"Config token={fake_key}", "tech_security_report")
        self.assertFalse(rep_sec.passed)
        self.assertTrue(any(f.rule_id.startswith("credential-leak:") for f in rep_sec.findings))

        rep_dot = lint_text("艾伦" + "\u00b7" + "图灵记录", "novel_male")
        self.assertFalse(rep_dot.passed)
        self.assertTrue(any(f.rule_id == "forbidden-middle-dot" for f in rep_dot.findings))

    def test_05_register_protection_for_clinical_and_formal_prose(self) -> None:
        sec_report = (
            "# BOLA in GET /api/v1/orders\n\n"
            "## Steps to Reproduce\n"
            "Send `GET /api/v1/orders/42` with User B bearer token. "
            "Server returns `HTTP 200` with User A email and address.\n\n"
            "## Impact\n"
            "Any authenticated user can utilize this endpoint to read order records."
        )
        rep = lint_text(sec_report, "tech_security_report")
        self.assertTrue(rep.passed)
        self.assertFalse(any(f.rule_id == "en-formal-jargon-swap" for f in rep.findings))

    def test_06_male_novel_blocks_dialect_translationese_and_stock_tells(self) -> None:
        bad = (
            "外头风大，宁舟目光瞬间一凝，神色彻底沉冷。\n"
            "随即门开，偏偏桌角紧跟着晃了三下，悄然停稳，宛如石雕。"
        )
        rep = lint_text(bad, "novel_male")
        self.assertFalse(rep.passed)
        codes = {f.rule_id for f in rep.findings}
        self.assertIn("male-rural-dialect-cliche", codes)
        self.assertIn("male-stock-facial-tell", codes)
        self.assertIn("male-translationese-connector-overload", codes)

    def test_07_english_humanizer_blocks_ai_tells_and_allows_clean_saas(self) -> None:
        slop = "Let us delve into this game-changing integration for a seamless integration across your landscape."
        rep_bad = lint_text(slop, "overseas_en_copy")
        self.assertFalse(rep_bad.passed)

        clean = "WriteHub audits markdown and JSON copy locally in 40ms using Python standard library rules."
        rep_ok = lint_text(clean, "overseas_en_copy")
        self.assertTrue(rep_ok.passed)

    def test_08_evidence_lock_catches_inflation_and_hallucinated_numbers(self) -> None:
        evidence = "Verified benchmark: Vite builds complete in 1.2s for 32 modules at 19.9 元."
        ledger = extract_evidence_ledger(evidence, source_label="bench")
        self.assertGreaterEqual(len(ledger.facts), 3)

        inflated = verify_against_evidence("Our Vite build finishes instantly for 32 modules.", ledger)
        self.assertFalse(inflated["passed"])
        codes = {f["code"] for f in inflated["findings"]}
        self.assertIn("claim-inflation", codes)

        hallucinated = verify_against_evidence("Over 99.8% of 5000 teams save 19.9 元 every week.", ledger)
        self.assertFalse(hallucinated["passed"])
        self.assertIn("ungrounded-numeric-claim", {f["code"] for f in hallucinated["findings"]})
        md = format_data_gaps_markdown(hallucinated, title="Landing Draft")
        self.assertIn("[NEED:", md)

    def test_09_evidence_lock_passes_grounded_example_bundle(self) -> None:
        brief = (_REPO_ROOT / "examples" / "sample_brief.md").read_text(encoding="utf-8")
        ev = (_REPO_ROOT / "examples" / "sample_evidence.txt").read_text(encoding="utf-8")
        rep = run_unified_audit(brief, "ecommerce_listing", evidence_text=ev)
        self.assertTrue(rep.passed, json.dumps(rep.to_dict(), ensure_ascii=False))

    def test_10_canon_engine_state_debts_svo_strand_and_names(self) -> None:
        commits = [
            {
                "unit": 1,
                "story_day": 1,
                "strands": ["quest", "fire"],
                "locations": {"protagonist": "station"},
                "inventory_deltas": [{"prop_id": "prybar", "action": "acquire", "owner": "protagonist", "material": "steel"}],
                "svo_nodes": {"CBN": "arrive", "CPN": "power_out", "CEN": "locked_door"},
            },
            {
                "unit": 2,
                "story_day": 1,
                "strands": ["quest"],
                "inventory_deltas": [{"prop_id": "mystery_flask", "action": "use"}],
                "svo_nodes": {"CBN": "search", "CPN": "alarm", "CEN": "exit"},
            },
        ]
        eng = CanonStateEngine(commits)
        st1 = eng.state_at(1)
        self.assertIn("prybar", st1["inventory"])
        debts = eng.collect_propagation_debts()
        self.assertEqual(len(debts), 1)
        self.assertEqual(debts[0]["debt_type"], "ungrounded-prop-use")
        self.assertTrue(eng.audit_strand_weave()["passed"])
        self.assertTrue(eng.audit_svo_nodes()["passed"])

        nh = audit_name_hygiene(["宁舟"], "门外小周喊了一声。")
        self.assertFalse(nh["passed"])
        self.assertEqual(nh["issues"][0]["code"], "homophone-name-collision")

        canon_ir = {
            "characters": {"c1": {"name": "宁舟"}},
            "knowledge_ledger": [{"fact_id": "F1", "reveal_floor_unit": 3, "forbidden_premature_leak_patterns": ["secret_lake"]}],
        }
        res_leak = validate_canon_consistency(canon_ir, {1: "第1章提到 secret_lake 真相。"})
        self.assertFalse(res_leak["passed"])

    def test_11_multi_view_deriver_writes_all_targets_cleanly(self) -> None:
        brief = (_REPO_ROOT / "examples" / "sample_brief.md").read_text(encoding="utf-8")
        ev = (_REPO_ROOT / "examples" / "sample_evidence.txt").read_text(encoding="utf-8")
        ledger = extract_evidence_ledger(ev, source_label="sample")
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "derived"
            arts = derive_multi_views(
                brief,
                ["wechat", "xhs", "short_video", "ecommerce", "overseas_en", "tech_security", "general_prose"],
                ledger=ledger,
                out_dir=out_dir,
            )
            self.assertEqual(len(arts), 7)
            for a in arts:
                self.assertTrue((out_dir / a.filename).is_file())
            wechat_html = (out_dir / "wechat_article.html").read_text(encoding="utf-8")
            self.assertNotIn("<ul>", wechat_html)
            self.assertIn("<section", wechat_html)
            xhs_obj = json.loads((out_dir / "xhs_cards.json").read_text(encoding="utf-8"))
            self.assertEqual(xhs_obj["aspect_ratio"], "3:4")
            self.assertLessEqual(len(xhs_obj["cover_title"]), 12)

    def test_12_sqlite_wal_store_persistence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            st = WriteHubStore(Path(tmp) / "test.sqlite")
            rid = st.record_audit_run(domain_id="wechat_article", passed=True, blocking_count=0, payload={"ok": True})
            st.save_evidence_ledger("src", {"facts": []}, 0)
            st.save_learned_rule("r1", "novel_male", "Cut over-explain", {"weight": 1.0})
            st.record_handoff_receipt(target="collabhub", payload_sha256="abc123", status="queued", payload={})
            self.assertTrue(rid.startswith("run_"))
            self.assertEqual(st.stats()["audit_runs"], 1)
            self.assertEqual(len(st.recent_runs()), 1)

    def test_13_collabhub_bridge_offline_graceful_and_handoff_sha(self) -> None:
        # Probe an unused closed local port to guarantee clean offline fallback behavior.
        off = probe_collabhub("http://127.0.0.1:59999", timeout=0.2)
        self.assertFalse(off["available"])
        hc = build_handoff_contract({"passed": True, "domain_id": "ecommerce_listing"}, modified_files=["listing.md"])
        self.assertEqual(hc["test_exit_code"], 0)
        self.assertEqual(len(hc["payload_sha256"]), 64)
        prompt = format_cross_family_blind_review_prompt("Draft body text", "wechat_article")
        self.assertIn("Cross-Family Cold Review", prompt)

    def test_14_peer_plugin_discovery_and_unified_audit_merge(self) -> None:
        mod_name = "writehub.compliance_guard"
        fake_mod = types.ModuleType(mod_name)

        def _fake_audit(text: str, domain_id: str, context=None):
            return {
                "plugin": "mock_compliance_08",
                "passed": "forbidden_ad_word" not in text,
                "findings": (
                    [{"rule_id": "ad-law-01", "severity": "blocking", "line": 1, "message": "Mock ad violation"}]
                    if "forbidden_ad_word" in text
                    else []
                ),
                "metrics": {"checked": 1},
            }

        fake_mod.run_plugin_audit = _fake_audit
        prev = sys.modules.get(mod_name)
        sys.modules[mod_name] = fake_mod
        try:
            rep = run_unified_audit("包含 forbidden_ad_word 的正文。", "ecommerce_listing")
            self.assertFalse(rep.passed)
            self.assertTrue(any("Mock ad violation" in r for r in rep.blocking_reasons))
        finally:
            if prev is None:
                sys.modules.pop(mod_name, None)
            else:
                sys.modules[mod_name] = prev

    def test_15_mcp_jsonrpc_protocol_and_tools(self) -> None:
        init = handle_jsonrpc_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        self.assertEqual(init["result"]["serverInfo"]["name"], "write-hub")

        notif = handle_jsonrpc_request({"jsonrpc": "2.0", "method": "notifications/initialized"})
        self.assertIsNone(notif)

        tools = handle_jsonrpc_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
        tool_names = {t["name"] for t in tools["result"]["tools"]}
        self.assertGreaterEqual(len(tool_names), 9)
        for core_tool in (
            "writehub_doctor",
            "writehub_route",
            "writehub_lint",
            "writehub_fact_lock",
            "writehub_derive",
            "writehub_audit",
            "writehub_canon_check",
            "writehub_sanitize",
            "writehub_collab_status",
        ):
            self.assertIn(core_tool, tool_names)

        call = handle_jsonrpc_request(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "writehub_route", "arguments": {"prompt": "写篇小红书图文卡片"}},
            }
        )
        self.assertEqual(call["result"]["structuredContent"]["domain_id"], "xhs_cards")

    def test_16_http_server_health_ui_audit_and_mcp_bridge(self) -> None:
        srv = create_http_server(host="127.0.0.1", port=0, with_store=False)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=3.0) as resp:
                self.assertEqual(resp.status, 200)
                health = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(health["ok"])
                self.assertEqual(health["service"], "writehub")

            with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=3.0) as resp:
                self.assertIn("WriteHub", resp.read().decode("utf-8"))

            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/audit",
                data=json.dumps({"domain_id": "general_prose_biz", "text": "Plain status update."}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=3.0) as resp:
                audit_res = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(audit_res["passed"])

            mcp_req = urllib.request.Request(
                f"http://127.0.0.1:{port}/mcp",
                data=json.dumps({"jsonrpc": "2.0", "id": 9, "method": "ping"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(mcp_req, timeout=3.0) as resp:
                mcp_res = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(mcp_res["id"], 9)
        finally:
            srv.shutdown()
            srv.server_close()
            t.join(timeout=2.0)

    def test_17_sanitize_audit_passes_repo_and_catches_leaks(self) -> None:
        clean_res = audit_repo_sanitization(repo_root())
        self.assertTrue(clean_res["passed"], json.dumps(clean_res, ensure_ascii=False))
        self.assertEqual(clean_res["findings_count"], 0)

        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            fake_path = "C:" + "\\Users\\private" + "owner\\secret.txt"
            fake_key = "sk-" + "Z9y8X7w6V5u4T3s2R1q0"
            fake_copyleft = "AG" + "PL"
            (td / "leak.py").write_text(
                f'PATH = r"{fake_path}"\nKEY = "{fake_key}"\nDOT = "\u00b7"\n# {fake_copyleft} licensed\n',
                encoding="utf-8",
            )
            dirty = audit_repo_sanitization(td, extra_denylist=["private_brand_x"])
            self.assertFalse(dirty["passed"])
            codes = {f["code"] for f in dirty["findings"]}
            self.assertIn("personal-user-path", codes)
            self.assertIn("api-key-token", codes)
            self.assertIn("forbidden-middle-dot", codes)
            self.assertIn("copyleft-license-marker", codes)

    def test_18_overlay_loader_and_cli_workflows(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            ov_path = td / "overlay.json"
            ov_path.write_text(
                json.dumps({"blacklist_rules": [{"id": "b1", "reason": "test", "patterns": ["banned_x"]}]}),
                encoding="utf-8",
            )
            ov = load_local_overlay(ov_path)
            self.assertEqual(len(ov["blacklist_rules"]), 1)

            ws = td / "demo_ws"
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                self.assertEqual(cli_main(["init", str(ws), "--domain", "wechat_article", "--title", "Smoke"]), 0)
                self.assertEqual(cli_main(["brief", "--project", str(ws)]), 0)
                self.assertEqual(cli_main(["doctor", "--json"]), 0)
                self.assertEqual(cli_main(["tui", "--demo"]), 0)

    def test_19_xhs_throttle_bait_and_ecommerce_conditional_rule(self) -> None:
        rep_xhs = lint_text("想要直接加我微信号领取材料", "xhs_cards")
        self.assertFalse(rep_xhs.passed)
        self.assertTrue(any(f.rule_id == "xhs-offplatform-throttle-bait" for f in rep_xhs.findings))

        rep_ecom = lint_text("整理了一套自动化工具，拍下直接发网盘给你。", "ecommerce_listing")
        self.assertTrue(any(f.rule_id == "ecom-missing-delivery-boundary" for f in rep_ecom.findings))

    def test_20_residual_artifact_blocker_and_formal_register_exemption(self) -> None:
        rep_art = lint_text("正文内容在这里 oaicite[1] 需要清理。", "general_prose_biz")
        self.assertFalse(rep_art.passed)
        self.assertTrue(any(f.rule_id == "residual-ai-artifact" for f in rep_art.findings))

        formal_doc = "综上所述，本年度合规审计通过 12 项核验。"
        rep_formal = lint_text(formal_doc, "general_prose_biz")
        self.assertTrue(rep_formal.passed)
        self.assertFalse(any(f.rule_id == "zh-signpost-scaffold" for f in rep_formal.findings))

    def test_21_short_video_timing_budget_and_hook(self) -> None:
        master = "# 本地脚本实测\n\n别再盲目改参数。我们连续跑了 32 次真实对比，每次耗时稳定在 0.8s。"
        arts = derive_multi_views(master, ["short_video"])
        self.assertEqual(len(arts), 1)
        self.assertIn("[画面提示:", arts[0].content)
        self.assertIn("口播原词:", arts[0].content)
        self.assertGreater(arts[0].metadata["estimated_duration_sec"], 0.0)

    def test_22_mcp_error_handling_and_audit_call(self) -> None:
        bad_method = handle_jsonrpc_request({"jsonrpc": "2.0", "id": 7, "method": "unknown/method", "params": {}})
        self.assertEqual(bad_method["error"]["code"], -32601)

        bad_tool = handle_jsonrpc_request(
            {"jsonrpc": "2.0", "id": 8, "method": "tools/call", "params": {"name": "no_such_tool", "arguments": {}}}
        )
        self.assertIn("error", bad_tool)

        audit_call = handle_jsonrpc_request(
            {
                "jsonrpc": "2.0",
                "id": 9,
                "method": "tools/call",
                "params": {
                    "name": "writehub_audit",
                    "arguments": {
                        "domain_id": "overseas_en_copy",
                        "evidence_text": "Benchmark ran 32 unit tests in 0.8s.",
                        "text": "Our tool executes 32 unit tests in 0.8s locally.",
                    },
                },
            }
        )
        self.assertTrue(audit_call["result"]["structuredContent"]["passed"])

    def test_23_cli_derive_fact_lock_and_audit_end_to_end(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            ev = td / "ev.txt"
            ev.write_text("5 scripts, 32 tests in 0.8s, price 19.9 元", encoding="utf-8")
            draft = td / "draft.md"
            draft.write_text("# 工具包\n\n内含 5 个脚本，32 项测试 0.8s 跑完，定价 19.9 元，请核对清单。", encoding="utf-8")
            gaps = td / "_data-gaps.md"
            derived = td / "out"
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                self.assertEqual(
                    cli_main(["fact-lock", "--evidence", str(ev), "--draft", str(draft), "--gaps-out", str(gaps), "--json"]),
                    0,
                )
                self.assertEqual(
                    cli_main(["derive", str(draft), "--targets", "wechat,xhs,ecommerce", "--evidence", str(ev), "--out", str(derived), "--json"]),
                    0,
                )
                self.assertEqual(
                    cli_main(["audit", str(draft), "--domain", "ecommerce_listing", "--evidence", str(ev), "--fail-on-block", "--json"]),
                    0,
                )
            self.assertTrue(gaps.is_file())
            self.assertTrue((derived / "wechat_article.html").is_file())
            self.assertTrue((derived / "xhs_cards.json").is_file())
            self.assertTrue((derived / "ecommerce_listing.md").is_file())

    def test_24_store_learned_rule_upsert_and_canon_strand_gap(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            st = WriteHubStore(Path(tmp) / "upsert.sqlite")
            st.save_learned_rule("rule_a", "novel_male", "v1", {"n": 1})
            st.save_learned_rule("rule_a", "novel_male", "v2", {"n": 2})
            self.assertEqual(st.stats()["learned_diff_rules"], 1)

        commits = [
            {"unit": 1, "strands": ["quest"], "svo_nodes": {"CBN": "a", "CPN": "b", "CEN": "c"}},
            {"unit": 2, "strands": ["constellation"], "svo_nodes": {"CBN": "a", "CPN": "b", "CEN": "c"}},
            {"unit": 6, "strands": ["quest"], "svo_nodes": {"CBN": "a", "CPN": "b", "CEN": "c"}},
        ]
        eng = CanonStateEngine(commits)
        sw = eng.audit_strand_weave(max_gap_units=3)
        self.assertFalse(sw["passed"])


if __name__ == "__main__":
    unittest.main()
