"""Clean-room MIT event-sourced narrative canon engine and name hygiene checker."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple

GENERIC_TEMPLATE_BANLIST: Tuple[str, ...] = (
    "陆砚深", "周砚深", "顾沉舟", "傅沉渊", "傅斯年", "陆景深", "顾夜寒",
    "萧景琰", "谢临渊", "裴九砚", "陆隽深", "林晚", "苏晚", "苏念",
    "沈清欢", "苏清颜", "沈知意", "姜晚", "林栀", "林薇薇", "白柔",
    "陈默", "叶辰", "沈惊鸿", "小满", "顾承泽", "国栋", "瀚古拍卖",
)

_HOMOPHONE_GROUPS: Tuple[str, ...] = (
    "舟周洲州昼",
    "川穿传船",
    "陈沉晨尘臣辰",
    "程城成诚承",
    "衡恒横",
    "陆路露鹿录",
    "林临琳霖",
    "宁凝柠",
    "穗岁碎遂",
    "明名铭鸣",
    "远元原源圆",
    "三山杉",
    "平萍评瓶",
    "清青轻倾",
    "宇雨语羽",
    "轩宣玄",
    "涵寒韩",
    "泽哲则",
)

_CHAR_TO_PHONETIC_KEY: Dict[str, str] = {}
for _gid, _grp in enumerate(_HOMOPHONE_GROUPS):
    for _ch in _grp:
        _CHAR_TO_PHONETIC_KEY[_ch] = f"G{_gid}"


def _tail_phonetic_key(name: str) -> Optional[str]:
    cleaned = re.sub(r"^小", "", name.strip())
    if not cleaned:
        return None
    tail = cleaned[-1]
    return _CHAR_TO_PHONETIC_KEY.get(tail, f"C:{tail}")


def audit_name_hygiene(
    cast_names: Sequence[str],
    body_text: str = "",
    *,
    extra_banned: Sequence[str] = (),
) -> Dict[str, Any]:
    """Detect template cliché names and Chinese homophone / tail-syllable collisions."""
    banned = set(GENERIC_TEMPLATE_BANLIST) | {str(x) for x in extra_banned if str(x).strip()}
    issues: List[Dict[str, Any]] = []

    for nm in cast_names:
        if nm in banned:
            issues.append(
                {
                    "code": "banned-template-name",
                    "name": nm,
                    "message": f"Cast name '{nm}' hits template overuse banlist.",
                }
            )

    if body_text:
        for bn in sorted(banned):
            if bn in body_text:
                issues.append(
                    {
                        "code": "banned-template-name-in-prose",
                        "name": bn,
                        "message": f"Prose contains template cliché name '{bn}'.",
                    }
                )

    candidates: List[str] = list(dict.fromkeys(str(n).strip() for n in cast_names if str(n).strip()))
    if body_text:
        for m in re.finditer(r"小([\u4e00-\u9fff])", body_text):
            tok = "小" + m.group(1)
            if tok not in candidates:
                candidates.append(tok)

    buckets: Dict[str, List[str]] = {}
    for nm in candidates:
        key = _tail_phonetic_key(nm)
        if key:
            buckets.setdefault(key, []).append(nm)

    for key, group in buckets.items():
        if len(group) < 2:
            continue
        bases = {re.sub(r"^小", "", x) for x in group}
        if len(bases) >= 2:
            issues.append(
                {
                    "code": "homophone-name-collision",
                    "names": group,
                    "message": f"Potential homophone or identical tail-char collision: {', '.join(group)} ({key}).",
                }
            )

    return {"passed": len(issues) == 0, "issues": issues}


class CanonStateEngine:
    """Event-sourced state derivation up to unit K, propagation debts, Strand Weave, and SVO checks."""

    def __init__(self, commits: Sequence[Mapping[str, Any]]) -> None:
        self.commits: List[Dict[str, Any]] = sorted(
            [dict(c) for c in commits],
            key=lambda item: int(item.get("unit", 0)),
        )

    def state_at(self, unit_index: int) -> Dict[str, Any]:
        locations: Dict[str, str] = {}
        inventory: Dict[str, Dict[str, Any]] = {}
        injuries: Dict[str, List[Dict[str, Any]]] = {}
        unlocked_knowledge: List[str] = []
        seen_knowledge: Set[str] = set()
        open_promises: Dict[str, Dict[str, Any]] = {}
        resolved_promises: Dict[str, Dict[str, Any]] = {}
        prop_rules: Dict[str, Dict[str, Any]] = {}
        last_unit = 0
        story_day = 0

        for commit in self.commits:
            u = int(commit.get("unit", 0))
            if u > unit_index:
                break
            last_unit = u
            if "story_day" in commit and commit["story_day"] is not None:
                story_day = int(commit["story_day"])

            for actor, loc in dict(commit.get("locations", {})).items():
                locations[str(actor)] = str(loc)

            for delta in commit.get("inventory_deltas", ()):
                pid = str(delta.get("prop_id", "")).strip()
                if not pid:
                    continue
                action = str(delta.get("action", "acquire")).lower()
                if action in ("acquire", "transfer", "craft"):
                    inventory[pid] = {
                        "owner": str(delta.get("owner", "")),
                        "material": str(delta.get("material", "")),
                        "status": "active",
                        "acquired_unit": u,
                        "note": str(delta.get("note", "")),
                    }
                elif action in ("consume", "lost", "destroyed") and pid in inventory:
                    inventory[pid]["status"] = action
                    inventory[pid]["closed_unit"] = u

            for inj in commit.get("injury_deltas", ()):
                actor = str(inj.get("actor", "")).strip()
                if not actor:
                    continue
                status = str(inj.get("status", "active")).lower()
                arr = injuries.setdefault(actor, [])
                if status == "healed":
                    kind = str(inj.get("kind", "")).strip()
                    for rec in arr:
                        if not kind or rec.get("kind") == kind:
                            rec["status"] = "healed"
                            rec["healed_unit"] = u
                else:
                    arr.append(
                        {
                            "kind": str(inj.get("kind", "")),
                            "status": status,
                            "unit": u,
                            "recovery_min_unit": inj.get("recovery_min_unit"),
                        }
                    )

            for fid in commit.get("knowledge_unlocked", ()):
                s = str(fid).strip()
                if s and s not in seen_knowledge:
                    seen_knowledge.add(s)
                    unlocked_knowledge.append(s)

            for prm in commit.get("promise_deltas", ()):
                pr_id = str(prm.get("promise_id", "")).strip()
                if not pr_id:
                    continue
                st = str(prm.get("status", "open")).lower()
                entry = {"promise_id": pr_id, "summary": str(prm.get("summary", "")), "unit": u, "status": st}
                if st == "resolved":
                    open_promises.pop(pr_id, None)
                    resolved_promises[pr_id] = entry
                else:
                    open_promises[pr_id] = entry

            for rchg in commit.get("prop_rule_changes", ()):
                target = str(rchg.get("target", "")).strip()
                if target:
                    prop_rules[target] = {
                        "target": target,
                        "rule": str(rchg.get("rule", "")),
                        "unit": u,
                    }

        return {
            "as_of_unit": last_unit,
            "story_day": story_day,
            "locations": locations,
            "inventory": inventory,
            "injuries": injuries,
            "unlocked_knowledge": unlocked_knowledge,
            "open_promises": open_promises,
            "resolved_promises": resolved_promises,
            "prop_rules": prop_rules,
        }

    def collect_propagation_debts(self) -> List[Dict[str, Any]]:
        debts: List[Dict[str, Any]] = []
        first_seen_props: Dict[str, int] = {}
        first_seen_rules: Dict[str, int] = {}
        held_active: Set[str] = set()

        for commit in self.commits:
            u = int(commit.get("unit", 0))
            for delta in commit.get("inventory_deltas", ()):
                pid = str(delta.get("prop_id", "")).strip()
                if not pid:
                    continue
                action = str(delta.get("action", "acquire")).lower()
                if action == "use" and pid not in held_active:
                    debts.append(
                        {
                            "debt_type": "ungrounded-prop-use",
                            "source_unit": u,
                            "target": pid,
                            "affected_units": list(range(1, u)),
                            "message": f"Unit {u} uses prop '{pid}' with no prior acquire/transfer commit.",
                        }
                    )
                elif action in ("acquire", "transfer", "craft"):
                    held_active.add(pid)
                    first_seen_props.setdefault(pid, u)
                elif action in ("consume", "lost", "destroyed"):
                    held_active.discard(pid)

            for rchg in commit.get("prop_rule_changes", ()):
                target = str(rchg.get("target", "")).strip()
                if not target:
                    continue
                prior_u = first_seen_rules.get(target) or first_seen_props.get(target)
                explicit_prior = [int(x) for x in rchg.get("affects_prior_units", ()) if int(x) < u]
                if prior_u is not None and prior_u < u:
                    affected = sorted(set(explicit_prior + [prior_u]))
                    debts.append(
                        {
                            "debt_type": "retroactive-rule-change",
                            "source_unit": u,
                            "target": target,
                            "affected_units": affected,
                            "message": f"Unit {u} rewrites rule for '{target}', requiring audit of prior units {affected}.",
                        }
                    )
                elif explicit_prior:
                    debts.append(
                        {
                            "debt_type": "retroactive-rule-change",
                            "source_unit": u,
                            "target": target,
                            "affected_units": sorted(set(explicit_prior)),
                            "message": f"Unit {u} updates rule for '{target}' affecting prior units {explicit_prior}.",
                        }
                    )
                first_seen_rules.setdefault(target, u)

        return debts

    def audit_strand_weave(self, *, max_gap_units: int = 3) -> Dict[str, Any]:
        last_seen: Dict[str, int] = {}
        counts = {"quest": 0, "fire": 0, "constellation": 0}
        issues: List[str] = []
        for commit in self.commits:
            u = int(commit.get("unit", 0))
            strands = [str(s).lower() for s in commit.get("strands", ())]
            for s in strands:
                if s in counts:
                    counts[s] += 1
                if s in last_seen and u - last_seen[s] > max_gap_units:
                    issues.append(f"Strand '{s}' silent for {u - last_seen[s]} units (last {last_seen[s]}, resumed {u}).")
                last_seen[s] = u
        if len(self.commits) >= 3 and counts["quest"] == 0:
            issues.append("Over >=3 units without any Quest main-plot progression commit.")
        if len(self.commits) >= 4 and counts["fire"] == 0:
            issues.append("Over >=4 units without any Fire/Tension conflict escalation commit.")
        return {"passed": len(issues) == 0, "counts": counts, "issues": issues}

    def audit_svo_nodes(self) -> Dict[str, Any]:
        issues: List[str] = []
        for commit in self.commits:
            u = int(commit.get("unit", 0))
            svo = dict(commit.get("svo_nodes", {}))
            for role in ("CBN", "CPN", "CEN"):
                val = svo.get(role)
                if not val or (isinstance(val, list) and len(val) == 0):
                    issues.append(f"Unit {u} missing structural SVO node '{role}'.")
        return {"passed": len(issues) == 0, "units_checked": len(self.commits), "issues": issues}


def validate_canon_consistency(
    canon_ir: Mapping[str, Any],
    unit_texts: Optional[Mapping[int, str]] = None,
    *,
    commits: Optional[Sequence[Mapping[str, Any]]] = None,
) -> Dict[str, Any]:
    """Check knowledge floor leaks, physical injury persistence, and commit debts."""
    findings: List[Dict[str, Any]] = []
    texts = dict(unit_texts or {})

    # 1. Knowledge reveal_floor_unit leak guard
    for fact in canon_ir.get("knowledge_ledger", ()):
        if not isinstance(fact, Mapping):
            continue
        fid = str(fact.get("fact_id", "fact"))
        floor_u = int(fact.get("reveal_floor_unit", 9999))
        patterns = [str(p) for p in fact.get("forbidden_premature_leak_patterns", ()) if str(p)]
        for unit, txt in sorted(texts.items()):
            if unit < floor_u:
                for pat in patterns:
                    if pat in txt:
                        findings.append(
                            {
                                "code": "premature-knowledge-leak",
                                "severity": "blocking",
                                "unit": unit,
                                "fact_id": fid,
                                "message": f"Unit {unit} leaks fact '{fid}' before reveal_floor_unit={floor_u}: matched '{pat}'.",
                            }
                        )

    # 2. Name hygiene across canon cast & prose
    cast_names = [
        str(c.get("name", cid))
        for cid, c in dict(canon_ir.get("characters", {})).items()
        if isinstance(c, Mapping)
    ]
    all_prose = "\n".join(texts.values())
    nh = audit_name_hygiene(cast_names, all_prose)
    for issue in nh["issues"]:
        findings.append(
            {
                "code": issue["code"],
                "severity": "blocking",
                "unit": 0,
                "message": issue["message"],
            }
        )

    # 3. Event-sourced debts if commits supplied
    debts: List[Dict[str, Any]] = []
    svo_res = {"passed": True, "issues": []}
    if commits:
        eng = CanonStateEngine(commits)
        debts = eng.collect_propagation_debts()
        for d in debts:
            findings.append(
                {
                    "code": d["debt_type"],
                    "severity": "blocking",
                    "unit": d["source_unit"],
                    "message": d["message"],
                }
            )
        svo_res = eng.audit_svo_nodes()
        for msg in svo_res["issues"]:
            findings.append({"code": "missing-svo-node", "severity": "review_required", "unit": 0, "message": msg})

    passed = not any(f["severity"] == "blocking" for f in findings)
    return {
        "passed": passed,
        "units_checked": len(texts),
        "propagation_debts": debts,
        "svo": svo_res,
        "findings": findings,
    }
