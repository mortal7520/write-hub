"""Single-master multi-view derivation compiler (WeChat HTML, XHS 3:4 cards, spoken script, e-commerce, EN, security)."""

from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

from .contracts import DerivedArtifact, EvidenceLedger

_SUPPORTED_TARGETS = (
    "wechat",
    "xhs",
    "short_video",
    "ecommerce",
    "overseas_en",
    "tech_security",
    "general_prose",
)

_HEADING_RE = re.compile(r"^(#{1,3})\s+(.+)$")
_FRONTMATTER_RE = re.compile(r"\A---\s*\n.*?\n---\s*(?:\n|\Z)", re.DOTALL)


def _strip_frontmatter(text: str) -> str:
    return _FRONTMATTER_RE.sub("", text, count=1).strip()


def _extract_title_and_sections(master_text: str, explicit_title: str = "") -> tuple[str, List[Dict[str, Any]]]:
    clean = _strip_frontmatter(master_text)
    lines = clean.splitlines()
    title = explicit_title.strip()
    sections: List[Dict[str, Any]] = []
    cur_heading = "Overview"
    cur_paras: List[str] = []

    for raw in lines:
        s = raw.strip()
        if not s:
            continue
        m = _HEADING_RE.match(s)
        if m:
            level = len(m.group(1))
            htext = m.group(2).strip()
            if level == 1 and not title:
                title = htext
                continue
            if cur_paras:
                sections.append({"heading": cur_heading, "paragraphs": cur_paras})
                cur_paras = []
            cur_heading = htext
        else:
            cur_paras.append(s)

    if cur_paras:
        sections.append({"heading": cur_heading, "paragraphs": cur_paras})

    if not title:
        first_line = clean.splitlines()[0].strip() if clean.splitlines() else "Untitled Draft"
        title = re.sub(r"^[#>*-\s]+", "", first_line)[:36] or "Untitled Draft"
    return title, sections


def _derive_short_search_title(title: str, max_chars: int = 10) -> str:
    cleaned = re.sub(r"[^\u4e00-\u9fffA-Za-z0-9]", "", title)
    return cleaned[:max_chars] if len(cleaned) > max_chars else cleaned


def _inline_md_to_wechat_html(line: str) -> str:
    # Escape HTML first, then convert **bold** without breaking strong spans into ul/li blocks.
    escaped = html.escape(line, quote=False)
    escaped = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"`([^`]+)`", r"<code style=\"background:#f4f5f7;padding:1px 4px;border-radius:3px;\">\1</code>", escaped)
    return escaped


def _derive_wechat(title: str, sections: List[Dict[str, Any]]) -> DerivedArtifact:
    search_title = _derive_short_search_title(title, max_chars=10)
    parts: List[str] = [
        '<section style="font-family:-apple-system,BlinkMacSystemFont,\'PingFang SC\',sans-serif;font-size:15px;line-height:1.75;color:#1f2329;">',
        f'<h1 style="font-size:20px;font-weight:700;margin:0 0 14px 0;">{html.escape(title)}</h1>',
    ]
    warnings: List[str] = []
    if len(search_title) == 0:
        warnings.append("Empty short search title derived.")

    for sec in sections:
        if sec["heading"] != "Overview":
            parts.append(
                f'<h2 style="font-size:16px;font-weight:600;margin:18px 0 8px 0;padding-left:8px;border-left:3px solid #1f2329;">{html.escape(sec["heading"])}</h2>'
            )
        for p in sec["paragraphs"]:
            if len(p) > 130:
                warnings.append(f"Long mobile paragraph ({len(p)} chars > 130) in WeChat view.")
            if p.startswith("- ") or p.startswith("* "):
                # WeChat editor-safe bullet paragraph instead of fragile <ul>/<li>
                item_html = _inline_md_to_wechat_html(p[2:].strip())
                parts.append(f'<p style="margin:0 0 8px 0;padding-left:1.5em;text-indent:-1.1em;">- {item_html}</p>')
            else:
                parts.append(f'<p style="margin:0 0 12px 0;">{_inline_md_to_wechat_html(p)}</p>')
    parts.append("</section>")
    return DerivedArtifact(
        target="wechat",
        filename="wechat_article.html",
        mime_type="text/html",
        content="\n".join(parts) + "\n",
        metadata={"title": title, "wechat_search_short_title": search_title, "safe_inline_paragraphs": True},
        warnings=warnings,
    )


def _derive_xhs(title: str, sections: List[Dict[str, Any]]) -> DerivedArtifact:
    cover_title = re.sub(r"\s+", "", title)[:12]
    cards: List[Dict[str, Any]] = [
        {"slide": 1, "role": "cover", "headline": cover_title, "body": ""}
    ]
    slide_idx = 2
    for sec in sections:
        for p in sec["paragraphs"]:
            clean_p = re.sub(r"^[-*>\s]+", "", p)
            clean_p = re.sub(r"\*\*([^*]+)\*\*", r"\1", clean_p)
            snippet = clean_p[:45]
            if len(clean_p) > 45:
                snippet = snippet[:44]
            cards.append(
                {
                    "slide": slide_idx,
                    "role": "detail",
                    "headline": sec["heading"][:12],
                    "body": snippet,
                }
            )
            slide_idx += 1
            if slide_idx > 12:
                break
        if slide_idx > 12:
            break

    return DerivedArtifact(
        target="xhs",
        filename="xhs_cards.json",
        mime_type="application/json",
        content=json.dumps({"aspect_ratio": "3:4", "cover_title": cover_title, "cards": cards}, ensure_ascii=False, indent=2) + "\n",
        metadata={"slide_count": len(cards), "cover_chars": len(cover_title), "max_card_body_chars": 45},
    )


def _derive_short_video(title: str, sections: List[Dict[str, Any]]) -> DerivedArtifact:
    lines: List[str] = [f"# {title} (Spoken Short-Video Script)", ""]
    total_sec = 0.0
    first_para = ""
    all_paras: List[str] = []
    for sec in sections:
        for p in sec["paragraphs"]:
            clean_p = re.sub(r"^[-*>\s]+", "", p)
            clean_p = re.sub(r"\*\*([^*]+)\*\*", r"\1", clean_p)
            if clean_p:
                all_paras.append(clean_p)

    if all_paras:
        first_para = all_paras[0]
    if first_para:
        hook_line = first_para.split("。")[0][:32]
        sec_est = max(2.0, round(len(hook_line) / 3.4, 1))
        total_sec += sec_est
        lines.append(f"[画面提示: 首屏强反差特写/实测结果同框 | 预计秒数: {sec_est}s | 口播原词: {hook_line}]")

    for idx, p in enumerate(all_paras[:8], start=1):
        clauses = [c.strip() for c in re.split(r"[。！？!?]+", p) if len(c.strip()) >= 4]
        for cl in clauses[:2]:
            sec_est = max(2.0, round(len(cl) / 3.3, 1))
            total_sec += sec_est
            lines.append(f"[画面提示: 镜头{idx}实拍/录屏对照 | 预计秒数: {sec_est}s | 口播原词: {cl}]")

    return DerivedArtifact(
        target="short_video",
        filename="short_video_script.md",
        mime_type="text/markdown",
        content="\n".join(lines) + "\n",
        metadata={"estimated_duration_sec": round(total_sec, 1), "target_cpm_range": "180-220"},
    )


def _derive_ecommerce(
    title: str,
    sections: List[Dict[str, Any]],
    ledger: Optional[EvidenceLedger],
) -> DerivedArtifact:
    head = re.sub(r"\s+", "", title)[:10]
    ev_lines: List[str] = []
    if ledger and ledger.facts:
        for f in ledger.facts[:6]:
            ev_lines.append(f"- 已核对规格 [{f.fact_id}]: {f.raw_value} ({f.context[:48]})")
    else:
        ev_lines.append("- [NEED: 请补充真实文件数量、格式列表与交付边界后再发布]")

    body_points: List[str] = []
    for sec in sections:
        for p in sec["paragraphs"][:2]:
            clean_p = re.sub(r"^[-*>\s]+", "", p)
            body_points.append(clean_p)
            if len(body_points) >= 5:
                break
        if len(body_points) >= 5:
            break

    out = [
        f"# {title} (Grounded Listing Copy)",
        "",
        "## 首图大字与核心锚点",
        f"- 主标题 (<=10字): {head}",
        f"- 辅助凭证: {ledger.currencies[0] if ledger and ledger.currencies else '按实际规格标价'}",
        "",
        "## 实测交付清单",
        *ev_lines,
        "",
        "## 真人口语说明（无夸大、无外部免责泄漏）",
        *body_points,
        "",
        "## 交付与边界说明",
        "- 仅按以上实测清单所列内容整理交付，虚拟文件发出后请核对清单，合适再拍。",
    ]
    return DerivedArtifact(
        target="ecommerce",
        filename="ecommerce_listing.md",
        mime_type="text/markdown",
        content="\n".join(out) + "\n",
        metadata={"hero_headline": head, "evidence_anchored_count": len(ledger.facts) if ledger else 0},
    )


def _derive_clean_markdown(target: str, filename: str, title: str, sections: List[Dict[str, Any]]) -> DerivedArtifact:
    lines = [f"# {title}", ""]
    for sec in sections:
        if sec["heading"] != "Overview":
            lines.append(f"## {sec['heading']}")
            lines.append("")
        for p in sec["paragraphs"]:
            lines.append(p)
            lines.append("")
    return DerivedArtifact(
        target=target,
        filename=filename,
        mime_type="text/markdown",
        content="\n".join(lines).rstrip() + "\n",
        metadata={"title": title, "section_count": len(sections)},
    )


def derive_multi_views(
    master_text: str,
    targets: Sequence[str],
    *,
    title: str = "",
    ledger: Optional[EvidenceLedger] = None,
    out_dir: Optional[Path] = None,
) -> List[DerivedArtifact]:
    """Compile one canonical master document into clean channel-specific views."""
    resolved_title, sections = _extract_title_and_sections(master_text, explicit_title=title)
    results: List[DerivedArtifact] = []
    for raw_t in targets:
        t = raw_t.strip().lower()
        if t not in _SUPPORTED_TARGETS:
            raise KeyError(f"Unsupported derive target '{t}'. Valid: {', '.join(_SUPPORTED_TARGETS)}")
        if t == "wechat":
            art = _derive_wechat(resolved_title, sections)
        elif t == "xhs":
            art = _derive_xhs(resolved_title, sections)
        elif t == "short_video":
            art = _derive_short_video(resolved_title, sections)
        elif t == "ecommerce":
            art = _derive_ecommerce(resolved_title, sections, ledger)
        elif t == "overseas_en":
            art = _derive_clean_markdown("overseas_en", "overseas_en.md", resolved_title, sections)
        elif t == "tech_security":
            art = _derive_clean_markdown("tech_security", "tech_security.md", resolved_title, sections)
        else:
            art = _derive_clean_markdown("general_prose", "general_prose.md", resolved_title, sections)
        results.append(art)

    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)
        for art in results:
            (out_dir / art.filename).write_text(art.content, encoding="utf-8")

    return results
