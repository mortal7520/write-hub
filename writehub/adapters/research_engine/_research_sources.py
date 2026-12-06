"""Normalize research material without turning discovery metadata into content."""
from __future__ import annotations

import hashlib
import re
from typing import Any, Mapping, Sequence
from urllib.parse import urlsplit, urlunsplit


_CONTEXT_PAGE = re.compile(
    r"read(?:ing|er(?:['’]?s|s['’])?)\W+guide|book\W+reviews?|study\W+guide|"
    r"national\W+book\W+(?:foundation|awards?)|best\W?sellers?|shortlist|award\W+winners?|"
    r"discussion questions|book summary|chapter.{0,15}(?:summary|analysis)|"
    r"读书指南|阅读指南|书评|导读|排行榜|获奖名单|入围名单", re.I)
_PASSAGE_LABEL = re.compile(r"\b(?:excerpt|chapter\s+(?:one|two|three|\d+))\b|第[零一二两三四五六七八九十百千\d]+章|选读|节选|试读", re.I)
_CHAPTER_LINE = re.compile(
    r"(?im)^[ \t#*_]{0,8}(?:chapter\s+(?:one|two|three|four|five|[ivxlcdm]+|\d+)|"
    r"第[零一二两三四五六七八九十百千\d]+章|(?:an? |authorized |exclusive )?excerpt|(?:正文)?(?:节选|试读))"
    r"(?:[ \t:：—–-][^\n]{0,65})?[ \t*_]*\r?$")


def _fiction_role(row: Mapping) -> str:
    title = str(row.get("title") or "")
    url = str(row.get("url") or row.get("link") or "")
    return "discovery_context" if _CONTEXT_PAGE.search(title + " " + url) or "nationalbook.org/books/" in url.lower() else "passage_candidate"


def _identify_passage(row: dict) -> None:
    if row["source_role"] != "passage_candidate":
        return
    row["reading_status"] = "original_passage_unconfirmed"
    if row["reading_scope"] not in ("full_text", "excerpt"):
        return
    text = row["text"]
    heading = _CHAPTER_LINE.search(text)
    if not heading or _CONTEXT_PAGE.search(text[:heading.start()]):
        return
    paragraphs = []
    for block in re.split(r"\n\s*\n", text[heading.end():].strip()):
        if not block or block.startswith(("#", "[", "![")) or "](" in block:
            break
        paragraphs.append(block)
    passage = "\n\n".join(paragraphs).strip()
    if len(passage) >= 50 and re.search(r"[.!?。！？]", passage):
        receipt = row["reading_receipt"]
        receipt["retrieved_excerpt_sha256"] = receipt["quote_sha256"]
        receipt["quote_sha256"] = hashlib.sha256(passage.encode()).hexdigest()
        row.update(source_role="exemplar", text=passage, reading_scope="excerpt", reading_status="labelled_original_passage")


def _passage_priority(row):
    return 0 if row["source_role"] == "passage_candidate" and _PASSAGE_LABEL.search(row["title"]) else 1


def _year(value: Any) -> int | None:
    match = re.search(r"(?<!\d)([12]\d{3})(?!\d)", str(value or ""))
    return int(match[1]) if match else None


def _count(value: Any) -> int | None:
    return int(str(value)) if re.fullmatch(r"\d{1,18}", str(value)) else None


def _authors(row: Mapping) -> list[str]:
    authors = row.get("authors") or row.get("author") or []
    if isinstance(authors, str):
        authors = [authors]
    names = []
    for author in authors if isinstance(authors, (list, tuple)) else ():
        if isinstance(author, Mapping):
            author = author.get("name") or " ".join(str(author.get(k) or "") for k in ("given", "family"))
        if author and str(author).strip():
            names.append(str(author).strip())
    return names


def _parse_ar_json(data: Any, plat: str) -> list[dict]:
    if isinstance(data, Mapping):
        data = data.get("data") or data.get("results") or data.get("items")
        if isinstance(data, Mapping):
            data = data.get("results") or data.get("items")
    rows = []
    for row in data if isinstance(data, list) else ():
        if isinstance(row, Mapping):
            rows.append({**row, "snippet": row.get("snippet") or row.get("content") or row.get("abstract") or "",
                         "source_type": "academic_paper" if plat == "papers" or row.get("platform") == "papers" else "agent_reach",
                         "authors": _authors(row), "year": _year(row.get("year") or row.get("published")),
                         "venue": row.get("venue") or row.get("publisher") or row.get("platform") or "Web"})
    return rows


def _url_key(value: str) -> str:
    try:
        url = urlsplit(value)
        return urlunsplit((url.scheme.lower(), url.netloc.lower(), url.path, url.query, url.fragment))
    except ValueError:
        return value


def _source(row: Mapping) -> dict:
    title = str(row.get("title") or row.get("name") or "").strip()
    text = str(row.get("text") or "").strip()
    abstract = str(row.get("abstract") or "").strip()
    snippet = str(row.get("snippet") or row.get("description") or abstract or text[:320]).strip()
    if row.get("source_type") != "inline_text":
        text = "" if text == title else text
        abstract = "" if abstract == title else abstract
        snippet = "" if snippet == title else snippet
    declared = row.get("reading_scope")
    if text:
        scope = declared if declared in ("full_text", "excerpt", "abstract", "snippet", "metadata") else "excerpt"
    else:
        scope = "abstract" if abstract else "snippet" if snippet else "metadata"
    result = {
        "title": title,
        "url": str(row.get("url") or row.get("link") or "").strip(),
        "text": text, "abstract": abstract, "snippet": snippet, "reading_scope": scope,
        "source_type": row.get("source_type") or row.get("kind") or "external",
        "year": _year(row.get("year") or row.get("published") or row.get("published_at")),
        "authors": _authors(row), "venue": row.get("venue") or row.get("source") or "",
        "citations_count": _count(row.get("citations_count")),
        "source_role": row.get("source_role") or "evidence",
    }
    for key in ("selection_evidence", "craft_notes"):
        result[key] = [dict(v) for v in (row.get(key) or []) if isinstance(v, Mapping)]
    for key in ("published", "published_at", "updated_at", "observed_at"):
        if row.get(key):
            result[key] = row[key]
    if isinstance(row.get("query_angles"), (list, tuple)):
        result["query_angles"] = list(row["query_angles"])
    if isinstance(row.get("platform_metrics"), Mapping):
        result["platform_metrics"] = dict(row["platform_metrics"])
    if (stars := _count(row.get("stars"))) is not None:
        result["platform_metrics"] = {**result.get("platform_metrics", {}), "github_stars": stars}
    return result


def _merge(existing: dict, incoming: dict) -> None:
    scopes = ("metadata", "snippet", "abstract", "excerpt", "full_text")
    def quality(row):
        return scopes.index(row["reading_scope"]), len(row["text"] or row["abstract"] or row["snippet"])
    if quality(incoming) > quality(existing):
        for key in ("text", "reading_scope", "abstract", "snippet"):
            existing[key] = incoming[key]
    for key in ("selection_evidence", "craft_notes", "query_angles"):
        for item in incoming.get(key, ()):
            if item not in existing.setdefault(key, []):
                existing[key].append(item)
    if incoming["source_role"] == "anti_exemplar" or (incoming["source_role"] == "exemplar" and existing["source_role"] != "anti_exemplar"):
        existing["source_role"] = incoming["source_role"]
    for key, value in incoming.items():
        if existing.get(key) in (None, "", []) and value not in (None, "", []):
            existing[key] = value


def _norm_sources(raw: Sequence[Any]) -> list[dict]:
    records = {}
    for item in raw:
        if isinstance(item, str):
            item = {"text": item, "title": item.strip().split("\n", 1)[0][:96], "source_type": "inline_text", "venue": "Inline"}
        if not isinstance(item, Mapping):
            continue
        row = _source(item)
        if not any(row[k] for k in ("title", "url", "text", "snippet")):
            continue
        key = ("url", _url_key(row["url"])) if row["url"] else ("local", row["title"], row["text"] or row["snippet"])
        # When a work is also supplied as evidence, keep its factual passage
        # separate from any excerpt read only to study how the author writes.
        role = row["source_role"]
        key += (role if role in ("discovery_context", "passage_candidate") else role in ("evidence", "evidence_only"),)
        if key in records:
            _merge(records[key], row)
        else:
            records[key] = row
    for i, row in enumerate(records.values(), 1):
        row["title"] = row["title"] or f"Source {i}"
        row["authors"] = row["authors"] or ["Anon"]
        row["venue"] = row["venue"] or "Web"
        name = re.sub(r"[^a-z0-9]", "", row["authors"][0].split()[-1].lower())[:12] or "src"
        row.update(source_id=f"S{i}", cite_key=f"{name}{row['year'] or 'nd'}s{i}")
    return list(records.values())
