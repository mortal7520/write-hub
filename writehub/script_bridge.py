"""Vertical 9:16 audiovisual script linter and unidirectional CanonIR handoff verifier."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Mapping, Optional, Sequence

from .contracts import SCHEMA_VERSION

_HANZI_RE = re.compile(r"[\u4e00-\u9fff]")
_ACTION_CUE_RE = re.compile(r"(?:△|\[(?:Visual|画面|特写|近景|中景|镜头)[^\]]*\])")
_OS_LINE_RE = re.compile(r"(?:^\[?(?:OS|VO|画外音|旁白)\]?[：:]|\((?:OS|VO)\))", re.IGNORECASE | re.MULTILINE)
_DIALOGUE_LINE_RE = re.compile(r"^[\u4e00-\u9fffA-Za-z0-9_]{1,12}[：:]\s*.+$", re.MULTILINE)
_BRACKET_SHOT_RE = re.compile(r"^\[[^|\]]+\|\s*(\d+(?:\.\d+)?)s?\s*\|\s*([^\]]+)\]$")
_UNFILMABLE_PROSE_RE = re.compile(
    r"(?:他心里不禁|她心中涌起|难以言说的复杂情绪|这一刻仿佛|命运似乎在此刻|内心的挣扎无人知晓|他心想|她心想)"
)
_PASSIVE_OPENING_RE = re.compile(
    r"(?:清晨阳光照进|早晨起床洗漱|他缓缓睁开眼睛|大家好欢迎来到|今天我们来聊一聊)"
)
_FEMALE_SUBSTYLE_BANNED_RE = re.compile(r"(?:跪下叫|十万大军|战神归来|区区一个|天凉王破|女人你在玩火)")
_SCRIPT_LEAK_IN_PROSE_RE = re.compile(
    r"(?:\bLOCK-(?:CHAR|LOOK|PROP)-[A-Z0-9_-]+\b|\[(?:OS|VO|SFX|BGM|CUT|SHOT)\]|【听觉三拍|△\s*(?:特写|近景|推镜))"
)


def detect_script_leak_in_prose(text: str) -> List[Dict[str, Any]]:
    """Detect audiovisual script tags or lock IDs accidentally leaking back into pure prose."""
    hits: List[Dict[str, Any]] = []
    for m in _SCRIPT_LEAK_IN_PROSE_RE.finditer(text):
        hits.append(
            {
                "rule_id": "prose-script-tag-leak",
                "severity": "blocking",
                "line": text[: m.start()].count("\n") + 1,
                "excerpt": m.group(0),
                "message": f"Audiovisual script marker '{m.group(0)}' leaked into prose manuscript.",
            }
        )
    return hits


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
    out: List[Dict[str, Any]] = []
    if isinstance(chars, Mapping):
        for cid, info in chars.items():
            if isinstance(info, Mapping) and info.get("injuries"):
                out.append({"char_id": cid, "name": info.get("name", cid), "injuries": info["injuries"]})
    return out


def _iter_manifest_knowledge_guards(manifest: Mapping[str, Any]) -> Sequence[Mapping[str, Any]]:
    ac = manifest.get("adaptation_constraints")
    if isinstance(ac, Mapping) and isinstance(ac.get("knowledge_guards"), Sequence):
        return ac["knowledge_guards"]
    kl = manifest.get("knowledge_ledger") or manifest.get("knowledge_floors") or ()
    return kl if isinstance(kl, Sequence) else ()


def lint_script_bridge(
    text: str,
    domain_id: str = "drama_vertical",
    context: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    """Validate 9:16 vertical audiovisual scripts and unidirectional CanonIR manifest constraints."""
    ctx = dict(context or {})
    findings: List[Dict[str, Any]] = []

    if domain_id not in ("drama_vertical", "short_video_script"):
        return {
            "plugin": "script_bridge",
            "schema_version": SCHEMA_VERSION,
            "domain_id": domain_id,
            "skipped": True,
            "passed": True,
            "findings": [],
            "metrics": {"skipped_for_domain": True},
        }

    raw_lines = text.splitlines()
    lines = [ln.strip() for ln in raw_lines if ln.strip() and not ln.strip().startswith("#")]
    content_lines = [ln for ln in lines if not re.match(r"^(?:\[?(?:人物|场景)\]?|【第\d+场】)", ln)]

    action_cues = sum(1 for ln in lines if _ACTION_CUE_RE.search(ln))
    os_lines = sum(1 for ln in lines if _OS_LINE_RE.search(ln))
    dialogue_lines = sum(1 for ln in lines if _DIALOGUE_LINE_RE.match(ln))
    os_ratio = round(os_lines / max(1, len(lines)), 3)

    for m in _UNFILMABLE_PROSE_RE.finditer(text):
        line_no = text[: m.start()].count("\n") + 1
        findings.append(
            {
                "rule_id": "script-unfilmable-interiority",
                "severity": "blocking",
                "line": line_no,
                "message": f"Unfilmable novel interiority '{m.group(0)}' inside audiovisual script.",
                "excerpt": m.group(0),
                "suggestion": "Replace inner thoughts with visible props, action cues, or crisp dialogue.",
            }
        )

    # First-3-second active cold hook check across opening 2 content lines
    opening_window = "\n".join(content_lines[:2])
    m_open = _PASSIVE_OPENING_RE.search(opening_window)
    if m_open:
        findings.append(
            {
                "rule_id": "script-passive-opening",
                "severity": "review_required",
                "line": 1,
                "message": f"Slow passive opening '{m_open.group(0)}' burns the critical 3-second scroll window.",
                "excerpt": m_open.group(0),
                "suggestion": "Open mid-conflict with visible anomaly, ticking deadline, or pointed confrontation.",
            }
        )

    if len(lines) >= 4 and action_cues == 0 and domain_id == "drama_vertical":
        findings.append(
            {
                "rule_id": "script-missing-shootable-cues",
                "severity": "review_required",
                "line": 1,
                "message": "Vertical drama script contains zero shootable action/camera cues.",
                "excerpt": lines[0][:40] if lines else "",
                "suggestion": "Add concrete visual micro-acting lines before or alongside spoken dialogue.",
            }
        )

    if os_ratio > 0.30 and len(lines) >= 4:
        findings.append(
            {
                "rule_id": "script-os-voiceover-overload",
                "severity": "review_required",
                "line": 1,
                "message": f"Voiceover/OS ratio {os_ratio:.0%} exceeds 30% ceiling for visual vertical pacing.",
                "excerpt": "",
                "suggestion": "Convert narration voiceovers into on-screen character conflict or prop reveals.",
            }
        )

    # Dialogue length & timed [Visual | Ns | Spoken] <= 4.2 Hanzi/sec shot pacing audit
    for idx, raw in enumerate(raw_lines, start=1):
        s = raw.strip()
        if _DIALOGUE_LINE_RE.match(s):
            spoken_part = s.split(":", 1)[-1].split("：", 1)[-1]
            hz = len(_HANZI_RE.findall(spoken_part))
            if hz > 42:
                findings.append(
                    {
                        "rule_id": "script-turn-over-42-hanzi",
                        "severity": "review_required",
                        "line": idx,
                        "message": f"Single spoken turn ({hz} Hanzi) exceeds 10s spoken pacing ceiling.",
                        "excerpt": s[:40],
                        "suggestion": "Split long speech into reactive turns interrupted by visual reaction shots.",
                    }
                )
        bm = _BRACKET_SHOT_RE.match(s)
        if bm:
            sec = float(bm.group(1))
            hz = len(_HANZI_RE.findall(bm.group(2)))
            if sec > 0 and hz / sec > 4.2:
                findings.append(
                    {
                        "rule_id": "script-pacing-over-4.2-cps",
                        "severity": "review_required",
                        "line": idx,
                        "message": f"Spoken beat pacing {hz} Hanzi in {sec}s ({hz / sec:.2f}/s) exceeds 4.2 chars/sec cap.",
                        "excerpt": s[:48],
                        "suggestion": "Tighten spoken words or extend shot duration cleanly.",
                    }
                )

    # Full unidirectional CanonIR v1 / handoff-manifest integrity checks (prop, injury, reveal floor, substyle)
    manifest = ctx.get("canon_manifest")
    source_unit = ctx.get("source_unit")
    substyle = str(ctx.get("substyle") or "").strip()
    if isinstance(manifest, Mapping):
        if not substyle:
            substyle = str(manifest.get("enforced_target_substyle") or "").strip()

        for prop in _iter_manifest_prop_locks(manifest):
            if source_unit is not None and int(source_unit) < int(prop.get("active_from_unit", 1)):
                continue
            for bad_mat in prop.get("forbidden_materials", ()):
                bm = str(bad_mat).strip()
                if bm and bm in text:
                    findings.append(
                        {
                            "rule_id": "script-canon-prop-drift",
                            "severity": "blocking",
                            "line": 1,
                            "message": f"Script violated read-only canon prop material lock '{bm}'.",
                            "excerpt": bm,
                            "suggestion": "Align adapted prop description with source CanonIR material.",
                        }
                    )

        for ilock in _iter_manifest_injury_locks(manifest):
            cname = str(ilock.get("name", ilock.get("char_id", "")))
            for inj in ilock.get("injuries", ()):
                if not isinstance(inj, Mapping):
                    continue
                if source_unit is not None:
                    onset = int(inj.get("onset_unit", 1))
                    until = int(inj.get("active_until_unit", 9999))
                    if not (onset <= int(source_unit) <= until):
                        continue
                for bad_part in inj.get("forbidden_body_parts", ()):
                    bp = str(bad_part).strip()
                    if bp and bp in text:
                        findings.append(
                            {
                                "rule_id": "script-canon-injury-drift",
                                "severity": "blocking",
                                "line": 1,
                                "message": f"Character {cname} injury lock '{inj.get('body_part', '')}' violated by '{bp}'.",
                                "excerpt": bp,
                                "suggestion": "Keep injury location faithful to upstream CanonIR timeline.",
                            }
                        )

        for fact in _iter_manifest_knowledge_guards(manifest):
            floor_u = int(fact.get("reveal_floor_unit", 9999))
            if source_unit is None or int(source_unit) < floor_u:
                for pat in fact.get("forbidden_premature_leak_patterns", ()):
                    p_str = str(pat).strip()
                    if p_str and re.search(p_str, text):
                        findings.append(
                            {
                                "rule_id": "script-canon-premature-leak",
                                "severity": "blocking",
                                "line": 1,
                                "message": f"Knowledge guard '{fact.get('fact_id', '')}' leaked before reveal floor unit {floor_u}.",
                                "excerpt": p_str,
                                "suggestion": "Withhold premature revelation until the designated payoff episode.",
                            }
                        )

    if substyle == "female_high_tension_photoreal":
        for m in _FEMALE_SUBSTYLE_BANNED_RE.finditer(text):
            findings.append(
                {
                    "rule_id": "script-substyle-firewall-breach",
                    "severity": "blocking",
                    "line": text[: m.start()].count("\n") + 1,
                    "message": f"Substyle firewall forbids male slap-face trope '{m.group(0)}' inside female photoreal track.",
                    "excerpt": m.group(0),
                    "suggestion": "Replace melodramatic slogan with restrained subtext and prop action.",
                }
            )

    blocking_count = sum(1 for f in findings if f["severity"] == "blocking")
    return {
        "plugin": "script_bridge",
        "schema_version": SCHEMA_VERSION,
        "domain_id": domain_id,
        "passed": blocking_count == 0,
        "findings": findings,
        "metrics": {
            "line_count": len(lines),
            "action_cues": action_cues,
            "dialogue_lines": dialogue_lines,
            "os_ratio": os_ratio,
            "enforced_substyle": substyle,
        },
    }


audit_vertical_script = lint_script_bridge


def run_plugin_audit(
    text: str,
    domain_id: str,
    context: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    """Unified WriteHub plugin entrypoint for script_bridge."""
    return lint_script_bridge(text, domain_id=domain_id, context=context)
