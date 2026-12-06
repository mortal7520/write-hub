"""Zero-dependency Word Track Changes OOXML (.docx) redline compiler (w:ins / w:del / w:comment)."""

from __future__ import annotations

import datetime as _dt
import difflib
import io
import re
import xml.sax.saxutils as _sax
import zipfile
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_TOK_RE = re.compile(r"[\u4e00-\u9fff]|[A-Za-z0-9_'-]+|\s+|[^\w\s\u4e00-\u9fff]")


def _esc(s: str) -> str:
    return _sax.escape(s or "", {'"': "&quot;"})


def _tokenize(text: str) -> List[str]:
    return _TOK_RE.findall(text or "")


def _t_run(tag: str, text: str) -> str:
    return f'<w:r><w:rPr><w:rFonts w:eastAsia="FangSong" w:ascii="Calibri" w:hAnsi="Calibri"/></w:rPr><{tag} xml:space="preserve">{_esc(text)}</{tag}></w:r>'


def apply_structured_edits(
    original_text: str,
    edits: Sequence[Mapping[str, Any]],
) -> Tuple[str, List[Dict[str, str]]]:
    """Apply structured surgical edits to original_text and collect inline comment records."""
    revised = original_text
    comments: List[Dict[str, str]] = []
    for idx, ed in enumerate(edits, start=1):
        tgt = str(ed.get("target") or ed.get("original") or "")
        rep = str(ed.get("replacement") if ed.get("replacement") is not None else ed.get("revised", ""))
        note = str(ed.get("comment") or ed.get("rationale") or ed.get("reason") or "").strip()
        rid = str(ed.get("rule_id") or ed.get("clause_type") or "").strip()
        if tgt and tgt in revised:
            revised = revised.replace(tgt, rep, 1)
            if note or rid:
                prefix = f"[{rid}] " if rid else ""
                comments.append({"anchor": rep or tgt, "text": f"{prefix}{note or 'Suggested surgical edit.'}"})
        elif note:
            comments.append({"anchor": tgt[:40] or f"Edit #{idx}", "text": f"[{rid}] {note}" if rid else note})
    return revised, comments


def _build_redline_para(
    orig_p: str,
    rev_p: str,
    *,
    author: str,
    iso_ts: str,
    rev_id: List[int],
    para_comments: Sequence[Tuple[int, str]],
) -> str:
    a_toks, b_toks = _tokenize(orig_p), _tokenize(rev_p)
    sm = difflib.SequenceMatcher(None, a_toks, b_toks, autojunk=False)
    parts: List[str] = []
    for cid, _ in para_comments:
        parts.append(f'<w:commentRangeStart w:id="{cid}"/>')
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            seg = "".join(a_toks[i1:i2])
            if seg:
                parts.append(_t_run("w:t", seg))
        elif tag in ("delete", "replace"):
            del_seg = "".join(a_toks[i1:i2])
            if del_seg:
                rid = rev_id[0]; rev_id[0] += 1
                parts.append(f'<w:del w:id="{rid}" w:author="{_esc(author)}" w:date="{iso_ts}">{_t_run("w:delText", del_seg)}</w:del>')
            if tag == "replace":
                ins_seg = "".join(b_toks[j1:j2])
                if ins_seg:
                    rid = rev_id[0]; rev_id[0] += 1
                    parts.append(f'<w:ins w:id="{rid}" w:author="{_esc(author)}" w:date="{iso_ts}">{_t_run("w:t", ins_seg)}</w:ins>')
        elif tag == "insert":
            ins_seg = "".join(b_toks[j1:j2])
            if ins_seg:
                rid = rev_id[0]; rev_id[0] += 1
                parts.append(f'<w:ins w:id="{rid}" w:author="{_esc(author)}" w:date="{iso_ts}">{_t_run("w:t", ins_seg)}</w:ins>')
    for cid, _ in para_comments:
        parts.append(f'<w:commentRangeEnd w:id="{cid}"/><w:r><w:commentReference w:id="{cid}"/></w:r>')
    return f"<w:p>{''.join(parts)}</w:p>"


def build_redline_docx_bytes(
    original_text: str,
    revised_text: Optional[str] = None,
    *,
    edits: Sequence[Mapping[str, Any]] = (),
    comments: Sequence[Mapping[str, Any]] = (),
    author: str = "WriteHub Editor",
    timestamp: str = "",
) -> Tuple[bytes, Dict[str, Any]]:
    """Build valid Word OOXML .docx with native Track Changes (w:ins/w:del) and comments.xml."""
    iso_ts = timestamp or _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    auto_comments: List[Dict[str, str]] = []
    if revised_text is None:
        revised_text, auto_comments = apply_structured_edits(original_text, edits)
    all_comments = auto_comments + [
        {"anchor": str(c.get("anchor", "")), "text": str(c.get("text") or c.get("comment") or "")}
        for c in comments
        if str(c.get("text") or c.get("comment") or "").strip()
    ]

    orig_paras = [p.strip() for p in re.split(r"\n\s*\n+", (original_text or "").replace("\r\n", "\n").strip()) if p.strip()]
    rev_paras = [p.strip() for p in re.split(r"\n\s*\n+", (revised_text or "").replace("\r\n", "\n").strip()) if p.strip()]
    max_p = max(len(orig_paras), len(rev_paras), 1)
    while len(orig_paras) < max_p:
        orig_paras.append("")
    while len(rev_paras) < max_p:
        rev_paras.append("")

    comment_xml_items: List[str] = []
    para_comment_map: Dict[int, List[Tuple[int, str]]] = {}
    for cid, cm in enumerate(all_comments):
        anchor, ctext = cm.get("anchor", ""), cm.get("text", "")
        target_idx = 0
        if anchor:
            for idx, (op, rp) in enumerate(zip(orig_paras, rev_paras)):
                if anchor in rp or anchor in op:
                    target_idx = idx
                    break
        para_comment_map.setdefault(target_idx, []).append((cid, ctext))
        comment_xml_items.append(
            f'<w:comment w:id="{cid}" w:author="{_esc(author)}" w:date="{iso_ts}" w:initials="WH">'
            f'<w:p><w:r><w:t xml:space="preserve">{_esc(ctext)}</w:t></w:r></w:p></w:comment>'
        )

    rev_id = [1]
    body_paras = [
        _build_redline_para(
            op, rp, author=author, iso_ts=iso_ts, rev_id=rev_id,
            para_comments=para_comment_map.get(idx, ()),
        )
        for idx, (op, rp) in enumerate(zip(orig_paras, rev_paras))
    ]
    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<w:document xmlns:w="{_W_NS}" xmlns:r="{_R_NS}"><w:body>'
        + "".join(body_paras)
        + '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440"/></w:sectPr>'
        + "</w:body></w:document>"
    )
    has_comments = bool(comment_xml_items)
    ct_extra = (
        '<Override PartName="/word/comments.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.comments+xml"/>'
        if has_comments else ""
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        f"{ct_extra}</Types>"
    )
    root_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        "</Relationships>"
    )
    doc_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        + (
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/comments" Target="comments.xml"/>'
            if has_comments else ""
        )
        + "</Relationships>"
    )
    comments_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<w:comments xmlns:w="{_W_NS}">{"".join(comment_xml_items)}</w:comments>'
    )

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types.encode("utf-8"))
        zf.writestr("_rels/.rels", root_rels.encode("utf-8"))
        zf.writestr("word/document.xml", doc_xml.encode("utf-8"))
        zf.writestr("word/_rels/document.xml.rels", doc_rels.encode("utf-8"))
        if has_comments:
            zf.writestr("word/comments.xml", comments_xml.encode("utf-8"))
    raw = buf.getvalue()
    meta = {
        "revisions_count": rev_id[0] - 1,
        "comments_count": len(comment_xml_items),
        "paragraphs_count": len(body_paras),
        "author": author,
        "byte_length": len(raw),
    }
    return raw, meta


__all__ = ["apply_structured_edits", "build_redline_docx_bytes"]
