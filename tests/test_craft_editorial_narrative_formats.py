"""Craft tests: editorial playbooks + negation guard + DF-QuAD, narrative POV firewall, Redline DOCX & EPUB 3."""

from __future__ import annotations

import base64
import io
import unittest
import zipfile

from writehub.stages.publish.derive_views import derive_markdown_views, render_svg_card
from writehub.stages.craft.editorial import analyze_de_spin, evaluate_dfquad, run_editorial_playbook, run_hostile_review
from writehub.stages.publish.epub3 import EPUB_MIME, compile_epub3
from writehub.stages.longform.narrative import (
    audit_golden_three,
    build_revision_pages,
    build_rolling_arc_plan,
    check_pov_firewall,
    extract_lorebook,
    fdx_to_fountain,
    fountain_to_fdx,
)
from writehub.stages.publish.redline_docx import build_docx, build_redline_docx
from writehub.stages.craft.voice_span import audit_revision_integrity, audit_voice_drift, extract_voice_dna, reconcile_span_edits


class TestEditorialNarrativeFormats(unittest.TestCase):
    def test_editorial_playbooks_legal_negation_and_dfquad(self) -> None:
        neg_clause = "Vendor shall NOT have unlimited liability under this Agreement."
        self.assertTrue(run_editorial_playbook(neg_clause, "legal_playbook")["passed"])
        red_clause = "Vendor accepts unlimited liability and Net 120 payment terms."
        red_rep = run_editorial_playbook(red_clause, "legal_playbook")
        self.assertFalse(red_rep["passed"])
        self.assertGreaterEqual(len(red_rep["redline_edits"]), 2)

        pm = run_editorial_playbook("## In-Scope\nCore API\n## Out-of-Scope\nMobile App", "pm_scope_lock")
        self.assertTrue(pm["passed"])
        ds = analyze_de_spin("This revolutionary game-changing tool reserves sole discretion to change terms.")
        self.assertGreaterEqual(len(ds["pushback_questions"]), 2)

        dfq = evaluate_dfquad(
            [{"id": "c1", "base_score": 0.6}, {"id": "a1", "base_score": 0.9}],
            [{"from": "a1", "to": "c1", "relation": "attack"}],
        )
        self.assertLess(dfq["scores"]["c1"], 0.2)
        self.assertIn("c1", dfq["weak_nodes"])

        hr = run_hostile_review("We improved speed without a baseline.", persona="reviewer2")
        self.assertEqual(hr["mode"], "structural_checklist_only")
        self.assertFalse(hr["passed"])

    def test_narrative_golden3_lorebook_pov_firewall_and_fdx(self) -> None:
        g3 = audit_golden_three(["陈野拔刀挡住追杀，欠条染血，门外忽然响起脚步声？"])
        self.assertTrue(g3["passed"])

        lore = extract_lorebook(["林默冷哼一声，随后在混战中身亡。", "次日，林默说道大家跟我走。"])
        self.assertFalse(lore["passed"])
        self.assertEqual(lore["contradictions"][0]["code"], "lore-dead-character-acting")

        secrets = [{"id": "s_killer", "terms": ["幕后黑手是老周"], "known_by": ["老周"], "revealed_in_chapter": 10, "visibility": "detected"}]
        leak = check_pov_firewall("陈野猜到幕后黑手是老周。", pov_character="陈野", chapter_num=3, secrets=secrets)
        self.assertFalse(leak["passed"])
        self.assertEqual(leak["leaks"][0]["code"], "pov-epistemic-leak")
        ok_pov = check_pov_firewall("陈野猜到幕后黑手是老周。", pov_character="陈野", chapter_num=12, secrets=secrets)
        self.assertTrue(ok_pov["passed"])

        arc = build_rolling_arc_plan(5, arc_length=10, active_threads=["debt"])
        self.assertEqual(arc["active_arc"]["arc"], 1)

        fnt = "INT. LAB - NIGHT\n\nALICE\n(quietly)\nShip it.\n"
        fdx = fountain_to_fdx(fnt, title="Demo")
        self.assertIn("<FinalDraft", fdx["fdx_xml"])
        back = fdx_to_fountain(fdx["fdx_xml"])
        self.assertIn("INT. LAB - NIGHT", back["fountain_text"])
        rev = build_revision_pages(fnt, fnt.replace("Ship it.", "Ship v7."))
        self.assertGreaterEqual(rev["changed_lines"], 1)

    def test_redline_docx_and_epub3(self) -> None:
        dx = build_docx("# 通知\n\n各单位请按期完成复核。", title="通知", style="gbt9704")
        self.assertTrue(dx["ok"] and dx["byte_length"] > 300)
        rl = build_redline_docx("Vendor accepts unlimited liability.", edits=[{"target": "unlimited liability", "replacement": "liability capped at 12 months", "rule_id": "red:cap", "comment": "Cap exposure"}])
        self.assertTrue(rl["ok"] and rl["revisions_count"] >= 1 and rl["comments_count"] == 1)
        with zipfile.ZipFile(io.BytesIO(base64.b64decode(rl["docx_base64"])), "r") as zf:
            xml = zf.read("word/document.xml").decode("utf-8")
            self.assertIn("w:del", xml)
            self.assertIn("w:ins", xml)
            self.assertIn("word/comments.xml", zf.namelist())

        ep = compile_epub3("# Ch 1\n\nHello **world**.", title="Book")
        with zipfile.ZipFile(io.BytesIO(base64.b64decode(ep["epub_base64"])), "r") as zf:
            first = zf.infolist()[0]
            self.assertEqual(first.filename, "mimetype")
            self.assertEqual(first.compress_type, zipfile.ZIP_STORED)
            self.assertEqual(zf.read("mimetype").decode("ascii"), EPUB_MIME)

    def test_absorbed_local_gems_voice_span_revision_views_and_overlay(self) -> None:
        import json, os, tempfile
        from pathlib import Path
        from writehub.stages.craft.cn_lint import lint_cn_and_vertical

        dna = extract_voice_dna("我直接说结论。延时从 48ms 降到了 2.4ms！你怎么看？", profile_name="direct")
        drift = audit_voice_drift("我直接说结论。延时从 40ms 降到了 2.4ms！你觉得呢？", dna)
        self.assertTrue(drift["passed"])

        locked_src = "Intro text.\n<!-- lock:start -->\nDo not touch me.\n<!-- lock:end -->\nTail."
        ok_ed = reconcile_span_edits(locked_src, [{"edit_id": "e1", "matched_text": "Intro text.", "replacement": "Lead."}])
        self.assertTrue(ok_ed["passed"] and ok_ed["text"].startswith("Lead."))
        bad_ed = reconcile_span_edits(locked_src, [{"edit_id": "e2", "matched_text": "Do not touch me.", "replacement": "X"}], raise_on_conflict=False)
        self.assertFalse(bad_ed["passed"])

        rev = audit_revision_integrity("Measured 12ms latency.", "Measured latency improved dramatically with zero numbers.")
        self.assertFalse(rev["passed"])
        self.assertIn("12ms", rev["dropped_numbers"])

        views = derive_markdown_views("# Launch\n\nWriteHub v7 cuts 75% bloat.\n\nRuns Harper and Vale natively.", title="WriteHub v7")
        self.assertIn("x_thread", views["views"])
        self.assertIn("xiaohongshu", views["views"])
        svg = render_svg_card("WriteHub v7", "Zero bloat.\nReal OSS engines.", ratio="3:4")
        self.assertIn("<svg", svg["svg"])

        with tempfile.TemporaryDirectory() as tmp:
            ovp = Path(tmp) / "overlay.json"
            ovp.write_text(json.dumps({"blacklist_rules": [{"id": "veto-x", "reason": "vetoed", "patterns": ["forbidden-track-99"]}], "domain_overrides": {"novel_male": {"forbidden_terms": ["禁词甲"]}}}), encoding="utf-8")
            prev = os.environ.get("WRITEHUB_OVERLAY_PATH")
            os.environ["WRITEHUB_OVERLAY_PATH"] = str(ovp)
            try:
                r1 = lint_cn_and_vertical("Launch forbidden-track-99 now.", "tech_security_report")
                self.assertEqual(r1["blocking_count"], 1)
                r2 = lint_cn_and_vertical("他开口提到禁词甲。", "novel_male")
                self.assertEqual(r2["review_count"], 1)
            finally:
                if prev is None:
                    os.environ.pop("WRITEHUB_OVERLAY_PATH", None)
                else:
                    os.environ["WRITEHUB_OVERLAY_PATH"] = prev


if __name__ == "__main__":
    unittest.main()
