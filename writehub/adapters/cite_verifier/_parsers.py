"""BibTeX / LaTeX / Markdown bibliography parsers, prose context extractor & GB/T 7714 formatter."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Mapping, Set, Tuple

_BIB_START_RE = re.compile(r"@([A-Za-z]+)\s*\{\s*([^,\s{}]+)\s*,")
_BIBITEM_RE = re.compile(r"\\bibitem(?:\[[^\]]*\])?\{([^}\s]+)\}\s*([^\n\\]+)")
_NUM_REF_RE = re.compile(r"(?m)^\s*\[(\d+)\]\s*(.+)$")
_DOI_RE = re.compile(r"(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)")
_ARXIV_RE = re.compile(r"\b(?:arXiv:)?(\d{4}\.\d{4,5}(?:v\d+)?|[a-z-]+/\d{7}(?:v\d+)?)\b", re.I)
_COMMENT_LINE_RE = re.compile(r"(?m)^[ \t]*%[^\n]*\n?")
_SUFFIX_SET = frozenset({"jr", "jr.", "sr", "sr.", "ii", "iii", "iv"})
_YEAR_RE = re.compile(r"\b(19\d{2}|20\d{2})\b")
_TOKEN_RE = re.compile(r"[A-Za-z]{3,}|[\u4e00-\u9fff]{2,}")
_STOP_WORDS = frozenset({
    "the", "and", "for", "with", "from", "that", "this", "into", "using", "based", "via",
    "over", "under", "study", "paper", "method", "model", "system", "approach", "results",
    "show", "shows", "adopt", "cite", "cites", "claim", "claims", "et", "al",
})

_BIB_TYPE_TO_ENTRY = {
    "article": "journal",
    "inproceedings": "conference",
    "conference": "conference",
    "proceedings": "conference",
    "book": "book",
    "inbook": "book",
    "incollection": "book",
    "patent": "patent",
    "phdthesis": "thesis",
    "mastersthesis": "thesis",
    "thesis": "thesis",
    "misc": "web",
    "online": "web",
    "electronic": "web",
    "techreport": "report",
}

_ENTRY_TO_GBT = {
    "journal": "J",
    "conference": "C",
    "book": "M",
    "patent": "P",
    "thesis": "D",
    "report": "R",
    "web": "EB/OL",
}


def content_tokens(text: str) -> Set[str]:
    return {t.lower() for t in _TOKEN_RE.findall(text or "") if t.lower() not in _STOP_WORDS}


def normalize_doi(raw: str) -> str:
    s = (raw or "").strip()
    s = re.sub(r"^[\s(<\[{\"']+", "", s)
    s = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", s, flags=re.I)
    m = _DOI_RE.search(s)
    d = (m.group(1) if m else s).rstrip(".,;\"'>]}")
    while d.endswith(")") and d.count(")") > d.count("("):
        d = d[:-1].rstrip(".,;")
    return d.lower()


def _parse_authors(raw: str) -> List[str]:
    txt = (raw or "").strip()
    if not txt:
        return []
    if txt.startswith("{") and txt.endswith("}") and " and " not in txt[1:-1]:
        corp = re.sub(r"\s+", " ", txt[1:-1]).strip()
        return [corp] if corp else []
    out: List[str] = []
    parts: List[str] = []
    cur, depth = [], 0
    i = 0
    while i < len(txt):
        if txt[i] == "{":
            depth += 1
            cur.append(txt[i])
        elif txt[i] == "}":
            depth = max(0, depth - 1)
            cur.append(txt[i])
        elif depth == 0 and txt[i : i + 5].lower() == " and ":
            parts.append("".join(cur).strip())
            cur = []
            i += 5
            continue
        elif depth == 0 and txt[i] == ";":
            parts.append("".join(cur).strip())
            cur = []
        else:
            cur.append(txt[i])
        i += 1
    if cur:
        parts.append("".join(cur).strip())
    for part in parts:
        if not part:
            continue
        if part.startswith("{") and part.endswith("}"):
            corp = re.sub(r"[{}]", "", part).strip()
            if corp:
                out.append(corp)
            continue
        p = re.sub(r"[{}]", "", part).strip()
        if not p:
            continue
        if "," in p:
            surname = p.split(",", 1)[0].strip()
            out.append(surname or p)
        else:
            toks = p.split()
            while len(toks) >= 2 and toks[-1].lower() in _SUFFIX_SET:
                toks.pop()
            out.append(toks[-1] if toks else p)
    return out


def _iter_bibtex_entries(raw_bib: str) -> List[Tuple[str, str, Dict[str, str]]]:
    cleaned = _COMMENT_LINE_RE.sub("\n", raw_bib or "")
    out: List[Tuple[str, str, Dict[str, str]]] = []
    pos = 0
    while (m := _BIB_START_RE.search(cleaned, pos)) is not None:
        btype, ck = m.group(1).strip().lower(), m.group(2).strip()
        i, n, depth = m.end(), len(cleaned), 1
        while i < n and depth > 0:
            if cleaned[i] == "{" and (i == 0 or cleaned[i - 1] != "\\"):
                depth += 1
            elif cleaned[i] == "}" and (i == 0 or cleaned[i - 1] != "\\"):
                depth -= 1
            i += 1
        body = cleaned[m.end() : max(m.end(), i - 1)]
        pos = i
        fields: Dict[str, str] = {}
        fp, fn_len = 0, len(body)
        while fp < fn_len:
            fm = re.search(r"([A-Za-z_][A-Za-z0-9_-]*)\s*=\s*", body[fp:])
            if not fm:
                break
            key = fm.group(1).lower()
            vp = fp + fm.end()
            if vp >= fn_len:
                break
            if body[vp] == "{":
                vd, vi = 1, vp + 1
                while vi < fn_len and vd > 0:
                    if body[vi] == "{" and body[vi - 1] != "\\":
                        vd += 1
                    elif body[vi] == "}" and body[vi - 1] != "\\":
                        vd -= 1
                    vi += 1
                raw_v = body[vp + 1 : max(vp + 1, vi - 1)]
                fp = vi
            elif body[vp] == '"':
                vi = vp + 1
                while vi < fn_len and not (body[vi] == '"' and body[vi - 1] != "\\"):
                    vi += 1
                raw_v = body[vp + 1 : vi]
                fp = vi + 1
            else:
                vm = re.match(r"([^,\n}]+)", body[vp:])
                raw_v = vm.group(1) if vm else ""
                fp = vp + (vm.end() if vm else 1)
            if key == "author":
                fields["_author_raw_braced"] = re.sub(r"\s+", " ", raw_v).strip()
            fields[key] = re.sub(r"\s+", " ", raw_v.replace("{", "").replace("}", "")).strip()
        out.append((btype, ck, fields))
    return out


def parse_bibliography(bib_or_tex: str) -> List[Dict[str, Any]]:
    entries: List[Dict[str, Any]] = []
    for btype, ck, fields in _iter_bibtex_entries(bib_or_tex or ""):
        yr_str = fields.get("year", "")
        ym = _YEAR_RE.search(yr_str)
        etype = _BIB_TYPE_TO_ENTRY.get(btype, "journal")
        if btype == "article" and not fields.get("journal") and fields.get("booktitle"):
            etype = "conference"
        if fields.get("url") and btype in ("misc", "online", "electronic"):
            etype = "web"
        venue = fields.get("journal") or fields.get("booktitle") or fields.get("publisher") or fields.get("institution") or ""
        doi = normalize_doi(fields.get("doi", ""))
        ax_m = _ARXIV_RE.search(fields.get("eprint", "") or fields.get("journal", "") or fields.get("url", ""))
        entries.append({
            "cite_key": ck,
            "bib_type": btype,
            "entry_type": etype,
            "title": fields.get("title", ""),
            "authors": _parse_authors(fields.get("_author_raw_braced") or fields.get("author", "")),
            "author_raw": fields.get("author", ""),
            "year": int(ym.group(1)) if ym else 0,
            "venue": venue,
            "doi": doi,
            "arxiv_id": ax_m.group(1).lower() if ax_m else "",
            "url": fields.get("url", ""),
        })
    if entries:
        return entries
    for bm in _BIBITEM_RE.finditer(bib_or_tex or ""):
        ck, line = bm.group(1).strip(), bm.group(2).strip()
        ym = _YEAR_RE.search(line)
        dm = _DOI_RE.search(line)
        entries.append({
            "cite_key": ck, "bib_type": "bibitem", "entry_type": "journal",
            "title": line[:120], "authors": [], "author_raw": "",
            "year": int(ym.group(1)) if ym else 0, "venue": "",
            "doi": normalize_doi(dm.group(1)) if dm else "", "arxiv_id": "", "url": "",
        })
    if entries:
        return entries
    for nm in _NUM_REF_RE.finditer(bib_or_tex or ""):
        ck, line = nm.group(1), nm.group(2).strip()
        ym = _YEAR_RE.search(line)
        dm = _DOI_RE.search(line)
        entries.append({
            "cite_key": ck, "bib_type": "numeric", "entry_type": "web" if "http" in line else "journal",
            "title": line[:120], "authors": [], "author_raw": "",
            "year": int(ym.group(1)) if ym else 0, "venue": "",
            "doi": normalize_doi(dm.group(1)) if dm else "", "arxiv_id": "", "url": "",
        })
    return entries


def extract_prose_cite_contexts(prose_text: str) -> Dict[str, List[str]]:
    if not (prose_text or "").strip():
        return {}
    contexts: Dict[str, List[str]] = {}
    clauses = re.split(r"(?<=[.!?。！？；;])\s+|\n{2,}", prose_text)
    cite_re = re.compile(r"\\cite[a-zA-Z]*\*?(?:\[[^\]]*\])*\{([^}]+)\}")
    for sent in clauses:
        for sub_clause in re.split(r",\s+(?=(?:and\s+)?(?:cite|claim|adopt|show|prove)\b)|；", sent):
            for cm in cite_re.finditer(sub_clause):
                clean_cl = cite_re.sub("", sub_clause).strip()
                for k in (x.strip() for x in cm.group(1).split(",") if x.strip()):
                    contexts.setdefault(k, []).append(clean_cl)
    return contexts


def format_gbt7714(idx: int, entry: Mapping[str, Any]) -> str:
    etype = str(entry.get("entry_type") or "journal")
    tag = _ENTRY_TO_GBT.get(etype, "J")
    url = str(entry.get("url") or "").strip()
    if url and tag == "J" and not entry.get("venue"):
        tag = "EB/OL"
    auths = list(entry.get("authors") or ())
    auth_str = ", ".join(str(a) for a in auths[:3]) + (", et al" if len(auths) > 3 else "") if auths else (str(entry.get("author_raw") or "Anon"))
    title = str(entry.get("title") or "Untitled").rstrip(".")
    venue = str(entry.get("venue") or "").strip()
    yr = entry.get("year") or ""
    doi = str(entry.get("doi") or "").strip()
    tail_parts = [p for p in (venue, str(yr) if yr else "") if p]
    tail = ", ".join(tail_parts)
    suffix = f" DOI: {doi}." if doi else (f" {url}." if url else "")
    return f"[{idx}] {auth_str}. {title}[{tag}]. {tail}.{suffix}".replace("..", ".")


def format_corrected_bibtex(entry: Mapping[str, Any]) -> str:
    etype = str(entry.get("entry_type") or "journal")
    btype = {"conference": "inproceedings", "book": "book", "patent": "patent", "thesis": "phdthesis", "web": "misc"}.get(etype, "article")
    venue_key = "booktitle" if btype == "inproceedings" else ("publisher" if btype == "book" else "journal")
    auths = " and ".join(str(a) for a in (entry.get("authors") or ())) or str(entry.get("author_raw") or "Unknown")
    lines = [
        f"@{btype}{{{entry.get('cite_key', 'ref')},",
        f"  title = {{{entry.get('title', 'Untitled')}}},",
        f"  author = {{{auths}}},",
    ]
    if entry.get("venue"):
        lines.append(f"  {venue_key} = {{{entry['venue']}}},")
    if entry.get("year"):
        lines.append(f"  year = {{{entry['year']}}},")
    if entry.get("doi"):
        lines.append(f"  doi = {{{entry['doi']}}},")
    if entry.get("url"):
        lines.append(f"  url = {{{entry['url']}}},")
    lines.append("}")
    return "\n".join(lines)
