"""Regression cases for indexing, protected text and evidence provenance."""

import importlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from writehub.kernel.fast_core import get_clean_sentence_lengths, parse_doc
from writehub.kernel.module_bus import load_modules_manifest, override_state_signature, temporary_disabled_modules
from writehub.plugins.claim_graph import build_claim_evidence_graph
from writehub.plugins.evidence_lock import extract_evidence_ledger, verify_against_evidence
from writehub.plugins.manuscript_engine import audit_manuscript_project
from writehub.surfaces.batch_runner import run_batch


class DocumentBoundaryTests(unittest.TestCase):
    def test_concurrent_override_writers_keep_all_edits_and_receipts(self):
        with tempfile.TemporaryDirectory() as tmp:
            code = ("import sys; from pathlib import Path; from writehub.module_bus import set_module_override; "
                    "set_module_override(sys.argv[2], enabled=False, home_dir=Path(sys.argv[1]))")
            names = ["span_lock", "voice_dna", "claim_graph"]
            writers = [subprocess.Popen([sys.executable, "-c", code, tmp, name]) for name in names]
            self.assertEqual([p.wait(timeout=30) for p in writers], [0] * len(names))
            root = Path(tmp)
            state = json.loads((root / "local/modules-override.json").read_text(encoding="utf-8"))
            self.assertEqual(set(state["modules"]), set(names))
            lines = (root / "data/status/modules-changelog.jsonl").read_text(encoding="utf-8").splitlines()
            records = [json.loads(line) for line in lines]
            self.assertEqual([r["seq"] for r in records], [1, 2, 3])
            self.assertEqual([r["prev_sha256"] for r in records[1:]], [r["entry_sha256"] for r in records[:-1]])

    def test_module_contracts_and_slot_cache_invalidation(self):
        for descriptor in load_modules_manifest()["modules"]:
            module = importlib.import_module(descriptor["import_path"])
            self.assertEqual(module.MODULE_MANIFEST["capabilities"], descriptor["capabilities"])
        with patch.dict(os.environ, {"WRITEHUB_SLOT_NLI_VERIFIER": "noop"}):
            offline = override_state_signature()
            os.environ["WRITEHUB_SLOT_NLI_VERIFIER"] = "deterministic-5tuple"
            self.assertNotEqual(override_state_signature(), offline)

    def test_body_line_numbers_match_prefix_counts(self):
        raw = "---\r\ntitle: notes\r\n---\r\n\n# Title\n\nAlpha\nOmega"
        ir = parse_doc(raw)
        for view, indices in (("raw", ir.raw_nl), ("clean", ir.clean_nl), ("nondiag", ir.raw_nl)):
            for pos in range(len(raw) + 2):
                self.assertEqual(ir.line_at(pos, view), 1 + sum(n <= pos for n in indices))
        for doc in (ir, replace(ir, masked_body=ir.masked[10:])):
            offset = len(doc.masked) - len(doc.masked_body)
            for pos in range(len(doc.masked_body) + 1):
                self.assertEqual(doc.line_at(pos, "body"), 1 + raw.count("\n", 0, offset + pos))

    def test_protected_sentences_do_not_enter_clean_stats(self):
        from writehub.kernel.tokenizer import sentence_beat_lengths
        ir = parse_doc("过程有详细说明。\n```\n这是应该屏蔽的很长的句子。\n```\n测试也有记录。")
        self.assertEqual(get_clean_sentence_lengths(ir, is_en=False), tuple(sentence_beat_lengths(ir.clean_body)))

    def test_requirement_index_preserves_custom_ids_order_and_boundaries(self):
        files = {"SPEC.md": "See REQ-1", "b.md": "X-REQ-1 REQ-10 req-ſ", "a.md": "req-1 and A.01"}
        requirements = [{"id": "REQ-1", "keywords": ["unseen"]}, {"id": "REQ-S", "keywords": ["unseen"]},
                        {"id": "A.01", "keywords": ["unseen"]}, {"id": "OTHER", "keywords": ["see", "absent"]}]
        rows = audit_manuscript_project(files=files, requirements=requirements)["rtm"]["rows"]
        self.assertEqual([r["matched_files"] for r in rows], [["a.md"], ["b.md"], ["a.md"], []])
        files["b.md"] += " REQ-1"
        self.assertEqual(audit_manuscript_project(files=files)["rtm"]["rows"][0]["matched_files"], ["b.md", "a.md"])

    def test_hidden_target_and_above_root_are_distinct(self):
        files = {"docs/a.md": "[yes](../.notes.md)\n[no](../../b.md)\n[site](/b.md)\n[web](//example.org/b.md)",
                 ".notes.md": "Hidden", "/b.md": "Other"}
        report = audit_manuscript_project(files=files)
        misses = [f for f in report["findings"] if f["rule_id"] == "manuscript-broken-link"]
        self.assertEqual([(f["line"], f["excerpt"]) for f in misses], [(2, "../b.md")])

    def test_manuscript_portable_paths_and_collisions(self):
        files = {"Café.md": "# Alpha", "read.md": "[one](Cafe\u0301.md#alpha) [root](/)"}
        self.assertEqual(audit_manuscript_project(files=files)["findings"], [])
        files["CAFÉ.md"] = "# Beta"
        report = audit_manuscript_project(files=files)
        self.assertEqual(report["reference_graph"]["broken_links"], 1)
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            audit_manuscript_project(files={"a.md": "A", "./a.md": "B"})

    def test_exact_spec_filename_and_explicit_id_mode(self):
        files = {"docs/spec.md": "req-7 REQ-7", "myspec.md": "REQ-7 REQ-8 keyword"}
        report = audit_manuscript_project(files=files)
        self.assertEqual(report["rtm"]["rows"], [{"req_id": "req-7", "covered": True, "matched_files": ["myspec.md"]}])
        reqs = [{"id": "REQ-9", "keywords": ["keyword"]}, {"id": "REQ-10", "keywords": ["keyword"], "match": "id"}]
        rows = audit_manuscript_project(files=files, requirements=reqs)["rtm"]["rows"]
        self.assertEqual([r["covered"] for r in rows], [True, False])

    def test_exact_amount_currency_and_percentage_retention(self):
        ledger = extract_evidence_ledger("Budget $1200. Retain 1000%.")
        self.assertEqual(ledger.currencies, ["$1200"])
        self.assertEqual(ledger.percentages, ["1000%"])
        good = verify_against_evidence("Budget 1,200 USD. Retain 1000%.", ledger, require_anchor_retention=True)
        self.assertEqual(good["dropped_anchors"], [])
        bad = verify_against_evidence("Budget €1200. Retain 11000%.", ledger, require_anchor_retention=True)
        self.assertCountEqual(bad["dropped_anchors"], ["$1200", "1000%"])

    def test_derived_claim_points_to_both_measurements(self):
        evidence = "Budget $1200. Baseline latency 120ms; final latency 15ms."
        report = build_claim_evidence_graph("Observed an 8x speedup.", evidence)
        facts = extract_evidence_ledger(evidence).facts
        matched = set(report["nodes"][0]["matched_facts"])
        self.assertEqual({f.raw_value for f in facts if f.fact_id in matched}, {"120ms", "15ms"})

    def test_claim_line_skips_identical_heading(self):
        graph = build_claim_evidence_graph("# 42 active users\n42 active users")
        self.assertEqual([node["line"] for node in graph["nodes"]], [2])

    def test_read_failure_and_batch_limit(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "invalid.md")
            path.write_bytes(bytes([255]))
            for action in ("polish", "audit"):
                result = run_batch(folder, action=action, in_place=True)
                self.assertEqual(result["files_passed"], 0)
                self.assertIn("UnicodeDecodeError", result["results"][0]["error"])
                self.assertEqual(path.read_bytes(), bytes([255]))
            for limit in (0, -1):
                self.assertEqual(run_batch(folder, max_files=limit)["files_processed"], 0)
                self.assertEqual(run_batch(".", documents=[("a", "A"), ("b", "B")], max_files=limit)["files_processed"], 0)

    def test_batch_dispatch_respects_temporary_detachment(self):
        from writehub.kernel.contracts import run_discovered_plugins
        context = {"_fast_audit": True}
        run_discovered_plugins("Example text", "general_prose_biz", context)
        with temporary_disabled_modules(["stylometry_v2"]):
            summaries, _ = run_discovered_plugins("Example text", "general_prose_biz", context)
            self.assertFalse(any(item["module"].endswith(".stylometry_v2") for item in summaries))
