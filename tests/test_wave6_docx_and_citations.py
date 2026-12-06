"""Tests for Wave 6: Native OOXML tables/blockquotes/code/runs in DOCX and offline BibTeX/DOI integrity checks."""

from __future__ import annotations

import base64
import io
import unittest
import xml.etree.ElementTree as ET
import zipfile

from writehub.adapters.cite_verifier import verify_bibliography
from writehub.surfaces.deriver import derive_multi_views

_W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


class Wave6DocxAndCitationsTests(unittest.TestCase):
    def test_native_docx_renders_real_ooxml_tables_blockquotes_code_and_inline_runs(self) -> None:
        md = (
            "# 实验报告\n\n"
            "## 对照结果\n\n"
            "> 关键结论：实测 **吞吐提升**，详见 `bench_v4`。\n\n"
            "| 模型 | 延迟 | 内存 |\n"
            "| --- | --- | --- |\n"
            "| 基线 | 12ms | 42MB |\n"
            "| 新版 | 1.4ms | 28MB |\n\n"
            "```python\n"
            "print('ok')\n"
            "```\n"
        )
        art = derive_multi_views(md, ["docx"], docx_style="academic")[0]
        raw = base64.b64decode(art.content)
        with zipfile.ZipFile(io.BytesIO(raw), "r") as zf:
            xml_bytes = zf.read("word/document.xml")
        root = ET.fromstring(xml_bytes)
        xml_str = xml_bytes.decode("utf-8")

        # Real OOXML table with header + 2 data rows = 3 rows
        tables = root.findall(f".//{_W_NS}tbl")
        self.assertEqual(len(tables), 1)
        rows = tables[0].findall(f"{_W_NS}tr")
        self.assertEqual(len(rows), 3)
        self.assertIn("1.4ms", xml_str)
        # Real bold run (<w:b/>) and monospace code run (Consolas)
        self.assertIn("<w:b/>", xml_str)
        self.assertIn("Consolas", xml_str)
        # Real blockquote left border (<w:pBdr>)
        self.assertIn("<w:pBdr>", xml_str)
        # Raw markdown pipes & bold stars must NOT leak as literal prose
        self.assertNotIn("| --- |", xml_str)
        self.assertNotIn("**吞吐提升**", xml_str)

    def test_cite_verifier_offline_catches_duplicate_keys_bad_doi_and_placeholder_metadata(self) -> None:
        bib = (
            "@article{dup2025, title={Real Paper Title}, author={Lin, Q.}, journal={ACL}, year={2025}, doi={10.18653/v1/2025.acl-long.1}}\n"
            "@article{dup2025, title={Second Copy}, author={Lin, Q.}, journal={ACL}, year={2025}}\n"
            "@article{baddoi2025, title={Another Paper}, author={Xu, H.}, journal={NeurIPS}, year={2025}, doi={not-a-valid-doi}}\n"
            "@article{stub2099, title={Untitled}, author={Anon}, year={2099}}\n"
        )
        res = verify_bibliography(bib, prose_text=r"See \cite{dup2025}.", allow_online=False)
        self.assertFalse(res["passed"])
        by_key = {e["cite_key"]: e for e in res["entries"]}
        self.assertIn("dup2025", res["duplicate_cite_keys"])
        self.assertEqual(by_key["baddoi2025"]["verdict"], "invalid_doi_syntax")
        self.assertTrue(any("Untitled" in n or "year" in n.lower() for n in by_key["stub2099"]["notes"]))
        self.assertIn("baddoi2025", res["orphan_bib_keys"])

    def test_cite_verifier_offline_passes_clean_entry(self) -> None:
        bib = "@article{ok2025, title={Empirical Study of Writing Tools}, author={Chen, M.}, journal={CHI}, year={2025}, doi={10.1145/3613904.3642001}}"
        res = verify_bibliography(bib, prose_text=r"As shown in \cite{ok2025}.", allow_online=False)
        self.assertTrue(res["passed"], res)
        self.assertEqual(res["duplicate_cite_keys"], [])
        self.assertEqual(res["orphan_bib_keys"], [])


if __name__ == "__main__":
    unittest.main()
