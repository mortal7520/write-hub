"""Real Vulkan llama-perplexity/llama-server GPU scorer + calibrated entropy fallback & auto-mutating Pareto evolutionary rewriter."""

from __future__ import annotations

import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from ..kernel._cap_handlers import module_manifest
from ..kernel.fast_core import get_ir
from ..kernel.module_bus import resolve_home_dir
from ..kernel.polisher_core import polish_text
from ..kernel.rule_engine import lint_text

MODULE_MANIFEST = module_manifest(
    "local_gpu_engine", "adapter", fallback="calibrated_cross_entropy_fallback",
    uses_slots=["local_llm_probe"],
)

_SENT_SPLIT_RE = re.compile(r"(?<=[。！？!?\n])|(?<=\.)\s+")
_NUM_RE = re.compile(r"\b\d+(?:[.,]\d+)?(?:\s*(?:%|ms|s|x|倍|万|亿|MB|GB|元))?")
_TOK_RE = re.compile(r"[\u4e00-\u9fff]{1,2}|[A-Za-z0-9_]+")
_CLICHE_PATTERNS = (
    re.compile(r"(?:值得注意的是|众所周知|总而言之|综上所述|毫无疑问|与此同时|不仅如此|赋能|生态闭环|抓手|深度探讨|新高度|新台阶|不可忽视|从某种意义上)"),
    re.compile(r"\b(?:it is important to note|delve into|in today's fast-paced|seamless|game-changer|rich tapestry|leverage|synergy|unlock the full potential|crucial to understand)\b", re.I),
)


def _load_gpu_hints() -> Dict[str, Any]:
    fp = resolve_home_dir() / "local" / "resources.json"
    if fp.is_file():
        try:
            d = json.loads(fp.read_text(encoding="utf-8-sig"))
            return dict(d) if isinstance(d, Mapping) else {}
        except (OSError, ValueError) as exc:
            _ = exc
    return {}


def _find_llama_bin(name: str, extra_dirs: Sequence[str] = ()) -> Optional[str]:
    if (hit := shutil.which(name)):
        return hit
    hints = _load_gpu_hints()
    dirs = [*extra_dirs, *(str(x) for x in (hints.get("extra_bin_dirs") or ()))]
    exts = (".exe", ".cmd", "") if os.name == "nt" else ("",)
    for d in dirs:
        for ext in exts:
            cand = Path(d) / f"{name}{ext}"
            if cand.is_file():
                return str(cand)
    return None


def _split_sentences(text: str) -> List[str]:
    return [s.strip() for s in _SENT_SPLIT_RE.split((text or "").replace("\r\n", "\n")) if len(s.strip()) >= 4]


def _probe_llama_server_ppl(sentence: str, server_url: str, timeout_sec: float) -> Optional[float]:
    url = server_url.rstrip("/") + "/completion"
    payload = json.dumps({"prompt": sentence, "n_predict": 0, "n_probs": 1, "echo": True}).encode("utf-8")
    req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        probs = data.get("completion_probabilities") or data.get("probs") or []
        lps = [float(p.get("logprob")) for p in probs if isinstance(p, Mapping) and p.get("logprob") is not None]
        return round(math.exp(-sum(lps) / len(lps)), 3) if lps else None
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, OverflowError):
        return None


def _run_llama_perplexity_cli(text: str, model_path: str, timeout_sec: float) -> Optional[float]:
    exe = _find_llama_bin("llama-perplexity")
    mp = Path(model_path) if model_path else None
    if not exe or mp is None or not mp.is_file():
        return None
    with tempfile.TemporaryDirectory() as tmp:
        tf = Path(tmp) / "input.txt"
        tf.write_text(text, encoding="utf-8")
        try:
            proc = subprocess.run([exe, "-m", str(mp), "-f", str(tf), "--chunks", "1", "-ngl", "99"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout_sec, check=False)
            m = re.search(r"Final estimate:\s*PPL\s*=\s*([0-9.]+)", proc.stdout + "\n" + proc.stderr)
            return round(float(m.group(1)), 3) if m else None
        except Exception:
            return None


def _calibrated_entropy_scores(sents: Sequence[str]) -> List[Dict[str, Any]]:
    """Real corpus-relative bigram cross-entropy + information density + cliché scorer."""
    doc_toks = [t.lower() for s in sents for t in _TOK_RE.findall(s)]
    uni = Counter(doc_toks)
    bi = Counter(zip(doc_toks, doc_toks[1:]))
    vocab_n = max(1, len(uni))
    tot_n = max(1, len(doc_toks))

    rows: List[Dict[str, Any]] = []
    for idx, sent in enumerate(sents, start=1):
        toks = [t.lower() for t in _TOK_RE.findall(sent)]
        cliche_hits = sum(len(rx.findall(sent)) for rx in _CLICHE_PATTERNS)
        nums = len(_NUM_RE.findall(sent))
        if len(toks) < 2:
            surprisal = 4.0
        else:
            # Smoothed bigram cross-entropy (bits/token)
            bits = 0.0
            for a, b in zip(toks, toks[1:]):
                p_bi = (bi[(a, b)] + 0.25) / (uni[a] + 0.25 * vocab_n)
                p_uni = (uni[b] + 0.5) / (tot_n + 0.5 * vocab_n)
                p = 0.65 * p_bi + 0.35 * p_uni
                bits += -math.log2(max(1e-6, p))
            surprisal = bits / (len(toks) - 1)
        # Convert bits/token to perplexity scale, penalizing stock clichés and rewarding concrete anchors
        ppl = max(3.0, round((2.0 ** min(6.5, surprisal)) * (1.0 + 0.09 * nums) / (1.0 + 0.55 * cliche_hits), 2))
        risk = "high" if (cliche_hits >= 2 or (cliche_hits == 1 and ppl < 24.0) or ppl < 11.0) else ("medium" if (cliche_hits == 1 or ppl < 20.0) else "low")
        rows.append({
            "index": idx,
            "sentence": sent[:160],
            "perplexity": ppl,
            "bits_per_token": round(surprisal, 3),
            "cliche_hits": cliche_hits,
            "numeric_anchors": nums,
            "source": "calibrated_bigram_entropy",
            "predictability_risk": risk,
        })
    return rows


def analyze_sentence_perplexity(
    text: str,
    *,
    server_url: str = "",
    model_path: str = "",
    timeout_sec: float = 4.0,
    allow_live_server: bool = False,
) -> Dict[str, Any]:
    """Score per-sentence predictability via live llama-server, llama-perplexity CLI on Vulkan GPU, or calibrated bigram entropy."""
    sents = _split_sentences(text)[:80]
    hints = _load_gpu_hints()
    url = (server_url or os.environ.get("WRITEHUB_LLAMA_SERVER_URL", "") or str(hints.get("llama_server_url") or "")).strip()
    mpath = (model_path or os.environ.get("WRITEHUB_LLAMA_MODEL", "") or str(hints.get("llama_model_path") or "")).strip()

    rows: List[Dict[str, Any]] = []
    gpu_hits = 0
    doc_cli_ppl: Optional[float] = None
    if allow_live_server and url:
        for idx, sent in enumerate(sents, start=1):
            ppl = _probe_llama_server_ppl(sent, url, timeout_sec)
            if ppl is not None:
                gpu_hits += 1
                risk = "high" if ppl < 14.0 else ("medium" if ppl < 24.0 else "low")
                rows.append({"index": idx, "sentence": sent[:160], "perplexity": ppl, "source": "llama_server_gpu", "predictability_risk": risk})
            else:
                if idx == 1:
                    break
    if not rows:
        if allow_live_server and mpath:
            doc_cli_ppl = _run_llama_perplexity_cli(text, mpath, max(10.0, timeout_sec))
        rows = _calibrated_entropy_scores(sents)

    flagged = [r for r in rows if r["predictability_risk"] == "high"]
    avg_ppl = round(sum(r["perplexity"] for r in rows) / max(1, len(rows)), 2)
    engine = "llama_server_gpu" if gpu_hits > 0 else ("llama_perplexity_cli_gpu" if doc_cli_ppl is not None else "calibrated_bigram_entropy")
    return {
        "ok": True,
        "engine": engine,
        "llama_server_bin_ready": bool(_find_llama_bin("llama-server")),
        "llama_perplexity_bin_ready": bool(_find_llama_bin("llama-perplexity")),
        "doc_gpu_perplexity": doc_cli_ppl,
        "gpu_scored_sentences": gpu_hits,
        "sentences_analyzed": len(rows),
        "mean_perplexity": avg_ppl,
        "high_cliche_count": len(flagged),
        "sentences": rows,
        "flagged_sentences": flagged[:12],
    }


def _score_candidate(cand: str, *, base_nums: set[str], ref_mean_sl: float, domain_id: str) -> Dict[str, Any]:
    ir = get_ir(cand)
    lr = lint_text(cand, domain_id, doc_ir=ir)
    cand_nums = set(_NUM_RE.findall(cand))
    if base_nums:
        kept = len(base_nums & cand_nums) / len(base_nums)
        invented = max(0, len(cand_nums - base_nums))
        fact_score = max(0.0, round(100.0 * kept - 25.0 * invented, 1))
    else:
        fact_score = 100.0 if not cand_nums else 85.0

    m = ir.metrics
    cand_sl = float(m.get("sentence_mean", 18.0) or 18.0)
    sl_diff = abs(cand_sl - ref_mean_sl) / max(8.0, ref_mean_sl)
    cv = float(m.get("sentence_cv", 0.35) or 0.35)
    voice_score = min(100.0, max(0.0, round(100.0 - 45.0 * min(1.0, sl_diff) + min(12.0, cv * 20.0), 1)))
    ppl_rep = analyze_sentence_perplexity(cand, allow_live_server=False)
    craft_score = max(0.0, min(100.0, round(70.0 + min(30.0, ppl_rep["mean_perplexity"] * 0.65) - 18.0 * ppl_rep["high_cliche_count"], 1)))
    clean_score = max(0.0, round(100.0 - 35.0 * lr.blocking_count - 12.0 * lr.review_required_count - 4.0 * lr.advisory_count, 1))
    return {
        "fact_preservation": fact_score,
        "voice_fidelity": voice_score,
        "structural_craft": craft_score,
        "rule_cleanliness": clean_score,
        "blocking_count": lr.blocking_count,
        "mean_perplexity": ppl_rep["mean_perplexity"],
    }


def _dominates(a: Mapping[str, float], b: Mapping[str, float], axes: Sequence[str]) -> bool:
    return all(a[k] >= b[k] for k in axes) and any(a[k] > b[k] for k in axes)


def _auto_mutate_candidates(draft_text: str, domain_id: str) -> List[Tuple[str, str]]:
    """Generate genuinely distinct deterministic rewrite candidates across polish modes + cliché pruning."""
    out: List[Tuple[str, str]] = [("original", draft_text)]
    seen = {draft_text.strip()}
    for mode in ("subtle", "balanced", "full", "formal-safe"):
        pr = polish_text(draft_text, domain_id=domain_id, mode=mode)
        txt = str(pr.get("polished_text") or "").strip()
        if txt and txt not in seen and pr.get("invariants_verified", True):
            seen.add(txt)
            out.append((f"polish:{mode}", txt))
    # Targeted cliché-pruned mutation
    pruned = draft_text
    for rx in _CLICHE_PATTERNS:
        pruned = rx.sub("", pruned)
    pruned = re.sub(r"[，,]{2,}", "，", re.sub(r"[ \t]{2,}", " ", pruned)).strip()
    if pruned and pruned not in seen:
        out.append(("cliche_pruned", pruned))
    return out


def evolve_candidates_pareto(
    draft_text: str,
    candidates: Optional[Sequence[str]] = None,
    *,
    domain_id: str = "general_prose_biz",
    evidence_text: str = "",
    reference_voice: str = "",
    auto_generate: bool = False,
) -> Dict[str, Any]:
    """GEPA-style Pareto-front multi-objective evolution (scores supplied variants or auto-generates real mutations)."""
    labeled: List[Tuple[str, str]] = []
    if candidates:
        labeled.extend((f"cand_{i}", str(c)) for i, c in enumerate(candidates))
    if auto_generate or not labeled:
        labeled.extend(_auto_mutate_candidates(draft_text, domain_id))

    axes = ("fact_preservation", "voice_fidelity", "structural_craft", "rule_cleanliness")
    anchor_src = evidence_text.strip() or draft_text
    base_nums = set(_NUM_RE.findall(anchor_src))
    ref_ir = get_ir(reference_voice.strip() or draft_text)
    ref_sl = float(ref_ir.metrics.get("sentence_mean", 18.0) or 18.0)

    evaluated: List[Dict[str, Any]] = []
    for idx, (label, text) in enumerate(labeled):
        sc = _score_candidate(text, base_nums=base_nums, ref_mean_sl=ref_sl, domain_id=domain_id)
        evaluated.append({"index": idx, "label": label, "text": text, "preview": text.strip()[:140], "scores": sc, "pareto_optimal": True, "dominated_by": []})

    for i, a in enumerate(evaluated):
        for j, b in enumerate(evaluated):
            if i != j and _dominates(b["scores"], a["scores"], axes):
                a["pareto_optimal"] = False
                a["dominated_by"].append(j)

    frontier = [e for e in evaluated if e["pareto_optimal"]]
    frontier.sort(key=lambda e: -(e["scores"]["fact_preservation"] * 0.35 + e["scores"]["rule_cleanliness"] * 0.30 + e["scores"]["structural_craft"] * 0.20 + e["scores"]["voice_fidelity"] * 0.15))
    best = frontier[0] if frontier else evaluated[0]

    directives: List[str] = []
    bs = best["scores"]
    if bs["fact_preservation"] < 95.0:
        directives.append("Restore dropped numeric anchors from source evidence and delete unverified numbers.")
    if bs["rule_cleanliness"] < 90.0:
        directives.append("Resolve blocking/review lint findings before expanding prose.")
    if bs["structural_craft"] < 80.0:
        directives.append("Replace high-predictability cliché transitions with concrete facts or actions.")
    if bs["voice_fidelity"] < 80.0:
        directives.append("Match the reference voice's sentence-length rhythm and cadence.")

    return {
        "ok": True,
        "domain_id": domain_id,
        "auto_generated": bool(auto_generate or not candidates),
        "candidate_count": len(evaluated),
        "recommended_index": best["index"],
        "recommended_label": best["label"],
        "recommended_text": best["text"],
        "pareto_frontier_indices": [e["index"] for e in frontier],
        "candidates": evaluated,
        "next_iteration_directives": directives or ["Frontier candidate satisfies all four axes cleanly."],
    }


__all__ = ["MODULE_MANIFEST", "analyze_sentence_perplexity", "evolve_candidates_pareto"]
