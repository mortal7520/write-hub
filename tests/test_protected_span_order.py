"""Regression cases for source-order masking and legacy rewrite checkpoints."""
import hashlib
import re
import tempfile
import unittest
from pathlib import Path

from writehub.adapters.rewrite_runner import commit_rewrite_checkpoint, prepare_rewrite_checkpoint
from writehub.kernel.polisher_core import _mask_and_extract, _restore_masked, polish_text, verify_invariants_preserved
from writehub.kernel.registry import check_firewalls_and_blacklist
from writehub.store import WriteHubStore


class ProtectedSpanTests(unittest.TestCase):
    def test_mixed_inline_tokens_follow_source_order(self):
        source = "Use {name}, then HTTPS://example.org/a(b), then `x` and $a+b$."
        masked, entries, _, nonce = _mask_and_extract(source)
        self.assertEqual(entries, ["{name}", "HTTPS://example.org/a(b)", "`x`", "$a+b$"])
        self.assertEqual(_restore_masked(masked, entries, nonce), source)
        self.assertFalse(verify_invariants_preserved("{name} and `x`", "`x` and {name}")["passed"])
        with tempfile.TemporaryDirectory() as tmp:
            store = WriteHubStore(Path(tmp) / "test.db")
            cp = prepare_rewrite_checkpoint(source, store=store)
            result = commit_rewrite_checkpoint(cp["checkpoint_id"], cp["masked_text"], store=store)
            self.assertTrue(result["invariants_verified"], result)

    def test_legacy_checkpoints_use_their_original_token_order(self):
        original = "Use {name} in `code`."
        registry = {"0": "`code`", "1": "{name}"}
        nonce = "abc123"
        tokens = [f"\uE000WH_{nonce}_{idx}_{hashlib.sha256(raw.encode()).hexdigest()[:8]}\uE001"
                  for idx, raw in registry.items()]
        masked = f"Use {tokens[1]} in {tokens[0]}."
        with tempfile.TemporaryDirectory() as tmp:
            store = WriteHubStore(Path(tmp) / "test.db")
            store.save_pua_checkpoint(checkpoint_id="legacy", nonce=nonce, domain_id="everyday_writing",
                                      operation="refactor", original_text=original, masked_text=masked,
                                      registry=registry, surgical_brief=[])
            self.assertTrue(commit_rewrite_checkpoint("legacy", masked, store=store)["ok"])
            for invalid in (masked.replace(tokens[1], ""), masked + tokens[1],
                            f"Use {tokens[0]} in {tokens[1]}.", masked.replace("_1_", "_01_")):
                with self.subTest(invalid=invalid):
                    result = commit_rewrite_checkpoint("legacy", invalid, store=store)
                    self.assertTrue(result["rolled_back"])
                    self.assertEqual(result["final_text"], original)

    def test_fence_inside_html_does_not_hide_following_markdown_fence(self):
        html = "<pre>\r\n```\r\n</pre>\r\n"
        code = "```python\r\nprint('a\u00b7b')\r\n```\r\n"
        raw = html + code + "In order to verify this."
        result = polish_text(raw, mode="full")
        self.assertTrue(result["invariants_verified"])
        self.assertEqual(result["polished_text"], html + code + "To verify this.")

    def test_currency_and_math_share_a_line(self):
        source = "Budget $45 for invoice/export records. Formula $x/y$ and $0$."
        self.assertEqual(_mask_and_extract(source)[2]["latex_math"], ["$x/y$", "$0$"])

    def test_nested_markup_inside_code_stays_opaque(self):
        code = "`<const><script>utilize</script> x\u00b7y`"
        source = "Please utilize " + code
        result = polish_text(source, mode="full")
        self.assertTrue(result["invariants_verified"])
        self.assertEqual(result["polished_text"], "Please use " + code)

    def test_single_column_table_and_sentence_opener(self):
        table = "| Method |\n| :---: |\n| utilize |\n\n"
        text = table + "It is worth noting that our team finished."
        # At a sentence boundary the shortlisting hint must match both supported openers.
        self.assertEqual(polish_text(text, mode="full")["polished_text"].splitlines()[2], "| utilize |")
        self.assertEqual(polish_text("It is worth noting that our team finished.", mode="full")["polished_text"],
                         "Our team finished.")


class OverlayBlacklistTests(unittest.TestCase):
    def test_prefilter_matches_regex_on_raw_protected_and_unicode_text(self):
        for pattern in ("statusCODE", "item", r"end\s*point", "未授权"):
            overlay = {"blacklist_rules": [{"id": "test", "patterns": [pattern]}]}
            for text in ("No match.", "`STATUSCODE`", "İtem", "ıtem", "ſtatuscode", "终点endPoint。", "未授权"):
                with self.subTest(pattern=pattern, text=text):
                    report = check_firewalls_and_blacklist(text, "tech_security_report", overlay=overlay)
                    hits = [f["term"] for f in report["findings"] if f["code"] == "stop-loss-blacklist:test"]
                    expected = re.search(pattern, text, re.IGNORECASE)
                    self.assertEqual(hits, [expected.group()] if expected else [])
