"""Whole-branch final review regression tests (Critical #1-#4, Important #5-#9, Minor #10-#12)."""

from __future__ import annotations

import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
import urllib.request

from writehub.adapters.cite_verifier import verify_bibliography
from writehub.adapters.rewrite_runner import run_local_sidecar_rewrite
from writehub.cli import main as cli_main
from writehub.http_server import create_http_server
from writehub.kernel.arch_linter import audit_architecture
from writehub.kernel.module_bus import invoke_capability, swap_slot_provider
from writehub.kernel.polisher_core import polish_text
from writehub.kernel.rule_engine import lint_text
from writehub.kernel.store import WriteHubStore
from writehub.plugins.claim_graph import build_claim_evidence_graph
from writehub.surfaces.auditor import run_unified_audit
from writehub.surfaces.bootstrap import bootstrap_from_corpus
from writehub.surfaces.deriver import derive_multi_views


class _FakeHTTPResp:
    def __init__(self, payload: dict, status: int = 200) -> None:
        self._bytes = json.dumps(payload).encode("utf-8")
        self.status = status

    def read(self) -> bytes:
        return self._bytes

    def __enter__(self) -> "_FakeHTTPResp":
        return self

    def __exit__(self, *args: object) -> None:
        return None


class FinalReviewRegressionTests(unittest.TestCase):
    def test_critical1_online_cite_verifier_sqlite_cache_s2_and_title_jaccard(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            st = WriteHubStore(Path(tmp) / "wh.db")
            seen_urls: list[str] = []

            def fake_urlopen(req: object, timeout: float = 2.5) -> _FakeHTTPResp:
                url = req.full_url if hasattr(req, "full_url") else str(req)
                seen_urls.append(url)
                if "semanticscholar.org" in url and "Quantum" in url:
                    return _FakeHTTPResp({
                        "data": [{
                            "title": "Quantum Lattice Routing in Modular Kernels",
                            "year": 2025,
                            "venue": "OSDI",
                            "authors": [{"name": "Ada Lovelace"}],
                            "externalIds": {"DOI": "10.1000/qlr.2025"},
                            "abstract": "Quantum lattice routing lowers tail latency.",
                        }],
                    })
                if "openalex.org" in url and "Fabricated" in url:
                    return _FakeHTTPResp({
                        "results": [{
                            "id": "https://openalex.org/W1",
                            "title": "Completely Unrelated Agricultural Soil Study",
                            "publication_year": 2019,
                            "authorships": [{"author": {"display_name": "Bob Farmer"}}],
                        }],
                    })
                return _FakeHTTPResp({})

            bib_ok = "@inproceedings{lovelace2025, title={Quantum Lattice Routing in Modular Kernels}, author={Ada Lovelace}, year={2025}, booktitle={OSDI}}"
            bib_fake = "@article{ghost2026, title={Fabricated Hyperdimensional Compiler Hallucination}, author={Nobody}, year={2026}}"
            with patch("urllib.request.urlopen", side_effect=fake_urlopen):
                r1 = verify_bibliography(bib_ok, allow_online=True, store=st)
                self.assertTrue(r1["passed"], r1)
                self.assertEqual(r1["entries"][0]["verdict"], "verified")
                self.assertTrue(any("semanticscholar.org" in u for u in seen_urls))

                r_fake = verify_bibliography(bib_fake, allow_online=True, store=st)
                self.assertEqual(r_fake["entries"][0]["verdict"], "fabricated_not_found")

            # Second call for bib_ok must hit SQLite verified_citations cache with network blocked
            with patch("urllib.request.urlopen", side_effect=AssertionError("Should hit SQLite cache")):
                r2 = verify_bibliography(bib_ok, allow_online=True, store=st)
                self.assertEqual(r2["entries"][0]["verdict"], "verified")

    def test_critical2_bootstrap_chinese_corpus_extracts_compounds_without_type_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cdir = Path(tmp) / "corpus"
            cdir.mkdir()
            (cdir / "zh_note.md").write_text(
                "# 架构复盘\n\n模块化微内核通过单向契约注册表消除了跨层隐式耦合，实测模块化微内核延迟稳定在 1.2ms，单向契约注册表支持一键热插拔。\n",
                encoding="utf-8",
            )
            st = WriteHubStore(Path(tmp) / "boot.db")
            res = bootstrap_from_corpus(cdir, store=st)
            self.assertTrue(res["ok"])
            self.assertGreaterEqual(res["memories_created"], 1)

    def test_critical3_entity_swap_shared_noun_directional_polarity_and_delta_pct(self) -> None:
        swap_en = build_claim_evidence_graph(
            "Read latency 98ms, Write latency 15ms.",
            "Read latency 15ms, Write latency 98ms.",
            strict_provenance=True,
        )
        self.assertFalse(swap_en["passed"], swap_en)

        swap_zh = build_claim_evidence_graph(
            "CPU 占用率 98%，GPU 占用率 15%。",
            "CPU 占用率 15%，GPU 占用率 98%。",
            strict_provenance=True,
        )
        self.assertFalse(swap_zh["passed"], swap_zh)

        swap_and = build_claim_evidence_graph(
            "CPU 98% and Cache 15%.",
            "CPU 15% and Cache 98%.",
            strict_provenance=True,
        )
        self.assertFalse(swap_and["passed"], swap_and)

        dir_flip = build_claim_evidence_graph(
            "系统延迟上升 42%。",
            "系统延迟下降 42%。",
            strict_provenance=True,
        )
        self.assertFalse(dir_flip["passed"], dir_flip)

        delta_ok = build_claim_evidence_graph(
            "Latency dropped from 100ms to 75ms, a 25% reduction.",
            "Baseline latency 100ms; v4 latency 75ms.",
            strict_provenance=True,
        )
        self.assertTrue(delta_ok["passed"], delta_ok)

        reg_speedup = build_claim_evidence_graph(
            "Latency went from 15ms to 120ms, achieving an 8x speedup.",
            "Baseline latency 15ms; new latency 120ms.",
            strict_provenance=True,
        )
        self.assertFalse(reg_speedup["passed"], reg_speedup)

    def test_critical4_cli_pipeline_cite_offline_and_context_matrix_aliases(self) -> None:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(cli_main(["pipeline", "--text", "值得注意的是，延迟 12ms。", "--action", "polish", "--json"]), 0)
            self.assertEqual(cli_main(["cite-check", "--text", "@article{k2025, title={Test}, author={Lee}, year={2025}}", "--offline", "--json"]), 0)
            self.assertEqual(cli_main(["context-matrix", "--domain", "general_prose_biz", "--json"]), 0)

    def test_important5_6_7_studio_live_contracts_slot_swap_and_nli_loopback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            old_home = os.environ.get("WRITEHUB_HOME")
            os.environ["WRITEHUB_HOME"] = tmp
            try:
                swap_slot_provider("docx_renderer", "noop")
                receipts: list[dict] = []
                arts = derive_multi_views("# Title\n\nBody text.", ["docx"], module_receipts=receipts)
                self.assertEqual(len(arts), 0)
                self.assertEqual(receipts[0]["status"], "DETACHED")

                srv = create_http_server("127.0.0.1", 0, with_store=False)
                port = srv.server_address[1]
                th = threading.Thread(target=srv.serve_forever, daemon=True)
                th.start()
                try:
                    req_mod = urllib.request.Request(
                        f"http://127.0.0.1:{port}/api/modules",
                        data=json.dumps({"action": "disable", "module_id": "copy_arena"}).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with urllib.request.urlopen(req_mod, timeout=3.0) as r_mod:
                        out_mod = json.loads(r_mod.read().decode("utf-8"))
                        self.assertTrue(out_mod["ok"])
                        self.assertFalse(out_mod["enabled"])

                    req_aud = urllib.request.Request(
                        f"http://127.0.0.1:{port}/api/audit",
                        data=json.dumps({"text": "我们进行了深入的探讨。", "domain_id": "general_prose_biz"}).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with urllib.request.urlopen(req_aud, timeout=3.0) as r_aud:
                        out_aud = json.loads(r_aud.read().decode("utf-8"))
                        self.assertTrue(out_aud.get("span_rewrites"), out_aud)
                finally:
                    srv.shutdown()
                    srv.server_close()
                    th.join(timeout=2.0)
            finally:
                if old_home is None:
                    os.environ.pop("WRITEHUB_HOME", None)
                else:
                    os.environ["WRITEHUB_HOME"] = old_home

        # Local NLI verdict alignment + remote SSRF rejection in rewrite_runner
        with patch("writehub.plugins.claim_graph.invoke_capability", side_effect=lambda cap, payload, fallback_fn: (
            {"ok": True, "used_fallback": False, "result": {"status": "ok", "verdict": "entailed"}}
            if cap == "nli_entailment"
            else {"ok": True, "used_fallback": True, "result": fallback_fn()}
        )):
            cg_nli = build_claim_evidence_graph("服务支持跨进程秒级恢复。", "具备故障自愈能力（100ms）。", strict_provenance=True, use_local_nli=True)
            self.assertTrue(cg_nli["passed"], cg_nli)

        old_llama = os.environ.get("WRITEHUB_LLAMA_URL")
        os.environ["WRITEHUB_LLAMA_URL"] = "http://evil.attacker.invalid:8081/v1/chat/completions"
        try:
            with patch("urllib.request.urlopen", side_effect=AssertionError("Remote URL must be blocked")):
                rw_res = run_local_sidecar_rewrite("值得注意的是，实测延迟 12ms。")
                self.assertEqual(rw_res["provider"], "deterministic_fallback")
        finally:
            if old_llama is None:
                os.environ.pop("WRITEHUB_LLAMA_URL", None)
            else:
                os.environ["WRITEHUB_LLAMA_URL"] = old_llama

    def test_important8_9_minor10_11_line_numbers_masked_rules_polisher_and_vitality_decoupling(self) -> None:
        # 1. Line number preservation on dialogue-masked ("md": true) rules
        story = "\n".join([f"第{i}行：“他瞳孔微缩，喉结微滚，呼吸一滞。”" for i in range(1, 9)] + ["第9行旁白：他瞳孔微缩，喉结微滚，呼吸一滞。"])
        lr_story = lint_text(story, "novel_male")
        hits_story = [f for f in lr_story.findings if f.rule_id == "male-stock-facial-tell"]
        self.assertEqual(len(hits_story), 1)
        self.assertEqual(hits_story[0].line, 9)

        # 2. Placeholder \cite{todo} & raw arXiv URL fire, while "societal." does not false-fire
        lr_acad_bad = lint_text("Prior work \\cite{todo} at https://arxiv.org/abs/2401.00001 shows X.", "academic_paper")
        rids_bad = {f.rule_id for f in lr_acad_bad.findings}
        self.assertIn("acad-placeholder-ref", rids_bad)
        self.assertIn("acad-raw-url-in-body", rids_bad)

        lr_acad_ok = lint_text("This change is societal. Bake a cookie. Hammer the metal.", "academic_paper")
        self.assertNotIn("acad-unpaired-latin-abbrev", {f.rule_id for f in lr_acad_ok.findings})

        # 3. 4 previously unreachable polisher regex branches
        pol = polish_text("It is important to note that with respect to X, To summarize, this prove beyond doubt.", domain_id="tech_security_report", mode="full")
        self.assertNotIn("It is important to note that", pol["polished_text"])
        self.assertNotIn("with respect to", pol["polished_text"].lower())
        self.assertNotIn("To summarize,", pol["polished_text"])
        self.assertIn("demonstrates empirically", pol["polished_text"])

        # 4. Disabling editorial_council keeps vitality_guard active in run_unified_audit
        old_dis = os.environ.get("WRITEHUB_DISABLE_MODULES")
        os.environ["WRITEHUB_DISABLE_MODULES"] = "editorial_council"
        try:
            rep = run_unified_audit("双方展开了激烈的交锋。风波终于尘埃落定。", "novel_male")
            all_rids = {f["rule_id"] for f in rep.lint.get("plugin_findings", ())}
            self.assertIn("novel-bureaucratic-outline-prose", all_rids)
            self.assertIn("novel-dead-chapter-ending", all_rids)
        finally:
            if old_dis is None:
                os.environ.pop("WRITEHUB_DISABLE_MODULES", None)
            else:
                os.environ["WRITEHUB_DISABLE_MODULES"] = old_dis

        # 5. Relative stealth import_module & ellipsis except caught by arch_linter
        with tempfile.TemporaryDirectory() as tmp:
            fake = Path(tmp)
            pdir = fake / "writehub" / "plugins"
            pdir.mkdir(parents=True)
            (pdir / "sneaky.py").write_text(
                '"""Sneaky plugin."""\nimport importlib\ndef f():\n    try:\n        return importlib.import_module("..adapters.wsc_bridge", __package__)\n    except Exception:\n        ...\n',
                encoding="utf-8",
            )
            rep_arch = audit_architecture(fake, strict=True)
            codes = {v["code"] for v in rep_arch["violations"]}
            self.assertIn("cross-slot-import", codes)
            self.assertIn("silent-bare-except", codes)


if __name__ == "__main__":
    unittest.main()
