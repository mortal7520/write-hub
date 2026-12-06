"""Zero-dependency OOXML (.docx) package builder supporting GB/T 9704-2012, memo & academic styles."""

from __future__ import annotations

import io
import re
from xml.sax.saxutils import escape as xml_escape
import zipfile
from typing import Any, Dict, List, Sequence

from ...kernel.transcreate_ir import clean_xml_text

_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_TABLE_SEP_RE = re.compile(r"^\|?\s*:?-{2,}:?\s*(?:\|\s*:?-{2,}:?\s*)+\|?$")
_INLINE_RUN_RE = re.compile(r"(`[^`\n]+`|\*\*[^*\n]+\*\*)")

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


def _make_run(text: str, *, font_ea: str, font_ascii: str, sz: str, bold: bool = False, code: bool = False, color: str = "") -> str:
    fea = "Consolas" if code else font_ea
    fasc = "Consolas" if code else font_ascii
    b_tag = "<w:b/>" if bold else ""
    shd = '<w:shd w:val="clear" w:color="auto" w:fill="F3EFE6"/>' if code else ""
    col = f'<w:color w:val="{color}"/>' if color else ""
    rsz = str(max(18, int(sz) - 2)) if code else sz
    return (
        f'<w:r><w:rPr><w:rFonts w:ascii="{_esc(fasc)}" w:hAnsi="{_esc(fasc)}" w:eastAsia="{_esc(fea)}"/>'
        f'{b_tag}{col}{shd}<w:sz w:val="{rsz}"/><w:szCs w:val="{rsz}"/></w:rPr>'
        f'<w:t xml:space="preserve">{_esc(text)}</w:t></w:r>'
    )


def _inline_runs(text: str, *, font_ea: str, font_ascii: str, sz: str, bold: bool = False, color: str = "") -> str:
    parts: List[str] = []
    pos = 0
    for m in _INLINE_RUN_RE.finditer(text):
        if m.start() > pos:
            parts.append(_make_run(text[pos:m.start()], font_ea=font_ea, font_ascii=font_ascii, sz=sz, bold=bold, color=color))
        tok = m.group(1)
        if tok.startswith("`"):
            parts.append(_make_run(tok[1:-1], font_ea=font_ea, font_ascii=font_ascii, sz=sz, bold=bold, code=True, color=color))
        else:
            parts.append(_make_run(tok[2:-2], font_ea=font_ea, font_ascii=font_ascii, sz=sz, bold=True, color=color))
        pos = m.end()
    if pos < len(text) or not parts:
        parts.append(_make_run(text[pos:], font_ea=font_ea, font_ascii=font_ascii, sz=sz, bold=bold, color=color))
    return "".join(parts)


def _make_p(
    text: str, *, font_ea: str, font_ascii: str, sz: str, bold: bool = False, center: bool = False,
    line_twips: str = "360", first_line: str = "0", left_indent: str = "0", extra_ppr: str = "", color: str = "", parse_inline: bool = True,
) -> str:
    jc = '<w:jc w:val="center"/>' if center else '<w:jc w:val="both"/>'
    ind_attrs = []
    if left_indent != "0":
        ind_attrs.append(f'w:left="{left_indent}"')
    if first_line != "0":
        ind_attrs.append(f'w:firstLine="{first_line}"')
    ind = f"<w:ind {' '.join(ind_attrs)}/>" if ind_attrs else ""
    runs = _inline_runs(text, font_ea=font_ea, font_ascii=font_ascii, sz=sz, bold=bold, color=color) if parse_inline else _make_run(text, font_ea=font_ea, font_ascii=font_ascii, sz=sz, bold=bold, color=color)
    return f'<w:p><w:pPr>{jc}<w:spacing w:line="{line_twips}" w:lineRule="exact"/>{ind}{extra_ppr}</w:pPr>{runs}</w:p>'


def _make_code_p(block: str, *, sz: str) -> str:
    lines = block.splitlines()
    body = lines[1:-1] if len(lines) >= 2 and lines[-1].strip().startswith(("```", "~~~")) else lines[1:]
    runs: List[str] = []
    csz = str(max(18, int(sz) - 4))
    for i, ln in enumerate(body):
        if i:
            runs.append("<w:r><w:br/></w:r>")
        runs.append(_make_run(ln, font_ea="Consolas", font_ascii="Consolas", sz=csz, code=False))
    ppr = '<w:shd w:val="clear" w:color="auto" w:fill="F6F8FA"/><w:ind w:left="240"/><w:spacing w:before="100" w:after="100" w:line="260" w:lineRule="exact"/>'
    return f"<w:p><w:pPr>{ppr}</w:pPr>{''.join(runs)}</w:p>"


def _split_row(line: str) -> List[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


def _make_table(rows: Sequence[str], cfg: Dict[str, Any]) -> str:
    hdr = _split_row(rows[0])
    body = [_split_row(r) for r in rows[2:]]
    cols = max(1, len(hdr), *(len(r) for r in body)) if body else max(1, len(hdr))
    col_w = str(max(1200, int(9000 / cols)))
    tbl_pr = (
        '<w:tblPr><w:tblW w:w="9000" w:type="dxa"/>'
        '<w:tblBorders>'
        '<w:top w:val="single" w:sz="4" w:space="0" w:color="CFC6B4"/>'
        '<w:bottom w:val="single" w:sz="4" w:space="0" w:color="CFC6B4"/>'
        '<w:left w:val="single" w:sz="4" w:space="0" w:color="CFC6B4"/>'
        '<w:right w:val="single" w:sz="4" w:space="0" w:color="CFC6B4"/>'
        '<w:insideH w:val="single" w:sz="4" w:space="0" w:color="E5DFD3"/>'
        '<w:insideV w:val="single" w:sz="4" w:space="0" w:color="E5DFD3"/>'
        '</w:tblBorders></w:tblPr>'
    )
    csz = str(max(18, int(cfg["body_sz"]) - 2))

    def _row_xml(cells: Sequence[str], *, header: bool) -> str:
        tcs: List[str] = []
        shd = '<w:shd w:val="clear" w:color="auto" w:fill="F3EFE6"/>' if header else ""
        for idx in range(cols):
            val = cells[idx] if idx < len(cells) else ""
            p_xml = _make_p(val, font_ea=cfg["body_font"], font_ascii=cfg["ascii_font"], sz=csz, bold=header, line_twips="280", first_line="0")
            tcs.append(f'<w:tc><w:tcPr><w:tcW w:w="{col_w}" w:type="dxa"/>{shd}</w:tcPr>{p_xml}</w:tc>')
        return f"<w:tr>{''.join(tcs)}</w:tr>"

    tr_xml = [_row_xml(hdr, header=True)] + [_row_xml(r, header=False) for r in body]
    return f"<w:tbl>{tbl_pr}{''.join(tr_xml)}</w:tbl>"


def build_docx_bytes(title: str, sections: Sequence[Dict[str, Any]], *, style: str = "gbt9704") -> bytes:
    cfg = _STYLE_CONFIGS.get(style.strip().lower(), _STYLE_CONFIGS["gbt9704"])
    top_m, bot_m, left_m, right_m = cfg["margins"]
    paras = [
        _make_p(
            title, font_ea=cfg["title_font"], font_ascii=cfg["ascii_font"], sz=cfg["title_sz"],
            bold=True, center=True, line_twips=cfg["line_twips"], parse_inline=False,
        )
    ]
    bq_ppr = '<w:pBdr><w:left w:val="single" w:sz="18" w:space="8" w:color="B85A3A"/></w:pBdr><w:shd w:val="clear" w:color="auto" w:fill="FAF9F5"/>'
    for sec in sections:
        hd = str(sec.get("heading") or "").strip()
        if hd and hd != "Overview":
            paras.append(
                _make_p(
                    hd, font_ea=cfg["h1_font"], font_ascii=cfg["ascii_font"], sz=cfg["h1_sz"],
                    bold=(style != "gbt9704"), line_twips=cfg["line_twips"], first_line=cfg["indent_twips"],
                )
            )
        raw_ps = [str(x) for x in sec.get("paragraphs", ())]
        i, n = 0, len(raw_ps)
        while i < n:
            raw_p = raw_ps[i]
            st = raw_p.strip()
            if not st:
                i += 1
                continue
            if st.startswith(("```", "~~~")):
                paras.append(_make_code_p(raw_p, sz=cfg["body_sz"]))
                i += 1
                continue
            if "|" in st and i + 1 < n and _TABLE_SEP_RE.match(raw_ps[i + 1].strip()):
                t_rows = [st, raw_ps[i + 1].strip()]
                i += 2
                while i < n and "|" in raw_ps[i] and not raw_ps[i].strip().startswith(("```", "~~~", ">")):
                    t_rows.append(raw_ps[i].strip())
                    i += 1
                paras.append(_make_table(t_rows, cfg))
                continue
            if st.startswith(">"):
                q_lines: List[str] = []
                while i < n and raw_ps[i].strip().startswith(">"):
                    q_lines.append(re.sub(r"^>\s?", "", raw_ps[i].strip()))
                    i += 1
                paras.append(
                    _make_p(
                        " ".join(q_lines), font_ea=cfg["body_font"], font_ascii=cfg["ascii_font"], sz=cfg["body_sz"],
                        line_twips=cfg["line_twips"], left_indent="360", extra_ppr=bq_ppr, color="57534C",
                    )
                )
                continue
            is_lvl1 = bool(re.match(r"^[一二三四五六七八九十]+、", st))
            paras.append(
                _make_p(
                    st, font_ea=cfg["h1_font"] if is_lvl1 else cfg["body_font"], font_ascii=cfg["ascii_font"],
                    sz=cfg["h1_sz"] if is_lvl1 else cfg["body_sz"], line_twips=cfg["line_twips"], first_line=cfg["indent_twips"],
                )
            )
            i += 1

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
