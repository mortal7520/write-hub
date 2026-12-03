"""Tests for Task 8: transcreate_ir, zero-dep OOXML docx_native (GB/T 9704), 3:4 svg_cards & typst_compiler."""

from __future__ import annotations

import base64
import io
import os
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from writehub.deriver import derive_multi_views


class RenderersDocxSvgTypstTests(unittest.TestCase):
    def test_docx_and_svg_escape_control_and_xml_entities_and_gbt9704(self) -> None:
        dirty = "# 关于系统升级的通知 & <script>alert(1)</script>\x07\x00\n\n一、总体要求\n\n实测延迟 < 1.2ms & 吞吐提升 98% \"稳定\"。"
        with tempfile.TemporaryDirectory() as tmp:
            od = Path(tmp)
            arts = {
                a.target: a
                for a in derive_multi_views(
                    dirty,
                    ["docx", "xhs_svg", "typst_pdf"],
                    out_dir=od,
                    docx_style="gbt9704",
                )
            }
            raw_docx = base64.b64decode(arts["docx"].content)
            with zipfile.ZipFile(io.BytesIO(raw_docx), "r") as zf:
                self.assertIn("word/document.xml", zf.namelist())
                xml_bytes = zf.read("word/document.xml")
                root = ET.fromstring(xml_bytes)
                self.assertIsNotNone(root)
                self.assertIn("2098", xml_bytes.decode("utf-8"))
                self.assertIn("FangSong", xml_bytes.decode("utf-8"))
            with zipfile.ZipFile(od / arts["docx"].filename, "r") as zf_disk:
                self.assertIn("[Content_Types].xml", zf_disk.namelist())

            svg_root = ET.fromstring(arts["xhs_svg"].content)
            self.assertEqual(svg_root.attrib.get("viewBox"), "0 0 1080 1440")
            self.assertIn("typst_pdf", arts)

    def test_transcreate_ir_and_docx_detachment_isolation(self) -> None:
        from writehub.kernel.transcreate_ir import build_transcreation_ir

        long_p = (
            "# Distributed Ring Buffer Benchmark\n\n"
            "First sentence establishes baseline context across sixty-four shards with deterministic lock-free queues. "
            "Second sentence reports P99 latency dropping from 48ms to 1.2ms across twenty-four production nodes without packet loss or memory spikes.\n\n"
            "## Key Results\n\nThroughput increased by 340% under sustained burst load."
        )
        ir = build_transcreation_ir(long_p, domain_id="academic_paper")
        self.assertTrue(ir["thesis"])
        self.assertTrue(ir["metric_bullets"])

        abs_art = derive_multi_views(long_p, ["academic_abstract", "overseas_en"])
        self.assertTrue(abs_art[0].content.strip().endswith("```"))
        self.assertIn("English Positioning", abs_art[1].content)

        old = os.environ.get("WRITEHUB_DISABLE_MODULES")
        os.environ["WRITEHUB_DISABLE_MODULES"] = "docx_native"
        try:
            recs = []
            partial = derive_multi_views("# Title\n\nBody.", ["docx", "wechat", "xhs_svg"], module_receipts=recs)
            targets = [a.target for a in partial]
            self.assertNotIn("docx", targets)
            self.assertIn("wechat", targets)
            self.assertIn("xhs_svg", targets)
            self.assertTrue(any(r["module_id"] == "docx_native" and r["status"] == "DETACHED" for r in recs))
        finally:
            if old is None:
                os.environ.pop("WRITEHUB_DISABLE_MODULES", None)
            else:
                os.environ["WRITEHUB_DISABLE_MODULES"] = old


if __name__ == "__main__":
    unittest.main()
