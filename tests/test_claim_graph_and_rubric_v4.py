"""Tests for Task 4: 5-tuple polarity/swap/arithmetic claim_graph & zlib NCD + PARL dynamic_rubric."""

from __future__ import annotations

import unittest

from writehub.claim_graph import build_claim_evidence_graph
from writehub.evidence_lock import extract_evidence_ledger, verify_against_evidence
from writehub.dynamic_rubric import evaluate_against_standard, induce_dynamic_standard


class ClaimGraphAndRubricV4Tests(unittest.TestCase):
    def test_claim_graph_thousands_units_polarity_swap_and_arithmetic(self) -> None:
        self.assertTrue(
            build_claim_evidence_graph("Served 1,200 active users in 1.5s.", "Served 1200 active users in 1500ms.")["passed"]
        )
        self.assertTrue(
            build_claim_evidence_graph("活跃用户突破 1.2万，内存占用仅 2GB。", "活跃用户达 12,000 人，内存占用 2048MB。")["passed"]
        )
        neg = build_claim_evidence_graph("测试通过率高达 42%，保障 3 个节点零宕机。", "测试失败率升至 42%，导致 3 个节点宕机。")
        self.assertFalse(neg["passed"])
        self.assertEqual(neg["nodes"][0]["status"], "contradicted")

        swp = build_claim_evidence_graph("CPU 占用率高达 98%，缓存命中率仅 15%。", "CPU 占用率仅 15%，缓存命中率高达 98%。")
        self.assertFalse(swp["passed"])

        arith_ok = build_claim_evidence_graph(
            "Latency dropped from 120ms to 15ms, an 8x speedup.",
            "Baseline latency 120ms; v4 latency 15ms.",
        )
        self.assertTrue(arith_ok["passed"], arith_ok["nodes"])

        arith_bad = build_claim_evidence_graph(
            "Latency dropped from 120ms to 15ms, a 50x speedup.",
            "Baseline latency 120ms; v4 latency 15ms.",
        )
        self.assertFalse(arith_bad["passed"])

    def test_grouped_amounts_are_distinct_from_standalone_counts(self):
        locked = extract_evidence_ledger("Budget $1200. Retain 1000%.")
        for amount in ("$1,200", "1,200 USD"):
            draft = f"Budget {amount}. Retain 1,000%."
            with self.subTest(amount=amount):
                self.assertEqual(extract_evidence_ledger(draft).numbers, [])
                report = verify_against_evidence(draft, locked, require_anchor_retention=True)
                self.assertTrue(report["passed"], report)
                extra = draft + " Count 1,200. Processed 1,000 files."
                report = verify_against_evidence(extra, locked, require_anchor_retention=True)
                self.assertFalse(report["passed"])
                self.assertCountEqual(report["ungrounded_claims"], ["1,200", "1,000 files"])
        dossier = extract_evidence_ledger("$1,200; 1,000%; 1,000 files; $1,200; 1,200.")
        self.assertEqual(dossier.numbers, ["1,000 files", "1,200"])
        self.assertTrue(verify_against_evidence("Total 1,200. Processed 1,000 files.", dossier)["passed"])

    def test_dynamic_rubric_rejects_gibberish_and_recap_bloat(self) -> None:
        ex = [
            "# 分布式缓存优化实录\n\n我们将热点键分片从单锁拆分为 64 桶无锁环形队列，P99 延迟由 48ms 降至 3.2ms [S1]。\n\n"
            "## 压测边界与反例\n\n当单值超过 2MB 时吞吐下降 18%，因此大对象走独立零拷贝通道 [S2]。"
        ]
        spec = induce_dynamic_standard(ex, domain_id="tech_security_report")
        self.assertTrue(spec["self_validation"]["passed"], spec["self_validation"])
        self.assertGreater(spec["self_validation"]["discriminative_margin"], 15.0)

        gib = evaluate_against_standard(
            "# Gibberish\n\nBlarg snorf 99% [S1]. Zyxwvut qwerty plugh 42ms.",
            spec,
            strict_calibration=True,
        )
        self.assertLess(gib["calibration_score"], 55.0)
        self.assertEqual(gib["band_alignment"], "divergent")

        bloat_para = "无锁环形队列降低了单锁竞争开销。"
        recap = evaluate_against_standard(
            f"# 缓存复盘\n\n{bloat_para} 48ms [S1]。\n\n{bloat_para} {bloat_para} {bloat_para}\n\n{bloat_para} {bloat_para}",
            spec,
            strict_calibration=True,
        )
        self.assertLess(recap["observed_profile"]["marginal_info_gain_min"], 0.25)


if __name__ == "__main__":
    unittest.main()
