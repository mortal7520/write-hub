"""9:16 vertical script linter & CanonIR bridge."""

from __future__ import annotations
import re
from typing import Any, Dict, List, Mapping, Optional, Sequence
from ..kernel.contracts import SCHEMA_VERSION
from ..kernel.fast_core import HANZI_RE, get_ir, mk_fnd

MODULE_MANIFEST = {
    "id": "script_bridge",
    "slot": "plugin",
    "version": "4.0.0",
    "capabilities": ['script_bridge:lint', 'script_bridge:audit'],
    "uses_slots": [],
    "fallback": "skip_in_audit",
}

_ACTION_CUE_RE = re.compile(r"(?:△|\[(?:Visual|画面|特写|近景|中景|镜头)[^\]]*\])")
_OS_LINE_RE = re.compile(r"(?:^\[?(?:OS|VO|画外音|旁白)\]?[：:]|\((?:OS|VO)\))", re.I | re.M)
_DIALOGUE_LINE_RE = re.compile(r"^[\u4e00-\u9fffA-Za-z0-9_]{1,12}[：:]\s*.+$", re.M)
_BRACKET_SHOT_RE = re.compile(r"^\[[^|\]]+\|\s*(\d+(?:\.\d+)?)s?\s*\|\s*([^\]]+)\]$")
_UNFILMABLE_PROSE_RE = re.compile(r"(?:他心里不禁|她心中涌起|难以言说的复杂情绪|这一刻仿佛|命运似乎在此刻|内心的挣扎无人知晓|他心想|她心想)")
_PASSIVE_OPENING_RE = re.compile(r"(?:清晨阳光照进|早晨起床洗漱|他缓缓睁开眼睛|大家好欢迎来到|今天我们来聊一聊)")
_FEMALE_SUBSTYLE_BANNED_RE = re.compile(r"(?:跪下叫|十万大军|战神归来|区区一个|天凉王破|女人你在玩火)")
_SCRIPT_LEAK_IN_PROSE_RE = re.compile(r"(?:\bLOCK-(?:CHAR|LOOK|PROP)-[A-Z0-9_-]+\b|\[(?:OS|VO|SFX|BGM|CUT|SHOT)\]|【听觉三拍|△\s*(?:特写|近景|推镜))")
def detect_script_leak_in_prose(text: str) -> List[Dict[str, Any]]:
    ir = get_ir(text)
    return [mk_fnd("prose-script-tag-leak", "blocking", ir.line_at(m.start(), "raw"), f"Audiovisual script marker '{m.group(0)}' leaked into prose.", m.group(0)) for m in _SCRIPT_LEAK_IN_PROSE_RE.finditer(text)]
def _iter_manifest_prop_locks(manifest: Mapping[str, Any]) -> Sequence[Mapping[str, Any]]:
    ac = manifest.get("adaptation_constraints")
    if isinstance(ac, Mapping) and isinstance(ac.get("prop_locks"), Sequence):
        return ac["prop_locks"]
    props = manifest.get("props") or manifest.get("locked_props") or ()
    return props if isinstance(props, Sequence) else ()
def _iter_manifest_injury_locks(manifest: Mapping[str, Any]) -> List[Dict[str, Any]]:
    ac = manifest.get("adaptation_constraints")
    if isinstance(ac, Mapping) and isinstance(ac.get("injury_locks"), Sequence):
        return [dict(x) for x in ac["injury_locks"] if isinstance(x, Mapping)]
    chars = manifest.get("characters") or manifest.get("locked_characters") or {}
    return [{"char_id": cid, "name": info.get("name", cid), "injuries": info["injuries"]} for cid, info in chars.items() if isinstance(info, Mapping) and info.get("injuries")] if isinstance(chars, Mapping) else []
def _iter_manifest_knowledge_guards(manifest: Mapping[str, Any]) -> Sequence[Mapping[str, Any]]:
    ac = manifest.get("adaptation_constraints")
    if isinstance(ac, Mapping) and isinstance(ac.get("knowledge_guards"), Sequence):
        return ac["knowledge_guards"]
    kl = manifest.get("knowledge_ledger") or manifest.get("knowledge_floors") or ()
    return kl if isinstance(kl, Sequence) else ()
def lint_script_bridge(text: str, domain_id: str = "drama_vertical", context: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    ctx = dict(context or {})
    if domain_id not in ("drama_vertical", "short_video_script", "screenplay_stage"):
        return {"plugin": "script_bridge", "schema_version": SCHEMA_VERSION, "domain_id": domain_id, "skipped": True, "passed": True, "findings": [], "metrics": {"skipped_for_domain": True}}
    ir, raw_lines, findings = get_ir(text, ctx), text.splitlines(), []
    lines = [ln.strip() for ln in raw_lines if ln.strip() and not ln.strip().startswith("#")]
    content_lines = [ln for ln in lines if not re.match(r"^(?:\[?(?:人物|场景)\]?|【第\d+场】)", ln)]
    action_cues = sum(1 for ln in lines if _ACTION_CUE_RE.search(ln))
    os_lines = sum(1 for ln in lines if _OS_LINE_RE.search(ln))
    dialogue_lines = sum(1 for ln in lines if _DIALOGUE_LINE_RE.match(ln))
    os_ratio = round(os_lines / max(1, len(lines)), 3)
    for m in _UNFILMABLE_PROSE_RE.finditer(text):
        findings.append(mk_fnd("script-unfilmable-interiority", "blocking", ir.line_at(m.start(), "raw"), f"Unfilmable novel interiority '{m.group(0)}' inside audiovisual script.", m.group(0), "Replace inner thoughts with visible props, action cues, or crisp dialogue."))
    if (m_open := _PASSIVE_OPENING_RE.search("\n".join(content_lines[:2]))):
        findings.append(mk_fnd("script-passive-opening", "review_required", 1, f"Slow passive opening '{m_open.group(0)}' burns 0-3s hook.", m_open.group(0), "Open mid-conflict with visible anomaly or pointed confrontation."))
    if len(lines) >= 4 and action_cues == 0 and domain_id == "drama_vertical":
        findings.append(mk_fnd("script-missing-shootable-cues", "review_required", 1, "Vertical drama script contains zero shootable action/camera cues.", lines[0][:40] if lines else "", "Add visible micro-acting cues alongside dialogue."))
    if os_ratio > 0.30 and len(lines) >= 4:
        findings.append(mk_fnd("script-os-voiceover-overload", "review_required", 1, f"Voiceover/OS ratio {os_ratio:.0%} exceeds 30% ceiling.", "", "Convert voiceovers into on-screen conflict or prop reveals."))
    for idx, raw in enumerate(raw_lines, start=1):
        s = raw.strip()
        if _DIALOGUE_LINE_RE.match(s) and (hz := len(HANZI_RE.findall(s.split(":", 1)[-1].split("：", 1)[-1]))) > 42:
            findings.append(mk_fnd("script-turn-over-42-hanzi", "review_required", idx, f"Single spoken turn ({hz} Hanzi) exceeds 10s pacing ceiling.", s[:40], "Split long speech into reactive turns."))
        if (bm := _BRACKET_SHOT_RE.match(s)) and (sec := float(bm.group(1))) > 0 and (hz := len(HANZI_RE.findall(bm.group(2)))) / sec > 4.2:
            findings.append(mk_fnd("script-pacing-over-4.2-cps", "review_required", idx, f"Spoken beat pacing {hz}/{sec}s ({hz / sec:.1f}/s) exceeds 4.2 Hanzi/s.", s[:48], "Tighten wording or extend visual beat."))
    manifest, src_u = ctx.get("canon_manifest"), ctx.get("source_unit")
    substyle = str(ctx.get("substyle") or (manifest.get("enforced_target_substyle") if isinstance(manifest, Mapping) else "") or "").strip()
    if isinstance(manifest, Mapping):
        for prop in _iter_manifest_prop_locks(manifest):
            if src_u is not None and int(src_u) < int(prop.get("active_from_unit", 1)):
                continue
            for bm in prop.get("forbidden_materials", ()):
                if (bms := str(bm).strip()) and bms in text:
                    findings.append(mk_fnd("script-canon-prop-drift", "blocking", 1, f"Script violated read-only CanonIR prop lock '{bms}'.", bms, "Match authoritative CanonIR prop material."))
        for il in _iter_manifest_injury_locks(manifest):
            cn = str(il.get("name", il.get("char_id", "")))
            for inj in il.get("injuries", ()):
                if isinstance(inj, Mapping) and (src_u is None or int(inj.get("onset_unit", 1)) <= int(src_u) <= int(inj.get("active_until_unit", 9999))):
                    for bp in inj.get("forbidden_body_parts", ()):
                        if (bps := str(bp).strip()) and bps in text:
                            findings.append(mk_fnd("script-canon-injury-drift", "blocking", 1, f"{cn} injury lock violated by '{bps}'.", bps, "Align injured limb across scenes."))
        for fact in _iter_manifest_knowledge_guards(manifest):
            if src_u is None or int(src_u) < int(fact.get("reveal_floor_unit", 9999)):
                for p in fact.get("forbidden_premature_leak_patterns", ()):
                    if (ps := str(p).strip()) and re.search(ps, text):
                        findings.append(mk_fnd("script-canon-premature-leak", "blocking", 1, f"Knowledge guard '{fact.get('fact_id', '')}' leaked early.", ps, "Hold reveal until floor unit."))
    if substyle == "female_high_tension_photoreal":
        for m in _FEMALE_SUBSTYLE_BANNED_RE.finditer(text):
            findings.append(mk_fnd("script-substyle-firewall-breach", "blocking", ir.line_at(m.start(), "raw"), f"Target substyle forbids cliché '{m.group(0)}'.", m.group(0), "Use cool concrete subtext."))
    return {"plugin": "script_bridge", "schema_version": SCHEMA_VERSION, "domain_id": domain_id, "skipped": False, "passed": not any(f["severity"] == "blocking" for f in findings), "findings": findings, "metrics": {"line_count": len(lines), "action_cues": action_cues, "dialogue_lines": dialogue_lines, "os_ratio": os_ratio, "enforced_substyle": substyle}}
audit_vertical_script = lint_script_bridge
def run_plugin_audit(text: str, domain_id: str, context: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    return lint_script_bridge(text, domain_id=domain_id, context=context)
