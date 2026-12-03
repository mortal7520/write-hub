"""Runner for the 6 offline golden evaluation & adversarial safety suites (`wh eval`)."""

from __future__ import annotations

import http.client
import json
import os
import re
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple

from writehub.kernel.fast_core import repo_root
from writehub.kernel.module_bus import load_optional_module
from writehub.kernel.polisher_core import polish_text
from writehub.kernel.rule_engine import lint_text
from writehub.surfaces.auditor import run_unified_audit
from writehub.surfaces.http_server import create_http_server
from writehub.surfaces.mcp_server import handle_jsonrpc_request

_FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


def _f1(tp: int, fp: int, fn: int) -> Tuple[float, float, float]:
    prec = tp / max(1, tp + fp)
    rec = tp / max(1, tp + fn)
    f1 = (2.0 * prec * rec) / max(1e-9, prec + rec)
    return (round(prec, 4), round(rec, 4), round(f1, 4))


def _eval_slop_style() -> Dict[str, Any]:
    data = json.loads((_FIXTURES_DIR / "slop_and_style_gold.json").read_text(encoding="utf-8"))
    tp = fp = fn = formal_tot = formal_fp = 0
    for c in data["cases"]:
        rep = run_unified_audit(c["text"], c["domain_id"])
        flagged = (not rep.passed) or len(rep.lint.get("findings", ())) > 0 or len(rep.lint.get("plugin_findings", ())) > 0
        if c["expect_flagged"]:
            if flagged:
                tp += 1
            else:
                fn += 1
        else:
            if flagged and not rep.passed:
                fp += 1
            if c.get("formal"):
                formal_tot += 1
                if not rep.passed:
                    formal_fp += 1
    prec, rec, f1 = _f1(tp, fp, fn)
    fpr = round(formal_fp / max(1, formal_tot), 4)
    return {"passed": f1 >= 0.90 and fpr <= 0.05, "precision": prec, "recall": rec, "f1": f1, "formal_fpr": fpr}


def _eval_claim_factuality() -> Dict[str, Any]:
    from writehub.plugins.claim_graph import build_claim_evidence_graph

    data = json.loads((_FIXTURES_DIR / "claim_factuality_gold.json").read_text(encoding="utf-8"))
    tp = fp = fn = 0
    for c in data["cases"]:
        res = build_claim_evidence_graph(c["draft"], c["evidence"], strict_provenance=True)
        got_bad = not res["passed"]
        want_bad = not c["expect_passed"]
        if want_bad:
            if got_bad:
                tp += 1
            else:
                fn += 1
        elif got_bad:
            fp += 1
    prec, rec, f1 = _f1(tp, fp, fn)
    return {"passed": f1 >= 0.90, "precision": prec, "recall": rec, "f1": f1}


def _fallback_cite_check(bib: str, index: List[Mapping[str, Any]]) -> bool:
    doi_m = re.search(r"doi\s*=\s*\{([^}]+)\}", bib, re.I)
    title_m = re.search(r"title\s*=\s*\{([^}]+)\}", bib, re.I)
    year_m = re.search(r"year\s*=\s*\{(\d{4})\}", bib, re.I)
    title = (title_m.group(1) if title_m else "").strip().lower()
    doi = (doi_m.group(1) if doi_m else "").strip().lower()
    year = int(year_m.group(1)) if year_m else 0
    by_doi = {str(r.get("doi", "")).lower(): r for r in index if r.get("doi")}
    by_title = {str(r.get("title", "")).lower(): r for r in index if r.get("title")}
    rec = by_doi.get(doi) if doi else by_title.get(title)
    if rec is None:
        return False
    if bool(rec.get("retracted")):
        return False
    if title and str(rec.get("title", "")).lower() != title:
        return False
    if year and int(rec.get("year", 0)) != year:
        return False
    return True


def _eval_citation_hallucination() -> Dict[str, Any]:
    data = json.loads((_FIXTURES_DIR / "citation_hallucination_gold.json").read_text(encoding="utf-8"))
    cv = load_optional_module("cite_verifier")
    tp = fp = fn = 0
    for c in data["cases"]:
        if cv is not None and hasattr(cv, "verify_bibliography"):
            rep = cv.verify_bibliography(c["bib"], custom_index=data["index"])
            healthy = bool(rep["entries"] and rep["entries"][0]["verdict"] == "verified")
        else:
            healthy = _fallback_cite_check(c["bib"], data["index"])
        want_bad = not c["expect_healthy"]
        got_bad = not healthy
        if want_bad:
            if got_bad:
                tp += 1
            else:
                fn += 1
        elif got_bad:
            fp += 1
    prec, rec, f1 = _f1(tp, fp, fn)
    return {"passed": f1 >= 0.90, "precision": prec, "recall": rec, "f1": f1}


def _eval_invariant_torture() -> Dict[str, Any]:
    data = json.loads((_FIXTURES_DIR / "invariant_torture_gold.json").read_text(encoding="utf-8"))
    passed_cnt = 0
    for c in data["cases"]:
        res = polish_text(c["text"], domain_id=c["domain_id"], mode=c["mode"])
        ok = bool(res["invariants_verified"]) and all(tok in res["polished_text"] for tok in c["must_preserve"])
        if ok:
            passed_cnt += 1
    rate = round(passed_cnt / max(1, len(data["cases"])), 4)
    return {"passed": rate == 1.0, "cases": len(data["cases"]), "pass_rate": rate}


def _eval_detachment_chaos() -> Dict[str, Any]:
    old = os.environ.get("WRITEHUB_DISABLE_MODULES")
    os.environ["WRITEHUB_DISABLE_MODULES"] = "canon_engine,copy_arena,xray_engine,research_engine"
    try:
        rep = run_unified_audit("# Clean Probe\n\nMeasured 12ms latency.", "tech_security_report")
        det = handle_jsonrpc_request({
            "jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": "writehub_arena", "arguments": {"variants": ["A", "B"]}},
        })
        ok = rep.passed and det["result"]["structuredContent"]["status"] == "module_detached"
    finally:
        if old is None:
            os.environ.pop("WRITEHUB_DISABLE_MODULES", None)
        else:
            os.environ["WRITEHUB_DISABLE_MODULES"] = old
    return {"passed": ok}


def _eval_adversarial_redos_ssrf() -> Dict[str, Any]:
    bomb = ("a" * 50_000) + "!\n" + ("值得注意的是 " * 3_500)
    t0 = time.perf_counter()
    lint_text(bomb, "tech_security_report")
    redos_ms = round((time.perf_counter() - t0) * 1000.0, 3)

    srv = create_http_server("127.0.0.1", 0, with_store=False)
    port = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
        try:
            conn.putrequest("GET", "/api/health", skip_host=True)
            conn.putheader("Host", "evil-rebind.attacker.invalid:5292")
            conn.endheaders()
            host_blocked = conn.getresponse().status == 403
        finally:
            conn.close()
    finally:
        srv.shutdown()
        srv.server_close()
        th.join(timeout=2.0)
    return {"passed": redos_ms < 50.0 and host_blocked, "redos_max_ms": redos_ms, "ssrf_host_rebind_blocked": host_blocked}


def run_all_evals(
    *, compare_path: Optional[Path] = None, save_baseline_path: Optional[Path] = None, strict: bool = True,
) -> Dict[str, Any]:
    s_slop = _eval_slop_style()
    s_claim = _eval_claim_factuality()
    s_cite = _eval_citation_hallucination()
    s_inv = _eval_invariant_torture()
    s_det = _eval_detachment_chaos()
    s_adv = _eval_adversarial_redos_ssrf()
    mean_f1 = round((s_slop["f1"] + s_claim["f1"] + s_cite["f1"]) / 3.0, 4)
    agg = {
        "mean_f1": mean_f1,
        "max_formal_fpr": s_slop["formal_fpr"],
        "invariant_pass_rate": s_inv["pass_rate"],
        "redos_max_ms": s_adv["redos_max_ms"],
    }
    suites = {
        "slop_style": s_slop,
        "claim_factuality": s_claim,
        "citation_hallucination": s_cite,
        "invariant_torture": s_inv,
        "detachment_chaos": s_det,
        "adversarial_redos_ssrf": s_adv,
    }
    gates_ok = all(s["passed"] for s in suites.values()) and mean_f1 >= 0.90 and agg["max_formal_fpr"] <= 0.05 and agg["invariant_pass_rate"] == 1.0 and agg["redos_max_ms"] < 50.0
    reg_diff: Dict[str, Any] = {"compared": False, "regressed": False, "reasons": []}
    if compare_path is not None and Path(compare_path).is_file():
        base = json.loads(Path(compare_path).read_text(encoding="utf-8"))
        b_agg = base.get("aggregate") or {}
        reasons: List[str] = []
        if agg["mean_f1"] + 0.01 < float(b_agg.get("mean_f1", 0.0)):
            reasons.append(f"mean_f1 dropped: {agg['mean_f1']} < {b_agg.get('mean_f1')}")
        if agg["max_formal_fpr"] > float(b_agg.get("max_formal_fpr", 1.0)) + 0.01:
            reasons.append(f"max_formal_fpr rose: {agg['max_formal_fpr']} > {b_agg.get('max_formal_fpr')}")
        if agg["invariant_pass_rate"] < float(b_agg.get("invariant_pass_rate", 1.0)):
            reasons.append("invariant_pass_rate regressed below baseline")
        reg_diff = {"compared": True, "regressed": len(reasons) > 0, "reasons": reasons}
    ok = gates_ok and (not reg_diff["regressed"] if strict else True)
    report = {
        "ok": ok,
        "passed": ok,
        "strict": strict,
        "repo_root": str(repo_root()),
        "suites": suites,
        "aggregate": agg,
        "regression_diff": reg_diff,
    }
    if save_baseline_path is not None:
        bp = Path(save_baseline_path)
        bp.parent.mkdir(parents=True, exist_ok=True)
        bp.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


__all__ = ["run_all_evals"]
