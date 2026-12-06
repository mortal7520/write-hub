"""Tests for Task 10: Modular ES2022 Web Studio Canvas, Surgical Gutter, /api/span-apply & Full v4.0 E2E Gates."""

from __future__ import annotations

import json
from pathlib import Path
import threading
import unittest
import urllib.request

from writehub.http_server import create_http_server
from writehub.mcp_server import _render_ui


class StudioCanvasAndV4E2ETests(unittest.TestCase):
    def test_sep1865_inlines_all_modular_studio_scripts_with_zero_external_refs(self) -> None:
        html = _render_ui("ui://write-hub/studio.html") or ""
        self.assertNotIn('src="canvas.js"', html)
        self.assertNotIn('src="gutter.js"', html)
        self.assertNotIn('src="app.js"', html)
        self.assertNotIn('href="styles.css"', html)
        self.assertIn("whRenderBackdrop", html)
        self.assertIn("whApplySpanFix", html)

    def test_http_canvas_gutter_span_apply_hook_and_modules(self) -> None:
        srv = create_http_server("127.0.0.1", 0, with_store=False)
        port = srv.server_address[1]
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        try:
            for asset, needle in (("/canvas.js", "whRenderBackdrop"), ("/gutter.js", "whApplySpanFix")):
                with urllib.request.urlopen(f"http://127.0.0.1:{port}{asset}", timeout=3.0) as resp:
                    self.assertEqual(resp.status, 200)
                    self.assertIn(needle, resp.read().decode("utf-8"))

            req_span = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/span-apply",
                data=json.dumps({
                    "source_text": "值得注意的是，实测延迟 1.2ms。",
                    "edits": [{"edit_id": "e1", "start": 0, "end": 7, "replacement": "", "category": "slop_trim"}],
                }).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req_span, timeout=3.0) as r_span:
                span_out = json.loads(r_span.read().decode("utf-8"))
                self.assertTrue(span_out["ok"])
                self.assertEqual(span_out["text"], "实测延迟 1.2ms。")

            req_hook = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/hook",
                data=json.dumps({"event": "session-start"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req_hook, timeout=3.0) as r_hook:
                hook_out = json.loads(r_hook.read().decode("utf-8"))
                self.assertTrue(hook_out["ok"])
                self.assertIn("WriteHub v6.0.0 Brief", hook_out["message"])
        finally:
            srv.shutdown()
            srv.server_close()
            th.join(timeout=2.0)

    def test_v4_full_repo_governance_manuscript_and_sanitization_gates(self) -> None:
        from evals.run_evals import run_all_evals
        from writehub.kernel.arch_linter import audit_architecture
        from writehub.kernel.sanitize_audit import audit_repo_sanitization
        from writehub.plugins.manuscript_engine import audit_manuscript_project
        from writehub.surfaces.inspector import build_review_pack

        repo = Path(__file__).resolve().parent.parent
        self.assertTrue(audit_architecture(repo, strict=True)["passed"])
        self.assertTrue(run_all_evals(strict=True)["passed"])
        ms = audit_manuscript_project(project_dir=repo, domain_id="tech_security_report")
        self.assertTrue(ms["passed"], ms["findings"])
        san = audit_repo_sanitization(repo, strict=True)
        self.assertTrue(san["passed"], san["findings"])
        rpack = build_review_pack(repo)
        self.assertTrue(rpack["ok"])


if __name__ == "__main__":
    unittest.main()
