"""Comprehensive v8.0 tests + security & regression tests for all Critical/Important adversarial findings."""

from __future__ import annotations

import base64
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from writehub.app.mcp_server import handle_jsonrpc_request
from writehub.app.service import WriteHubService
from writehub.core.doc import format_diagnostics_rdjsonl, format_diagnostics_sarif
from writehub.core.store import WriteHubStore
from writehub.craft.cite_check import _is_crossref_retracted, extract_dois, load_retraction_watch_csv, normalize_doi, verify_bibliography
from writehub.craft.derive_views import build_storyboard_json, build_syndication_feeds, render_svg_card
from writehub.craft.editorial import audit_eq_slop, build_prewrite_plan
from writehub.craft.narrative import export_character_card_v3, verify_world_state
from writehub.craft.voice_span import apply_criticmarkup, build_criticmarkup_diff, compute_stylometrics
from writehub.engines.convert_oss import (
    audit_weavon_loss,
    compile_ink,
    convert_tylax,
    convert_typlite,
    convert_weavon,
    convert_zhconv,
    rasterize_svg_resvg,
    run_lychee_check,
)
from writehub.engines.kb import build_kb_graph, ingest_note
from writehub.engines.lint_oss import run_harper_fix, run_vale_lint
from writehub.engines.media_gpu import call_local_llm, read_aloud_proof
from writehub.engines.registry import find_binary


class TestV8DeepAndBroad(unittest.TestCase):
    def test_sarif_and_rdjsonl_export(self) -> None:
        fnds = [{"engine": "vale", "rule": "ai-tells.FigurativeWorth", "severity": "review_required", "line": 4, "column": 2, "message": "Avoid filler worth noting."}]
        sarif = format_diagnostics_sarif(fnds, uri="README.md")
        self.assertEqual(sarif["version"], "2.1.0")
        self.assertEqual(sarif["runs"][0]["results"][0]["level"], "warning")
        rec = json.loads(format_diagnostics_rdjsonl(fnds, path="README.md").strip())
        self.assertEqual(rec["severity"], "WARNING")
        self.assertEqual(rec["location"]["range"]["start"]["line"], 4)

    def test_cite_normalization_retraction_csv_and_ssrf_guard(self) -> None:
        self.assertEqual(normalize_doi("https://doi.org/10.1000/XYZ123."), "10.1000/xyz123")
        self.assertEqual(normalize_doi("doi:10.1000/ABC"), "10.1000/abc")
        self.assertTrue(_is_crossref_retracted({"updated-by": [{"type": "retraction"}]}))
        self.assertTrue(_is_crossref_retracted({"relation": {"is-retracted-by": [{"id": "10.1/r"}]}}))
        self.assertFalse(_is_crossref_retracted({"update-to": [{"type": "retraction"}]}))
        dois = extract_dois("See https://doi.org/10.1145/1234567.8901234 and 10.1000/xyz123.")
        self.assertEqual(dois, ["10.1145/1234567.8901234", "10.1000/xyz123"])
        with tempfile.TemporaryDirectory() as td:
            st = WriteHubStore(Path(td) / "wh.db")
            csv_p = Path(td) / "rw.csv"
            # Real Retraction Watch M/D/YYYY date format!
            csv_p.write_text("OriginalPaperDOI,Title,OriginalPaperDate,RetractionDOI\n10.1000/bad1,Bad Study,3/15/2019 0:00,10.1000/ret1\n", encoding="utf-8")
            self.assertEqual(load_retraction_watch_csv(csv_p, st)["loaded"], 1)
            self.assertEqual(st.get_cached_doi("10.1000/bad1")["year"], 2019)
            # Monotonic retraction: cannot be downgraded to False.
            st.upsert_cached_doi("10.1000/bad1", title="Bad Study", year=2019, retracted=False, pulled=False, source="weaker")
            self.assertTrue(st.get_cached_doi("10.1000/bad1")["retracted"])
            bib = "@article{k1, title={Bad Study}, year={2019}, doi={https://doi.org/10.1000/bad1}}"
            rep = verify_bibliography(bib, store=st, verify_live=False)
            self.assertFalse(rep["passed"])
            self.assertEqual(rep["entries"][0]["verdict"], "retracted")
        from writehub.craft.cite_check import _fetch_json_https
        with self.assertRaises(ValueError):
            _fetch_json_https("http://127.0.0.1:8080/evil")

    def test_stylometrics_criticmarkup_and_nst_world_state_regressions(self) -> None:
        m = compute_stylometrics("Systems fail when caches drift silently across nodes. Logs expose the root cause fast.")
        self.assertGreater(m["shannon_entropy"], 2.0)
        cm = build_criticmarkup_diff("The old cat sat.", "The quick cat leaped.")
        self.assertTrue(cm["ok"])
        self.assertEqual(apply_criticmarkup(cm["criticmarkup"], accept=True)["text"], "The quick cat leaped.")
        self.assertEqual(apply_criticmarkup(cm["criticmarkup"], accept=False)["text"], "The old cat sat.")
        self.assertEqual(apply_criticmarkup("Keep {==highlighted==}{>>note<<} text.")["text"], "Keep highlighted text.")
        self.assertFalse(build_criticmarkup_diff("a", "b++}c")["ok"])
        # NST timeline regression fails passed & flashbacks do NOT clobber high-water mark!
        ws = verify_world_state(["第10天，林峰来到青云城。", "回忆第2天，林峰练剑。", "第5天，林峰出发。"])
        self.assertFalse(ws["passed"])
        self.assertIn("nst-timeline-regression", {c["code"] for c in ws["contradictions"]})
        ws2 = verify_world_state(["第5天，林峰已死。", "第6天，林峰起身拔剑。"])
        self.assertFalse(ws2["passed"])
        self.assertIn("lore-dead-character-acting", {c["code"] for c in ws2["contradictions"]})
        self.assertEqual(export_character_card_v3("Lin Feng", description="Swordsman")["card"]["spec"], "chara_card_v3")

    def test_security_confinement_http_mcp_ssrf_and_kb_graph(self) -> None:
        # Loopback SSRF path/fragment/query injection blocked
        for bad_u in ("https://evil.example.com", "http://127.0.0.1:5290/api/act#", "http://127.0.0.1:5292/api/publish?x=1"):
            r = call_local_llm("hi", server_url=bad_u)
            self.assertFalse(r["ok"])
            self.assertIn("SSRF", r["error"])
        # Ink INCLUDE & resvg external href rejected
        with self.assertRaises(ValueError):
            compile_ink("INCLUDE secret.ink\nHello\n")
        with self.assertRaises(ValueError):
            rasterize_svg_resvg('<svg xmlns="http://www.w3.org/2000/svg"><image href="file:///C:/Windows/win.ini"/></svg>')
        # Lychee file:// host oracle blocked without trusted base_dir
        lk_oracle = run_lychee_check("[a](file:///C:/Windows/win.ini)", offline=True)
        self.assertEqual(lk_oracle["findings"][0]["rule"], "disallowed-file-scheme")
        # HTTP-confined MCP blocks privileged admin/capture/fact mutations
        svc = WriteHubService(with_store=False)
        res_adm = handle_jsonrpc_request({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "wh_admin", "arguments": {"action": "disable", "module_id": "craft.cn_lint"}}}, service=svc, http_confined=True)
        self.assertIn("error", res_adm)
        # KB graph duplicate stems & self-link exclusion
        with tempfile.TemporaryDirectory() as td:
            kb = Path(td)
            ingest_note(kb, title="Dup", content="Self link [[raw/dup]] only.", subdir="raw")
            ingest_note(kb, title="Dup", content="Another dup.", subdir="sources")
            g = build_kb_graph(kb)
            self.assertEqual(g["notes_count"], 2)
            self.assertIn("raw/dup.md", g["unlinked_raw"])
            self.assertIn("sources/dup.md", g["orphans"])

    def test_editorial_prewrite_eq_slop_storyboard_feeds_and_read_aloud(self) -> None:
        self.assertIn("[RETRIEVE:", build_prewrite_plan("Local-First Engines", target_words=2400)["outline_markdown"])
        eq = audit_eq_slop("We delve into a tapestry of innovation. Ultimately, the future is a testament to the power of unity.")
        self.assertFalse(eq["passed"])
        # Protected code block should NOT trigger EQ slop!
        self.assertTrue(audit_eq_slop("```txt\ndelve into a tapestry of innovation\n```\nClear prose.").get("passed"))
        sb = build_storyboard_json("# Intro\n\nFirst beat explains latency.\n\n## Proof\n\nSecond beat shows 4x gain.")
        self.assertEqual(sb["target"], "hyperframes")
        self.assertEqual(sb["podcast_chapters"]["version"], "1.2.0")
        feeds = build_syndication_feeds([{"title": "Launch\x00", "url": "javascript:alert(1)", "summary": "Live now"}])
        self.assertNotIn("javascript:", feeds["rss_xml"])
        self.assertIn("jsonfeed.org/version/1.1", feeds["json_feed"])
        self.assertFalse(read_aloud_proof("Short line.\n" + "word " * 45 + ".")["passed"])

    def test_live_2026_oss_binaries_and_multiline_harper_regression(self) -> None:
        if find_binary("weavon"):
            r = convert_weavon("# Hello\n\nWorld.", to_fmt="docx")
            self.assertTrue(r["ok"] and r["byte_length"] > 500)
            # Sandbox guard: local file image MUST NOT be embedded in EPUB!
            ep = convert_weavon("![x](C:/Windows/win.ini)", to_fmt="epub")
            if ep.get("ok") and ep.get("content_base64"):
                with zipfile.ZipFile(io.BytesIO(base64.b64decode(ep["content_base64"]))) as zf:
                    self.assertFalse(any("win.ini" in n.lower() or n.lower().endswith(".ini") for n in zf.namelist()))
            self.assertTrue(audit_weavon_loss("# Title\n\nBody.", to_fmt="docx")["ok"])
        if find_binary("lychee"):
            lk = run_lychee_check("Broken ref: [missing](./does_not_exist_12345.md)\n", offline=True)
            self.assertTrue(lk["ok"] and lk["errors_count"] >= 1)
        if find_binary("t2l"):
            self.assertIn("Hello", convert_tylax("= Hello\n\n$a + b = c$\n", direction="t2l")["text"])
        if find_binary("typlite"):
            self.assertIn("Hello", convert_typlite("= Hello\n\nSimple paragraph.\n")["markdown"])
        if find_binary("zhconv"):
            self.assertIn("軟體", convert_zhconv("软件工程与服务器", variant="zh-TW")["text"])
        if find_binary("resvg"):
            card = render_svg_card("WriteHub v8", "Fast local Rust engines.", rasterize_png=True)
            self.assertTrue(card["png"]["ok"] and card.get("png_base64"))
        if find_binary("inklecate"):
            self.assertIn("inkVersion", compile_ink("Hello world!\n* [Go] Done.\n-> END\n")["story_json"])
        if find_binary("harper-cli"):
            # Critical regression: multi-line LF & CRLF MUST NOT corrupt offsets on Windows!
            self.assertEqual(run_harper_fix("Line one.\nThis is an test.")["text"], "Line one.\nThis is a test.")
            self.assertEqual(run_harper_fix("Line one.\r\nThis is an test.")["text"], "Line one.\r\nThis is a test.")
        if find_binary("vale"):
            vr = run_vale_lint("It is worth noting that this tool carries weight.", profile_id="technical_doc")
            self.assertTrue(vr["ok"] and vr["available"])

    def test_existing_modules_v8_depth_upgrades(self) -> None:
        from writehub.craft.editorial import compare_drafts_style_controlled
        from writehub.craft.epub3 import compile_epub3
        from writehub.craft.fact_verify import verify_claims
        from writehub.craft.redline_docx import build_docx
        from writehub.engines.convert_oss import diff_weavon
        from writehub.engines.draftbox import prepare_draftbox
        from writehub.engines.publish_oss import markdown_to_typst

        # 1. Typst: real Markdown tables, lists, GB/T 7714 CSL & json() data binding
        typ = markdown_to_typst("| Metric | Value |\n| --- | --- |\n| P99 | 2.4ms |\n\n- **Fast** `rust`", title="Bench", bib_filename="refs.bib", bib_style="gb-7714-2015-numeric", data_filename="data.json")
        self.assertIn("#table(columns: 2", typ)
        self.assertIn('style: "gb-7714-2015-numeric"', typ)
        self.assertIn('#let data = json("data.json")', typ)
        # 2. Fact verify: exact evidence_quote & evidence_line attribution
        fv = verify_claims("P99 latency dropped to 2.4ms.", "Benchmark proved P99 latency dropped to 2.4ms on Linux.")
        self.assertTrue(fv["passed"] and fv["claims"][0]["evidence_line"] == 1 and "2.4ms" in fv["claims"][0]["evidence_quote"])
        # 3. DOCX & EPUB3: real tables & lists
        dx = build_docx("| ColA | ColB |\n| --- | --- |\n| 1 | 2 |\n\n- Item one", title="TableDoc")
        with zipfile.ZipFile(io.BytesIO(base64.b64decode(dx["docx_base64"]))) as zf:
            self.assertIn("<w:tbl>", zf.read("word/document.xml").decode("utf-8"))
        ep = compile_epub3("# Ch1\n\n| A | B |\n| --- | --- |\n| x | y |\n\n- bullet", title="Book")
        with zipfile.ZipFile(io.BytesIO(base64.b64decode(ep["epub_base64"]))) as zf:
            ch1 = zf.read("OEBPS/ch001.xhtml").decode("utf-8")
            self.assertIn("<table>", ch1)
            self.assertIn("<ul>", ch1)
        # 4. Draftbox CF Pages: Mintlify-2026 RSS + Atom + JSON Feed + llms-full.txt
        db = prepare_draftbox("Release", "# Release\n\nBody text.", target="cf_pages_bundle")
        self.assertTrue({"rss.xml", "atom.xml", "feed.json", "llms-full.txt"}.issubset(set(db["files"])))
        # 5. Arena-Hard-v2.0 + WritingBench style-controlled comparator
        cmp_r = compare_drafts_style_controlled("Latency dropped from 48ms to 2.4ms across 12,000 QPS.", "We delve into a tapestry of innovation. Ultimately, the future is a testament to the power of unity.", evidence_text="48ms 2.4ms 12,000 QPS")
        self.assertEqual(cmp_r["winner"], "A")
        # 6. Weavon semantic diff -> Word Track Changes DOCX when installed
        if find_binary("weavon"):
            wd = diff_weavon("Old latency was 48ms.", "New latency is 2.4ms.", to_fmt="docx")
            self.assertTrue(wd["ok"] and wd["byte_length"] > 500)


if __name__ == "__main__":
    unittest.main()
