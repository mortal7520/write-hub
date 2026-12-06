"""Wave 2 tests for local_gpu_engine (perplexity heatmap + Pareto evolutionary selector)."""

from __future__ import annotations

import unittest

from writehub.adapters.local_gpu_engine import analyze_sentence_perplexity, evolve_candidates_pareto


class V6GpuAndParetoTests(unittest.TestCase):
    def test_perplexity_heatmap_flags_cliche_sentences_honestly(self) -> None:
        text = (
            "值得注意的是，众所周知，这是一场赋能生态闭环的深度探讨，迈上新台阶。\n"
            "我们在 Windows 11 上连续压测 60 次，P99 延迟从 120ms 降到 1.1ms，内存峰值 42MB。\n"
        )
        rep = analyze_sentence_perplexity(text, allow_live_server=False)
        self.assertTrue(rep["ok"])
        self.assertEqual(rep["engine"], "calibrated_bigram_entropy")
        self.assertIn("bits_per_token", rep["sentences"][0])
        self.assertEqual(rep["sentences_analyzed"], 2)
        self.assertGreaterEqual(rep["high_cliche_count"], 1)
        self.assertEqual(rep["flagged_sentences"][0]["index"], 1)

    def test_pareto_evolution_prefers_fact_preserving_clean_candidate(self) -> None:
        evidence = "Benchmark measured 12ms P99 latency across 60 iterations with 0 third-party dependencies."
        cands = [
            "It is important to note that we seamlessly delve into a game-changer solution with 999ms speedup!",
            "Measured 12ms P99 latency across 60 iterations with 0 third-party dependencies.",
            "Latency improved nicely across many runs.",
        ]
        res = evolve_candidates_pareto(evidence, cands, domain_id="tech_security_report", evidence_text=evidence)
        self.assertTrue(res["ok"])
        self.assertEqual(res["recommended_index"], 1)
        self.assertIn(1, res["pareto_frontier_indices"])
        self.assertFalse(res["candidates"][0]["pareto_optimal"])

        auto = evolve_candidates_pareto("值得注意的是，实测延迟 12ms，零依赖。", auto_generate=True, domain_id="tech_security_report", evidence_text="12ms 零依赖")
        self.assertTrue(auto["auto_generated"])
        self.assertGreaterEqual(auto["candidate_count"], 2)
        self.assertIn("12ms", auto["recommended_text"])


if __name__ == "__main__":
    unittest.main()
