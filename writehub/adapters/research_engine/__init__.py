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
from datetime import date
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from ...kernel._cap_handlers import module_manifest
from ...kernel.contracts import SCHEMA_VERSION
from ...kernel.fast_core import mk_fnd, parse_doc
from ...kernel.module_bus import invoke_capability
from ...kernel.registry import get_domain, route_task
from ._research_sources import _fiction_role, _identify_passage, _norm_sources, _parse_ar_json, _passage_priority
from ._work_study import build_work_study, check_cross_source_inference, summarize_source_diversity

MODULE_MANIFEST = module_manifest(
    "research_engine", "adapter", fallback="offline_gap_plan",
    uses_slots=["search_crawl", "citation_index"],
)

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
    cl = re.sub(r"\s+", " ", (topic_or_prompt or draft_text).strip())[:140]
    form = prof.display_name
    year = date.today().year
    prefix = f"{cl} {form}"
    qs = [
        {"angle": "baseline_exemplar", "query": f"{prefix} representative works editorial selection" if prof.language == "en" else f"{prefix} 代表作 编辑精选 评选理由"},
        {"angle": "frontier", "query": f"{prefix} emerging approaches primary examples" if prof.language == "en" else f"{prefix} 新兴写法 先锋作品 原文"},
        {"angle": "recent", "query": f"{prefix} newly published {year} publication date" if prof.language == "en" else f"{prefix} {year} 新作 首发日期"},
        {"angle": "popular", "query": f"{prefix} audience chart ranking period methodology" if prof.language == "en" else f"{prefix} 受众榜单 平台 统计周期 排名口径"},
        {"angle": "counter_exemplar", "query": f"{prefix} poorly received examples editorial critique" if prof.language == "en" else f"{prefix} 失败案例 评论 反例"},
        {"angle": "primary_evidence", "query": f"{cl} dataset evaluation methodology reproducible" if prof.language == "en" else f"{cl} 实验数据 评测方法 官方文档"},
        {"angle": "counter_evidence", "query": f"{cl} limitations failure modes rebuttal critique" if prof.language == "en" else f"{cl} 局限性 反例 质疑 边界条件"},
    ] + [{"angle": f"perspective:{str(p).strip()[:32]}", "query": f"{cl} {str(p).strip()}"} for p in list(perspectives)[:2]]
    if prof.domain_id.startswith("novel_"):
        terms = "出版社 授权节选 正文 第一章" if re.search(r"[\u4e00-\u9fff]", cl) else "publisher authorized excerpt first chapter"
        qs.insert(0, {"angle": "primary_passage", "query": f"{cl} {terms}"})
    seen: set[str] = set()
    for ent, num, unit in _QUANT_RE.findall(draft_text)[:6]:
        if (k := f"{ent.lower()}:{unit.lower()}") not in seen:
            seen.add(k)
            qs.append({"angle": "claim_verification", "query": f"{cl} {ent} {num}{unit} benchmark verify"})
    return qs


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


def _search_agent_reach(query: str, lim: str, plat: str) -> Tuple[List[Dict[str, Any]], List[str]]:
    sb_env = os.environ.get("WRITEHUB_SEARCH_BIN", "").strip()
    sb = sb_env or shutil.which("agent-reach") or ""
    if not sb:
        return [], []
    if sb.lower().endswith((".cmd", ".bat")):
        # Dispatch keywords through Windows batch wrappers without shell syntax.
        query = re.sub(r'["%!&|<>^()\r\n]', " ", query)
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
                    if um:
                        rows.append({"title": ln[:80], "url": um.group(0), "source_type": "agent_reach"})
            return rows, (["agent-reach-text"] if rows else [])
    except Exception as exc:
        _ = exc
        return [], []


def _search_public_apis(query: str, max_results: int, family: str = "general") -> Tuple[List[Dict[str, Any]], List[str]]:
    res: List[Dict[str, Any]] = []
    prov: List[str] = []
    qe = urllib.parse.quote(query)
    oa = _fetch_json(f"https://api.openalex.org/works?search={qe}&per-page={min(5, max_results)}") if family in ("academic_ip", "tech_dev", "med_edu_l10n") else None
    if oa and isinstance(oa.get("results"), list):
        prov.append("openalex")
        for w in oa["results"]:
            if isinstance(w, Mapping):
                auths = [str((a.get("author") or {}).get("display_name") or "") for a in (w.get("authorships") or [])[:3] if isinstance(a, Mapping)]
                ven = (((w.get("primary_location") or {}).get("source") or {}).get("display_name")) or "OpenAlex"
                res.append({"title": w.get("title") or "Untitled", "url": w.get("doi") or w.get("id") or "", "abstract": _oa_abs(w.get("abstract_inverted_index")), "source_type": "academic_paper", "year": w.get("publication_year"), "published_at": w.get("publication_date"), "authors": [a for a in auths if a] or ["Unknown"], "venue": str(ven), "citations_count": w.get("cited_by_count")})
                try:
                    published = date.fromisoformat(w.get("publication_date") or "")
                except (TypeError, ValueError):
                    continue
                if w.get("id") and 0 <= (date.today() - published).days <= 365:
                    res[-1]["selection_evidence"] = [{"axis": "recent", "basis": f"OpenAlex publication date {published} falls within the past 365 days.",
                                                      "url": w["id"], "as_of": date.today().isoformat()}]
    gh = _fetch_json(f"https://api.github.com/search/repositories?q={qe}&per_page=3") if family == "tech_dev" else None
    if gh and isinstance(gh.get("items"), list):
        prov.append("github")
        for g in gh["items"]:
            if isinstance(g, Mapping):
                res.append({"title": g.get("full_name") or "GitHub", "url": g.get("html_url") or "", "snippet": g.get("description") or "", "source_type": "github_repo", "published_at": g.get("created_at"), "updated_at": g.get("pushed_at"), "authors": [str((g.get("owner") or {}).get("login") or "oss")], "venue": "GitHub", "stars": g.get("stargazers_count"), "observed_at": date.today().isoformat()})
    return res, prov


def _live_search(query: str, max_results: int = 5, *, family: str = "general") -> Tuple[List[Dict[str, Any]], List[str]]:
    lim = str(max(1, min(10, max_results)))
    plat = "papers" if family == "academic_ip" else "web"
    res, prov = _search_agent_reach(query, lim, plat)
    if len(res) < max_results:
        api_res, api_prov = _search_public_apis(query, max_results, family)
        res.extend(api_res)
        prov.extend(api_prov)
    return res[:max_results], prov


def _gather(queries, profile, limit, raw, providers):
    with ThreadPoolExecutor(max_workers=3) as workers:
        results = workers.map(lambda q: _live_search(q["query"], max_results=limit, family=profile.family), queries)
        for q, (rows, used) in zip(queries, results):
            angle = q["angle"]
            role = ("exemplar" if angle in ("baseline_exemplar", "frontier", "recent", "popular") else
                    "anti_exemplar" if angle == "counter_exemplar" else "evidence")
            raw.extend({**row, "source_role": _fiction_role(row) if profile.domain_id.startswith("novel_") else role,
                        "query_angles": [angle]} for row in rows)
            providers.extend(p for p in used if p not in providers)


def _factual(sources):
    return [s for s in sources if s["source_role"] in ("evidence", "evidence_only")
            and s["reading_scope"] != "metadata" and (s["text"] or s["abstract"] or s["snippet"])]


def _read_exemplars(sources):
    """Read at most three distinct public hosts through the detachable crawler."""
    selected, hosts = {}, set()
    for row in sorted(sources, key=_passage_priority):
        if row["source_role"] == "discovery_context":
            continue
        if row["source_role"] == "passage_candidate":
            row["reading_status"] = "original_passage_unconfirmed"
        elif row["reading_scope"] in ("full_text", "excerpt") or row["source_role"] == "evidence_only":
            continue
        row.setdefault("reading_status", "needs_source_passage")
        try:
            parsed = urllib.parse.urlsplit(row["url"])
            host = parsed.hostname
        except ValueError:
            continue
        if host and parsed.scheme in ("http", "https") and not parsed.username and host not in hosts and len(hosts) < 3:
            selected[row["url"]] = row
            hosts.add(host)
    if selected:
        packs = invoke_capability("wsc:claim_packs", {"urls_or_queries": list(selected), "max_docs": 3},
                                  fallback_fn=list)["result"]
        for pack in packs:
            row = selected.get(pack["url"])
            if row is not None and (body := pack.get("excerpt", "").strip()):
                row.update(text=body, reading_scope="excerpt", reading_status="retrieved_excerpt",
                           reading_receipt={k: pack[k] for k in ("url", "extractor", "quote_sha256")})
                _identify_passage(row)


def _rel_score(s: Mapping[str, Any], toks: set[str], dom: str) -> float:
    blob = f"{s['title']} {s['text'] or s['abstract'] or s['snippet']}".lower()
    ov = sum(1 for t in toks if t in blob) / max(1, len(toks))
    qb = min(0.25, len(_QUANT_RE.findall(blob)) * 0.08)
    ab = min(0.2, (s.get("citations_count") or 0) / 500.0) if dom.startswith("academic") else 0.0
    return round(min(1.0, ov * 0.55 + qb + ab + (0.15 if dom.startswith("academic") and s.get("source_type") == "academic_paper" else 0.05)), 3)


def recon_similar_content(
    topic_or_prompt: str, *, domain_id: Optional[str] = None, sources: Sequence[Any] = (), anti_sources: Sequence[Any] = (),
    allow_live_web: bool = False, max_results: int = 8, goal: str = "", audience: str = "",
) -> Dict[str, Any]:
    prof = get_domain(str(route_task(topic_or_prompt, explicit_domain=domain_id)["domain_id"]))
    queries, raw, prov = build_recon_queries(topic_or_prompt, domain_id=prof.domain_id), list(sources), (["supplied_sources"] if sources else [])
    max_results = max(0, int(max_results))
    if allow_live_web and max_results:
        _gather(queries, prof, max_results, raw, prov)
    toks = {t.lower() for t in re.findall(r"[A-Za-z0-9_-]{3,}|[\u4e00-\u9fff]{2,4}", topic_or_prompt)}
    raw.extend({**(a if isinstance(a, Mapping) else {"text": a}), "source_role": "anti_exemplar"} for a in anti_sources)
    all_sources = _norm_sources(raw)
    anti = [s for s in all_sources if s["source_role"] == "anti_exemplar"]
    ranked = sorted(({**s, "relevance_score": _rel_score(s, toks, prof.domain_id)} for s in all_sources
                     if s["source_role"] not in ("anti_exemplar", "evidence_only", "discovery_context")),
                    key=lambda s: (_passage_priority(s), -s["relevance_score"]))[:max_results]
    if allow_live_web:
        _read_exemplars(ranked + anti)
    pending = [s for s in ranked if s["source_role"] == "passage_candidate"]
    discovery = [s for s in all_sources if s["source_role"] == "discovery_context"] + pending
    ranked = [s for s in ranked if s["source_role"] != "passage_candidate"]
    ex_t = [s["text"] for s in ranked if len(s["text"]) >= 30 and s["reading_scope"] in ("excerpt", "full_text")]
    anti_t = [s["text"] for s in anti if s["text"] and s["reading_scope"] in ("excerpt", "full_text")]
    spec = _induce_standard_bus(ex_t, domain_id=prof.domain_id, goal=goal, audience=audience, anti_exemplars=anti_t, task_context={"topic": topic_or_prompt, "providers": prov})
    return {"schema_version": SCHEMA_VERSION, "domain_id": prof.domain_id, "topic": topic_or_prompt, "allow_live_web": bool(allow_live_web), "providers_used": prov or ["offline_domain_fallback"], "queries_planned": queries, "retrieved_count": len(ranked), "exemplars": ranked, "anti_exemplars": anti, "discovery_sources": discovery, "work_study": build_work_study(prof.domain_id, topic_or_prompt, ranked + anti), "calibration_spec": spec}


def _contradictions(sources: Sequence[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    buckets: Dict[Tuple[str, str], List[Tuple[str, float, str]]] = {}
    for s in sources:
        for ent, num, unit in _QUANT_RE.findall(s["text"] or s["abstract"] or s["snippet"]):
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
        ms = [s["source_id"] for s in norm if any(k in (s["text"] or s["abstract"] or s["snippet"]).lower() for k in _KW_MAP.get(sk, (sk,)))]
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
        _gather(h1, prof, 4, raw, prov)
    norm, secs = _norm_sources(raw), _SEC_NEED.get(prof.family, _SEC_NEED["general"])
    facts = _factual(norm)
    cons, (cm, gaps) = _contradictions(facts), _eval_cov(facts, secs)
    h2: List[Dict[str, str]] = []
    if int(max_hops) >= 2:
        h2 = [{"angle": f"gap_fill:{g}", "query": f"{topic} {g.replace('_', ' ')} evidence"} for g in gaps[:3]] + [{"angle": "resolve_contradiction", "query": f"{topic} {c['topic_metric']} setup diff"} for c in cons[:2]]
        if allow_live_web and h2:
            _gather(h2, prof, 3, raw, prov)
            norm = _norm_sources(raw)
            facts = _factual(norm)
            cons, (cm, gaps) = _contradictions(facts), _eval_cov(facts, secs)
    if allow_live_web:
        _read_exemplars([s for s in norm if s["source_role"] in ("exemplar", "anti_exemplar", "passage_candidate")])
    bib, gb = [], []
    for i, s in enumerate(norm, start=1):
        auths, tit, ven, yr, u = s.get("authors") or ["Anon"], str(s.get("title", "Untitled")).replace("{", "").replace("}", ""), str(s.get("venue", "Online")).replace("{", "").replace("}", ""), s.get("year") or "n.d.", str(s.get("url") or "")
        ent = "article" if s.get("source_type") == "academic_paper" else "misc"
        tag_gb = "J" if s.get("source_type") == "academic_paper" else ("EB/OL" if u else "M")
        bib.append(f"@{ent}{{{s['cite_key']},\n  title={{{tit}}},\n  author={{{' and '.join(map(str, auths))}}},\n  journal={{{ven}}},\n  year={{{yr}}}" + (f",\n  url={{{u}}}" if u else "") + "\n}")
        gb.append(f"[{i}] {', '.join(map(str, auths))}. {tit}[{tag_gb}]. {ven}, {yr}." + (f" {u}." if u else ""))
    studies = [s for s in norm if s["source_role"] not in ("discovery_context", "passage_candidate")]
    passages = [s for s in studies if s["reading_scope"] in ("excerpt", "full_text") and len(s["text"]) >= 30]
    spec = _induce_standard_bus([s["text"] for s in passages if s["source_role"] not in ("anti_exemplar", "evidence_only")],
                                anti_exemplars=[s["text"] for s in passages if s["source_role"] == "anti_exemplar"],
                                domain_id=prof.domain_id, goal=goal, task_context={"topic": topic, "dossier": True})
    identity = json.dumps([topic, prof.domain_id, goal, draft_text, h1, h2, norm], ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return {"schema_version": SCHEMA_VERSION, "dossier_id": f"dos_{hashlib.sha256(identity.encode()).hexdigest()[:20]}", "domain_id": prof.domain_id, "topic": topic, "providers_used": prov or ["offline_gap_plan"], "sources_count": len(norm), "sources": norm, "source_diversity": summarize_source_diversity(norm), "hop1_queries": h1, "hop2_queries": h2, "contradictions": cons, "coverage_matrix": cm, "coverage_ratio": round(sum(1 for r in cm if r["covered"]) / max(1, len(cm)), 3), "knowledge_gaps": gaps, "work_study": build_work_study(prof.domain_id, topic, studies), "evidence_text": "\n".join(f"[{s['source_id']}] ({s['cite_key']}) {s['text'] or s['abstract'] or s['snippet']} {s['url']}".strip() for s in facts), "bibtex": "\n\n".join(bib), "gbt7714": gb, "calibration_spec": spec}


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
    fnds.extend(check_cross_source_inference(ir.masked))
    return {"schema_version": SCHEMA_VERSION, "plugin": "research_engine", "passed": not any(f["severity"] == "blocking" for f in fnds), "skipped": False, "used_references": refs, "dossier_sources_count": len(srcs), "coverage_ratio": float(dos.get("coverage_ratio", 0.0) or 0.0), "findings": fnds, "metrics": {"research_dossier_active": 1, "dossier_sources_count": len(srcs), "used_references": refs, "contradictions_count": len(dos.get("contradictions") or ())}}


def run_plugin_audit(text: str, domain_id: str, context: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    return audit_research_grounding(text, domain_id=domain_id, context=context)


__all__ = ["MODULE_MANIFEST", "audit_research_grounding", "build_recon_queries", "compile_deep_research_dossier", "recon_similar_content", "run_plugin_audit"]
