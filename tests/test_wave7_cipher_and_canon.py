"""Tests for Wave 7: Editable CIPHER learned rules API/store and canon serial-stats/codex MCP integration."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from writehub.kernel.store import WriteHubStore
from writehub.surfaces._http_extra import handle_extra_post
from writehub.surfaces.mcp_server import dispatch_tool


class Wave7CipherAndCanonTests(unittest.TestCase):
    def test_store_and_http_learned_rules_list_and_delete(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            st = WriteHubStore(Path(tmp) / "wh.db")
            st.increment_learned_rule("cut-signpost", "wechat_article", "Trim signposts", {"pattern": "值得注意的是"})
            listed = handle_extra_post("/api/learned-rules", {"action": "list"}, st)
            self.assertTrue(listed["ok"])
            self.assertEqual(listed["count"], 1)
            self.assertEqual(listed["rules"][0]["rule_key"], "cut-signpost")

            deleted = handle_extra_post("/api/learned-rules", {"action": "delete", "rule_key": "cut-signpost"}, st)
            self.assertTrue(deleted["deleted"])
            after = handle_extra_post("/api/learned-rules", {"action": "list"}, st)
            self.assertEqual(after["count"], 0)

    def test_mcp_canon_check_returns_serial_style_stats_and_codex_context(self) -> None:
        res = dispatch_tool(
            "writehub_canon_check",
            {
                "canon_ir": {
                    "characters": {
                        "lin": {"name": "林青", "context_mode": "always", "summary": "主角"},
                        "hidden": {"name": "赵岳", "context_mode": "never", "summary": "幕后"},
                    },
                    "knowledge_ledger": [
                        {"fact_id": "secret", "reveal_floor_unit": 5, "known_by": ["赵岳"], "forbidden_premature_leak_patterns": ["密室钥匙"]}
                    ],
                },
                "unit_texts": {
                    "1": "他眼底闪过一丝冷意。窗外的雨敲着铁皮棚顶发出闷响。",
                    "2": "她眼底闪过一丝冷意。窗外的雨敲着铁皮棚顶发出闷响。",
                },
                "pov_actor": "林青",
                "scene_text": "林青推开门。",
            },
        )
        self.assertTrue(res["passed"])
        self.assertEqual(res["serial_style_stats"]["chapters"], 2)
        self.assertTrue(any("铁皮棚顶" in s["text"] for s in res["serial_style_stats"]["repeated_sentences"]))
        self.assertEqual([c["id"] for c in res["codex_context"]["included_characters"]], ["lin"])
        self.assertEqual(res["codex_context"]["visible_knowledge"], [])


if __name__ == "__main__":
    unittest.main()
