"""Multi-source capture-to-KB ingestion adapter (notes, voice, highlights, local files, URLs via wsc/crawl, video subtitles via yt-dlp)."""

from __future__ import annotations

import csv
import datetime as _dt
import hashlib
import html
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

from ..kernel._cap_handlers import module_manifest
from ..kernel.module_bus import resolve_home_dir

MODULE_MANIFEST = module_manifest(
    "capture_pipeline", "adapter", fallback="plain_markdown_ingest",
    uses_slots=["search_crawl", "media_pipeline"],
)

_FILLER_ZH_RE = re.compile(r"(?:^|(?<=[，。！？\s]))(?:嗯+|呃+|啊+|那个[，,]?\s*|就是说[，,]?\s*|然后的话[，,]?\s*)+")
_FILLER_EN_RE = re.compile(r"\b(?:um+|uh+|you know,|like,\s+)(?=\s)", re.I)
_HTML_TAG_RE = re.compile(r"<(?:script|style)[^>]*>[\s\S]*?</(?:script|style)>|<[^>]+>", re.I)
_SRT_TIME_RE = re.compile(r"^\d{2}:\d{2}:\d{2}[,.]\d{3}\s*-->\s*\d{2}:\d{2}:\d{2}[,.]\d{3}")
_URL_RE = re.compile(r"^https?://", re.I)
_VIDEO_URL_RE = re.compile(r"https?://(?:www\.)?(?:youtube\.com|youtu\.be|bilibili\.com|b23\.tv)/", re.I)


def _slug(title: str) -> str:
    s = re.sub(r"[^0-9A-Za-z\u4e00-\u9fff_-]+", "-", (title or "note").strip()).strip("-").lower()
    return s[:64] or "note"


def _load_extra_bin_dirs(extra_dirs: Sequence[str] = ()) -> List[str]:
    dirs = [str(d).strip() for d in extra_dirs if str(d).strip()]
    env_dirs = [p.strip() for p in os.environ.get("WRITEHUB_EXTRA_BIN_DIRS", "").split(os.pathsep) if p.strip()]
    dirs.extend(env_dirs)
    hint_file = resolve_home_dir() / "local" / "resources.json"
    if hint_file.is_file():
        try:
            data = json.loads(hint_file.read_text(encoding="utf-8-sig"))
            if isinstance(data, Mapping):
                dirs.extend(str(p).strip() for p in (data.get("extra_bin_dirs") or ()) if str(p).strip())
        except (OSError, ValueError) as exc:
            _ = exc
    return list(dict.fromkeys(dirs))


def _which_extra(bin_name: str, extra_dirs: Sequence[str] = ()) -> Optional[str]:
    if (hit := shutil.which(bin_name)):
        return hit
    exts = (".exe", ".cmd", ".bat", "") if os.name == "nt" else ("",)
    for d in _load_extra_bin_dirs(extra_dirs):
        p = Path(d)
        if not p.is_dir():
            continue
        for ext in exts:
            cand = p / f"{bin_name}{ext}"
            if cand.is_file():
                return str(cand)
    return None


def clean_voice_dictation(raw_text: str) -> Dict[str, Any]:
    """Clean spoken filler disfluencies while preserving original wording and speaker intent."""
    src = (raw_text or "").replace("\r\n", "\n").strip()
    cleaned = _FILLER_EN_RE.sub("", _FILLER_ZH_RE.sub("", src))
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    return {"cleaned_text": cleaned, "raw_chars": len(src), "cleaned_chars": len(cleaned), "removed_filler_chars": max(0, len(src) - len(cleaned))}


def parse_highlights_markdown(raw_text: str) -> List[Dict[str, str]]:
    """Parse Readwise / WeRead / Markdown highlight blocks into structured timestamped quotes."""
    items: List[Dict[str, str]] = []
    cur_section = ""
    for ln in (raw_text or "").replace("\r\n", "\n").splitlines():
        st = ln.strip()
        if not st:
            continue
        if st.startswith("#"):
            cur_section = st.lstrip("#").strip()
        elif st.startswith((">", "-", "*", "•")):
            body = st.lstrip("> -*•").strip()
            if len(body) >= 6:
                m_ts = re.search(r"(\d{1,2}:\d{2}(?::\d{2})?|\b\d{4}-\d{2}-\d{2}\b)", body)
                items.append({"section": cur_section, "quote": body, "anchor": m_ts.group(1) if m_ts else ""})
    return items


def _parse_srt_or_vtt(raw_text: str) -> str:
    lines: List[str] = []
    cur_ts = ""
    prev = ""
    for ln in (raw_text or "").replace("\r\n", "\n").splitlines():
        st = ln.strip()
        if not st or st.startswith(("WEBVTT", "Kind:", "Language:")) or st.isdigit():
            continue
        if _SRT_TIME_RE.match(st):
            cur_ts = st.split("-->")[0].strip().split(",")[0].split(".")[0]
            continue
        clean = html.unescape(re.sub(r"<[^>]+>", "", st)).strip()
        if clean and clean != prev:
            lines.append(f"[{cur_ts}] {clean}" if cur_ts else clean)
            prev = clean
            cur_ts = ""
    return "\n".join(lines)


def _extract_local_file(fp: Path, *, allow_live_tools: bool, extra_bin_dirs: Sequence[str]) -> Dict[str, Any]:
    ext = fp.suffix.lower()
    if ext in (".md", ".txt", ".rst", ".tex", ".py", ".yaml", ".yml"):
        return {"text": fp.read_text(encoding="utf-8", errors="replace"), "extractor": "stdlib_text"}
    if ext in (".srt", ".vtt"):
        return {"text": _parse_srt_or_vtt(fp.read_text(encoding="utf-8", errors="replace")), "extractor": "stdlib_subtitle"}
    if ext in (".html", ".htm"):
        raw = fp.read_text(encoding="utf-8", errors="replace")
        txt = re.sub(r"\n{3,}", "\n\n", html.unescape(_HTML_TAG_RE.sub("\n", raw))).strip()
        return {"text": txt, "extractor": "stdlib_html"}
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
    if allow_live_tools and (mk := _which_extra("markitdown", extra_bin_dirs)):
        proc = subprocess.run([mk, str(fp)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=45, check=False)
        if proc.returncode == 0 and proc.stdout.strip():
            return {"text": proc.stdout.strip(), "extractor": "markitdown_cli"}
    return {"text": "", "extractor": "unsupported_binary", "warning": f"No active extractor for {ext}; pass allow_live_tools=True with markitdown."}


def _extract_video_subtitles_live(url: str, *, extra_bin_dirs: Sequence[str]) -> Optional[Dict[str, Any]]:
    exe = _which_extra("yt-dlp", extra_bin_dirs)
    if not exe:
        return None
    with tempfile.TemporaryDirectory() as tmp:
        out_tpl = str(Path(tmp) / "vid.%(ext)s")
        cmd = [exe, "--skip-download", "--write-sub", "--write-auto-sub", "--sub-langs", "zh-Hans,zh,en", "--sub-format", "vtt/srt", "-o", out_tpl, url]
        try:
            subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=35, check=False)
        except Exception:
            return None
        subs = sorted(Path(tmp).glob("*.vtt")) + sorted(Path(tmp).glob("*.srt"))
        if subs:
            parsed = _parse_srt_or_vtt(subs[0].read_text(encoding="utf-8", errors="replace"))
            if parsed.strip():
                return {"text": parsed, "extractor": f"yt_dlp_subtitles({subs[0].suffix.lstrip('.')})"}
    return None


def _extract_url_live(url: str, *, extra_bin_dirs: Sequence[str]) -> Dict[str, Any]:
    if _VIDEO_URL_RE.match(url):
        if (vid := _extract_video_subtitles_live(url, extra_bin_dirs=extra_bin_dirs)) is not None:
            return vid
    for cli, args in (("wsc", ["read", url]), ("crawl", ["fetch", url, "--format", "markdown"])):
        if (exe := _which_extra(cli, extra_bin_dirs)):
            try:
                proc = subprocess.run([exe, *args], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30, check=False)
                if proc.returncode == 0 and proc.stdout.strip():
                    return {"text": proc.stdout.strip(), "extractor": f"{cli}_cli"}
            except Exception as exc:
                _ = exc
    return {"text": "", "extractor": "url_unavailable", "warning": "No local crawl/yt-dlp CLI succeeded; pass captured text or verify wsc/crawl."}


def capture_to_kb(
    source: str,
    kb_dir: Path,
    *,
    kind: str = "auto",
    title: str = "",
    tags: Sequence[str] = (),
    source_url: str = "",
    allow_live_tools: bool = False,
    extra_bin_dirs: Sequence[str] = (),
) -> Dict[str, Any]:
    """Capture text/dictation/highlights/file/URL/video-subtitles into Obsidian-compatible KB + EvidenceLedger."""
    root = Path(kb_dir).resolve()
    raw = str(source or "")
    norm_kind = (kind or "auto").strip().lower()
    extractor, warning, extracted = "inline_text", "", raw
    inferred_title, inferred_url = title.strip(), source_url.strip()

    if norm_kind == "auto":
        if _URL_RE.match(raw.strip()) and "\n" not in raw.strip():
            norm_kind = "url"
        elif raw.strip() and "\n" not in raw.strip() and len(raw.strip()) < 260 and Path(raw.strip()).is_file():
            norm_kind = "file"
        else:
            norm_kind = "note"

    if norm_kind == "file":
        fp = Path(raw.strip()).resolve()
        if not fp.is_file():
            raise ValueError(f"Capture source file not found: {raw}")
        res = _extract_local_file(fp, allow_live_tools=allow_live_tools, extra_bin_dirs=extra_bin_dirs)
        extracted, extractor, warning = res["text"], res["extractor"], res.get("warning", "")
        inferred_title = inferred_title or fp.stem
        inferred_url = inferred_url or fp.name
    elif norm_kind == "url":
        inferred_url = raw.strip()
        inferred_title = inferred_title or re.sub(r"^https?://", "", inferred_url).split("?")[0][:48]
        if allow_live_tools:
            res = _extract_url_live(inferred_url, extra_bin_dirs=extra_bin_dirs)
            extracted, extractor, warning = res["text"], res["extractor"], res.get("warning", "")
        else:
            extracted, extractor, warning = f"Captured reference URL: {inferred_url}", "offline_url_stub", "Live URL fetch disabled (pass allow_live_tools=True)."
    elif norm_kind == "voice":
        vc = clean_voice_dictation(raw)
        extracted, extractor = vc["cleaned_text"], "voice_dictation_cleaner"
    elif norm_kind == "highlights":
        hls = parse_highlights_markdown(raw)
        lines = [f"- [{h['anchor']}] {h['quote']}" if h["anchor"] else f"- {h['quote']}" for h in hls]
        extracted, extractor = ("\n".join(lines) if lines else raw), f"highlights_parser({len(hls)})"

    now_iso = _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    final_title = inferred_title or f"Capture {now_iso[:10]}"
    slug = _slug(final_title)
    out_dir = root / "captures"
    out_dir.mkdir(parents=True, exist_ok=True)
    note_path = out_dir / f"{slug}.md"
    sha = hashlib.sha256(extracted.encode("utf-8")).hexdigest()[:16]
    tag_list = list(dict.fromkeys([norm_kind, *[str(t).strip() for t in tags if str(t).strip()]]))
    fm = [
        "---",
        f'title: "{final_title.replace(chr(34), chr(39))}"',
        f"captured_at: {now_iso}",
        f"source_kind: {norm_kind}",
        f"extractor: {extractor}",
        f'source: "{inferred_url.replace(chr(34), chr(39))}"',
        f"sha256: {sha}",
        f"tags: [{', '.join(tag_list)}]",
        "---",
        "",
        f"# {final_title}",
        "",
        extracted.strip(),
        "",
    ]
    note_path.write_text("\n".join(fm), encoding="utf-8", newline="\n")
    rel = note_path.relative_to(root).as_posix()
    idx_path = root / "index.md"
    idx_line = f"- [[{slug}]] ({norm_kind}, `{rel}`) - {final_title}"
    existing = idx_path.read_text(encoding="utf-8") if idx_path.is_file() else "# Local Knowledge Base Index\n\n"
    if f"[[{slug}]]" not in existing:
        idx_path.write_text(existing.rstrip() + "\n" + idx_line + "\n", encoding="utf-8", newline="\n")
    return {
        "ok": True,
        "kind": norm_kind,
        "extractor": extractor,
        "rel_path": rel,
        "note_path": str(note_path),
        "sha256": sha,
        "chars": len(extracted),
        "warning": warning,
        "evidence_snippet": f"<!-- source: {rel} | sha256: {sha} | captured_at: {now_iso} -->\n{extracted[:4000]}",
    }


__all__ = ["MODULE_MANIFEST", "capture_to_kb", "clean_voice_dictation", "parse_highlights_markdown"]
