"""Zero-dep Fountain <-> Final Draft (.fdx) XML compiler, colored revision pages & Hollywood Script Coverage."""

from __future__ import annotations

import difflib
import html
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..kernel._cap_handlers import module_manifest

MODULE_MANIFEST = module_manifest("script_fdx", "renderer", fallback="skip_target")

_SCENE_HEAD_RE = re.compile(r"^(?:INT\.|EXT\.|INT\./EXT\.|EXT\./INT\.|I/E\.|内景|外景|日|夜|\.)\s*.+", re.I)
_TRANSITION_RE = re.compile(r"^(?:FADE IN:|FADE OUT\.|CUT TO:|SMASH CUT TO:|DISSOLVE TO:|切至[：:]|淡出[：:]?|>.*)$")
_CHAR_CUE_RE = re.compile(r"^(?:[A-Z][A-Z0-9 _'.-]{1,36}(?:\s*\([^)]+\))?|@.+)$")
_REV_COLORS = ("White", "Blue", "Pink", "Yellow", "Green", "Goldenrod", "Buff", "Salmon")


def parse_fountain(text: str) -> List[Dict[str, str]]:
    """Parse Fountain screenplay plain text into typed Final Draft elements."""
    lines = (text or "").replace("\r\n", "\n").splitlines()
    elems: List[Dict[str, str]] = []
    in_dialogue = False
    for raw in lines:
        st = raw.strip()
        if not st:
            in_dialogue = False
            continue
        if _SCENE_HEAD_RE.match(st):
            in_dialogue = False
            elems.append({"type": "Scene Heading", "text": st.lstrip(".").strip()})
        elif _TRANSITION_RE.match(st):
            in_dialogue = False
            elems.append({"type": "Transition", "text": st.lstrip(">").strip()})
        elif not in_dialogue and _CHAR_CUE_RE.match(st) and not st.endswith((".", "!", "?")):
            in_dialogue = True
            elems.append({"type": "Character", "text": st.lstrip("@").strip()})
        elif in_dialogue and st.startswith("(") and st.endswith(")"):
            elems.append({"type": "Parenthetical", "text": st})
        elif in_dialogue:
            elems.append({"type": "Dialogue", "text": st})
        else:
            elems.append({"type": "Action", "text": st})
    return elems


def fountain_to_fdx(fountain_text: str, *, title: str = "Untitled Script", out_path: Optional[Path] = None) -> Dict[str, Any]:
    """Compile Fountain plain text into industry-standard Final Draft (.fdx) XML."""
    elems = parse_fountain(fountain_text)
    xml_parts = [
        '<?xml version="1.0" encoding="UTF-8" standalone="no"?>',
        '<FinalDraft DocumentType="Script" Template="No" Version="4">',
        "  <Content>",
    ]
    for el in elems:
        t = html.escape(el["type"], quote=True)
        body = html.escape(el["text"])
        xml_parts.append(f'    <Paragraph Type="{t}"><Text>{body}</Text></Paragraph>')
    xml_parts.extend([
        "  </Content>",
        "  <TitlePage><Content>",
        f'    <Paragraph Type="Action"><Text>{html.escape(title)}</Text></Paragraph>',
        "  </Content></TitlePage>",
        "</FinalDraft>",
    ])
    fdx_xml = "\n".join(xml_parts) + "\n"
    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(fdx_xml, encoding="utf-8", newline="\n")
    return {
        "ok": True,
        "title": title,
        "element_count": len(elems),
        "scene_count": sum(1 for e in elems if e["type"] == "Scene Heading"),
        "out_path": str(out_path) if out_path else "",
        "fdx_xml": fdx_xml,
    }


def fdx_to_fountain(fdx_xml: str) -> Dict[str, Any]:
    """Convert Final Draft (.fdx) XML back to clean Fountain plain text."""
    root = ET.fromstring((fdx_xml or "").strip())
    out: List[str] = []
    content = root.find("Content")
    if content is None:
        return {"ok": True, "element_count": 0, "fountain_text": ""}
    paras = content.findall("Paragraph")
    for p in paras:
        ptype = p.attrib.get("Type", "Action")
        txt = "".join(t.text or "" for t in p.findall("Text")).strip()
        if not txt:
            continue
        if ptype == "Scene Heading":
            out.append(f"\n{txt}\n")
        elif ptype == "Character":
            out.append(f"\n{txt}")
        elif ptype in ("Parenthetical", "Dialogue"):
            out.append(txt)
        elif ptype == "Transition":
            out.append(f"\n> {txt}\n")
        else:
            out.append(f"\n{txt}\n")
    fountain = re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip() + "\n"
    return {"ok": True, "element_count": len(paras), "fountain_text": fountain}


def build_colored_revision_pages(
    before_fountain: str,
    after_fountain: str,
    *,
    revision_color: str = "Blue",
    lines_per_page: int = 52,
) -> Dict[str, Any]:
    """Generate Hollywood colored revision pages with right-margin '*' change bars."""
    color = revision_color if revision_color in _REV_COLORS else "Blue"
    a_lines = (before_fountain or "").splitlines()
    b_lines = (after_fountain or "").splitlines()
    sm = difflib.SequenceMatcher(None, a_lines, b_lines)
    changed_indices = set()
    for tag, _i1, _i2, j1, j2 in sm.get_opcodes():
        if tag != "equal":
            changed_indices.update(range(j1, j2))
    marked_lines = [
        (f"{ln:<66} *" if idx in changed_indices else ln)
        for idx, ln in enumerate(b_lines)
    ]
    changed_pages = sorted({(idx // max(10, lines_per_page)) + 1 for idx in changed_indices})
    return {
        "ok": True,
        "revision_color": color,
        "changed_line_count": len(changed_indices),
        "changed_pages": changed_pages,
        "marked_script": "\n".join(marked_lines),
    }


def audit_script_coverage(fountain_text: str) -> Dict[str, Any]:
    """Hollywood Script Coverage check: scene count, dialogue/action balance, estimated runtime & wall-of-text guard."""
    elems = parse_fountain(fountain_text)
    scenes = [e for e in elems if e["type"] == "Scene Heading"]
    dial = [e for e in elems if e["type"] == "Dialogue"]
    acts = [e for e in elems if e["type"] == "Action"]
    chars = sorted({e["text"].split("(")[0].strip() for e in elems if e["type"] == "Character"})
    dial_chars = sum(len(e["text"]) for e in dial)
    act_chars = sum(len(e["text"]) for e in acts)
    ratio = round(dial_chars / max(1, dial_chars + act_chars), 3)
    est_pages = max(1.0, round(len((fountain_text or "").splitlines()) / 52.0, 1))
    findings: List[Dict[str, Any]] = []
    if not scenes:
        findings.append({"code": "script-missing-scene-headings", "severity": "review_required", "message": "No INT./EXT. or 内景/外景 scene headings detected."})
    if any(len(e["text"]) > 280 for e in acts):
        findings.append({"code": "script-action-wall", "severity": "advisory", "message": "Action block exceeds ~4 lines; break into punchy visual beats."})
    if ratio > 0.78 and len(elems) >= 8:
        findings.append({"code": "script-talking-heads", "severity": "advisory", "message": f"Dialogue share is {ratio:.0%}; add visual action beats so the script plays on screen."})
    return {
        "ok": True,
        "passed": not any(f["severity"] == "blocking" for f in findings),
        "scene_count": len(scenes),
        "speaking_characters": chars[:20],
        "dialogue_ratio": ratio,
        "estimated_pages_and_minutes": est_pages,
        "findings": findings,
    }


__all__ = [
    "MODULE_MANIFEST",
    "audit_script_coverage",
    "build_colored_revision_pages",
    "fdx_to_fountain",
    "fountain_to_fdx",
    "parse_fountain",
]
