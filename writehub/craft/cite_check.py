"""Fail-honest BibTeX & DOI hallucination verifier catching ghost papers, hijacked DOIs, retractions & year mismatches."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Mapping, Optional, Sequence

from ..core.manifest import is_module_enabled

_ENTRY_RE = re.compile(r"@(\w+)\s*\{\s*([^,\s]+)\s*,([\s\S]*?)\n?\}(?=\s*(?:@|\Z))")
_FIELD_RE = re.compile(r"(\w+)\s*=\s*(?:\{([^{}]*(?:\{[^{}]*\}[^{}]*)*)\}|\"([^\"]*)\"|(\d+))")


def parse_bibtex(bib_text: str) -> List[Dict[str, str]]:
    """Parse BibTeX entries cleanly into normalized dicts."""
    entries: List[Dict[str, str]] = []
    for m in _ENTRY_RE.finditer(bib_text or ""):
        fields: Dict[str, str] = {"entry_type": m.group(1).lower(), "cite_key": m.group(2).strip()}
        for fm in _FIELD_RE.finditer(m.group(3)):
            k = fm.group(1).lower()
            v = next((g for g in fm.groups()[1:] if g is not None), "").strip()
            fields[k] = re.sub(r"\s+", " ", v.replace("{", "").replace("}", ""))
        entries.append(fields)
    return entries


def _norm_title(t: str) -> str:
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", (t or "").lower()).strip()


def verify_bibliography(
    bib_text: str,
    *,
    custom_index: Optional[Sequence[Mapping[str, Any]]] = None,
) -> Dict[str, Any]:
    """Verify BibTeX entries against an authoritative index (fail-honest: 0 parsed entries never passes)."""
    if not is_module_enabled("craft.cite_check"):
        return {"ok": True, "status": "detached", "passed": True, "entries": []}

    parsed = parse_bibtex(bib_text)
    if not parsed:
        return {"ok": False, "status": "no_entries_parsed", "passed": False, "entries_count": 0, "entries": [], "error": "No valid BibTeX entries parsed."}

    idx = list(custom_index or ())
    by_doi = {str(r.get("doi", "")).strip().lower(): r for r in idx if r.get("doi")}
    by_title = {_norm_title(str(r.get("title", ""))): r for r in idx if r.get("title")}

    results: List[Dict[str, Any]] = []
    for ent in parsed:
        ck = ent.get("cite_key", "")
        doi = ent.get("doi", "").strip().lower()
        title = ent.get("title", "")
        ntitle = _norm_title(title)
        year = int(ent["year"]) if ent.get("year", "").isdigit() else 0

        verdict = "verified"
        reason = "Matched authoritative index."
        rec: Optional[Mapping[str, Any]] = None

        if doi:
            rec = by_doi.get(doi)
            if rec is None:
                verdict, reason = "fabricated_doi", f"DOI '{doi}' not found in authoritative index."
        elif ntitle:
            rec = by_title.get(ntitle)
            if rec is None:
                verdict, reason = "ghost_paper", f"Title '{title}' not found in authoritative index."
        else:
            verdict, reason = "malformed", "Entry missing both DOI and title."

        if rec is not None:
            if bool(rec.get("retracted")):
                verdict, reason = "retracted", f"Paper '{rec.get('title')}' is marked RETRACTED."
            elif ntitle and _norm_title(str(rec.get("title", ""))) != ntitle:
                verdict, reason = "hijacked_doi", f"DOI resolves to '{rec.get('title')}', not '{title}'."
            elif year and int(rec.get("year", 0)) != year:
                verdict, reason = "year_mismatch", f"Claimed year {year} conflicts with indexed year {rec.get('year')}."

        results.append({
            "cite_key": ck,
            "doi": doi,
            "title": title,
            "year": year,
            "verdict": verdict,
            "reason": reason,
        })

    passed = all(r["verdict"] == "verified" for r in results)
    return {
        "ok": True,
        "status": "ok",
        "passed": passed,
        "entries_count": len(results),
        "verified_count": sum(1 for r in results if r["verdict"] == "verified"),
        "entries": results,
    }


__all__ = ["parse_bibtex", "verify_bibliography"]
