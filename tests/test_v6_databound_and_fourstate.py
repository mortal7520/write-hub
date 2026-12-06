"""Wave 3 tests for data_bound_prose and four_state_verifier."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from writehub.plugins.data_bound_prose import check_bound_prose_drift, compile_data_bound_prose
from writehub.plugins.four_state_verifier import compress_evidence_cards, verify_claims_four_state


class V6DataBoundAndFourStateTests(unittest.TestCase):
    def test_data_bound_prose_compiles_csv_json_kv_and_catches_drift(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            (td / "bench.csv").write_text("run,p99_ms\nwin,12\nwsl,18\n", encoding="utf-8")
            (td / "meta.json").write_text(json.dumps({"release": {"version": "6.0.0"}}), encoding="utf-8")
            (td / "vars.env").write_text("OWNER=core-team\n", encoding="utf-8")

            md = (
                "Release {{json:meta.json#release.version}} by {{kv:vars.env#OWNER}} "
                "hit {{csv:bench.csv#where=run:win,col=p99_ms}}ms on Windows "
                "(avg {{csv:bench.csv#col=p99_ms,agg=mean}}ms)."
            )
            res = compile_data_bound_prose(md, base_dir=td)
            self.assertTrue(res["passed"])
            self.assertEqual(res["bindings_count"], 4)
            self.assertIn("Release 6.0.0 by core-team hit 12ms on Windows (avg 15ms).", res["rendered_text"])

            # Mutate underlying CSV and verify drift detector flags it
            (td / "bench.csv").write_text("run,p99_ms\nwin,29\nwsl,18\n", encoding="utf-8")
            drift = check_bound_prose_drift(res["rendered_text"], res["bindings"], base_dir=td)
            self.assertFalse(drift["passed"])
            self.assertTrue(any(d["code"] == "data-binding-value-drift" for d in drift["drifts"]))

            # Path traversal must be blocked
            with self.assertRaises(ValueError):
                compile_data_bound_prose("{{kv:../secret.env#KEY}}", base_dir=td, strict=True)

    def test_four_state_verifier_distinguishes_all_four_states(self) -> None:
        evidence = (
            "WriteHub runs on Python 3.10 with 0 third-party dependencies.\n"
            "Local benchmark reached 12ms latency on Windows.\n"
            "The tool does not support Internet Explorer 11.\n"
        )
        cards = compress_evidence_cards(evidence)
        self.assertEqual(cards["cards_count"], 3)

        draft = (
            "WriteHub runs on Python 3.10 with 0 third-party dependencies.\n"
            "Local benchmark reached 45ms latency on Windows.\n"
            "The tool supports Internet Explorer 11 natively.\n"
            "Our server also integrates quantum blockchain replication.\n"
            "In my opinion, clean tooling saves time.\n"
        )
        rep = verify_claims_four_state(draft, evidence)
        self.assertFalse(rep["passed"])
        self.assertGreaterEqual(rep["counts"]["SUPPORTED"], 1)
        self.assertGreaterEqual(rep["counts"]["CONTRADICTED"], 2)
        self.assertGreaterEqual(rep["counts"]["UNVERIFIED"], 1)
        self.assertGreaterEqual(rep["counts"]["OUT_OF_SCOPE"], 1)

        # Deep unit normalization (1200ms == 1.2s), subject-object swap & caveat erosion
        ev2 = (
            "EngineA is faster than EngineB at 1200ms latency.\n"
            "Caching runs only on Linux x86_64 hosts.\n"
        )
        dr2 = (
            "EngineA is faster than EngineB at 1.2s latency.\n"
            "EngineB is faster than EngineA at 1200ms latency.\n"
            "Caching runs on x86_64 hosts.\n"
        )
        r2 = verify_claims_four_state(dr2, ev2)
        self.assertEqual(r2["claims"][0]["verdict"], "SUPPORTED")
        self.assertEqual(r2["claims"][1]["verdict"], "CONTRADICTED")
        self.assertGreaterEqual(len(r2["caveat_warnings"]), 1)


if __name__ == "__main__":
    unittest.main()
