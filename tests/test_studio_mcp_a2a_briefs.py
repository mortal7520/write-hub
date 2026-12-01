"""Integration tests for 12-domain routing, 7/7 plugins, Pre-Write Blueprints, SEP-1865 MCP UI, A2A, and Studio."""

from __future__ import annotations

import contextlib
import gzip
import io
import json
import sys
import threading
import unittest
import urllib.request
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from writehub.blueprints import compile_writing_brief
from writehub.cli import main as cli_main
from writehub.contracts import discover_plugins
from writehub.http_server import create_http_server
from writehub.mcp_server import handle_jsonrpc_request, list_mcp_tools
from writehub.registry import list_domains, route_task


class StudioMcpA2aBriefTests(unittest.TestCase):
    def test_01_twelve_domains_and_eleven_plugins_loaded(self) -> None:
        doms = list_domains()
        self.assertEqual(len(doms), 12)
        dom_ids = {d.domain_id for d in doms}
        self.assertIn("everyday_writing", dom_ids)
        self.assertIn("open_source_launch", dom_ids)

        self.assertEqual(route_task("帮我回复邮件确认明天安排")["domain_id"], "everyday_writing")
        self.assertEqual(route_task("Draft Show HN and GitHub README launch copy")["domain_id"], "open_source_launch")

        caps = discover_plugins()
        self.assertEqual(len(caps), 11)
        self.assertTrue(all(c.loaded for c in caps), [c.to_dict() for c in caps])

    def test_02_mcp_20_tools_profiles_toon_and_sep1865_resources(self) -> None:
        init = handle_jsonrpc_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        self.assertIn("resources", init["result"]["capabilities"])

        tools = handle_jsonrpc_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
        tool_names = {t["name"] for t in tools["result"]["tools"]}
        self.assertEqual(len(tool_names), 20)
        self.assertEqual(len(list_mcp_tools("core")), 10)
        self.assertEqual(len(list_mcp_tools("studio")), 16)
        self.assertIn("writehub_brief", tool_names)
        self.assertIn("writehub_polish", tool_names)
        self.assertIn("writehub_voice_dna", tool_names)
        self.assertIn("writehub_collab_handoff", tool_names)

        res_list = handle_jsonrpc_request({"jsonrpc": "2.0", "id": 3, "method": "resources/list", "params": {}})
        uris = {r["uri"] for r in res_list["result"]["resources"]}
        self.assertIn("ui://write-hub/studio.html", uris)

        res_read = handle_jsonrpc_request(
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "resources/read",
                "params": {"uri": "ui://write-hub/studio.html"},
            }
        )
        contents = res_read["result"]["contents"]
        self.assertEqual(contents[0]["mimeType"], "text/html;profile=mcp-app")
        self.assertIn("WriteHub", contents[0]["text"])

        toon_call = handle_jsonrpc_request(
            {
                "jsonrpc": "2.0",
                "id": 5,
                "method": "tools/call",
                "params": {
                    "name": "writehub_brief",
                    "arguments": {
                        "prompt": "Write an everyday email confirming Friday sync",
                        "evidence_text": "Friday 14:30 port 5292",
                        "_format": "toon",
                    },
                },
            }
        )
        self.assertIn("domain_id: everyday_writing", toon_call["result"]["content"][0]["text"])

    def test_03_http_studio_etag_gzip_a2a_brief_voice_and_handoff(self) -> None:
        srv = create_http_server(host="127.0.0.1", port=0, with_store=False)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            req_html = urllib.request.Request(
                f"http://127.0.0.1:{port}/",
                headers={"Accept-Encoding": "gzip"},
            )
            with urllib.request.urlopen(req_html, timeout=3.0) as resp:
                self.assertEqual(resp.status, 200)
                etag = resp.headers.get("ETag")
                self.assertTrue(etag)
                raw = resp.read()
                if resp.headers.get("Content-Encoding") == "gzip":
                    raw = gzip.decompress(raw)
                self.assertIn("WriteHub", raw.decode("utf-8"))

            with urllib.request.urlopen(f"http://127.0.0.1:{port}/.well-known/agent-card.json", timeout=3.0) as resp:
                card = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(card["protocol"], "a2a/1.0")
                self.assertEqual(card["capabilities"]["domains"], 12)

            brief_req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/brief",
                data=json.dumps({"prompt": "Write an everyday email", "evidence_text": "14:30 Friday"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(brief_req, timeout=3.0) as resp:
                brief = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(brief["domain_id"], "everyday_writing")

            voice_req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/voice-dna",
                data=json.dumps({"text": "我们只做真测试。今天先跑通五十二项本地用例，再看结果。", "domain_id": "wechat_article"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(voice_req, timeout=3.0) as resp:
                vd = json.loads(resp.read().decode("utf-8"))
                self.assertIn("profile_name", vd)
                self.assertIn("sentence_cv", vd)

            ho_req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/collab/handoff",
                data=json.dumps({"text": "周五 14:30 按清单联调 5292 端口。", "domain_id": "everyday_writing"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(ho_req, timeout=3.0) as resp:
                ho = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(ho["handoff_contract"]["payload_sha256"])
        finally:
            srv.shutdown()
            srv.server_close()
            t.join(timeout=2.0)

    def test_04_cli_brief_prompt_and_voice_dna(self) -> None:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(
                cli_main(["brief", "--prompt", "写一封日常回复邮件", "--json"]),
                0,
            )
            self.assertEqual(
                cli_main(["voice-dna", "--text", "先把数字对清，再发结论。不讲空话。", "--domain", "everyday_writing", "--json"]),
                0,
            )
        out_txt = buf.getvalue()
        self.assertIn("everyday_writing", out_txt)

    def test_05_sync_clients_dry_run_and_temp_home(self) -> None:
        import tempfile
        from scripts.sync_clients import apply_sync

        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            fake_user = td / "user_home"
            (fake_user / ".gemini" / "config").mkdir(parents=True)
            (fake_user / ".gemini" / "config" / "config.json").write_text('{"plugins": {}}\n', encoding="utf-8")
            (fake_user / ".codex").mkdir(parents=True)
            (fake_user / ".codex" / "config.toml").write_text("[windows]\nsandbox = 'elevated'\n", encoding="utf-8")
            ws = td / "ws"
            ws.mkdir()
            (ws / "AGENTS.md").write_text("# Workspace\n", encoding="utf-8")

            dry = apply_sync(
                target="all",
                confirm=False,
                python_exe="python",
                repo_dir=".",
                home_dir=str(td / "wh_home"),
                user_home=fake_user,
                workspace_dir=ws,
            )
            self.assertTrue(dry["dry_run"])

            live = apply_sync(
                target="all",
                confirm=True,
                python_exe="python",
                repo_dir=str(_REPO_ROOT),
                home_dir=str(td / "wh_home"),
                user_home=fake_user,
                workspace_dir=ws,
            )
            self.assertFalse(live["dry_run"])
            self.assertIn("write-hub", (fake_user / ".gemini" / "config" / "mcp_config.json").read_text(encoding="utf-8"))
            self.assertIn("[mcp_servers.write-hub]", (fake_user / ".codex" / "config.toml").read_text(encoding="utf-8"))
            self.assertIn("BEGIN write-hub-default", (ws / "AGENTS.md").read_text(encoding="utf-8"))


    def test_06_mcp_jsonrpc_batch_and_invalid_requests(self) -> None:
        empty_batch = handle_jsonrpc_request([])
        self.assertEqual(empty_batch["error"]["code"], -32600)

        non_obj = handle_jsonrpc_request("bad")
        self.assertEqual(non_obj["error"]["code"], -32600)

        only_notif = handle_jsonrpc_request(
            [{"jsonrpc": "2.0", "method": "notifications/initialized"}]
        )
        self.assertIsNone(only_notif)

        mixed_batch = handle_jsonrpc_request(
            [
                {"jsonrpc": "2.0", "method": "notifications/initialized"},
                {"jsonrpc": "2.0", "id": 11, "method": "ping"},
            ]
        )
        self.assertIsInstance(mixed_batch, list)
        self.assertEqual(len(mixed_batch), 1)
        self.assertEqual(mixed_batch[0]["id"], 11)
        self.assertEqual(mixed_batch[0]["result"], {})

    def test_07_mcp_scalar_sequences_canon_and_sanitize_confinement(self) -> None:
        derive_resp = handle_jsonrpc_request(
            {
                "jsonrpc": "2.0",
                "id": 21,
                "method": "tools/call",
                "params": {
                    "name": "writehub_derive",
                    "arguments": {
                        "master_text": "# 标题\n\n测试正文包含 1 个事实。",
                        "targets": "wechat",
                    },
                },
            }
        )
        arts = derive_resp["result"]["structuredContent"]["artifacts"]
        self.assertEqual([a["target"] for a in arts], ["wechat"])

        lint_resp = handle_jsonrpc_request(
            {
                "jsonrpc": "2.0",
                "id": 22,
                "method": "tools/call",
                "params": {
                    "name": "writehub_lint",
                    "arguments": {
                        "text": "本地 69 项单测全部通过。",
                        "domain_id": "tech_security_report",
                        "extra_packs": "ad_law_cn",
                    },
                },
            }
        )
        self.assertTrue(lint_resp["result"]["structuredContent"]["passed"])

        bad_canon = handle_jsonrpc_request(
            {
                "jsonrpc": "2.0",
                "id": 23,
                "method": "tools/call",
                "params": {
                    "name": "writehub_canon_check",
                    "arguments": {"canon_ir": {}, "unit_texts": {"1": "test"}},
                },
            }
        )
        self.assertEqual(bad_canon["error"]["code"], -32602)

        outside_sanitize = handle_jsonrpc_request(
            {
                "jsonrpc": "2.0",
                "id": 24,
                "method": "tools/call",
                "params": {
                    "name": "writehub_sanitize",
                    "arguments": {"path": str(_REPO_ROOT.resolve().parent)},
                },
            }
        )
        self.assertEqual(outside_sanitize["error"]["code"], -32602)

    def test_08_http_security_413_403_head_and_mcp_batch(self) -> None:
        import urllib.error

        srv = create_http_server(host="127.0.0.1", port=0, with_store=False)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            head_req = urllib.request.Request(f"http://127.0.0.1:{port}/styles.css", method="HEAD")
            with urllib.request.urlopen(head_req, timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                self.assertEqual(resp.read(), b"")
                self.assertIn("Accept-Encoding", resp.headers.get("Vary", ""))

            bad_origin = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/route",
                data=b'{"prompt":"test"}',
                headers={"Content-Type": "application/json", "Origin": "https://evil.example"},
                method="POST",
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx_403:
                urllib.request.urlopen(bad_origin, timeout=5)
            self.assertEqual(ctx_403.exception.code, 403)
            ctx_403.exception.close()

            import http.client

            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            try:
                conn.putrequest("POST", "/api/route")
                conn.putheader("Content-Type", "application/json")
                conn.putheader("Content-Length", "2500000")
                conn.endheaders()
                resp_413 = conn.getresponse()
                self.assertEqual(resp_413.status, 413)
                resp_413.read()
            finally:
                conn.close()

            batch_req = urllib.request.Request(
                f"http://127.0.0.1:{port}/mcp",
                data=json.dumps([{"jsonrpc": "2.0", "id": 9, "method": "ping"}]).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(batch_req, timeout=5) as resp:
                batch_data = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(batch_data, [{"jsonrpc": "2.0", "id": 9, "result": {}}])

            bad_canon_req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/canon",
                data=json.dumps({"canon_ir": {}, "unit_texts": {"1": "hello"}}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx_400:
                urllib.request.urlopen(bad_canon_req, timeout=5)
            self.assertEqual(ctx_400.exception.code, 400)
            ctx_400.exception.close()
        finally:
            srv.shutdown()
            srv.server_close()

    def test_09_cli_sanitize_strict_flag(self) -> None:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = cli_main(["sanitize", str(_REPO_ROOT), "--strict", "--json"])
        self.assertEqual(rc, 0)
        data = json.loads(buf.getvalue())
        self.assertTrue(data["passed"])
        self.assertEqual(data["findings_count"], 0)

    def test_10_sync_clients_codex_toml_apostrophe_valid(self) -> None:
        from scripts.sync_clients import build_mcp_entry, upsert_codex_toml_mcp

        cmd_path = r"C:\O'Reilly Tools\python.exe"
        repo_path = r"D:\O'Brien\write-hub"
        home_path = r"D:\O'Brien\.writehub"
        entry = build_mcp_entry(cmd_path, repo_path, home_path)
        toml_text = upsert_codex_toml_mcp('[windows]\nsandbox = "read-only"\n', entry)
        self.assertIn("[mcp_servers.write-hub]", toml_text)
        try:
            import tomllib  # type: ignore[import-not-found]
        except ModuleNotFoundError:
            tomllib = None
        if tomllib is not None:
            parsed = tomllib.loads(toml_text)
            self.assertEqual(parsed["mcp_servers"]["write-hub"]["command"], cmd_path)
            self.assertEqual(parsed["mcp_servers"]["write-hub"]["env"]["WRITEHUB_HOME"], home_path)

    def test_11_sync_clients_posix_paths_backup_collision_and_wsl_warning(self) -> None:
        import os
        import tempfile
        from scripts.sync_clients import _backup_file, apply_sync, build_rule_block, upsert_marked_block

        block = build_rule_block("/opt/write-hub", "/home/example/.writehub")
        self.assertIn("CLI `wh`", block)
        self.assertIn("/home/example/.writehub/local", block)
        self.assertNotIn("\\local", block)

        win_block = build_rule_block(r"D:\workspace\write-hub", r"D:\Tools\WriteHub")
        first = upsert_marked_block("# Intro\n", win_block)
        second = upsert_marked_block(first, win_block)
        self.assertEqual(first, second)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "settings.json"
            src.write_text('{"ok": true}\n', encoding="utf-8")
            bak_dir = root / "backups"
            _backup_file(src, bak_dir)
            _backup_file(src, bak_dir)
            backups = list(bak_dir.glob("settings.json.bak.*"))
            self.assertEqual(len(backups), 2)

            if os.name != "nt":
                res = apply_sync(
                    target="wsl",
                    confirm=True,
                    python_exe="python3",
                    repo_dir="/opt/write-hub",
                    home_dir=str(root / "wh"),
                    wsl_distro="NonExistentDistro",
                    wsl_user="example",
                )
                self.assertTrue(res["warnings"])

    def test_12_sanitize_audit_bounded_and_new_extensions(self) -> None:
        import tempfile
        from writehub.sanitize_audit import audit_repo_sanitization

        with tempfile.TemporaryDirectory() as tmp:
            troot = Path(tmp)
            (troot / "a.ts").write_text("const p = 'c:\\\\Users\\\\realuser\\\\proj';\n".replace("\\\\", "\\"), encoding="utf-8")
            (troot / "b.bat").write_text("@echo off\n", encoding="utf-8")

            ext_res = audit_repo_sanitization(troot, max_files=100)
            self.assertFalse(ext_res["passed"])
            self.assertEqual(ext_res["findings"][0]["code"], "personal-user-path")

            bound_res = audit_repo_sanitization(troot, max_files=1)
            self.assertFalse(bound_res["passed"])
            self.assertTrue(any(f["code"] == "max-files-exceeded" for f in bound_res["findings"]))


if __name__ == "__main__":
    unittest.main()
