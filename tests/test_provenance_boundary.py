"""Tests for the detachable assignment-target vs. supplied-evidence provenance boundary plugin."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from writehub.kernel.fast_core import parse_doc
from writehub.kernel.module_bus import invoke_capability
from writehub.surfaces.auditor import run_unified_audit

_REPO_ROOT = Path(__file__).resolve().parents[1]


def _check(payload):
    return invoke_capability("provenance_boundary:check", payload, fallback_fn=lambda: None)["result"]


class ProvenanceBoundaryTests(unittest.TestCase):
    def test_blocks_unmeasured_prompt_target_even_when_other_evidence_exists(self) -> None:
        prompt = "写一则闲鱼脚本介绍，目标希望能帮买家节省 80% 时间，但目前还没做对照测试。"
        evidence = "包里有 5 个 Python 脚本，Win11 实测跑通，售价 19.9 元。"
        draft = "包里有 5 个 Python 脚本，Win11 实测跑通，19.9 元，直接帮你节省 80% 时间。"

        res = _check(
            {
                "draft_text": draft,
                "assignment_prompt": prompt,
                "evidence_text": evidence,
                "domain_id": "ecommerce_listing",
                "strict_provenance": True,
            },
        )
        self.assertFalse(res["passed"])
        self.assertTrue(any(f["code"] == "prompt-target-asserted-as-fact" for f in res["findings"]))
        self.assertEqual(res["findings"][0]["severity"], "blocking")
        self.assertEqual(res["findings"][0]["line"], 1)

        audit = run_unified_audit(
            draft,
            "ecommerce_listing",
            evidence_text=evidence,
            assignment_prompt=prompt,
            strict_provenance=True,
        )
        self.assertFalse(audit.passed)
        self.assertTrue(any("prompt-target-asserted-as-fact" in r for r in audit.blocking_reasons))
        self.assertIn("readback_question", audit.reader_check)
        self.assertTrue(audit.reader_check["readback_question"])
        self.assertIn("human_judgment_note", audit.reader_check)

    def test_exemplar_only_dossier_never_grounds_draft_claims_in_audit(self) -> None:
        exemplar_dossier = {
            "domain_id": "ecommerce_listing",
            "sources": [{"source_id": "S1", "title": "Reference Listing", "source_role": "exemplar", "text": "Saves 80% time."}],
            "work_study": {"works": [{"source_id": "S1", "title": "Reference Listing", "source_role": "exemplar", "reading_scope": "excerpt"}]},
            "evidence_text": "[S1] Reference listing says saves 80% time.",
        }
        rep = run_unified_audit(
            "包里有 5 个 Python 脚本，直接帮你节省 80% 时间。",
            "ecommerce_listing",
            assignment_prompt="目标希望能帮买家节省 80% 时间，还没测。",
            dossier=exemplar_dossier,
            strict_provenance=True,
        )
        self.assertFalse(rep.passed)
        self.assertEqual(rep.evidence["locked_facts_count"], 0)
        self.assertTrue(any("prompt-target-asserted-as-fact" in r for r in rep.blocking_reasons))

    def test_works_across_academic_tech_and_business_domains(self) -> None:
        prompt = "Draft an RFC section. Goal: cut tail latency by 45% under 10k QPS."
        evidence = "Current baseline p99 latency is 84ms on 4-core VM."
        draft = "Our new scheduler cuts tail latency by 45% in production."

        res = _check(
            {
                "draft_text": draft,
                "assignment_prompt": prompt,
                "evidence_text": evidence,
                "domain_id": "tech_security_report",
            },
        )
        self.assertFalse(res["passed"])
        self.assertEqual(len(res["findings"]), 1)

    def test_bilingual_units_and_equivalent_si_evidence_grounding(self) -> None:
        # 百分之八十 / 百分之 80 in prompt vs 80% in draft without evidence -> caught
        res_zh = _check(
            {
                "draft_text": "该方案将人工复核耗时降低了 80%。",
                "assignment_prompt": "目标：把复核耗时降低百分之八十。",
                "evidence_text": "目前仅完成样本收集。",
                "domain_id": "general_prose_biz",
            },
        )
        self.assertFalse(res_zh["passed"])

        # Duration unit equivalence: prompt says 2 小时, evidence measures 120 分钟 -> grounded!
        res_equiv = _check(
            {
                "draft_text": "批处理实测共节省 2 小时。",
                "assignment_prompt": "目标节省 2 小时。",
                "evidence_text": "三轮对照记录显示平均节省 120 分钟。",
                "domain_id": "general_prose_biz",
            },
        )
        self.assertTrue(res_equiv["passed"], res_equiv)

        # Multiplier: prompt says 3 倍, draft claims 3x without evidence -> caught
        res_mult = _check(
            {
                "draft_text": "新索引带来 3x 吞吐提升。",
                "assignment_prompt": "希望能实现 3 倍吞吐提升。",
                "evidence_text": "",
                "domain_id": "tech_security_report",
            },
        )
        self.assertFalse(res_mult["passed"])

    def test_allows_hedged_goals_questions_and_trailing_contrast_caveats(self) -> None:
        prompt = "希望节省 80% 时间，目前还没做对照测试。"
        evidence = "包里有 5 个 Python 脚本，19.9 元。"
        honest_drafts = [
            "目标是节省 80% 时间，具体效果目前还没做对照测试。",
            "这套脚本设计初衷是节省 80% 时间，但尚未实测，按你自己的日常任务为准。",
            "它真的能节省 80% 时间吗？我还没测过。",
            "We aim to cut latency by 45%, though this has not yet been benchmarked.",
        ]
        for draft in honest_drafts:
            res = _check(
                {
                    "draft_text": draft,
                    "assignment_prompt": prompt,
                    "evidence_text": evidence,
                    "domain_id": "ecommerce_listing",
                },
            )
            self.assertTrue(res["passed"], f"False positive on honest draft: {draft} -> {res}")

    def test_catches_contrast_override_asserting_unmeasured_value(self) -> None:
        prompt = "原计划节省 50% 时间，希望最好能省 80%。"
        draft = "原计划节省 50% 时间，实际直接省了 80% 时间。"
        res = _check(
            {
                "draft_text": draft,
                "assignment_prompt": prompt,
                "evidence_text": "仅整理了脚本目录。",
                "domain_id": "general_prose_biz",
            },
        )
        self.assertFalse(res["passed"])

    def test_vetted_evidence_ignores_hedged_goal_statements_inside_evidence(self) -> None:
        prompt = "写给客户：目标是把交付周期压缩 40%。"
        # Evidence itself explicitly says 40% is only a target / untested!
        evidence = "立项备忘录：计划目标为交付周期压缩 40%，目前尚未实测。已完成样机 2 台。"
        draft = "方案已将交付周期压缩 40%，并交付样机 2 台。"

        res = _check(
            {
                "draft_text": draft,
                "assignment_prompt": prompt,
                "evidence_text": evidence,
                "domain_id": "general_prose_biz",
            },
        )
        self.assertFalse(res["passed"], "Hedged goal in evidence must not ground an unhedged draft assertion.")

    def test_masks_need_tags_code_latex_urls_and_ignores_word_count_budgets(self) -> None:
        prompt = "写一篇 1500 字的复盘，目标将错误率降到 2%。"
        draft = (
            "本文整理了 1500 字的排查记录。\n"
            "[NEED: 补充错误率降至 2% 的对照数据]\n"
            "```python\nTARGET_ERROR_RATE = '2%'\n```\n"
            "参考链接 https://example.org/2%20report 与公式 $p < 0.02$。\n"
        )
        res = _check(
            {
                "draft_text": draft,
                "assignment_prompt": prompt,
                "evidence_text": "",
                "domain_id": "tech_security_report",
            },
        )
        self.assertTrue(res["passed"], res)

    def test_relaxed_mode_stale_doc_ir_and_per_clause_dedup(self) -> None:
        prompt = "目标节省 80% 时间并提速 3 倍。"
        draft = "第一行说明。\n本工具可节省 80% 时间且直接提速 3 倍。"
        stale_ir = parse_doc("totally different text")
        res = _check(
            {
                "draft_text": draft,
                "assignment_prompt": prompt,
                "evidence_text": "",
                "domain_id": "general_prose_biz",
                "strict_provenance": False,
                "doc_ir": stale_ir,
            },
        )
        self.assertTrue(res["passed"])
        self.assertEqual(len(res["findings"]), 1)
        self.assertEqual(res["findings"][0]["severity"], "review_required")
        self.assertEqual(res["findings"][0]["line"], 2)

    def test_zero_break_disable_and_physical_deletion(self) -> None:
        prompt = "目标节省 80% 时间。"
        draft = "本脚本直接帮你节省 80% 时间。"
        with patch.dict(os.environ, {"WRITEHUB_DISABLE_MODULES": "provenance_boundary"}):
            rep = run_unified_audit(draft, "general_prose_biz", assignment_prompt=prompt)
            self.assertTrue(rep.passed)
            self.assertTrue(
                any(r.get("module_id") == "provenance_boundary" and r.get("status") == "DETACHED" for r in rep.module_receipts)
            )

        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp) / "repo"
            shutil.copytree(_REPO_ROOT / "writehub", dst / "writehub")
            shutil.copytree(_REPO_ROOT / "packs", dst / "packs")
            shutil.copy2(_REPO_ROOT / "modules.json", dst / "modules.json")
            (dst / "writehub" / "plugins" / "provenance_boundary.py").unlink()
            env = {**os.environ, "PYTHONPATH": str(dst), "WRITEHUB_HOME": tmp, "WRITEHUB_DATA_DIR": tmp}
            code = (
                "import json; from writehub.surfaces.auditor import run_unified_audit; "
                "r = run_unified_audit('本脚本直接帮你节省 80% 时间。', 'general_prose_biz', assignment_prompt='目标节省 80% 时间。'); "
                "print(json.dumps({'passed': r.passed, 'receipts': r.module_receipts}, ensure_ascii=False))"
            )
            proc = subprocess.run([sys.executable, "-c", code], cwd=dst, env=env, capture_output=True, text=True, check=True)
            out = json.loads(proc.stdout.strip())
            self.assertTrue(out["passed"])
            self.assertTrue(
                any(r.get("module_id") == "provenance_boundary" and r.get("status") == "DETACHED" for r in out["receipts"])
            )


if __name__ == "__main__":
    unittest.main()
