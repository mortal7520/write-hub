from __future__ import annotations
import json, subprocess as sp, sys, tempfile as tf, unittest as U, zipfile
from pathlib import Path
_R = Path(__file__).resolve().parent.parent
if str(_R) not in sys.path:
 sys.path.insert(0, str(_R))
from writehub.auditor import run_unified_audit as rua
from writehub.claim_graph import build_claim_evidence_graph as bcg
from writehub.cli import build_parser as bpr
from writehub.contracts import load_local_overlay as llo
from writehub.deriver import derive_multi_views as dmv
from writehub.dynamic_rubric import evaluate_against_standard as eas, induce_dynamic_standard as ids
from writehub.evidence_lock import extract_evidence_ledger as eel, verify_against_evidence as vae
from writehub.fast_core import _auto_hints as aht, bump_cache_epoch as bce, get_clean_sentence_lengths as gcsl, memoize_call as mzc, parse_doc as pdc, run_benchmark as rbm
from writehub.http_server import create_http_server as chs
from writehub.manuscript_engine import audit_manuscript_project as amp
from writehub.mcp_server import handle_jsonrpc_request as rpc
from writehub.polisher import polish_text as ptx, verify_invariants_preserved as vip
from writehub.registry import check_firewalls_and_blacklist as cfb, compile_context_matrix as cmx, list_domains as ld, route_task as rt
from writehub.research_engine import audit_research_grounding as arg, compile_deep_research_dossier as cdr, recon_similar_content as rsc
from writehub.revision_guard import check_deletion_budget as cdb
from writehub.rule_engine import _BUILTIN_PACKS as BPK, lint_text as lt
from writehub.sanitize_audit import audit_repo_sanitization as ars
from writehub.store import WriteHubStore as WHS
from writehub.xray_engine import analyze_readability_xray as xra
_rids = lambda r: {f["rule_id"] for f in r["findings"]}
_call = lambda n, **a: rpc({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": n, "arguments": a}})
class V3OmniDeepDogfoodTests(U.TestCase):
 T, F, E, GE, IN, NI = U.TestCase.assertTrue, U.TestCase.assertFalse, U.TestCase.assertEqual, U.TestCase.assertGreaterEqual, U.TestCase.assertIn, U.TestCase.assertNotIn
 def test_01_thirty_two_domains(self):
  doms = ld(); self.E(len(doms), 32)
  self.E({d.family for d in doms}, {"academic_ip", "tech_dev", "biz_gov_legal", "med_edu_l10n", "media_commerce", "av_spoken", "narrative_everyday"})
  for pr, exp in (("Revise LaTeX manuscript \\cite{k1} for ACL", "academic_paper"), ("核查专利独立权利要求与从属权利要求所述", "patent_ip_spec"), ("按 GB/T 9704 规范公文发文字号通知", "gov_official"), ("Point-by-point Reviewer #2 rebuttal letter", "peer_review_rebuttal"), ("Localization i18n copy check for bilingual release", "bilingual_localization"), ("Discharge summary clinical dosing guide", "medical_clinical")):
   self.E(rt(pr)["domain_id"], exp)
 def test_02_latex_math_safety(self):
  bad = "\\section{Intro}\nSee \\cite{missing26} and Figure 3 before Figure 1.\n\\begin{thebibliography}{9}\n\\bibitem{unused24} Author 2024.\n\\end{thebibliography}\n"
  self.T({"acad-dangling-citation-key", "acad-uncited-bib-entry", "acad-out-of-order-figure-ref"}.issubset(_rids(xra(bad, "academic_paper"))))
  clean = "\\section{Intro}\nHowever, prior work leaves a gap \\cite{smith24}. Inline $a^2+b^2=c^2$ stays intact.\n\\section{Method}\n$$E = mc^2$$\nIn Figure 1 and Table 1 we evaluate accuracy.\n\\section{Evaluation}\nResults match \\ref{fig:1}.\n\\label{fig:1}\n\\begin{thebibliography}{9}\n\\bibitem{smith24} Smith 2024.\n\\end{thebibliography}\n"
  self.T(xra(clean, "academic_paper")["passed"])
  pol = ptx("See \\cite{smith24} with $$E = mc^2$$ and $x_i$ in \\ref{fig:1} for future use.", domain_id="academic_paper", mode="formal-safe")
  self.T(pol["invariants_verified"])
  for tok in ("\\cite{smith24}", "$$E = mc^2$$", "$x_i$", "\\ref{fig:1}"):
   self.IN(tok, pol["polished_text"])
 def test_03_rebuttal_matrix(self):
  rids = _rids(xra("Reviewer #1: Obviously you missed our core method and failed to read our protocol.", "peer_review_rebuttal"))
  self.IN("rebuttal-hostile-tone", rids); self.IN("rebuttal-missing-manuscript-anchor", rids)
  arts = dmv("# Reviewer #1 Baseline\n\nAdded ablation in Section 4.2.", ["rebuttal_matrix"])
  self.E(arts[0].target, "rebuttal_matrix"); self.IN("| Reviewer Point |", arts[0].content)
 def test_04_patent_antecedent(self):
  bad = "# 权利要求书\n\n1. 一种光子芯片，包括衬底。\n2. 根据权利要求 3 所述的芯片，所述未公开波导设于表面上。"
  rids = _rids(xra(bad, "patent_ip_spec"))
  self.IN("patent-invalid-claim-dependency", rids); self.IN("patent-missing-antecedent-basis", rids)
  self.T(xra("# 权利要求书\n\n1. 一种光子芯片，包括衬底与光学波导。\n2. 根据权利要求 1 所述的芯片，所述光学波导设于所述衬底上。", "patent_ip_spec")["passed"])
 def test_05_gov_gbt9704(self):
  self.NI("gov-date-format-gbt9704", _rids(xra("发文字号：某委〔2026〕12号\n一、正文\n成文日期：2026年5月1日", "gov_official")))
  self.T({"gov-wenhao-halfwidth-bracket", "gov-hierarchy-level-skip", "gov-date-format-gbt9704"}.issubset(_rids(xra("发文字号：某委[2026]12号\n（一）跳过一级直接二级\n成文日期：二〇二六年五月一日", "gov_official"))))
  self.IN("gov-date-format-gbt9704", _rids(xra("成文日期：2026年05月01日", "gov_official")))
 def test_06_clinical_dosing(self):
  self.IN("clinical-unsafe-dose-notation", _rids(xra("成人每日注射 10 U 胰岛素或口服 .5 mg 制剂，q.d. 给药。", "medical_clinical")))
 def test_07_l10n_symmetry(self):
  res = xra("欢迎 {user_name}，共有 {{item}} 项。", "bilingual_localization", {"source_text": "Hello <b>{user_name}</b>, {count} items %s."})
  self.F(res["passed"]); self.IN("xray-l10n-placeholder-mismatch", _rids(res))
  self.T(xra("你好 {user}，共 {{n}} 条 %s。", "bilingual_localization", {"source_text": "Hi {user}, {{n}} items %s."})["passed"])
 def test_08_four_axis_matrix(self):
  mob = cmx("wechat_article", audience="engineer", medium="mobile_feed", register_shift="balanced")
  jrn = cmx("academic_paper", audience="reviewer_scholar", medium="latex_journal", register_shift="formal")
  self.E((mob["max_para_chars"], jrn["max_para_chars"], jrn["recommended_polish_mode"]), (120, 420, "formal-safe"))
  self.IN("Cross-check citation<->bibliography keys and Fig/Table order.", jrn["guardrails"])
 def test_09_eleven_targets_themes(self):
  all11 = ["wechat", "xhs", "short_video", "srt", "slides", "academic_abstract", "rebuttal_matrix", "ecommerce", "overseas_en", "tech_security", "general_prose"]
  arts = dmv("# 系统复盘\n\n昨天跑通 102 项测试。核心延迟降到 0.02ms。", all11, wechat_theme="warm")
  self.E([a.target for a in arts], all11); self.E(arts[0].metadata["wechat_theme"], "warm")
  self.IN("#2c2520", arts[0].content); self.T(arts[0].metadata["compat_audit"]["passed"])
  self.IN("-->", arts[3].content); self.IN("marp: true", arts[4].content); self.IN("\\begin{abstract}", arts[5].content)
 def test_10_revision_unified_audit(self):
  self.F(cdb("word " * 100, "word " * 20, level="medium")["passed"])
  rep = rua("\\section{Intro}\nHowever, prior work leaves a gap \\cite{s24}.\n\\section{Method}\nText.\n\\section{Result}\nOk.\n\\begin{thebibliography}{9}\n\\bibitem{s24} S 2024.\n\\end{thebibliography}\n", "academic_paper")
  self.E(len(rep.plugins), 16); self.T(rep.passed, rep.blocking_reasons)
 def test_11_pack_pyz_verify(self):
  with tf.TemporaryDirectory() as tmp:
   out_pyz = Path(tmp) / "plugins.pyz"
   info = json.loads(sp.run([sys.executable, str(_R / "scripts" / "pack_pyz.py"), "--pack", str(out_pyz), "--verify"], cwd=str(_R), capture_output=True, text=True, check=True).stdout)
   self.T(info["ok"]); self.E((info["plugins_loaded"], info["mcp_tools"]), (16, 30))
   with zipfile.ZipFile(out_pyz, "r") as zf:
    self.T(all(zi.create_system == 3 for zi in zf.infolist() if not zi.is_dir()))
 def test_12_sanitize_inside_pyz(self):
  with tf.TemporaryDirectory() as tmp:
   td = Path(tmp)
   with zipfile.ZipFile(td / "bundle.pyz", "w") as zf:
    zf.writestr("writehub/leak.py", "P = r'C:\\Users\\fakeowner\\secret.txt'\n")
   res = ars(td)
   self.F(res["passed"]); self.E(res["findings"][0]["code"], "personal-user-path"); self.IN("bundle.pyz", res["findings"][0]["file"])
 def test_13_benchmark_100x_50pct(self):
  rep = rbm(50)
  self.T(rep["speed_100x_passed"], json.dumps(rep, indent=2))
  self.T(rep["modular_health_passed"], json.dumps(rep, indent=2))
 def test_14_wave1_regressions(self):
  import os, threading, urllib.request as ur, urllib.error as ue
  self.E(len(gcsl(pdc("Dr. Smith measured 20ms latency. e.g. baseline passed."), is_en=True)), 2)
  self.F(cfb("Check \u0130stanbul ops", "tech_security_report", overlay={"blacklist_rules": [{"id": "turkic", "reason": "r", "patterns": ["istanbul"]}], "domain_overrides": {}})["passed"])
  ov_prev = os.environ.get("WRITEHUB_NO_CACHE")
  os.environ["WRITEHUB_NO_CACHE"] = "1"
  try:
   self.assertIsNot(pdc("bypass cache probe"), pdc("bypass cache probe"))
   self.T(isinstance(llo(), dict))
  finally:
   os.environ.pop("WRITEHUB_NO_CACHE", None) if ov_prev is None else os.environ.__setitem__("WRITEHUB_NO_CACHE", ov_prev)
  d1 = mzc("t14", ("k",), lambda: {"x": [1]})
  d1["x"].append(2)
  self.E(mzc("t14", ("k",), lambda: {"x": [99]})["x"], [1])
  self.E(bcg("Latency is 20ms.", "Memory budget is 20GB.", strict_provenance=True)["supported_count"], 0)
  ax = xra("%\\cite{ignored_comment}\nLine two ref \\cite{k1}.\n参考文献\n[1] Doe 2025.", "academic_thesis_zh")
  self.T(ax["passed"]); self.E(ax["academic_check"]["defined_numeric_refs"], 1)
  self.IN("clinical-unsafe-dose-notation", _rids(xra("Take q.d.", "medical_clinical")))
  self.IN("patent-invalid-claim-dependency", _rids(xra("1. 根据权利要求 2 所述的装置。\n2. 根据权利要求 1 所述的装置。", "patent_ip_spec")))
  self.IN("xray-l10n-placeholder-mismatch", _rids(xra("共有 {n} 项。", "bilingual_localization", {"source_text": "{count, plural, one {# item} other {# items}}."})))
  pol = ptx("Text.\n    $$a + b = c$$\nDone.", domain_id="academic_paper", mode="formal-safe")
  self.T(pol["invariants_verified"]); self.IN("    $$a + b = c$$", pol["polished_text"])
  self.E(_call("writehub_batch", directory=str(_R.resolve().parent), action="audit")["error"]["code"], -32602)
  self.E(_call("writehub_batch", directory=str(_R), action="polish", in_place=True)["error"]["code"], -32602)
  srv = chs("127.0.0.1", 0, with_store=False); p = srv.server_address[1]
  t = threading.Thread(target=srv.serve_forever, daemon=True); t.start()
  try:
   with self.assertRaises(ue.HTTPError) as cm:
    ur.urlopen(ur.Request(f"http://127.0.0.1:{p}/mcp", headers={"Accept": "text/event-stream"}), timeout=3.0)
   self.E(cm.exception.code, 405); cm.exception.close()
   with self.assertRaises(ue.HTTPError) as cm2:
    ur.urlopen(f"http://127.0.0.1:{p}/api/bench?iterations=abc", timeout=3.0)
   self.E(cm2.exception.code, 400); cm2.exception.close()
   with ur.urlopen(ur.Request(f"http://127.0.0.1:{p}/mcp", json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}).encode(), {"Content-Type": "application/json"}, method="POST"), timeout=3.0) as r202:
    self.E((r202.status, r202.read()), (202, b""))
  finally:
   srv.shutdown(); srv.server_close(); t.join(timeout=2.0)
  with tf.TemporaryDirectory() as tmp:
   bp = Path(tmp) / "bad.pyz"; bp.write_bytes(b"not-a-zip")
   self.IN("corrupt-archive", {f["code"] for f in ars(Path(tmp))["findings"]})
 def test_15_wave2_dynamic_research_manuscript(self):
  exs = ["# 基准\n\n实测吞吐提升 35%，P99 延迟由 120ms 降至 14ms，见 [S1]。\n\n## 验证\n\n24 次实验方差低于 2%。"] * 2
  rec = rsc("吞吐 延迟", domain_id="wechat_article", sources=[{"title": "基准", "text": exs[0], "url": "https://example.org/r1"}], anti_sources=["总而言之，这是跨时代的飞跃。"])
  self.E(rec["retrieved_count"], 1); spec = rec["calibration_spec"]; self.E(spec["source_mode"], "exemplar_induced")
  self.GE(eas(exs[0], spec)["calibration_score"], 85.0)
  self.F(eas("总而言之，这是跨时代的飞跃。", spec, strict_calibration=True)["passed"])
  dos = cdr("latency eval", domain_id="academic_paper", sources=[{"title": "A", "source_type": "academic_paper", "text": "Measured latency at 12ms benchmark.", "url": "https://example.org/a"}, {"title": "B", "text": "Measured latency at 85ms eval.", "url": "https://example.org/b"}], max_hops=2)
  self.GE(len(dos["contradictions"]), 1); self.T(dos["knowledge_gaps"]); self.IN("@article", dos["bibtex"]); self.T(dos["gbt7714"])
  bad_aud = rua("Method reaches 12ms \\cite{invented2026}.", "academic_paper", dossier=dos, calibration_spec=spec)
  self.F(bad_aud.passed); self.T(any("research-unverified-cite-key" in r for r in bad_aud.blocking_reasons))
  ms_bad = amp(files={"ch1.tex": "\\label{sec:a}\n\\ref{sec:missing} \\cite{no_bib}. $L$ denotes total loss.", "ch2.tex": "\\label{sec:a}\n$L$ denotes layer depth. Throughput improves 50% with 10x speedup, latency is 5ms, and zero failures always.", "intro.md": "[next](missing.md#top).", "main.bib": "@article{valid25, title={V}}"}, requirements=["REQ-01: cross-ref", "REQ-99: unmapped"])
  self.F(ms_bad["passed"])
  self.T({"manuscript-duplicate-label", "manuscript-dangling-ref", "manuscript-unresolved-cite", "manuscript-broken-link", "manuscript-symbol-collision", "manuscript-rtm-gap", "manuscript-ungrounded-chapter"}.issubset(_rids(ms_bad)))
  self.E(_call("writehub_manuscript", project_dir=str(_R.resolve().parent))["error"]["code"], -32602)
  with tf.TemporaryDirectory() as tmp:
   st = WHS(Path(tmp) / "w2.db"); st.save_calibration_spec(spec); st.save_research_dossier(dos)
   self.E((st.stats()["calibration_specs"], st.stats()["research_dossiers"]), (1, 1))
 def test_16_round2_regressions(self):
  import os, shutil
  ev = "Latency is 10ms and memory is 20GB."
  self.F(vae("Latency is 20ms.", eel(ev))["passed"]); self.F(rua("Latency is 20ms.", "tech_security_report", evidence_text=ev).passed)
  pm = ptx("公式 $$A中B$$ 完成。测试 \\(f(x)中文A\\) 完成。", domain_id="academic_paper", mode="formal-safe")
  self.T(pm["invariants_verified"]); self.IN("$$A中B$$", pm["polished_text"]); self.IN("\\(f(x)中文A\\)", pm["polished_text"])
  self.F(vip("$$A中B$$", "$$A 中 B$$")["passed"]); self.F(vip("\\(f(x)中文A\\)", "\\(f(x)中文 A\\)")["passed"])
  _xp = lambda s: xra(s, "patent_ip_spec")["passed"]
  self.T(_xp("1. Chip base.\n2. Claim 1 layer.\n3. Claim 1 port.\n4. As in claim 2 or claim 3, add cap."))
  for p_s in ("1. 芯片。\n2. 根据权利要求1或3所述的芯片。", "1. 芯片。\n2. 根据权利要求1或者3所述的芯片。", "1. 芯片。\n3. 根据权利要求1至3所述的芯片。", "\n".join([*(f"{k}. S{k}." for k in range(1, 44) if k != 42), "44. 根据权利要求1至43所述的芯片。"])):
   self.F(_xp(p_s))
  self.IN("<=400 LOC", bpr().format_help())
  ag = arg("See [S1].", "academic_paper", {"dossier": {"sources": []}})
  self.F(ag["passed"]); self.E(ag["used_references"], 0)
  for bad_b in ("false", None):
   self.E(_call("writehub_recon", topic="x", allow_live_web=bad_b)["error"]["code"], -32602)
  self.F(amp(files={"a.tex": "\\label{d}\n\\label{d}", "m.tex": "\\input{part}", "other/part.tex": "x", "ch.md": "Completed REQ-10."}, requirements=["REQ-1"])["passed"])
  self.F(eas("Draft.", {"domain_id": "general_prose_biz"}, strict_calibration=True)["passed"])
  ov0 = llo(); ov0["blacklist_rules"].append("probe"); self.NI("probe", llo()["blacklist_rules"])
  with tf.TemporaryDirectory() as tmp:
   zpath = Path(tmp) / "leak.zip"
   with zipfile.ZipFile(zpath, "w") as zf: zf.writestr("secret.pem", "x")
   self.F(ars(Path(tmp), strict=True)["passed"])
   nzpath = Path(tmp) / "outer.zip"
   with zipfile.ZipFile(nzpath, "w") as zf: zf.writestr("inner.zip", zpath.read_bytes())
   zpath.unlink(); self.F(ars(Path(tmp), strict=True)["passed"])
   pd = Path(tmp) / "packs"; shutil.copytree(_R / "packs", pd); old = os.environ.get("WRITEHUB_PACKS_DIR")
   os.environ["WRITEHUB_PACKS_DIR"] = str(pd)
   try:
    ep = pd / "everyday_writing.json"; data = json.loads(ep.read_text("utf-8"))
    self.T(lt("hotreloadprobe99", "everyday_writing").passed)
    self.T(rua("hotreloadprobe99", "everyday_writing", pack_memo={}).passed)
    data["rules"].append({"id": "hot-reload-probe", "kind": "existence", "severity": "blocking", "patterns": ["hotreloadprobe99"], "message": "hit"})
    ep.write_text(json.dumps(data), "utf-8")
    self.IN("hot-reload-probe", {f.rule_id for f in lt("hotreloadprobe99", "everyday_writing").findings})
    self.T(any("hot-reload-probe" in r for r in rua("hotreloadprobe99", "everyday_writing", pack_memo={}).blocking_reasons))
    bce(); self.E(len(BPK), 0)
   finally:
    os.environ.pop("WRITEHUB_PACKS_DIR", None) if old is None else os.environ.__setitem__("WRITEHUB_PACKS_DIR", old)
    lt("reset", "everyday_writing")
  import ast
  srcs = [(p.relative_to(_R).as_posix(), p.read_text("utf-8")) for p in sorted((_R / "writehub").rglob("*.py")) if "__pycache__" not in p.parts]
  for nm, src in srcs:
   compile(src, nm, "exec")
   if sys.version_info >= (3, 12):
    for nd in ast.walk(ast.parse(src, nm)):
     if isinstance(nd, ast.FormattedValue):
      self.NI("\\", ast.get_source_segment(src, nd) or "", f"{nm}:{nd.lineno}")
  ns, ts = "Notably, this leverages seamless testing.", "tech_security_report"
  lr0 = lt(ns, ts); n0 = len(lr0.findings); lr0.findings.clear(); lr0.metrics["probe"] = 99
  lr1 = lt(ns, ts); self.E(len(lr1.findings), n0); self.NI("probe", lr1.metrics)
  au0 = rua(ns, ts); b0 = len(au0.blocking_reasons); au0.blocking_reasons.append("mutated")
  au1 = rua(ns, ts); self.E(len(au1.blocking_reasons), b0); self.NI("mutated", au1.blocking_reasons)
  from writehub.batch_runner import run_batch as rbt
  for dom, sm in ((ts, ns), ("novel_female", "细纲。不仅如此。" * 25), ("academic_paper", "See \\cite{missing}."), ("ecommerce_listing", "全网最低价，绝对有效。")):
   u = rua(sm, dom); b = rbt(".", action="audit", domain_id=dom, documents=[("s.md", sm)])["results"][0]
   self.E((b["passed"], b["blocking_count"], b["blocking_reasons"], b["findings_count"]), (u.passed, len(u.blocking_reasons), u.blocking_reasons[:5], len(u.lint.get("findings", [])) + len(u.lint.get("plugin_findings", []))))
  self.E(aht((r"\b(?:utilize|leverage)\b",)), ("utilize", "leverage"))
 def test_17_gap_fill_regressions(self):
  from unittest.mock import patch
  import types
  from writehub import hooks as hk, mcp_server as ms, research_engine as re_eng
  ts = "tech_security_report"; self.T({d.family for d in ld()}.issubset(re_eng._SEC_NEED)); sc: dict = {}
  def fr(*a, **kw):
   sc["a"], sc["e"] = a[0], kw.get("encoding")
   return types.SimpleNamespace(returncode=0, stdout=json.dumps({"data": [{"title": "R", "url": "https://doi.org/10.1/x", "published": "2025", "platform": "papers", "author": [{"given": "Ada", "family": "Lovelace"}], "publisher": "ACL", "snippet": "95% 20ms."}]}), stderr="")
  with patch("shutil.which", return_value="agent-reach"), patch.object(re_eng, "_fetch_json", return_value=None), patch("subprocess.run", fr):
   its, pv = re_eng._live_search("rubric", max_results=1, family="academic_ip")
  self.E((sc["a"], sc["e"], pv, its[0]["authors"], its[0]["year"], its[0]["venue"]), (["agent-reach", "search", "papers", "rubric", "--limit", "1"], "utf-8", ["agent-reach"], ["Ada Lovelace"], 2025, "ACL"))
  rm = amp(project_dir=_R, domain_id=ts); self.T(rm["passed"], rm["findings"]); self.E(rm["reference_graph"]["broken_links"], 0); self.NI("RTM", rm["terminology_consistency"]["undefined_acronyms"])
  self.E(_rids(amp(files={"a.md": "```md\n[b](x.md)\n```\n[Ok](b.md?v=2#s)\n", "b.md": "# S\n", "m.tex": "\\subfile{x}\n"}, domain_id="academic_paper")), {"manuscript-missing-include"})
  ui = ms._render_ui("ui://write-hub/studio.html") or ""; self.IN("<style>", ui); self.IN("<script>", ui); self.NI('href="styles.css"', ui)
  self.IN("strict", next(t for t in ms.list_mcp_tools("full") if t["name"] == "writehub_sanitize")["inputSchema"]["properties"])
  ex_r = _call("writehub_audit", text="12ms run.", domain_id=ts, exemplars=["15ms run. Concise."])["result"]["structuredContent"]
  da = rua("12ms.", ts, dossier=cdr("b", domain_id=ts, sources=["Measured 12ms latency across 20 runs with reproducible setup."]))
  for ps in (ex_r["plugins"], da.plugins): self.E(next(p for p in ps if p["module"] == "writehub.dynamic_rubric")["metrics"]["dynamic_calibration_active"], 1)
  with tf.TemporaryDirectory() as tmp:
   tp = Path(tmp) / "p.tex"; tp.write_text("A\u00b7B", "utf-8"); self.IN("middle-dot", hk.run_hook("post-tool-use", {"tool_input": {"path": str(tp)}})["message"])
  pp = (_R / "pyproject.toml").read_text("utf-8"); self.IN('version = "4.0.0"', pp); self.IN("16 specialist plugins", pp); self.IN("30 MCP tools", pp); self.NI("../", pp)
if __name__ == "__main__":
 U.main()
