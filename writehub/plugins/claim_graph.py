"""Next-gen 5-tuple polarity, entity-swap, SI-unit & FinGround arithmetic claim graph."""

from __future__ import annotations

import re
from itertools import chain, combinations
from typing import Any, Dict, List, Optional, Set, Tuple

from ..kernel._cap_handlers import module_manifest
from ..kernel._quant import QUANTITY_RE, extract_5tuples, values_close
from ..kernel.contracts import EvidenceFact, EvidenceLedger, SCHEMA_VERSION
from ..kernel.fast_core import WS_RE, get_ir
from ..kernel.module_bus import invoke_capability

MODULE_MANIFEST = module_manifest(
    "claim_graph", "plugin", fallback="skip_in_audit",
    uses_slots=["nli_verifier"],
)

_CLAUSE_SPLIT_RE = re.compile(r"[。！？!?；;\n]+|(?<!\d)\.\s+")
_SIGNAL_RE = re.compile(r"(?:\d|[¥$元秒天%]|小时|版本|ms|v\d|http\s*\d{3}|通过|支持|内置|零依赖|最[大小高快强低])", re.I)
_HEDGE_RE = re.compile(r"(?:可能|或许|估计|大概|通常|倾向于|建议|个人觉得|\b(?:might|maybe|likely|estimate|suggest|recommend|probably)\b)", re.I)
_OPINION_ABSTAIN_RE = re.compile(r"(?:感觉|觉得|看来|读起来|更顺手|更克制|更优雅|值得尝试|体验更好|主观|审美|\b(?:feels?|seems?|looks?\s+(?:cleaner|calmer|better)|easier\s+to\s+read|in\s+my\s+view|worth\s+trying|more\s+readable|calmer|elegant)\b)", re.I)
_RATIO_CUE_RE = re.compile(r"(?:\bspeedup\b|\bfaster\b|\bslower\b|提速|加速|倍率|提升|缩减|降至|dropped)", re.I)
_SPEEDUP_CUE_RE = re.compile(r"(?:\bspeedup\b|\bfaster\b|提速|加速)", re.I)
_DELTA_PCT_CUE_RE = re.compile(r"(?:\breduction\b|\bdecreas(?:e[sd]?|ing)\b|\bincreas(?:e[sd]?|ing)\b|\bdrop(?:ped|s)?\b|\bcut(?:s|ting)?\b|\bgrowth\b|\bgrew\b|\brose\b|下降|降低|缩减|减少|提升|增长|上升|增加|降幅|增幅)", re.I)


def _fallback_ledger(source_text: str) -> EvidenceLedger:
    led = EvidenceLedger(source_label="claim_graph")
    for idx, m in enumerate(QUANTITY_RE.finditer(source_text), start=1):
        raw = m.group(0).strip()
        if raw:
            ctx = source_text[max(0, m.start() - 28) : min(len(source_text), m.end() + 28)].replace("\n", " ").strip()
            led.facts.append(EvidenceFact(f"EV-{idx:03d}", "number_unit", raw, WS_RE.sub("", raw).lower(), ctx, "claim_graph"))
    return led


def _split_atomic_claims(text: str, ir: Any = None, *, light: bool = False) -> List[Dict[str, Any]]:
    ir_obj = ir if ir is not None else get_ir(text)
    masked = ir_obj.masked_body
    if not _SIGNAL_RE.search(masked):
        return []
    start, claims = 0, []
    if light:
        raw_offset = len(ir_obj.masked) - len(masked)
        line_no = ir_obj.raw.count("\n", 0, raw_offset) + 1
        for sep in chain(_CLAUSE_SPLIT_RE.finditer(masked), (None,)):
            end = sep.start() if sep else len(masked)
            raw_seg = masked[start:end]
            seg = raw_seg.strip()
            if len(seg) >= 2 and seg[0] not in "#|-*" and _SIGNAL_RE.search(seg):
                lead_nl = raw_seg[: raw_seg.find(seg[0])].count("\n")
                claims.append({"claim_id": f"C{len(claims) + 1}", "text": seg[:240], "line": line_no + lead_nl})
            line_no += raw_seg.count("\n") + (sep.group(0).count("\n") if sep else 0)
            start = sep.end() if sep else end
        return claims
    for sep in chain(_CLAUSE_SPLIT_RE.finditer(masked), (None,)):
        end = sep.start() if sep else len(masked)
        raw_seg = masked[start:end]
        offset = start
        start = sep.end() if sep else end
        seg = raw_seg.strip()
        if len(seg) < 2 or seg[0] in "#|-*" or not _SIGNAL_RE.search(seg):
            continue
        line = ir_obj.line_at(offset + raw_seg.index(seg), "body")
        claims.append({
            "claim_id": f"C{len(claims) + 1}",
            "text": seg[:240],
            "line": line,
            "tuples": extract_5tuples(seg),
            "hedged": bool(_HEDGE_RE.search(seg)),
        })
    return claims


_DerivedValues = Dict[float, Tuple[str, str]]
_DerivedDeltas = List[Tuple[float, int, Tuple[str, str]]]


def _derive_arithmetic(evidence: List[Tuple[str, Dict[str, Any]]]) -> Tuple[_DerivedValues, _DerivedValues, _DerivedDeltas]:
    groups: Dict[str, list] = {}
    for fid, item in evidence:
        unit, value = str(item["unit"]), float(item["value"])
        if unit not in ("", "x", "%", "http_status") and value > 0:
            groups.setdefault(unit, []).append((fid, value, set(item.get("entities") or ())))
    ratios, speedups, deltas = {}, {}, []
    for unit, items in groups.items():
        for (left, a, e1), (right, b, e2) in combinations(items, 2):
            if e1 and e2 and e1 != e2 and ("unrelated" in (e1 | e2) or (
                e1.isdisjoint(e2) and any(x.startswith("service_") for x in e1)
                and any(x.startswith("service_") for x in e2)
            )):
                continue
            sources = (left, right)
            if min(a, b) > 1e-9:
                ratios.setdefault(max(a, b) / min(a, b), sources)
            if a > 1e-9:
                ddir = 1 if b > a else (-1 if b < a else 0)
                deltas.append((abs(b - a) / a * 100, ddir, sources))
                if unit == "ms" and b < a:
                    speedups.setdefault(a / b, sources)
                elif unit != "ms" and b > a:
                    speedups.setdefault(b / a, sources)
    return ratios, speedups, deltas


def _pol_or_dir_inverted(ct: Dict[str, Any], et: Dict[str, Any]) -> Optional[str]:
    c_pol, e_pol = int(ct.get("polarity", 0)), int(et.get("polarity", 0))
    if c_pol != 0 and e_pol != 0 and c_pol != e_pol:
        return f"polarity_inverted on {ct['raw']}: draft={c_pol:+d} vs evidence={e_pol:+d}"
    c_dir, e_dir = int(ct.get("direction", 0)), int(et.get("direction", 0))
    if c_dir != 0 and e_dir != 0 and c_dir != e_dir:
        return f"direction_inverted on {ct['raw']}: draft={c_dir:+d} vs evidence={e_dir:+d}"
    return None


def _match_tuple(
    ct: Dict[str, Any],
    ev_tuples: List[Tuple[str, Dict[str, Any]]],
    arith: Tuple[_DerivedValues, _DerivedValues, _DerivedDeltas],
    claim_text: str,
) -> Tuple[str, List[str], str]:
    c_val, c_unit, c_subj = float(ct["value"]), str(ct["unit"]), set(ct["subjects"])
    c_ent = set(ct.get("entities") or ())
    any_ratios, speedup_ratios, delta_pcts = arith
    has_ratio_cue = bool(_RATIO_CUE_RE.search(claim_text))
    wants_speedup = bool(_SPEEDUP_CUE_RE.search(claim_text))
    has_delta_cue = bool(_DELTA_PCT_CUE_RE.search(claim_text))
    same_unit = [(fid, et) for fid, et in ev_tuples if (et["unit"] == c_unit or (not c_unit and not et["unit"]) or (not et["unit"] and c_unit == "users") or (not c_unit and et["unit"] == "users"))]
    for field, wanted in (("entities", c_ent), ("subjects", c_subj)):
        if not wanted:
            continue
        scored = [(len(wanted.intersection(et.get(field) or ())), fid, et) for fid, et in same_unit]
        best = max((score for score, _, _ in scored), default=0)
        if not best:
            continue
        closest = [(fid, et) for score, fid, et in scored if score == best]
        exact = [(fid, et) for fid, et in closest if values_close(c_val, float(et["value"]))]
        if exact:
            for _, et in exact:
                if inv := _pol_or_dir_inverted(ct, et):
                    return ("contradicted", [], inv)
            return ("supported", [fid for fid, _ in exact], "")
        if c_unit == "%" and has_delta_cue and any(values_close(c_val, dp, rel_tol=0.025) for dp, _, _ in delta_pcts):
            continue
        swapped = any(values_close(c_val, float(et["value"])) for _, et in same_unit)
        tag = "entity_metric_swapped" if swapped else "value_mismatch"
        return ("contradicted", [], f"{tag}: '{ct['clause'][:40]}' has {ct['raw']}, evidence has {closest[0][1]['raw']}")

    val_matches = [(fid, et) for fid, et in same_unit if values_close(c_val, float(et["value"]))]
    if not val_matches and not c_unit:
        val_matches = [(fid, et) for fid, et in ev_tuples if values_close(c_val, float(et["value"])) and et["unit"] in ("", "items", "users", "tests", "modules")]
    if val_matches:
        for fid, et in val_matches:
            if (inv := _pol_or_dir_inverted(ct, et)):
                return ("contradicted", [], inv)
        return ("supported", [fid for fid, _ in val_matches], "")

    if c_unit == "x" and (has_ratio_cue or any_ratios):
        valid_pool = speedup_ratios if wants_speedup else any_ratios
        for ratio, sources in valid_pool.items():
            if values_close(c_val, ratio, rel_tol=0.03):
                return ("supported", list(sources), "")
        if any_ratios:
            return ("contradicted", [], f"arithmetic_or_direction_mismatch: claimed {c_val:g}x speedup vs evidence")

    if c_unit == "%" and has_delta_cue and delta_pcts:
        c_dir = int(ct.get("direction", 0))
        dir_conflict = False
        for delta, ddir, sources in delta_pcts:
            if values_close(c_val, delta, rel_tol=0.025):
                if c_dir != 0 and ddir != 0 and c_dir != ddir:
                    dir_conflict = True
                    continue
                return ("supported", list(sources), "")
        if dir_conflict:
            return ("contradicted", [], f"delta_direction_mismatch: claimed {c_dir:+d} {c_val:g}% contradicts evidence change direction")
        return ("contradicted", [], f"delta_pct_mismatch: claimed {c_val:g}% vs derived {delta_pcts[0][0]:.2g}%")

    if c_unit and same_unit:
        exp_vals = ", ".join(dict.fromkeys(et["raw"] for _, et in same_unit[:3]))
        return ("contradicted", [], f"expected {exp_vals}, saw {ct['raw']}")
    return ("unverified", [], f"ungrounded quantity: {ct['raw']}")


def build_claim_evidence_graph(
    draft_text: str,
    evidence_text: str = "",
    *,
    evidence_ledger: Optional[EvidenceLedger] = None,
    strict_provenance: bool = True,
    doc_ir: Any = None,
    use_local_nli: bool = False,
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
    ev_tuples: List[Tuple[str, Dict[str, Any]]] = []
    seen_ev: Set[Tuple[str, float, str]] = set()
    if evidence_text.strip():
        fid_by_raw = {f.raw_value: f.fact_id for f in ledger.facts}
        fid_by_norm = {WS_RE.sub("", f.raw_value).lower(): f.fact_id for f in ledger.facts}
        for et in extract_5tuples(evidence_text):
            norm_et = WS_RE.sub("", str(et["raw"])).lower()
            fid = fid_by_raw.get(et["raw"]) or fid_by_norm.get(norm_et)
            if fid is None:
                fid = ledger.facts[0].fact_id if ledger.facts else "EV-001"
            sig = (str(et["clause"]), float(et["value"]), str(et["unit"]))
            if sig not in seen_ev:
                seen_ev.add(sig)
                ev_tuples.append((fid, et))
    else:
        for f in ledger.facts:
            for et in extract_5tuples(f"{f.context}" if f.raw_value in f.context else f"{f.raw_value} {f.context}"):
                sig = (str(et["clause"]), float(et["value"]), str(et["unit"]))
                if sig not in seen_ev:
                    seen_ev.add(sig)
                    ev_tuples.append((f.fact_id, et))

    needs_arithmetic = any(t["unit"] in ("x", "%") for claim in claims for t in claim["tuples"])
    global_arith = _derive_arithmetic(ev_tuples) if needs_arithmetic else ({}, {}, [])
    nodes, edges, matched_fids = [], [], set()
    sup = con = unv = hdg = 0

    for c in claims:
        ctups = c["tuples"]
        m_ids: List[str] = []
        conflict = ""
        st = "unverified"
        if ctups:
            statuses: List[str] = []
            unm: List[str] = []
            for ct in ctups:
                t_st, fids, msg = _match_tuple(ct, ev_tuples, global_arith, c["text"])
                statuses.append(t_st)
                if t_st == "supported":
                    real_fids = [x for x in fids if x != "DERIVED"]
                    m_ids.extend(real_fids)
                    matched_fids.update(real_fids)
                elif t_st == "contradicted" and not conflict:
                    conflict = msg
                elif t_st == "unverified":
                    unm.append(ct["raw"])
            if "contradicted" in statuses:
                st, con = "contradicted", con + 1
            elif statuses and all(s == "supported" for s in statuses):
                st, sup = "supported", sup + 1
                edges.extend({"claim_id": c["claim_id"], "fact_id": fid, "relation": "entails"} for fid in dict.fromkeys(m_ids))
            elif c["hedged"] and "contradicted" not in statuses and not strict_provenance:
                st, hdg = "hedged_opinion", hdg + 1
            else:
                st, unv, conflict = "unverified", unv + 1, f"ungrounded numbers: {', '.join(unm[:4])}"
        elif c["hedged"]:
            st, hdg = "hedged_opinion", hdg + 1
        elif _OPINION_ABSTAIN_RE.search(c["text"]):
            st, hdg = "abstained_opinion", hdg + 1
        else:
            cw = {w.lower() for w in re.findall(r"[A-Za-z0-9_]{3,}|[\u4e00-\u9fff]{2,}", c["text"])}
            ov = [f.fact_id for f in ledger.facts if any(w in f"{f.raw_value} {f.context}".lower() for w in cw)]
            if ov:
                st, sup = "supported", sup + 1
                matched_fids.update(ov)
                m_ids.extend(ov[:1])
                edges.append({"claim_id": c["claim_id"], "fact_id": ov[0], "relation": "entails"})
            else:
                st, unv = "unverified", unv + 1

        if use_local_nli and st == "unverified" and evidence_text.strip():
            nli = invoke_capability(
                "nli_entailment",
                {"claim": c["text"], "evidence": evidence_text[:2000]},
                fallback_fn=lambda: {"status": "unavailable"},
            )["result"]
            if isinstance(nli, dict):
                nli_v = str(nli.get("verdict") or nli.get("label") or "").lower()
                if nli_v in ("entailed", "entailment"):
                    st, unv, sup, conflict = "supported", max(0, unv - 1), sup + 1, ""
                elif nli_v in ("contradicted", "contradiction"):
                    st, unv, con, conflict = "contradicted", max(0, unv - 1), con + 1, str(nli.get("reason", "local_nli_contradiction"))

        nodes.append({
            "claim_id": c["claim_id"], "line": c["line"], "text": c["text"], "status": st,
            "matched_facts": list(dict.fromkeys(m_ids)), "conflict": conflict,
            "need_action": "" if st in ("supported", "hedged_opinion", "abstained_opinion") else f"[NEED: 核验命题 {c['claim_id']}「{c['text'][:48]}」的一手出处]",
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
