"""Comprehensive unit & integration tests for WriteHub v2/v3 engines and interfaces."""
from __future__ import annotations
import contextlib as cl, http.client as hc, io, json, os, sys, tempfile as tf, threading, unittest as U, urllib.error as ue, urllib.request as ur
from pathlib import Path
_R = Path(__file__).resolve().parent.parent
if str(_R) not in sys.path:
 sys.path.insert(0, str(_R))
from scripts.sync_clients import merge_claude_settings_hooks as mch
from writehub.auditor import run_unified_audit as rua
from writehub.claim_graph import build_claim_evidence_graph as bcg
from writehub.cli import main as cmain
from writehub.copy_arena import audit_funnel_completeness as afc, compile_copy_funnel as ccf, rank_copy_variants as rcv
from writehub.degeneration_guard import audit_degeneration as adg
from writehub.hooks import _read_stdin_json as rsj, run_hook as rhk
from writehub.http_server import create_http_server as chs
from writehub.hud import render_hud as rhud
from writehub.longform_planner import WEBNOVEL_SUBGENRES as WS, plan_longform_document as pld
from writehub.mcp_server import handle_jsonrpc_request as rpc, list_mcp_tools as lmt
from writehub.polisher import compose_everyday_blueprint as ceb, extract_structural_invariants as esi, normalize_cjk_typography as nct, polish_text as ptx, verify_invariants_preserved as vip
from writehub.preference_learner import ingest_anchor_wheel_edits as iaw, learn_from_edit_diff as led, retrieve_cipher_preferences as rcp
from writehub.recipes import get_recipe as grep, list_recipes as lrep, search_recipes as srep
from writehub.store import WriteHubStore as WHS
from writehub.stylometry_v2 import analyze_stylometry_v2 as as2
from writehub.translationese_guard import audit_translationese as atr
_post = lambda p, e, b: json.loads(ur.urlopen(ur.Request(f"http://127.0.0.1:{p}{e}", json.dumps(b).encode(), {"Content-Type": "application/json"}, method="POST"), timeout=3.0).read().decode())
_get = lambda p, e: ur.urlopen(f"http://127.0.0.1:{p}{e}", timeout=3.0).read().decode()
_rids = lambda r: {f["rule_id"] for f in r["findings"]}
class V2EnginesAndEvolutionTests(U.TestCase):
 T, F, E, GE, IN, NI = U.TestCase.assertTrue, U.TestCase.assertFalse, U.TestCase.assertEqual, U.TestCase.assertGreaterEqual, U.TestCase.assertIn, U.TestCase.assertNotIn
 def test_01_degeneration(self):
  rep = adg("第1章 夜雨\n<thinking>x</thinking>\n进门。\u200b此处待补。\n" + ("他在走廊里盯着终端屏幕看了三分钟。\n" * 3) + "窗外下着雨", "novel_male"); self.F(rep["passed"])
  self.T({"degen-zero-width-char", "degen-reasoning-trace-leak", "degen-placeholder-stub", "degen-verbatim-loop", "degen-eof-truncation"}.issubset(_rids(rep)))
  self.NI("degen-censored-pinyin", _rids(adg("携带 VIP 卡入场，厚 3cm，兼容 iPhone 16。", "everyday_writing")))
  self.IN("degen-censored-pinyin", _rids(adg("实施了sha人并掩盖shi体。", "novel_male")))
  self.IN("degen-meta-tier1-leak", _rids(adg("他思考为什么作者在细纲里把主角写被动。", "novel_male")))
 def test_02_translationese(self):
  hv = "我们需要对在分布式系统中很关键的核心模块的稳定性进行的复杂评估处理，并进行一定排查。\n这方案被多个海外团队所广泛采用。\n需要特别说明的是，上述结论并不能完全适用于所有情景。"
  self.T({"translationese-de-chain", "translationese-light-verb-pad", "translationese-double-passive", "over-defensive-disclaimer"}.issubset(_rids(atr(hv, "wechat_article"))))
  self.NI("translationese-light-verb-pad", _rids(atr("对高可用的可观测性的稳定性进行验证，按预案进行安全评估并予以处置，异常路径进行单元测试。", "tech_security_report")))
 def test_03_polisher(self):
  doc = "---\ntitle: \"R\"\n---\n# H\nhttps://en.wikipedia.org/wiki/Markdown_(markup_language)\n| K | V |\n| - | - |\n| S | 12ms |\n````markdown\n```python\ncode='keep\u00b7exact'\n```\n````\n``keep`backtick`\u00b7intact``\n值得注意的是，总而言之赋能团队\u00b7提升 20%。\n"
  inv = esi(doc); self.E((len(inv["frontmatter"]), len(inv["fenced_code"])), (1, 1))
  for k in ("inline_code", "urls", "tables"): self.GE(len(inv[k]), 1)
  for m in ("subtle", "balanced", "full", "voice-match", "formal-safe"):
   res = ptx(doc, domain_id="open_source_launch", mode=m); tx = res["polished_text"]
   self.T(res["invariants_verified"] and vip(doc, tx)["passed"], m)
   for tok in ("keep\u00b7exact", "``keep`backtick`\u00b7intact``", "Markdown_(markup_language)"): self.IN(tok, tx)
  fr = ptx(doc, domain_id="wechat_article", mode="full")["polished_text"]; self.NI("总而言之", fr); self.NI("赋能团队\u00b7提升", fr)
  fm = ptx("根据合同规定，本协议界定权利义务，值得注意的是各方按约履约。", domain_id="general_prose_biz", mode="balanced")
  self.E(fm["mode"], "formal-safe"); self.IN("值得注意的是", fm["polished_text"])
  cjk = nct("发布WriteHub2.0版本，甲\u00b7乙确认。")["text"]; self.IN("发布 WriteHub2.0 版本", cjk); self.NI("\u00b7", cjk)
 def test_04_everyday_bp(self):
  bp = ceb("排期已满，想礼貌推掉对方临时加的需求", recipient="client", key_points="核心回归;下周三评审")
  self.E((bp["domain_id"], bp["recipient"], bp["intent"]), ("everyday_writing", "client", "say_no_gracefully"))
  self.GE(len(bp["beats"]), 3); self.E(len(bp["key_points_locked"]), 2)
 def test_05_pref_learner(self):
  with tf.TemporaryDirectory() as tmp:
   st = WHS(Path(tmp) / "wh.db")
   b, a = "综上所述，我们需要赋能基础设施——并全面升级。\n此外，请大家知悉。", "本周完成网关升级，耗时降至 12ms。"
   f1 = led(b, a, domain_id="everyday_writing", store=st, hunk_sha256="h1")
   self.F(f1["duplicate_skipped"]); self.GE(len(f1["extracted_rules"]), 1)
   self.T(led(b, a, domain_id="everyday_writing", store=st, hunk_sha256="h1")["duplicate_skipped"])
   led(b, a, domain_id="everyday_writing", store=st, hunk_sha256="h2"); led(b, a, domain_id="everyday_writing", store=st, hunk_sha256="h3")
   ver = st.list_learned_rules(domain_id="everyday_writing", min_tier="verified")
   self.GE(len(ver), 1); self.E(ver[0]["trust_tier"], "verified")
   ret = rcp("everyday_writing", store=st); self.GE(ret["learned_rules_count"], 1); self.GE(len(ret["learned_rules"]), 1)
   aw = Path(tmp) / "RECENT_USER_EDITS.md"; aw.write_text("## Edit 1\n```diff\n--- a/d.md\n+++ b/d.md\n-总而言之，对此加以探讨——赋能未来。\n+本周限流改造，P99 降到 18ms。\n```\n", "utf-8")
   r1, r2 = iaw(edit_history_path=aw, domain_id="tech_security_report", store=st), iaw(edit_history_path=aw, domain_id="tech_security_report", store=st)
   self.T(r1["found"]); self.E((r1["new_events"], r2["new_events"], r2["skipped_duplicates"]), (1, 0, 1))
 def test_06_claim_graph(self):
  cg = bcg("WriteHub v2.0.0 passes 24 tests in 12ms.\nWait time is only 5ms across 99 modules.\nLocal CLI tools simplify workflow control.", "v2.0.0 runs locally with 24 tests in 12ms across 11 modules. Cost is $0.", strict_provenance=True)
  self.GE(cg["supported_count"], 1); self.GE(cg["contradicted_count"] + cg["unverified_count"], 1); self.F(cg["passed"])
  for k in ("factuality_precision", "factuality_recall", "factuality_f1"):
   self.IN(k, cg)
 def test_07_longform(self):
  self.E(len(WS), 22)
  for tgt in (1500, 4321, 8000):
   pl = pld("写深度架构长文", domain_id="wechat_article", target_words=tgt, evidence_text="port 5292 SQLite WAL 13 plugins")
   self.E(sum(s["word_budget"] for s in pl["sections"]), tgt); self.GE(len(pl["perspectives"]), 3); self.IN("webnovel_subgenres_available", pl)
  self.E(len(pld("都市冷冽大纲", domain_id="novel_male", target_words=5000)["webnovel_subgenres_available"]), 22)
 def test_08_copy_arena(self):
  fn = ccf("Zero-dep local sanitizer CLI", evidence_text="Python 3.10+ stdlib only, MIT license, exits 0", awareness_stage="solution_aware", target_channel="ecommerce_listing")
  self.E((len(fn["visual_5slide_deck"]), len(fn["funnel_modules"])), (5, 14))
  ar = rcv(["全网最低！绝绝子神器闭眼入！", "实拍清单：基于 Python 3.10 标准库零依赖，MIT 开源，不适配旧版 2.7，仅发源码包不含代部署。"], domain_id="ecommerce_listing", evidence_text="Python 3.10 标准库零依赖 MIT 开源 不适配旧版 2.7")
  self.E((ar["winner_index"], len(ar["pairwise_matches"])), (1, 1)); self.IN("reasoning_chain", ar["pairwise_matches"][0])
  c1 = afc(lng := ("这套自动化脚本合集提供批量模板与命令行配置，可提升工作流速度与稳定性，下单自动发货，附安装指南与排错清单，支持一键运行并输出审计报告。 " * 2), "ecommerce_listing")
  self.T(c1["passed"]); self.IN("funnel-missing-scope-boundary", _rids(c1))
  self.E(afc(lng + " 适合 Windows 本地命令行，不适合移动端小白，含基础源码，注意事项见文档。", "ecommerce_listing")["findings"], [])
 def test_09_stylometry_audit(self):
  sty = as2("实测记录核心指标并归档。", "wechat_article", {"source_text": "我们做了实验。记录了步骤。结果比预期快。", "edit_mode": True})
  self.E(sty["metrics"]["footprinting_mode"], "edit")
  for k in ("lexical_density", "char_entropy", "lexical_density_delta"): self.IN(k, sty["metrics"])
  rep = rua("需要特别说明的是，上述结论并不能代表全部场景。<thinking>leak</thinking>", "wechat_article", evidence_text="v3.0.0 port 5292")
  self.GE(len(rep.plugins), 16); self.GE(rep.defensive_count, 1); self.T(len(rep.writer_surgical_brief) <= 5)
 def test_10_store_otlp_recipes(self):
  self.E(len(lrep()), 40); self.assertIsNotNone(grep("everyday-quick-reply")); self.GE(len(srep("reply")), 1)
  with tf.TemporaryDirectory() as tmp:
   st = WHS(Path(tmp) / "wh3.db")
   self.E(st.upsert_memory(slug="tp-v1", kind="style_decision", domain_id="everyday_writing", title="Concise", body="No preamble.", trust_tier="observed")["slug"], "tp-v1")
   self.E(st.upsert_memory(slug="tp-v2", kind="style_decision", domain_id="everyday_writing", title="Direct", body="Port 5292 timing.", trust_tier="verified", supersedes_slug="tp-v1")["supersedes_slug"], "tp-v1")
   self.E([m["slug"] for m in st.list_memories(active_only=True)], ["tp-v2"])
   hits = st.search_memories("port 5292"); self.GE(len(hits), 1); self.E(hits[0]["slug"], "tp-v2")
   self.T(st.save_voice_profile(name="vp-c", domain_id="everyday_writing", metrics={"sentence_cv": 0.45})["profile_id"].startswith("vp_")); self.E(len(st.list_voice_profiles()), 1)
   st.record_otlp_span(name="writehub.http.polish", start_ns=1000, end_ns=5000, attributes={"gen_ai.operation.name": "polish"})
   self.E(st.export_otlp_traces()["resourceSpans"][0]["scopeSpans"][0]["spans"][0]["name"], "writehub.http.polish")
 def test_11_hooks_hud_mcp_http(self):
  with tf.TemporaryDirectory() as tmp:
   st = WHS(Path(tmp) / "wh_hk.db")
   h1 = rhk("session-start", {}, store=st); self.T(h1["ok"]); self.IN("[WriteHub v3.0.0 Brief]", h1["message"])
   bf = Path(tmp) / "draft.md"; bf.write_text("测试\u00b7文本\n", "utf-8")
   self.IN("U+00B7", rhk("post-tool-use", {"tool_input": {"file_path": str(bf)}}, store=st)["message"])
   self.T(rhk("stop", {}, store=st)["ok"])
   hj = json.loads(rhud("json", store=st)); self.E((hj["version"], hj["plugins"], hj["recipes"]), ("3.0.0", 16, 40))
  self.E((len(lmt("core")), len(lmt("studio")), len(lmt("full"))), (12, 21, 29))
  srv = chs("127.0.0.1", 0, with_store=False); p = srv.server_address[1]; t = threading.Thread(target=srv.serve_forever, daemon=True); t.start()
  try:
   self.IN("WriteHub", _get(p, "/llms.txt")); self.E(json.loads(_get(p, "/api/recipes"))["count"], 40)
   self.T(_post(p, "/api/polish", {"text": "值得注意的是`x`很稳", "mode": "balanced"})["invariants_verified"])
   self.E(_post(p, "/api/arena", {"variants": ["全网最低！神器闭眼入！", "Python 3.10 零依赖清单，含源码，不适配旧版。"], "domain_id": "ecommerce_listing"})["winner_index"], 1)
   for ep, b, k in (("/api/everyday", {"prompt": "确认发版", "recipient": "peer"}, "social_calibration"), ("/api/plan-longform", {"prompt": "架构", "target_words": 2000}, "sections"), ("/api/claim-graph", {"draft_text": "Port 5292.", "evidence_text": "port 5292"}, "supported_count"), ("/api/learn-diff", {"before": "综上所述，赋能。", "after": "耗时降 20%。", "domain_id": "everyday_writing"}, "extracted_rules")): self.IN(k, _post(p, ep, b))
   self.IN("resourceSpans", json.loads(_get(p, "/api/traces/otlp")))
   cn = hc.HTTPConnection("127.0.0.1", p, timeout=5)
   try: cn.putrequest("GET", "/api/memories", skip_host=True); cn.putheader("Host", "attacker.example:5292"); cn.endheaders(); self.E(cn.getresponse().status, 403)
   finally: cn.close()
   with self.assertRaises(ue.HTTPError) as cm: ur.urlopen(f"http://127.0.0.1:{p}/mcp?profile=bogus", timeout=5)
   self.E(cm.exception.code, 400); cm.exception.close()
  finally: srv.shutdown(); srv.server_close(); t.join(timeout=2.0)
  buf = io.StringIO()
  with cl.redirect_stdout(buf): self.E(cmain(["recipes", "--json"]), 0); self.E(cmain(["hud", "--format", "json"]), 0)
  self.IN('"count": 40', buf.getvalue())
 def test_12_merge_claude_hooks(self):
  with tf.TemporaryDirectory() as tmp:
   td = Path(tmp); sp = td / "settings.json"
   ex = {"enableWorkflows": True, "statusLine": {"type": "command", "command": "node collab-hub.mjs hud --format statusline"}, "hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "node collab-hub.mjs hook session-start", "timeout": 5}, {"type": "command", "command": "node ultra-burn-advisor.mjs --hook", "timeout": 4}]}], "Stop": [{"hooks": [{"type": "command", "command": "node collab-hub.mjs hook stop", "timeout": 5}]}]}}
   sp.write_text(json.dumps(ex, indent=2), "utf-8")
   mch(sp, python_exe="python", repo_dir=str(_R), home_dir=str(td / "wh"), backup_dir=td / "bak")
   af = json.loads(sp.read_text("utf-8")); self.E(af["statusLine"]["command"], ex["statusLine"]["command"])
   ss = [h["command"] for e in af["hooks"]["SessionStart"] for h in e["hooks"]]
   for req in ("node collab-hub.mjs hook session-start", "node ultra-burn-advisor.mjs --hook"):
    self.IN(req, ss)
   self.T(any("writehub.cli" in c and "session-start" in c for c in ss))
   mch(sp, python_exe="python", repo_dir=str(_R), home_dir=str(td / "wh"))
   self.E(len([h["command"] for e in json.loads(sp.read_text("utf-8"))["hooks"]["SessionStart"] for h in e["hooks"] if "writehub.cli" in h["command"]]), 1)
 def test_13_goldfish_regressions(self):
  md1 = "值得注意的是精简。\n\n    value = 1\u00b72  # keep_indented_intact\n    total = 3\n\n<pre>\n值得注意的是 pre\u00b7keep\n</pre>\n\n结尾\u00b7去除。\n"
  r1 = ptx(md1, domain_id="wechat_article", mode="full")
  self.T(r1["invariants_verified"]); self.IN("    value = 1\u00b72  # keep_indented_intact", r1["polished_text"]); self.IN("<pre>\n值得注意的是 pre\u00b7keep\n</pre>", r1["polished_text"]); self.NI("结尾\u00b7去除", r1["polished_text"])
  r2 = ptx("图标 \ue123 值得注意的是正文。", domain_id="everyday_writing", mode="balanced")
  self.T(r2["invariants_verified"]); self.IN("\ue123", r2["polished_text"]); self.NI("值得注意的是", r2["polished_text"])
  r8 = ptx("见 https://example.com/x。中a\u00b7b文", domain_id="everyday_writing", mode="balanced")
  self.IN("https://example.com/x", r8["polished_text"]); self.NI("\u00b7", r8["polished_text"])
  self.E(ptx("We connect workflows seamlessly.", domain_id="overseas_en_copy", mode="balanced")["polished_text"], "We connect workflows.")
  self.NI("值得注意的是", ptx("- 条目\n\n    值得注意的是这段列表续写。\n", domain_id="wechat_article", mode="balanced")["polished_text"])
  self.E(bcg("测试通过 10 项。耗时 5ms。内存 12MB。", "10 项 5ms 12MB")["claims_count"], 3)
  cf = bcg("共 9000 字，分 24 章。", "共 3000 字，分 24 章。", strict_provenance=True)
  self.F(cf["passed"]); self.GE(cf["contradicted_count"], 1); self.E(cf["factuality_precision"], 0.0)
  with tf.TemporaryDirectory() as tmp:
   st = WHS(Path(tmp) / "fts.db"); st.upsert_memory(slug="oldest", kind="glossary", domain_id="everyday_writing", title="Legacy zzmark001", body="Keep zzmark001 rule.")
   for i in range(255):
    st.upsert_memory(slug=f"f-{i:03d}", kind="glossary", domain_id="everyday_writing", title=f"F{i}", body="Generic memo.")
   hits = st.search_memories("zzmark001"); self.GE(len(hits), 1); self.E(hits[0]["slug"], "oldest")
  self.E(rpc({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}, profile="bogus")["error"]["code"], -32602)
  self.E(rpc({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "writehub_memory", "arguments": {"action": "list"}}}, profile="core")["error"]["code"], -32602)
  rfd, wfd = os.pipe(); old = sys.stdin
  try:
   sys.stdin = os.fdopen(rfd, "r", encoding="utf-8"); self.E(rsj(timeout=0.08), {})
  finally:
   for fn in (lambda: os.close(wfd), lambda: sys.stdin.close()):
    try:
     fn()
    except Exception as exc:
     _ = exc
   sys.stdin = old
  with tf.TemporaryDirectory() as tmp:
   mf = Path(tmp) / "settings.json"; raw = json.dumps({"hooks": [{"command": "other --hook x"}], "model": "opus"}); mf.write_text(raw, "utf-8")
   with self.assertRaises(ValueError): mch(mf, python_exe="python", repo_dir=".", home_dir=tmp)
   self.E(mf.read_text("utf-8"), raw)
if __name__ == "__main__":
 U.main()
