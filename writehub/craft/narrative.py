"""Narrative craft: Golden-3 pacing, bilingual Lorebook, Novelcrafter Epistemic POV Firewall, 2-Arc Plan & Fountain<->FDX."""

from __future__ import annotations

import difflib
import html
import re
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from ..core.manifest import is_module_enabled

_HOOK_RE = re.compile(r"(?:退婚|追杀|危机|死|血|崩塌|背叛|赔|债|系统|秘密|交易|倒计时|突然|推门|枪|刀|杀|案|失踪|威胁|[？！!?])")
_EXPO_RE = re.compile(r"(?:千年前|百年前|相传|据说|在这个世界上|大陆分为|修仙体系分为|历史可以追溯到|背景介绍|众所周知)")
_CLIFF_RE = re.compile(r"(?:[？?!！…]$|(?:就在这时|忽然|下一秒|门开了|电话响了|转身一看|赫然是|竟然是|脸色骤变))")
_STAKES_RE = re.compile(r"(?:死|命|杀|毁|灭|曝光|破产|退婚|通缉|围剿|背叛|赌注|底牌|失控|倒计时|威胁|危机)")
_ZH_NAME_RE = re.compile(r"(?<![\u4e00-\u9fff])([赵钱孙李周吴郑王冯陈褚卫蒋沈韩杨朱秦尤许何吕施张孔曹严华金魏陶姜林陆顾苏叶沈萧谢白唐宋楚段][\u4e00-\u9fff]{1,2}?)(?=(?:冷哼|皱眉|转身|起身|抬眼|盯着|冲进|拿出|掏出|追至|说道|笑道|问道|已死|死了|身亡|断气|道|说|问|笑|看|走|站))")
_EN_NAME_RE = re.compile(r"\b([A-Z][a-z]{2,14})\s+(?:said|asked|whispered|shouted|turned|grabbed|stared|smiled|died|fell)\b")
_ITEM_RE = re.compile(r"(?:拿出|掏出|握紧|举起|递过|亮出|取出|毁掉|摔碎)(?:一块|一把|一枚|一张|一本|一柄|那枚|那把)?([\u4e00-\u9fff]{2,6})")
_DEATH_RE = re.compile(r"(?:已死|死了|身亡|断气|毙命|咽气|\b(?:died|was killed|is dead)\b)", re.I)
_REVIVE_RE = re.compile(r"(?:复活|重生|回忆|梦中|flashback|resurrected|dreamed|recalled)", re.I)
_DESTROY_RE = re.compile(r"(?:碎裂|粉碎|毁掉|摔碎|烧毁|\b(?:destroyed|shattered|burned)\b)", re.I)
_SCENE_HEAD_RE = re.compile(r"^(?:INT\.|EXT\.|INT\./EXT\.|I/E\.|内景|外景|\.)\s*.+", re.I)
_TRANS_RE = re.compile(r"^(?:FADE IN:|FADE OUT\.|CUT TO:|SMASH CUT TO:|DISSOLVE TO:|切至[：:]|>.*)$")
_CHAR_CUE_RE = re.compile(r"^(?:[A-Z][A-Z0-9 _'.-]{1,36}(?:\s*\([^)]+\))?|@.+)$")


def audit_golden_three(chapters: Sequence[str], *, platform: str = "qidian") -> Dict[str, Any]:
    """Golden Three Chapters audit: 300-char hook, exposition cap, cliffhanger pull & stakes curve."""
    if not is_module_enabled("craft.narrative"):
        return {"ok": True, "status": "detached", "passed": True, "findings": []}
    chs = [str(c or "").strip() for c in chapters if str(c or "").strip()][:3]
    if not chs:
        raise ValueError("Provide 1-3 opening chapters.")
    findings: List[Dict[str, Any]] = []
    per_ch: List[Dict[str, Any]] = []
    curve: List[float] = []
    for idx, ch in enumerate(chs, 1):
        paras = [p.strip() for p in ch.splitlines() if p.strip()]
        exp = round(sum(1 for p in paras if _EXPO_RE.search(p)) / max(1, len(paras)), 3)
        hook = bool(_HOOK_RE.search(ch[:300]))
        cliff = bool(_CLIFF_RE.search(ch[-220:]))
        stakes = round(len(_STAKES_RE.findall(ch)) / max(1.0, len(ch) / 500.0), 2)
        curve.append(stakes)
        if idx == 1 and not hook:
            findings.append({"code": "golden3-ch1-missing-hook", "severity": "review_required", "chapter": 1, "message": "Ch1 opening 300 chars lack immediate conflict/hook."})
        if exp > 0.30:
            findings.append({"code": "golden3-exposition-wall", "severity": "review_required", "chapter": idx, "message": f"Ch{idx} exposition ratio {exp:.0%} exceeds 30% ceiling."})
        if not cliff:
            findings.append({"code": "golden3-weak-ending", "severity": "advisory", "chapter": idx, "message": f"Ch{idx} ending lacks cliffhanger pull."})
        per_ch.append({"chapter": idx, "chars": len(ch), "hook_300": hook, "exposition_ratio": exp, "cliffhanger": cliff, "stakes": stakes})
    if len(curve) == 3 and curve[0] > 0 and curve[2] < curve[0] * 0.5:
        findings.append({"code": "golden3-dropping-stakes", "severity": "advisory", "chapter": 3, "message": f"Stakes curve dropped across Ch1-Ch3: {curve}"})
    return {"ok": True, "platform": platform, "passed": not any(f["severity"] in ("blocking", "review_required") for f in findings), "stakes_curve": curve, "per_chapter": per_ch, "findings": findings}


def extract_lorebook(chapters: Sequence[str] | Mapping[str, str]) -> Dict[str, Any]:
    """Extract bilingual Lorebook & detect cross-chapter dead-character / destroyed-item contradictions."""
    items = [(str(k), str(v or "")) for k, v in chapters.items()] if isinstance(chapters, Mapping) else [(f"ch_{i:02d}", str(v or "")) for i, v in enumerate(chapters, 1)]
    char_cnt: Counter[str] = Counter()
    item_cnt: Counter[str] = Counter()
    dead_at: Dict[str, str] = {}
    destroyed_at: Dict[str, str] = {}
    contradictions: List[Dict[str, Any]] = []

    for cid, text in items:
        chars = {m.group(1) for m in _ZH_NAME_RE.finditer(text)} | {m.group(1) for m in _EN_NAME_RE.finditer(text)}
        objs = {m.group(1) for m in _ITEM_RE.finditer(text)}
        for c in chars:
            char_cnt[c] += 1
        for o in objs:
            item_cnt[o] += 1
        has_rev = bool(_REVIVE_RE.search(text))
        for nm in sorted(chars):
            if nm in dead_at and not has_rev:
                contradictions.append({"code": "lore-dead-character-acting", "severity": "blocking", "entity": nm, "chapter": cid, "prior_chapter": dead_at[nm]})
        for ob in sorted(objs):
            if ob in destroyed_at:
                contradictions.append({"code": "lore-destroyed-item-reused", "severity": "review_required", "entity": ob, "chapter": cid, "prior_chapter": destroyed_at[ob]})
        for sent in re.split(r"[。！？!?\n]+", text):
            if _DEATH_RE.search(sent):
                for nm in chars:
                    if nm in sent and nm not in dead_at:
                        dead_at[nm] = cid
            if _DESTROY_RE.search(sent):
                for ob in objs:
                    if ob in sent and ob not in destroyed_at:
                        destroyed_at[ob] = cid

    return {
        "ok": True,
        "passed": not any(c["severity"] == "blocking" for c in contradictions),
        "chapters_scanned": len(items),
        "characters": [{"name": k, "mentions": v, "status": f"dead@{dead_at[k]}" if k in dead_at else "active"} for k, v in char_cnt.most_common(40)],
        "items": [{"name": k, "mentions": v, "status": f"destroyed@{destroyed_at[k]}" if k in destroyed_at else "intact"} for k, v in item_cnt.most_common(30)],
        "contradictions": contradictions,
    }


def check_pov_firewall(
    scene_text: str,
    *,
    pov_character: str,
    chapter_num: int,
    secrets: Sequence[Mapping[str, Any]],
) -> Dict[str, Any]:
    """Novelcrafter Epistemic POV Firewall + 4-level context injection visibility guard."""
    leaks: List[Dict[str, Any]] = []
    allowed_context: List[str] = []
    excluded_context: List[str] = []
    pov = (pov_character or "").strip()

    for sec in secrets:
        sid = str(sec.get("id") or sec.get("title") or "secret")
        terms = [str(t).strip() for t in (sec.get("terms") or ()) if str(t).strip()]
        known_by = {str(x).strip() for x in (sec.get("known_by") or ())}
        rev_ch = int(sec.get("revealed_in_chapter") or 999999)
        vis = str(sec.get("visibility") or "detected").strip().lower()  # always | detected | exclude_when_detected | never

        pov_knows = (pov in known_by) or (chapter_num >= rev_ch)
        mentioned = [t for t in terms if t in (scene_text or "")]

        if mentioned and not pov_knows:
            leaks.append({
                "code": "pov-epistemic-leak",
                "severity": "blocking",
                "secret_id": sid,
                "pov_character": pov,
                "chapter": chapter_num,
                "leaked_terms": mentioned,
                "revealed_in_chapter": rev_ch,
                "message": f"POV '{pov}' in Ch{chapter_num} references hidden secret '{sid}' ({mentioned}) before reveal in Ch{rev_ch}.",
            })

        if vis == "never" or not pov_knows or (vis == "exclude_when_detected" and mentioned):
            excluded_context.append(sid)
        elif vis == "always" or (vis == "detected" and mentioned):
            allowed_context.append(sid)

    return {
        "ok": True,
        "passed": len(leaks) == 0,
        "pov_character": pov,
        "chapter": chapter_num,
        "leaks": leaks,
        "allowed_context_ids": allowed_context,
        "excluded_context_ids": excluded_context,
    }


def build_rolling_arc_plan(current_chapter: int, *, arc_length: int = 12, active_threads: Sequence[str] = ()) -> Dict[str, Any]:
    """ainovel-cli style 2-arc rolling outline keeping immediate beats crisp and future arcs open."""
    al = max(4, int(arc_length))
    cur_arc = ((max(1, current_chapter) - 1) // al) + 1
    start_ch = (cur_arc - 1) * al + 1
    return {
        "ok": True,
        "current_chapter": current_chapter,
        "active_arc": {"arc": cur_arc, "chapters": f"{start_ch}-{start_ch + al - 1}", "detail_level": "scene_by_scene", "threads": list(active_threads)},
        "next_arc": {"arc": cur_arc + 1, "chapters": f"{start_ch + al}-{start_ch + 2 * al - 1}", "detail_level": "milestone_only"},
    }


def parse_fountain(text: str) -> List[Dict[str, str]]:
    elems: List[Dict[str, str]] = []
    in_dial = False
    for raw in (text or "").replace("\r\n", "\n").splitlines():
        st = raw.strip()
        if not st:
            in_dial = False
            continue
        if _SCENE_HEAD_RE.match(st):
            in_dial = False
            elems.append({"type": "Scene Heading", "text": st.lstrip(".").strip()})
        elif _TRANS_RE.match(st):
            in_dial = False
            elems.append({"type": "Transition", "text": st.lstrip(">").strip()})
        elif not in_dial and _CHAR_CUE_RE.match(st) and not st.endswith((".", "!", "?")):
            in_dial = True
            elems.append({"type": "Character", "text": st.lstrip("@").strip()})
        elif in_dial and st.startswith("(") and st.endswith(")"):
            elems.append({"type": "Parenthetical", "text": st})
        elif in_dial:
            elems.append({"type": "Dialogue", "text": st})
        else:
            elems.append({"type": "Action", "text": st})
    return elems


def fountain_to_fdx(fountain_text: str, *, title: str = "Untitled Script", out_path: Optional[Path] = None) -> Dict[str, Any]:
    """Compile Fountain plain text into Final Draft (.fdx) XML."""
    elems = parse_fountain(fountain_text)
    parts = ['<?xml version="1.0" encoding="UTF-8" standalone="no"?>', '<FinalDraft DocumentType="Script" Template="No" Version="4">', "  <Content>"]
    parts.extend(f'    <Paragraph Type="{html.escape(e["type"], quote=True)}"><Text>{html.escape(e["text"])}</Text></Paragraph>' for e in elems)
    parts.extend(["  </Content>", f'  <TitlePage><Content><Paragraph Type="Action"><Text>{html.escape(title)}</Text></Paragraph></Content></TitlePage>', "</FinalDraft>"])
    xml_s = "\n".join(parts) + "\n"
    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(xml_s, encoding="utf-8", newline="\n")
    return {"ok": True, "title": title, "element_count": len(elems), "scene_count": sum(1 for e in elems if e["type"] == "Scene Heading"), "fdx_xml": xml_s}


def fdx_to_fountain(fdx_xml: str) -> Dict[str, Any]:
    raw = (fdx_xml or "").strip()
    if not raw or "<!ENTITY" in raw.upper():
        raise ValueError("Invalid or disallowed FDX XML.")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        raise ValueError(f"Invalid FDX XML: {exc}") from exc
    content = root.find("Content")
    if content is None:
        return {"ok": True, "element_count": 0, "fountain_text": ""}
    out: List[str] = []
    paras = content.findall("Paragraph")
    for p in paras:
        pt = p.attrib.get("Type", "Action")
        txt = "".join(t.text or "" for t in p.findall("Text")).strip()
        if not txt:
            continue
        out.append(f"\n> {txt}\n" if pt == "Transition" else (f"\n{txt}\n" if pt in ("Scene Heading", "Action") else (f"\n{txt}" if pt == "Character" else txt)))
    return {"ok": True, "element_count": len(paras), "fountain_text": re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip() + "\n"}


def build_revision_pages(before: str, after: str, *, color: str = "Blue") -> Dict[str, Any]:
    a_l, b_l = (before or "").splitlines(), (after or "").splitlines()
    changed = {j for tag, _, _, j1, j2 in difflib.SequenceMatcher(None, a_l, b_l).get_opcodes() if tag != "equal" for j in range(j1, j2)}
    marked = [f"{ln:<66} *" if i in changed else ln for i, ln in enumerate(b_l)]
    return {"ok": True, "color": color, "changed_lines": len(changed), "changed_pages": sorted({(i // 52) + 1 for i in changed}), "marked_script": "\n".join(marked)}


_TIME_MARKER_RE = re.compile(r"(?:第\s*(\d{1,3})\s*天|\bDay\s+(\d{1,3})\b|(19\d{2}|20\d{2})\s*年)", re.I)
_LOC_ZH_RE = re.compile(r"(?:来到|抵达|身处|走进|留在)([\u4e00-\u9fff]{2,6})")
_LOC_EN_RE = re.compile(r"\b(?:arrived\s+(?:at|in)|entered|stayed\s+in)\s+([A-Z][A-Za-z ]{2,20})")


def verify_world_state(chapters: Sequence[str] | Mapping[str, str]) -> Dict[str, Any]:
    """ConStory-Bench / NstAgent scene-transition ledger checking dead actors, destroyed items & timeline regressions."""
    items = [(str(k), str(v or "")) for k, v in chapters.items()] if isinstance(chapters, Mapping) else [(f"ch_{i:02d}", str(v or "")) for i, v in enumerate(chapters, 1)]
    lore = extract_lorebook(dict(items))
    contradictions: List[Dict[str, Any]] = list(lore.get("contradictions") or ())
    last_day: Optional[Tuple[int, str]] = None
    last_year: Optional[Tuple[int, str]] = None
    locations: List[Dict[str, str]] = []
    for cid, text in items:
        has_flashback = bool(_REVIVE_RE.search(text))
        for m in _TIME_MARKER_RE.finditer(text):
            if m.group(1) or m.group(2):
                day = int(m.group(1) or m.group(2))
                if not has_flashback:
                    if last_day is not None and day < last_day[0]:
                        contradictions.append({"code": "nst-timeline-regression", "severity": "review_required", "chapter": cid, "prior_chapter": last_day[1], "message": f"Timeline regressed from Day {last_day[0]} ({last_day[1]}) to Day {day} ({cid}) without flashback marker."})
                    else:
                        last_day = (day, cid)
            elif m.group(3):
                yr = int(m.group(3))
                if not has_flashback:
                    if last_year is not None and yr < last_year[0]:
                        contradictions.append({"code": "nst-year-regression", "severity": "review_required", "chapter": cid, "prior_chapter": last_year[1], "message": f"Year regressed from {last_year[0]} ({last_year[1]}) to {yr} ({cid}) without flashback marker."})
                    else:
                        last_year = (yr, cid)
        for lm in _LOC_ZH_RE.finditer(text):
            locations.append({"chapter": cid, "location": lm.group(1)})
        for lm in _LOC_EN_RE.finditer(text):
            locations.append({"chapter": cid, "location": lm.group(1).strip()})
    return {
        "ok": True,
        "passed": not any(c.get("severity") in ("blocking", "review_required") for c in contradictions),
        "chapters_scanned": len(items),
        "characters": lore["characters"],
        "items": lore["items"],
        "locations": locations[:40],
        "contradictions": contradictions,
    }


def export_character_card_v3(
    name: str,
    *,
    description: str = "",
    personality: str = "",
    scenario: str = "",
    lorebook_entries: Sequence[Mapping[str, Any]] = (),
    tags: Sequence[str] = (),
) -> Dict[str, Any]:
    """Export MIT Character Card Spec v3 JSON (`chara_card_v3`) for interoperable fiction world-bibles."""
    entries = [
        {"keys": list(e.get("keys") or (e.get("name", ""),)), "content": str(e.get("content") or ""), "enabled": True, "insertion_order": i}
        for i, e in enumerate(lorebook_entries, 1)
    ]
    card = {
        "spec": "chara_card_v3",
        "spec_version": "3.0",
        "data": {
            "name": name or "Character",
            "description": description,
            "personality": personality,
            "scenario": scenario,
            "tags": list(tags),
            "character_book": {"name": f"{name} Lorebook", "entries": entries},
        },
    }
    return {"ok": True, "spec": "chara_card_v3", "card": card}


__all__ = [
    "audit_golden_three",
    "build_revision_pages",
    "build_rolling_arc_plan",
    "check_pov_firewall",
    "export_character_card_v3",
    "extract_lorebook",
    "fdx_to_fountain",
    "fountain_to_fdx",
    "parse_fountain",
    "verify_world_state",
]
