"""Tests for Task 3: Unified beat tokenizer, DAG+PMI Chinese compound extractor, blake2s cache & 600+ rules."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path

from writehub.auditor import run_unified_audit
from writehub.fast_core import compute_text_metrics, default_packs_dir
from writehub.voice_dna import extract_voice_dna


class TokenizerAndPacksV4Tests(unittest.TestCase):
    def test_bilingual_sentence_beats_and_intact_chinese_compounds(self) -> None:
        from writehub.kernel.tokenizer import segment_zh_compounds, tokenize_reading_beats

        beats = tokenize_reading_beats("WriteHub v4.0 在 Windows 11 Pro (Python 3.12) 上实现了 0.028ms 延迟。")
        self.assertGreaterEqual(len(beats), 14)
        m = compute_text_metrics("WriteHub v4.0 在 Windows 11 Pro (Python 3.12) 上实现了 0.028ms 延迟。")
        self.assertGreaterEqual(m["sentence_mean"], 14.0)

        seg = dict(segment_zh_compounds("我今天拆解了核心流程并锁定了关键指标，随后复核了核心流程与关键指标。"))
        self.assertIn("核心流程", seg)
        self.assertIn("关键指标", seg)

        terms = extract_voice_dna("我今天拆解了核心流程并锁定了关键指标，随后复核了核心流程与关键指标。")["signature_terms"]
        self.assertIn("核心流程", terms)
        self.assertIn("关键指标", terms)
        self.assertNotIn("核心流", terms)

    def test_mid_doc_equal_len_edit_invalidates_cache(self) -> None:
        pfx = "系统已完成全链路环境初始化与拓扑连接配置，所有核心探针均处于就绪状态。"
        sfx = "后续压测结果已同步归档至本地数据库，可供独立团队随时复核与验证。"
        ev = "Latency is 12ms."
        a1 = run_unified_audit(f"{pfx} Latency is 12ms. {sfx}", "tech_security_report", evidence_text=ev)
        a2 = run_unified_audit(f"{pfx} Latency is 99ms. {sfx}", "tech_security_report", evidence_text=ev)
        self.assertTrue(a1.passed, a1.blocking_reasons)
        self.assertFalse(a2.passed)

    def test_packs_expanded_beyond_600_rules_and_snapshot_cached(self) -> None:
        total = sum(len(json.loads(p.read_text("utf-8"))["rules"]) for p in default_packs_dir().glob("*.json"))
        self.assertGreaterEqual(total, 600)
        with tempfile.TemporaryDirectory() as tmp:
            old_home = os.environ.get("WRITEHUB_HOME")
            os.environ["WRITEHUB_HOME"] = tmp
            try:
                from writehub.kernel._pack_compiler import load_packs_snapshot

                snap = load_packs_snapshot(default_packs_dir())
                self.assertGreaterEqual(len(snap), 23)
                self.assertTrue((Path(tmp) / "data" / "packs_compiled.pkl").is_file())
            finally:
                if old_home is None:
                    os.environ.pop("WRITEHUB_HOME", None)
                else:
                    os.environ["WRITEHUB_HOME"] = old_home


if __name__ == "__main__":
    unittest.main()
