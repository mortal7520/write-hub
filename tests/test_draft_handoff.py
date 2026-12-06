"""A draft request hands the original intent and source to a writer, then audits their text."""

import contextlib
import http.client
import io
import json
import os
import tempfile
import threading
import unittest
from unittest.mock import patch

from writehub.cli import main
from writehub.http_server import create_http_server
from writehub.mcp_server import handle_jsonrpc_request
from writehub.pipeline import run_writing_pipeline


class DraftHandoffTests(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.enter_patch = patch.dict(os.environ, {"WRITEHUB_HOME": home.name, "WRITEHUB_DATA_DIR": home.name})
        self.enter_patch.start()
        self.addCleanup(self.enter_patch.stop)
        self.request = "给周六来修收音机的邻居写条短信。下雨改在门厅碰头。"
        self.source = "约在九点。门铃坏了，到了敲两下门。"
        self.domain = "everyday_writing"

    def test_cli_handoff_and_review_of_independently_written_draft(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(["pipeline", "--action", "draft", "--text", self.request, "--evidence",
                         self.source, "--domain", self.domain, "--json"])
        self.assertEqual(code, 0)
        pending = json.loads(out.getvalue())
        self.assertEqual(pending["status"], "awaiting_draft")
        self.assertEqual(pending["brief"]["author_request"], self.request)
        self.assertEqual(pending["final_text"], "")
        self.assertFalse(pending["invariants_verified"])
        self.assertNotIn("audit_passed", pending)
        review = pending["writer_handoff"]["review_call"]
        self.assertEqual(review["arguments"]["evidence_text"], self.source)
        written = "周六九点见！要是下雨，咱们就在门厅修收音机。门铃坏了，到时敲两下门。"
        rpc = handle_jsonrpc_request({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
              "params": {"name": review["tool"], "arguments": {**review["arguments"], "text": written}}})
        audited = rpc["result"]["structuredContent"]
        self.assertEqual(audited["final_text"], written)
        self.assertEqual(audited["domain_id"], self.domain)
        self.assertIn("evidence", audited["audit"])

    def test_http_draft_is_pending_for_local_tier(self):
        with create_http_server("127.0.0.1", 0, with_store=False) as server:
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            conn = http.client.HTTPConnection(*server.server_address, timeout=3)
            try:
                payload = {"action": "draft", "text": self.request, "tier": "local"}
                conn.request("POST", "/api/pipeline", json.dumps(payload),
                             {"Content-Type": "application/json"})
                response = conn.getresponse()
                self.assertEqual(response.status, 200)
                pending = json.loads(response.read())
                self.assertEqual(pending["status"], "awaiting_draft")
                self.assertEqual(pending["brief"]["author_request"], self.request)
                self.assertEqual(pending["final_text"], "")
            finally:
                conn.close()
                server.shutdown()
                worker.join()

    def test_blank_request_and_agent_tier_do_not_publish_or_commit(self):
        blank = run_writing_pipeline(" \t\n", action="draft")
        self.assertFalse(blank["ok"])
        self.assertEqual(blank["status"], "needs_author_request")
        self.assertEqual(blank["final_text"], "")
        pending = run_writing_pipeline(self.request, action="draft", tier="agent",
                                       checkpoint_id="old", rewritten_masked_text="other draft")
        self.assertEqual(pending["status"], "awaiting_draft")
        self.assertNotIn("checkpoint", pending)


if __name__ == "__main__":
    unittest.main()
