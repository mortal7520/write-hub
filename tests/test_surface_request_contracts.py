"""Cross-surface contracts for MCP, HTTP and CLI module dispatch."""

import contextlib
import http.client
import io
import codecs
import os
import json
import subprocess
import sys
import tempfile
import textwrap
import threading
import unittest

from pathlib import Path
from unittest.mock import patch

from writehub.cli import main
from writehub.kernel._file_io import replace_text
from writehub.http_server import create_http_server
from writehub.mcp_server import dispatch_tool, handle_jsonrpc_request, list_mcp_tools


class RequestContractTests(unittest.TestCase):
    def test_in_place_polish_retains_bytes_on_noop_and_mode_on_change(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory).resolve() / "draft.md"
            original = codecs.BOM_UTF8 + b"Draft.\r\n"
            path.write_bytes(original)
            path.chmod(0o600)
            original_stat = path.stat()
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(["polish", str(path), "--in-place", "--json"]), 0)
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(path.stat().st_mtime_ns, original_stat.st_mtime_ns)
            self.assertTrue(replace_text(path, original, "Updated.\r\n"))
            self.assertEqual(path.read_bytes(), codecs.BOM_UTF8 + b"Updated.\r\n")
            self.assertEqual(path.stat().st_mode, original_stat.st_mode)

    @unittest.skipIf(os.name == "nt", "POSIX umask")
    def test_new_file_mode_matches_regular_creation_under_umask(self):
        script = textwrap.dedent("""
            import os, stat, sys
            from pathlib import Path
            from tempfile import TemporaryDirectory
            from writehub.kernel._file_io import replace_text

            os.umask(int(sys.argv[1], 8))
            with TemporaryDirectory() as directory:
                reference = Path(directory, "regular")
                reference.write_text("example")
                actual = Path(directory, "published")
                replace_text(actual, None, "example")
                assert stat.S_IMODE(actual.stat().st_mode) == stat.S_IMODE(reference.stat().st_mode)
        """)
        for mask in ("022", "027", "077"):
            with self.subTest(mask=mask):
                subprocess.run([sys.executable, "-c", script, mask], check=True)

    @unittest.skipUnless(os.name == "nt", "NTFS alternate data streams")
    def test_windows_preserves_alternate_streams(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory).resolve() / "draft.md"
            path.write_bytes(b"First")
            metadata = Path(str(path) + ":document-id")
            metadata.write_bytes(b"same-id")
            self.assertTrue(replace_text(path, b"First", "Second"))
            self.assertEqual(metadata.read_bytes(), b"same-id")

    def test_stale_or_failed_commit_keeps_original_and_removes_temporary(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory).resolve() / "draft.md"
            self.assertTrue(replace_text(path, None, "Latest"))
            with self.assertRaises(OSError):
                replace_text(path, b"Stale", "My change")
            with self.assertRaises(FileExistsError):
                replace_text(path, None, "Already created")
            with patch("writehub.kernel._file_io._replace_existing", side_effect=PermissionError("busy")):
                with self.assertRaises(PermissionError):
                    replace_text(path, b"Latest", "My change")
            self.assertEqual(path.read_bytes(), b"Latest")
            self.assertEqual(list(path.parent.iterdir()), [path])

    def test_rpc_envelopes_notifications_and_falsey_arguments(self):
        def rpc(method, params, **fields):
            return handle_jsonrpc_request({"jsonrpc": "2.0", "method": method, "params": params, **fields})

        self.assertEqual(handle_jsonrpc_request({"method": "ping", "id": 0})["error"]["code"], -32600)
        self.assertEqual(rpc("ping", {}, id=0)["result"], {})
        self.assertIsNone(rpc("ping", {}))
        self.assertIsNone(rpc("unknown", {}))
        self.assertEqual(rpc("ping", {}, id=[])["error"]["code"], -32600)
        for value in ([], False, "", None):
            with self.subTest(value=value):
                self.assertEqual(rpc("ping", value, id=0)["error"]["code"], -32602)
                params = {"name": "writehub_route", "arguments": value}
                self.assertEqual(rpc("tools/call", params, id=0)["error"]["code"], -32602)

    def test_profile_schemas_are_isolated_and_invalid_documents_are_rejected(self):
        result = list_mcp_tools("core")
        result[0]["inputSchema"]["properties"].clear()
        self.assertIn("_format", list_mcp_tools("core")[0]["inputSchema"]["properties"])
        for documents in ("draft", {}, [None, {"text": "hello"}]):
            with self.assertRaisesRegex(ValueError, "documents"):
                dispatch_tool("writehub_batch", {"documents": documents}, allow_default_store=False)

    def test_http_and_cli_match_mcp_module_list(self):
        args = {"action": "list", "slot": "renderer"}
        expected = json.loads(json.dumps(dispatch_tool("writehub_modules", args)))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(main(["module", "list", "--slot", "renderer", "--json"]), 0)
        self.assertEqual(json.loads(buf.getvalue()), expected)
        with self.server() as conn:
            conn.request("POST", "/api/modules", body=json.dumps(args))
            response = conn.getresponse()
            self.assertEqual(response.status, 200)
            self.assertEqual(json.loads(response.read()), expected)

    @contextlib.contextmanager
    def server(self):
        with create_http_server("127.0.0.1", 0, with_store=False) as server:
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            conn = http.client.HTTPConnection(*server.server_address, timeout=3)
            try:
                yield conn
            finally:
                conn.close()
                server.shutdown()
                worker.join()

    def test_local_authority_uses_listener_port_and_accepts_bare_origin_slash(self):
        with self.server() as conn:
            origin = f"http://localhost:{conn.port}"
            other_port = 1 if conn.port != 1 else 2
            for key, value, expected in (
                ("Origin", origin, 200),
                ("Origin", origin + "/", 200),
                ("Origin", origin + "/draft", 403),
                ("Origin", f"http://user@localhost:{conn.port}", 403),
                ("Origin", f"http://localhost:{other_port}", 403),
                ("Host", f"localhost:{other_port}", 403),
            ):
                with self.subTest(key=key, value=value):
                    conn.request("GET", "/api/domains", headers={key: value})
                    response = conn.getresponse()
                    self.assertEqual(response.status, expected)
                    response.read()

    def test_http_span_offsets_and_input_errors(self):
        with self.server() as conn:
            text = "\U0001f34e apple"
            edit = {"start": 2, "end": 7, "expected_old": "apple", "replacement": "pear"}
            conn.request("POST", "/api/span-apply", json.dumps({"source_text": text, "edits": [edit]}))
            response = conn.getresponse()
            self.assertEqual(response.status, 200)
            self.assertEqual(json.loads(response.read())["text"], "\U0001f34e pear")
            for body in (b'{"text":"\xff"}', b'{"edits":[null]}', b'{"protected_spans":false}'):
                conn.request("POST", "/api/span-apply", body)
                response = conn.getresponse()
                self.assertEqual(response.status, 400)
                self.assertIn("error", json.loads(response.read()))
            conn.request("GET", "/api/domains", headers={"Origin": "http://["})
            response = conn.getresponse()
            self.assertEqual(response.status, 403)
            response.read()


if __name__ == "__main__":
    unittest.main()
