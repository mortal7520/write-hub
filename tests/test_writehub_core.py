from __future__ import annotations
import contextlib as cl, io, json, sys, tempfile as tf, threading, types, unittest as U, urllib.request as ur
from pathlib import Path
_R = Path(__file__).resolve().parent.parent
if str(_R) not in sys.path:
 sys.path.insert(0, str(_R))
from writehub.auditor import run_unified_audit as rua
from writehub.canon_engine import CanonStateEngine as CSE, audit_name_hygiene as anh, validate_canon_consistency as vcc
from writehub.cli import main as cmain
from writehub.collab_bridge import build_handoff_contract as bhc, format_cross_family_blind_review_prompt as fbr, probe_collabhub as pc
from writehub.contracts import load_local_overlay as llo, repo_root as rr
from writehub.deriver import derive_multi_views as dmv
from writehub.evidence_lock import extract_evidence_ledger as eel, format_data_gaps_markdown as fdg, verify_against_evidence as vae
from writehub.http_server import create_http_server as chs
from writehub.mcp_server import handle_jsonrpc_request as rpc
from writehub.registry import check_firewalls_and_blacklist as cfb, list_domains as ld, route_task as rt
from writehub.rule_engine import lint_text as lt, mask_protected_spans as mps
from writehub.sanitize_audit import audit_repo_sanitization as ars
from writehub.store import WriteHubStore as WHS
_post = lambda p, e, b: json.loads(ur.urlopen(ur.Request(f"http://127.0.0.1:{p}{e}", json.dumps(b).encode(), {"Content-Type": "application/json"}, method="POST"), timeout=3.0).read().decode())
_fr = lambda r: {f.rule_id for f in r.findings}
class WriteHubCoreTests(U.TestCase):
 T, F, E, GE, IN, NI = U.TestCase.assertTrue, U.TestCase.assertFalse, U.TestCase.assertEqual, U.TestCase.assertGreaterEqual, U.TestCase.assertIn, U.TestCase.assertNotIn
 def test_01_domains_routing(self):
  doms = ld(); self.GE(len(doms), 10); ids = {d.domain_id for d in doms}
  self.T({"novel_male", "novel_female", "drama_vertical", "wechat_article", "xhs_cards", "short_video_script", "ecommerce_listing", "overseas_en_copy", "tech_security_report", "general_prose_biz"}.issubset(ids))
  for q, e in (("闲鱼商品文案带清单一览", "ecommerce_listing"), ("IDOR bug bounty HTTP 200 proof", "tech_security_report"), ("SaaS pricing landing page copy", "overseas_en_copy"), ("抖音3秒钩子口播", "short_video_script"), ("常规工作说明", "general_prose_biz")): self.E(rt(q)["domain_id"], e)
 def test_02_firewalls_blacklist(self):
  fw = cfb("沈砚看见 LOCK-CHR。", "novel_male"); self.F(fw["passed"]); self.E(fw["findings"][0]["code"], "cross-domain-bleed")
  self.F(cfb("清单，内部复核：免责声明。", "ecommerce_listing")["passed"])
  fb = cfb("上架 retired-guide-kit 教程", "ecommerce_listing", overlay={"blacklist_rules": [{"id": "retired-kit", "reason": "Vetoed", "patterns": ["retired-guide-kit"]}], "domain_overrides": {}})
  self.F(fb["passed"]); self.E(fb["findings"][0]["code"], "stop-loss-blacklist:retired-kit")
 def test_03_mask_preserves_lines(self):
  s = "---\ntitle: demo\n---\n\nLine 5.\n```python\n# 在当今数字化时代\nx = 1\n```\nLine 10 在当今数字化时代 here.\n"
  self.E(s.count("\n"), mps(s).count("\n"))
  rep = lt(s, "wechat_article"); hits = [f for f in rep.findings if f.rule_id == "zh-grandiose-opener"]
  self.F(rep.passed); self.E((len(hits), hits[0].line), (1, 10))
 def test_04_secret_and_middot(self):
  rs = lt("Config token=" + "sk-" + "AbCdEf1234567890123456", "tech_security_report")
  self.F(rs.passed); self.T(any(f.rule_id.startswith("credential-leak:") for f in rs.findings))
  rd = lt("艾伦\u00b7图灵记录", "novel_male"); self.F(rd.passed); self.IN("forbidden-middle-dot", _fr(rd))
 def test_05_register_protection(self):
  rep = lt("# BOLA\nSend `GET /api/v1/orders/42` HTTP 200. Any user can utilize this endpoint.", "tech_security_report")
  self.T(rep.passed); self.NI("en-formal-jargon-swap", _fr(rep))
 def test_06_male_novel(self):
  dial_ok = lt("“外头风这么大，这会儿咋办？甭管他！”陈野把刀拍在桌上。", "novel_male")
  self.T(dial_ok.passed)
  self.NI("male-rural-dialect-cliche", _fr(dial_ok))
  rep = lt("外头风大，里头冷清，这会儿那会儿甭管啥时候都寻思不透。宁舟目光瞬间一凝，神色彻底沉冷，瞳孔微缩。\n随即门开，紧跟着桌角陡然晃三下，悄然停稳，宛如石雕，登时旋即蓦然无声。", "novel_male")
  self.T({"male-rural-dialect-cliche", "male-stock-facial-tell", "male-translationese-connector-overload"}.issubset(_fr(rep)))
 def test_07_en_humanizer(self):
  self.F(lt("Delve into this game-changing integration for a seamless integration across your landscape.", "overseas_en_copy").passed)
  self.T(lt("WriteHub audits markdown and JSON locally in 40ms using Python stdlib rules.", "overseas_en_copy").passed)
 def test_08_evidence_lock(self):
  lg = eel("Verified: 1.2s for 32 modules at 19.9 元.", source_label="bench"); self.GE(len(lg.facts), 3)
  inf = vae("Finish instantly for 32 modules.", lg); self.F(inf["passed"]); self.IN("claim-inflation", {f["code"] for f in inf["findings"]})
  hal = vae("Over 99.8% of 5000 teams save 19.9 元.", lg); self.F(hal["passed"]); self.IN("ungrounded-numeric-claim", {f["code"] for f in hal["findings"]})
  self.IN("[NEED:", fdg(hal, title="Landing"))
 def test_09_example_bundle(self):
  self.T(rua((_R / "examples" / "sample_brief.md").read_text("utf-8"), "ecommerce_listing", evidence_text=(_R / "examples" / "sample_evidence.txt").read_text("utf-8")).passed)
 def test_10_canon_engine(self):
  eng = CSE([{"unit": 1, "story_day": 1, "strands": ["quest", "fire"], "locations": {"protagonist": "station"}, "inventory_deltas": [{"prop_id": "prybar", "action": "acquire", "owner": "protagonist", "material": "steel"}], "svo_nodes": {"CBN": "a", "CPN": "b", "CEN": "c"}}, {"unit": 2, "story_day": 1, "strands": ["quest"], "inventory_deltas": [{"prop_id": "mystery_flask", "action": "use"}], "svo_nodes": {"CBN": "d", "CPN": "e", "CEN": "f"}}])
  self.IN("prybar", eng.state_at(1)["inventory"]); db = eng.collect_propagation_debts(); self.E((len(db), db[0]["debt_type"]), (1, "ungrounded-prop-use"))
  self.T(eng.audit_strand_weave()["passed"] and eng.audit_svo_nodes()["passed"])
  nh = anh(["宁舟"], "门外小周喊了一声。"); self.F(nh["passed"]); self.E(nh["issues"][0]["code"], "homophone-name-collision")
  self.F(vcc({"characters": {"c1": {"name": "宁舟"}}, "knowledge_ledger": [{"fact_id": "F1", "reveal_floor_unit": 3, "forbidden_premature_leak_patterns": ["secret_lake"]}]}, {1: "第1章提到 secret_lake。"})["passed"])
 def test_11_multi_view_deriver(self):
  br, lg = (_R / "examples" / "sample_brief.md").read_text("utf-8"), eel((_R / "examples" / "sample_evidence.txt").read_text("utf-8"), source_label="sample")
  with tf.TemporaryDirectory() as tmp:
   od = Path(tmp) / "d"; arts = dmv(br, ["wechat", "xhs", "short_video", "ecommerce", "overseas_en", "tech_security", "general_prose"], ledger=lg, out_dir=od)
   self.E(len(arts), 7); self.T(all((od / a.filename).is_file() for a in arts))
   wh = (od / "wechat_article.html").read_text("utf-8"); self.NI("<ul>", wh); self.IN("<section", wh)
   xo = json.loads((od / "xhs_cards.json").read_text("utf-8")); self.E(xo["aspect_ratio"], "3:4"); self.assertLessEqual(len(xo["cover_title"]), 12)
 def test_12_store_wal(self):
  with tf.TemporaryDirectory() as tmp:
   st = WHS(Path(tmp) / "t.sqlite"); rid = st.record_audit_run(domain_id="wechat_article", passed=True, blocking_count=0, payload={"ok": True})
   st.save_evidence_ledger("src", {"facts": []}, 0); st.save_learned_rule("r1", "novel_male", "Cut", {"weight": 1.0}); st.record_handoff_receipt(target="collabhub", payload_sha256="abc123", status="queued", payload={})
   self.T(rid.startswith("run_")); self.E((st.stats()["audit_runs"], len(st.recent_runs())), (1, 1))
 def test_13_collab_bridge(self):
  self.F(pc("http://127.0.0.1:59999", timeout=0.2)["available"])
  hc = bhc({"passed": True, "domain_id": "ecommerce_listing"}, modified_files=["listing.md"])
  self.E((hc["test_exit_code"], len(hc["payload_sha256"])), (0, 64))
  self.IN("Cross-Family Cold Review", fbr("Draft", "wechat_article"))
 def test_14_peer_plugin_merge(self):
  mn = "writehub.compliance_guard"; fake = types.ModuleType(mn)
  fake.run_plugin_audit = lambda tx, d, c=None: {"plugin": "mock", "passed": "forbidden_ad_word" not in tx, "findings": ([{"rule_id": "ad-law-01", "severity": "blocking", "line": 1, "message": "Mock ad violation"}] if "forbidden_ad_word" in tx else []), "metrics": {"checked": 1}}
  prev = sys.modules.get(mn); sys.modules[mn] = fake
  try:
   rep = rua("包含 forbidden_ad_word 的正文。", "ecommerce_listing"); self.F(rep.passed); self.T(any("Mock ad violation" in r for r in rep.blocking_reasons))
  finally:
   sys.modules.pop(mn, None) if prev is None else sys.modules.__setitem__(mn, prev)
 def test_15_mcp_protocol(self):
  self.E(rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})["result"]["serverInfo"]["name"], "write-hub")
  self.assertIsNone(rpc({"jsonrpc": "2.0", "method": "notifications/initialized"}))
  names = {t["name"] for t in rpc({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})["result"]["tools"]}
  self.T({"writehub_doctor", "writehub_route", "writehub_lint", "writehub_fact_lock", "writehub_derive", "writehub_audit", "writehub_canon_check", "writehub_sanitize", "writehub_collab_status"}.issubset(names))
  _c = lambda i, n, a: rpc({"jsonrpc": "2.0", "id": i, "method": "tools/call", "params": {"name": n, "arguments": a}})
  self.E(_c(3, "writehub_route", {"prompt": "写篇小红书图文卡片"})["result"]["structuredContent"]["domain_id"], "xhs_cards")
 def test_16_http_server(self):
  srv = chs("127.0.0.1", 0, with_store=False); p = srv.server_address[1]
  t = threading.Thread(target=srv.serve_forever, daemon=True); t.start()
  try:
   for ep, chk in (("/health", lambda s: self.E(json.loads(s)["service"], "writehub")), ("/", lambda s: self.IN("WriteHub", s))):
    with ur.urlopen(f"http://127.0.0.1:{p}{ep}", timeout=3.0) as r:
     self.E(r.status, 200); chk(r.read().decode("utf-8"))
   self.T(_post(p, "/api/audit", {"domain_id": "general_prose_biz", "text": "Plain status update."})["passed"])
   self.E(_post(p, "/mcp", {"jsonrpc": "2.0", "id": 9, "method": "ping"})["id"], 9)
  finally:
   srv.shutdown(); srv.server_close(); t.join(timeout=2.0)
 def test_17_sanitize_audit(self):
  cr = ars(rr()); self.T(cr["passed"], cr["findings"]); self.E(cr["findings_count"], 0)
  with tf.TemporaryDirectory() as tmp:
   td = Path(tmp); fp, fk, fc = "C:\\Users\\privateowner\\secret.txt", "sk-" + "Z9y8X7w6V5u4T3s2R1q0", "AG" + "PL"
   (td / "leak.py").write_text(f'PATH = r"{fp}"\nKEY = "{fk}"\nDOT = "\u00b7"\n# {fc} licensed\n', "utf-8")
   d = ars(td, extra_denylist=["private_brand_x"]); self.F(d["passed"])
   self.T({"personal-user-path", "api-key-token", "forbidden-middle-dot", "copyleft-license-marker"}.issubset({f["code"] for f in d["findings"]}))
 def test_18_overlay_cli(self):
  with tf.TemporaryDirectory() as tmp:
   td = Path(tmp); op = td / "overlay.json"; op.write_text(json.dumps({"blacklist_rules": [{"id": "b1", "reason": "t", "patterns": ["banned_x"]}]}), "utf-8")
   self.E(len(llo(op)["blacklist_rules"]), 1); ws = td / "ws"
   with cl.redirect_stdout(io.StringIO()):
    for cmd in (["init", str(ws), "--domain", "wechat_article", "--title", "Smoke"], ["brief", "--project", str(ws)], ["doctor", "--json"], ["tui", "--demo"]):
     self.E(cmain(cmd), 0)
 def test_19_xhs_ecom_rules(self):
  rx = lt("想要直接加我微信号领取材料", "xhs_cards"); self.F(rx.passed); self.IN("xhs-offplatform-throttle-bait", _fr(rx))
  self.IN("ecom-missing-delivery-boundary", _fr(lt("整理了一套工具，拍下直接发网盘给你。", "ecommerce_listing")))
 def test_20_residual_artifact(self):
  ra = lt("正文内容在这里 oaicite[1] 需要清理。", "general_prose_biz"); self.F(ra.passed); self.IN("residual-ai-artifact", _fr(ra))
  rf = lt("综上所述，本年度合规审计通过 12 项核验。", "general_prose_biz"); self.T(rf.passed); self.NI("zh-signpost-scaffold", _fr(rf))
 def test_21_short_video_timing(self):
  arts = dmv("# 本地脚本实测\n\n别再盲目改参数。我们连续跑了 32 次真实对比，每次耗时稳定在 0.8s。", ["short_video"])
  self.E(len(arts), 1); self.IN("[画面提示:", arts[0].content); self.IN("口播原词:", arts[0].content); self.assertGreater(arts[0].metadata["estimated_duration_sec"], 0.0)
 def test_22_mcp_errors(self):
  _c = lambda i, n, a: rpc({"jsonrpc": "2.0", "id": i, "method": "tools/call", "params": {"name": n, "arguments": a}})
  self.E(rpc({"jsonrpc": "2.0", "id": 7, "method": "unknown/method", "params": {}})["error"]["code"], -32601)
  self.IN("error", _c(8, "no_such_tool", {}))
  self.T(_c(9, "writehub_audit", {"domain_id": "overseas_en_copy", "evidence_text": "Benchmark ran 32 unit tests in 0.8s.", "text": "Our tool executes 32 unit tests in 0.8s locally."})["result"]["structuredContent"]["passed"])
 def test_23_cli_e2e(self):
  with tf.TemporaryDirectory() as tmp:
   td = Path(tmp); ev = td / "ev.txt"; ev.write_text("5 scripts, 32 tests in 0.8s, price 19.9 元", "utf-8")
   dr = td / "draft.md"; dr.write_text("# 工具包\n\n内含 5 个脚本，32 项测试 0.8s 跑完，定价 19.9 元，请核对清单。", "utf-8"); gp, od = td / "_data-gaps.md", td / "out"
   with cl.redirect_stdout(io.StringIO()):
    for cmd in (["fact-lock", "--evidence", str(ev), "--draft", str(dr), "--gaps-out", str(gp), "--json"], ["derive", str(dr), "--targets", "wechat,xhs,ecommerce", "--evidence", str(ev), "--out", str(od), "--json"], ["audit", str(dr), "--domain", "ecommerce_listing", "--evidence", str(ev), "--fail-on-block", "--json"]):
     self.E(cmain(cmd), 0)
   for fp in (gp, od / "wechat_article.html", od / "xhs_cards.json", od / "ecommerce_listing.md"):
    self.T(fp.is_file())
 def test_24_store_upsert_and_gap(self):
  with tf.TemporaryDirectory() as tmp:
   st = WHS(Path(tmp) / "up.sqlite"); st.save_learned_rule("rule_a", "novel_male", "v1", {"n": 1}); st.save_learned_rule("rule_a", "novel_male", "v2", {"n": 2})
   self.E(st.stats()["learned_diff_rules"], 1)
  self.F(CSE([{"unit": 1, "strands": ["quest"], "svo_nodes": {"CBN": "a", "CPN": "b", "CEN": "c"}}, {"unit": 2, "strands": ["constellation"], "svo_nodes": {"CBN": "a", "CPN": "b", "CEN": "c"}}, {"unit": 6, "strands": ["quest"], "svo_nodes": {"CBN": "a", "CPN": "b", "CEN": "c"}}]).audit_strand_weave(max_gap_units=3)["passed"])
if __name__ == "__main__":
 U.main()
