"""Precision regression tests aligned with WriteHub's real-world writing purpose."""

from __future__ import annotations

import contextlib
import io
import unittest

from writehub.adapters.research_engine._work_study import build_work_study
from writehub.plugins.claim_graph import build_claim_evidence_graph
from writehub.plugins.degeneration_guard import audit_degeneration
from writehub.plugins.revision_guard import audit_revision_and_quirks
from writehub.plugins.xray_engine import analyze_readability_xray
from writehub.surfaces.auditor import run_unified_audit
from writehub.surfaces.cli import main as cli_main


class WriterPurposePrecisionTests(unittest.TestCase):
    def test_honest_buyer_copy_has_zero_false_positives_while_vague_copy_still_flags(self) -> None:
        honest = (
            "包里有 5 个 Python 脚本，Win11 实测跑通，19.9 元。"
            "具体能省多少时间我还没做对照测试，按你自己日常任务为准。"
        )
        rep = run_unified_audit(
            honest,
            "ecommerce_listing",
            evidence_text="5 个 Python 脚本，Win11 实测跑通，售价 19.9 元。",
            assignment_prompt="写一则闲鱼脚本介绍，目标希望帮买家节省 80% 时间，目前还没测。",
        )
        self.assertTrue(rep.passed, rep.blocking_reasons)
        all_rids = [f.get("rule_id") for f in rep.lint.get("findings", []) + rep.lint.get("plugin_findings", [])]
        self.assertNotIn("cro-missing-concrete-proof", all_rids)
        self.assertNotIn("ecom-missing-delivery-boundary", all_rids)

        vague = "拍下自动发全套实用脚本，效率质的飞跃，专为现代团队打造！"
        rep_vague = run_unified_audit(vague, "ecommerce_listing")
        vague_rids = [f.get("rule_id") for f in rep_vague.lint.get("findings", []) + rep_vague.lint.get("plugin_findings", [])]
        self.assertIn("ecom-missing-delivery-boundary", vague_rids)
        self.assertIn("cro-missing-concrete-proof", vague_rids)

    def test_claim_graph_rejects_inverted_percentage_delta_direction(self) -> None:
        # Evidence shows latency INCREASED from 100ms to 120ms (+20%)
        ev = "Baseline latency 100ms; v4 latency 120ms."
        inverted = build_claim_evidence_graph("Latency dropped 20% in v4.", ev, strict_provenance=True)
        self.assertFalse(inverted["passed"], inverted)
        self.assertEqual(inverted["contradicted_count"], 1)

        honest = build_claim_evidence_graph("Latency increased 20% in v4.", ev, strict_provenance=True)
        self.assertTrue(honest["passed"], honest)

    def test_xray_does_not_false_trigger_academic_on_plain_prose_mentioning_references(self) -> None:
        memo = "周报同步：下周三前请各组把参考文献目录整理完毕发给项目经理，方便归档。"
        res = analyze_readability_xray(memo, domain_id="general_prose_biz")
        self.assertTrue(res["passed"], res)
        self.assertEqual(res["academic_check"], {})

    def test_degeneration_allows_quoted_dialogue_in_fiction_but_blocks_raw_refusal(self) -> None:
        dialogue = '林雾把碗推回桌沿，低声说："I cannot continue with this plan anymore."'
        res_ok = audit_degeneration(dialogue, domain_id="novel_female")
        self.assertTrue(res_ok["passed"], res_ok)

        raw_refusal = "I cannot continue generating this story because of policy."
        res_bad = audit_degeneration(raw_refusal, domain_id="novel_female")
        self.assertFalse(res_bad["passed"], res_bad)

    def test_revision_guard_reports_accurate_line_numbers_with_frontmatter(self) -> None:
        draft = (
            "---\ntitle: Test\n---\n"
            "第一段正常推进。\n"
            "他目光一凝，喉结滚动，神色沉冷，背脊一寸寸绷直。\n"
        )
        res = audit_revision_and_quirks(draft, domain_id="novel_male")
        self.assertTrue(res["findings"])
        self.assertEqual(res["findings"][0]["line"], 5)

    def test_work_study_detects_real_fiction_and_academic_craft_moves(self) -> None:
        fic = build_work_study(
            "novel_female",
            "厨房夜谈",
            [{
                "source_id": "S1",
                "title": "热汤",
                "reading_scope": "excerpt",
                "text": "灶上的热气扑在玻璃上，她却没有回头，只是把碗推到桌沿。",
            }],
        )
        moves = [obs["move"] for obs in fic["works"][0]["observations"]]
        self.assertIn("制造细部反差", moves)
        self.assertIn("用动作和感官落笔", moves)

        acad = build_work_study(
            "academic_paper",
            "Transformer pruning",
            [{
                "source_id": "S2",
                "title": "Ablation Study",
                "reading_scope": "excerpt",
                "text": "Prior work leaves latency gaps; we run an ablation on a 10k dataset with 95% confidence interval.",
            }],
        )
        acad_moves = [obs["move"] for obs in acad["works"][0]["observations"]]
        self.assertIn("交代评测口径", acad_moves)

    def test_cli_audit_prints_writer_readable_summary_and_enforces_prompt_boundary(self) -> None:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = cli_main([
                "audit",
                "--domain", "ecommerce_listing",
                "--prompt", "写闲鱼说明，希望节省 80% 时间，目前还没测。",
                "--text", "包里有 5 个 Python 脚本，Win11 跑通，19.9 元，直接节省 80% 时间。",
                "--fail-on-block",
            ])
        out = buf.getvalue()
        self.assertEqual(rc, 1)
        self.assertIn("读完再问：", out)
        self.assertIn("机检通过只说明未触发明面规则", out)
        self.assertIn("80%", out)
        self.assertNotIn('"schema_version":', out)


if __name__ == "__main__":
    unittest.main()
