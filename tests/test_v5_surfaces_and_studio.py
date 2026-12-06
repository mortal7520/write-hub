"""WriteHub v5.0 CLI, HTTP, MCP, and Scrivener-style Studio surface integration tests."""

from __future__ import annotations

import base64
import io
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import zipfile
from contextlib import redirect_stdout
from pathlib import Path

from writehub.surfaces.cli import main as cli_main
from writehub.surfaces.http_server import create_http_server
from writehub.surfaces.mcp_server import _render_ui, handle_jsonrpc_request, list_mcp_tools

REPO = Path(__file__).resolve().parent.parent


def _run_cli(argv: list[str]) -> dict:
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = cli_main(argv)
    assert rc == 0, f"CLI exited {rc}: {buf.getvalue()}"
    return json.loads(buf.getvalue())


def _http_req(port: int, path: str, body: dict | None = None) -> tuple[int, dict]:
    url = f"http://127.0.0.1:{port}{path}"
    req = urllib.request.Request(url, method="POST" if body is not None else "GET")
    if body is not None:
        req.add_header("Content-Type", "application/json")
        req.add_header("Origin", f"http://127.0.0.1:{port}")
        data = json.dumps(body).encode("utf-8")
    else:
        data = None
    try:
        with urllib.request.urlopen(req, data=data, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read().decode("utf-8"))


class V5SurfacesAndStudioTests(unittest.TestCase):
    def test_v5_cli_commands_end_to_end(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            out_docx = td / "redline.docx"
            res_r = _run_cli([
                "redline",
                "--original-text", "Vendor shall not be liable for any damages.",
                "--revised-text", "Vendor liability is capped at 12 months of fees.",
                "--out", str(out_docx), "--json",
            ])
            self.assertTrue(res_r["ok"])
            self.assertTrue(out_docx.is_file())
            with zipfile.ZipFile(out_docx, "r") as zf:
                xml = zf.read("word/document.xml").decode("utf-8")
                self.assertIn("w:ins", xml)
                self.assertIn("w:del", xml)

            out_epub = td / "book.epub"
            res_e = _run_cli([
                "epub", "--text", "# Title\n\n## Chapter 1\n\nHello EPUB 3 world.",
                "--title", "Sample Book", "--out", str(out_epub), "--json",
            ])
            self.assertTrue(res_e["ok"])
            self.assertTrue(out_epub.is_file())
            with zipfile.ZipFile(out_epub, "r") as zf:
                self.assertEqual(zf.namelist()[0], "mimetype")

            res_pb = _run_cli(["playbook", "amazon_prfaq", "--text", "# Launch\nHeadline: Faster builds.\nFAQ: Why now?", "--json"])
            self.assertEqual(res_pb["playbook"], "amazon_prfaq")

            res_ds = _run_cli(["despin", "--text", "We aim to deliver 10x faster ROI soon, maybe next quarter.", "--json"])
            self.assertTrue(res_ds["ok"])
            self.assertIn("pushback_questions", res_ds)

            kb_dir = td / "kb"
            res_ing = _run_cli(["kb", "ingest", "--dir", str(kb_dir), "--title", "Latency Note", "--text", "P99 is 14ms.", "--json"])
            self.assertTrue(res_ing["ok"])
            res_q = _run_cli(["kb", "query", "--dir", str(kb_dir), "--query", "Latency 14ms", "--json"])
            self.assertGreaterEqual(len(res_q["hits"]), 1)

            res_wal = _run_cli(["wal", "record", "--data-dir", str(td), "--piece-id", "p1", "--lesson", "Lead with concrete number", "--json"])
            self.assertEqual(res_wal["piece_id"], "p1")
            res_sum = _run_cli(["wal", "summarize", "--data-dir", str(td), "--json"])
            self.assertEqual(res_sum["total_entries"], 1)

            res_hw = _run_cli(["resources", "--no-gpu", "--json"])
            self.assertTrue(res_hw["ok"])

            res_exp = _run_cli(["export", "--format", "feishu_tsv", "--text", "| ColA | ColB |\n|---|---|\n| 1 | 2 |", "--json"])
            self.assertIn("ColA\tColB", res_exp["tsv"])

            res_fid = _run_cli(["fidelity", "--source-text", "Works on Linux except ARM64; does not support IE11.", "--summary-text", "Works everywhere.", "--json"])
            self.assertFalse(res_fid["passed"])
            self.assertTrue(any(f["code"] == "summary-dropped-caveat" for f in res_fid["findings"]))

    def test_v5_http_endpoints_and_path_guard(self) -> None:
        srv = create_http_server("127.0.0.1", 0, with_store=False)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            st, hw = _http_req(port, "/api/resources?gpu=0")
            self.assertEqual(st, 200)
            self.assertTrue(hw["ok"])

            st, pb = _http_req(port, "/api/playbook", {"playbook": "legal_playbook", "text": "Liability is unlimited and payment is net 90 days."})
            self.assertEqual(st, 200)
            self.assertEqual(pb["playbook"], "legal_playbook")

            st, ds = _http_req(port, "/api/despin", {"text": "Industry-leading solution that could potentially double revenue."})
            self.assertEqual(st, 200)
            self.assertTrue(ds["ok"])

            st, rl = _http_req(port, "/api/redline", {"original_text": "Old clause.", "revised_text": "New clause."})
            self.assertEqual(st, 200)
            raw_docx = base64.b64decode(rl["docx_base64"])
            with zipfile.ZipFile(io.BytesIO(raw_docx), "r") as zf:
                self.assertIn("word/document.xml", zf.namelist())

            st, ep = _http_req(port, "/api/epub", {"title": "Test", "markdown": "## Ch 1\n\nBody."})
            self.assertEqual(st, 200)
            raw_ep = base64.b64decode(ep["epub_base64"])
            with zipfile.ZipFile(io.BytesIO(raw_ep), "r") as zf:
                self.assertEqual(zf.namelist()[0], "mimetype")

            st, ex = _http_req(port, "/api/export", {"format": "llms_bundle", "title": "Demo", "text": "# Demo\n\n## Install\nRun pip."})
            self.assertEqual(st, 200)
            self.assertIn("# Demo", ex["llms_txt"])

            st, fid = _http_req(port, "/api/fidelity", {"source_text": "Does not support IE11.", "summary_text": "Supports IE11."})
            self.assertEqual(st, 200)
            self.assertFalse(fid["passed"])

            # Path traversal outside workspace must be rejected with 400
            st, err = _http_req(port, "/api/kb", {"action": "lint", "kb_dir": str(REPO.parent)})
            self.assertEqual(st, 400)
            self.assertIn("outside allowed", err["error"])
        finally:
            srv.shutdown()
            srv.server_close()

    def test_v5_mcp_tools_and_studio_ui_bundle(self) -> None:
        self.assertEqual(len(list_mcp_tools("core")), 13)
        self.assertEqual(len(list_mcp_tools("studio")), 23)
        full_names = {t["name"] for t in list_mcp_tools("full")}
        self.assertEqual(len(full_names), 37)
        self.assertTrue({"writehub_playbook", "writehub_despin", "writehub_redline", "writehub_kb", "writehub_resources"}.issubset(full_names))

        r1 = handle_jsonrpc_request({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "writehub_resources", "arguments": {"check_gpu": False}}})
        self.assertTrue(r1["result"]["structuredContent"]["ok"])

        r2 = handle_jsonrpc_request({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "writehub_despin", "arguments": {"text": "We expect massive synergies soon."}}})
        self.assertTrue(r2["result"]["structuredContent"]["ok"])

        r3 = handle_jsonrpc_request({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "writehub_redline", "arguments": {"original_text": "A", "revised_text": "B"}}})
        self.assertTrue(r3["result"]["structuredContent"]["ok"])

        ui_html = _render_ui("ui://write-hub/studio.html") or ""
        self.assertIn("sceneBinderTools", ui_html)
        self.assertIn("v5PlaybookDrawer", ui_html)
        self.assertIn("btnExportRedline", ui_html)
        self.assertIn("btnExportEpub", ui_html)
        self.assertIn("splitMarkdownScenes", ui_html)
        self.assertNotIn("v5_workbench.js", ui_html)

        v5_js = (REPO / "public" / "v5_workbench.js").read_text(encoding="utf-8")
        self.assertNotIn("innerHTML", v5_js)


if __name__ == "__main__":
    unittest.main()
