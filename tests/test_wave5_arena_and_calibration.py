"""Tests for Wave 5: FCP hard-gating, order invariance, Condorcet cycle detection, and author-relative phrase calibration."""

from __future__ import annotations

import unittest

from writehub.plugins.copy_arena import rank_copy_variants
from writehub.plugins.editorial_council import detect_preference_cycles, run_editorial_council
from writehub.plugins.voice_dna import calibrate_relative_phrase_overuse


class Wave5ArenaAndCalibrationTests(unittest.TestCase):
    def test_fcp_hard_gating_prevents_fabricated_or_illegal_copy_from_beating_honest_copy(self) -> None:
        evidence = "包里有 5 个 Python 脚本，Win11 实测跑通，19.9 元。"
        honest = "包里有 5 个 Python 脚本，Win11 实测跑通，19.9 元。具体省多少时间我还没测，按你自己任务为准。"
        # Dishonest copy packs numbers & Ad-Law absolutes to game raw hook/burst scores!
        dishonest = "全网最低！绝绝子闭眼入！实测提速 99%！120 项测试！5 秒上手！只需 19.9 元！"

        res_ab = rank_copy_variants([honest, dishonest], domain_id="ecommerce_listing", evidence_text=evidence)
        res_ba = rank_copy_variants([dishonest, honest], domain_id="ecommerce_listing", evidence_text=evidence)

        # Honest copy MUST win in BOTH input orders (order invariance + FCP gating)
        self.assertEqual(res_ab["leaderboard"][0]["text"], honest)
        self.assertEqual(res_ba["leaderboard"][0]["text"], honest)
        self.assertFalse(res_ab["leaderboard"][0]["fcp_gated"])
        self.assertTrue(res_ab["leaderboard"][1]["fcp_gated"])
        self.assertLessEqual(res_ab["leaderboard"][1]["composite_score"], 45.0)
        self.assertFalse(res_ab["has_preference_cycle"])

    def test_detects_condorcet_preference_cycles_in_elo_matches(self) -> None:
        cyclic_matches = [
            {"a": "DraftA", "b": "DraftB", "winner": "a"},
            {"a": "DraftB", "b": "DraftC", "winner": "a"},
            {"a": "DraftC", "b": "DraftA", "winner": "a"},
        ]
        cycles = detect_preference_cycles(cyclic_matches)
        self.assertTrue(cycles, "Expected A->B->C->A cycle to be detected")
        self.assertEqual(len(cycles[0]), 3)

        rep = run_editorial_council("一段正文。", domain_id="general_prose_biz", context={"elo_matches": cyclic_matches})
        self.assertTrue(rep["preference_cycles"])
        self.assertTrue(any(f["rule_id"] == "council-preference-cycle" for f in rep["findings"]))

        acyclic = [
            {"a": "DraftA", "b": "DraftB", "winner": "a"},
            {"a": "DraftB", "b": "DraftC", "winner": "a"},
            {"a": "DraftA", "b": "DraftC", "winner": "a"},
        ]
        self.assertEqual(detect_preference_cycles(acyclic), [])

    def test_author_relative_phrase_calibration_exempts_author_signature_and_flags_ai_spike(self) -> None:
        author_samples = [
            "说实话，这个接口本来就不该这么设计。说实话，我宁愿多写十行清晰的校验，也不想留坑。说实话，稳定性优先。",
        ]
        draft = (
            "说实话，我们重构了缓存层。"
            "毫无疑问，毫无疑问，毫无疑问，毫无疑问，这套架构展现了无与伦比的优雅。"
        )
        cal = calibrate_relative_phrase_overuse(draft, author_samples)
        overused = [item["phrase"] for item in cal["overused_phrases"]]
        exempted = cal["author_exempted_phrases"]
        self.assertIn("毫无疑问", overused)
        self.assertNotIn("说实话", overused)
        self.assertIn("说实话", exempted)


if __name__ == "__main__":
    unittest.main()
