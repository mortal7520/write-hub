"""Tests for clean-room WeChat Markdown AST renderer, footnotes, compat audit, and SVG wrapping."""

from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from writehub.renderers.svg_cards import _wrap_lines, render_xhs_svg_deck
from writehub.renderers.wechat_html import audit_wechat_html_compat, render_wechat_html
from writehub.surfaces.deriver import derive_multi_views


class WeChatAstAndCardsTests(unittest.TestCase):
    def test_renders_tables_code_blockquotes_lists_and_external_link_footnotes(self) -> None:
        md = (
            "# 实测复盘\n\n"
            "## 数据对照\n\n"
            "> 核心结论：实测吞吐提升，详见 [WriteHub](https://github.com/example/write-hub) 与 [公众号原文](https://mp.weixin.qq.com/s/demo123)。\n\n"
            "| 指标 | 基线 | 新版 |\n"
            "| --- | --- | --- |\n"
            "| 延迟 | 12ms | 1.4ms |\n"
            "| 内存 | 42MB | 28MB |\n\n"
            "```python\n"
            "x = '**not_bold**'  # keep literal\n"
            "print(x)\n"
            "```\n\n"
            "1. 第一步保留 `**inline_code**` 与 ~~旧方案~~。\n"
            "- 第二步检查 [安全链接](javascript:alert(1))。\n"
        )
        art = derive_multi_views(md, ["wechat"], wechat_theme="tech")[0]
        html_out = art.content
        self.assertTrue(art.metadata["compat_audit"]["passed"], art.metadata["compat_audit"])
        self.assertEqual(art.metadata["footnotes_count"], 1)
        self.assertIn("<table", html_out)
        self.assertIn("<th", html_out)
        self.assertIn("1.4ms", html_out)
        self.assertIn("<blockquote", html_out)
        self.assertIn("<pre", html_out)
        self.assertIn("**not_bold**", html_out)
        self.assertNotIn("<strong>not_bold</strong>", html_out)
        self.assertIn("**inline_code**", html_out)
        self.assertIn("<del", html_out)
        # External link converted to footnote, mp.weixin link preserved, javascript: stripped
        self.assertIn(">[1]</sup>", html_out)
        self.assertIn("参考链接", html_out)
        self.assertIn("https://github.com/example/write-hub", html_out)
        self.assertIn('href="https://mp.weixin.qq.com/s/demo123"', html_out)
        self.assertNotIn("javascript:alert", html_out)
        self.assertNotIn("<ul", html_out.lower())
        self.assertNotIn("<ol", html_out.lower())

    def test_compat_audit_flags_external_links_style_tags_and_js_urls(self) -> None:
        bad = '<section><style>p{}</style><a href="https://example.org/x">x</a><a href="javascript:void(0)">y</a></section>'
        res = audit_wechat_html_compat(bad)
        self.assertFalse(res["passed"])
        joined = " ".join(res["issues"])
        self.assertIn("style", joined.lower())
        self.assertIn("external", joined.lower())
        self.assertIn("javascript", joined.lower())

    def test_wechat_publisher_slot_env_override_and_noop_detach(self) -> None:
        with patch.dict(os.environ, {"WRITEHUB_SLOT_WECHAT_PUBLISHER": "wenyan-mcp"}):
            art = derive_multi_views("# 标题\n\n一段正文。", ["wechat"])[0]
            self.assertEqual(art.metadata["wechat_publisher_provider"], "wenyan-mcp")
            self.assertTrue(art.metadata["compat_audit"]["passed"])

    def test_xhs_svg_wraps_overlong_latin_and_url_tokens_without_overflow(self) -> None:
        long_tok = "https://github.com/example/very-long-repository-name-that-exceeds-card-width/blob/main/file.py"
        lines = _wrap_lines(long_tok, width=22, max_lines=3)
        self.assertGreaterEqual(len(lines), 2)
        for ln in lines:
            self.assertLessEqual(sum(0.56 if ord(c) < 128 else 1.0 for c in ln), 23.0)
        art = render_xhs_svg_deck("超长测试标题", [{"heading": "Overview", "paragraphs": [long_tok]}], [long_tok])
        self.assertIn("<svg", art.content)
        self.assertEqual(art.metadata["cards_rendered"], 1)


if __name__ == "__main__":
    unittest.main()
