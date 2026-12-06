"""Wave 4 tests: local resource probe, summary fidelity, WAL ratchet, authorship trail & Writing LSP."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from pathlib import Path

from writehub.adapters.local_resources import (
    AuthorshipTrail,
    TelemetryWAL,
    probe_local_resources,
    summary_fidelity_check,
)
from writehub.surfaces.lsp_server import diagnose_document, handle_lsp_message, run_stdio_lsp


class V5ResourcesAndLSPTests(unittest.TestCase):
    def test_probe_local_resources_runs_cleanly_without_hardcoded_paths(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            rep = probe_local_resources(home_dir=Path(td), check_gpu=False)
            self.assertTrue(rep["ok"])
            self.assertGreaterEqual(rep["total_checked"], 10)
            self.assertTrue(rep["media_policy"]["draftbox_human_gate"])

    def test_summary_fidelity_catches_dropped_caveat_and_polarity_flip(self) -> None:
        src = "该方案在内部压测中降低延迟 42%，但尚未在多租户生产环境验证，且不支持离线回滚。"
        bad_sum = "该方案降低延迟 42%，已全面适用于生产环境并支持回滚。"
        good_sum = "内部压测降低延迟 42%，但尚未在多租户生产验证，也不支持离线回滚。"
        rep = summary_fidelity_check(src, [bad_sum, good_sum])
        self.assertFalse(rep["passed"])
        self.assertIn("dropped-caveat", rep["per_summary"][0]["issues"])
        self.assertIn("polarity-flip-risk", rep["per_summary"][0]["issues"])
        self.assertEqual(rep["per_summary"][1]["issues"], [])

    def test_telemetry_wal_and_authorship_trail_integrity(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            wal = TelemetryWAL(Path(td))
            wal.record_outcome(piece_id="art-01", domain_id="wechat_article", channel="wechat", verdict="keep", metrics={"completion_pct": 54}, lesson="Concrete benchmark opening doubled completion")
            wal.record_outcome(piece_id="art-02", domain_id="wechat_article", channel="wechat", verdict="avoid", metrics={"completion_pct": 12}, lesson="Generic AI metaphor intro caused cliff drop")
            summ = wal.summarize(domain_id="wechat_article")
            self.assertEqual(summ["total_entries"], 2)
            self.assertEqual(len(summ["keep"]), 1)
            self.assertEqual(len(summ["avoid"]), 1)

            trail = AuthorshipTrail(Path(td))
            trail.record_event(doc_id="book-ch1", actor="human_draft", text_snapshot="初稿第一段。", note="manual draft")
            trail.record_event(doc_id="book-ch1", actor="human_edit", text_snapshot="初稿第一段，改掉了套话。", note="manual polish")
            ver = trail.verify_chain("book-ch1")
            self.assertTrue(ver["verified"])
            self.assertEqual(ver["human_events_count"], 2)

    def test_writing_lsp_diagnostics_quickfix_and_stdio_framing(self) -> None:
        doc = "虽然本方法提高了准确率，但必须承认我们尚未测试跨领域泛化，因此应谨慎理解这些结果。"
        diags = diagnose_document("file:///paper.tex", doc)
        self.assertTrue(any(d["code"] == "anti-defensive-self-undermining" for d in diags))

        state = {"docs": {}}
        init_res = handle_lsp_message({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}, state)
        self.assertEqual(init_res[0]["result"]["serverInfo"]["name"], "writehub-lsp")
        open_res = handle_lsp_message({"jsonrpc": "2.0", "method": "textDocument/didOpen", "params": {"textDocument": {"uri": "file:///paper.tex", "text": doc}}}, state)
        self.assertEqual(open_res[0]["method"], "textDocument/publishDiagnostics")

        # Framed stdio end-to-end test
        msgs = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            {"jsonrpc": "2.0", "id": 2, "method": "shutdown", "params": {}},
            {"jsonrpc": "2.0", "method": "exit", "params": {}},
        ]
        raw_in = b"".join(
            f"Content-Length: {len(b)}\r\n\r\n".encode("ascii") + b
            for b in (json.dumps(m).encode("utf-8") for m in msgs)
        )
        out_buf = io.BytesIO()
        rc = run_stdio_lsp(io.BytesIO(raw_in), out_buf)
        self.assertEqual(rc, 0)
        self.assertIn(b"writehub-lsp", out_buf.getvalue())


if __name__ == "__main__":
    unittest.main()
