"""Wave 1 tests for multi-source capture_pipeline and human-gated draftbox_hub."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from writehub.adapters.capture_pipeline import capture_to_kb, clean_voice_dictation, parse_highlights_markdown
from writehub.adapters.draftbox_hub import prepare_draftbox_package


class V6CaptureAndDraftboxTests(unittest.TestCase):
    def test_voice_highlights_file_and_offline_url_capture_to_kb(self) -> None:
        vc = clean_voice_dictation("嗯，那个，我们实测延迟降到了 12ms，然后的话零外部依赖。")
        self.assertIn("12ms", vc["cleaned_text"])
        self.assertGreater(vc["removed_filler_chars"], 0)

        hls = parse_highlights_markdown("# Ch1\n> [12:34] Never dump raw chunks.\n- Keep source timestamps.\n")
        self.assertEqual(len(hls), 2)
        self.assertEqual(hls[0]["anchor"], "12:34")

        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            kb = td / "kb"
            srt = td / "clip.srt"
            srt.write_text("1\n00:00:01,000 --> 00:00:03,000\nLatency dropped to 12ms.\n", encoding="utf-8")
            r_file = capture_to_kb(str(srt), kb, title="Benchmark Clip", tags=["bench"])
            self.assertTrue(r_file["ok"])
            self.assertEqual(r_file["extractor"], "stdlib_subtitle")
            self.assertIn("[00:00:01] Latency dropped to 12ms.", r_file["evidence_snippet"])

            r_csv = td / "m.csv"
            r_csv.write_text("metric,value\np99,12ms\n", encoding="utf-8")
            rc = capture_to_kb(str(r_csv), kb, title="Metrics Table")
            self.assertEqual(rc["extractor"], "stdlib_csv")
            self.assertIn("| metric | value |", rc["evidence_snippet"])

            r_url = capture_to_kb("https://example.org/post", kb, allow_live_tools=False)
            self.assertEqual(r_url["extractor"], "offline_url_stub")
            self.assertTrue((kb / "index.md").is_file())

    def test_draftbox_targets_enforce_human_gate_and_write_bundles(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            od = Path(tmp) / "out"
            for tgt in ("wechat_clipboard", "gmail_draft", "feishu_tsv", "cf_pages_bundle", "notebooklm_pack", "substack_ghost_md"):
                res = prepare_draftbox_package(
                    "Release Notes",
                    "## Highlights\n\n| Item | Value |\n|---|---|\n| P99 | 12ms |\n",
                    target=tgt,
                    out_dir=od / tgt,
                    recipient="team@example.org",
                )
                self.assertTrue(res["ok"])
                self.assertTrue(res["human_review_required"])
                self.assertTrue(res["auto_publish_forbidden"])
                self.assertGreaterEqual(len(res["written_paths"]), 1)
                self.assertTrue(Path(res["written_paths"][0]).is_file())


if __name__ == "__main__":
    unittest.main()
