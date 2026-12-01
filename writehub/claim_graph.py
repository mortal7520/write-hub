"""SAFE / FActScore atomic claim decomposition and bipartite claim-to-evidence alignment graph."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Mapping, Optional

from .contracts import EvidenceLedger, SCHEMA_VERSION
from .evidence_lock import extract_evidence_ledger
from .rule_engine import mask_protected_spans, strip_frontmatter

_CLAUSE_SPLIT_RE = re.compile(r"(?<=[。！？!?；;])\s*|(?<=\.)\s+|\n+")
_CLAIM_NUM_RE = re.compile(r"\d+(?:\.\d+)?%?")
_CLAIM_SIGNAL_RE = re.compile(
    r"(?:\d+(?:\.\d+)?|¥|\$|元|秒|ms|小时|天|%|版本|v\d+|HTTP\s*\d{3}|通过|支持|内置|零依赖|最[大小高快强低])",
    re.IGNORECASE,
)
_HEDGED_OPINION_RE = re.compile(
    r"(?:可能|或许|估计|大概|通常|倾向于|建议|个人觉得|\b(?:might|maybe|likely|estimate|suggest|recommend|probably)\b)",
    re.IGNORECASE,
)
_UNIT_NUM_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*(%|ms|gb|mb|kb|tb|port|端口|[A-Za-z]{1,6}|(?![的了和与或在是有及而到把被向对将从，。！？\s])[\u4e00-\u9fff]{1,2})?",
    re.IGNORECASE,
)


def _extract_unit_pairs(text: str) -> List[tuple[str, str]]:
    pairs: List[tuple[str, str]] = []
    for num, unit in _UNIT_NUM_RE.findall(text):
        u = unit.lower().strip()
        if u or "." in num:
            pairs.append((num, u))
    return pairs


def _split_atomic_claims(text: str) -> List[Dict[str, Any]]:
    masked = strip_frontmatter(mask_protected_spans(text))
    claims: List[Dict[str, Any]] = []
    for raw_seg in _CLAUSE_SPLIT_RE.split(masked):
        seg = raw_seg.strip()
        if len(seg) < 6 or seg.startswith(("#", "|", "-", "*")):
            continue
        if not _CLAIM_SIGNAL_RE.search(seg):
            continue
        line_no = masked[: max(0, masked.find(seg))].count("\n") + 1
        claims.append(
            {
                "claim_id": f"C{len(claims) + 1}",
                "text": seg[:220],
                "line": line_no,
                "numbers": _CLAIM_NUM_RE.findall(seg),
                "unit_pairs": _extract_unit_pairs(seg),
                "hedged": bool(_HEDGED_OPINION_RE.search(seg)),
            }
        )
    return claims


def build_claim_evidence_graph(
    draft_text: str,
    evidence_text: str = "",
    *,
    evidence_ledger: Optional[EvidenceLedger] = None,
    strict_provenance: bool = True,
) -> Dict[str, Any]:
    """Decompose draft prose into atomic claims and align against EvidenceLedger anchors."""
    ledger = evidence_ledger
    if ledger is None and evidence_text.strip():
        ledger = extract_evidence_ledger(evidence_text, source_label="claim_graph")

    claims = _split_atomic_claims(draft_text)
    if ledger is None:
        return {
            "schema_version": SCHEMA_VERSION,
            "skipped": True,
            "claims_count": len(claims),
            "supported_count": 0,
            "contradicted_count": 0,
            "unverified_count": len(claims),
            "factuality_precision": 1.0 if not claims else 0.0,
            "factuality_recall": 0.0,
            "factuality_f1": 0.0,
            "nodes": [{"claim_id": c["claim_id"], "status": "unverified", "line": c["line"], "text": c["text"]} for c in claims],
            "edges": [],
        }

    fact_norms = [(f.fact_id, f.raw_value, f.normalized, f.context) for f in ledger.facts]
    ev_unit_map: Dict[str, List[tuple[str, str]]] = {}
    all_ev_nums = set()
    for fid, raw_v, norm_v, ctx in fact_norms:
        for d in re.findall(r"\d+(?:\.\d+)?", norm_v):
            all_ev_nums.add(d)
        for num, unit in _extract_unit_pairs(f"{raw_v} {ctx}"):
            if unit:
                ev_unit_map.setdefault(unit, []).append((num, fid))

    nodes: List[Dict[str, Any]] = []
    edges: List[Dict[str, str]] = []
    matched_fact_ids = set()
    supported = 0
    contradicted = 0
    unverified = 0
    hedged = 0

    for c in claims:
        c_nums = [re.sub(r"%$", "", x) for x in c["numbers"]]
        matched_ids: List[str] = []
        unmatched_nums: List[str] = []
        conflict_detail = ""

        # Reconcile every numeric claim token individually against evidence facts
        for num in c_nums:
            num_matched = False
            for fid, _, norm_v, _ in fact_norms:
                if num in re.findall(r"\d+(?:\.\d+)?", norm_v):
                    matched_ids.append(fid)
                    matched_fact_ids.add(fid)
                    num_matched = True
            if not num_matched:
                unmatched_nums.append(num)

        # Check metric-unit conflict across open CJK/Latin unit map (every unit in evidence must match)
        for num, unit in c["unit_pairs"]:
            if unit and unit in ev_unit_map and num not in all_ev_nums:
                ev_vals = [pair[0] for pair in ev_unit_map[unit]]
                if ev_vals and num not in ev_vals:
                    conflict_detail = f"expected {', '.join(ev_vals[:3])}{unit}, saw {num}{unit}"
                    contradicted += 1
                    break

        if conflict_detail:
            status = "contradicted"
        elif matched_ids and not unmatched_nums:
            status = "supported"
            supported += 1
            for fid in dict.fromkeys(matched_ids):
                edges.append({"claim_id": c["claim_id"], "fact_id": fid, "relation": "entails"})
        elif unmatched_nums:
            status = "unverified"
            unverified += 1
            conflict_detail = f"ungrounded numbers: {', '.join(unmatched_nums[:4])}"
        elif c["hedged"]:
            status = "hedged_opinion"
            hedged += 1
        elif not c_nums:
            # Qualitative assertion without explicit number; mark supported if key token overlaps context
            c_words = {w.lower() for w in re.findall(r"[A-Za-z0-9_]{3,}|[\u4e00-\u9fff]{2,}", c["text"])}
            ov_fids = [
                fid
                for fid, raw_v, _, ctx in fact_norms
                if any(w in f"{raw_v} {ctx}".lower() for w in c_words)
            ]
            if ov_fids:
                status = "supported"
                supported += 1
                matched_fact_ids.update(ov_fids)
                edges.append({"claim_id": c["claim_id"], "fact_id": ov_fids[0], "relation": "entails"})
            else:
                status = "unverified"
                unverified += 1
        else:
            status = "unverified"
            unverified += 1

        nodes.append(
            {
                "claim_id": c["claim_id"],
                "line": c["line"],
                "text": c["text"],
                "status": status,
                "matched_facts": list(dict.fromkeys(matched_ids)),
                "conflict": conflict_detail,
                "need_action": "" if status in ("supported", "hedged_opinion") else f"[NEED: 核验命题 {c['claim_id']}「{c['text'][:48]}」的一手出处]",
            }
        )

    verifiable_total = max(1, supported + contradicted + unverified) if (supported + contradicted + unverified) > 0 else 1
    precision = round(supported / verifiable_total, 3) if claims else 1.0
    total_ev = max(1, len(ledger.facts))
    recall = round(len(matched_fact_ids) / total_ev, 3) if ledger.facts else 1.0
    f1 = round((2 * precision * recall) / (precision + recall), 3) if (precision + recall) > 0 else 0.0

    passed = (contradicted == 0) and (not strict_provenance or unverified == 0)
    return {
        "schema_version": SCHEMA_VERSION,
        "skipped": False,
        "passed": passed,
        "claims_count": len(claims),
        "supported_count": supported,
        "contradicted_count": contradicted,
        "hedged_count": hedged,
        "unverified_count": unverified,
        "factuality_precision": precision,
        "factuality_recall": recall,
        "factuality_f1": f1,
        "nodes": nodes,
        "edges": edges,
    }


__all__ = ["build_claim_evidence_graph"]
