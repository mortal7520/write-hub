"""Pro native export compilers: Feishu TSV, Windows CF_HTML, llms.txt bundle & unified segments."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..kernel._cap_handlers import module_manifest
from ..kernel.fast_core import strip_frontmatter

MODULE_MANIFEST = module_manifest("pro_exports", "renderer", fallback="skip_target")
_HANZI_RE = re.compile(r"[\u4e00-\u9fff]")
_LATIN_RE = re.compile(r"[A-Za-z0-9_'-]+")
_STORYBOARD_RE = re.compile(r"\[画面提示[：:]\s*([^|\]]+)\|(?:([^|\]]+)\|)?\s*口播原词[：:]\s*([^\]]+)\]")


def export_feishu_tsv(markdown_text: str) -> Dict[str, Any]:
    """Extract Markdown tables or structured bullet items into UTF-8 TSV for Feishu Bitable / Excel."""
    clean = strip_frontmatter(markdown_text or "").replace("\r\n", "\n")
    rows: List[List[str]] = []
    for ln in clean.splitlines():
        s = ln.strip()
        if s.startswith("|") and s.endswith("|"):
            cells = [c.strip() for c in s.strip("|").split("|")]
            if all(re.fullmatch(r":?-{2,}:?", c or "-") for c in cells):
                continue
            rows.append(cells)
    mode = "markdown_table"
    if not rows:
        mode = "structured_bullets"
        rows.append(["Section", "Item", "Priority", "Details"])
        sec = "General"
        for ln in clean.splitlines():
            s = ln.strip()
            if (hm := re.match(r"^#{1,3}\s+(.+)$", s)):
                sec = hm.group(1).strip()
            elif (bm := re.match(r"^(?:[-*]|\d+[.)、])\s+(.+)$", s)):
                body = bm.group(1).strip()
                pm = re.search(r"\b(P[0-3])\b", body, re.I)
                prio = pm.group(1).upper() if pm else "P1"
                parts = re.split(r"[：:]", body, maxsplit=1)
                item = re.sub(r"\*\*", "", parts[0]).strip()
                detail = re.sub(r"\*\*", "", parts[1]).strip() if len(parts) > 1 else ""
                rows.append([sec, item, prio, detail])
    tsv_lines = ["\t".join(c.replace("\t", " ").replace("\n", " ") for c in r) for r in rows]
    tsv = "\n".join(tsv_lines) + ("\n" if tsv_lines else "")
    return {"ok": True, "mode": mode, "row_count": max(0, len(rows) - 1), "tsv": tsv}


def build_cf_html_payload(html_fragment: str, *, source_url: str = "https://writehub.local/") -> bytes:
    """Build exact Windows CF_HTML Version 0.9 payload with UTF-8 byte offsets for WeChat paste."""
    frag = (html_fragment or "").strip()
    prefix = "<html>\r\n<body>\r\n<!--StartFragment-->"
    suffix = "<!--EndFragment-->\r\n</body>\r\n</html>"
    body = f"{prefix}{frag}{suffix}".encode("utf-8")
    tmpl = (
        "Version:0.9\r\n"
        "StartHTML:{sh:010d}\r\n"
        "EndHTML:{eh:010d}\r\n"
        "StartFragment:{sf:010d}\r\n"
        "EndFragment:{ef:010d}\r\n"
        "SourceURL:{url}\r\n"
    )
    dummy = tmpl.format(sh=0, eh=0, sf=0, ef=0, url=source_url).encode("utf-8")
    sh = len(dummy)
    eh = sh + len(body)
    sf = sh + len(prefix.encode("utf-8"))
    ef = sf + len(frag.encode("utf-8"))
    header = tmpl.format(sh=sh, eh=eh, sf=sf, ef=ef, url=source_url).encode("utf-8")
    return header + body


def copy_html_to_windows_clipboard(html_fragment: str, *, source_url: str = "https://writehub.local/") -> Dict[str, Any]:
    """Copy CF_HTML fragment onto the Windows clipboard for 1-paste transfer into WeChat MP."""
    payload = build_cf_html_payload(html_fragment, source_url=source_url)
    if os.name != "nt":
        return {"ok": False, "platform": os.name, "reason": "windows_only", "byte_length": len(payload)}
    import ctypes
    u32, k32 = ctypes.windll.user32, ctypes.windll.kernel32
    cf_html = u32.RegisterClipboardFormatW("HTML Format")
    data = payload + b"\x00"
    hmem = k32.GlobalAlloc(0x0042, len(data))
    ptr = k32.GlobalLock(hmem)
    ctypes.memmove(ptr, data, len(data))
    k32.GlobalUnlock(hmem)
    if not u32.OpenClipboard(0):
        k32.GlobalFree(hmem)
        return {"ok": False, "platform": "nt", "reason": "clipboard_busy", "byte_length": len(payload)}
    try:
        u32.EmptyClipboard()
        u32.SetClipboardData(cf_html, hmem)
    finally:
        u32.CloseClipboard()
    return {"ok": True, "platform": "nt", "byte_length": len(payload)}


def compile_llms_bundle(
    source: Any,
    *,
    project_name: str = "Project",
    base_url: str = "",
) -> Dict[str, Any]:
    """Compile Mintlify-style dual human+agent bundle: llms.txt, llms-full.txt, skill.md & pages."""
    pages: List[Tuple[str, str, str]] = []
    if isinstance(source, Path) and source.is_dir():
        for fp in sorted(source.rglob("*.md")):
            if any(p.startswith(".") or p in ("node_modules", "__pycache__") for p in fp.parts):
                continue
            txt = fp.read_text(encoding="utf-8", errors="replace").strip()
            rel = fp.relative_to(source).as_posix()
            title = next((ln.lstrip("# ").strip() for ln in txt.splitlines() if ln.strip().startswith("#")), fp.stem)
            pages.append((rel, title, txt))
    else:
        txt = strip_frontmatter(str(source or "")).strip()
        title = next((ln.lstrip("# ").strip() for ln in txt.splitlines() if ln.strip().startswith("#")), project_name)
        pages.append(("index.md", title, txt))

    base = base_url.rstrip("/")
    idx_lines = [f"# {project_name}", "", f"> Machine-readable documentation index ({len(pages)} pages).", "", "## Pages"]
    full_parts: List[str] = [f"# {project_name} (Full Documentation)", ""]
    for rel, title, txt in pages:
        href = f"{base}/{rel}" if base else rel
        first_para = next((ln.strip() for ln in txt.splitlines() if ln.strip() and not ln.strip().startswith("#")), "")[:120]
        idx_lines.append(f"- [{title}]({href}): {first_para}")
        full_parts.append(f"---\nSource: {rel}\n---\n\n{txt}\n")
    skill_md = (
        f"---\nname: {re.sub(r'[^a-z0-9-]+', '-', project_name.lower()).strip('-') or 'project'}\n"
        f"description: Reference and authoring skill compiled for {project_name}.\n---\n\n"
        f"# {project_name}\n\nUse `llms.txt` to route to specific Markdown pages or `llms-full.txt` for full context.\n"
    )
    return {
        "ok": True,
        "pages_count": len(pages),
        "llms_txt": "\n".join(idx_lines) + "\n",
        "llms_full_txt": "\n".join(full_parts),
        "skill_md": skill_md,
        "pages": [{"path": r, "title": t, "chars": len(c)} for r, t, c in pages],
    }


def _fmt_srt_time(sec: float) -> str:
    ms = max(0, int(round(sec * 1000)))
    hh, rem = divmod(ms, 3600000)
    mm, rem = divmod(rem, 60000)
    ss, rem = divmod(rem, 1000)
    return f"{hh:02d}:{mm:02d}:{ss:02d},{rem:03d}"


def _fmt_ass_time(sec: float) -> str:
    cs = max(0, int(round(sec * 100)))
    hh, rem = divmod(cs, 360000)
    mm, rem = divmod(rem, 6000)
    ss, rem = divmod(rem, 100)
    return f"{hh}:{mm:02d}:{ss:02d}.{rem:02d}"


def build_unified_segment_manifest(
    markdown_text: str,
    *,
    wpm_zh: int = 220,
    wpm_en: int = 150,
) -> Dict[str, Any]:
    """Compile one canonical segment index binding prose, visual slot, voiceover, SRT & ASS."""
    clean = strip_frontmatter(markdown_text or "").replace("\r\n", "\n").strip()
    segments: List[Dict[str, Any]] = []
    cur_h, cur_t = "Opening", 0.0
    sb_hits = list(_STORYBOARD_RE.finditer(clean))
    raw_items: List[Tuple[str, str, str]] = []
    if sb_hits:
        for idx, m in enumerate(sb_hits, start=1):
            raw_items.append((f"Shot {idx:02d}", m.group(1).strip(), m.group(3).strip()))
    else:
        for blk in re.split(r"\n\s*\n+", clean):
            s = blk.strip()
            if not s:
                continue
            if (hm := re.match(r"^#{1,3}\s+(.+)$", s)):
                cur_h = hm.group(1).strip()
                continue
            if s.startswith("```"):
                continue
            plain = re.sub(r"[*_`#>]+", "", s).strip()
            if plain:
                raw_items.append((cur_h, f"Visual card for {cur_h}: {plain[:48]}", plain))

    srt_lines: List[str] = []
    ass_lines: List[str] = [
        "[Script Info]", "ScriptType: v4.00+", "PlayResX: 1080", "PlayResY: 1920", "",
        "[V4+ Styles]", "Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BorderStyle, Outline, Alignment, MarginV",
        "Style: Default,Noto Sans CJK SC,54,&H00FFFFFF,&H00181715,1,3,2,120", "",
        "[Events]", "Format: Layer, Start, End, Style, Text",
    ]
    for idx, (sec_h, vis, spoken) in enumerate(raw_items, start=1):
        zh_n, en_n = len(_HANZI_RE.findall(spoken)), len(_LATIN_RE.findall(spoken))
        dur = max(1.8, round((zh_n / max(60, wpm_zh) + en_n / max(60, wpm_en)) * 60.0, 2))
        t0, t1 = round(cur_t, 2), round(cur_t + dur, 2)
        cur_t = t1
        segments.append({
            "segment_id": f"SEG-{idx:03d}",
            "section": sec_h,
            "visual_prompt": vis,
            "spoken_text": spoken,
            "start_sec": t0,
            "end_sec": t1,
            "duration_sec": dur,
        })
        srt_lines.append(f"{idx}\n{_fmt_srt_time(t0)} --> {_fmt_srt_time(t1)}\n{spoken}\n")
        ass_lines.append(f"Dialogue: 0,{_fmt_ass_time(t0)},{_fmt_ass_time(t1)},Default,{spoken.replace(chr(10), ' ')}")
    return {
        "ok": True,
        "segments_count": len(segments),
        "total_duration_sec": round(cur_t, 2),
        "segments": segments,
        "srt": "\n".join(srt_lines),
        "ass": "\n".join(ass_lines) + "\n",
    }


__all__ = [
    "MODULE_MANIFEST",
    "build_cf_html_payload",
    "build_unified_segment_manifest",
    "compile_llms_bundle",
    "copy_html_to_windows_clipboard",
    "export_feishu_tsv",
]
