"""Wave 6 & 7 tests: AST WeChat HTML, v6 CLI/HTTP/MCP surfaces, and Studio v6 UI."""

from __future__ import annotations

import io
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from contextlib import redirect_stdout
from pathlib import Path

from writehub.renderers.wechat_html import apply_idempotent_pangu, audit_wechat_html_compat, render_wechat_html
from writehub.surfaces.cli import main as cli_main
from writehub.surfaces.http_server import create_http_server
from writehub.surfaces.mcp_server import _render_ui, handle_jsonrpc_request, list_mcp_tools

REPO = Path(__file__).resolve().parent.parent


def _cli(argv: list[str]) -> dict:
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = cli_main(argv)
    assert rc == 0, f"CLI exited {rc}: {buf.getvalue()}"
    return json.loads(buf.getvalue())


def _post(port: int, path: str, body: dict) -> tuple[int, dict]:
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}{path}",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "Origin": f"http://127.0.0.1:{port}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read().decode("utf-8"))


class V6SurfacesWechatAndStudioTests(unittest.TestCase):
    def test_ast_wechat_html_pangu_nested_lists_code_header_and_captions(self) -> None:
        once = apply_idempotent_pangu("实测Python3.10零依赖12ms跑完")
        self.assertEqual(once, "实测 Python3.10 零依赖 12ms 跑完")
        self.assertEqual(apply_idempotent_pangu(once), once)

        art = render_wechat_html(
            "实测报告",
            [
                {
                    "heading": "核心亮点",
                    "paragraphs": [
                        "- 一级要点Python3.10支持[官方文档](https://example.org/docs)",
                        "  - 二级嵌套要点`code_no_pangu中文`保持原样",
                        "![架构示意图](https://example.org/arch.png)",
                        "```python\nprint('ok')\n```",
                    ],
                }
            ],
            theme="tech",
        )
        html_out = art.content
        self.assertTrue(audit_wechat_html_compat(html_out)["passed"])
        self.assertIn("Python3.10", html_out)
        self.assertIn("◦", html_out)
        self.assertIn("#ff5f56", html_out)
        self.assertIn("<figcaption", html_out)
        self.assertIn("参考链接", html_out)
        self.assertIn("code_no_pangu中文", html_out)

    def test_v6_cli_commands_end_to_end(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            kb = td / "kb"
            r_cap = _cli(["capture", "--text", "嗯，我们实测 12ms。", "--kb-dir", str(kb), "--kind", "voice", "--title", "Voice Note", "--json"])
            self.assertTrue(r_cap["ok"])

            r_dbx = _cli(["draftbox", "--text", "# Hello\n\nBody.", "--title", "Post", "--target", "substack_ghost_md", "--out-dir", str(td / "dbx"), "--json"])
            self.assertTrue(r_dbx["human_review_required"])

            r_ppl = _cli(["perplexity", "--text", "值得注意的是，众所周知，这是一场深度探讨。", "--json"])
            self.assertTrue(r_ppl["ok"])

            (td / "m.csv").write_text("k,v\np99,11ms\n", encoding="utf-8")
            r_bind = _cli(["databind", "--text", "P99={{csv:m.csv#row=0,col=v}}", "--base-dir", str(td), "--json"])
            self.assertEqual(r_bind["rendered_text"], "P99=11ms")

            r_vc = _cli(["verify-claims", "--draft-text", "Latency is 11ms.", "--evidence-text", "Measured latency is 11ms.", "--json"])
            self.assertEqual(r_vc["counts"]["SUPPORTED"], 1)

            r_tl = _cli(["toulmin", "--text", "We must ship today because 100% guaranteed.", "--json"])
            self.assertTrue(r_tl["ok"])

            r_hs = _cli(["hostile", "--text", "Our model is faster.", "--persona", "reviewer2", "--json"])
            self.assertFalse(r_hs["passed"])

            r_op = _cli(["origin-proof", "--text", "My draft.", "--out-zip", str(td / "orig.zip"), "--json"])
            self.assertTrue(Path(r_op["out_zip"]).is_file())

            r_fdx = _cli(["fdx", "to-fdx", "--text", "INT. LAB - DAY\n\nLIN\nReady.", "--json"])
            self.assertIn("<FinalDraft", r_fdx["fdx_xml"])

            r_g3 = _cli(["golden3", "--chapter-text", "千年前大陆分为七国。今天天气不错，他回家睡觉了。", "--json"])
            self.assertFalse(r_g3["passed"])

            r_lb = _cli(["lorebook", "--text", "陈墨冷哼道：来青云宗！", "--json"])
            self.assertTrue(any(c["name"] == "陈墨" for c in r_lb["characters"]))

            r_sp = _cli(["sparkline", "--text", "现状痛点很多。\n\n想象未来的样子。\n\n现在就行动。", "--json"])
            self.assertTrue(r_sp["has_closing_cta"])

            r_pod = _cli(["podcast", "--text", "第一段核心事实。\n\n第二段实验结果。", "--json"])
            self.assertIn("-->", r_pod["srt"])

    def test_v6_http_mcp_and_studio_ui(self) -> None:
        srv = create_http_server("127.0.0.1", 0, with_store=False)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            for ep, payload in (
                ("/api/draftbox", {"title": "T", "text": "Body", "target": "feishu_tsv"}),
                ("/api/perplexity", {"text": "值得注意的是，实测 12ms。"}),
                ("/api/evolve-pareto", {"text": "12ms", "candidates": ["Measured 12ms.", "Seamlessly delve into 99ms!"], "evidence_text": "12ms"}),
                ("/api/verify-claims", {"draft_text": "Latency is 12ms.", "evidence_text": "Latency is 12ms."}),
                ("/api/toulmin", {"text": "We must ship."}),
                ("/api/hostile", {"text": "Fast.", "persona": "skeptical_exec"}),
                ("/api/origin-proof", {"text": "首先，其次，最后，综上所述。"}),
                ("/api/fdx", {"action": "to_fdx", "text": "INT. ROOM - DAY\n\nALICE\nHi."}),
                ("/api/golden3", {"chapters": ["退婚风波！陈墨皱眉问道：“谁敢动我？”"]}),
                ("/api/lorebook", {"text": "陈墨转身前往黑风城。"}),
                ("/api/sparkline", {"text": "现状很痛。\n\n想象更好未来。\n\n现在就行动。"}),
                ("/api/podcast", {"text": "核心结果 12ms。"}),
            ):
                st, data = _post(port, ep, payload)
                self.assertEqual(st, 200, f"{ep} failed: {data}")
                self.assertTrue(data.get("ok"), f"{ep} not ok: {data}")

            # Path confinement on /api/databind
            st, err = _post(port, "/api/databind", {"text": "x", "base_dir": str(REPO.parent)})
            self.assertEqual(st, 400)
            self.assertIn("outside allowed", err["error"])
        finally:
            srv.shutdown()
            srv.server_close()

        self.assertEqual(len(list_mcp_tools("core")), 13)
        self.assertEqual(len(list_mcp_tools("studio")), 23)
        self.assertEqual(len(list_mcp_tools("full")), 43)
        for tname, args in (
            ("writehub_draftbox", {"text": "Hello", "target": "substack_ghost_md"}),
            ("writehub_verify_claims", {"text": "Runs at 12ms.", "evidence_text": "Runs at 12ms."}),
            ("writehub_argument_review", {"action": "hostile", "text": "Fast.", "persona": "reviewer2"}),
            ("writehub_fiction_media", {"action": "sparkline", "text": "现状痛点。\n\n想象未来。\n\n立刻行动。"}),
            ("writehub_gpu_evolve", {"action": "perplexity", "text": "值得注意的是，深度探讨。"}),
        ):
            resp = handle_jsonrpc_request({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tname, "arguments": args}})
            self.assertTrue(resp["result"]["structuredContent"]["ok"], f"{tname}: {resp}")

        ui = _render_ui("ui://write-hub/studio.html") or ""
        self.assertIn("selectionSurgeryBar", ui)
        self.assertIn("v6DeepStudioDrawer", ui)
        self.assertIn("initSelectionSurgery", ui)
        self.assertNotIn("v6_studio.js", ui)
        v6_js = (REPO / "public" / "v6_studio.js").read_text(encoding="utf-8")
        self.assertNotIn("innerHTML", v6_js)


if __name__ == "__main__":
    unittest.main()
