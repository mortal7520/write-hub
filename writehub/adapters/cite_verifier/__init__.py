"""5-source bibliographic verifier catching fabrication, hijacked DOIs, retractions & laundering."""

from __future__ import annotations

from datetime import date
import re
from typing import Any, Dict, List, Mapping, Optional, Sequence

from ...kernel._cap_handlers import module_manifest
from ...kernel.contracts import SCHEMA_VERSION
from ...kernel.module_bus import get_slot_provider
from ...kernel.store import WriteHubStore
from ._parsers import (
    content_tokens,
    extract_prose_cite_contexts,
    format_corrected_bibtex,
    format_gbt7714,
    normalize_doi,
    parse_bibliography,
)
from ._providers import match_custom_index, resolve_entry_online

MODULE_MANIFEST = module_manifest(
    "cite_verifier", "adapter", fallback="offline_syntax_only",
    uses_slots=["citation_index"],
)


def _author_overlap(entry_authors: Sequence[str], ref_authors: Sequence[str]) -> bool:
    if not entry_authors or not ref_authors:
        return True
    ea = {str(a).strip().lower().split()[-1] for a in entry_authors if str(a).strip()}
    ra = {str(a).strip().lower().split()[-1] for a in ref_authors if str(a).strip()}
    return bool(ea & ra)


def _classify_against_record(
    entry: Mapping[str, Any],
    rec: Mapping[str, Any],
    cite_contexts: Sequence[str],
) -> tuple[str, List[str]]:
    reasons: List[str] = []
    if bool(rec.get("retracted", False)):
        return "retracted", ["Work is flagged as retracted in scholarly retraction index."]
    etoks = content_tokens(str(entry.get("title") or ""))
    rtoks = content_tokens(str(rec.get("title") or ""))
    title_ov = len(etoks & rtoks) / max(1, len(etoks | rtoks)) if (etoks and rtoks) else 1.0
    edoi = normalize_doi(str(entry.get("doi") or ""))
    rdoi = normalize_doi(str(rec.get("doi") or ""))
    eax = str(entry.get("arxiv_id") or "").strip().lower()
    rax = str(rec.get("arxiv_id") or "").strip().lower()
    if edoi and rdoi and edoi != rdoi:
        return "identifier_hijacked", [f"Cited DOI {edoi} conflicts with canonical DOI {rdoi} for '{rec.get('title')}'."]
    if edoi and not rdoi and rec.get("matched_by") == "title":
        return "identifier_hijacked", [f"Unverified/fabricated DOI {edoi} attached to '{rec.get('title')}'."]
    if ((edoi and rdoi and edoi == rdoi) or (eax and rax and eax == rax) or rec.get("matched_by") in ("doi", "arxiv")) and title_ov < 0.35:
        ident = edoi or eax or "identifier"
        return "identifier_hijacked", [f"Identifier {ident} resolves to '{rec.get('title')}', not '{entry.get('title')}'."]
    ey, ry = int(entry.get("year") or 0), int(rec.get("year") or 0)
    if ey and ry and abs(ey - ry) >= 2:
        reasons.append(f"Year mismatch: cited {ey} vs canonical {ry}.")
    if not _author_overlap(entry.get("authors") or (), rec.get("authors") or ()):
        reasons.append(f"Author mismatch: cited {entry.get('authors')} vs canonical {rec.get('authors')}.")
    ev, rv = str(entry.get("venue") or "").strip().lower(), str(rec.get("venue") or "").strip().lower()
    if ev and rv and ev != rv and not (ev in rv or rv in ev) and len(content_tokens(ev) & content_tokens(rv)) == 0:
        if ey != ry or not edoi:
            reasons.append(f"Venue mismatch: cited '{entry.get('venue')}' vs canonical '{rec.get('venue')}'.")
    if reasons:
        return "attribute_mismatch", reasons
    ref_scope = content_tokens(f"{rec.get('title', '')} {rec.get('abstract', '')}")
    if cite_contexts and len(ref_scope) >= 4:
        for ctx_sent in cite_contexts:
            ctoks = content_tokens(ctx_sent)
            if len(ctoks) >= 4 and len(ctoks & ref_scope) == 0:
                return "citation_laundering", [f"Citing claim '{ctx_sent[:80]}' shares zero domain overlap with source abstract."]
    return "verified", []


_VALID_DOI_RE = re.compile(r"^10\.\d{4,9}/\S+$")
_STUB_TITLE_RE = re.compile(r"^(?:untitled|paper\s+title|tbd|to\s*do|placeholder|sample\s+title)$", re.I)


def verify_bibliography(
    bib_or_tex: str,
    *,
    prose_text: str = "",
    allow_online: bool = False,
    custom_index: Optional[Sequence[Mapping[str, Any]]] = None,
    store: Optional[WriteHubStore] = None,
) -> Dict[str, Any]:
    parsed = parse_bibliography(bib_or_tex)
    prose_map = extract_prose_cite_contexts(prose_text)
    slot_prov = get_slot_provider("citation_index")
    eff_online = bool(allow_online and slot_prov not in ("noop",))
    out_entries: List[Dict[str, Any]] = []
    corrected_bib: List[str] = []
    gbt_list: List[str] = []
    blocking_verdicts = {"fabricated_not_found", "identifier_hijacked", "retracted", "attribute_mismatch", "citation_laundering", "invalid_doi_syntax", "duplicate_cite_key"}
    seen_keys: set[str] = set()
    dup_keys: List[str] = []
    max_yr = date.today().year + 1

    for idx, ent in enumerate(parsed, start=1):
        ck = str(ent["cite_key"])
        is_dup = ck in seen_keys
        seen_keys.add(ck)
        if is_dup and ck not in dup_keys:
            dup_keys.append(ck)
        matched: Optional[Dict[str, Any]] = None
        if custom_index is not None and slot_prov != "noop":
            matched = match_custom_index(ent, custom_index)
        elif eff_online:
            matched = resolve_entry_online(ent, store=store)

        merged_for_fmt = dict(ent)
        if matched is not None:
            verdict, notes = _classify_against_record(ent, matched, prose_map.get(ck, ()))
            if verdict in ("verified", "citation_laundering") and matched.get("entry_type"):
                merged_for_fmt["entry_type"] = matched["entry_type"]
            if verdict == "verified":
                for k in ("title", "year", "venue", "doi"):
                    if matched.get(k):
                        merged_for_fmt[k] = matched[k]
                if matched.get("authors"):
                    merged_for_fmt["authors"] = matched["authors"]
        elif (custom_index is not None and slot_prov != "noop") or eff_online:
            verdict, notes = "fabricated_not_found", ["Reference could not be located in configured bibliographic index."]
        else:
            raw_doi = normalize_doi(str(ent.get("doi") or ""))
            raw_title = str(ent.get("title") or "").strip()
            raw_yr = int(ent.get("year") or 0)
            notes = []
            if is_dup:
                verdict = "duplicate_cite_key"
                notes.append(f"Duplicate BibTeX cite key '{ck}'.")
            elif raw_doi and not _VALID_DOI_RE.match(raw_doi):
                verdict = "invalid_doi_syntax"
                notes.append(f"Malformed DOI syntax '{raw_doi}'; expected '10.xxxx/...'.")
            else:
                verdict = "offline_syntax_only"
            if not raw_title or not raw_yr:
                notes.append("Missing title or publication year in offline entry.")
            if raw_title and _STUB_TITLE_RE.match(raw_title):
                notes.append(f"Placeholder title '{raw_title}' detected.")
            if raw_yr and (raw_yr < 1800 or raw_yr > max_yr):
                notes.append(f"Implausible publication year {raw_yr} (expected 1800..{max_yr}).")

        out_entries.append({
            "cite_key": ck,
            "verdict": verdict,
            "entry_type": merged_for_fmt.get("entry_type", "journal"),
            "title": ent.get("title", ""),
            "doi": ent.get("doi", ""),
            "year": ent.get("year", 0),
            "notes": notes,
            "canonical": matched,
        })
        corrected_bib.append(format_corrected_bibtex(merged_for_fmt))
        gbt_list.append(format_gbt7714(idx, merged_for_fmt))

    counts: Dict[str, int] = {}
    for item in out_entries:
        v = str(item["verdict"])
        counts[v] = counts.get(v, 0) + 1
    orphans = sorted({e["cite_key"] for e in out_entries} - set(prose_map.keys())) if prose_text.strip() else []
    passed = not dup_keys and not any(e["verdict"] in blocking_verdicts for e in out_entries)
    return {
        "schema_version": SCHEMA_VERSION,
        "ok": True,
        "passed": passed,
        "mode": "custom_index" if custom_index is not None else ("online_5source" if allow_online else "offline_syntax"),
        "entries_count": len(out_entries),
        "verdict_counts": counts,
        "duplicate_cite_keys": dup_keys,
        "orphan_bib_keys": orphans,
        "entries": out_entries,
        "corrected_bibtex": "\n\n".join(corrected_bib),
        "gbt7714": gbt_list,
    }


__all__ = ["MODULE_MANIFEST", "parse_bibliography", "verify_bibliography"]
