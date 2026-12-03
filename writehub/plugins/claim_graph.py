"""Atomic claim-evidence entailment graph builder for WriteHub v4.0."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from ..kernel.contracts import EvidenceFact, EvidenceLedger, SCHEMA_VERSION
from ..kernel.fast_core import WS_RE, get_ir
from ..kernel.module_bus import invoke_capability

MODULE_MANIFEST = {
    "id": "claim_graph",
    "slot": "plugin",
    "version": "4.0.0",
    "capabilities": ["claim_graph:build"],
    "uses_slots": ["nli_verifier"],
    "fallback": "skip_in_audit",
}

_CLAUSE_SPLIT_RE = re.compile(r"[。！？!?；;\n]+|\.\s+")
_CLAIM_NUM_RE = re.compile(r"\d+(?:\.\d+)?%?")
_SIGNAL_RE = re.compile(r"(?:\d|[¥$元秒天%]|小时|版本|ms|v\d|http\s*\d{3}|通过|支持|内置|零依赖|最[大小高快强低])", re.I)
_HEDGE_RE = re.compile(r"(?:可能|或许|估计|大概|通常|倾向于|建议|个人觉得|\b(?:might|maybe|likely|estimate|suggest|recommend|probably)\b)", re.I)
_UNIT_NUM_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*(%|ms|us|ns|s|sec|min|hr|hz|khz|mhz|ghz|kb|mb|gb|tb|pb|fps|qps|rps|bps|cny|usd|rmb|port|scripts?|files?|modules?|tests?|items?|cards?|(?![A-Za-z])x|个(?:文件|脚本|模块|测试|月)|项(?:测试|单测)?|张(?:图|卡片)?|分钟|小时|毫秒|微秒|(?![的了和与或在是有及而到把被向对将从，。！？\s])[\u4e00-\u9fff]{1,2})?(?![A-Za-z])",
    re.I,
)
_NUM_RE = re.compile(r"\d+(?:\.\d+)?")
_CG_UA = {
    "sec": "s", "secs": "s", "hr": "h", "hrs": "h", "毫秒": "ms", "秒": "s", "分钟": "min", "小时": "h",
    "script": "scripts", "个脚本": "scripts", "file": "files", "个文件": "files", "module": "modules",
    "个模块": "modules", "test": "tests", "个测试": "tests", "项测试": "tests", "项单测": "tests",
    "item": "items", "项": "items", "card": "cards", "张图": "cards", "张卡片": "cards",
}


def _extract_unit_pairs(text: str) -> List[Tuple[str, str]]:
    return [(n, _CG_UA.get(u.lower().strip(), u.lower().strip())) for n, u in _UNIT_NUM_RE.findall(text) if u.strip() or "." in n]


def _fallback_ledger(source_text: str) -> EvidenceLedger:
    led = EvidenceLedger(source_label="claim_graph")
    for idx, m in enumerate(_UNIT_NUM_RE.finditer(source_text), start=1):
        raw = m.group(0).strip()
        if raw:
            ctx = source_text[max(0, m.start() - 24): min(len(source_text), m.end() + 24)].replace("\n", " ").strip()
            led.facts.append(EvidenceFact(f"EV-{idx:03d}", "number_unit", raw, WS_RE.sub("", raw).lower(), ctx, "claim_graph"))
    return led


def _split_atomic_claims(text: str, ir: Any = None, *, light: bool = False) -> List[Dict[str, Any]]:
    ir_obj = ir if ir is not None else get_ir(text)
    masked, raw_nl = ir_obj.masked_body, ir_obj.raw_nl
    nl_n, nl_i, cur, claims = len(raw_nl), 0, 0, []
    for raw_seg in _CLAUSE_SPLIT_RE.split(masked):
        if len(raw_seg) < 2:
            continue
        seg = raw_seg.strip()
        if not seg or seg[0] in "#|-*" or len(seg) < 2 or not _SIGNAL_RE.search(seg):
            continue
        pos = masked.find(seg, cur)
        if pos >= 0:
            cur = pos + len(seg)
            while nl_i < nl_n and raw_nl[nl_i] <= pos:
                nl_i += 1
            line = nl_i + 1
        else:
            line = ir_obj.line_at(max(0, masked.find(seg)), "raw")
        if light:
            claims.append({"claim_id": f"C{len(claims) + 1}", "text": seg[:220], "line": line})
        else:
            has_d = any(ch.isdigit() for ch in seg)
            claims.append({
                "claim_id": f"C{len(claims) + 1}", "text": seg[:220], "line": line,
                "numbers": _CLAIM_NUM_RE.findall(seg) if has_d else [],
                "unit_pairs": _extract_unit_pairs(seg) if has_d else [],
                "hedged": bool(_HEDGE_RE.search(seg)),
            })
    return claims


def build_claim_evidence_graph(
    draft_text: str,
    evidence_text: str = "",
    *,
    evidence_ledger: Optional[EvidenceLedger] = None,
    strict_provenance: bool = True,
    doc_ir: Any = None,
) -> Dict[str, Any]:
    ledger = evidence_ledger
    if ledger is None and evidence_text.strip():
        ledger = invoke_capability(
            "evidence_lock:extract_ledger",
            {"source_text": evidence_text, "source_label": "claim_graph"},
            fallback_fn=lambda: _fallback_ledger(evidence_text),
        )["result"]
    ir_obj = doc_ir if doc_ir is not None else get_ir(draft_text)
    if ledger is None:
        claims = _split_atomic_claims(draft_text, ir_obj, light=True)
        return {
            "schema_version": SCHEMA_VERSION, "skipped": True, "claims_count": len(claims),
            "supported_count": 0, "contradicted_count": 0, "unverified_count": len(claims),
            "factuality_precision": 1.0 if not claims else 0.0, "factuality_recall": 0.0, "factuality_f1": 0.0,
            "nodes": [{"claim_id": c["claim_id"], "status": "unverified", "line": c["line"], "text": c["text"]} for c in claims],
            "edges": [],
        }
    claims = _split_atomic_claims(draft_text, ir_obj, light=False)
    fact_norms = [(f.fact_id, f.raw_value, f.normalized, f.context) for f in ledger.facts]
    ev_umap: Dict[str, List[Tuple[str, str]]] = {}
    for fid, raw_v, _, ctx in fact_norms:
        for num, unit in _extract_unit_pairs(f"{raw_v} {ctx}"):
            if unit:
                ev_umap.setdefault(unit, []).append((num, fid))
    nodes, edges, matched_fids = [], [], set()
    sup = con = unv = hdg = 0
    for c in claims:
        c_nums = [re.sub(r"%$", "", x) for x in c["numbers"]]
        u_for_n: Dict[str, List[str]] = {}
        for unum, uunit in c["unit_pairs"]:
            if uunit:
                u_for_n.setdefault(unum, []).append(uunit)
        m_ids, unm, conflict = [], [], ""
        for num in c_nums:
            raw_units = u_for_n.get(num, ())
            if raw_units:
                hits = [fid for u in raw_units for ev_n, fid in ev_umap.get(u, ()) if ev_n == num]
            else:
                hits = [fid for fid, _, nv, ctx in fact_norms if num in _NUM_RE.findall(f"{nv} {ctx}")]
            (m_ids.extend(hits), matched_fids.update(hits)) if hits else unm.append(num)
        for num, unit in c["unit_pairs"]:
            if unit and unit in ev_umap:
                vals = [p[0] for p in ev_umap[unit]]
                if vals and num not in vals:
                    conflict = f"expected {', '.join(vals[:3])}{unit}, saw {num}{unit}"
                    con += 1
                    break
        if conflict:
            st = "contradicted"
        elif m_ids and not unm:
            st, sup = "supported", sup + 1
            edges.extend({"claim_id": c["claim_id"], "fact_id": fid, "relation": "entails"} for fid in dict.fromkeys(m_ids))
        elif unm:
            st, unv, conflict = "unverified", unv + 1, f"ungrounded numbers: {', '.join(unm[:4])}"
        elif c["hedged"]:
            st, hdg = "hedged_opinion", hdg + 1
        elif not c_nums:
            cw = {w.lower() for w in re.findall(r"[A-Za-z0-9_]{3,}|[\u4e00-\u9fff]{2,}", c["text"])}
            ov = [fid for fid, rv, _, ctx in fact_norms if any(w in f"{rv} {ctx}".lower() for w in cw)]
            if ov:
                st, sup = "supported", sup + 1
                matched_fids.update(ov)
                edges.append({"claim_id": c["claim_id"], "fact_id": ov[0], "relation": "entails"})
            else:
                st, unv = "unverified", unv + 1
        else:
            st, unv = "unverified", unv + 1
        nodes.append({
            "claim_id": c["claim_id"], "line": c["line"], "text": c["text"], "status": st,
            "matched_facts": list(dict.fromkeys(m_ids)), "conflict": conflict,
            "need_action": "" if st in ("supported", "hedged_opinion") else f"[NEED: 核验命题 {c['claim_id']}「{c['text'][:48]}」的一手出处]",
        })
    v_tot = max(1, sup + con + unv)
    prec = round(sup / v_tot, 3) if claims else 1.0
    rec = round(len(matched_fids) / max(1, len(ledger.facts)), 3) if ledger.facts else 1.0
    f1 = round((2 * prec * rec) / (prec + rec), 3) if (prec + rec) > 0 else 0.0
    return {
        "schema_version": SCHEMA_VERSION, "skipped": False,
        "passed": con == 0 and (not strict_provenance or unv == 0),
        "claims_count": len(claims), "supported_count": sup, "contradicted_count": con,
        "hedged_count": hdg, "unverified_count": unv, "factuality_precision": prec,
        "factuality_recall": rec, "factuality_f1": f1, "nodes": nodes, "edges": edges,
    }


__all__ = ["MODULE_MANIFEST", "build_claim_evidence_graph"]
