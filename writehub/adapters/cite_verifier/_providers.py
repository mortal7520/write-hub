"""5-source bibliographic metadata & retraction lookup providers + SQLite cache."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Mapping, Optional, Sequence

from ...kernel.migrations import _open_db, migrate_database
from ._parsers import content_tokens, normalize_doi

_UA = "WriteHub/4.0 (mailto:opensource@writehub.local; Local-First Citation Verifier)"


def _http_get_json(url: str, timeout: float = 2.5) -> Optional[Dict[str, Any]]:
    req = urllib.request.Request(url, headers={"User-Agent": _UA, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if 200 <= resp.status < 300:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
                return data if isinstance(data, dict) else None
    except Exception as exc:
        _ = exc
    return None


def _query_crossref(entry: Mapping[str, Any]) -> Optional[Dict[str, Any]]:
    doi = normalize_doi(str(entry.get("doi") or ""))
    url = (
        f"https://api.crossref.org/works/{urllib.parse.quote(doi)}"
        if doi
        else f"https://api.crossref.org/works?query.bibliographic={urllib.parse.quote(str(entry.get('title') or ''))}&rows=1"
    )
    raw = _http_get_json(url)
    if not raw or "message" not in raw:
        return None
    msg = raw["message"]
    item = msg["items"][0] if isinstance(msg.get("items"), list) and msg["items"] else (msg if isinstance(msg, dict) and msg.get("DOI") else None)
    if not isinstance(item, Mapping):
        return None
    titles = item.get("title") or []
    title = str(titles[0]) if isinstance(titles, list) and titles else str(titles or "")
    auths = [str(a.get("family") or a.get("name") or "") for a in (item.get("author") or []) if isinstance(a, Mapping)]
    yr_parts = (((item.get("issued") or {}).get("date-parts")) or [[0]])[0]
    retracted = bool(item.get("update-to")) and any("retract" in str(u.get("type", "")).lower() for u in (item.get("update-to") or []) if isinstance(u, Mapping))
    ctype = str(item.get("type") or "")
    etype = "conference" if "proceedings" in ctype else ("book" if "book" in ctype else "journal")
    vens = item.get("container-title") or []
    return {
        "source": "crossref",
        "doi": normalize_doi(str(item.get("DOI") or "")),
        "title": title,
        "authors": [a for a in auths if a],
        "year": int(yr_parts[0] or 0) if yr_parts else 0,
        "venue": str(vens[0]) if isinstance(vens, list) and vens else "",
        "retracted": retracted,
        "entry_type": etype,
        "abstract": str(item.get("abstract") or ""),
    }


def _query_openalex(entry: Mapping[str, Any]) -> Optional[Dict[str, Any]]:
    doi = normalize_doi(str(entry.get("doi") or ""))
    url = (
        f"https://api.openalex.org/works/https://doi.org/{urllib.parse.quote(doi)}"
        if doi
        else f"https://api.openalex.org/works?search={urllib.parse.quote(str(entry.get('title') or ''))}&per-page=1"
    )
    raw = _http_get_json(url)
    if not raw:
        return None
    w = raw["results"][0] if isinstance(raw.get("results"), list) and raw["results"] else (raw if raw.get("id") else None)
    if not isinstance(w, Mapping):
        return None
    auths = [str(((a.get("author") or {}).get("display_name") or "").split()[-1]) for a in (w.get("authorships") or []) if isinstance(a, Mapping) and (a.get("author") or {}).get("display_name")]
    inv = w.get("abstract_inverted_index")
    abs_txt = ""
    if isinstance(inv, Mapping):
        pos_map: Dict[int, str] = {}
        for word, idxs in inv.items():
            if isinstance(idxs, list):
                for p in idxs:
                    if isinstance(p, int) and p < 220:
                        pos_map[p] = str(word)
        abs_txt = " ".join(pos_map[k] for k in sorted(pos_map))
    wtype = str(w.get("type") or "")
    return {
        "source": "openalex",
        "doi": normalize_doi(str(w.get("doi") or "")),
        "title": str(w.get("title") or ""),
        "authors": auths,
        "year": int(w.get("publication_year") or 0),
        "venue": str((((w.get("primary_location") or {}).get("source") or {}).get("display_name")) or ""),
        "retracted": bool(w.get("is_retracted", False)),
        "entry_type": "conference" if "proceedings" in wtype else ("book" if "book" in wtype else "journal"),
        "abstract": abs_txt,
    }


def _query_s2_dblp_arxiv(entry: Mapping[str, Any]) -> Optional[Dict[str, Any]]:
    ax = str(entry.get("arxiv_id") or "").strip()
    if ax:
        try:
            req = urllib.request.Request(f"http://export.arxiv.org/api/query?id_list={urllib.parse.quote(ax)}", headers={"User-Agent": _UA})
            with urllib.request.urlopen(req, timeout=2.5) as resp:
                root = ET.fromstring(resp.read().decode("utf-8", errors="replace"))
            ns = {"a": "http://www.w3.org/2005/Atom"}
            ent = root.find("a:entry", ns)
            if ent is not None and (tit := ent.findtext("a:title", default="", namespaces=ns).strip()):
                pub = ent.findtext("a:published", default="", namespaces=ns)
                auths = [a.findtext("a:name", default="", namespaces=ns).split()[-1] for a in ent.findall("a:author", ns)]
                return {"source": "arxiv", "doi": "", "arxiv_id": ax, "title": tit, "authors": auths, "year": int(pub[:4]) if len(pub) >= 4 and pub[:4].isdigit() else 0, "venue": "arXiv", "retracted": "withdrawn" in tit.lower(), "entry_type": "report", "abstract": ent.findtext("a:summary", default="", namespaces=ns)}
        except Exception as exc:
            _ = exc
    title = str(entry.get("title") or "").strip()
    if not title:
        return None
    dblp = _http_get_json(f"https://dblp.org/search/publ/api?q={urllib.parse.quote(title)}&h=1&format=json")
    hits = (((dblp or {}).get("result") or {}).get("hits") or {}).get("hit")
    if isinstance(hits, list) and hits and isinstance(hits[0].get("info"), Mapping):
        inf = hits[0]["info"]
        raw_a = ((inf.get("authors") or {}).get("author")) or []
        alist = raw_a if isinstance(raw_a, list) else [raw_a]
        auths = [str(a.get("text") if isinstance(a, Mapping) else a).split()[-1] for a in alist if a]
        return {"source": "dblp", "doi": normalize_doi(str(inf.get("doi") or "")), "title": str(inf.get("title") or "").rstrip("."), "authors": auths, "year": int(inf.get("year") or 0), "venue": str(inf.get("venue") or ""), "retracted": False, "entry_type": "conference" if "conf" in str(inf.get("type", "")).lower() else "journal", "abstract": ""}
    return None


def match_custom_index(entry: Mapping[str, Any], index: Sequence[Mapping[str, Any]]) -> Optional[Dict[str, Any]]:
    edoi = normalize_doi(str(entry.get("doi") or ""))
    if edoi:
        for row in index:
            if normalize_doi(str(row.get("doi") or "")) == edoi:
                return {**dict(row), "matched_by": "doi", "source": "custom_index"}
    etoks = content_tokens(str(entry.get("title") or ""))
    if not etoks:
        return None
    best: Optional[Dict[str, Any]] = None
    best_ov = 0.0
    for row in index:
        rtoks = content_tokens(str(row.get("title") or ""))
        if not rtoks:
            continue
        ov = len(etoks & rtoks) / max(1, len(etoks | rtoks))
        if ov > best_ov:
            best_ov = ov
            best = {**dict(row), "matched_by": "title", "title_jaccard": ov, "source": "custom_index"}
    return best if best is not None and best_ov >= 0.70 else None


def resolve_entry_online(entry: Mapping[str, Any], db_path: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    cache_key = normalize_doi(str(entry.get("doi") or "")) or f"title:{str(entry.get('title') or '').strip().lower()[:120]}"
    if db_path is not None and db_path.is_file():
        migrate_database(db_path)
        with _open_db(db_path) as conn:
            row = conn.execute("SELECT payload_json FROM verified_citations WHERE cite_key = ?;", (cache_key,)).fetchone()
            if row:
                try:
                    return json.loads(row[0])
                except Exception as exc:
                    _ = exc
    with ThreadPoolExecutor(max_workers=3) as pool:
        futs = [pool.submit(fn, entry) for fn in (_query_openalex, _query_crossref, _query_s2_dblp_arxiv)]
        results = [r for f in futs if (r := f.result()) is not None]
    if not results:
        return None
    merged = dict(results[0])
    if any(bool(r.get("retracted")) for r in results):
        merged["retracted"] = True
    for r in results[1:]:
        if not merged.get("abstract") and r.get("abstract"):
            merged["abstract"] = r["abstract"]
    merged["matched_by"] = "doi" if normalize_doi(str(entry.get("doi") or "")) else "title"
    if db_path is not None:
        migrate_database(db_path)
        with _open_db(db_path) as conn:
            conn.execute(
                "INSERT OR REPLACE INTO verified_citations (cite_key, doi, status, retracted, payload_json, checked_at) VALUES (?, ?, ?, ?, ?, ?);",
                (cache_key, merged.get("doi", ""), "cached", int(bool(merged.get("retracted"))), json.dumps(merged, ensure_ascii=False), time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())),
            )
            conn.commit()
    return merged
