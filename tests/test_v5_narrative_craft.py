"""Wave 1 tests: McKee scene turns, zero-vanity panels, CN 5-gate linter, anti-defensive & style ledger."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from writehub.plugins.canon_engine import (
    CanonStateEngine,
    audit_scene_turns,
    check_stale_promises,
    validate_editorial_panel,
)
from writehub.plugins.vitality_guard import (
    StyleLedger,
    audit_anti_defensive,
    audit_cn_structural_gates,
    audit_domain_vitality,
)


class V5NarrativeCraftTests(unittest.TestCase):
    def test_mckee_scene_turns_flag_nonevents_and_monotony(self) -> None:
        rep = audit_scene_turns([
            {"scene_id": "S01", "value_axis": "trust", "open_charge": "+", "close_charge": "+"},
            {"scene_id": "S02", "value_axis": "trust", "open_charge": "-", "close_charge": "+"},
            {"scene_id": "S03", "value_axis": "safety", "open_charge": "-", "close_charge": "+"},
            {"scene_id": "S04", "value_axis": "power", "open_charge": "-", "close_charge": "+"},
        ])
        codes = [f["code"] for f in rep["findings"]]
        self.assertFalse(rep["passed"])
        self.assertIn("scene-no-value-turn", codes)
        self.assertIn("scene-monotonous-turn-polarity", codes)

    def test_editorial_panel_forbids_vanity_scores_and_checks_slots(self) -> None:
        bad = validate_editorial_panel([{"role": "editor", "overall_score": 8.5, "momentum_loss": "ch2"}])
        self.assertFalse(bad["passed"])
        codes = [f["code"] for f in bad["findings"]]
        self.assertIn("panel-forbidden-vanity-score", codes)
        self.assertIn("panel-missing-actionable-slots", codes)
        good = validate_editorial_panel([{
            "role": "editor",
            "momentum_loss": "Scene 2 stalls",
            "worst_scene": "S02",
            "cut_candidate": "Para 4 exposition",
            "best_scene": "S03 confrontation",
        }])
        self.assertTrue(good["passed"])
        self.assertEqual(good["findings"], [])

    def test_overdue_promise_propagation_debt(self) -> None:
        commits = [
            {"unit": 1, "promise_deltas": [{"promise_id": "F01", "summary": "Vault key mystery", "status": "open", "deadline_unit": 3}]},
            {"unit": 5, "locations": {"hero": "harbor"}},
        ]
        eng = CanonStateEngine(commits)
        debts = eng.collect_propagation_debts()
        self.assertTrue(any(d["debt_type"] == "overdue-promise" and d["target"] == "F01" for d in debts))
        self.assertEqual(len(check_stale_promises(commits, current_unit=5)), 1)

    def test_cn_five_structural_gates_and_bracket_leak(self) -> None:
        para = (
            "“你当真要走？”他目光瞬间一凝，偏偏又退了半步，喉结滚动着说道，“那就别怪我不客气。”"
            "他登时觉得胸口一紧，霎时间把桌上茶杯推到一旁，语气冷得像冰，偏生手心已经渗出一层细汗。"
        )
        text = "\n\n".join([para] * 6) + "\n\n【系统提示：这里埋伏笔】"
        rep = audit_cn_structural_gates(text, "novel_male")
        codes = {f["rule_id"] for f in rep["findings"]}
        self.assertFalse(rep["passed"])
        self.assertIn("cn-sandwich-dialogue-overuse", codes)
        self.assertIn("cn-ai-pet-word-density", codes)
        self.assertIn("cn-outline-bracket-leak", codes)
        self.assertIn("cn-stock-melodrama-tells", codes)

    def test_cn_structural_gates_skip_english_text(self) -> None:
        en_text = "This is an English essay paragraph with clean sentences.\n\n" * 6
        rep = audit_cn_structural_gates(en_text, "novel_male")
        self.assertTrue(rep["passed"])
        self.assertTrue(rep["skipped"])

    def test_anti_defensive_catches_self_undermining_but_allows_plain_scope(self) -> None:
        bad = "虽然本方法在两个同领域数据集上提高了准确率，但必须承认我们尚未测试跨领域泛化，因此应谨慎理解这些结果。"
        fnds = audit_anti_defensive(bad, "academic_paper")
        self.assertTrue(any(f["rule_id"] == "anti-defensive-self-undermining" for f in fnds))
        good = "本方法在两个同领域数据集上将准确率提升至 91.4%；跨领域泛化尚未评估。"
        self.assertEqual(audit_anti_defensive(good, "academic_paper"), [])
        vit = audit_domain_vitality(bad, "academic_paper")
        self.assertTrue(any(f["rule_id"] == "anti-defensive-self-undermining" for f in vit["findings"]))

    def test_style_ledger_detects_consecutive_opening_collision(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            led = StyleLedger(Path(td) / "style_ledger.json", window=6)
            for _ in range(3):
                r = led.check_and_record("你以为写好文章靠词藻，其实靠的是真素材。\n\n正文第二段。", domain_id="wechat_article")
            r4 = led.check_and_record("你以为做产品靠功能多，其实靠的是砍需求。\n\n正文第二段。", domain_id="wechat_article")
            self.assertTrue(any(w["code"] == "style-ledger-opening-collision" for w in r4["warnings"]))


if __name__ == "__main__":
    unittest.main()
