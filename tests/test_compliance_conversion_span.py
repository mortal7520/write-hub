"""Unit tests for Track 08 compliance_guard, conversion_engine, span_lock, script_bridge, and blueprints."""
from __future__ import annotations
import sys, unittest as U, zipfile
from pathlib import Path
_R = Path(__file__).resolve().parent.parent
if str(_R) not in sys.path:
 sys.path.insert(0, str(_R))
from writehub import auditor as au
from writehub.blueprints import compile_writing_brief as cwb
from writehub.compliance_guard import check_compliance as cc
from writehub.contracts import discover_plugins as dp
from writehub.conversion_engine import classify_hook_type as cht, evaluate_three_question_gate as tqg, extract_need_unlocks as enu, scan_material_density as smd, score_conversion as sc
from writehub.rule_engine import lint_text as lt
from writehub.sanitize_audit import audit_repo_sanitization as ars
from writehub.script_bridge import detect_script_leak_in_prose as dsl, lint_script_bridge as lsb
from writehub.span_lock import SpanAlreadyEditedError as SE, SpanEdit as SP, reconcile_agent_proposals as rap, reconcile_span_edits as rse, resolve_matched_span as rms, validate_editor_category as vec
_ids = lambda d: {f["rule_id"] for f in d["findings"]}
def _rd(r):
 p = _R / r
 if p.is_file():
  return p.read_text("utf-8")
 with zipfile.ZipFile(_R / "writehub" / "plugins.pyz", "r") as z:
  return z.read(r).decode("utf-8")
class ComplianceConversionSpanTests(U.TestCase):
 T, F, E, GE, IN = U.TestCase.assertTrue, U.TestCase.assertFalse, U.TestCase.assertEqual, U.TestCase.assertGreaterEqual, U.TestCase.assertIn
 def test_01_compliance_catches(self):
  r = cc("全网最低价！加V联系拿资料，内部文案草稿请勿外传。", "ecommerce_listing")
  self.F(r["passed"]); self.T({"adlaw-absolute-claim", "platform-homophone-diversion", "internal-draft-qa-leak"}.issubset(_ids(r)))
 def test_02_compliance_clean(self):
  self.T(cc("含 6 个脚本与 2 份模板，Win11 验证通过，拍下发网盘链接。", "ecommerce_listing")["passed"])
  self.T(cc("店主冷笑一声，吹嘘自己手里的是全网最低的旧货。", "novel_male")["passed"])
 def test_03_conversion_swap(self):
  r = sc("[特写日志 | 3s | 别再用正则硬洗了]\n[跑分 | 8s | 12 模块拆独立门禁耗时 1.4s]\n", "short_video_script")
  self.T(r["passed"]); self.assertGreater(r["pacing"]["estimated_duration_sec"], 0.0)
  self.T({"cro-swap-test-generic", "cro-missing-concrete-proof"}.issubset(_ids(sc("专为现代团队打造的一站式解决方案，让效率质的飞跃。", "overseas_en_copy"))))
 def test_04_span_lock_overlap(self):
  s = "Alpha Beta Gamma Delta"; ok = rse(s, [SP("e1", "structural", 0, 5, "One"), SP("e2", "line_editor", 11, 16, "Three")])
  self.T(ok["passed"]); self.E(ok["text"], "One Beta Three Delta")
  with self.assertRaises(SE): rse(s, [SP("e1", "structural", 0, 8, "A"), SP("e2", "line_editor", 5, 11, "B")])
  with self.assertRaises(SE): rse(s, [SP("e3", "line_editor", 6, 10, "M")], protected_spans=[{"start": 5, "end": 12, "kind": "voice_anchor"}])
 def test_05_script_bridge_cues(self):
  rb = lsb("【第1场】\n她内心涌起一阵难以言说的复杂情绪，这一刻仿佛成了命运的拐点。\n林川：一切都结束了。", "drama_vertical")
  self.F(rb["passed"]); self.IN("script-unfilmable-interiority", _ids(rb))
  rg = lsb("△ 咖啡杯在桌角磕出轻响，纸质发票推到屏前。\n林川：签字前先核三条差额。\n△ 对方手指停在笔帽上。\n", "drama_vertical")
  self.T(rg["passed"]); self.E(rg["metrics"]["action_cues"], 2)
 def test_06_packs_blueprints(self):
  self.F(lt("I hope this email finds you well. Please do not hesitate to reach out.", "general_prose_biz", extra_packs=("everyday_writing",)).passed)
  br = cwb("Write GitHub README for 0-dep CLI with 52 tests.", domain_id="overseas_en_copy", evidence_text="Python 3.10+, 0 deps, 52 tests in 0.4s.")
  self.E(br["domain_id"], "overseas_en_copy"); self.GE(br["locked_evidence_count"], 2); self.T(len(br["structural_beats"]) >= 3)
 def test_07_track08_plugins(self):
  caps = {c.module: c for c in dp()}
  for m in ("writehub.compliance_guard", "writehub.conversion_engine", "writehub.span_lock", "writehub.script_bridge"):
   self.IN(m, caps); self.T(caps[m].loaded, caps[m].error)
 def test_08_compliance_extra(self):
  r = cc("微 X 联系拿福利，保证消炎杀菌、月入十万，点击一键三连。", "xhs_cards")
  self.F(r["passed"]); self.T({"platform-homophone-diversion", "adlaw-medical-cosmetic-claim", "adlaw-financial-inducement", "platform-engagement-bait"}.issubset(_ids(r)))
  rf = cc("他拿起纸条，写着：内部文案草稿请勿外传。", "novel_female"); self.F(rf["passed"]); self.IN("internal-draft-qa-leak", _ids(rf))
  ro = cc("Check retired-sample-token now.", "drama_vertical", {"overlay": {"blacklist_rules": [{"id": "retired-kit", "reason": "retired", "patterns": ["retired-sample-token"]}]}, "require_aigc_disclosure": True})
  self.F(ro["passed"]); self.T({"overlay-blacklist:retired-kit", "aigc-disclosure-missing"}.issubset(_ids(ro)))
 def test_09_conversion_taxonomy(self):
  for q, h in (("为什么写了200行别人不卡？", "WHY"), ("如果放进发布门禁会怎样？", "WHAT_IF"), ("三步学会结构化排版", "HOW")):
   self.E(cht(q), h)
  self.GE(smd("以前常踩坑返工，现在实测从 12 秒降到 2.4 秒，唯一标准看日志。")["hit_count"], 4)
  self.E(tqg("包含 6 个 Python 脚本与配置模板，耗时 1.2 秒。", swap_hits=0, has_proof=True)["score_out_of_3"], 3)
  nd = enu("本方案转化率提升 380% 并且满意度顶峰。"); self.E(len(nd), 1); self.IN("[NEED:", nd[0]["need_tag"])
  self.T({"spoken-beat-over-12s", "spoken-thin-material"}.issubset(_ids(sc("[特写镜头 | 15s | " + "测" * 58 + "]\n" + "空泛总结测试素材稀疏。" * 5, "short_video_script"))))
  self.T({"xhs-slide-over-55-chars", "xhs-hashtag-overload"}.issubset(_ids(sc("短标\n---\n" + "卡片字数超限测试" * 8 + "\n---\n#a #b #c #d #e #f #g #h #i", "xhs_cards"))))
  self.IN("ecom-hero-image-text-overlong", _ids(sc("[主图1] 超过十四个汉字的冗长封面主图标题测试预警\n包含 4 个脚本，适合本地测试。", "ecommerce_listing")))
 def test_10_span_lock_proposals(self):
  src = "Fast local tool cuts review time. Second claim repeats Fast local tool."
  s, e = rms(src, "Fast local tool", occurrence=2); self.assertGreater(s, 10); self.E(src[s:e], "Fast local tool")
  with self.assertRaises(ValueError):
   rms(src, "Fast local tool", strict_unique=True)
  self.E((vec("structural", "cta_cadence"), vec("structural", "tone_drift")), ("cta_cadence", "uncategorized"))
  mg = rap(src, [{"edit_id": "s1", "editor": "structural", "category": "hook_placement", "matched_text": "cuts review time", "replacement": "cuts manual QA time"}, {"edit_id": "l1", "editor": "line_editor", "category": "readability", "matched_text": "Second claim", "replacement": "Next point"}])
  self.T(mg["passed"]); self.IN("cuts manual QA time", mg["text"]); self.IN("Next point", mg["text"])
  cf = rap(src, [{"edit_id": "s2", "editor": "structural", "matched_text": "cuts review time", "replacement": "A"}, {"edit_id": "l2", "editor": "line_editor", "matched_text": "review time", "replacement": "B"}], raise_on_conflict=False)
  self.F(cf["passed"]); self.E(len(cf["cross_agent_overlaps"]), 1)
 def test_11_script_bridge_canon(self):
  m1 = {"enforced_target_substyle": "female_high_tension_photoreal", "adaptation_constraints": {"prop_locks": [{"prop_id": "P1", "name": "Key", "active_from_unit": 1, "forbidden_materials": ["金钥匙"]}], "injury_locks": [{"char_id": "lead", "name": "H", "injuries": [{"body_part": "palm", "onset_unit": 2, "active_until_unit": 4, "forbidden_body_parts": ["右手背烫伤"]}]}], "knowledge_guards": [{"fact_id": "F1", "reveal_floor_unit": 4, "forbidden_premature_leak_patterns": ["2018档案编号"]}]}}
  r = lsb("[视觉 | 2s | 超出四点二字每秒的语速限制测试超长台词句]\n△ 清晨阳光照进来，她拿着金钥匙摸着右手背烫伤看到2018档案编号。\n反派：跪下叫一声战神归来！\n", "drama_vertical", {"canon_manifest": m1, "source_unit": 2})
  self.F(r["passed"]); self.T({"script-passive-opening", "script-pacing-over-4.2-cps", "script-canon-prop-drift", "script-canon-injury-drift", "script-canon-premature-leak", "script-substyle-firewall-breach"}.issubset(_ids(r)))
  self.E(len(dsl("她推门走出去，LOCK-CHAR-LEAD [SFX] 忽然响了。")), 2)
  m2 = {"enforced_target_substyle": "female_high_tension_photoreal", "locked_props": [{"prop_id": "P2", "name": "Bell", "active_from_unit": 1, "forbidden_materials": ["塑料哨"]}], "locked_characters": {"lead": {"name": "H", "injuries": [{"body_part": "eye", "onset_unit": 5, "active_until_unit": 5, "forbidden_body_parts": ["左眼纱布"]}]}}, "knowledge_floors": [{"fact_id": "F2", "reveal_floor_unit": 8, "forbidden_premature_leak_patterns": ["隐秘底牌揭示"]}]}
  self.T({"script-canon-prop-drift", "script-canon-injury-drift", "script-canon-premature-leak"}.issubset(_ids(lsb("△ 她低头吹响塑料哨，抬起左眼纱布并提起隐秘底牌揭示。\n台词：继续。", "drama_vertical", {"canon_manifest": m2, "source_unit": 5}))))
 def test_12_audit_and_sanitization(self):
  rep = au.run_unified_audit("包含 8 个 Python 脚本和 3 套本地模板，已在 Windows 11 验证，拍下后按平台规则发送。", "ecommerce_listing")
  self.T(rep.passed, rep.blocking_reasons); mods = {p["module"] for p in rep.plugins}
  for m in ("writehub.compliance_guard", "writehub.conversion_engine", "writehub.span_lock", "writehub.script_bridge"):
   self.IN(m, mods)
  san = ars(_R); self.T(san["passed"], san["findings"])
  for r in ("writehub/compliance_guard.py", "writehub/conversion_engine.py", "writehub/span_lock.py", "writehub/script_bridge.py", "packs/ad_law_cn.json", "packs/conversion_cro.json", "packs/drama_vertical.json", "packs/short_video_spoken.json", "tests/test_compliance_conversion_span.py"):
   t = _rd(r); self.assertNotIn("\u00b7", t, r); self.assertNotIn("\u30fb", t, r)
if __name__ == "__main__":
 U.main()
