"""Detachable WeChat inline-CSS HTML renderer & compatibility auditor."""

from __future__ import annotations

import html
import re
from typing import Any, Dict, List, Sequence, Tuple

from ..kernel.contracts import DerivedArtifact

MODULE_MANIFEST = {
    "id": "wechat_html",
    "slot": "renderer",
    "version": "4.0.0",
    "capabilities": ["renderer:wechat", "wechat_html:compat_audit"],
    "uses_slots": [],
    "fallback": "skip_target",
}

_THEMES: Dict[str, Tuple[str, str]] = {
    "classic": ("font-family:-apple-system,BlinkMacSystemFont,'PingFang SC',sans-serif;font-size:15px;line-height:1.75;color:#1f2329;", "#1f2329"),
    "tech": ("font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;font-size:15px;line-height:1.72;color:#111827;", "#0f766e"),
    "warm": ("font-family:'PingFang SC','Hiragino Sans GB',serif;font-size:15.5px;line-height:1.8;color:#2c2520;", "#9a3412"),
    "minimal": ("font-family:system-ui,sans-serif;font-size:15px;line-height:1.7;color:#18181b;", "#52525b"),
}


def audit_wechat_html_compat(html_text: str) -> Dict[str, Any]:
    iss = [
        m for cond, m in (
            (re.search(r"<\s*(?:script|iframe|link|object)\b", html_text, re.I), "Forbidden script/iframe/link tag."),
            (re.search(r"position\s*:\s*fixed", html_text, re.I), "position:fixed stripped by WeChat."),
            ("<ul" in html_text.lower() or "<ol" in html_text.lower(), "Nested <ul>/<ol> risks bullet collapse."),
        )
        if cond
    ]
    return {"passed": not iss, "issues": iss}


def _wc_inline(ln: str) -> str:
    esc = html.escape(ln, quote=False)
    bold = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", esc)
    return re.sub(r"`([^`]+)`", r'<code style="background:#f4f5f7;padding:1px 4px;border-radius:3px;">\1</code>', bold)


def render_wechat_html(title: str, sections: Sequence[Dict[str, Any]], theme: str = "classic") -> DerivedArtifact:
    st = re.sub(r"[^\u4e00-\u9fffA-Za-z0-9]", "", title)[:10]
    scss, acc = _THEMES.get(theme, _THEMES["classic"])
    parts: List[str] = [
        f'<section style="{scss}">',
        f'<h1 style="font-size:20px;font-weight:700;margin:0 0 14px 0;">{html.escape(title)}</h1>',
    ]
    warns = [] if st else ["Empty short search title."]
    for s in sections:
        if s["heading"] != "Overview":
            parts.append(f'<h2 style="font-size:16px;font-weight:600;margin:18px 0 8px 0;padding-left:8px;border-left:3px solid {acc};">{html.escape(s["heading"])}</h2>')
        for p in s["paragraphs"]:
            if len(p) > 130:
                warns.append(f"Long mobile paragraph ({len(p)} chars > 130).")
            if p.startswith(("- ", "* ")):
                parts.append(f'<p style="margin:0 0 8px 0;padding-left:1.5em;text-indent:-1.1em;">- {_wc_inline(p[2:].strip())}</p>')
            else:
                parts.append(f'<p style="margin:0 0 12px 0;">{_wc_inline(p)}</p>')
    html_out = "\n".join([*parts, "</section>"]) + "\n"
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
            "compat_audit": audit_wechat_html_compat(html_out),
        },
        warns,
    )


__all__ = ["MODULE_MANIFEST", "audit_wechat_html_compat", "render_wechat_html"]
