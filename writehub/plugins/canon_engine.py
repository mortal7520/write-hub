"""Narrative CanonIR state, propagation debt & homophone hygiene engine."""

from __future__ import annotations
import re
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple

from ..kernel._cap_handlers import module_manifest
MODULE_MANIFEST = module_manifest("canon_engine", "plugin", fallback="detach_and_return_receipt")
FORBIDDEN_SCORE_KEYS = frozenset({"overall_score", "total_score", "score", "grade", "rating_10", "stars"})
ACTIONABLE_PANEL_SLOTS = ("momentum_loss", "worst_scene", "cut_candidate", "best_scene")
_CHARGE_MAP = {"+": 1, "pos": 1, "positive": 1, "up": 1, "win": 1, "gain": 1, "hope": 1, "trust": 1, "-": -1, "neg": -1, "negative": -1, "down": -1, "loss": -1, "danger": -1, "despair": -1, "betrayal": -1, "0": 0, "neutral": 0, "flat": 0, "mixed": 0, "+/-": 0, "-/+": 0}

GENERIC_TEMPLATE_BANLIST: Tuple[str, ...] = (
    "陆砚深", "周砚深", "顾沉舟", "傅沉渊", "傅斯年", "陆景深", "顾夜寒",
    "萧景琰", "谢临渊", "裴九砚", "陆隽深", "林晚", "苏晚", "苏念",
    "沈清欢", "苏清颜", "沈知意", "姜晚", "林栀", "林薇薇", "白柔",
    "陈默", "叶辰", "沈惊鸿", "小满", "顾承泽", "国栋", "瀚古拍卖",
)
_HOMOPHONES = ("舟周洲州昼", "川穿传船", "陈沉晨尘臣辰", "程城成诚承", "衡恒横", "陆路露鹿录", "林临琳霖", "宁凝柠", "穗岁碎遂", "明名铭鸣", "远元原源圆", "三山杉", "平萍评瓶", "清青轻倾", "宇雨语羽", "轩宣玄", "涵寒韩", "泽哲则")
_CHAR_TO_KEY = {ch: f"G{gid}" for gid, grp in enumerate(_HOMOPHONES) for ch in grp}
def _tail_phonetic_key(name: str) -> Optional[str]:
    cl = re.sub(r"^小", "", name.strip())
    return _CHAR_TO_KEY.get(cl[-1], f"C:{cl[-1]}") if cl else None
def audit_name_hygiene(cast_names: Sequence[str], body_text: str = "", *, extra_banned: Sequence[str] = ()) -> Dict[str, Any]:
    banned = set(GENERIC_TEMPLATE_BANLIST) | {str(x) for x in extra_banned if str(x).strip()}
    issues: List[Dict[str, Any]] = [{"code": "banned-template-name", "name": nm, "message": f"Cast name '{nm}' hits template banlist."} for nm in cast_names if nm in banned]
    if body_text:
        issues.extend({"code": "banned-template-name-in-prose", "name": bn, "message": f"Prose contains template name '{bn}'."} for bn in sorted(banned) if bn in body_text)
    cands = list(dict.fromkeys(str(n).strip() for n in cast_names if str(n).strip()))
    if body_text:
        for m in re.finditer(r"小([\u4e00-\u9fff])", body_text):
            if (tok := "小" + m.group(1)) not in cands:
                cands.append(tok)
    buckets: Dict[str, List[str]] = {}
    for nm in cands:
        if (tk := _tail_phonetic_key(nm)):
            buckets.setdefault(tk, []).append(nm)
    for k, grp in buckets.items():
        if len(grp) >= 2:
            issues.append({"code": "homophone-name-collision", "phonetic_key": k, "names": grp, "message": f"Names share phonetic tail [{k}]: {', '.join(grp)}"})
    return {"passed": not issues, "issues": issues}
class CanonStateEngine:
    def __init__(self, commits: Sequence[Mapping[str, Any]] = ()) -> None:
        self.commits: List[Dict[str, Any]] = sorted([dict(c) for c in commits], key=lambda item: int(item.get("unit", 0)))
    def state_at(self, unit_index: int) -> Dict[str, Any]:
        locs, inv, inj, unlocked, seen_k, open_p, res_p, rules = {}, {}, {}, [], set(), {}, {}, {}
        last_u, story_day = 0, 0
        for c in self.commits:
            u = int(c.get("unit", 0))
            if u > unit_index:
                break
            last_u = u
            if c.get("story_day") is not None:
                story_day = int(c["story_day"])
            for actor, loc in dict(c.get("locations", {})).items():
                locs[str(actor)] = str(loc)
            for d in c.get("inventory_deltas", ()):
                pid = str(d.get("prop_id", "")).strip()
                if not pid:
                    continue
                act = str(d.get("action", "acquire")).lower()
                if act in ("acquire", "transfer", "craft"):
                    inv[pid] = {"owner": str(d.get("owner", "")), "material": str(d.get("material", "")), "status": "active", "acquired_unit": u, "note": str(d.get("note", ""))}
                elif act in ("consume", "lost", "destroyed") and pid in inv:
                    inv[pid]["status"] = act
                    inv[pid]["closed_unit"] = u
            for ir_rec in c.get("injury_deltas", ()):
                actor = str(ir_rec.get("actor", "")).strip()
                if not actor:
                    continue
                st, arr = str(ir_rec.get("status", "active")).lower(), inj.setdefault(actor, [])
                if st == "healed":
                    knd = str(ir_rec.get("kind", "")).strip()
                    for rec in arr:
                        if not knd or rec.get("kind") == knd:
                            rec.update({"status": "healed", "healed_unit": u})
                else:
                    arr.append({"kind": str(ir_rec.get("kind", "")), "status": st, "unit": u, "recovery_min_unit": ir_rec.get("recovery_min_unit")})
            for fid in c.get("knowledge_unlocked", ()):
                if (s := str(fid).strip()) and s not in seen_k:
                    seen_k.add(s)
                    unlocked.append(s)
            for prm in c.get("promise_deltas", ()):
                pr_id = str(prm.get("promise_id", "")).strip()
                if not pr_id:
                    continue
                st = str(prm.get("status", "open")).lower()
                entry = {"promise_id": pr_id, "summary": str(prm.get("summary", "")), "unit": u, "status": st}
                (res_p if st == "resolved" else open_p)[pr_id] = entry
                if st == "resolved":
                    open_p.pop(pr_id, None)
            for rc in c.get("prop_rule_changes", ()):
                if (tg := str(rc.get("target", "")).strip()):
                    rules[tg] = {"target": tg, "rule": str(rc.get("rule", "")), "unit": u}
        return {"as_of_unit": last_u, "story_day": story_day, "locations": locs, "inventory": inv, "injuries": inj, "unlocked_knowledge": unlocked, "open_promises": open_p, "resolved_promises": res_p, "prop_rules": rules}
    def collect_propagation_debts(self) -> List[Dict[str, Any]]:
        debts, fp, fr, held = [], {}, {}, set()
        for c in self.commits:
            u = int(c.get("unit", 0))
            for d in c.get("inventory_deltas", ()):
                pid, act = str(d.get("prop_id", "")).strip(), str(d.get("action", "acquire")).lower()
                if not pid:
                    continue
                if act == "use" and pid not in held:
                    debts.append({"debt_type": "ungrounded-prop-use", "source_unit": u, "target": pid, "affected_units": list(range(1, u)), "message": f"Unit {u} uses prop '{pid}' with no prior acquire commit."})
                elif act in ("acquire", "transfer", "craft"):
                    held.add(pid)
                    fp.setdefault(pid, u)
                elif act in ("consume", "lost", "destroyed"):
                    held.discard(pid)
            for rc in c.get("prop_rule_changes", ()):
                if not (tg := str(rc.get("target", "")).strip()):
                    continue
                pu, ep = fr.get(tg) or fp.get(tg), [int(x) for x in rc.get("affects_prior_units", ()) if int(x) < u]
                if (pu is not None and pu < u) or ep:
                    aff = sorted(set(ep + ([pu] if pu is not None and pu < u else [])))
                    debts.append({"debt_type": "retroactive-rule-change", "source_unit": u, "target": tg, "affected_units": aff, "message": f"Unit {u} modifies rule for '{tg}', requiring audit of prior units {aff}."})
                fr.setdefault(tg, u)
        debts.extend(d for d in check_stale_promises(self.commits) if d["debt_type"] == "overdue-promise")
        return debts
    def audit_strand_weave(self, *, max_gap_units: int = 3) -> Dict[str, Any]:
        last, counts, issues = {}, {"quest": 0, "fire": 0, "constellation": 0}, []
        for c in self.commits:
            u = int(c.get("unit", 0))
            for s in (str(x).lower() for x in c.get("strands", ())):
                if s in counts:
                    counts[s] += 1
                if s in last and u - last[s] > max_gap_units:
                    issues.append(f"Strand '{s}' silent for {u - last[s]} units.")
                last[s] = u
        if len(self.commits) >= 3 and counts["quest"] == 0:
            issues.append("Over >=3 units without Quest progression commit.")
        if len(self.commits) >= 4 and counts["fire"] == 0:
            issues.append("Over >=4 units without Fire conflict commit.")
        return {"passed": not issues, "counts": counts, "issues": issues}
    def audit_svo_nodes(self) -> Dict[str, Any]:
        issues = [f"Unit {int(c.get('unit', 0))} missing structural SVO node '{role}'." for c in self.commits for role in ("CBN", "CPN", "CEN") if not (c.get("svo_nodes") or {}).get(role)]
        return {"passed": not issues, "units_checked": len(self.commits), "issues": issues}
def extract_incremental_canon_delta(
    unit_index: int,
    text: str,
    known_characters: Sequence[str] = (),
) -> Dict[str, Any]:
    body = text or ""
    active_chars = [nm for nm in known_characters if nm and nm in body]
    if not active_chars:
        active_chars = list(dict.fromkeys(m.group(1) for m in re.finditer(r"([\u4e00-\u9fff]{2,3})(?=道|说|冷笑|皱眉|抬手|转身|盯着)", body)))[:6]
    inv_deltas: List[Dict[str, str]] = []
    for m_acq in re.finditer(r"(?:接过|捡起|收起|塞进袖口|揣进怀里|握住|抽出)([\u4e00-\u9fff]{2,8})", body):
        inv_deltas.append({"prop_id": m_acq.group(1), "action": "acquire", "owner": active_chars[0] if active_chars else "protagonist"})
    for m_lost in re.finditer(r"(?:烧毁|捏碎|扔进|交出|推过.*?桌面)([\u4e00-\u9fff]{0,8})", body):
        tok = m_lost.group(1).strip()
        if len(tok) >= 2:
            inv_deltas.append({"prop_id": tok, "action": "transfer"})
    inj_deltas = [
        {"actor": active_chars[0] if active_chars else "protagonist", "kind": m_inj.group(0), "status": "active"}
        for m_inj in re.finditer(r"(?:左肩|右臂|胸口|后背|手腕)(?:渗血|骨折|刺痛|刀伤|擦伤)", body)
    ]
    last_para = [p.strip() for p in body.splitlines() if p.strip()][-1] if body.strip() else ""
    return {
        "unit": int(unit_index),
        "active_characters": active_chars,
        "inventory_deltas": inv_deltas[:8],
        "injury_deltas": inj_deltas[:4],
        "carryover_hook": last_para[:80],
        "strands": ["quest", "fire"] if ("！" in body or "？" in body or "“" in body) else ["quest"],
    }


_SERIAL_TICS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    ("矫正句『不是…而是…』", re.compile(r"不是[^。！？\n]{1,24}?[，、]?(?:而)?是")),
    ("神态模板『眼底闪过/目光一凝/瞳孔一缩』", re.compile(r"眼[中底]闪过|目光一凝|瞳孔[微骤一]?缩|嘴角[微轻一]?[勾扬翘]|咬了咬唇")),
    ("躯体反应『心头一紧/身子一颤/倒吸凉气』", re.compile(r"心头一[紧沉颤]|身子一[颤震僵]|倒吸(?:了)?一口凉气")),
    ("明喻高频『仿佛/如同/宛如』", re.compile(r"仿佛|如同|宛如")),
)


def select_codex_context(
    canon_ir: Mapping[str, Any],
    scene_text: str = "",
    *,
    pov_actor: str = "",
    manual_ids: Sequence[str] = (),
) -> Dict[str, Any]:
    """4-tier Codex context scoping (always|detected|manual|never) + POV knowledge firewall."""
    manual_set = {str(x) for x in manual_ids}
    included: List[Dict[str, Any]] = []
    for cid, entry in dict(canon_ir.get("characters", {})).items():
        if not isinstance(entry, Mapping):
            continue
        mode = str(entry.get("context_mode", "detected")).lower()
        name = str(entry.get("name", cid))
        aliases = [str(a) for a in (entry.get("aliases") or ()) if str(a)]
        if mode == "never":
            continue
        if mode == "always" or (mode == "manual" and (cid in manual_set or name in manual_set)) or (
            mode == "detected" and (cid in manual_set or name in scene_text or any(a in scene_text for a in aliases))
        ):
            included.append({"id": str(cid), "name": name, "context_mode": mode, "summary": str(entry.get("summary", ""))})
    visible_knowledge: List[Dict[str, Any]] = []
    for fact in canon_ir.get("knowledge_ledger", ()):
        if not isinstance(fact, Mapping):
            continue
        known_by = [str(x) for x in (fact.get("known_by") or ()) if str(x)]
        if pov_actor and known_by and pov_actor not in known_by:
            continue
        visible_knowledge.append(dict(fact))
    return {"pov_actor": pov_actor, "included_characters": included, "visible_knowledge": visible_knowledge}


def compute_serial_style_stats(chapters: Sequence[str], *, stopwords: Sequence[str] = ()) -> Dict[str, Any]:
    """Deterministic longitudinal style counters across chapters (facts only, zero prescriptive scores)."""
    _ = stopwords
    n = len(chapters)
    pat_rows = []
    for name, rx in _SERIAL_TICS:
        tot = sum(len(rx.findall(ch)) for ch in chapters)
        if tot:
            pat_rows.append({"name": name, "total": tot, "per_chapter": round(tot / max(1, n), 2)})
    sent_map: Dict[str, Set[int]] = {}
    sent_cnt: Dict[str, int] = {}
    short_ends, end_lens = 0, []
    for idx, ch in enumerate(chapters):
        lines = [ln.strip() for ln in ch.splitlines() if ln.strip()]
        if lines:
            el = len(lines[-1])
            end_lens.append(el)
            if el <= 24:
                short_ends += 1
        for seg in re.split(r"[。！？!?；;\n]+", ch):
            s = seg.strip()
            if len(s) >= 10:
                sent_map.setdefault(s, set()).add(idx)
                sent_cnt[s] = sent_cnt.get(s, 0) + 1
    repeated = [
        {"text": s[:60], "chapters": len(chs), "count": sent_cnt[s]}
        for s, chs in sorted(sent_map.items(), key=lambda kv: (-len(kv[1]), -sent_cnt[kv[0]]))
        if len(chs) >= 2
    ][:10]
    end_lens.sort()
    med = end_lens[len(end_lens) // 2] if end_lens else 0
    return {
        "chapters": n, "patterns": pat_rows, "repeated_sentences": repeated,
        "ending": {"short_ratio": round(short_ends / max(1, n), 3), "median_chars": med},
    }


def validate_canon_consistency(
    canon_ir: Mapping[str, Any],
    unit_texts: Optional[Mapping[int, str]] = None,
    *,
    commits: Optional[Sequence[Mapping[str, Any]]] = None,
    enforce_svo: bool = False,
    unit_povs: Optional[Mapping[int, str]] = None,
) -> Dict[str, Any]:
    findings, texts = [], dict(unit_texts or {})
    raw_povs = unit_povs if unit_povs is not None else (canon_ir.get("unit_povs") or {})
    pov_map = {int(k): str(v) for k, v in dict(raw_povs).items() if str(v).strip()}
    for fact in canon_ir.get("knowledge_ledger", ()):
        if not isinstance(fact, Mapping):
            continue
        fid, fl = str(fact.get("fact_id", "fact")), int(fact.get("reveal_floor_unit", 9999))
        pats = [str(p) for p in fact.get("forbidden_premature_leak_patterns", ()) if str(p)]
        known_by = {str(x) for x in (fact.get("known_by") or ()) if str(x)}
        for unit, txt in sorted(texts.items()):
            pov = pov_map.get(int(unit), "")
            for p in pats:
                if p not in txt:
                    continue
                if unit < fl:
                    findings.append({"code": "premature-knowledge-leak", "severity": "blocking", "unit": unit, "fact_id": fid, "message": f"Unit {unit} leaks '{fid}' before floor={fl}: '{p}'."})
                elif known_by and pov and pov not in known_by:
                    findings.append({"code": "pov-knowledge-leak", "severity": "blocking", "unit": unit, "fact_id": fid, "pov": pov, "message": f"Unit {unit} POV '{pov}' accesses '{fid}' known only by {sorted(known_by)}: '{p}'."})
    cast = [str(c.get("name", cid)) for cid, c in dict(canon_ir.get("characters", {})).items() if isinstance(c, Mapping)]
    for iss in audit_name_hygiene(cast, "\n".join(texts.values()))["issues"]:
        findings.append({"code": iss["code"], "severity": "blocking", "unit": 0, "message": iss["message"]})
    debts, svo_res = [], {"passed": True, "issues": []}
    if commits:
        eng = CanonStateEngine(commits)
        debts = eng.collect_propagation_debts()
        findings.extend({"code": d["debt_type"], "severity": "blocking", "unit": d["source_unit"], "message": d["message"]} for d in debts)
        if enforce_svo:
            svo_res = eng.audit_svo_nodes()
            findings.extend({"code": "missing-svo-node", "severity": "review_required", "unit": 0, "message": msg} for msg in svo_res["issues"])
    return {"passed": not any(f["severity"] == "blocking" for f in findings), "units_checked": len(texts), "propagation_debts": debts, "svo": svo_res, "findings": findings}


def _norm_charge(val: Any) -> Optional[int]:
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return 1 if val > 0 else (-1 if val < 0 else 0)
    return _CHARGE_MAP.get(str(val or "").strip().lower())


def audit_scene_turns(scenes: Sequence[Mapping[str, Any]], *, max_same_polarity_run: int = 3) -> Dict[str, Any]:
    """Audit each scene for a genuine value-charge turn (McKee kill rule for static nonevents)."""
    findings, dirs, turned = [], [], 0
    for idx, sc in enumerate(scenes, start=1):
        sid = str(sc.get("scene_id") or sc.get("id") or f"S{idx:02d}")
        oc, cc = _norm_charge(sc.get("open_charge", sc.get("opening_charge"))), _norm_charge(sc.get("close_charge", sc.get("closing_charge")))
        axis = str(sc.get("value_axis") or sc.get("value") or "stakes").strip()
        if oc is None or cc is None:
            findings.append({"code": "scene-missing-value-charge", "severity": "advisory", "scene_id": sid, "message": f"Scene {sid} omits open_charge/close_charge on '{axis}'."})
        elif oc == cc:
            findings.append({"code": "scene-no-value-turn", "severity": "review_required", "scene_id": sid, "value_axis": axis, "message": f"Scene {sid} starts and ends at ({oc:+d}) on '{axis}' - static exposition nonevent; cut or fold into a turning scene."})
        else:
            turned += 1
            delta = 1 if cc > oc else -1
            dirs.append(delta)
            if len(dirs) >= max_same_polarity_run and len(set(dirs[-max_same_polarity_run:])) == 1:
                pol = "all-positive" if delta > 0 else "all-negative"
                findings.append({"code": "scene-monotonous-turn-polarity", "severity": "advisory", "scene_id": sid, "message": f"{max_same_polarity_run} consecutive {pol} scene turns ending at {sid}; vary turn direction."})
    return {"passed": not any(f["severity"] in ("blocking", "review_required") for f in findings), "scenes_checked": len(scenes), "turned_scenes": turned, "findings": findings}


def validate_editorial_panel(panel_reviews: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    """Enforce actionable, zero-vanity-score editorial critiques."""
    findings: List[Dict[str, Any]] = []
    for idx, rev in enumerate(panel_reviews, start=1):
        role = str(rev.get("role") or rev.get("reviewer") or f"reviewer_{idx}")
        bad = sorted(k for k in rev.keys() if str(k).lower() in FORBIDDEN_SCORE_KEYS)
        if bad:
            findings.append({"code": "panel-forbidden-vanity-score", "severity": "blocking", "role": role, "message": f"Reviewer '{role}' emitted vanity score key(s) {bad}; replace with concrete cut/fix targets."})
        missing = [k for k in ACTIONABLE_PANEL_SLOTS if not str(rev.get(k, "")).strip()]
        if missing:
            findings.append({"code": "panel-missing-actionable-slots", "severity": "review_required", "role": role, "missing": missing, "message": f"Reviewer '{role}' omitted concrete critique fields: {', '.join(missing)}."})
    return {"passed": not any(f["severity"] == "blocking" for f in findings), "reviewers_checked": len(panel_reviews), "findings": findings}


def check_stale_promises(commits: Sequence[Mapping[str, Any]], *, current_unit: Optional[int] = None, default_max_age: int = 15) -> List[Dict[str, Any]]:
    ordered = sorted((dict(c) for c in commits), key=lambda x: int(x.get("unit", 0)))
    max_u = int(current_unit) if current_unit is not None else (int(ordered[-1].get("unit", 0)) if ordered else 0)
    open_p: Dict[str, Dict[str, Any]] = {}
    for c in ordered:
        u = int(c.get("unit", 0))
        for prm in c.get("promise_deltas", ()):
            pid = str(prm.get("promise_id", "")).strip()
            if not pid:
                continue
            if str(prm.get("status", "open")).lower() == "resolved":
                open_p.pop(pid, None)
            else:
                dl = prm.get("deadline_unit")
                open_p[pid] = {"promise_id": pid, "summary": str(prm.get("summary", "")), "opened_unit": u, "deadline_unit": int(dl) if dl is not None else None}
    debts: List[Dict[str, Any]] = []
    for pid, rec in open_p.items():
        dl, age = rec["deadline_unit"], max_u - rec["opened_unit"]
        if dl is not None and max_u > dl:
            debts.append({"debt_type": "overdue-promise", "source_unit": max_u, "target": pid, "affected_units": [rec["opened_unit"], dl], "message": f"Promise '{pid}' missed deadline unit {dl} (at unit {max_u})."})
        elif dl is None and age >= default_max_age:
            debts.append({"debt_type": "stale-open-promise", "source_unit": max_u, "target": pid, "affected_units": [rec["opened_unit"]], "message": f"Promise '{pid}' unresolved after {age} units."})
    return debts


__all__ = ["ACTIONABLE_PANEL_SLOTS", "CanonStateEngine", "FORBIDDEN_SCORE_KEYS", "GENERIC_TEMPLATE_BANLIST", "MODULE_MANIFEST", "audit_name_hygiene", "audit_scene_turns", "check_stale_promises", "compute_serial_style_stats", "extract_incremental_canon_delta", "select_codex_context", "validate_canon_consistency", "validate_editorial_panel"]
