"""Detachable WeChat Markdown-AST inline-CSS renderer & compatibility auditor."""

from __future__ import annotations

import html
import re
from typing import Any, Dict, List, Sequence, Tuple

from ..kernel._cap_handlers import module_manifest
from ..kernel.contracts import DerivedArtifact
from ..kernel.module_bus import get_slot_provider

MODULE_MANIFEST = module_manifest(
    "wechat_html", "renderer", fallback="skip_target",
    uses_slots=["wechat_publisher"],
)

_THEMES: Dict[str, Tuple[str, str, str]] = {
    "classic": ("font-family:-apple-system,BlinkMacSystemFont,'PingFang SC',sans-serif;font-size:15px;line-height:1.75;color:#1f2329;", "#1f2329", "#f8f9fa"),
    "tech": ("font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;font-size:15px;line-height:1.72;color:#111827;", "#0f766e", "#f0fdfa"),
    "warm": ("font-family:'PingFang SC','Hiragino Sans GB',serif;font-size:15.5px;line-height:1.8;color:#2c2520;", "#9a3412", "#fff7ed"),
    "minimal": ("font-family:system-ui,sans-serif;font-size:15px;line-height:1.7;color:#18181b;", "#52525b", "#f4f4f5"),
}
_MP_WEIXIN_RE = re.compile(r"^https?://mp\.weixin\.qq\.com(?:/|\?|#|$)", re.I)
_HTTP_LINK_RE = re.compile(r"^https?://\S+$", re.I)
_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")
_INLINE_CODE_RE = re.compile(r"`([^`\n]+)`")
_TABLE_SEP_RE = re.compile(r"^\|?\s*:?-{2,}:?\s*(?:\|\s*:?-{2,}:?\s*)+\|?$")
_HR_RE = re.compile(r"^(?:[-*_]\s*){3,}$")
_MD_IMG_RE = re.compile(r"^!\[([^\]]*)\]\(([^)\s]+)\)$")
_PANGU_ZH_AN_RE = re.compile(r"([\u4e00-\u9fff])([A-Za-z0-9])")
_PANGU_AN_ZH_RE = re.compile(r"([A-Za-z0-9])([\u4e00-\u9fff])")
_NESTED_BULLET_RE = re.compile(r"^(\s*)([-*])\s+(.+)$")
_NESTED_ORD_RE = re.compile(r"^(\s*)(\d+)[.)]\s+(.+)$")


def apply_idempotent_pangu(text: str) -> str:
    """Idempotent CJK-Latin spacing strictly on plain text (never touches HTML tags, URLs, or code)."""
    s = _PANGU_ZH_AN_RE.sub(r"\1 \2", text or "")
    s = _PANGU_AN_ZH_RE.sub(r"\1 \2", s)
    return s
_EXT_A_RE = re.compile(r'<a\b[^>]*\bhref\s*=\s*["\']([^"\']+)["\']', re.I)


def audit_wechat_html_compat(html_text: str) -> Dict[str, Any]:
    low = html_text.lower()
    iss = [
        m for cond, m in (
            (re.search(r"<\s*(?:script|iframe|link|object|style)\b", html_text, re.I), "Forbidden script/iframe/link/object/style tag."),
            (re.search(r"position\s*:\s*fixed", html_text, re.I), "position:fixed stripped by WeChat."),
            ("<ul" in low or "<ol" in low, "Nested <ul>/<ol> risks bullet collapse."),
            (re.search(r"javascript\s*:", html_text, re.I), "Unsafe javascript: URI detected."),
            (any(_HTTP_LINK_RE.match(u) and not _MP_WEIXIN_RE.match(u) for u in _EXT_A_RE.findall(html_text)), "External <a href> outside mp.weixin.qq.com; convert to footnotes."),
        )
        if cond
    ]
    return {"passed": not iss, "issues": iss}


def _wc_inline(ln: str, acc: str, footnotes: List[Tuple[int, str, str]], fn_index: Dict[str, int]) -> str:
    slots: List[str] = []

    def _stash_code(m: re.Match[str]) -> str:
        idx = len(slots)
        code = html.escape(m.group(1), quote=False)
        slots.append(f'<code style="background:#f4f5f7;padding:1px 4px;border-radius:3px;font-family:ui-monospace,Consolas,monospace;font-size:90%;">{code}</code>')
        return f"\ue000C{idx}\ue001"

    def _stash_link(m: re.Match[str]) -> str:
        label, url = m.group(1).strip(), m.group(2).strip()
        esc_lbl = html.escape(label, quote=False)
        idx = len(slots)
        if _MP_WEIXIN_RE.match(url):
            slots.append(f'<a href="{html.escape(url, quote=True)}" style="color:{acc};text-decoration:underline;">{esc_lbl}</a>')
        elif _HTTP_LINK_RE.match(url):
            num = fn_index.get(url)
            if num is None:
                num = len(footnotes) + 1
                fn_index[url] = num
                footnotes.append((num, label, url))
            slots.append(f'{esc_lbl}<sup style="color:{acc};font-size:75%;">[{num}]</sup>')
        else:
            slots.append(esc_lbl)
        return f"\ue000C{idx}\ue001"

    work = _INLINE_CODE_RE.sub(_stash_code, ln)
    work = _MD_LINK_RE.sub(_stash_link, work)
    work = apply_idempotent_pangu(work)
    esc = html.escape(work, quote=False)
    esc = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", esc)
    esc = re.sub(r"~~([^~]+)~~", r'<del style="color:#6b7280;">\1</del>', esc)
    esc = re.sub(r"(?<![A-Za-z0-9_*])\*([^*\n]+)\*(?![A-Za-z0-9_*])", r"<em>\1</em>", esc)
    return re.sub(r"\ue000C(\d+)\ue001", lambda m: slots[int(m.group(1))], esc)


def _split_row(line: str) -> List[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


def _render_table(rows: Sequence[str], acc: str, tint: str, footnotes: List[Tuple[int, str, str]], fn_index: Dict[str, int]) -> str:
    hdr = _split_row(rows[0])
    body = [_split_row(r) for r in rows[2:]]
    th_css = f"border:1px solid #d1d5db;padding:6px 10px;background:{tint};color:{acc};font-weight:600;text-align:left;"
    td_css = "border:1px solid #e5e7eb;padding:6px 10px;text-align:left;"
    ths = "".join(f'<th style="{th_css}">{_wc_inline(c, acc, footnotes, fn_index)}</th>' for c in hdr)
    trs = []
    for i, cells in enumerate(body):
        bg = "background:#fafafa;" if i % 2 == 1 else ""
        tds = "".join(f'<td style="{td_css}{bg}">{_wc_inline(c, acc, footnotes, fn_index)}</td>' for c in cells)
        trs.append(f"<tr>{tds}</tr>")
    return (
        '<section style="overflow-x:auto;margin:14px 0;">'
        '<table style="border-collapse:collapse;width:100%;font-size:14px;line-height:1.6;">'
        f"<thead><tr>{ths}</tr></thead><tbody>{''.join(trs)}</tbody></table></section>"
    )


def _render_code_block(block: str) -> str:
    lines = block.splitlines()
    lang = re.sub(r"^[`~]{3,}", "", lines[0].strip()).strip()
    body_lines = lines[1:-1] if len(lines) >= 2 and lines[-1].strip().startswith(("```", "~~~")) else lines[1:]
    code = html.escape("\n".join(body_lines), quote=False)
    dots = (
        '<span style="display:inline-block;width:10px;height:10px;border-radius:50%;background:#ff5f56;margin-right:5px;"></span>'
        '<span style="display:inline-block;width:10px;height:10px;border-radius:50%;background:#ffbd2e;margin-right:5px;"></span>'
        '<span style="display:inline-block;width:10px;height:10px;border-radius:50%;background:#27c93f;margin-right:8px;"></span>'
    )
    lbl = f'<span style="font-size:11px;color:#6b7280;text-transform:uppercase;">{html.escape(lang)}</span>' if lang else ""
    bar = f'<div style="display:flex;align-items:center;margin-bottom:8px;">{dots}{lbl}</div>'
    return (
        '<section style="margin:14px 0;background:#f6f8fa;border:1px solid #e5e7eb;border-radius:8px;padding:12px;overflow-x:auto;">'
        f'{bar}<pre style="margin:0;font-family:ui-monospace,SFMono-Regular,Consolas,monospace;font-size:13px;line-height:1.6;white-space:pre;"><code>{code}</code></pre></section>'
    )


def _render_section_blocks(
    paras: Sequence[str], acc: str, tint: str, footnotes: List[Tuple[int, str, str]], fn_index: Dict[str, int], warns: List[str],
) -> List[str]:
    out: List[str] = []
    i, n = 0, len(paras)
    while i < n:
        p = paras[i]
        st = p.strip()
        if st.startswith(("```", "~~~")):
            out.append(_render_code_block(p))
            i += 1
            continue
        if "|" in st and i + 1 < n and _TABLE_SEP_RE.match(paras[i + 1].strip()):
            t_rows = [st, paras[i + 1].strip()]
            i += 2
            while i < n and "|" in paras[i] and not paras[i].strip().startswith(("```", "~~~", ">", "- ", "* ")):
                t_rows.append(paras[i].strip())
                i += 1
            out.append(_render_table(t_rows, acc, tint, footnotes, fn_index))
            continue
        if st.startswith(">"):
            q_lines: List[str] = []
            while i < n and paras[i].strip().startswith(">"):
                q_lines.append(re.sub(r"^>\s?", "", paras[i].strip()))
                i += 1
            q_html = "<br/>".join(_wc_inline(ql, acc, footnotes, fn_index) for ql in q_lines)
            out.append(f'<blockquote style="margin:14px 0;padding:10px 14px;border-left:4px solid {acc};background:{tint};color:#4b5563;">{q_html}</blockquote>')
            continue
        if _HR_RE.match(st):
            out.append('<hr style="border:none;border-top:1px solid #e5e7eb;margin:18px 0;" />')
            i += 1
            continue
        if len(st) > 130:
            warns.append(f"Long mobile paragraph ({len(st)} chars > 130).")
        if (im := _MD_IMG_RE.match(st)):
            alt, src = html.escape(im.group(1).strip(), quote=True), html.escape(im.group(2).strip(), quote=True)
            cap = f'<figcaption style="font-size:12px;color:#6b7280;margin-top:6px;">{alt}</figcaption>' if alt else ""
            out.append(f'<figure style="margin:14px 0;text-align:center;"><img src="{src}" alt="{alt}" style="max-width:100%;height:auto;border-radius:6px;" />{cap}</figure>')
            i += 1
            continue
        if (bm := _NESTED_BULLET_RE.match(p)):
            lvl = min(3, len(bm.group(1).replace("\t", "  ")) // 2)
            mark = ("•", "◦", "▪", "▫")[lvl]
            pad = round(1.5 + lvl * 1.2, 1)
            out.append(f'<p style="margin:0 0 8px 0;padding-left:{pad}em;text-indent:-1.1em;">{mark} {_wc_inline(bm.group(3).strip(), acc, footnotes, fn_index)}</p>')
        elif (om := _NESTED_ORD_RE.match(p)):
            lvl = min(3, len(om.group(1).replace("\t", "  ")) // 2)
            pad = round(1.6 + lvl * 1.2, 1)
            out.append(f'<p style="margin:0 0 8px 0;padding-left:{pad}em;text-indent:-1.4em;">{om.group(2)}. {_wc_inline(om.group(3).strip(), acc, footnotes, fn_index)}</p>')
        else:
            out.append(f'<p style="margin:0 0 12px 0;">{_wc_inline(st, acc, footnotes, fn_index)}</p>')
        i += 1
    return out


def render_wechat_html(title: str, sections: Sequence[Dict[str, Any]], theme: str = "classic") -> DerivedArtifact:
    st = re.sub(r"[^\u4e00-\u9fffA-Za-z0-9]", "", title)[:10]
    scss, acc, tint = _THEMES.get(theme, _THEMES["classic"])
    parts: List[str] = [
        f'<section style="{scss}">',
        f'<h1 style="font-size:20px;font-weight:700;margin:0 0 14px 0;">{html.escape(title)}</h1>',
    ]
    warns = [] if st else ["Empty short search title."]
    footnotes: List[Tuple[int, str, str]] = []
    fn_index: Dict[str, int] = {}
    for s in sections:
        if s["heading"] != "Overview":
            parts.append(f'<h2 style="font-size:16px;font-weight:600;margin:18px 0 8px 0;padding-left:8px;border-left:3px solid {acc};">{html.escape(s["heading"])}</h2>')
        parts.extend(_render_section_blocks(s["paragraphs"], acc, tint, footnotes, fn_index, warns))
    if footnotes:
        zh = any("\u3400" <= ch <= "\u9fff" for ch in title) or any("\u3400" <= ch <= "\u9fff" for _, lbl, _ in footnotes)
        hdr = "参考链接" if zh else "References"
        parts.append('<section style="margin-top:20px;padding-top:12px;border-top:1px solid #e5e7eb;font-size:13px;color:#6b7280;">')
        parts.append(f'<p style="margin:0 0 6px 0;font-weight:600;color:{acc};">{hdr}</p>')
        for num, lbl, url in footnotes:
            parts.append(f'<p style="margin:0 0 4px 0;word-break:break-all;">[{num}] {html.escape(lbl, quote=False)}: {html.escape(url, quote=False)}</p>')
        parts.append("</section>")
    html_out = "\n".join([*parts, "</section>"]) + "\n"
    pub_provider = get_slot_provider("wechat_publisher")
    return DerivedArtifact(
        "wechat",
        "wechat_article.html",
        "text/html",
        html_out,
        {
            "title": title,
            "wechat_theme": theme if theme in _THEMES else "classic",
            "wechat_search_short_title": st,
            "safe_inline_paragraphs": True,
            "footnotes_count": len(footnotes),
            "wechat_publisher_provider": pub_provider,
            "compat_audit": audit_wechat_html_compat(html_out),
        },
        warns,
    )


__all__ = ["MODULE_MANIFEST", "apply_idempotent_pangu", "audit_wechat_html_compat", "render_wechat_html"]
