"""Wave 4 tests for argument_forensics (Toulmin, Hostile Review, AIGC FP risk, Origin Proof Bundle)."""

from __future__ import annotations

import tempfile
import unittest
import zipfile
from pathlib import Path

from writehub.plugins.argument_forensics import (
    audit_aigc_false_positive_risk,
    build_origin_proof_bundle,
    dissect_toulmin_argument,
    run_hostile_review,
)


class V6ArgumentHostileOriginTests(unittest.TestCase):
    def test_toulmin_and_hostile_reviewer_detect_leaps_and_track_resolution(self) -> None:
        weak = (
            "We must adopt our engine immediately because it is 100% guaranteed to eliminate all bugs.\n\n"
            "Benchmark hit 12ms latency.\n\n"
            "Everyone should migrate next week.\n"
        )
        t = dissect_toulmin_argument(weak)
        codes = {f["code"] for f in t["findings"]}
        self.assertIn("toulmin-unqualified-absolute", codes)
        self.assertIn("toulmin-missing-rebuttal", codes)
        self.assertIn("argument_graph_edges", t)

        circ = dissect_toulmin_argument("Our engine is significantly faster because our engine is faster and superior.")
        circ_codes = {f["code"] for f in circ["findings"]}
        self.assertIn("toulmin-unquantified-comparison", circ_codes)

        r1 = run_hostile_review(weak, persona="reviewer2")
        self.assertEqual(r1["probes_checked"], 6)
        self.assertFalse(r1["passed"])
        open_ids = [o["id"] for o in r1["open_objections"]]
        self.assertIn("r2_baseline", open_ids)

        revised = (
            "Compared against the v2 baseline with ablation on n=60 iterations, latency dropped to 12ms.\n\n"
            "However, limitation remains on ARM64 Windows where trade-off applies.\n"
        )
        r2 = run_hostile_review(revised, persona="reviewer2", prior_question_ids=open_ids)
        self.assertIn("r2_baseline", r2["resolved_from_prior"])
        self.assertIn("r2_failure_cases", r2["resolved_from_prior"])

    def test_aigc_false_positive_audit_and_origin_proof_zip(self) -> None:
        mech = "首先，我们需要明确目标。其次，系统性能非常重要。再次，测试覆盖很关键。最后，综上所述，结论十分明确。"
        fp = audit_aigc_false_positive_risk(mech)
        self.assertIn(fp["false_positive_risk"], ("medium", "high"))
        self.assertGreaterEqual(fp["template_markers_count"], 4)

        with tempfile.TemporaryDirectory() as tmp:
            zpath = Path(tmp) / "origin_proof.zip"
            res = build_origin_proof_bundle(
                "thesis-ch1",
                "Real human draft text.",
                snapshots=[{"timestamp": "2026-12-06T09:00:00Z", "text": "Early draft."}],
                source_notes=[{"title": "Field Notes", "content": "Interview quote."}],
                out_zip=zpath,
            )
            self.assertTrue(res["ok"])
            self.assertTrue(zpath.is_file())
            with zipfile.ZipFile(zpath, "r") as zf:
                names = set(zf.namelist())
                self.assertIn("origin_manifest.json", names)
                self.assertIn("current_draft.md", names)
                self.assertIn("snapshots/snap_01.md", names)


if __name__ == "__main__":
    unittest.main()
