"""Multi-source capture adapter calling real MarkItDown, Defuddle, wsc/crawl & yt-dlp into Obsidian-compatible KB."""

from __future__ import annotations

import csv
import html
import io
import ipaddress
import json
import re
import tempfile
import urllib.parse
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from ..core.manifest import get_slot_provider, is_module_enabled
from ..core.store import WriteHubStore
from .kb import ingest_note
from .registry import find_binary, run_subprocess

_FILLER_ZH_RE = re.compile(r"(?:^|(?<=[，。！？\s]))(?:(?:嗯+|呃+|啊+|那个|就是说|然后的话)[，,]?\s*)+")
_FILLER_EN_RE = re.compile(r"\b(?:um+|uh+|you know,|like,\s+)(?=\s)", re.I)
_HTML_STRIP_RE = re.compile(r"<(?:script|style)[^>]*>[\s\S]*?</(?:script|style)>|<[^>]+>", re.I)
_SRT_TIME_RE = re.compile(r"^\d{2}:\d{2}:\d{2}[,.]\d{3}\s*-->\s*\d{2}:\d{2}:\d{2}[,.]\d{3}")
_URL_RE = re.compile(r"^https?://", re.I)
_VIDEO_URL_RE = re.compile(r"https?://(?:www\.)?(?:youtube\.com|youtu\.be|bilibili\.com|b23\.tv)/", re.I)


def clean_voice_dictation(raw_text: str) -> Dict[str, Any]:
    """Strip spoken disfluencies while keeping original speaker wording intact."""
    src = (raw_text or "").replace("\r\n", "\n").strip()
    cleaned = _FILLER_EN_RE.sub("", _FILLER_ZH_RE.sub("", src))
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).lstrip("，,、 ").strip()
    return {"cleaned_text": cleaned, "raw_chars": len(src), "cleaned_chars": len(cleaned), "removed_chars": max(0, len(src) - len(cleaned))}


def parse_highlights(raw_text: str) -> List[Dict[str, str]]:
    """Parse Readwise / WeRead / Markdown highlights into structured timestamped quotes."""
    items: List[Dict[str, str]] = []
    sec = ""
    for ln in (raw_text or "").replace("\r\n", "\n").splitlines():
        st = ln.strip()
        if not st:
            continue
        if st.startswith("#"):
            sec = st.lstrip("#").strip()
        elif st.startswith((">", "-", "*", "•")):
            body = st.lstrip("> -*•").strip()
            if len(body) >= 6:
                m_ts = re.search(r"(\d{1,2}:\d{2}(?::\d{2})?|\b\d{4}-\d{2}-\d{2}\b)", body)
                items.append({"section": sec, "quote": body, "anchor": m_ts.group(1) if m_ts else ""})
    return items


def _parse_subtitles(raw_text: str) -> str:
    out: List[str] = []
    cur_ts, prev = "", ""
    for ln in (raw_text or "").replace("\r\n", "\n").splitlines():
        st = ln.strip()
        if not st or st.startswith(("WEBVTT", "Kind:", "Language:")) or st.isdigit():
            continue
        if _SRT_TIME_RE.match(st):
            cur_ts = st.split("-->")[0].strip().split(",")[0].split(".")[0]
            continue
        clean = html.unescape(re.sub(r"<[^>]+>", "", st)).strip()
        if clean and clean != prev:
            out.append(f"[{cur_ts}] {clean}" if cur_ts else clean)
            prev, cur_ts = clean, ""
    return "\n".join(out)


def _extract_file(fp: Path, *, allow_live_tools: bool) -> Dict[str, Any]:
    ext = fp.suffix.lower()
    use_oss = allow_live_tools and get_slot_provider("capture_extractor") != "stdlib-only"
    if ext in (".md", ".txt", ".rst", ".tex", ".py", ".yaml", ".yml"):
        return {"text": fp.read_text(encoding="utf-8", errors="replace"), "extractor": "stdlib_text"}
    if ext in (".srt", ".vtt"):
        return {"text": _parse_subtitles(fp.read_text(encoding="utf-8", errors="replace")), "extractor": "stdlib_subtitle"}
    if ext == ".json":
        return {"text": json.dumps(json.loads(fp.read_text(encoding="utf-8", errors="replace")), ensure_ascii=False, indent=2), "extractor": "stdlib_json"}
    if ext == ".csv":
        rows = list(csv.reader(io.StringIO(fp.read_text(encoding="utf-8", errors="replace"))))
        if not rows:
            return {"text": "", "extractor": "stdlib_csv"}
        hdr = rows[0]
        md = ["| " + " | ".join(hdr) + " |", "| " + " | ".join("---" for _ in hdr) + " |"]
        md.extend("| " + " | ".join(r[: len(hdr)]) + " |" for r in rows[1:120])
        return {"text": "\n".join(md), "extractor": "stdlib_csv"}
    if ext in (".html", ".htm"):
        if use_oss:
            for cli in ("defuddle", "markitdown"):
                if (exe := find_binary(cli)):
                    cmd = [exe, "parse", str(fp), "--md"] if cli == "defuddle" else [exe, str(fp)]
                    res = run_subprocess(cmd, timeout_sec=30.0)
                    if res["status"] == "ok" and res["stdout"].strip():
                        return {"text": res["stdout"].strip(), "extractor": f"{cli}_cli"}
        raw = fp.read_text(encoding="utf-8", errors="replace")
        return {"text": re.sub(r"\n{3,}", "\n\n", html.unescape(_HTML_STRIP_RE.sub("\n", raw))).strip(), "extractor": "stdlib_html_fallback"}
    if use_oss and ext in (".docx", ".epub", ".pdf", ".odt", ".rtf", ".tex", ".typ", ".org", ".pptx"):
        if (wv := find_binary("weavon")):
            res = run_subprocess([wv, str(fp), "-t", "markdown"], timeout_sec=40.0)
            if res["status"] == "ok" and res["stdout"].strip():
                return {"text": res["stdout"].strip(), "extractor": "weavon_cli"}
    if use_oss and (mk := find_binary("markitdown")):
        res = run_subprocess([mk, str(fp)], timeout_sec=45.0)
        if res["status"] == "ok" and res["stdout"].strip():
            return {"text": res["stdout"].strip(), "extractor": "markitdown_cli"}
    return {"text": "", "extractor": "unavailable", "warning": f"No active extractor for {ext}; install weavon/markitdown and pass allow_live_tools=True."}


def _extract_url(url: str) -> Dict[str, Any]:
    u = (url or "").strip()
    if not _URL_RE.match(u) or any(ch.isspace() for ch in u):
        raise ValueError("URL must start with http:// or https:// without whitespace.")
    host = (urllib.parse.urlparse(u).hostname or "").lower()
    if host in ("localhost", "") or host.endswith(".local"):
        raise ValueError("Loopback/local URLs are rejected by SSRF guard.")
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            raise ValueError("Private/loopback IP URLs are rejected by SSRF guard.")
    except ValueError as exc:
        if "SSRF" in str(exc):
            raise
    if _VIDEO_URL_RE.match(u) and (yt := find_binary("yt-dlp")):
        with tempfile.TemporaryDirectory() as tmp:
            res = run_subprocess(
                [yt, "--skip-download", "--write-sub", "--write-auto-sub", "--sub-langs", "zh-Hans,zh,en", "--sub-format", "vtt/srt", "-o", str(Path(tmp) / "vid.%(ext)s"), "--", u],
                timeout_sec=35.0,
            )
            subs = sorted(Path(tmp).glob("*.vtt")) + sorted(Path(tmp).glob("*.srt"))
            if res["status"] == "ok" and subs:
                parsed = _parse_subtitles(subs[0].read_text(encoding="utf-8", errors="replace"))
                if parsed.strip():
                    return {"text": parsed, "extractor": "yt_dlp_subtitles"}
    for cli, args in (("wsc", ["read", u]), ("crawl", ["fetch", u, "--format", "markdown"])):
        if (exe := find_binary(cli)):
            res = run_subprocess([exe, *args], timeout_sec=30.0)
            if res["status"] == "ok" and res["stdout"].strip():
                return {"text": res["stdout"].strip(), "extractor": f"{cli}_cli"}
    return {"text": "", "extractor": "unavailable", "warning": "No local wsc/crawl/yt-dlp extractor succeeded."}


def capture_to_kb(
    source: str,
    kb_dir: Path,
    *,
    kind: str = "auto",
    title: str = "",
    tags: Sequence[str] = (),
    source_url: str = "",
    allow_live_tools: bool = False,
    store: Optional[WriteHubStore] = None,
) -> Dict[str, Any]:
    """Capture note, dictation, highlights, file, URL, or video subtitles into local KB + FTS5 index."""
    if not is_module_enabled("engines.capture_oss"):
        return {"ok": False, "status": "module_detached", "module": "engines.capture_oss", "error": "engines.capture_oss is detached"}
    raw = str(source or "")
    nk = (kind or "auto").strip().lower()
    extractor, warning, extracted = "inline_text", "", raw
    ititle, iurl = title.strip(), source_url.strip()

    if nk == "auto":
        if _URL_RE.match(raw.strip()) and "\n" not in raw.strip():
            nk = "url"
        elif raw.strip() and "\n" not in raw.strip() and len(raw.strip()) < 260 and Path(raw.strip()).is_file():
            nk = "file"
        else:
            nk = "note"

    if nk == "file":
        fp = Path(raw.strip()).resolve()
        if not fp.is_file():
            raise FileNotFoundError(f"Capture source file not found: {raw}")
        res = _extract_file(fp, allow_live_tools=allow_live_tools)
        extracted, extractor, warning = res["text"], res["extractor"], res.get("warning", "")
        ititle = ititle or fp.stem
        iurl = iurl or fp.name
    elif nk == "url":
        iurl = raw.strip()
        ititle = ititle or re.sub(r"^https?://", "", iurl).split("?")[0][:48]
        if allow_live_tools:
            res = _extract_url(iurl)
            extracted, extractor, warning = res["text"], res["extractor"], res.get("warning", "")
        else:
            extracted, extractor, warning = f"Reference URL: {iurl}", "offline_url_stub", "Live fetch disabled (pass allow_live_tools=True)."
    elif nk == "voice":
        vc = clean_voice_dictation(raw)
        extracted, extractor = vc["cleaned_text"], "voice_cleaner"
    elif nk == "highlights":
        hls = parse_highlights(raw)
        extracted = "\n".join(f"- [{h['anchor']}] {h['quote']}" if h["anchor"] else f"- {h['quote']}" for h in hls) or raw
        extractor = f"highlights_parser({len(hls)})"

    ing = ingest_note(
        kb_dir,
        title=ititle or "Captured Note",
        content=extracted,
        source_url=iurl,
        tags=[nk, *tags],
        subdir="captures",
        extractor=extractor,
        store=store,
    )
    return {
        "ok": True,
        "kind": nk,
        "extractor": extractor,
        "rel_path": ing["rel_path"],
        "note_path": ing["path"],
        "sha256": ing["sha256"],
        "chars": len(extracted),
        "warning": warning,
    }


__all__ = ["capture_to_kb", "clean_voice_dictation", "parse_highlights"]
