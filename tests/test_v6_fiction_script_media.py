"""Wave 5 tests for script_fdx, fiction_craft (Golden-3 & Lorebook), and speech_media (Sparkline & Podcast)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from writehub.plugins.fiction_craft import audit_golden_three_chapters, extract_lorebook
from writehub.renderers.script_fdx import (
    audit_script_coverage,
    build_colored_revision_pages,
    fdx_to_fountain,
    fountain_to_fdx,
)
from writehub.renderers.speech_media import analyze_duarte_sparkline, build_media_render_plan, compile_podcast_dialogue


class V6FictionScriptMediaTests(unittest.TestCase):
    def test_fountain_fdx_roundtrip_revision_pages_and_coverage(self) -> None:
        fountain = (
            "INT. SERVER ROOM - NIGHT\n\n"
            "Red warning LEDs strobe across the rack.\n\n"
            "LIN\n"
            "(whispering)\n"
            "Latency just spiked past 900ms.\n\n"
            "CUT TO:\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            out_fdx = Path(tmp) / "pilot.fdx"
            res = fountain_to_fdx(fountain, title="Pilot", out_path=out_fdx)
            self.assertTrue(res["ok"])
            self.assertEqual(res["scene_count"], 1)
            self.assertIn("<FinalDraft", res["fdx_xml"])
            self.assertTrue(out_fdx.is_file())

            back = fdx_to_fountain(res["fdx_xml"])
            self.assertIn("INT. SERVER ROOM - NIGHT", back["fountain_text"])
            self.assertIn("LIN", back["fountain_text"])

            rev = build_colored_revision_pages(fountain, fountain.replace("900ms", "1200ms"), revision_color="Pink")
            self.assertEqual(rev["revision_color"], "Pink")
            self.assertGreaterEqual(rev["changed_line_count"], 1)
            self.assertIn("*", rev["marked_script"])

            cov = audit_script_coverage(fountain)
            self.assertTrue(cov["ok"])
            self.assertIn("LIN", cov["speaking_characters"])

    def test_golden_three_chapters_and_lorebook_extraction(self) -> None:
        weak_ch1 = (
            "千年前，大陆分为七大帝国。相传修仙体系分为九个境界。\n"
            "百年前这里曾经发生过一场大战，历史可以追溯到上古时代。\n"
            "今天天气不错，陈墨走在街上买了一碗面，吃完就回家睡觉了。\n"
        )
        g = audit_golden_three_chapters([weak_ch1], platform="qidian")
        self.assertFalse(g["passed"])
        codes = {f["code"] for f in g["findings"]}
        self.assertIn("golden3-ch1-missing-hook", codes)
        self.assertIn("golden3-exposition-wall", codes)

        ch1 = "陈墨皱眉盯着青云宗的大门，掏出一枚青铜令。林渊冷哼道：“今晚你走不掉！”"
        ch2 = "陈墨转身冲进黑风城，林渊追至青云宗外，赵烈拿出一把黑铁刀挡住去路。"
        lb = extract_lorebook({"ch01": ch1, "ch02": ch2})
        names = {c["name"] for c in lb["characters"]}
        self.assertIn("陈墨", names)
        self.assertIn("林渊", names)
        self.assertTrue(any(l["name"] == "青云宗" for l in lb["locations_and_factions"]))
        self.assertTrue(any(it["name"] == "青铜令" for it in lb["items_and_artifacts"]))

        # Cross-chapter dead-character continuity contradiction
        ch_dead = "林渊身亡断气倒在青云宗前。"
        ch_zombie = "第二天，林渊冷哼道：“我又回来了！”"
        lb2 = extract_lorebook({"ch01": ch1, "ch02": ch_dead, "ch03": ch_zombie})
        self.assertFalse(lb2["passed"])
        self.assertTrue(any(c["code"] == "lore-dead-character-acting" and c["entity"] == "林渊" for c in lb2["continuity_contradictions"]))

    def test_sparkline_podcast_and_media_plan(self) -> None:
        speech = (
            "目前团队每天都在手工复制表格，痛点在于改漏一个数字就全盘返工。\n\n"
            "想象一下，如果数据一变全文自动刷新，只需一键就能出稿。\n\n"
            "但传统工具卡在云端黑盒里，浪费时间还丢排版。\n\n"
            "现在就打开本地终端试试看，立刻把工作流收进自己手里。\n"
        )
        sp = analyze_duarte_sparkline(speech)
        self.assertTrue(sp["ok"])
        self.assertGreaterEqual(sp["oscillations"], 2)
        self.assertTrue(sp["has_closing_cta"])

        pod = compile_podcast_dialogue(speech, title="Live Data Prose", language="zh")
        self.assertGreaterEqual(pod["turns_count"], 6)
        self.assertIn("主播A", pod["script_markdown"])

        with tempfile.TemporaryDirectory() as tmp:
            plan = build_media_render_plan(speech, title="Live Data Prose", out_dir=Path(tmp) / "media", execute_ffmpeg=False)
            self.assertTrue(plan["ok"])
            self.assertIn("-->", plan["srt"])
            self.assertTrue((Path(tmp) / "media" / "captions.srt").is_file())


if __name__ == "__main__":
    unittest.main()
