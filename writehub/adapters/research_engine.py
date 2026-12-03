"""Autonomous similar-content recon & multi-hop deep research dossier adapter."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from ..kernel.contracts import SCHEMA_VERSION
from ..kernel.fast_core import mk_fnd, parse_doc
from ..kernel.module_bus import invoke_capability
from ..kernel.registry import get_domain, route_task

MODULE_MANIFEST = {
    "id": "research_engine",
    "slot": "adapter",
    "version": "4.0.0",
    "capabilities": ["research_engine:recon", "research_engine:dossier", "research_engine:audit"],
    "uses_slots": ["search_crawl", "citation_index"],
    "fallback": "offline_gap_plan",
}

_QUANT_RE = re.compile(
    r"([A-Za-z\u4e00-\u9fff][A-Za-z0-9_\u4e00-\u9fff-]{1,20})\s*(?:is|was|are|reached|achieved|measured|at|=|为|达|仅|约)?\s*([-+]?\d+(?:\.\d+)?)\s*(%|ms|s|MB|GB|TB|x|倍|fps|req/s)\b",
    re.IGNORECASE,
)
_CITE_REF_RE = re.compile(r"\\cite[a-zA-Z*]*\{([^}]+)\}|\[(S\d+|ref_[a-f0-9]+)\]|(https?://[^\s)>]+)")
_SEC_NEED = {
    "academic_ip": ("background_gap", "prior_art_contrast", "methodology_mechanism", "empirical_benchmarks", "limitations_bounds"),
    "tech_dev": ("problem_context", "architecture_mechanism", "reproducible_benchmarks", "failure_modes_ops"),
    "biz_gov_legal": ("context_stakes", "policy_obligation_basis", "quantitative_risks", "actionable_remedy"),
    "med_edu_l10n": ("target_audience_scope", "mechanism_evidence", "safety_boundary_checks", "practical_example"),
    "media_commerce": ("reader_pain_hook", "proof_benchmark_data", "tradeoffs_boundaries", "actionable_cta"),
    "av_spoken": ("three_second_hook", "visual_proof_beats", "pacing_turn", "actionable_cta"),
    "narrative_everyday": ("context_stakes", "sensory_or_concrete_detail", "turn_or_tension", "conclusion"),
    "general": ("context_stakes", "mechanism_evidence", "counter_evidence", "conclusion"),
}
_KW_MAP = {r[0]: tuple(r[1].split(",")) for ln in """
background_gap|gap,challenge,problem,survey,背景,挑战,缺口
prior_art_contrast|baseline,prior,compare,vs,对比,基线
methodology_mechanism|algorithm,architecture,method,proof,方法,机制,架构
empirical_benchmarks|benchmark,accuracy,latency,ms,%,准确率,实验
limitations_bounds|limitation,threat,failure,bound,局限,边界
problem_context|problem,context,issue,问题,场景
architecture_mechanism|design,api,architecture,protocol,设计,架构
reproducible_benchmarks|bench,test,ms,mb,复现,压测
failure_modes_ops|rollback,error,timeout,limit,回滚,超时
policy_obligation_basis|statute,regulation,clause,standard,gb/t,政策,法规,条款,依据
quantitative_risks|risk,margin,downside,cap,liability,风险,上限,违约,预算
actionable_remedy|remedy,cure,compensation,action,timeline,整改,赔付,措施,时限
target_audience_scope|patient,learner,locale,reader,scope,患者,学员,受众,适用
safety_boundary_checks|dose,warning,prerequisite,placeholder,禁忌,阈值,占位符,安全
practical_example|example,case,worked,exercise,实例,例题,练习,步骤
reader_pain_hook|pain,cost,reader,痛点,场景
proof_benchmark_data|%,ms,proof,case,实测,案例
tradeoffs_boundaries|limit,not for,tradeoff,不适合,代价
actionable_cta|next,try,install,建议,步骤
three_second_hook|hook,3s,frame,opening,痛点,开场,前三秒
visual_proof_beats|visual,shot,prop,demo,画面,道具,演示
pacing_turn|reversal,pause,turn,climax,反转,停顿,高潮
sensory_or_concrete_detail|detail,object,sensory,scene,细节,物件,感官,动作
turn_or_tension|tension,cost,conflict,turn,冲突,代价,转折
context_stakes|context,why,stakes,背景,原因
mechanism_evidence|evidence,data,how,数据,依据
counter_evidence|however,counter,risk,局限,风险
conclusion|summary,recommend,结论,建议
""".strip().splitlines() for r in (ln.split("|"),)}


def _induce_standard_bus(
    exemplars: Sequence[str], *, domain_id: str, goal: str = "", audience: str = "",
    anti_exemplars: Sequence[str] = (), task_context: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    return invoke_capability(
        "dynamic_rubric:induce_standard",
        {"exemplars": exemplars, "domain_id": domain_id, "goal": goal, "audience": audience, "anti_exemplars": anti_exemplars, "task_context": task_context},
        fallback_fn=lambda: {
            "schema_version": SCHEMA_VERSION,
            "spec_id": f"rub_{hashlib.sha256(domain_id.encode()).hexdigest()[:12]}",
            "domain_id": domain_id,
            "source_mode": "exemplar_induced" if exemplars else "domain_baseline_fallback",
            "exemplar_count": len(exemplars),
            "criteria": [],
        },
    )["result"]


def build_recon_queries(topic_or_prompt: str, *, domain_id: Optional[str] = None, draft_text: str = "", perspectives: Sequence[str] = ()) -> List[Dict[str, str]]:
    prof = get_domain(str(route_task(topic_or_prompt or draft_text, explicit_domain=domain_id)["domain_id"]))
    cl = re.sub(r"\s+", " ", topic_or_prompt.strip())[:140]
    qs = [
        {"angle": "baseline_exemplar", "query": f"{cl} benchmark OR exemplar OR survey" if prof.language == "en" else f"{cl} 标杆案例 综述 规范"},
        {"angle": "primary_evidence", "query": f"{cl} dataset evaluation methodology reproducible" if prof.language == "en" else f"{cl} 实验数据 评测方法 官方文档"},
        {"angle": "counter_evidence", "query": f"{cl} limitations failure modes rebuttal critique" if prof.language == "en" else f"{cl} 局限性 反例 质疑 边界条件"},
    ] + [{"angle": f"perspective:{str(p).strip()[:32]}", "query": f"{cl} {str(p).strip()}"} for p in list(perspectives)[:2]]
    seen: set[str] = set()
    for ent, num, unit in _QUANT_RE.findall(draft_text)[:6]:
        if (k := f"{ent.lower()}:{unit.lower()}") not in seen:
            seen.add(k)
            qs.append({"angle": "claim_verification", "query": f"{cl} {ent} {num}{unit} benchmark verify"})
    return qs


def _norm_sources(raw: Sequence[Any]) -> List[Dict[str, Any]]:
    out, seen = [], set()
    for i, item in enumerate(raw, start=1):
        if isinstance(item, str) and item.strip():
            t = item.strip()
            d: Dict[str, Any] = {"title": t.splitlines()[0][:96], "url": "", "snippet": t, "text": t, "source_type": "inline_text", "year": 2026, "authors": ["Unknown"], "venue": "Inline", "citations_count": 0}
        elif isinstance(item, Mapping):
            tit, url = str(item.get("title") or item.get("name") or f"Source {i}").strip(), str(item.get("url") or item.get("link") or "").strip()
            body = str(item.get("text") or item.get("abstract") or item.get("snippet") or item.get("description") or "").strip()
            if not (tit or body or url):
                continue
            d = {"title": tit, "url": url, "snippet": str(item.get("snippet") or body[:320]).strip(), "text": body or tit, "source_type": str(item.get("source_type") or item.get("kind") or "external"), "year": int(item.get("year") or 2026), "authors": list(item.get("authors") or ["Anon"]), "venue": str(item.get("venue") or item.get("source") or "Web"), "citations_count": int(item.get("citations_count") or item.get("stars") or 0)}
        else:
            continue
        if (sig := (d["url"] or d["title"]).lower().strip()) in seen:
            continue
        seen.add(sig)
        idx = len(out) + 1
        ck = re.sub(r"[^a-z0-9]", "", (str(d["authors"][0]).split()[-1] if d["authors"] else "src").lower())[:12] + f"{d['year']}s{idx}"
        out.append({**d, "source_id": f"S{idx}", "cite_key": ck})
    return out


def _fetch_json(url: str) -> Optional[Dict[str, Any]]:
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "WriteHub/4.0"}), timeout=6.0) as r:
            return json.loads(r.read().decode("utf-8", errors="replace"))
    except Exception as exc:
        _ = exc
        return None


def _oa_abs(inv: Any) -> str:
    if not isinstance(inv, Mapping):
        return ""
    slots = {p: str(w) for w, ps in inv.items() if isinstance(ps, list) for p in ps if isinstance(p, int)}
    return " ".join(slots[i] for i in sorted(slots))[:1200]


def _ar_authors(it: Mapping[str, Any]) -> List[str]:
    if isinstance(it.get("authors"), list) and it["authors"]:
        return [str(a) for a in it["authors"] if str(a or "").strip()]
    if isinstance(it.get("author"), list):
        out = [f"{a.get('given', '')} {a.get('family', '')}".strip() or str(a.get("name", "")) for a in it["author"] if isinstance(a, Mapping)]
        return [x for x in out if x] or ["Anon"]
    return ["Anon"]


def _parse_ar_json(data: Any, plat: str) -> List[Dict[str, Any]]:
    rows = data if isinstance(data, list) else (data.get("data") or data.get("results") or data.get("items") or [])
    out: List[Dict[str, Any]] = []
    for it in rows:
        if isinstance(it, Mapping):
            ym = re.search(r"\b(19|20)\d{2}\b", str(it.get("year") or it.get("published") or ""))
            snip = str(it.get("snippet") or it.get("content") or it.get("abstract") or "").strip()
            txt = str(it.get("text") or snip or it.get("title") or "").strip()
            out.append({
                "title": it.get("title", ""), "url": it.get("url", ""), "snippet": snip, "text": txt,
                "source_type": "academic_paper" if (it.get("platform") == "papers" or plat == "papers") else "agent_reach",
                "year": int(ym.group(0)) if ym else 2026, "authors": _ar_authors(it),
                "venue": str(it.get("venue") or it.get("publisher") or it.get("platform") or "Web"),
            })
    return out


def _search_agent_reach(query: str, lim: str, plat: str) -> Tuple[List[Dict[str, Any]], List[str]]:
    sb_env = os.environ.get("WRITEHUB_SEARCH_BIN", "").strip()
    sb = sb_env or shutil.which("agent-reach") or ""
    if not sb:
        return [], []
    try:
        pr = subprocess.run([sb, "search", plat, query, "--limit", lim], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=18, shell=False)
        if pr.returncode != 0 and sb_env:
            pr = subprocess.run([sb, "search", query, "--max", lim, "--json"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=18, shell=False)
        if pr.returncode != 0 or not pr.stdout.strip():
            return [], []
        try:
            parsed = _parse_ar_json(json.loads(pr.stdout), plat)
            return parsed, (["agent-reach"] if parsed else [])
        except json.JSONDecodeError:
            rows = []
            for ln in pr.stdout.splitlines():
                if "http" in ln:
                    um = re.search(r"https?://\S+", ln)
                    rows.append({"title": ln[:80], "url": um.group(0) if um else "", "snippet": ln, "source_type": "agent_reach"})
            return rows, (["agent-reach-text"] if rows else [])
    except Exception as exc:
        _ = exc
        return [], []


def _search_public_apis(query: str, max_results: int) -> Tuple[List[Dict[str, Any]], List[str]]:
    res: List[Dict[str, Any]] = []
    prov: List[str] = []
    qe = urllib.parse.quote(query)
    oa = _fetch_json(f"https://api.openalex.org/works?search={qe}&per-page={min(5, max_results)}")
    if oa and isinstance(oa.get("results"), list):
        prov.append("openalex")
        for w in oa["results"]:
            if isinstance(w, Mapping):
                auths = [str((a.get("author") or {}).get("display_name") or "") for a in (w.get("authorships") or [])[:3] if isinstance(a, Mapping)]
                ven = (((w.get("primary_location") or {}).get("source") or {}).get("display_name")) or "OpenAlex"
                res.append({"title": w.get("title") or "Untitled", "url": w.get("doi") or w.get("id") or "", "text": _oa_abs(w.get("abstract_inverted_index")) or str(w.get("title") or ""), "source_type": "academic_paper", "year": int(w.get("publication_year") or 2026), "authors": [a for a in auths if a] or ["Unknown"], "venue": str(ven), "citations_count": int(w.get("cited_by_count") or 0)})
    gh = _fetch_json(f"https://api.github.com/search/repositories?q={qe}&per_page=3")
    if gh and isinstance(gh.get("items"), list):
        prov.append("github")
        for g in gh["items"]:
            if isinstance(g, Mapping):
                res.append({"title": g.get("full_name") or "GitHub", "url": g.get("html_url") or "", "text": str(g.get("description") or g.get("full_name") or ""), "source_type": "github_repo", "year": int(str(g.get("pushed_at") or "2026")[:4] or 2026), "authors": [str((g.get("owner") or {}).get("login") or "oss")], "venue": "GitHub", "citations_count": int(g.get("stargazers_count") or 0)})
    return res, prov


def _live_search(query: str, max_results: int = 5, *, family: str = "general") -> Tuple[List[Dict[str, Any]], List[str]]:
    lim = str(max(1, min(10, max_results)))
    plat = "papers" if family == "academic_ip" else "web"
    res, prov = _search_agent_reach(query, lim, plat)
    if len(res) < max_results:
        api_res, api_prov = _search_public_apis(query, max_results)
        res.extend(api_res)
        prov.extend(api_prov)
    return res[:max_results], prov


def _rel_score(s: Mapping[str, Any], toks: set[str], dom: str) -> float:
    blob = f"{s.get('title', '')} {s.get('text', '')}".lower()
    ov = sum(1 for t in toks if t in blob) / max(1, len(toks))
    qb = min(0.25, len(_QUANT_RE.findall(blob)) * 0.08)
    ab = min(0.2, float(s.get("citations_count", 0)) / 500.0) if int(s.get("citations_count", 0)) > 0 else 0.05
    return round(min(1.0, ov * 0.55 + qb + ab + (0.15 if dom.startswith("academic") and s.get("source_type") == "academic_paper" else 0.05)), 3)


def recon_similar_content(
    topic_or_prompt: str, *, domain_id: Optional[str] = None, sources: Sequence[Any] = (), anti_sources: Sequence[Any] = (),
    allow_live_web: bool = False, max_results: int = 8, goal: str = "", audience: str = "",
) -> Dict[str, Any]:
    prof = get_domain(str(route_task(topic_or_prompt, explicit_domain=domain_id)["domain_id"]))
    queries, raw, prov = build_recon_queries(topic_or_prompt, domain_id=prof.domain_id), list(sources), (["supplied_sources"] if sources else [])
    if allow_live_web:
        for q in queries[:2]:
            its, lp = _live_search(q["query"], max_results=max_results, family=prof.family)
            raw.extend(its)
            prov.extend(p for p in lp if p not in prov)
    toks = {t.lower() for t in re.findall(r"[A-Za-z0-9_-]{3,}|[\u4e00-\u9fff]{2,4}", topic_or_prompt)}
    ranked = sorted(({**s, "relevance_score": _rel_score(s, toks, prof.domain_id)} for s in _norm_sources(raw)), key=lambda x: (-x["relevance_score"], -int(x.get("citations_count", 0))))[:max_results]
    ex_t = [f"{s['title']}\n\n{s['text']}" for s in ranked if len(str(s.get("text", ""))) >= 30]
    anti_t = [str(a.get("text") or a.get("snippet") or a) if isinstance(a, Mapping) else str(a) for a in anti_sources]
    spec = _induce_standard_bus(ex_t, domain_id=prof.domain_id, goal=goal, audience=audience, anti_exemplars=anti_t, task_context={"topic": topic_or_prompt, "providers": prov})
    return {"schema_version": SCHEMA_VERSION, "domain_id": prof.domain_id, "topic": topic_or_prompt, "allow_live_web": bool(allow_live_web), "providers_used": prov or ["offline_domain_fallback"], "queries_planned": queries, "retrieved_count": len(ranked), "exemplars": ranked, "calibration_spec": spec}


def _contradictions(sources: Sequence[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    buckets: Dict[Tuple[str, str], List[Tuple[str, float, str]]] = {}
    for s in sources:
        for ent, num, unit in _QUANT_RE.findall(f"{s.get('title', '')} {s.get('text', '')}"):
            try:
                buckets.setdefault((ent.lower(), unit.lower()), []).append((str(s["source_id"]), float(num), f"{ent} {num}{unit}"))
            except ValueError as exc:
                _ = exc
    out = []
    for (ent, unit), es in buckets.items():
        if len({e[0] for e in es}) >= 2:
            vals = [e[1] for e in es]
            lo, hi = min(vals), max(vals)
            if hi > max(1e-6, lo) * 1.25 and (hi - lo) >= 1.0:
                out.append({"topic_metric": f"{ent} ({unit})", "min_value": lo, "max_value": hi, "sources": [{"source_id": sid, "value": v, "excerpt": ex} for sid, v, ex in es], "resolution_rule": "Cite conditions/baselines for both values or state range."})
    return out


def _eval_cov(norm: Sequence[Mapping[str, Any]], secs: Sequence[str]) -> Tuple[List[Dict[str, Any]], List[str]]:
    cm, gaps = [], []
    for sk in secs:
        ms = [s["source_id"] for s in norm if any(k in f"{s['title']} {s['text']}".lower() for k in _KW_MAP.get(sk, (sk,)))]
        cm.append({"section": sk, "covered": bool(ms), "supporting_sources": ms})
        if not ms:
            gaps.append(sk)
    return cm, gaps


def compile_deep_research_dossier(
    topic: str, *, domain_id: Optional[str] = None, sources: Sequence[Any] = (), draft_text: str = "",
    max_hops: int = 2, allow_live_web: bool = False, goal: str = "",
) -> Dict[str, Any]:
    prof = get_domain(str(route_task(topic or draft_text, explicit_domain=domain_id)["domain_id"]))
    h1, raw, prov = build_recon_queries(topic, domain_id=prof.domain_id, draft_text=draft_text), list(sources), (["supplied_sources"] if sources else [])
    if allow_live_web:
        for q in h1[:3]:
            its, lp = _live_search(q["query"], max_results=4, family=prof.family)
            raw.extend(its)
            prov.extend(p for p in lp if p not in prov)
    norm, secs = _norm_sources(raw), _SEC_NEED.get(prof.family, _SEC_NEED["general"])
    cons, (cm, gaps) = _contradictions(norm), _eval_cov(norm, secs)
    h2: List[Dict[str, str]] = []
    if int(max_hops) >= 2:
        h2 = [{"angle": f"gap_fill:{g}", "query": f"{topic} {g.replace('_', ' ')} evidence"} for g in gaps[:3]] + [{"angle": "resolve_contradiction", "query": f"{topic} {c['topic_metric']} setup diff"} for c in cons[:2]]
        if allow_live_web and h2:
            extra = []
            for q in h2[:2]:
                its, lp = _live_search(q["query"], max_results=3, family=prof.family)
                extra.extend(its)
                prov.extend(p for p in lp if p not in prov)
            if extra:
                norm = _norm_sources([*norm, *extra])
                cons, (cm, gaps) = _contradictions(norm), _eval_cov(norm, secs)
    bib, gb = [], []
    for i, s in enumerate(norm, start=1):
        auths, tit, ven, yr, u = s.get("authors") or ["Anon"], str(s.get("title", "Untitled")).replace("{", "").replace("}", ""), str(s.get("venue", "Online")).replace("{", "").replace("}", ""), int(s.get("year") or 2026), str(s.get("url") or "")
        ent = "article" if s.get("source_type") == "academic_paper" else "misc"
        tag_gb = "J" if s.get("source_type") == "academic_paper" else ("EB/OL" if u else "M")
        bib.append(f"@{ent}{{{s['cite_key']},\n  title={{{tit}}},\n  author={{{' and '.join(map(str, auths))}}},\n  journal={{{ven}}},\n  year={{{yr}}}" + (f",\n  url={{{u}}}" if u else "") + "\n}")
        gb.append(f"[{i}] {', '.join(map(str, auths))}. {tit}[{tag_gb}]. {ven}, {yr}." + (f" {u}." if u else ""))
    spec = _induce_standard_bus([f"{s['title']}\n\n{s['text']}" for s in norm if len(str(s.get("text", ""))) >= 30], domain_id=prof.domain_id, goal=goal, task_context={"topic": topic, "dossier": True})
    return {"schema_version": SCHEMA_VERSION, "dossier_id": f"dos_{hashlib.sha256((topic + prof.domain_id + str(len(norm))).encode()).hexdigest()[:12]}", "domain_id": prof.domain_id, "topic": topic, "providers_used": prov or ["offline_gap_plan"], "sources_count": len(norm), "sources": norm, "hop1_queries": h1, "hop2_queries": h2, "contradictions": cons, "coverage_matrix": cm, "coverage_ratio": round(sum(1 for r in cm if r["covered"]) / max(1, len(cm)), 3), "knowledge_gaps": gaps, "evidence_text": "\n".join(f"[{s['source_id']}] ({s['cite_key']}) {s['title']}: {s['snippet']} {s['url']}".strip() for s in norm), "bibtex": "\n\n".join(bib), "gbt7714": gb, "calibration_spec": spec}


def audit_research_grounding(text: str, domain_id: str = "general_prose_biz", context: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    _ = domain_id
    dos = (context or {}).get("dossier") or (context or {}).get("research_dossier")
    if not isinstance(dos, Mapping) or not dos:
        return {"schema_version": SCHEMA_VERSION, "plugin": "research_engine", "passed": True, "skipped": True, "skipped_reason": "no_research_dossier", "findings": [], "metrics": {"research_dossier_active": 0}}
    srcs = list(dos.get("sources") or ())
    vsids, vkeys, vurls = {str(s.get("source_id", "")) for s in srcs}, {str(s.get("cite_key", "")) for s in srcs}, {str(s.get("url", "")).rstrip("/") for s in srcs if s.get("url")}
    ir, fnds, refs = parse_doc(text), [], 0
    for m in _CITE_REF_RE.finditer(ir.raw):
        ck, sid, url, ln = m.group(1), m.group(2), m.group(3), ir.line_at(m.start(), "raw")
        if ck:
            for k in (x.strip() for x in ck.split(",") if x.strip()):
                if k in vkeys:
                    refs += 1
                else:
                    fnds.append(mk_fnd("research-unverified-cite-key", "blocking", ln, f"Cite key '{k}' missing from dossier.", k, "Cite verified dossier key."))
        elif sid:
            if sid in vsids:
                refs += 1
            else:
                fnds.append(mk_fnd("research-unverified-source-id", "blocking", ln, f"Source tag '[{sid}]' missing from dossier.", sid, "Cite valid [S#]."))
        elif url:
            if vurls and url.rstrip("/") in vurls:
                refs += 1
            else:
                fnds.append(mk_fnd("research-unindexed-url", "review_required", ln, f"URL '{url}' not in dossier sources.", url, "Verify via recon first."))
    if srcs and refs == 0:
        fnds.append(mk_fnd("research-missing-dossier-citations", "review_required", 1, f"Draft cites 0 of {len(srcs)} dossier sources.", "", "Anchor claims with [S#] or \\cite{key}."))
    for con in (dos.get("contradictions") or ()):
        vals = [str(s.get("value", "")) for s in (con.get("sources") or ())]
        if any(v in ir.masked for v in vals) and not any(k in ir.masked.lower() for k in ("however", "contrast", "range", "caveat", "condition", "相比", "差异", "条件", "区间", "对比")):
            fnds.append(mk_fnd("research-cherrypicked-contradiction", "review_required", 1, f"Conflicting evidence on '{con.get('topic_metric', '')}' lacks disclosure.", str(con.get("topic_metric", "")), str(con.get("resolution_rule", "Disclose conditions/range."))))
    return {"schema_version": SCHEMA_VERSION, "plugin": "research_engine", "passed": not any(f["severity"] == "blocking" for f in fnds), "skipped": False, "used_references": refs, "dossier_sources_count": len(srcs), "coverage_ratio": float(dos.get("coverage_ratio", 0.0) or 0.0), "findings": fnds, "metrics": {"research_dossier_active": 1, "dossier_sources_count": len(srcs), "used_references": refs, "contradictions_count": len(dos.get("contradictions") or ())}}


def run_plugin_audit(text: str, domain_id: str, context: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    return audit_research_grounding(text, domain_id=domain_id, context=context)


__all__ = ["MODULE_MANIFEST", "audit_research_grounding", "build_recon_queries", "compile_deep_research_dossier", "recon_similar_content", "run_plugin_audit"]
