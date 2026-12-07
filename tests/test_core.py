"""Core layer tests: manifest, canonical DocumentIR, SQLite store & migration, sanitize & arch_audit."""

from __future__ import annotations

import os
import sqlite3
import tempfile
import unittest
from pathlib import Path

from writehub.kernel.arch_audit import run_arch_audit
from writehub.kernel.doc import is_pure_english_paragraph, load_user_dictionary, parse_document
from writehub.kernel.manifest import (
    get_slot_provider,
    is_module_enabled,
    repo_root,
    set_module_state,
    swap_slot_provider,
    temporary_disabled_modules,
    verify_modules,
)
from writehub.kernel.profiles import list_profiles, resolve_profile
from writehub.kernel.sanitize import audit_repo_sanitization
from writehub.kernel.store import WriteHubStore


class TestCoreLayer(unittest.TestCase):
    def test_manifest_verify_and_detachment(self) -> None:
        rep = verify_modules()
        self.assertTrue(rep["passed"], rep.get("errors"))
        from writehub import __version__
        self.assertEqual(rep["version"], __version__)
        with temporary_disabled_modules(("stages.craft",)):
            self.assertFalse(is_module_enabled("stages.craft"))
            self.assertFalse(is_module_enabled("craft.editorial"))
            self.assertTrue(is_module_enabled("kernel"))
            drep = verify_modules()
            self.assertTrue(drep["passed"])
            self.assertGreaterEqual(drep["detached_count"], 1)

    def test_out_of_tree_override_enable_disable_swap(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            prev = os.environ.get("WRITEHUB_HOME")
            os.environ["WRITEHUB_HOME"] = tmp
            try:
                set_module_state("stages.longform", enabled=False)
                self.assertFalse(is_module_enabled("stages.longform"))
                set_module_state("stages.longform", enabled=True)
                self.assertTrue(is_module_enabled("stages.longform"))
                swap_slot_provider("pdf_typesetter", "source-only")
                self.assertEqual(get_slot_provider("pdf_typesetter"), "source-only")
            finally:
                if prev is None:
                    os.environ.pop("WRITEHUB_HOME", None)
                else:
                    os.environ["WRITEHUB_HOME"] = prev

    def test_doc_canonical_line_mapping_and_ignores(self) -> None:
        src = "---\ntitle: Test\n---\n\nLine 5 prose.\n<!-- writehub-disable-next-line cn-ai-filler -->\n值得注意的是 Line 7.\n```python\nx = 1\n```\nLine 11 end.\n"
        ir = parse_document(src)
        idx_l5 = src.index("Line 5")
        idx_l7 = src.index("值得注意的是")
        idx_code = src.index("x = 1")
        idx_l11 = src.index("Line 11")
        self.assertEqual(ir.offset_to_line(idx_l5), 5)
        self.assertEqual(ir.offset_to_line(idx_l7), 7)
        self.assertTrue(ir.should_ignore(idx_l7, idx_l7 + 5, "cn-ai-filler"))
        self.assertTrue(ir.is_protected(idx_code, idx_code + 5))
        self.assertEqual(ir.offset_to_line(idx_l11), 11)
        self.assertTrue(is_pure_english_paragraph("Pure English paragraph with numbers 42."))
        self.assertFalse(is_pure_english_paragraph("中英混排 English paragraph."))

    def test_user_dictionary_layers(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".writehub-dict.txt").write_text("# comment\nCustomTermXYZ\n", encoding="utf-8")
            terms = load_user_dictionary(project_dir=Path(tmp), extra_terms=("InlineToken",))
            self.assertIn("CustomTermXYZ", terms)
            self.assertIn("InlineToken", terms)

    def test_store_fts_cipher_trail_and_legacy_migration(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dbp = Path(tmp) / "legacy.db"
            # Simulate a pre-existing v6 DB missing newer columns.
            conn = sqlite3.connect(str(dbp))
            try:
                conn.execute("CREATE TABLE writing_memories (id INTEGER PRIMARY KEY, slug TEXT UNIQUE, domain TEXT, title TEXT, content TEXT, tags TEXT, created_at TEXT, updated_at TEXT)")
                conn.commit()
            finally:
                conn.close()
            st = WriteHubStore(dbp)
            st.upsert_memory("m1", "Research Note", "Typst compiles sub-second PDFs cleanly.", tags=["oss"])
            hits = st.search_memories("Typst")
            self.assertEqual(len(hits), 1)
            r = st.save_diff_rule("值得注意的是，", "", domain="general", rationale="Remove filler")
            self.assertEqual(len(st.list_diff_rules()), 1)
            st.toggle_diff_rule(r["rule_key"], enabled=False)
            self.assertEqual(len(st.list_diff_rules()), 0)
            st.delete_diff_rule(r["rule_key"])
            e1 = st.append_trail_event("doc1", "human_edit", char_delta=42)
            e2 = st.append_trail_event("doc1", "human_edit", char_delta=18)
            self.assertEqual(e2["prev_hash"], e1["event_hash"])
            self.assertEqual(len(st.get_trail("doc1")), 2)

    def test_profiles_arch_audit_and_sanitize(self) -> None:
        self.assertEqual(len(list_profiles()), 12)
        self.assertEqual(resolve_profile("tech_security_report")["id"], "technical_doc")
        arch = run_arch_audit(repo_root(), strict=True)
        self.assertTrue(arch["passed"], arch["findings"])
        self.assertFalse(arch["hard_caps_enforced"])
        self.assertEqual(arch["findings_count"], 0)
        san = audit_repo_sanitization(repo_root(), strict=True)
        self.assertTrue(san["passed"], san["findings"])


if __name__ == "__main__":
    unittest.main()
