"""Zero-dependency OOXML (.docx) package builder supporting GB/T 9704-2012, memo & academic styles."""

from __future__ import annotations

import io
import re
from xml.sax.saxutils import escape as xml_escape
import zipfile
from typing import Any, Dict, Sequence

from ...kernel.transcreate_ir import clean_xml_text

_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"

_STYLE_CONFIGS: Dict[str, Dict[str, Any]] = {
    "gbt9704": {
        "margins": ("2098", "1985", "1588", "1474"),  # 37mm, 35mm, 28mm, 26mm in twips
        "title_font": "FZXiaoBiaoSong-B05S",
        "h1_font": "SimHei",
        "body_font": "FangSong_GB2312",
        "ascii_font": "Times New Roman",
        "title_sz": "44",
        "h1_sz": "32",
        "body_sz": "32",
        "line_twips": "560",
        "indent_twips": "640",
    },
    "academic": {
        "margins": ("1440", "1440", "1440", "1440"),
        "title_font": "Times New Roman",
        "h1_font": "Times New Roman",
        "body_font": "Times New Roman",
        "ascii_font": "Times New Roman",
        "title_sz": "36",
        "h1_sz": "28",
        "body_sz": "24",
        "line_twips": "360",
        "indent_twips": "360",
    },
    "memo": {
        "margins": ("1440", "1440", "1440", "1440"),
        "title_font": "Calibri",
        "h1_font": "Calibri",
        "body_font": "Calibri",
        "ascii_font": "Calibri",
        "title_sz": "36",
        "h1_sz": "28",
        "body_sz": "22",
        "line_twips": "300",
        "indent_twips": "0",
    },
}

_CONTENT_TYPES = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
    '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
    "</Types>"
)

_ROOT_RELS = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
    "</Relationships>"
)

_DOC_RELS = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
    "</Relationships>"
)


def _esc(raw: str) -> str:
    return xml_escape(clean_xml_text(raw), {'"': "&quot;", "'": "&apos;"})


def _make_p(text: str, *, font_ea: str, font_ascii: str, sz: str, bold: bool = False, center: bool = False, line_twips: str = "360", first_line: str = "0") -> str:
    jc = '<w:jc w:val="center"/>' if center else '<w:jc w:val="both"/>'
    ind = f'<w:ind w:firstLine="{first_line}"/>' if first_line != "0" else ""
    b_tag = "<w:b/>" if bold else ""
    return (
        f"<w:p><w:pPr>{jc}<w:spacing w:line=\"{line_twips}\" w:lineRule=\"exact\"/>{ind}</w:pPr>"
        f"<w:r><w:rPr><w:rFonts w:ascii=\"{_esc(font_ascii)}\" w:hAnsi=\"{_esc(font_ascii)}\" w:eastAsia=\"{_esc(font_ea)}\"/>"
        f"{b_tag}<w:sz w:val=\"{sz}\"/><w:szCs w:val=\"{sz}\"/></w:rPr>"
        f"<w:t xml:space=\"preserve\">{_esc(text)}</w:t></w:r></w:p>"
    )


def build_docx_bytes(title: str, sections: Sequence[Dict[str, Any]], *, style: str = "gbt9704") -> bytes:
    cfg = _STYLE_CONFIGS.get(style.strip().lower(), _STYLE_CONFIGS["gbt9704"])
    top_m, bot_m, left_m, right_m = cfg["margins"]
    paras = [
        _make_p(
            title,
            font_ea=cfg["title_font"],
            font_ascii=cfg["ascii_font"],
            sz=cfg["title_sz"],
            bold=True,
            center=True,
            line_twips=cfg["line_twips"],
        )
    ]
    for sec in sections:
        hd = str(sec.get("heading") or "").strip()
        if hd and hd != "Overview":
            paras.append(
                _make_p(
                    hd,
                    font_ea=cfg["h1_font"],
                    font_ascii=cfg["ascii_font"],
                    sz=cfg["h1_sz"],
                    bold=(style != "gbt9704"),
                    line_twips=cfg["line_twips"],
                    first_line=cfg["indent_twips"],
                )
            )
        for p in sec.get("paragraphs", ()):
            clean_p = re.sub(r"\*\*([^*]+)\*\*", r"\1", str(p)).strip()
            if clean_p:
                is_lvl1 = bool(re.match(r"^[一二三四五六七八九十]+、", clean_p))
                paras.append(
                    _make_p(
                        clean_p,
                        font_ea=cfg["h1_font"] if is_lvl1 else cfg["body_font"],
                        font_ascii=cfg["ascii_font"],
                        sz=cfg["h1_sz"] if is_lvl1 else cfg["body_sz"],
                        line_twips=cfg["line_twips"],
                        first_line=cfg["indent_twips"],
                    )
                )

    sect_pr = (
        f'<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
        f'<w:pgMar w:top="{top_m}" w:right="{right_m}" w:bottom="{bot_m}" w:left="{left_m}" w:header="851" w:footer="992" w:gutter="0"/>'
        "</w:sectPr>"
    )
    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<w:document xmlns:w="{_W_NS}"><w:body>{"".join(paras)}{sect_pr}</w:body></w:document>'
    )
    styles_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<w:styles xmlns:w="{_W_NS}"><w:style w:type="paragraph" w:default="1" w:styleId="Normal">'
        '<w:name w:val="Normal"/></w:style></w:styles>'
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", _CONTENT_TYPES)
        zf.writestr("_rels/.rels", _ROOT_RELS)
        zf.writestr("word/_rels/document.xml.rels", _DOC_RELS)
        zf.writestr("word/styles.xml", styles_xml)
        zf.writestr("word/document.xml", doc_xml)
    return buf.getvalue()
