"""Tests for Task 5: 6-suite offline quantitative golden eval & ReDoS/SSRF adversarial harness."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path


class EvalHarnessTests(unittest.TestCase):
    def test_eval_suites_and_baseline_regression_gate(self) -> None:
        from evals.run_evals import run_all_evals
        from writehub.cli import main as cli_main

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "baseline.json"
            rep = run_all_evals(save_baseline_path=base, strict=True)
            self.assertTrue(rep["ok"], rep)
            self.assertEqual(
                set(rep["suites"].keys()),
                {
                    "slop_style",
                    "claim_factuality",
                    "citation_hallucination",
                    "invariant_torture",
                    "detachment_chaos",
                    "adversarial_redos_ssrf",
                },
            )
            self.assertGreaterEqual(rep["aggregate"]["mean_f1"], 0.90)
            self.assertLessEqual(rep["aggregate"]["max_formal_fpr"], 0.05)
            self.assertEqual(rep["aggregate"]["invariant_pass_rate"], 1.0)
            self.assertLess(rep["aggregate"]["redos_max_ms"], 50.0)

            fake = json.loads(base.read_text(encoding="utf-8"))
            fake["aggregate"]["mean_f1"] = 1.02
            base.write_text(json.dumps(fake), encoding="utf-8")
            cmp_rep = run_all_evals(compare_path=base, strict=True)
            self.assertFalse(cmp_rep["ok"])
            self.assertTrue(cmp_rep["regression_diff"]["regressed"])

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = cli_main(["eval", "--strict", "--json"])
            self.assertEqual(rc, 0)
            self.assertTrue(json.loads(buf.getvalue())["ok"])


if __name__ == "__main__":
    unittest.main()
