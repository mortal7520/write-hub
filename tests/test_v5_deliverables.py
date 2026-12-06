"""Wave 2 tests: Word Track Changes OOXML, EPUB 3, Feishu TSV, CF_HTML, llms.txt & unified segments."""

from __future__ import annotations

import base64
import io
import unittest
import xml.etree.ElementTree as ET
import zipfile

from writehub.renderers.docx_native import render_redline_docx
from writehub.renderers.epub_native import EPUB_MIME, compile_epub3
from writehub.renderers.pro_exports import (
    build_cf_html_payload,
    build_unified_segment_manifest,
    compile_llms_bundle,
    export_feishu_tsv,
)
from writehub.surfaces.deriver import derive_multi_views


class V5DeliverablesTests(unittest.TestCase):
    def test_word_redline_emits_valid_ooxml_track_changes_and_comments(self) -> None:
        orig = "Vendor liability shall be unlimited for all claims.\n\nPayment is due in 90 days."
        edits = [
            {
                "target": "unlimited",
                "replacement": "capped at 12 months of fees",
                "rule_id": "liability-cap",
                "comment": "Red-line: cap liability per standard playbook.",
            },
            {
                "target": "90 days",
                "replacement": "30 days",
                "rule_id": "payment-terms",
                "comment": "Amber fallback: Net-30 preferred.",
            },
        ]
        res = render_redline_docx(orig, edits=edits, author="Counsel")
        self.assertTrue(res["ok"])
        self.assertGreaterEqual(res["revisions_count"], 2)
        self.assertEqual(res["comments_count"], 2)
        raw = base64.b64decode(res["docx_base64"])
        with zipfile.ZipFile(io.BytesIO(raw), "r") as zf:
            names = set(zf.namelist())
            self.assertIn("word/document.xml", names)
            self.assertIn("word/comments.xml", names)
            doc_xml = zf.read("word/document.xml").decode("utf-8")
            com_xml = zf.read("word/comments.xml").decode("utf-8")
            ET.fromstring(doc_xml)
            ET.fromstring(com_xml)
            self.assertIn("<w:del ", doc_xml)
            self.assertIn("<w:ins ", doc_xml)
            self.assertIn("capped at 12 months of fees", doc_xml)
            self.assertIn("liability-cap", com_xml)

    def test_epub3_spec_valid_uncompressed_first_mimetype(self) -> None:
        md = "# 第一章 起风\n\n海面平静，但码头已经封锁。\n\n## 第二章 暗号\n\n他把旧怀表放在柜台上。"
        res = compile_epub3(md, title="海港夜话", author="林舟")
        self.assertTrue(res["ok"])
        self.assertEqual(res["chapters_count"], 2)
        raw = base64.b64decode(res["epub_base64"])
        with zipfile.ZipFile(io.BytesIO(raw), "r") as zf:
            infos = zf.infolist()
            self.assertEqual(infos[0].filename, "mimetype")
            self.assertEqual(infos[0].compress_type, zipfile.ZIP_STORED)
            self.assertEqual(zf.read("mimetype").decode("ascii"), EPUB_MIME)
            ET.fromstring(zf.read("META-INF/container.xml"))
            ET.fromstring(zf.read("OEBPS/content.opf"))
            nav = zf.read("OEBPS/nav.xhtml").decode("utf-8")
            ET.fromstring(nav)
            self.assertIn('epub:type="toc"', nav)
            self.assertIn("ch002.xhtml", nav)

    def test_feishu_tsv_cf_html_llms_bundle_and_unified_segments(self) -> None:
        md = (
            "# Release Plan\n\n"
            "| Feature | Priority | Owner |\n| --- | --- | --- |\n"
            "| Redline DOCX | P0 | Core |\n| EPUB 3 | P1 | Core |\n\n"
            "## Demo Script\n\n[画面提示：展示红线修订界面 | 口播原词：律师打开文件就能逐条点击接受或拒绝。]"
        )
        tsv = export_feishu_tsv(md)
        self.assertEqual(tsv["mode"], "markdown_table")
        self.assertEqual(tsv["row_count"], 2)
        self.assertIn("Redline DOCX\tP0\tCore", tsv["tsv"])

        cf = build_cf_html_payload("<p>你好 <b>微信</b></p>")
        cf_txt = cf.decode("utf-8")
        self.assertIn("Version:0.9", cf_txt)
        m_sf = int([ln for ln in cf_txt.splitlines() if ln.startswith("StartFragment:")][0].split(":")[1])
        m_ef = int([ln for ln in cf_txt.splitlines() if ln.startswith("EndFragment:")][0].split(":")[1])
        self.assertEqual(cf[m_sf:m_ef].decode("utf-8"), "<p>你好 <b>微信</b></p>")

        lb = compile_llms_bundle(md, project_name="WriteHub")
        self.assertIn("# WriteHub", lb["llms_txt"])
        self.assertIn("name: writehub", lb["skill_md"])

        sm = build_unified_segment_manifest(md)
        self.assertEqual(sm["segments_count"], 1)
        self.assertIn("律师打开文件", sm["srt"])
        self.assertIn("Dialogue: 0,", sm["ass"])

    def test_deriver_wires_v5_targets(self) -> None:
        md = "# 测试项目\n\n## 第一节\n\n- 登录功能: P0 核心入口"
        arts = derive_multi_views(md, ["epub3", "feishu_tsv", "cf_html", "llms_bundle", "segment_manifest"])
        self.assertEqual([a.target for a in arts], ["epub3", "feishu_tsv", "cf_html", "llms_bundle", "segment_manifest"])


if __name__ == "__main__":
    unittest.main()
