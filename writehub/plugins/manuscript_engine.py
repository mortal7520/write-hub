"""Multi-file manuscript linker, terminology & RTM auditor."""

from __future__ import annotations
import os, re, shutil
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple
from ..kernel.contracts import SCHEMA_VERSION
from ..kernel.fast_core import mk_fnd, parse_doc

MODULE_MANIFEST = {
    "id": "manuscript_engine",
    "slot": "plugin",
    "version": "4.0.0",
    "capabilities": ['manuscript_engine:audit_project', 'manuscript_engine:audit_unit'],
    "uses_slots": ['citation_index', 'pdf_typesetter'],
    "fallback": "detach_and_return_receipt",
}

_TEX_LBL = re.compile(r"\\label\{([^}]+)\}")
_TEX_REF = re.compile(r"\\(?:eq|page|auto|c|C)?ref\{([^}]+)\}")
_TEX_CIT = re.compile(r"\\cite[a-zA-Z*]*\{([^}]+)\}")
_BIB_KEY = re.compile(r"(?:@[a-zA-Z]+\{\s*([^,\s]+)|\\bibitem(?:\[[^\]]*\])?\{([^}]+)\})")
_TEX_INC = re.compile(r"\\(?:input|include|subfile)\{([^}]+)\}")
_FENCE_RE = re.compile(r"```[^\n]*\n.*?```|~~~[^\n]*\n.*?~~~", re.DOTALL)
_ICODE_RE = re.compile(r"`[^`\n]+`")
_sp = lambda m: re.sub(r"[^\n]", " ", m.group(0))
def _strip_fences(raw: str, *, inline: bool = False) -> str:
    s = _FENCE_RE.sub(_sp, raw)
    return _ICODE_RE.sub(_sp, s) if inline else s
_MD_HD = re.compile(r"(?m)^#{1,6}\s+(.+?)\s*$")
_MD_ANC = re.compile(r'(?:\{#([A-Za-z0-9_-]+)\}|<a[^>]+(?:id|name)=["\']([^"\']+)["\'])')
_MD_LNK = re.compile(r"!?\[[^\]]*\]\(([^)#\s]+)?(#[^)\s]+)?\)")
_SYM_EN = re.compile(r"\$([A-Za-z\\][A-Za-z0-9_\\{}]{0,16})\$\s+(?:denotes|represents|is defined as|stands for|is the)\s+([A-Za-z][A-Za-z0-9 _-]{2,36})", re.I)
_SYM_ZH = re.compile(r"(?:令|其中|记)\s*\$([A-Za-z\\][A-Za-z0-9_\\{}]{0,16})\$\s*(?:表示|为|代表|指代)\s*([\u4e00-\u9fffA-Za-z0-9_-]{2,20})")
_ACR = re.compile(r"\b([A-Z]{3,6})\b")
_REQ = re.compile(r"\b((?:REQ|FR|NFR|SPEC)-[A-Z0-9_-]+)\b")
_QCLAIM = re.compile(r"(?:\d+(?:\.\d+)?\s*(?:%|ms|s|MB|GB|x|倍)|\b(?:always|never|guarantees?|outperforms?|proves?)\b|始终|必然|证明|全面超越)")
_ANCH = re.compile(r"(?:\\cite|\\ref|https?://|\[[S\d]+\]|\\begin\{table\}|\\begin\{figure\}|\|---)")
_IGN = frozenset({".git", "node_modules", "__pycache__", "dist", "build", ".venv", "venv", ".superpowers", ".pytest_cache", ".mypy_cache", ".ruff_cache"})
_TYP_LBL = re.compile(r"<([A-Za-z][A-Za-z0-9_:-]{1,40})>")
_TYP_AT = re.compile(r"(?<![A-Za-z0-9._-])@([A-Za-z][A-Za-z0-9_:-]{1,40})")
_EXTS = frozenset({".tex", ".bib", ".md", ".mdx", ".qmd", ".typ", ".rst", ".txt"})
_ACR_SKIP = frozenset({"HTTP", "JSON", "HTML", "UTF", "API", "CLI", "MCP", "PDF", "URL", "SQL", "REQ", "SPEC"})
_ln = lambda s, p: s.count("\n", 0, max(0, p)) + 1
_slug = lambda t: re.sub(r"\s+", "-", re.sub(r"[^\w\u4e00-\u9fff\s-]", "", re.sub(r"\{#[^}]+\}", "", t).strip().lower())).strip("-")
def _collect(pdir: Optional[str | Path], files: Optional[Mapping[str, str]]) -> Dict[str, str]:
    out = {k.replace("\\", "/").lstrip("./"): str(v) for k, v in (files or {}).items() if str(k).replace("\\", "/").lstrip("./")}
    if pdir and (root := Path(pdir).resolve()).is_dir():
        for dp, dns, fns in os.walk(root):
            dns[:] = sorted(d for d in dns if d not in _IGN and not Path(dp, d).is_symlink())
            for fn in sorted(fns):
                fp = Path(dp) / fn
                if fp.is_symlink() or fp.suffix.lower() not in _EXTS:
                    continue
                try:
                    rp = fp.resolve()
                    if rp.is_relative_to(root):
                        out.setdefault(rp.relative_to(root).as_posix(), rp.read_text("utf-8-sig", errors="replace"))
                        if len(out) >= 120:
                            return out
                except OSError as exc:
                    _ = exc
    return out
def _norm_reqs(reqs: Sequence[Any], loaded: Mapping[str, str]) -> List[Dict[str, Any]]:
    its: List[Dict[str, Any]] = []
    for i, r in enumerate(reqs, start=1):
        if isinstance(r, str) and r.strip():
            m = _REQ.search(r)
            its.append({"req_id": m.group(1) if m else f"REQ-{i:02d}", "text": r.strip(), "keywords": [w.lower() for w in re.findall(r"[A-Za-z0-9_-]{4,}|[\u4e00-\u9fff]{2,6}", r) if not w.upper().startswith(("REQ-", "FR-", "NFR-"))][:6]})
        elif isinstance(r, Mapping):
            rid, txt = str(r.get("id") or r.get("req_id") or f"REQ-{i:02d}").strip(), str(r.get("text") or r.get("title") or "").strip() or str(r.get("id") or f"REQ-{i:02d}")
            its.append({"req_id": rid, "text": txt, "keywords": [str(k).lower() for k in (r.get("keywords") or ())] or [w.lower() for w in re.findall(r"[A-Za-z0-9_-]{4,}|[\u4e00-\u9fff]{2,6}", txt)][:5]})
    if not its:
        for fn, body in loaded.items():
            if fn.lower().endswith(("spec.md", "prd.md", "requirements.md")):
                for m in _REQ.finditer(body):
                    if not any(x["req_id"] == m.group(1) for x in its):
                        its.append({"req_id": m.group(1), "text": body.splitlines()[_ln(body, m.start()) - 1].strip()[:140], "keywords": []})
    return its
def _norm_rel(base_dir: str, rel_target: str) -> str:
    parts: List[str] = []
    joined = f"{base_dir}/{rel_target}" if base_dir not in ("", ".") else rel_target.lstrip("./")
    for seg in joined.split("/"):
        if seg == ".." and parts:
            parts.pop()
        elif seg and seg not in (".", ".."):
            parts.append(seg)
    return "/".join(parts)


def _scan_tex_bib(fn: str, raw: str, nf: str, low: str, loaded: Mapping[str, str], st: Dict[str, Any], fnds: List[Dict[str, Any]]) -> None:
    for m in _TEX_LBL.finditer(nf):
        lb = m.group(1).strip()
        if lb in st["labels"]:
            fnds.append(mk_fnd("manuscript-duplicate-label", "blocking", _ln(raw, m.start()), f"{fn}: Duplicate \\label{{{lb}}} (with {st['labels'][lb]}).", lb, "Use unique labels."))
        else:
            st["labels"][lb] = fn
    for m in _BIB_KEY.finditer(nf):
        if (bk := (m.group(1) or m.group(2) or "").strip()):
            st["bibs"].add(bk)
    if not low.endswith(".tex"):
        return
    for m in _TEX_REF.finditer(nf):
        st["refs"].extend((fn, _ln(raw, m.start()), k.strip()) for k in m.group(1).split(",") if k.strip())
    for m in _TEX_CIT.finditer(nf):
        for k in (x.strip() for x in m.group(1).split(",") if x.strip()):
            st["cits"].append((fn, _ln(raw, m.start()), k))
            st["ucit"].add(k)
    btex = Path(fn).parent.as_posix()
    for m in _TEX_INC.finditer(nf):
        t = m.group(1).strip().replace("\\", "/")
        c = t if t.endswith(".tex") else f"{t}.tex"
        cands = [c.lstrip("./")] + ([_norm_rel(btex, c)] if btex not in ("", ".") else [])
        if not any(cr in loaded for cr in cands):
            fnds.append(mk_fnd("manuscript-missing-include", "blocking", _ln(raw, m.start()), f"{fn}: Missing \\input/{t}.", t, "Fix relative include path."))


def _scan_md_or_typ(fn: str, raw: str, nf: str, nl: str, low: str, st: Dict[str, Any]) -> None:
    if low.endswith(".typ"):
        for m in _TYP_LBL.finditer(nf):
            lb = m.group(1).strip()
            if not lb.startswith(("http", "mailto")):
                st["labels"].setdefault(lb, fn)
        for m in _TYP_AT.finditer(nl):
            tok = m.group(1).strip()
            if tok.startswith(("sec-", "fig-", "tbl-", "eq-")):
                st["refs"].append((fn, _ln(raw, m.start()), tok))
            else:
                st["cits"].append((fn, _ln(raw, m.start()), tok))
                st["ucit"].add(tok)
        return
    anc = st["mda"].setdefault(fn, set())
    anc.update(s for hm in _MD_HD.finditer(nf) if (s := _slug(hm.group(1))))
    anc.update((am.group(1) or am.group(2) or "").strip().lower() for am in _MD_ANC.finditer(nf) if (am.group(1) or am.group(2)))
    bdir = Path(fn).parent.as_posix()
    for lm in _MD_LNK.finditer(nl):
        tp, fg = (lm.group(1) or "").strip().split("?", 1)[0], (lm.group(2) or "").lstrip("#").lower()
        if tp.startswith(("http://", "https://", "mailto:", "tel:", "data:", "file:", "javascript:")):
            continue
        if tp:
            st["mdl"].append((fn, _ln(raw, lm.start()), _norm_rel(bdir, tp), fg))
        elif fg:
            st["mdl"].append((fn, _ln(raw, lm.start()), fn, fg))


def _scan_symbols_and_terms(fn: str, raw: str, nf: str, low: str, ir: Any, st: Dict[str, Any], fnds: List[Dict[str, Any]]) -> None:
    for pat in (_SYM_EN, _SYM_ZH):
        for sm in pat.finditer(nf):
            st["sdefs"].setdefault(sm.group(1).strip(), []).append((fn, re.sub(r"\s+", " ", sm.group(2).strip().lower()), _ln(raw, sm.start())))
    for am in _ACR.finditer(ir.masked):
        if (ac := am.group(1)) not in _ACR_SKIP:
            st["acnt"][ac] += 1
            win = ir.masked[max(0, am.start() - 48) : min(len(ir.masked), am.end() + 48)]
            if any(p in win for p in (f"({ac})", f"（{ac}）", f"{ac} (", f"{ac}（")):
                st["dacr"].add(ac)
    for tok in ir.latin_words:
        if len(tok) >= 5 and any(c.isupper() for c in tok):
            st["tvars"].setdefault(tok.lower(), Counter())[tok] += 1
    if not low.endswith((".bib", "spec.md")):
        qc, ac = len(_QCLAIM.findall(ir.masked)), len(_ANCH.findall(raw))
        st["cdens"].append({"file": fn, "claims_or_metrics": qc, "anchors": ac, "ungrounded_ratio": round(qc / max(1, ac), 2)})
        if qc >= 4 and ac == 0:
            fnds.append(mk_fnd("manuscript-ungrounded-chapter", "review_required", 1, f"{fn}: {qc} assertions with 0 citations/tables.", fn, "Attach \\cite/[S#]/tables."))


def _check_graph_and_terms(loaded: Mapping[str, str], root: Optional[Path], glossary: Sequence[str], st: Dict[str, Any], fnds: List[Dict[str, Any]]) -> Tuple[List[Any], List[Any], List[str]]:
    for fn, ln, rk in st["refs"]:
        if rk not in st["labels"]:
            fnds.append(mk_fnd("manuscript-dangling-ref", "blocking", ln, f"{fn}: Unresolved \\ref{{{rk}}}.", rk, "Define \\label."))
    for fn, ln, ck in st["cits"]:
        if ck not in st["bibs"]:
            fnds.append(mk_fnd("manuscript-unresolved-cite", "blocking" if st["bibs"] else "review_required", ln, f"{fn}: Missing \\cite{{{ck}}}.", ck, "Add entry to .bib."))
    for fn, ln, rp, fg in st["mdl"]:
        exists_disk = bool(root is not None and rp and (cand := (root / rp).resolve()).is_relative_to(root) and cand.exists())
        if rp not in loaded and not exists_disk:
            fnds.append(mk_fnd("manuscript-broken-link", "blocking", ln, f"{fn}: Broken link '{rp}'.", rp, "Fix target path."))
        elif fg and rp in st["mda"] and fg not in st["mda"][rp]:
            fnds.append(mk_fnd("manuscript-broken-anchor", "review_required", ln, f"{fn}: Missing '#{fg}' in {rp}.", f"{rp}#{fg}", "Align heading slug."))
    sconfs = []
    for sym, dfs in st["sdefs"].items():
        dist = {(" ".join(re.sub(r"^(?:the|a|an)\s+", "", m).split()[:2]) if m.isascii() else m[:6]): (f, m, l) for f, m, l in dfs}
        if len(dist) >= 2:
            vs = list(dist.values())
            sconfs.append({"symbol": sym, "definitions": [{"file": f, "line": l, "meaning": m} for f, m, l in vs]})
            fnds.append(mk_fnd("manuscript-symbol-collision", "review_required", vs[1][2], f"Math symbol ${sym}$ redefined across files.", sym, "Use unique symbols in notation table."))
    drifts = []
    for lk, cnts in st["tvars"].items():
        if len(cnts) >= 2 and sum(cnts.values()) >= 3:
            vs = [k for k, _ in cnts.most_common()]
            if (not glossary or any(g.lower() == lk and any(v != g for v in vs) for g in glossary)) and (len({v for v in vs if not (v.istitle() and cnts[v] == 1)}) >= 2 or glossary):
                drifts.append({"term": lk, "variants": dict(cnts)})
                fnds.append(mk_fnd("manuscript-terminology-drift", "advisory", 1, f"Inconsistent term casing: {dict(cnts)}.", lk, "Standardize in glossary."))
    xp = lambda a: any(p in b for b in loaded.values() for p in (f"({a})", f"（{a}）", f"{a} (", f"{a}（", f"(`{a}`)", f"（`{a}`）", f"`{a}` (", f"`{a}`（"))
    uacr = [a for a, n in st["acnt"].items() if n >= 3 and a not in st["dacr"] and not xp(a)]
    for a in uacr[:5]:
        fnds.append(mk_fnd("manuscript-undefined-acronym", "advisory", 1, f"Acronym '{a}' ({st['acnt'][a]}x) lacks first-use expansion.", a, f"Define 'Full ({a})'."))
    return sconfs, drifts, uacr


def audit_manuscript_project(*, project_dir: Optional[str | Path] = None, files: Optional[Mapping[str, str]] = None, domain_id: str = "academic_paper", requirements: Sequence[Any] = (), glossary: Sequence[str] = ()) -> Dict[str, Any]:
    loaded, fnds = _collect(project_dir, files), []
    root = Path(project_dir).resolve() if project_dir else None
    if not loaded:
        return {"schema_version": SCHEMA_VERSION, "domain_id": domain_id, "files_count": 0, "passed": False, "findings": [mk_fnd("manuscript-empty-project", "blocking", 1, "No manuscript files loaded.", "", "Supply files or project_dir.")], "reference_graph": {}, "terminology_consistency": {}, "rtm": {}, "build_manifest": {"compilation_ready": False, "entrypoint": None}}
    st: Dict[str, Any] = {"labels": {}, "bibs": set(), "ucit": set(), "refs": [], "cits": [], "mda": {}, "mdl": [], "sdefs": {}, "acnt": Counter(), "dacr": set(), "tvars": {}, "cdens": [], "ents": []}
    for fn in sorted(loaded):
        raw, low = loaded[fn], fn.lower()
        nf, nl, ir = _strip_fences(raw), _strip_fences(raw, inline=True), parse_doc(raw)
        if "\\documentclass" in raw or fn.endswith(("main.tex", "README.md", "SPEC.md")):
            st["ents"].append(fn)
        if low.endswith((".tex", ".bib")):
            _scan_tex_bib(fn, raw, nf, low, loaded, st, fnds)
        elif low.endswith((".typ", ".md", ".mdx", ".qmd")):
            _scan_md_or_typ(fn, raw, nf, nl, low, st)
        _scan_symbols_and_terms(fn, raw, nf, low, ir, st, fnds)
    sconfs, drifts, uacr = _check_graph_and_terms(loaded, root, glossary, st, fnds)
    rlist, rtm = _norm_reqs(requirements, loaded), []
    for rq in rlist:
        rpat = re.compile(rf"(?<![A-Za-z0-9_-]){re.escape(rq['req_id'])}(?![A-Za-z0-9_-])", re.I)
        hits = [fn for fn, body in loaded.items() if not fn.lower().endswith(("spec.md", "prd.md", "requirements.md")) and (rpat.search(body) or (rq["keywords"] and sum(1 for k in rq["keywords"] if k in body.lower()) >= max(1, (len(rq["keywords"]) + 1) // 2)))]
        rtm.append({"req_id": rq["req_id"], "covered": bool(hits), "matched_files": hits})
        if not hits:
            fnds.append(mk_fnd("manuscript-rtm-gap", "blocking" if requirements else "review_required", 1, f"{rq['req_id']} lacks chapter coverage.", rq["req_id"], "Cover requirement in manuscript."))
    tools = {t: bool(shutil.which(t)) for t in ("xelatex", "pdflatex", "latexmk", "pandoc")} if any(f.lower().endswith(".tex") for f in loaded) else {"pandoc": bool(shutil.which("pandoc"))}
    blk = any(f["severity"] == "blocking" for f in fnds)
    return {"schema_version": SCHEMA_VERSION, "domain_id": domain_id, "files_count": len(loaded), "files": sorted(loaded), "passed": not blk, "findings": fnds, "reference_graph": {"labels_count": len(st["labels"]), "bib_keys_count": len(st["bibs"]), "dangling_refs": sum(1 for f in fnds if f["rule_id"] == "manuscript-dangling-ref"), "unresolved_cites": sum(1 for f in fnds if f["rule_id"] == "manuscript-unresolved-cite"), "orphan_bib_keys": sorted(st["bibs"] - st["ucit"])[:20], "broken_links": sum(1 for f in fnds if f["rule_id"] == "manuscript-broken-link")}, "terminology_consistency": {"symbol_conflicts": sconfs, "casing_drifts": drifts[:10], "undefined_acronyms": uacr[:10]}, "chapter_assertion_density": st["cdens"], "rtm": {"requirements_count": len(rlist), "covered_count": sum(1 for r in rtm if r["covered"]), "coverage_ratio": round(sum(1 for r in rtm if r["covered"]) / max(1, len(rlist)), 3) if rlist else 1.0, "rows": rtm}, "build_manifest": {"entrypoint": st["ents"][0] if st["ents"] else sorted(loaded)[0], "available_compilers": tools, "compilation_ready": not blk}}
def audit_manuscript_unit(text: str, domain_id: str = "academic_paper", context: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    ctx = context or {}
    mfiles, pdir, reqs = ctx.get("manuscript_files"), ctx.get("project_dir"), ctx.get("requirements") or ()
    if not mfiles and not pdir and not reqs:
        return {"schema_version": SCHEMA_VERSION, "plugin": "manuscript_engine", "passed": True, "skipped": True, "skipped_reason": "single_unit_no_manuscript_graph", "findings": [], "metrics": {"manuscript_engine_active": 0}}
    merged = dict(mfiles) if isinstance(mfiles, Mapping) else {}
    cname = str(ctx.get("unit_name") or "__current_unit.md")
    if text.strip() and cname not in merged:
        merged[cname] = text
    rep = audit_manuscript_project(project_dir=pdir, files=merged or None, domain_id=domain_id, requirements=reqs, glossary=ctx.get("glossary") or ())
    return {"schema_version": SCHEMA_VERSION, "plugin": "manuscript_engine", "passed": bool(rep["passed"]), "skipped": False, "manuscript_report": rep, "findings": rep["findings"], "metrics": {"manuscript_engine_active": 1, "manuscript_files_count": rep["files_count"], "rtm_coverage_ratio": rep["rtm"]["coverage_ratio"]}}
def run_plugin_audit(text: str, domain_id: str, context: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    return audit_manuscript_unit(text, domain_id=domain_id, context=context)
__all__ = ["audit_manuscript_project", "audit_manuscript_unit", "run_plugin_audit"]
