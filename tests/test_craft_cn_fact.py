"""Craft tests: Chinese lint/polish idempotency, 5-state fact engine, data-bound prose & BibTeX verification."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from writehub.stages.truth.cite_check import verify_bibliography
from writehub.stages.craft.cn_lint import audit_aigc_fp_risk, build_origin_proof_bundle, lint_cn_and_vertical
from writehub.stages.craft.cn_polish import learn_from_diff, polish_text
from writehub.stages.truth.fact_verify import audit_summary_disagreement, check_bound_prose_drift, compile_data_bound_prose, verify_claims


class TestCraftCnAndFact(unittest.TestCase):
    def test_cn_lint_negation_and_line_accuracy(self) -> None:
        doc = "---\ntitle: Demo\n---\n\nAvoid .5 mg dosing.\n口服 .5 mg 制剂。\n"
        rep = lint_cn_and_vertical(doc, "medical_clinical")
        self.assertEqual(rep["blocking_count"], 1)
        self.assertEqual(rep["findings"][0]["line"], 6)
        # Regression: printf placeholder regex must NOT mask '100% cure guaranteed'
        med = lint_cn_and_vertical("We offer 100% cure guaranteed.", "medical_clinical")
        self.assertEqual(med["blocking_count"], 1)
        # Regression: negation with intervening verb must exempt '禁止使用全网最低价'
        neg_ad = lint_cn_and_vertical("合规要求：禁止使用全网最低价宣传。", "ecommerce_listing")
        self.assertEqual(neg_ad["blocking_count"], 0)
        # Regression: nested list must NOT be blinded by indented_code
        nested = lint_cn_and_vertical("- 项目\n    - 子项：全网最低价", "ecommerce_listing")
        self.assertEqual(nested["blocking_count"], 1)
        # Regression: double opener must polish idempotently in 1 pass
        d1 = polish_text("值得注意的是，值得注意的是，延时降至 12ms。", mode="balanced")
        d2 = polish_text(d1["polished_text"], mode="balanced")
        self.assertEqual(d1["polished_text"], d2["polished_text"])

    def test_polish_idempotency_and_pua_invariants(self) -> None:
        src = "值得注意的是，欢迎%s查看 $x_i$ 与 `a = \"\\ue000 keep\"` 以及 https://example.org/a?b=1。\n\nPure English paragraph stays untouched."
        r1 = polish_text(src, domain_id="bilingual_localization", mode="full")
        r2 = polish_text(r1["polished_text"], domain_id="bilingual_localization", mode="full")
        self.assertTrue(r1["invariants_verified"])
        self.assertEqual(r1["polished_text"], r2["polished_text"])
        self.assertIn("`a = \"\\ue000 keep\"`", r1["polished_text"])
        self.assertIn("Pure English paragraph stays untouched.", r1["polished_text"])
        ld = learn_from_diff("总而言之我们完成了发布。", "我们按时完成了发布。")
        self.assertEqual(ld["rules_learned"], 1)

    def test_aigc_fp_and_origin_proof_zip(self) -> None:
        robot = "首先，系统进行了优化。其次，方案实现了提升。再次，流程得到了改进。最后，综上所述，总体而言一切顺利。"
        ar = audit_aigc_fp_risk(robot)
        self.assertGreaterEqual(ar["signals_triggered"], 1)
        with tempfile.TemporaryDirectory() as tmp:
            zp = Path(tmp) / "origin.zip"
            res = build_origin_proof_bundle("d1", "Final draft.", snapshots=[{"timestamp": "2026-01-01", "text": "v1"}], out_zip=zp)
            self.assertTrue(res["ok"] and zp.is_file())

    def test_five_state_verifier_and_data_bindings(self) -> None:
        ev = "Latency dropped from 120ms to 15ms only on Linux. Q3 revenue change was -20%."
        ok_rep = verify_claims("Latency dropped from 120ms to 15ms, an 8x speedup.", ev)
        self.assertTrue(ok_rep["passed"])
        self.assertGreaterEqual(len(ok_rep["caveat_warnings"]), 1)

        bad_rep = verify_claims("Q3 revenue change was +20%.", ev)
        self.assertFalse(bad_rep["passed"])
        self.assertEqual(bad_rep["counts"]["CONTRADICTED"], 1)

        abs_rep = verify_claims("I think this might be nice?", ev)
        self.assertEqual(abs_rep["counts"]["ABSTAINED"], 1)

        dis = audit_summary_disagreement(ev, ["Latency dropped 8x only on Linux.", "Latency did not drop at all."])
        self.assertFalse(dis["passed"])
        self.assertTrue(dis["decision_flip"])

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "m.csv").write_text("team,score\nalpha,92\nbeta,88\n", encoding="utf-8")
            (root / "cfg.json").write_text('{"ver": "7.0"}', encoding="utf-8")
            (root / "k.env").write_text("PORT=5292\n", encoding="utf-8")
            comp = compile_data_bound_prose(
                "Mean {{csv:m.csv#col=score,agg=mean}}, v{{json:cfg.json#ver}}, port {{kv:k.env#PORT}}.",
                base_dir=root,
            )
            self.assertEqual(comp["rendered_text"], "Mean 90, v7.0, port 5292.")
            self.assertTrue(check_bound_prose_drift(comp["rendered_text"], comp["bindings"], base_dir=root)["passed"])
            (root / "k.env").write_text("PORT=9999\n", encoding="utf-8")
            self.assertFalse(check_bound_prose_drift(comp["rendered_text"], comp["bindings"], base_dir=root)["passed"])

    def test_bibtex_fail_honest_on_empty_and_bad_entries(self) -> None:
        self.assertFalse(verify_bibliography("not bibtex at all")["passed"])
        idx = [{"doi": "10.1000/ok", "title": "Real Paper", "year": 2024, "retracted": False}]
        good = verify_bibliography("@article{k1, title={Real Paper}, year={2024}, doi={10.1000/ok}}", custom_index=idx)
        self.assertTrue(good["passed"])
        hijack = verify_bibliography("@article{k2, title={Fake Title}, year={2024}, doi={10.1000/ok}}", custom_index=idx)
        self.assertFalse(hijack["passed"])
        self.assertEqual(hijack["entries"][0]["verdict"], "hijacked_doi")


if __name__ == "__main__":
    unittest.main()
