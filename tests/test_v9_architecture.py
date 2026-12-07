"""Comprehensive v9.0 architecture, disease-fix, Wave 1 & Wave 2 tests."""

from __future__ import annotations

import http.client
import json
import os
import tempfile
import threading
import unittest
from pathlib import Path

from writehub.connectors.ecosystem import probe_ecosystem, read_anchor_wheel_edits, request_collab_status, run_local_cli_gated
from writehub.kernel.arch_audit import run_arch_audit
from writehub.kernel.contracts import ArtifactBundle, Diagnostic, StageResult, WritingTask, normalize_diagnostic
from writehub.kernel.doc import parse_document
from writehub.kernel.manifest import (
    derive_slot_used_by,
    set_module_state,
    swap_slot_provider,
    verify_modules,
)
from writehub.kernel.store import WriteHubStore
from writehub.stages.craft.cn_lint import lint_cn_and_vertical
from writehub.stages.craft.dynamic_rubric import calibrate_dynamic_rubric
from writehub.stages.craft.editorial import (
    analyze_de_spin,
    build_reader_check,
    compare_drafts_style_controlled,
    run_hostile_review,
)
from writehub.stages.craft.evolve_rewrite import pareto_rank_candidates, run_gepa_evolution
from writehub.stages.craft.voice_span import audit_voice_drift, extract_voice_dna
from writehub.stages.intake.prewrite import build_prewrite_plan
from writehub.stages.intake.recipes import compose_everyday_blueprint, get_recipe, list_recipes
from writehub.stages.intake.recon import extract_work_study_craft, run_task_recon
from writehub.stages.knowledge.evolution import sync_anchor_wheel_to_cipher
from writehub.stages.longform.manuscript import audit_manuscript
from writehub.stages.longform.narrative import audit_narrative_craft_facts, collect_propagation_debts
from writehub.stages.publish.pipeline import publish_document
from writehub.stages.publish.telemetry import analyze_publish_telemetry, record_publish_telemetry
from writehub.stages.truth.cite_check import verify_bibliography
from writehub.stages.truth.fact_verify import verify_claims
from writehub.stages.truth.provenance import audit_provenance_boundary, filter_evidence_only
from writehub.surfaces.facade import WriteHubService
from writehub.surfaces.http_server import create_http_server
from writehub.surfaces.lsp_server import handle_lsp_message


class TestV9ArchitectureAndFixes(unittest.TestCase):
    def test_contracts_manifest_receipt_changelog_and_ast_layer_guard(self) -> None:
        task = WritingTask(title="Demo", evidence_items=("Latency 12ms.",), exemplars=("Style sample 999ms.",))
        self.assertIn("12ms", task.evidence_text)
        self.assertNotIn("999ms", task.evidence_text)
        d = normalize_diagnostic({"engine": "cn_lint", "rule": "r1", "severity": "blocking", "line": 3, "message": "bad"}, default_stage="craft")
        sr = StageResult(stage="craft", ok=True, diagnostics=(d,))
        self.assertEqual(sr.blocking_count, 1)
        self.assertFalse(sr.passed)
        ab = ArtifactBundle(format="docx", engine_used="native-ooxml", files={"out.docx": "AAAA"})
        self.assertEqual(ab.to_dict()["format"], "docx")

        used_by = derive_slot_used_by()
        self.assertIn("connectors.lint_oss", used_by["english_grammar"])
        self.assertIn("stages.intake", used_by["web_search_crawl"])

        with tempfile.TemporaryDirectory() as td:
            prev = os.environ.get("WRITEHUB_HOME")
            os.environ["WRITEHUB_HOME"] = td
            try:
                rep = verify_modules(emit_receipt=True)
                self.assertTrue(rep["passed"])
                receipt = Path(td) / "data" / "status" / "module-receipt.json"
                self.assertTrue(receipt.is_file())
                # Out-of-tree enable/disable + swap emits hash-chained changelog
                set_module_state("stages.longform", enabled=False)
                swap_slot_provider("english_grammar", "disabled")
                set_module_state("stages.longform", enabled=True)
                log_p = Path(td) / "data" / "status" / "modules-changelog.jsonl"
                lines = [json.loads(x) for x in log_p.read_text(encoding="utf-8").splitlines() if x.strip()]
                self.assertGreaterEqual(len(lines), 3)
                self.assertEqual(lines[1]["prev_hash"], lines[0]["entry_hash"])
                # Degraded contract state when a slot is disabled
                deg = verify_modules(emit_receipt=False)
                self.assertTrue(deg["passed"])
                self.assertGreaterEqual(deg["degraded_count"], 1)
            finally:
                if prev is None:
                    os.environ.pop("WRITEHUB_HOME", None)
                else:
                    os.environ["WRITEHUB_HOME"] = prev

        # AST layer guard MUST catch cross-stage & upward imports + tombstones in synthetic repo
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "writehub" / "stages" / "craft").mkdir(parents=True)
            (root / "writehub" / "stages" / "truth").mkdir(parents=True)
            (root / "writehub" / "core").mkdir(parents=True)  # tombstone
            (root / "writehub" / "stages" / "craft" / "bad.py").write_text(
                "from writehub.stages.truth.fact_verify import verify_claims\n", encoding="utf-8"
            )
            (root / "modules.json").write_text(
                json.dumps({"modules": {}, "slots": {}, "tombstones": ["writehub/core"]}), encoding="utf-8"
            )
            aud = run_arch_audit(root, strict=True)
            codes = {f["code"] for f in aud["findings"]}
            self.assertFalse(aud["passed"])
            self.assertIn("layer-boundary-violation", codes)
            self.assertIn("tombstone-revived", codes)

    def test_doc_dialogue_cache_and_incremental_cjk_trigram_store(self) -> None:
        src = '旁白说系统稳定。角色说道：“值得注意的是，这一步绝不能错。”'
        ir1 = parse_document(src)
        ir2 = parse_document(src)
        self.assertIs(ir1, ir2)  # content-hash LRU cache hit
        idx_q = src.index("值得注意的是")
        self.assertTrue(ir1.is_in_dialogue(idx_q, idx_q + 5))
        self.assertFalse(ir1.is_in_dialogue(0, 4))

        # Dialogue exemption in cn_lint: filler inside character speech is exempt for fiction
        fic = lint_cn_and_vertical(src, "fiction_novel")
        self.assertEqual(fic["review_count"], 0)
        self.assertTrue(fic["passed"])

        # Incremental CJK trigram FTS5 search + telemetry table
        with tempfile.TemporaryDirectory() as td:
            st = WriteHubStore(Path(td) / "v9.db")
            st.upsert_memory("cn1", "性能基准", "系统在高压环境下保持低延迟输出。")
            st.upsert_memory("cn2", "排版规范", "国标公文排版采用仿宋三号字。")
            hits_cn = st.search_memories("高压环境")
            self.assertEqual(len(hits_cn), 1)
            self.assertEqual(hits_cn[0]["slug"], "cn1")
            # Update row incrementally and verify old text no longer matches
            st.upsert_memory("cn1", "性能基准", "系统改用全新异步调度内核。")
            self.assertEqual(len(st.search_memories("高压环境")), 0)
            self.assertEqual(len(st.search_memories("异步调度")), 1)
            # Telemetry round-trip
            rec = record_publish_telemetry(st, "doc-launch", "wechat", {"completion_rate": 0.68, "ctr": 0.12}, comments=["太长了，重点在哪"])
            self.assertTrue(rec["ok"])
            ana = analyze_publish_telemetry(st, doc_id="doc-launch")
            self.assertEqual(ana["records_count"], 1)
            self.assertAlmostEqual(ana["avg_completion_rate"], 0.68, places=4)
            self.assertAlmostEqual(ana["avg_ctr"], 0.12, places=4)

    def test_disease_fixes_provenance_fact_cite_voice_editorial(self) -> None:
        # 1. Provenance boundary: prompt leak vs verified evidence vs honest disclaimer vs exemplar isolation
        ev_only = filter_evidence_only([
            {"role": "evidence", "text": "Measured latency is 12ms."},
            {"role": "exemplar", "text": "Reference article achieved 999ms throughput."},
            {"role": "prompt", "text": "Write a 2000 word article."},
        ])
        self.assertIn("12ms", ev_only)
        self.assertNotIn("999ms", ev_only)
        self.assertNotIn("2000", ev_only)

        prov_bad = audit_provenance_boundary(
            "本文展示2000人团队数据，实测延迟12ms。",
            assignment_prompt="请写一篇包含2000人规模案例的报告。",
            evidence_text="实测延迟12ms。",
        )
        self.assertFalse(prov_bad["passed"])
        self.assertTrue(any(f["rule"] == "provenance-unmeasured-target" for f in prov_bad["findings"]))

        prov_honest = audit_provenance_boundary(
            "本稿不含虚构的2000人团队数据，以下严格基于实测延迟12ms。[NEED: 团队人数]",
            assignment_prompt="请写一篇包含2000人规模案例的报告。",
            evidence_text="实测延迟12ms。",
        )
        self.assertTrue(prov_honest["passed"])

        # 2. Fact verify: scoped topic match (no cross-doc number false pass) + Chinese rise/fall contradiction + caveat clause
        ev_multi = "内存占用 10GB。\n网络延迟为 50ms，仅限 Linux 环境。\n本季度营收增长 20%。"
        # Draft swaps number from unrelated line -> must NOT silently pass as SUPPORTED
        fv_scope = verify_claims("本季度营收下降 20%。", ev_multi)
        self.assertFalse(fv_scope["passed"])
        self.assertEqual(fv_scope["counts"]["CONTRADICTED"], 1)

        fv_en_dir = verify_claims("Q3 latency increased by 15%.", "Q3 latency decreased by 15%.")
        self.assertFalse(fv_en_dir["passed"])
        self.assertEqual(fv_en_dir["counts"]["CONTRADICTED"], 1)

        fv_cav = verify_claims("网络延迟为 50ms，在所有环境下均适用。", ev_multi)
        self.assertGreaterEqual(len(fv_cav["caveat_warnings"]), 1)

        # 3. Cite check: subtitle / LaTeX markup stays verified; genuinely hijacked title stays blocked
        idx = [{"doi": "10.1000/sub", "title": "Fast Local Verification for Writing Systems: A Field Study", "year": 2025, "retracted": False}]
        bib_sub = "@article{k1, title={{Fast Local Verification} for Writing Systems}, year={2025}, doi={10.1000/sub}}"
        self.assertTrue(verify_bibliography(bib_sub, custom_index=idx)["passed"])
        bib_bad = "@article{k2, title={Unrelated Quantum Banana Theory}, year={2025}, doi={10.1000/sub}}"
        self.assertFalse(verify_bibliography(bib_bad, custom_index=idx)["passed"])

        # 4. Voice DNA 6-dimension drift (including passive / first-person / punctuation)
        dna = extract_voice_dna("我直接给结论！测试数据呢？看图表！我实测延迟降了。", profile_name="direct")
        self.assertIn("pronoun_mix", dna)
        self.assertIn("punctuation_per_1k", dna)
        drift_far = audit_voice_drift(
            "该项目被系统性地进行了全面重构，整体架构得到了进一步优化，相关流程已被标准化部署。",
            dna,
        )
        self.assertFalse(drift_far["passed"])

        # 5. Negation-aware hostile review ("no baseline" must NOT satisfy baseline check!)
        hr_neg = run_hostile_review("We improved throughput dramatically with no baseline and without ablation.", persona="reviewer2")
        self.assertFalse(hr_neg["passed"])
        self.assertGreaterEqual(len(hr_neg["open_objections"]), 1)

        # 6. De-spin action verbs + reader check + transparent compare
        ds = analyze_de_spin("We are exploring synergy and aiming to revolutionize workflows.")
        self.assertEqual(len(ds["commitments"]), 0)
        self.assertGreaterEqual(len(ds["pushback_questions"]), 1)
        rc = build_reader_check("editorial_wechat", has_evidence=True)
        self.assertGreaterEqual(len(rc["questions_for_author"]), 1)
        cmp_r = compare_drafts_style_controlled("Measured 12ms latency.", "We delve into a tapestry of innovation.", evidence_text="12ms")
        self.assertEqual(cmp_r["winner"], "A")
        self.assertIn("draft_a", cmp_r)
        self.assertIn("draft_b", cmp_r)

    def test_wave1_wave2_intake_rubric_gepa_narrative_manuscript_publish_lsp_a2a(self) -> None:
        # Intake: recipes, everyday blueprint, work-study craft & offline recon
        self.assertGreaterEqual(len(list_recipes()), 8)
        self.assertEqual(get_recipe("wechat_deep_article")["id"], "wechat_deep_article")
        bp = compose_everyday_blueprint("email", audience="后端工程师", facts=["延迟从48ms降到12ms"])
        self.assertIn("12ms", bp["blueprint_markdown"])
        ws = extract_work_study_craft(["第一段开门见山。第二段给实测数据 12ms！你认同吗？"], domain_id="editorial_wechat")
        self.assertEqual(ws["exemplar_count"], 1)
        recon = run_task_recon("Local writing engines", exemplars=["Typst compiles in 50ms."], allow_live=False)
        self.assertTrue(recon["ok"])
        pw = build_prewrite_plan("Local engines", evidence_snippets=["Typst compiles in 50ms."], target_words=1200)
        self.assertEqual(pw["grounded_evidence_count"], 1)

        # Knowledge: AnchorWheel diff -> CIPHER auto-sync
        with tempfile.TemporaryDirectory() as td:
            aw = Path(td) / "edit.diff"
            aw.write_text("-值得注意的是，系统上线了。\n+系统准时上线了。\n", encoding="utf-8")
            ev_read = read_anchor_wheel_edits(extra_paths=[aw])
            self.assertGreaterEqual(len(ev_read["edit_pairs"]), 1)
            st = WriteHubStore(Path(td) / "aw.db")
            synced = sync_anchor_wheel_to_cipher(st, extra_paths=[aw])
            self.assertGreaterEqual(synced["rules_synced"], 1)

        # Dynamic rubric (facts-only, no magic score) + GEPA iterative loop
        dr = calibrate_dynamic_rubric("很长很长的句子没有停顿一直往下写没有任何标点也没有节奏变化。", exemplars=["短句起势。再落一笔！怎么看？", "先看事实。数据说话。"])
        self.assertTrue(dr["ok"])
        self.assertIn("exemplar_bands", dr)
        gepa = run_gepa_evolution(
            "值得注意的是，本系统实现了 12ms 延迟。",
            evidence_text="实测 12ms 延迟。",
            rounds=2,
            use_local_llm=False,
        )
        self.assertTrue(gepa["ok"])
        self.assertIn("12ms", gepa["best_text"])
        self.assertEqual(gepa["mode"], "rank_only_no_llm")

        # Longform: narrative craft facts & propagation debts + unbounded manuscript RTM
        ncf = audit_narrative_craft_facts(["林默说：“动手！”\n陈野瞳孔微缩，握紧铁剑，雨点砸在青石板上。"])
        self.assertTrue(ncf["ok"])
        self.assertGreaterEqual(ncf["physiological_tell_count"], 1)
        debts = collect_propagation_debts(
            ["林默前往青云城。", "林默在青云城见到了旧友。", "第3章起青云城已更名为白玉京。"],
            rule_changes=[{"changed_at_chapter": 3, "superseded_terms": ["青云城"], "reason": "城名变更"}],
        )
        self.assertGreaterEqual(debts["debts_count"], 2)

        with tempfile.TemporaryDirectory() as td:
            mroot = Path(td)
            (mroot / "ch1.md").write_text("# Ch 1\n\nSee [ch2](./ch2.md) and [missing](./nope.md).\nUsing WriteHub Architecture (WHA) and XYZQ here.\n", encoding="utf-8")
            (mroot / "ch2.md").write_text("# Ch 2\n\nUsing WHA and XYZQ here.\n", encoding="utf-8")
            ms = audit_manuscript(mroot)
            self.assertEqual(ms["files_checked"], 2)
            self.assertGreaterEqual(len(ms["broken_links"]), 1)
            self.assertIn("XYZQ", {a["acronym"] for a in ms["rtm"]["undefined_recurring_acronyms"]})

        # Publish semantic router + legacy alias
        pub = publish_document("docx", "# Hello\n\nBody.", title="Demo")
        self.assertTrue(pub["ok"] and pub.get("byte_length", 0) > 300)

        # Ecosystem probes & SSRF/gate guards
        eco = probe_ecosystem(check_live_http=False)
        self.assertEqual(eco["total"], 8)
        bad_collab = request_collab_status(server_url="http://169.254.169.254/latest")
        self.assertFalse(bad_collab["ok"])
        gated = run_local_cli_gated("cloudflare_cli", "cf", ["whoami"], confirm=False)
        self.assertEqual(gated["status"], "confirmation_required")
        self.assertFalse(gated["executed"])

        # Unified LSP + HTTP A2A Agent Card
        svc = WriteHubService(with_store=False)
        init_lsp = handle_lsp_message({"jsonrpc": "2.0", "id": 1, "method": "initialize"}, service=svc, use_oss=False)
        self.assertEqual(init_lsp[0]["result"]["serverInfo"]["name"], "writehub-lsp")
        open_lsp = handle_lsp_message(
            {
                "jsonrpc": "2.0",
                "method": "textDocument/didOpen",
                "params": {"textDocument": {"uri": "file:///demo.md", "text": "全网最低价，史上第一。"}},
            },
            service=svc,
            use_oss=False,
        )
        self.assertEqual(open_lsp[0]["method"], "textDocument/publishDiagnostics")

        srv = create_http_server("127.0.0.1", 0, with_store=False)
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        try:
            c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=4)
            c.request("GET", "/.well-known/agent-card.json")
            r = c.getresponse()
            card = json.loads(r.read().decode("utf-8"))
            self.assertEqual(r.status, 200)
            self.assertEqual(card["name"], "write-hub")
            self.assertEqual(card["version"], "9.0.0")
            c.close()
        finally:
            srv.shutdown()
            srv.server_close()
            th.join(timeout=2.0)

    def test_v9_cross_family_adversarial_security_and_upgrade_regressions(self) -> None:
        import sqlite3
        import time
        from writehub.connectors.convert_oss import compile_ink, rasterize_svg_resvg
        from writehub.connectors.ecosystem import fetch_url_wsc
        from writehub.connectors.publish_oss import markdown_to_typst
        from writehub.kernel.doc import compile_safe_user_regex
        from writehub.surfaces.mcp_server import handle_jsonrpc_request

        # 1. C1/I1/I2: HTTP /api/intake capture LFI, /api/fact custom_index, /mcp wh_admin confinement & telemetry TypeError
        with tempfile.TemporaryDirectory() as td:
            secret_file = Path(td) / "secret.txt"
            secret_file.write_text("TOP-SECRET-TOKEN-999", encoding="utf-8")
            st = WriteHubStore(Path(td) / "http.db")
            svc_http = WriteHubService(with_store=False)
            svc_http.store = st
            srv = create_http_server("127.0.0.1", 0, with_store=False)
            th = threading.Thread(target=srv.serve_forever, daemon=True)
            th.start()
            try:
                c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=4)
                # /api/intake capture must coerce kind=file -> note (no disk read)
                c.request(
                    "POST",
                    "/api/intake",
                    body=json.dumps({"action": "capture", "kind": "file", "source": str(secret_file)}),
                    headers={"Content-Type": "application/json"},
                )
                r_cap = json.loads(c.getresponse().read().decode("utf-8"))
                self.assertEqual(r_cap.get("kind"), "note")
                # /api/fact cite must strip custom_index so fake DOI cannot self-certify
                c.request(
                    "POST",
                    "/api/fact",
                    body=json.dumps({
                        "action": "cite",
                        "bib_text": "@article{k, title={Fake}, doi={10.9999/fake}}",
                        "custom_index": [{"doi": "10.9999/fake", "title": "Fake", "year": 2024}],
                    }),
                    headers={"Content-Type": "application/json"},
                )
                r_cite = json.loads(c.getresponse().read().decode("utf-8"))
                self.assertEqual(r_cite["verified_count"], 0)
                self.assertEqual(r_cite["entries"][0]["verdict"], "unverified_offline")
                c.close()
            finally:
                srv.shutdown()
                srv.server_close()
                th.join(timeout=2.0)

            # /mcp wh_admin blocks memory_upsert over HTTP & dispatches telemetry_analyze cleanly without TypeError
            r_mem = handle_jsonrpc_request(
                {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "wh_admin", "arguments": {"action": "memory_upsert", "slug": "x", "title": "t", "content": "c"}}},
                service=svc_http,
                http_confined=True,
            )
            self.assertIn("error", r_mem)
            r_tel = handle_jsonrpc_request(
                {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "wh_admin", "arguments": {"action": "telemetry_analyze"}}},
                service=svc_http,
                http_confined=True,
            )
            self.assertIn("result", r_tel)
            self.assertTrue(r_tel["result"]["structuredContent"]["ok"])
            # MCP proxy / Streamable HTTP compatibility: ping + protocolVersion negotiation + prompts/list
            r_init = handle_jsonrpc_request({"jsonrpc": "2.0", "id": 3, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}}, service=svc_http)
            self.assertEqual(r_init["result"]["protocolVersion"], "2025-03-26")
            r_ping = handle_jsonrpc_request({"jsonrpc": "2.0", "id": 4, "method": "ping"}, service=svc_http)
            self.assertEqual(r_ping["result"], {})
            r_pr = handle_jsonrpc_request({"jsonrpc": "2.0", "id": 5, "method": "prompts/list"}, service=svc_http)
            self.assertEqual(r_pr["result"]["prompts"], [])

        # 2. C2: O(n) fenced_code & inline_math ReDoS immunity + nested bounded quantifier guard
        t0 = time.perf_counter()
        parse_document("```\n" * 16_000)
        self.assertLess(time.perf_counter() - t0, 0.5)
        with self.assertRaises(ValueError):
            compile_safe_user_regex("((a)|(a)){1,24}b")

        # 3. Critical v8 -> v9 SQLite DB migration: pre-existing kb_notes + upsert MUST NOT crash with DatabaseError
        with tempfile.TemporaryDirectory() as td:
            dbp = Path(td) / "v8_upgrade.db"
            conn = sqlite3.connect(str(dbp))
            conn.executescript(
                """
                CREATE TABLE kb_notes (id INTEGER PRIMARY KEY AUTOINCREMENT, rel_path TEXT UNIQUE, slug TEXT, title TEXT, content TEXT, source_url TEXT, sha256 TEXT, updated_at TEXT);
                CREATE VIRTUAL TABLE kb_notes_fts USING fts5(rel_path, slug, title, content, content='kb_notes', content_rowid='id');
                INSERT INTO kb_notes(rel_path, slug, title, content, source_url, sha256, updated_at) VALUES ('a.md', 'a', 'Old Title', '旧版中文内容与 latency 12ms', '', 'abc', '2026-01-01T00:00:00Z');
                INSERT INTO kb_notes_fts(kb_notes_fts) VALUES ('rebuild');
                """
            )
            conn.commit()
            conn.close()
            st_up = WriteHubStore(dbp)
            st_up.upsert_kb_note("a.md", "a", "New Title", "新版高压并发中文内容与 throughput 500", sha256="def")
            self.assertEqual(len(st_up.search_kb_fts("高压并发")), 1)
            self.assertEqual(len(st_up.search_kb_fts("throughput")), 1)

        # 4. Typst math code injection, SVG unquoted href, Ink comment INCLUDE, ecosystem SSRF & manuscript ../ traversal
        typ = markdown_to_typst('$a+#read("secret")$')
        self.assertIn(r'\#read("secret")', typ)
        with self.assertRaises(ValueError):
            rasterize_svg_resvg("<svg><image href=/etc/passwd/></svg>")
        with self.assertRaises(ValueError):
            compile_ink("/* bypass */ INCLUDE ../../secret.ink\nHello\n")
        with self.assertRaises(ValueError):
            fetch_url_wsc("http://127.0.0.1:5292/api/health")
        self.assertFalse(request_collab_status(server_url="http://127.0.0.1:5290/other#")["ok"])
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "outside.md").write_text("# Secret\n", encoding="utf-8")
            sub = root / "book"
            sub.mkdir()
            (sub / "ch1.md").write_text("[escape](../outside.md)\n", encoding="utf-8")
            ms_esc = audit_manuscript(sub)
            self.assertEqual(len(ms_esc["broken_links"]), 1)

        # 5. DOI-less BibTeX not marked ghost_paper & LSP didSave without text preserves diagnostics
        bk = verify_bibliography("@book{knuth, title={The Art of Computer Programming}, year={1997}}", verify_live=True)
        self.assertEqual(bk["entries"][0]["verdict"], "unverified_offline")
        svc_lsp = WriteHubService(with_store=False)
        self.assertEqual(
            handle_lsp_message({"jsonrpc": "2.0", "method": "textDocument/didSave", "params": {"textDocument": {"uri": "file:///a.md"}}}, service=svc_lsp, use_oss=False),
            [],
        )
        closed = handle_lsp_message({"jsonrpc": "2.0", "method": "textDocument/didClose", "params": {"textDocument": {"uri": "file:///a.md"}}}, service=svc_lsp, use_oss=False)
        self.assertEqual(closed[0]["params"]["diagnostics"], [])

    def test_collabhub_gap_audit_regressions(self) -> None:
        import io
        import zipfile
        from writehub.kernel.contracts import coerce_bool
        from writehub.kernel.manifest import temporary_disabled_modules
        from writehub.kernel.sanitize import audit_repo_sanitization
        from writehub.stages.craft.cn_polish import learn_from_diff, polish_text
        from writehub.stages.knowledge.kb import build_closed_bundle
        from writehub.surfaces.cli import main as cli_main

        # P0-2: Negating an unrelated predicate must NOT cause false CONTRADICTED
        fv_ok1 = verify_claims("系统未宕机，延迟为12ms。", "系统延迟为12ms，全年运行稳定。")
        self.assertTrue(fv_ok1["passed"], fv_ok1)
        fv_ok2 = verify_claims("This release does not support Windows.", "This release supports Linux only.")
        self.assertTrue(fv_ok2["passed"], fv_ok2)

        # P0-3: Cross-topic numeric ratio (120GB / 15GB = 8) must NOT fake SUPPORTED for 8x speedup
        fv_ratio = verify_claims("新方案带来 8x 加速。", "服务器内存为 120GB。本地磁盘为 15GB。")
        self.assertEqual(fv_ratio["counts"]["SUPPORTED"], 0)

        # P0-4: LSP incremental ranged didChange preserves full document diagnostics
        svc_lsp = WriteHubService(with_store=False)
        handle_lsp_message({"jsonrpc": "2.0", "method": "textDocument/didOpen", "params": {"textDocument": {"uri": "file:///inc.md", "text": "值得注意的是，全网最低价。"}}}, service=svc_lsp, use_oss=False)
        inc_res = handle_lsp_message(
            {"jsonrpc": "2.0", "method": "textDocument/didChange", "params": {"textDocument": {"uri": "file:///inc.md"}, "contentChanges": [{"range": {"start": {"line": 0, "character": 0}, "end": {"line": 0, "character": 1}}, "text": "值"}]}},
            service=svc_lsp,
            use_oss=False,
        )
        self.assertGreaterEqual(len(inc_res[0]["params"]["diagnostics"]), 1)

        # P0-5: Self-expanding CIPHER rule (before in after) rejected at learn & apply
        self.assertEqual(learn_from_diff("foo", "foobar")["rules_learned"], 0)
        with tempfile.TemporaryDirectory() as td:
            st = WriteHubStore(Path(td) / "cipher.db")
            st.save_diff_rule("foo", "foobar", domain="general")
            p1 = polish_text("foo bar", use_oss=False, store=st)
            self.assertEqual(p1["polished_text"], "foo bar")

        # P0-6: Strict boolean coercion prevents bool("false") == True
        self.assertFalse(coerce_bool("false"))
        self.assertTrue(coerce_bool("true"))
        with self.assertRaises(ValueError):
            coerce_bool("not_a_bool")
        ca = publish_document("critic_apply", "a {++b++} c", accept="false", critic_apply_fn=lambda t, accept=True: {"ok": True, "accepted": accept})
        self.assertFalse(ca["accepted"])

        # P0-7: Non-loopback HTTP bind rejected by default (SECURITY.md)
        with self.assertRaises(ValueError):
            create_http_server("0.0.0.0", 0, with_store=False)

        # P0-8: Zip bomb member rejected cleanly by sanitize.py bounded reader
        with tempfile.TemporaryDirectory() as td:
            zpath = Path(td) / "bomb.zip"
            with zipfile.ZipFile(zpath, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                zf.writestr("huge.txt", "a" * (17 * 1024 * 1024))
            san = audit_repo_sanitization(Path(td), strict=True)
            self.assertFalse(san["passed"])
            self.assertIn("archive-size-limit-exceeded", {f["code"] for f in san["findings"]})

        # P0-12: Detached stages.publish returns ok=False (never vacuous ok=True with no file)
        with temporary_disabled_modules(("stages.publish",)):
            det_pub = publish_document("docx", "# Hi")
            self.assertFalse(det_pub["ok"])

        # P0-13: Corrupted / unwritable SQLite degrades WriteHubService cleanly to stateless
        with tempfile.TemporaryDirectory() as td:
            prev = os.environ.get("WRITEHUB_DATA_DIR")
            os.environ["WRITEHUB_DATA_DIR"] = td
            (Path(td) / "writehub.db").mkdir()  # directory where file expected -> OperationalError
            try:
                svc_bad = WriteHubService(with_store=True)
                self.assertIsNone(svc_bad.store)
                self.assertTrue(bool(svc_bad.store_error))
            finally:
                if prev is None:
                    os.environ.pop("WRITEHUB_DATA_DIR", None)
                else:
                    os.environ["WRITEHUB_DATA_DIR"] = prev

        # P1-15: Calendar year (2024) in assignment_prompt is NOT flagged as unmeasured target
        prov_yr = audit_provenance_boundary("2024 年我们完成了三次发布，实测延迟 12ms。", assignment_prompt="请写一篇 2024 年度总结。", evidence_text="实测延迟 12ms。")
        self.assertTrue(prov_yr["passed"], prov_yr)

        # P1-16 & P1-20: Empty dfquad/pov_firewall raise ValueError; missing bundle files fail ok
        svc_val = WriteHubService(with_store=False)
        with self.assertRaises(ValueError):
            svc_val.editorial("dfquad", nodes=[])
        with self.assertRaises(ValueError):
            svc_val.narrative("pov_firewall", text="x", secrets=[])
        with tempfile.TemporaryDirectory() as td:
            bnd_miss = build_closed_bundle(Path(td), ["missing.md"])
            self.assertFalse(bnd_miss["ok"])
            self.assertEqual(bnd_miss["missing"], ["missing.md"])

        # P1-18 & P2-33: arch-audit rejects nonexistent dir; unclosed fenced code block stays protected
        self.assertFalse(run_arch_audit(Path("/definitely_not_a_real_writehub_path_999"), strict=True)["passed"])
        ir_unc = parse_document("```python\n# 值得注意的是\n")
        self.assertEqual(len(ir_unc.spans), 1)
        self.assertEqual(lint_cn_and_vertical("```python\n# 值得注意的是\n")["findings"], [])

        # P1-19: HTTP malformed JSON field type returns 400 (not 500)
        srv = create_http_server("127.0.0.1", 0, with_store=False)
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        try:
            c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=4)
            c.request("POST", "/api/lint", body=json.dumps({"text": ["not", "a", "str"]}), headers={"Content-Type": "application/json"})
            r400 = c.getresponse(); r400.read()
            self.assertEqual(r400.status, 400)
            c.close()
        finally:
            srv.shutdown(); srv.server_close(); th.join(timeout=2.0)

        # P0-10: CLI --evidence file path reads file contents cleanly
        with tempfile.TemporaryDirectory() as td:
            dr_f = Path(td) / "draft.md"
            ev_f = Path(td) / "notes.md"
            dr_f.write_text("Latency dropped to 12ms.", encoding="utf-8")
            ev_f.write_text("Benchmark proved latency dropped to 12ms.", encoding="utf-8")
            self.assertEqual(cli_main(["fact", "verify", "--file", str(dr_f), "--evidence", str(ev_f)]), 0)


if __name__ == "__main__":
    unittest.main()
