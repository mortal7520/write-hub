"""Integration tests for 32-domain routing, 16 plugins, Pre-Write Blueprints, SEP-1865 MCP UI, A2A, and Studio."""
from __future__ import annotations
import contextlib as cl, gzip, http.client as hc, io, json, os, sys, tempfile as tf, threading, unittest as U, urllib.error as ue, urllib.request as ur
from pathlib import Path
_R = Path(__file__).resolve().parent.parent
if str(_R) not in sys.path:
 sys.path.insert(0, str(_R))
from writehub.blueprints import compile_writing_brief  # noqa: F401
from writehub.cli import main as cmain
from writehub.contracts import discover_plugins as dp
from writehub.http_server import create_http_server as chs
from writehub.mcp_server import handle_jsonrpc_request as rpc, list_mcp_tools as lmt
from writehub.registry import list_domains as ld, route_task as rt
from writehub.sanitize_audit import audit_repo_sanitization as ars
from scripts.sync_clients import _backup_file, apply_sync, build_mcp_entry, build_rule_block, upsert_codex_toml_mcp, upsert_marked_block
_tc = lambda mid, n, a, **kw: rpc({"jsonrpc": "2.0", "id": mid, "method": "tools/call", "params": {"name": n, "arguments": a}}, **kw)
_post = lambda p, e, b: json.loads(ur.urlopen(ur.Request(f"http://127.0.0.1:{p}{e}", json.dumps(b).encode(), {"Content-Type": "application/json"}, method="POST"), timeout=4.0).read().decode())
class StudioMcpA2aBriefTests(U.TestCase):
 T, F, E, IN, NI = U.TestCase.assertTrue, U.TestCase.assertFalse, U.TestCase.assertEqual, U.TestCase.assertIn, U.TestCase.assertNotIn
 def test_01_domains_and_plugins(self):
  doms = ld(); self.E(len(doms), 32); self.T({"everyday_writing", "open_source_launch"}.issubset({d.domain_id for d in doms}))
  self.E(rt("帮我回复邮件确认明天安排")["domain_id"], "everyday_writing")
  self.E(rt("Draft Show HN and GitHub README launch copy")["domain_id"], "open_source_launch")
  caps = dp(); self.E(len(caps), 16); self.T(all(c.loaded for c in caps))
 def test_02_mcp_29_tools_and_ui(self):
  self.IN("resources", rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})["result"]["capabilities"])
  names = {t["name"] for t in rpc({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})["result"]["tools"]}
  self.E((len(names), len(lmt("core")), len(lmt("studio"))), (29, 12, 21))
  self.T({"writehub_brief", "writehub_polish", "writehub_voice_dna", "writehub_collab_handoff"}.issubset(names))
  self.IN("ui://write-hub/studio.html", {r["uri"] for r in rpc({"jsonrpc": "2.0", "id": 3, "method": "resources/list", "params": {}})["result"]["resources"]})
  c = rpc({"jsonrpc": "2.0", "id": 4, "method": "resources/read", "params": {"uri": "ui://write-hub/studio.html"}})["result"]["contents"]
  self.E(c[0]["mimeType"], "text/html;profile=mcp-app"); self.IN("WriteHub", c[0]["text"])
  self.IN("domain_id: everyday_writing", _tc(5, "writehub_brief", {"prompt": "Write an everyday email confirming Friday sync", "evidence_text": "Friday 14:30 port 5292", "_format": "toon"})["result"]["content"][0]["text"])
 def test_03_http_studio_a2a_security(self):
  srv = chs("127.0.0.1", 0, with_store=False); p = srv.server_address[1]; t = threading.Thread(target=srv.serve_forever, daemon=True); t.start()
  try:
   with ur.urlopen(ur.Request(f"http://127.0.0.1:{p}/", headers={"Accept-Encoding": "gzip"}), timeout=3.0) as r:
    self.E(r.status, 200); self.T(r.headers.get("ETag"))
    raw = gzip.decompress(r.read()) if r.headers.get("Content-Encoding") == "gzip" else r.read()
    self.IN("WriteHub", raw.decode("utf-8"))
   with ur.urlopen(ur.Request(f"http://127.0.0.1:{p}/styles.css", method="HEAD"), timeout=5) as r:
    self.E((r.status, r.read()), (200, b"")); self.IN("Accept-Encoding", r.headers.get("Vary", ""))
   with ur.urlopen(f"http://127.0.0.1:{p}/.well-known/agent-card.json", timeout=3.0) as r:
    card = json.loads(r.read().decode("utf-8")); self.E((card["protocol"], card["capabilities"]["domains"]), ("a2a/1.0", 32))
   self.E(_post(p, "/api/brief", {"prompt": "Write an everyday email", "evidence_text": "14:30 Friday"})["domain_id"], "everyday_writing")
   vd = _post(p, "/api/voice-dna", {"text": "只做真测试。今天先跑通五十二项用例，再看结果。", "domain_id": "wechat_article"})
   self.T("profile_name" in vd and "sentence_cv" in vd)
   self.T(_post(p, "/api/collab/handoff", {"text": "周五 14:30 联调 5292 端口。", "domain_id": "everyday_writing"})["handoff_contract"]["payload_sha256"])
   for h1, h2, code in ((("Origin", "https://evil.example"), ("Content-Length", "17"), 403), (("Content-Type", "application/json"), ("Content-Length", "2500000"), 413)):
    cn = hc.HTTPConnection("127.0.0.1", p, timeout=5)
    try: cn.putrequest("POST", "/api/route"); cn.putheader(*h1); cn.putheader(*h2); cn.endheaders(); resp = cn.getresponse(); self.E(resp.status, code); resp.read()
    finally: cn.close()
   self.E(_post(p, "/mcp", [{"jsonrpc": "2.0", "id": 9, "method": "ping"}]), [{"jsonrpc": "2.0", "id": 9, "result": {}}])
   with self.assertRaises(ue.HTTPError) as c400: _post(p, "/api/canon", {"canon_ir": {}, "unit_texts": {"1": "hello"}})
   self.E(c400.exception.code, 400); c400.exception.close()
  finally:
   srv.shutdown(); srv.server_close(); t.join(timeout=2.0)
 def test_04_cli_brief_voice_dna(self):
  buf = io.StringIO()
  with cl.redirect_stdout(buf):
   for cmd in (["brief", "--prompt", "写一封日常回复邮件", "--json"], ["voice-dna", "--text", "先把数字对清，再发结论。不讲空话。", "--domain", "everyday_writing", "--json"]):
    self.E(cmain(cmd), 0)
  self.IN("everyday_writing", buf.getvalue())
 def test_05_sync_clients_tmp(self):
  with tf.TemporaryDirectory() as tmp:
   td = Path(tmp); fu = td / "u"; (fu / ".gemini" / "config").mkdir(parents=True); (fu / ".gemini" / "config" / "config.json").write_text('{"plugins": {}}\n', "utf-8")
   (fu / ".codex").mkdir(parents=True); (fu / ".codex" / "config.toml").write_text("[windows]\nsandbox = 'elevated'\n", "utf-8")
   ws = td / "ws"; ws.mkdir(); (ws / "AGENTS.md").write_text("# Workspace\n", "utf-8")
   self.T(apply_sync(target="all", confirm=False, python_exe="python", repo_dir=".", home_dir=str(td / "wh"), user_home=fu, workspace_dir=ws)["dry_run"])
   self.F(apply_sync(target="all", confirm=True, python_exe="python", repo_dir=str(_R), home_dir=str(td / "wh"), user_home=fu, workspace_dir=ws)["dry_run"])
   self.IN("write-hub", (fu / ".gemini" / "config" / "mcp_config.json").read_text("utf-8"))
   self.IN("[mcp_servers.write-hub]", (fu / ".codex" / "config.toml").read_text("utf-8"))
   self.IN("BEGIN write-hub-default", (ws / "AGENTS.md").read_text("utf-8"))
 def test_06_mcp_batch_invalid(self):
  for bad in ([], "bad"):
   self.E(rpc(bad)["error"]["code"], -32600)
  self.assertIsNone(rpc([{"jsonrpc": "2.0", "method": "notifications/initialized"}]))
  self.E(rpc([{"jsonrpc": "2.0", "method": "notifications/initialized"}, {"jsonrpc": "2.0", "id": 11, "method": "ping"}]), [{"jsonrpc": "2.0", "id": 11, "result": {}}])
 def test_07_mcp_scalars_confinement(self):
  self.E([a["target"] for a in _tc(21, "writehub_derive", {"master_text": "# 标题\n\n正文含 1 个事实。", "targets": "wechat"})["result"]["structuredContent"]["artifacts"]], ["wechat"])
  self.T(_tc(22, "writehub_lint", {"text": "本地 69 项单测通过。", "domain_id": "tech_security_report", "extra_packs": "ad_law_cn"})["result"]["structuredContent"]["passed"])
  self.E(_tc(23, "writehub_canon_check", {"canon_ir": {}, "unit_texts": {"1": "test"}})["error"]["code"], -32602)
  self.E(_tc(24, "writehub_sanitize", {"path": str(_R.resolve().parent)})["error"]["code"], -32602)
 def test_09_cli_sanitize_strict(self):
  buf = io.StringIO()
  with cl.redirect_stdout(buf):
   self.E(cmain(["sanitize", str(_R), "--strict", "--json"]), 0)
  d = json.loads(buf.getvalue()); self.T(d["passed"]); self.E(d["findings_count"], 0)
 def test_10_sync_codex_toml_quote(self):
  cp, rp, hp = r"C:\O'Reilly Tools\python.exe", r"D:\O'Brien\write-hub", r"D:\O'Brien\.writehub"
  txt = upsert_codex_toml_mcp('[windows]\nsandbox = "read-only"\n', build_mcp_entry(cp, rp, hp)); self.IN("[mcp_servers.write-hub]", txt)
  try:
   import tomllib
  except ModuleNotFoundError:
   tomllib = None
  if tomllib is not None:
   pm = tomllib.loads(txt)["mcp_servers"]["write-hub"]; self.E((pm["command"], pm["env"]["WRITEHUB_HOME"]), (cp, hp))
 def test_11_sync_posix_backups(self):
  blk = build_rule_block("/opt/write-hub", "/home/example/.writehub")
  self.IN("CLI `wh`", blk); self.IN("/home/example/.writehub/local", blk); self.NI("\\local", blk)
  wb = build_rule_block(r"D:\workspace\write-hub", r"D:\Tools\WriteHub")
  first = upsert_marked_block("# Intro\n", wb); self.E(first, upsert_marked_block(first, wb))
  with tf.TemporaryDirectory() as tmp:
   root = Path(tmp); src = root / "settings.json"; src.write_text('{"ok": true}\n', "utf-8"); bd = root / "backups"
   _backup_file(src, bd); _backup_file(src, bd); self.E(len(list(bd.glob("settings.json.bak.*"))), 2)
   if os.name != "nt":
    self.T(apply_sync(target="wsl", confirm=True, python_exe="python3", repo_dir="/opt/write-hub", home_dir=str(root / "wh"), wsl_distro="NonExistentDistro", wsl_user="example")["warnings"])
 def test_12_sanitize_extensions(self):
  with tf.TemporaryDirectory() as tmp:
   tr = Path(tmp); (tr / "a.ts").write_text("const p = 'c:\\\\Users\\\\realuser\\\\proj';\n".replace("\\\\", "\\"), "utf-8"); (tr / "b.bat").write_text("@echo off\n", "utf-8")
   ext = ars(tr, max_files=100); self.F(ext["passed"]); self.E(ext["findings"][0]["code"], "personal-user-path")
   bnd = ars(tr, max_files=1); self.F(bnd["passed"]); self.T(any(f["code"] == "max-files-exceeded" for f in bnd["findings"]))
if __name__ == "__main__":
 U.main()
