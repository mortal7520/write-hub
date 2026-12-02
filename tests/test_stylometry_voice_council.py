"""Unit tests for Track 09 reserved WriteHub modules and rule packs."""
from __future__ import annotations
import sys, unittest as U, zipfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
 sys.path.insert(0, str(ROOT))
from writehub import auditor as au, contracts as ct, editorial_council as ec, rule_engine as re_, sanitize_audit as sa, stylometry_v2 as s2, voice_dna as vd
_fem = lambda: "# 第3章 药盒\n\n灯罩积灰。林晚搁下药板，指腹凉得发木，窗外啪嗒滴雨，里屋轮椅轻响。\n“药在二格。”她抹平收据。\n七点零三分，她拎伞出门。"
_en = lambda: "# Checkpoints\n\nWriteHub validates drafts offline. Keep $29.00 and `writehub audit` intact. Compare four blind lenses. Pick the stronger file."
_sec = lambda: "# IDOR\n\nAccount A reads B PDF via `invoice_id`.\n1. GET https://example.test/api/v1/invoices/1042.\n2. Change `1042` to `1041`; HTTP 200 leaks B.\nFix: check owner_id."
_rids, _frids = lambda r: {f["rule_id"] for f in r["findings"]}, lambda r: {f.rule_id for f in r.findings}
def _rd(rel: str) -> str:
 return (ROOT / rel).read_text("utf-8") if (ROOT / rel).is_file() else zipfile.ZipFile(ROOT / "writehub" / "plugins.pyz", "r").read(rel).decode("utf-8")
class TestPluginDiscoveryAndUnifiedAudit(U.TestCase):
 def test_discover_plugins(self):
  caps = {c.module: c for c in ct.discover_plugins()}
  for m in ("writehub.stylometry_v2", "writehub.voice_dna", "writehub.editorial_council"):
   self.assertTrue(m in caps and caps[m].loaded and caps[m].entrypoint == "run_plugin_audit", m)
 def test_clean_domains(self):
  for d, tx in (("novel_female", _fem()), ("overseas_en_copy", _en()), ("tech_security_report", _sec()), ("general_prose_biz", "Q4 readiness is 92% with 3 QA tickets in GitHub."), ("ecommerce_listing", "手工棉麻围巾，长度180cm，克重210g，冷水手洗。")):
   rep = au.run_unified_audit(tx, d); self.assertTrue(rep.passed, f"{d}: {rep.blocking_reasons}")
   self.assertTrue({"writehub.stylometry_v2", "writehub.voice_dna", "writehub.editorial_council"}.issubset({p["module"] for p in rep.plugins}))
class TestStylometryV2(U.TestCase):
 T, F, E, GT, IN, NI = U.TestCase.assertTrue, U.TestCase.assertFalse, U.TestCase.assertEqual, U.TestCase.assertGreater, U.TestCase.assertIn, U.TestCase.assertNotIn
 def test_protected_spans(self):
  res = s2.analyze_stylometry_v2("```python\n# seamlesly delve tapestry 不是A而是B 不是C而是D 不是E而是F\n```\n\n> 不是工作而是生活。并不是失败而是重来。与其说等待不如说逃避。\n\n她把茶杯放在桌角，转身关门。", "novel_female")
  self.E(res["metrics"]["contrast_cluster_count"], 0); self.T(res["passed"])
 def test_compound_de(self):
  self.E(s2.analyze_stylometry_v2("雪地很厚。原地站半晌看潮湿的地面，回工地旁。当地老住户指空地边土地说早年是林地，留余地，草地沙地尽头剩树。" * 4, "novel_female")["metrics"]["de_adverb_count"], 0)
 def test_rhythm_and_contrast(self):
  slop = "\n".join(["她站在窗边看着冷冷的街头。" for _ in range(16)]) + "\n这并不是普通告别，而是切断过去。那并不是沉默，而是隐忍。不是不想回头，而是明白无光。并非狠心，而是逼人。\n归根结底，或许人生总要学会独自前行，时间教会了我们沉默。"
  res = s2.analyze_stylometry_v2(slop, "novel_female", {"author_model": "claude"})
  self.T({"stylometry-flat-sentence-rhythm", "stylometry-contrast-symmetry-cluster", "qud-unearned-reflection-tail"}.issubset(_rids(res)))
  self.E((res["metrics"]["model_calibration"]["author_model"], res["diagnosis"]["diagnosis"]), ("claude", "A_REBUILD"))
 def test_single_contrast(self): self.NI("stylometry-contrast-symmetry-cluster", _rids(s2.analyze_stylometry_v2("钥匙不是老周送的，而是物业塞的。", "novel_female")))
 def test_en_cliches(self):
  rids = _rids(s2.analyze_stylometry_v2("We delve into a rich tapestry to elevate workflow seamlessly. It's not just software, it's a revolution. More than a tool, a testament to speed. " * 6, "overseas_en_copy", {"author_model": "gpt"}))
  self.IN("stylometry-en-ai-cliche", rids); self.IN("stylometry-en-contrast-cluster", rids)
  cl = s2.analyze_stylometry_v2(_sec(), "tech_security_report"); self.T(cl["passed"]); self.E(cl["findings"], [])
 def test_diag_tiers(self):
  for fds, met, exp in (([], {}, "PASS"), ([{"severity": "advisory"}], {}, "C_MICRO_EDIT"), ([{"severity": "review_required"}], {"sentence_count": 10, "sentence_cv": 0.45}, "B_PROTECT_VOICE_TRIM"), ([{"severity": "blocking"}], {"sentence_count": 12, "sentence_cv": 0.15, "uniform_length_runs": 3}, "A_REBUILD")):
   self.E(s2.classify_diagnosis(fds, met, "fiction_angst")["diagnosis"], exp)
 def test_modifiers_quantifiers(self):
  res = s2.analyze_stylometry_v2("那张在北方潮湿冬天里褪了色的旧塑料薄膜背后的铁皮通知书在桌上卷着边。她眼神透出一丝苦涩，指尖传来一抹冰凉，胸口涌上一缕失落，胃里泛起一阵酸意。" * 5, "novel_female", {"author_model": "deepseek"})
  self.GT(res["metrics"]["modifier_stacking_count"], 0); self.GT(res["metrics"]["nested_modifier_count"], 0)
  self.T({"stylometry-modifier-stacking", "stylometry-half-quantifier-cliche"}.issubset(_rids(res)))
  self.E(res["metrics"]["model_calibration"]["author_model"], "deepseek")
 def test_disyllabic_conjunctions(self):
  res = s2.analyze_stylometry_v2("我们开展讨论并实施改革。随后进行评估并加以落实。此外进行复盘并予以推广。因此应当推进项目。所以必须紧盯目标。然而现实并不轻松。换言之进度受阻。不仅如此团队还要加班。与此同时成本上升。总而言之必须加紧修复问题。" * 4, "wechat_article", {"author_model": "qwen"})
  self.T({"stylometry-disyllabic-padding", "stylometry-conjunction-stacking", "stylometry-flat-particle-deficit"}.issubset(_rids(res)))
  self.E(res["metrics"]["model_calibration"]["author_model"], "qwen")
 def test_en_passive_monotony(self):
  para = "The optimization was completed by ops. The validation was performed by automation. " * 5
  txt = "\n".join([f"The system module {i} guarantees validation of integration and stabilization." for i in range(8)]) + "\n" + para
  self.T({"qud-en-outline-monotony", "stylometry-en-passive-overload", "stylometry-en-nominalization-heavy"}.issubset(_rids(s2.analyze_stylometry_v2(txt, "overseas_en_copy", {"author_model": "gemini"}))))
 def test_spoken_exempt(self):
  res = s2.analyze_stylometry_v2("看好了！一拧松，二拔掉，三插紧。" * 10, "short_video_script"); self.T(res["passed"]); self.E(res["findings"], [])
class TestVoiceDNAAndSpanLock(U.TestCase):
 T, F, E, GT, IN = U.TestCase.assertTrue, U.TestCase.assertFalse, U.TestCase.assertEqual, U.TestCase.assertGreater, U.TestCase.assertIn
 def test_extract_voice(self):
  p = vd.extract_voice_dna([_fem()], profile_name="quiet_angst", domain_id="novel_female")
  self.E((p["profile_name"], p["sample_count"]), ("quiet_angst", 1))
  self.GT(p["sentence_mean"], 5.0); self.GT(p["dialogue_ratio"], 0.0); self.T(p["signature_terms"])
 def test_hard_anchors(self):
  orig = "看 https://example.org/docs 版本 v2.4.1 定价 ¥199。\n他说：“明早十点老地方见，别迟到。”\n编号 SKU-ALPHA-09 不变。"
  ok = vd.audit_voice_dna("看 https://example.org/docs 版 v2.4.1 价 ¥199。\n他道：“明早十点老地方见，别迟到。”\nSKU-ALPHA-09 无改。", "ecommerce_listing", original_text=orig, extra_anchors=("SKU-ALPHA-09",))
  self.T(ok["passed"]); self.E(ok["findings"], [])
  bad = vd.audit_voice_dna("看 https://example.org/other 版 v3.0.0 价 ¥99。\n他道：“改天再说，先这样。”\n编号已换。", "ecommerce_listing", original_text=orig, extra_anchors=("SKU-ALPHA-09",))
  self.F(bad["passed"]); self.T({"voice-dissolver-anchor-mutated", "voice-dissolver-quote-mutated"}.issubset(_rids(bad)))
 def test_voice_drift(self):
  prof = vd.extract_voice_dna(["她没把伞撑开，只是攥紧伞柄走在屋檐阴影里。地砖积水映出路灯淡淡的黄光。我数着台阶往下走，鞋跟踩在湿石阶上几乎没有声音。他也没有再追出来。"], profile_name="quiet_first_person", domain_id="novel_female")
  dr = "“天啊！快看这个爆炸消息！！！”\n“真的吗？！太厉害了吧！”\n“快点冲啊！绝对不能错过这次奇迹！一定要转发给所有人！”\n“太震撼了！你们都看见了吗？！”" * 2
  rep = vd.audit_voice_dna(dr, "novel_female", voice_profile=prof, max_drift=20.0)
  self.GT(rep["metrics"]["drift"]["drift_score"], 20.0); self.IN("voice-dna-cadence-drift", _rids(rep))
 def test_protected_span_kinds(self):
  kinds = {x["kind"] for x in vd.build_protected_spans("# Title\n\nCall `writehub audit` at https://example.dev/spec v1.2.0 ($49.00, 99.5%).\nShe said: \"Keep PROP-007 locked.\"\n```python\nprint(123)\n```\n", extra_anchors=("PROP-007",))}
  for k in ("heading", "inline_code", "url", "number_anchor", "quote", "fenced_code", "extra_anchor"):
   self.IN(k, kinds)
 def test_multi_sample(self):
  s1, s2x = "我把旧钥匙丢进铁皮盒锁好。外头起风了。", "我蹲门槛系鞋带没抬头。走廊灯闪了两下灭了。"
  self.E(vd.extract_voice_dna([s1, s2x], profile_name="q2", domain_id="novel_female")["sample_count"], 2)
  plug = vd.run_plugin_audit(s1, "novel_female", {"exemplars": [s1, s2x]})
  self.T(plug["passed"]); self.GT(plug["metrics"]["drift"]["voice_fit_score"], 75.0)
class TestEditorialCouncil(U.TestCase):
 T, F, E, GT = U.TestCase.assertTrue, U.TestCase.assertFalse, U.TestCase.assertEqual, U.TestCase.assertGreater
 def test_rubrics(self):
  for d in ("novel_female", "novel_male", "drama_vertical", "wechat_article", "overseas_en_copy", "tech_security_report"):
   r = ec.build_council_rubric(d); self.E((len(r["personas"]), len({p["id"] for p in r["personas"]})), (4, 4))
 def test_cold_read_panel(self):
  dr = _fem()
  pan = {"reviews": [{"persona": p, "score": s, "verdict": v, "quotes": [q], "weaknesses": ["w"]} for p, s, v, q in (("emotional_subtext_reader", 9.0, "PASS", "药在二格"), ("serial_retention_reader", 6.5, "REVISE", "啪嗒滴雨"), ("acoustic_cadence_editor", 8.5, "PASS", "抹平收据"), ("hostile_continuity_auditor", 8.2, "PASS", "七点零三"))]}
  rep = ec.validate_cold_read_panel(pan, dr); self.T(rep["passed"]); self.E(rep["quote_verified_count"], 4)
  self.T({"score_spread", "verdict_split"}.issubset({d["type"] for d in rep["disagreements"]}))
  bad = ec.validate_cold_read_panel({"reviews": [{"persona": "emotional_subtext_reader", "score": 9.5, "verdict": "PASS", "quotes": ["不存在"], "notes": "masterpiece"}, {"persona": "emotional_subtext_reader", "score": 9.0, "verdict": "PASS", "quotes": []}]}, dr)
  self.F(bad["passed"]); self.T({"council-insufficient-personas", "council-duplicate-persona", "hallucinated-review-quote", "council-empty-sycophancy"}.issubset(_rids(bad)))
 def test_eco_gate(self):
  self.E(ec.evaluate_eco_gate("agent-claude-1", "agent-claude-1")["findings"][0]["rule_id"], "eco-self-certification-forbidden")
  self.E(ec.evaluate_eco_gate("claude-opus", "claude-sonnet", require_cross_family=True)["findings"][0]["rule_id"], "eco-same-family-critic")
  c = ec.evaluate_eco_gate("gemini-writer", "claude-critic", orchestrator_id="gpt-orch", require_cross_family=True); self.T(c["passed"] and c["cross_family"])
 def test_need_tag_and_elo(self):
  d = "We achieved [NEED: P99] in Q3."
  s = ec.run_editorial_council(d, "overseas_en_copy", {"publish_gate": False})
  self.T(s["passed"]); self.E((len(s["need_tags"]), s["findings"][0]["severity"]), (1, "review_required"))
  st = ec.run_editorial_council(d, "overseas_en_copy", {"publish_gate": True})
  self.F(st["passed"]); self.E(st["findings"][0]["severity"], "blocking")
  elo = ec.rank_candidates_elo([{"a": "v2", "b": "v1", "winner": "a"}, {"a": "v2", "b": "v3", "winner": "a"}, {"a": "v1", "b": "v3", "winner": "draw"}])
  self.E(elo[0]["candidate_id"], "v2"); self.GT(elo[0]["rating"], elo[1]["rating"])
 def test_elo_upset(self):
  rt = {r["candidate_id"]: r for r in ec.rank_candidates_elo([{"a": "strong", "b": "underdog", "winner": "a"}, {"a": "strong", "b": "underdog", "winner": "a"}, {"a": "underdog", "b": "strong", "score_a": 9.2, "score_b": 7.5}])}
  self.E((rt["strong"]["wins"], rt["underdog"]["wins"], sum(r["rating"] for r in rt.values())), (2, 1, 3000.0))
 def test_diag_branches(self):
  self.E(ec.diagnose_revision_tier([], {})["diagnosis"], "PASS")
  self.E(ec.diagnose_revision_tier([{"severity": "advisory"}], {})["diagnosis"], "C_MICRO_EDIT")
  self.E(ec.diagnose_revision_tier([{"severity": "blocking"}], {"disagreements_count": 1, "need_tags_count": 0})["diagnosis"], "A_REBUILD")
 def test_council_plugin_eco(self):
  res = ec.run_plugin_audit(_fem(), "novel_female", {"producer_id": "gemini-writer", "critic_id": "gemini-critic", "require_cross_family": True})
  self.F(res["passed"]); self.E(res["findings"][0]["rule_id"], "eco-same-family-critic")
class TestRulePacksAndSanitization(U.TestCase):
 T, F, E, NI = U.TestCase.assertTrue, U.TestCase.assertFalse, U.TestCase.assertEqual, U.TestCase.assertNotIn
 def test_female_literary_packs(self):
  rep = re_.lint_text("他薄唇轻启，猩红着眼眶说道，其实她心里早明白这一场相遇教会了她归根结底，我们都在打转。", "novel_female", packs_dir=ROOT / "packs")
  self.F(rep.passed); self.T({"female-subtext-over-explain", "female-ceo-melodrama-cliche", "lit-reflection-tail-filler"}.issubset(_frids(rep)))
  cl = re_.lint_text(_sec(), "tech_security_report", packs_dir=ROOT / "packs"); self.T(cl.passed); self.E(cl.findings, [])
 def test_literary_translationese_pack(self):
  self.T({"lit-translationese-connective", "lit-passive-noun-bloat"}.issubset(_frids(re_.lint_text("一种难以言喻的孤独涌上心头，空气仿佛凝固了。沟通的缺失导致了误解，冷漠的存在使得两人越走越远。" * 2, "novel_female", packs_dir=ROOT / "packs"))))
 def test_exempt_registers(self):
  rids = _frids(re_.lint_text("空气仿佛凝固了，薄唇轻启，其实归根结底都在告别。", "general_prose_biz", packs_dir=ROOT / "packs", extra_packs=("literary_editorial", "novel_female")))
  self.NI("female-ceo-melodrama-cliche", rids); self.NI("lit-reflection-tail-filler", rids)
 def test_sanitization_and_no_middot(self):
  res = sa.audit_repo_sanitization(ROOT); self.T(res["passed"], res["findings"])
  for rel in ("writehub/stylometry_v2.py", "writehub/voice_dna.py", "writehub/editorial_council.py", "packs/novel_female.json", "packs/literary_editorial.json", "tests/test_stylometry_voice_council.py"):
   self.NI("\u00b7", _rd(rel), rel)
if __name__ == "__main__":
 U.main()
