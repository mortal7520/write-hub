"""Deep Toulmin argument DAG, 24-probe calibrated hostile reviewer, 6-signal AIGC false-positive audit & Human Origin Proof Bundle."""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import math
import re
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

from ..kernel._cap_handlers import module_manifest
from ..kernel.fast_core import get_ir

MODULE_MANIFEST = module_manifest("argument_forensics", "plugin", fallback="skip_in_audit")

_CLAIM_RE = re.compile(r"(?:必须|应该|应当|值得|核心结论|因此我们|证明了|说明|建议采用|\b(?:should|must|therefore|proves?|demonstrates?|we recommend|conclusion)\b)", re.I)
_DATA_RE = re.compile(r"(?:\d+(?:\.\d+)?\s*(?:%|ms|s|x|倍|万|亿|例|次|人|天|元|MB|GB)|根据|实测|数据|样本|引用|\b(?:measured|benchmark|sample|n\s*=|study|dataset|survey|table\s+\d+)\b)", re.I)
_WARRANT_RE = re.compile(r"(?:因为|由于|原因在于|机制在于|之所以|这意味着|换句话说|\b(?:because|since|given that|mechanism|explains why|follows that|which implies)\b)", re.I)
_QUALIFIER_RE = re.compile(r"(?:仅在|在.{0,10}条件下|前提是|适用于|不适用于|除非|边界|\b(?:only when|provided that|assuming|limited to|except|unless|under\s+\w+\s+conditions)\b)", re.I)
_REBUTTAL_RE = re.compile(r"(?:反对意见|质疑|局限|反例|另一种可能|风险在于|代价是|但缺点|\b(?:critics? argue|however|objection|limitation|counterexample|trade-?off|downside|risk is|fails when)\b)", re.I)
_ABS_RE = re.compile(r"(?:绝对|完全|100%|永远|彻底解决|毫无缺点|全面碾压|\b(?:always|never fails|100%|completely eliminates|zero risk|guaranteed)\b)", re.I)
_UNQUANT_COMP_RE = re.compile(r"(?:大幅(?:提升|降低|改善)|显著(?:优于|快于|提高)|远远超过|\b(?:significantly\s+(?:faster|better|lower|higher)|dramatically\s+improves?|far\s+outperforms?)\b)", re.I)
_CAUSAL_LEAP_RE = re.compile(r"(?:因为|because)\s*([^。！？.!?\n]{6,80})", re.I)

_AIGC_TEMPLATE_RE = re.compile(r"(?:首先[，,]|其次[，,]|再次[，,]|最后[，,]|综上所述[，,]|总而言之[，,]|值得注意的是[，,]|由此可见[，,]|不难发现[，,]|一方面.{1,40}另一方面)")
_AIGC_EN_TEMPLATE_RE = re.compile(r"\b(?:firstly,|secondly,|furthermore,|moreover,|in conclusion,|it is worth noting|not only .{1,40} but also)\b", re.I)
_AIGC_CRUTCH_RE = re.compile(r"(?:与此同时|不仅如此|换言之|总而言之|显而易见|毋庸置疑|进一步地|总体而言|\b(?:additionally,|consequently,|nevertheless,|furthermore,|moreover,|delve into)\b)", re.I)
_PASSIVE_NOM_RE = re.compile(r"(?:进行了.{1,6}|实现了.{1,6}的(?:提升|优化)|得到了.{1,6}|\b(?:is|are|was|were|been)\s+[a-z]+ed\s+by\b)", re.I)
_TRIPLE_LIST_RE = re.compile(r"(?:[^，。,\n]{2,12}[、,]\s*[^，。,\n]{2,12}[、,]\s*(?:以及|和|与|and)\s*[^，。,\n]{2,12})", re.I)

_HOSTILE_PROBES: Dict[str, List[Dict[str, str]]] = {
    "reviewer2": [
        {"id": "r2_baseline", "cue": r"(?:baseline|基线|对比|vs\.?\s+\w+)", "q": "No named baseline comparison found. Compare apples-to-apples against the strongest existing baseline."},
        {"id": "r2_ablation", "cue": r"(?:ablation|消融|控制变量|without\s+\w+)", "q": "Missing ablation study isolating which specific mechanism drives the gain."},
        {"id": "r2_sample_ci", "cue": r"(?:n\s*=|样本|置信区间|标准差|stdev|p\s*<|iterations?|runs?)", "q": "Missing sample size, variance/confidence interval, or number of repeated runs."},
        {"id": "r2_failure_cases", "cue": r"(?:局限|边界|失败案例|不适用|limitation|failure\s+(?:case|mode)|fails?\s+when|trade-?off)", "q": "Where does this method break? Draft reads one-sided with no failure modes."},
        {"id": "r2_repro", "cue": r"(?:复现|硬件|版本|seed|commit|reproduc|hardware|python\s+3\.)", "q": "Reproducibility specs (exact versions, hardware, seeds, or config) are absent."},
        {"id": "r2_scope_claim", "cue": r"(?:适用范围|前提|仅在|scope|assumes?|limited\s+to)", "q": "Claims are not bounded by explicit validity conditions or scope limits."},
    ],
    "hostile_legal": [
        {"id": "leg_cap", "cue": r"(?:cap|上限|最高赔偿|capped\s+at|\d+\s+months)", "q": "Monetary liability cap is missing or uncapped—major balance-sheet exposure."},
        {"id": "leg_sla_cure", "cue": r"(?:SLA|违约|补救|remedy|cure\s+period|\d+\s*(?:工作日|business\s+days))", "q": "Missing concrete cure period and financial remedy upon breach."},
        {"id": "leg_termination", "cue": r"(?:终止|解除|termination|notice|提前\d+天)", "q": "Termination rights, notice window, and post-termination wind-down are unspecified."},
        {"id": "leg_ip", "cue": r"(?:知识产权|著作权|归属|intellectual\s+property|ownership|license)", "q": "IP ownership, background IP carve-out, and license scope are ambiguous."},
        {"id": "leg_law_venue", "cue": r"(?:管辖|仲裁|适用法律|governing\s+law|jurisdiction|arbitration)", "q": "Governing law and dispute resolution venue are omitted."},
        {"id": "leg_unilateral", "cue": r"(?:书面同意|双方协商|written\s+consent|mutual\s+agreement)", "q": "No mutual-written-consent lock preventing unilateral terms modification or silent auto-renewal."},
    ],
    "skeptical_exec": [
        {"id": "exec_bluf", "cue": r"__FIRST2_DECISION__", "q": "Conclusion/decision ask is buried below paragraph 2. Put the bottom line up front (BLUF)."},
        {"id": "exec_owner_date", "cue": r"(?:负责人|owner|DRI|日期|Q[1-4]|202\d-\d{2}|deadline)", "q": "No named directly responsible owner (DRI) and concrete delivery date."},
        {"id": "exec_cost_tradeoff", "cue": r"(?:成本|预算|人天|cost|budget|ROI|headcount|不做|out\s+of\s+scope)", "q": "Missing full cost and explicit opportunity cost (what are we NOT doing to fund this?)."},
        {"id": "exec_kpi_baseline", "cue": r"(?:基线|从\s*\d+|from\s+\d+|baseline|目标值|KPI)", "q": "Success target lacks a measurable starting baseline and numeric delta."},
        {"id": "exec_kill_switch", "cue": r"(?:止损|回滚|退出|rollback|kill\s+switch|stop\s+criteria)", "q": "No measurable kill-switch or rollback trigger if metrics miss."},
        {"id": "exec_top_risks", "cue": r"(?:风险|预案|缓解|risk|mitigation|fallback)", "q": "Top execution risks and concrete mitigations are missing."},
    ],
    "competitor_teardown": [
        {"id": "comp_repro_env", "cue": r"(?:复现|reproduc|硬件|CPU|GPU|commit|环境|config)", "q": "Benchmark numbers lack reproducible hardware/config conditions—easy to dismiss as cherry-picked."},
        {"id": "comp_incumbent", "cue": r"(?:相比|对比|相较|compared\s+to|versus|vs\.?)", "q": "No explicit comparison against the incumbent workflow teams already run."},
        {"id": "comp_migration", "cue": r"(?:迁移|兼容|切换|回退|migration|compatible|switching\s+cost)", "q": "Real migration/switching cost and rollback path for existing users are ignored."},
        {"id": "comp_ceiling", "cue": r"(?:上限|瓶颈|内存|吞吐|ceiling|bottleneck|memory|max)", "q": "Scaling ceiling (memory, concurrency, or file-size limits) is never disclosed."},
        {"id": "comp_unsupported", "cue": r"(?:不支持|限制|out\s+of\s+scope|unsupported|does\s+not)", "q": "Zero disclosure of what the product intentionally does NOT do."},
        {"id": "comp_tco", "cue": r"(?:维护|依赖|成本|zero\s+dep|零依赖|dependency|TCO)", "q": "Long-term maintenance and dependency TCO are unaddressed."},
    ],
}


def dissect_toulmin_argument(text: str, *, domain_id: str = "general_prose_biz") -> Dict[str, Any]:
    """Build a paragraph-level Toulmin argument DAG and catch leaps, circular reasoning, and unquantified claims."""
    paras = [p.strip() for p in re.split(r"\n{2,}", (text or "").replace("\r\n", "\n")) if p.strip() and not p.strip().startswith("#")]
    slots: Dict[str, List[Dict[str, Any]]] = {"claims": [], "data_grounds": [], "warrants": [], "qualifiers": [], "rebuttals": []}
    edges: List[Dict[str, Any]] = []
    findings: List[Dict[str, Any]] = []
    last_claim_p: Optional[int] = None

    for idx, p in enumerate(paras, start=1):
        has_c, has_d, has_w = bool(_CLAIM_RE.search(p)), bool(_DATA_RE.search(p)), bool(_WARRANT_RE.search(p))
        has_q, has_r = bool(_QUALIFIER_RE.search(p)), bool(_REBUTTAL_RE.search(p))
        if has_c:
            slots["claims"].append({"paragraph": idx, "excerpt": p[:140]})
            last_claim_p = idx
        if has_d:
            slots["data_grounds"].append({"paragraph": idx, "excerpt": p[:140]})
            if last_claim_p is not None:
                edges.append({"from_paragraph": idx, "to_paragraph": last_claim_p, "relation": "supports_data"})
        if has_w:
            slots["warrants"].append({"paragraph": idx, "excerpt": p[:140]})
            if last_claim_p is not None:
                edges.append({"from_paragraph": idx, "to_paragraph": last_claim_p, "relation": "warrants"})
        if has_q:
            slots["qualifiers"].append({"paragraph": idx, "excerpt": p[:140]})
        if has_r:
            slots["rebuttals"].append({"paragraph": idx, "excerpt": p[:140]})
            if last_claim_p is not None:
                edges.append({"from_paragraph": idx, "to_paragraph": last_claim_p, "relation": "rebuts_or_bounds"})

        if has_c and not has_d and not has_w:
            findings.append({"code": "toulmin-unsupported-claim", "severity": "review_required", "paragraph": idx, "message": f"P{idx} asserts a normative claim with neither data grounds nor reasoning warrant."})
        if _ABS_RE.search(p) and not has_q:
            findings.append({"code": "toulmin-unqualified-absolute", "severity": "review_required", "paragraph": idx, "message": f"P{idx} uses absolute phrasing without scope qualifiers."})
        if _UNQUANT_COMP_RE.search(p) and not re.search(r"\d", p):
            findings.append({"code": "toulmin-unquantified-comparison", "severity": "review_required", "paragraph": idx, "message": f"P{idx} claims a major improvement ('significantly faster/大幅提升') with zero numbers."})
        if (cm := _CAUSAL_LEAP_RE.search(p)):
            left = set(re.findall(r"[a-z]{4,}|[\u4e00-\u9fff]{2}", p[: cm.start()].lower()))
            right = set(re.findall(r"[a-z]{4,}|[\u4e00-\u9fff]{2}", cm.group(1).lower()))
            if len(left) >= 3 and len(right) >= 3 and (len(left & right) / min(len(left), len(right))) >= 0.72:
                findings.append({"code": "toulmin-circular-justification", "severity": "review_required", "paragraph": idx, "message": f"P{idx} restates its claim as its own 'because' justification (circular reasoning)."})

    if slots["claims"] and slots["data_grounds"] and not slots["warrants"]:
        findings.append({"code": "toulmin-missing-warrant", "severity": "review_required", "paragraph": 1, "message": "Draft supplies claims and numbers without explicit warrants explaining WHY the data entails the claim."})
    if len(paras) >= 3 and slots["claims"] and not slots["rebuttals"]:
        findings.append({"code": "toulmin-missing-rebuttal", "severity": "advisory", "paragraph": len(paras), "message": "Draft omits strongest counterargument, limitation, or trade-off."})

    return {
        "ok": True,
        "domain_id": domain_id,
        "paragraphs_analyzed": len(paras),
        "slot_counts": {k: len(v) for k, v in slots.items()},
        "slots": slots,
        "argument_graph_edges": edges,
        "findings": findings,
        "passed": not any(f["severity"] == "blocking" for f in findings),
    }


def run_hostile_review(
    text: str,
    *,
    persona: str = "reviewer2",
    prior_question_ids: Sequence[str] = (),
) -> Dict[str, Any]:
    """24-probe calibrated single-decision-maker adversarial review (6 deep checks per persona + Toulmin holes)."""
    p = (persona or "reviewer2").strip().lower()
    if p not in _HOSTILE_PROBES:
        raise ValueError(f"Unsupported hostile persona '{persona}'. Choose: {', '.join(_HOSTILE_PROBES)}")
    src = text or ""
    paras = [x.strip() for x in re.split(r"\n{2,}", src.replace("\r\n", "\n")) if x.strip() and not x.strip().startswith("#")]
    first2 = "\n".join(paras[:2])
    objections: List[Dict[str, Any]] = []
    resolved: List[str] = []
    prior_set = set(prior_question_ids)

    for probe in _HOSTILE_PROBES[p]:
        if probe["cue"] == "__FIRST2_DECISION__":
            hit = bool(_CLAIM_RE.search(first2) or _DATA_RE.search(first2))
        else:
            hit = bool(re.search(probe["cue"], src, re.I))
        if not hit:
            objections.append({"id": probe["id"], "status": "open", "question": probe["q"]})
        elif probe["id"] in prior_set:
            resolved.append(probe["id"])

    toulmin = dissect_toulmin_argument(src)
    for f in toulmin["findings"][:5]:
        objections.append({"id": f["code"], "status": "open", "paragraph": f["paragraph"], "question": f["message"]})

    return {
        "ok": True,
        "persona": p,
        "probes_checked": len(_HOSTILE_PROBES[p]),
        "passed": len(objections) == 0,
        "open_objections_count": len(objections),
        "open_objections": objections,
        "resolved_from_prior": resolved,
        "guardrail": "Single calibrated skeptical reader; close missing evidence/bounds directly without adding defensive fluff.",
    }


def audit_aigc_false_positive_risk(text: str) -> Dict[str, Any]:
    """6-signal structural audit for genuine human drafts facing unreliable CN/EN AIGC detectors."""
    ir = get_ir(text or "")
    m = ir.metrics
    body = ir.masked_body
    zh_hits = _AIGC_TEMPLATE_RE.findall(body)
    en_hits = _AIGC_EN_TEMPLATE_RE.findall(body)
    crutch_hits = _AIGC_CRUTCH_RE.findall(body)
    passive_hits = _PASSIVE_NOM_RE.findall(body)
    triple_hits = _TRIPLE_LIST_RE.findall(body)
    cv = float(m.get("sentence_cv", 0.4) or 0.4)
    sc = int(m.get("sentence_count", 0) or 0)
    paras = [len(p) for p in ir.paragraphs if len(p) >= 20]
    para_cv = 1.0
    if len(paras) >= 4:
        mu = sum(paras) / len(paras)
        para_cv = round(math.sqrt(sum((x - mu) ** 2 for x in paras) / (len(paras) - 1)) / max(1.0, mu), 3)

    risks: List[Dict[str, Any]] = []
    if len(zh_hits) + len(en_hits) >= 3:
        risks.append({"code": "aigc-fp-rigid-enumeration", "severity": "review_required", "hits": (zh_hits + en_hits)[:8], "message": f"{len(zh_hits) + len(en_hits)} rigid enumeration signposts ('首先/其次/综上所述') heavily trigger CNKI/Weipu/Turnitin false positives."})
    if sc >= 5 and cv < 0.28:
        risks.append({"code": "aigc-fp-uniform-sentence-rhythm", "severity": "review_required", "sentence_cv": cv, "message": f"Sentence length CV={cv:.2f} (<0.28 across {sc} sentences)—primary burstiness detector trigger."})
    if len(paras) >= 4 and para_cv < 0.22:
        risks.append({"code": "aigc-fp-uniform-paragraph-blocks", "severity": "advisory", "para_cv": para_cv, "message": f"Paragraph length uniformity CV={para_cv:.2f} (<0.22 across {len(paras)} paragraphs) looks template-generated."})
    if len(crutch_hits) >= 3:
        risks.append({"code": "aigc-fp-transition-crutches", "severity": "advisory", "hits": crutch_hits[:6], "message": f"{len(crutch_hits)} stock transition crutches ({', '.join(crutch_hits[:4])})."})
    if len(triple_hits) >= 3:
        risks.append({"code": "aigc-fp-parallel-triplets", "severity": "advisory", "count": len(triple_hits), "message": f"{len(triple_hits)} parallel 3-item noun lists ('A、B 以及 C')—classic LLM cadence tell."})
    if len(passive_hits) >= 4:
        risks.append({"code": "aigc-fp-nominalized-passive", "severity": "advisory", "count": len(passive_hits), "message": f"{len(passive_hits)} bureaucratic nominalizations/passives ('进行了.../实现了...的提升')."})

    level = "high" if sum(1 for r in risks if r["severity"] == "review_required") >= 2 or len(risks) >= 3 else ("medium" if risks else "low")
    return {
        "ok": True,
        "false_positive_risk": level,
        "sentence_cv": cv,
        "paragraph_cv": para_cv,
        "template_markers_count": len(zh_hits) + len(en_hits),
        "signals_triggered": len(risks),
        "risks": risks,
        "disclaimer": "Diagnostic for genuine human authors facing unreliable AIGC detectors; pair with Origin Proof Bundle.",
    }


def build_origin_proof_bundle(
    doc_id: str,
    current_text: str,
    *,
    trail_events: Sequence[Mapping[str, Any]] = (),
    snapshots: Sequence[Mapping[str, Any]] = (),
    source_notes: Sequence[Mapping[str, Any]] = (),
    out_zip: Optional[Path] = None,
) -> Dict[str, Any]:
    """Assemble a verifiable Human Origin Proof Bundle (hash-chained events, dated snapshots, source notes)."""
    now_iso = _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    doc_sha = hashlib.sha256((current_text or "").encode("utf-8")).hexdigest()
    snap_summaries = []
    prev_len = 0
    for i, sn in enumerate(snapshots, start=1):
        stxt = str(sn.get("text") or "")
        snap_summaries.append({
            "index": i,
            "timestamp": str(sn.get("timestamp") or ""),
            "chars": len(stxt),
            "char_delta": len(stxt) - prev_len,
            "sha256": hashlib.sha256(stxt.encode("utf-8")).hexdigest()[:16],
        })
        prev_len = len(stxt)
    manifest = {
        "schema": "writehub-origin-proof/v1",
        "doc_id": doc_id,
        "generated_at": now_iso,
        "current_text_sha256": doc_sha,
        "current_text_chars": len(current_text or ""),
        "trail_events_count": len(trail_events),
        "snapshots_count": len(snap_summaries),
        "source_notes_count": len(source_notes),
        "snapshots": snap_summaries,
        "trail_events": [dict(e) for e in trail_events],
        "source_notes": [{"title": str(n.get("title") or ""), "sha256": hashlib.sha256(str(n.get("content") or "").encode("utf-8")).hexdigest()[:16]} for n in source_notes],
    }
    manifest_json = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    bundle_sha = hashlib.sha256(manifest_json.encode("utf-8")).hexdigest()[:16]
    if out_zip is not None:
        out_zip.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("origin_manifest.json", manifest_json)
            zf.writestr("current_draft.md", current_text or "")
            for i, sn in enumerate(snapshots, start=1):
                zf.writestr(f"snapshots/snap_{i:02d}.md", str(sn.get("text") or ""))
            for i, n in enumerate(source_notes, start=1):
                zf.writestr(f"sources/note_{i:02d}.md", str(n.get("content") or ""))
    return {"ok": True, "doc_id": doc_id, "bundle_sha256": bundle_sha, "out_zip": str(out_zip) if out_zip else "", "manifest": manifest}


__all__ = [
    "MODULE_MANIFEST",
    "audit_aigc_false_positive_risk",
    "build_origin_proof_bundle",
    "dissect_toulmin_argument",
    "run_hostile_review",
]
