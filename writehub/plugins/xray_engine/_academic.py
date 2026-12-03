"""Academic LaTeX/BibTeX, IMRaD/CARS & peer-review rebuttal X-Ray auditor."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Tuple

from ...kernel.fast_core import DocumentIR, mk_fnd as _f

_TEX_COMMENT_RE = re.compile(r"(?m)(?<!\\)%.*$")
_CITE_RE = re.compile(r"\\cite[a-zA-Z]*\*?(?:\[[^\]]*\])*\{([^}]+)\}")
_REF_RE = re.compile(r"\\(?:eq|auto|page|c)?ref\{([^}]+)\}")
_LABEL_RE = re.compile(r"\\label\{([^}]+)\}")
_BIB_KEY_RE = re.compile(r"@\w+\{([^,\s]+)\s*,|\\bibitem(?:\[[^\]]*\])?\{([^}]+)\}")
_BIB_SEC_RE = re.compile(
    r"(?im)^(?:(?:#{1,3}\s*)?(?:References?|Bibliography|参考文献)\b|\\section\*?\{(?:References?|Bibliography|参考文献)\}|\\begin\{thebibliography\})"
)
_NUM_REF_DEF_RE = re.compile(r"(?m)^(?:\[(\d+)\]|(\d+)\.)\s+\S")
_NUM_CITE_RE = re.compile(r"\[(\d+(?:\s*[,;，；-]\s*\d+)*)\]")
_PH_CITE_RE = re.compile(r"(?:\[\?\]|\\cite\{(?:to" + r"do|tbd|ref|xxx)\}|\[Citation needed\]|\(Author,\s*Year\))", re.I)
_FIG_CITE_RE = re.compile(r"(?:(?<!^)(?<!\n)\bFig(?:ure)?\.?\s*(\d+)|(?<!^)(?<!\n)图\s*(\d+))", re.I)
_TBL_CITE_RE = re.compile(r"(?:(?<!^)(?<!\n)\bTable\s*(\d+)|(?<!^)(?<!\n)表\s*(\d+))", re.I)
_CARS_GAP_RE = re.compile(r"\b(?:however|little is known|remains? unclear|limited work|gap)\b|然而|尚不清楚|亟待解决", re.I)
_HOSTILE_REB_RE = re.compile(r"\b(?:obviously you|you failed to read|reviewer misunderstood|clearly wrong|you are wrong)\b", re.I)


def audit_academic_and_rebuttal(ir: DocumentIR, dom: str) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    raw = _TEX_COMMENT_RE.sub(lambda m: " " * len(m.group(0)), ir.raw)
    fnds: List[Dict[str, Any]] = []
    cites = [(k.strip(), ir.line_at(m.start(), "raw")) for m in _CITE_RE.finditer(raw) for k in m.group(1).split(",") if k.strip()]
    bibs = {m.group(1) or m.group(2) for m in _BIB_KEY_RE.finditer(raw) if (m.group(1) or m.group(2))}
    if bibs:
        miss: set[str] = set()
        for k, ln in cites:
            if k not in bibs and k not in miss:
                miss.add(k)
                fnds.append(_f("acad-dangling-citation-key", "blocking", ln, f"Cited key '{k}' missing from bibliography.", k, "Add matching BibTeX/bibitem entry."))
        if (unc := sorted(bibs - {k for k, _ in cites})):
            fnds.append(_f("acad-uncited-bib-entry", "advisory", 1, f"{len(unc)} unused bibliography keys (e.g. {unc[0]}).", unc[0], "Cite or prune unused bib entries."))
    labels = {m.group(1).strip() for m in _LABEL_RE.finditer(raw)}
    if labels:
        for rm in _REF_RE.finditer(raw):
            if (rk := rm.group(1).strip()) not in labels:
                fnds.append(_f("acad-dangling-label-ref", "blocking", ir.line_at(rm.start(), "raw"), rf"LaTeX \ref{{{rk}}} missing \label.", rk, "Add matching \\label."))
                break
    num_defs: set[int] = set()
    b_end = len(ir.raw)
    if (rm := _BIB_SEC_RE.search(ir.raw)):
        b_end = rm.start()
        num_defs = {int(nm.group(1) or nm.group(2)) for nm in _NUM_REF_DEF_RE.finditer(ir.raw[b_end:])}
    if num_defs:
        for cm in _NUM_CITE_RE.finditer(ir.masked[:b_end]):
            nums = [
                n for p in re.split(r"[,;，；]", cm.group(1))
                for s in (p.strip(),)
                for bs in ([x.strip() for x in s.split("-", 1) if x.strip().isdigit()],)
                for n in (range(int(bs[0]), min(int(bs[0]) + 25, int(bs[1]) + 1)) if "-" in s and len(bs) == 2 else ([int(s)] if s.isdigit() else []))
            ]
            if any(n not in num_defs for n in nums):
                fnds.append(_f("acad-dangling-numeric-citation", "blocking", ir.line_at(cm.start(), "raw"), f"Citation {cm.group(0)} missing from References.", cm.group(0), "Align numeric refs."))
                break
    if (mp := _PH_CITE_RE.search(ir.masked)):
        fnds.append(_f("acad-placeholder-citation", "blocking", ir.line_at(mp.start(), "raw"), f"Placeholder citation '{mp.group(0)}'.", mp.group(0), "Supply real citation key."))
    for lbl, pat in (("Figure", _FIG_CITE_RE), ("Table", _TBL_CITE_RE)):
        seen: List[int] = []
        for fm in pat.finditer(ir.masked):
            n = int(fm.group(1) or fm.group(2))
            if n not in seen:
                if seen and n < max(seen):
                    fnds.append(_f("acad-out-of-order-figure-ref", "review_required", ir.line_at(fm.start(), "raw"), f"{lbl} {n} cited after {lbl} {max(seen)}.", fm.group(0), "Renumber figures/tables."))
                    break
                seen.append(n)
    if dom in ("academic_paper", "academic_thesis_zh") and len(ir.clean_body) >= 450:
        low = raw.lower()
        if not (any(k in low for k in ("method", "methodology", "approach", "方法", "模型设计")) and any(k in low for k in ("result", "evaluation", "experiment", "ablation", "结果", "实验"))):
            fnds.append(_f("acad-imrad-missing-method-or-eval", "review_required", 1, "Lacks Method and Evaluation sections.", "", "Include IMRaD Method and Results."))
        if not _CARS_GAP_RE.search(raw[:2400]):
            fnds.append(_f("acad-cars-missing-gap-signal", "advisory", 1, "Opening lacks CARS gap signal.", "", "Contrast prior work limits upfront."))
    if dom == "peer_review_rebuttal" or re.search(r"(?:Reviewer\s*#?\d+|审稿人\s*\d+)", raw, re.I):
        if (mh := _HOSTILE_REB_RE.search(ir.masked)):
            fnds.append(_f("rebuttal-hostile-tone", "blocking", ir.line_at(mh.start(), "raw"), f"Combative rebuttal phrasing '{mh.group(0)}'.", mh.group(0), "Cite Section/Table diff calmly."))
        if not re.search(r"(?:Section|Page|Line|Table|Fig|Appendix|修订|第\s*\d+\s*[节页行])", raw, re.I):
            fnds.append(_f("rebuttal-missing-manuscript-anchor", "review_required", 1, "Rebuttal lacks Section/Line/Table anchors.", "", "Cite exact manuscript locations."))
    return fnds, {"cited_latex_keys": len(cites), "defined_bib_keys": len(bibs), "defined_numeric_refs": len(num_defs), "latex_labels": len(labels)}
