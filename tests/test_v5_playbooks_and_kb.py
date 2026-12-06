"""Wave 3 tests: master editorial playbooks, reverse de-spin forensics & local living Markdown KB."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from writehub.adapters.local_kb import (
    build_closed_evidence_bundle,
    check_docs_drift,
    expand_partials,
    ingest_source,
    lint_kb,
    query_kb,
)
from writehub.plugins.editorial_playbooks import analyze_de_spin, run_editorial_playbook
from writehub.renderers.docx_native import render_redline_docx


class V5PlaybooksAndKBTests(unittest.TestCase):
    def test_five_master_editorial_playbooks(self) -> None:
        prfaq = run_editorial_playbook("# Product Launch\n- fast\n- cheap\n- easy\n- cool\n- smart\n- bold", "amazon_prfaq")
        self.assertFalse(prfaq["passed"])
        codes = {f["rule_id"] for f in prfaq["findings"]}
        self.assertIn("prfaq-bullet-heavy", codes)
        self.assertIn("prfaq-missing-external-faq", codes)

        ghost = run_editorial_playbook("## 营收分析\n\n数据见表。\n\n## 企业客户贡献 62% 营收并驱动续费增长\n\n附季度明细表。", "mckinsey_ghost_deck")
        self.assertFalse(ghost["passed"])
        self.assertEqual(len(ghost["horizontal_storyline"]), 2)
        self.assertTrue(any(f["rule_id"] == "ghost-deck-non-action-title" for f in ghost["findings"]))

        pm = run_editorial_playbook(
            "## 本期要做\n导出红线和语音输入。\n\n## 本期不做\n语音输入\n\n## 验收标准\n导出可在 Word 打开。",
            "pm_scope_lock",
            spec={"out_of_scope": ["语音输入"]},
        )
        self.assertFalse(pm["passed"])
        self.assertTrue(any(f["rule_id"] == "pm-out-of-scope-leak" for f in pm["findings"]))

        ce = run_editorial_playbook("多位消息人士称该公司涉嫌造假，涉案金额达 1200 万元。", "controlled_explosion")
        self.assertGreaterEqual(len(ce["verification_checklist"]), 2)
        self.assertTrue(any(f["rule_id"] == "reuters-plural-single-source" for f in ce["findings"]))

        legal_src = "Vendor liability shall be unlimited and payment is Net 90 at our sole discretion."
        leg = run_editorial_playbook(legal_src, "legal_playbook")
        self.assertFalse(leg["passed"])
        self.assertGreaterEqual(len(leg["redline_edits"]), 3)
        # End-to-end chain: legal playbook -> Word Track Changes .docx!
        red = render_redline_docx(legal_src, edits=leg["redline_edits"])
        self.assertTrue(red["ok"])
        self.assertGreaterEqual(red["revisions_count"], 3)

    def test_reverse_de_spin_forensics(self) -> None:
        pitch = (
            "本产品颠覆性完美解决企业全部痛点，因此必然实现业绩翻倍。"
            "实际交付耗时 14 天，费用 3 万元。本公司保留最终解释权。"
        )
        rep = analyze_de_spin(pitch)
        self.assertTrue(rep["ok"])
        self.assertTrue(rep["concrete_commitments"])
        self.assertTrue(rep["manipulation_tiers"]["framing_spin"])
        self.assertTrue(rep["manipulation_tiers"]["causal_distortion"])
        self.assertTrue(rep["manipulation_tiers"]["omission_smuggling"])
        self.assertGreaterEqual(len(rep["pushback_questions"]), 2)

    def test_local_kb_ingest_query_lint_partials_closed_bundle_and_drift(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ingest_source(root, title="Latency Note", content="实测延迟为 12ms，参见 [[missing-note]]。", source_url="https://example.com/bench", timestamp="03:12")
            ingest_source(root, title="Second Note", content="实测延迟为 45ms，链接 [[latency-note]]。")
            q = query_kb(root, "实测延迟")
            self.assertEqual(len(q["hits"]), 2)
            self.assertEqual(q["hits"][0]["source_timestamp"] or q["hits"][1]["source_timestamp"], "03:12")

            lint = lint_kb(root)
            codes = {i["code"] for i in lint["issues"]}
            self.assertIn("kb-broken-wikilink", codes)
            self.assertIn("kb-numeric-contradiction", codes)

            pdir = root / "partials"
            pdir.mkdir()
            (pdir / "pricing.md").write_text("Standard plan is $29/mo.", encoding="utf-8")
            exp = expand_partials("Pricing: {{include:partials/pricing.md}}", root)
            self.assertTrue(exp["ok"])
            self.assertIn("$29/mo", exp["text"])

            bundle = build_closed_evidence_bundle(root, ["sources/latency-note.md"])
            self.assertTrue(bundle["closed_system"])
            self.assertIn("12ms", bundle["evidence_text"])

            (root / "src").mkdir()
            (root / "src" / "real.py").write_text("x = 1\n", encoding="utf-8")
            (root / "doc1.md").write_text("See `src/real.py` and `src/deleted.py` for endpoint details.", encoding="utf-8")
            (root / "doc2.md").write_text("Configure the route carefully.", encoding="utf-8")
            drift = check_docs_drift(root, docs_paths=[root / "doc1.md", root / "doc2.md"], glossary_pairs=[("endpoint", "route")])
            dcodes = {i["code"] for i in drift["issues"]}
            self.assertIn("docs-stale-path", dcodes)
            self.assertIn("docs-terminology-drift", dcodes)


if __name__ == "__main__":
    unittest.main()
