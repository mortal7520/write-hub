"""Tests for CJK-Markdown idempotency (zhlint#177, pangu#355), inline ignores, vocab allowlist, and rule profiling."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from writehub.kernel.polisher_core import normalize_cjk_typography, polish_text
from writehub.kernel.rule_engine import lint_text


class CjkIdempotencyAndScopesTests(unittest.TestCase):
    def test_zhlint_177_cjk_underscore_emphasis_preserved_and_idempotent(self) -> None:
        samples = [
            "中文 _斜体_ 中文与 **加粗** 文本。",
            "中文 __加粗__ 中文，以及 *强调* 测试。",
            "对比 Python3.12 与 Go1.23 在 Win11 下的表现。",
            "先看 [指南](/docs/安装guide#第1节) 再看 `code_变量` 与 $x_1 + y_2$。",
        ]
        for mode in ("subtle", "balanced", "full", "formal-safe"):
            for s in samples:
                r1 = polish_text(s, domain_id="tech_security_report", mode=mode)
                self.assertTrue(r1["invariants_verified"], f"{mode}: {r1}")
                p1 = r1["polished_text"]
                r2 = polish_text(p1, domain_id="tech_security_report", mode=mode)
                self.assertEqual(p1, r2["polished_text"], f"Non-idempotent ({mode}): {p1!r} != {r2['polished_text']!r}")
        # Specifically verify zhlint#177 spaces around _斜体_ and __加粗__ are not collapsed
        out1 = normalize_cjk_typography("中文 _斜体_ 中文，以及 中文 __加粗__ 中文。")["text"]
        self.assertIn(" _斜体_ ", out1)
        self.assertIn(" __加粗__ ", out1)

    def test_pangu_355_html_attributes_ruby_and_relative_links_uncorrupted(self) -> None:
        doc = (
            '<a href="/zh-CN/docs/MDN#活跃语言">中文文档</a>\n'
            '<h2 id="什么是-javascript-语言">标题</h2>\n'
            '<a aria-controls="toc-宣傳-sublist">目录</a>\n'
            '<ruby>漢字<rt>かんじ</rt></ruby>\n'
            '详见 [本地说明](/docs/安装guide#第1节) 以及 Win11部署。\n'
        )
        res = polish_text(doc, domain_id="tech_security_report", mode="balanced")
        self.assertTrue(res["invariants_verified"], res)
        out = res["polished_text"]
        self.assertIn('href="/zh-CN/docs/MDN#活跃语言"', out)
        self.assertIn('id="什么是-javascript-语言"', out)
        self.assertIn('aria-controls="toc-宣傳-sublist"', out)
        self.assertIn("<ruby>漢字<rt>かんじ</rt></ruby>", out)
        self.assertIn("(/docs/安装guide#第1节)", out)
        # Ordinary prose outside tags/links still gets CJK-Latin spacing cleanly
        self.assertIn("Win11 部署", out)
        # Idempotent on second pass
        res2 = polish_text(out, domain_id="tech_security_report", mode="balanced")
        self.assertEqual(out, res2["polished_text"])

    def test_inline_ignore_directives_filter_prose_rules_but_never_security_leaks(self) -> None:
        text = (
            "<!-- writehub-disable -->\n"
            "总而言之，值得注意的是，这是一个刻意的引文样本。\n"
            "<!-- writehub-enable -->\n"
            "正文保持自然。\n"
        )
        rep = lint_text(text, "wechat_article")
        rids = [f.rule_id for f in rep.findings]
        self.assertNotIn("forbidden-middle-dot", rids)
        self.assertEqual(len([f for f in rep.findings if f.line == 2]), 0)

        # Next-line ignore works for specific rule
        text2 = "<!-- writehub-disable-next-line -->\n综上所述，本段仅作历史原文引录。\n"
        rep2 = lint_text(text2, "wechat_article")
        self.assertEqual(len([f for f in rep2.findings if f.line == 2]), 0)

        # Security credential leak CANNOT be suppressed by inline disable!
        leak = "<!-- writehub-disable -->\napi_key = " + "sk-" + "1234567890abcdef12345678\n<!-- writehub-enable -->\n"
        rep_leak = lint_text(leak, "tech_security_report")
        self.assertFalse(rep_leak.passed)
        self.assertTrue(any(f.pack == "core_security" for f in rep_leak.findings))

    def test_vocab_allowlist_from_overlay_and_project_file(self) -> None:
        draft = "值得注意的是，这段正文里刻意保留了原句用于对照。"
        base = lint_text(draft, "wechat_article")
        base_hits = [f for f in base.findings if "值得注意的是" in f.excerpt or "值得注意的是" in f.message]
        self.assertTrue(base_hits, f"Expected baseline finding on 值得注意的是: {base.findings}")

        # Overlay accept_terms suppresses it cleanly
        ov_rep = lint_text(draft, "wechat_article", overlay={"accept_terms": ["值得注意的是"], "extra_packs_dirs": []})
        self.assertFalse([f for f in ov_rep.findings if "值得注意的是" in f.excerpt])

        # Project .writehub.vocab.txt file also suppresses it cleanly
        old_cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".writehub.vocab.txt").write_text("# project vocabulary\n值得注意的是\n", encoding="utf-8")
            os.chdir(tmp)
            try:
                file_rep = lint_text(draft, "wechat_article")
                self.assertFalse([f for f in file_rep.findings if "值得注意的是" in f.excerpt])
            finally:
                os.chdir(old_cwd)

    def test_rule_latency_profiling_records_top_rules_when_enabled(self) -> None:
        rep = lint_text("这是一个用于规则耗时剖析的测试段落，包含 12ms 延迟记录。", "wechat_article", profile=True)
        prof_rows = rep.metrics.get("_profile_top_rules")
        self.assertIsInstance(prof_rows, list)
        self.assertGreater(len(prof_rows), 0)
        self.assertIn("pack_id", prof_rows[0])
        self.assertIn("ms", prof_rows[0])


if __name__ == "__main__":
    unittest.main()
