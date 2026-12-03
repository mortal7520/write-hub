"""Tests for Task 6: 150+ syntactic polisher passes, PUA checkpoint runner & ObjectionIsolator pipeline."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from writehub.polisher import polish_text
from writehub.store import WriteHubStore


class PolisherAndPipelineV4Tests(unittest.TestCase):
    def test_polisher_cleans_zh_and_en_slop_while_locking_math(self) -> None:
        from writehub.kernel._polish_rules import SURGERY_PASSES_V4

        self.assertGreaterEqual(len(SURGERY_PASSES_V4), 150)
        raw = (
            "在这个瞬息万变的技术浪潮中，WriteHub 以其卓越的架构设计，对核心链路进行了深入的剖析，"
            "不仅实现了性能的跨越式升级，更为创作者构筑了坚实的护城河。公式 $$E=mc^2$$ 保持不变。"
        )
        res = polish_text(raw, domain_id="wechat_article", mode="full")
        self.assertTrue(res["invariants_verified"])
        self.assertIn("$$E=mc^2$$", res["polished_text"])
        self.assertLess(len(res["polished_text"]), len(raw) - 10)
        self.assertNotIn("瞬息万变的技术浪潮", res["polished_text"])
        self.assertIn("深入剖析了核心链路", res["polished_text"])

        en_raw = "In order to unlock the power of caching, our system has the ability to delve into queries that proves beyond doubt low latency."
        en_res = polish_text(en_raw, domain_id="academic_paper", mode="full")
        self.assertTrue(en_res["invariants_verified"])
        self.assertIn("demonstrates empirically", en_res["polished_text"])
        self.assertNotIn("in order to", en_res["polished_text"].lower())
        self.assertNotIn("has the ability to", en_res["polished_text"].lower())

    def test_rewrite_checkpoint_tampered_pua_rolls_back(self) -> None:
        from writehub.adapters.rewrite_runner import commit_rewrite_checkpoint, prepare_rewrite_checkpoint

        with tempfile.TemporaryDirectory() as tmp:
            st = WriteHubStore(Path(tmp) / "cp.db")
            orig = "精度达 99.2%，满足 $$a^2+b^2=c^2$$ 约束，详见 \\cite{k26}。"
            prep = prepare_rewrite_checkpoint(orig, domain_id="academic_paper", store=st)
            ok_res = commit_rewrite_checkpoint(
                prep["checkpoint_id"],
                prep["masked_text"].replace("满足", "严格符合"),
                store=st,
            )
            self.assertTrue(ok_res["invariants_verified"])
            self.assertIn("$$a^2+b^2=c^2$$", ok_res["final_text"])
            self.assertIn("\\cite{k26}", ok_res["final_text"])

            bad_res = commit_rewrite_checkpoint(prep["checkpoint_id"], "篡改掉所有占位符的坏输出", store=st)
            self.assertFalse(bad_res["invariants_verified"])
            self.assertEqual(bad_res["final_text"], orig)

    def test_objection_isolator_and_pipeline_cli_mcp(self) -> None:
        from writehub.mcp_server import handle_jsonrpc_request
        from writehub.surfaces.pipeline import isolate_editorial_objections, run_writing_pipeline

        fake_rep = {
            "lint": {"findings": [{"severity": "blocking", "line": 3, "rule_id": "zh-slop-wave-era", "message": "Reviewer #2 score=12/100: remove grandiose opener", "suggestion": "直接陈述实测延迟与吞吐变化。"}]},
            "blocking_reasons": ["[zh-slop-wave-era:L3] grandiose opener"],
        }
        iso = isolate_editorial_objections(fake_rep)
        self.assertEqual(len(iso), 1)
        self.assertNotIn("Reviewer #2", iso[0]["positive_instruction"])
        self.assertNotIn("score=", iso[0]["positive_instruction"])

        out = run_writing_pipeline(
            "在这个瞬息万变的技术浪潮中，我们对缓存队列进行了深入的剖析，P99 耗时 1.4ms。",
            action="refactor",
            domain_id="tech_security_report",
            evidence_text="P99 耗时 1.4ms。",
            tier="deterministic",
        )
        self.assertTrue(out["ok"])
        self.assertTrue(out["invariants_verified"])
        self.assertNotIn("瞬息万变的技术浪潮", out["final_text"])

        mcp_out = handle_jsonrpc_request(
            {
                "jsonrpc": "2.0",
                "id": 21,
                "method": "tools/call",
                "params": {"name": "writehub_pipeline", "arguments": {"text": "值得注意的是，系统稳定运行。", "action": "polish", "domain_id": "everyday_writing"}},
            },
            profile="core",
        )
        self.assertTrue(mcp_out["result"]["structuredContent"]["ok"])


if __name__ == "__main__":
    unittest.main()
