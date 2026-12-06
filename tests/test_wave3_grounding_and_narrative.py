"""Tests for Wave 3: Claimify opinion abstention, cross-source inference & source concentration, POV firewall, and serial style stats."""

from __future__ import annotations

import unittest

from writehub.adapters.research_engine import audit_research_grounding, compile_deep_research_dossier
from writehub.plugins.canon_engine import (
    compute_serial_style_stats,
    select_codex_context,
    validate_canon_consistency,
)
from writehub.plugins.claim_graph import build_claim_evidence_graph
from writehub.plugins.vitality_guard import audit_domain_vitality


class Wave3GroundingAndNarrativeTests(unittest.TestCase):
    def test_claim_graph_abstains_subjective_opinions_while_keeping_strict_fact_check(self) -> None:
        evidence = "Baseline latency 100ms; v4 latency 25ms."
        draft = "v4 latency is 25ms. This layout feels much calmer and easier to read."
        cg = build_claim_evidence_graph(draft, evidence, strict_provenance=True)
        self.assertTrue(cg["passed"], cg)
        statuses = [n["status"] for n in cg["nodes"]]
        self.assertIn("supported", statuses)
        # Subjective non-numeric opinion is abstained, never blocking!
        self.assertEqual(cg["contradicted_count"], 0)
        self.assertEqual(cg["unverified_count"], 0)

        # Concrete wrong number still fails strictly!
        bad = build_claim_evidence_graph("v4 latency is 99ms. This layout feels calmer.", evidence, strict_provenance=True)
        self.assertFalse(bad["passed"])
        self.assertEqual(bad["contradicted_count"], 1)

    def test_research_dossier_reports_source_concentration_and_cross_source_inference(self) -> None:
        sources = [
            {"title": "Post 1", "url": "https://single.example.org/a", "text": "Model A scored 82% on bench.", "source_role": "evidence"},
            {"title": "Post 2", "url": "https://single.example.org/b", "text": "Model B latency was 12ms.", "source_role": "evidence"},
            {"title": "Post 3", "url": "https://single.example.org/c", "text": "Batch size was 32.", "source_role": "evidence"},
        ]
        dos = compile_deep_research_dossier("model latency", domain_id="tech_security_report", sources=sources)
        div = dos["source_diversity"]
        self.assertEqual(div["unique_hosts"], 1)
        self.assertTrue(div["concentrated"])

        # Cross-source unhedged causal leap triggers advisory
        leap = audit_research_grounding(
            "综合 [S1] 与 [S2]，这直接证明模型A的架构导致延迟降至 12ms。",
            domain_id="tech_security_report",
            context={"dossier": dos},
        )
        rids = [f["rule_id"] for f in leap["findings"]]
        self.assertIn("research-unmarked-cross-source-inference", rids)

        # Explicitly marked [Inference] or hedged passes cleanly without that warning
        honest = audit_research_grounding(
            "[Inference] 结合 [S1] 与 [S2] 推测，模型A可能有助于降低延迟。",
            domain_id="tech_security_report",
            context={"dossier": dos},
        )
        self.assertNotIn("research-unmarked-cross-source-inference", [f["rule_id"] for f in honest["findings"]])

    def test_canon_pov_firewall_and_four_tier_codex_context_selection(self) -> None:
        canon_ir = {
            "characters": {
                "lin": {"name": "林青", "context_mode": "always", "summary": "主角"},
                "xu": {"name": "许衡", "context_mode": "detected", "summary": "会计"},
                "hidden": {"name": "赵岳", "context_mode": "never", "summary": "幕后黑手"},
                "opt": {"name": "周明", "context_mode": "manual", "summary": "线人"},
            },
            "knowledge_ledger": [
                {
                    "fact_id": "poison_ledger",
                    "reveal_floor_unit": 1,
                    "known_by": ["许衡"],
                    "forbidden_premature_leak_patterns": ["假账本藏在冷库"],
                }
            ],
            "unit_povs": {2: "林青", 3: "许衡"},
        }
        sel = select_codex_context(canon_ir, "许衡把账单放回抽屉。", pov_actor="林青", manual_ids=["opt"])
        inc_ids = {c["id"] for c in sel["included_characters"]}
        self.assertEqual(inc_ids, {"lin", "xu", "opt"})
        self.assertNotIn("hidden", inc_ids)
        self.assertEqual(sel["visible_knowledge"], [])

        # Unit 2 has POV=林青 who does NOT know poison_ledger -> BLOCKED as pov-knowledge-leak!
        rep_leak = validate_canon_consistency(canon_ir, {2: "林青心想假账本藏在冷库，得赶紧去拿。"})
        self.assertFalse(rep_leak["passed"])
        self.assertTrue(any(f["code"] == "pov-knowledge-leak" for f in rep_leak["findings"]))

        # Unit 3 has POV=许衡 who DOES know poison_ledger -> PASS!
        rep_ok = validate_canon_consistency(canon_ir, {3: "许衡确认假账本藏在冷库里还没被人动过。"})
        self.assertTrue(rep_ok["passed"], rep_ok)

    def test_serial_style_stats_reports_longitudinal_tics_and_repeats_factually(self) -> None:
        chaps = [
            "他眼底闪过一丝冷意。这不是妥协，而是试探。窗外的雨敲着铁皮棚顶发出闷响。",
            "她眼底闪过一丝冷意。窗外的雨敲着铁皮棚顶发出闷响。灯灭了。",
            "他心头一紧。窗外的雨敲着铁皮棚顶发出闷响。门开了。",
        ]
        stats = compute_serial_style_stats(chaps)
        self.assertEqual(stats["chapters"], 3)
        self.assertTrue(any("眼底闪过" in p["name"] and p["total"] >= 2 for p in stats["patterns"]))
        self.assertTrue(any("铁皮棚顶" in s["text"] and s["chapters"] == 3 for s in stats["repeated_sentences"]))

    def test_vitality_catches_single_sentence_paragraph_sprawl_without_hurting_dialogue(self) -> None:
        sprawl = "\n\n".join([
            "风从巷口灌进来。",
            "路灯微微闪烁。",
            "他停在台阶前。",
            "手里的钥匙发凉。",
            "楼道里没有任何声音。",
            "二楼的窗帘拉得很严。",
            "空气里有一股潮味。",
            "他抬头看了一眼门牌。",
            "时间已经过了午夜。",
        ])
        rep_sprawl = audit_domain_vitality(sprawl, domain_id="novel_male")
        self.assertIn("novel-single-sentence-sprawl", [f["rule_id"] for f in rep_sprawl["findings"]])

        # Rapid dialogue exchange MUST NOT trigger single-sentence sprawl!
        dialogue_scene = "\n\n".join([
            "“东西带来没有？”",
            "“先看人。”",
            "“人在楼上。”",
            "“我怎么知道你还留着活口？”",
            "“你可以自己上去听。”",
            "“钥匙扔过来。”",
            "“接稳了。”",
            "“别耍花样。”",
            "“我赶时间。”",
        ])
        rep_diag = audit_domain_vitality(dialogue_scene, domain_id="novel_male")
        self.assertNotIn("novel-single-sentence-sprawl", [f["rule_id"] for f in rep_diag["findings"]])


if __name__ == "__main__":
    unittest.main()
