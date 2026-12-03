"""Detachable multi-channel Markdown & 3:4 JSON card view renderer."""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Sequence

from ..kernel.contracts import DerivedArtifact, EvidenceLedger
from ..kernel.transcreate_ir import build_transcreation_ir

MODULE_MANIFEST = {
    "id": "markdown_views",
    "slot": "renderer",
    "version": "4.0.0",
    "capabilities": ["renderer:markdown_views"],
    "uses_slots": ["visual_card_renderer"],
    "fallback": "skip_target",
}


def render_markdown_view(
    target: str,
    title: str,
    sections: Sequence[Dict[str, Any]],
    paragraphs: Sequence[str],
    ledger: Optional[EvidenceLedger] = None,
) -> DerivedArtifact:
    t = target.strip().lower()
    secs = list(sections)
    ps = list(paragraphs)
    if t == "xhs":
        cov = re.sub(r"\s+", "", title)[:12]
        cards: List[Dict[str, Any]] = [{"slide": 1, "role": "cover", "headline": cov, "body": ""}] + [
            {"slide": 0, "role": "detail", "headline": s["heading"][:12], "body": re.sub(r"\*\*([^*]+)\*\*", r"\1", re.sub(r"^[-*>\s]+", "", p))[:45]}
            for s in secs for p in s["paragraphs"]
        ][:12]
        for idx, c in enumerate(cards[1:], start=2):
            c["slide"] = idx
        body = json.dumps({"aspect_ratio": "3:4", "cover_title": cov, "cards": cards}, ensure_ascii=False, indent=2) + "\n"
        return DerivedArtifact("xhs", "xhs_cards.json", "application/json", body, {"slide_count": len(cards), "cover_chars": len(cov), "max_card_body_chars": 45})
    if t == "short_video":
        lines, tot = [f"# {title} (Spoken Short-Video Script)", ""], 0.0
        if ps:
            hk = ps[0].split("。")[0][:32]
            tot += (st := max(2.0, round(len(hk) / 3.4, 1)))
            lines.append(f"[画面提示: 首屏强反差/实测同框 | 预计秒数: {st}s | 口播原词: {hk}]")
        for idx, p in enumerate(ps[:8], start=1):
            for cl in [c.strip() for c in re.split(r"[。！？!?]+", p) if len(c.strip()) >= 4][:2]:
                tot += (st := max(2.0, round(len(cl) / 3.3, 1)))
                lines.append(f"[画面提示: 镜头{idx}对照 | 预计秒数: {st}s | 口播原词: {cl}]")
        return DerivedArtifact("short_video", "short_video_script.md", "text/markdown", "\n".join(lines) + "\n", {"estimated_duration_sec": round(tot, 1), "target_cpm_range": "180-220"})
    if t == "slides":
        sl_re = re.compile(r"^[-*>\s]+")
        blks = ["---\nmarp: true\n---\n", f"# {title}\n"] + [
            f"## {s['heading']}\n\n" + "\n".join(f"- {sl_re.sub('', p)[:120]}" for p in s["paragraphs"][:4])
            for s in secs[:12]
        ]
        return DerivedArtifact("slides", "presentation_slides.md", "text/markdown", "\n\n---\n\n".join(blks) + "\n", {"slides_count": min(13, len(secs) + 1)})
    if t == "academic_abstract":
        tir = build_transcreation_ir("\n\n".join(ps), title=title, ledger=ledger, domain_id="academic_paper")
        imrad = tir["imrad"]
        ev = ", ".join(f.raw_value for f in ledger.facts[:5]) if (ledger and ledger.facts) else ("; ".join(tir["metric_bullets"][:3]) or "[NEED: insert measured metrics]")
        abs_prose = f"{imrad['background']} {imrad['results']}"
        if imrad["conclusion"] not in abs_prose:
            abs_prose = f"{abs_prose} {imrad['conclusion']}".strip()
        body = (
            f"# {title} (Structured Abstract)\n\n"
            f"**Background:** {imrad['background']}\n"
            f"**Method:** {imrad['method']}\n"
            f"**Metrics Anchored:** {ev}\n"
            f"**Findings:** {imrad['results']}\n\n"
            f"```latex\n\\begin{{abstract}}\n{abs_prose}\n\\end{{abstract}}\n```\n"
        )
        return DerivedArtifact("academic_abstract", "academic_abstract.md", "text/markdown", body, {"facts_count": len(ledger.facts) if ledger else len(tir["metric_bullets"])})
    if t == "overseas_en":
        tir = build_transcreation_ir("\n\n".join(ps), title=title, ledger=ledger, domain_id="overseas_en_copy")
        gloss_lines = [f"- `{g['zh']}` -> **{g['en']}**" for g in tir["bilingual_glossary"]] or ["- Lock domain terms before localization."]
        proof_lines = [f"- {m}" for m in tir["metric_bullets"][:5]] or ["- [NEED: supply benchmark metric]"]
        out_en = [
            f"# {title} — Global English Adaptation",
            "",
            "## English Positioning & Value Proposition",
            f"- Core Thesis: {tir['thesis']}",
            "",
            "## Verified Metrics & Proof",
            *proof_lines,
            "",
            "## Terminology & Localization Glossary",
            *gloss_lines,
        ]
        for s in secs:
            if s["heading"] != "Overview":
                out_en.extend(["", f"## {s['heading']}"])
            out_en.extend(s["paragraphs"])
        return DerivedArtifact("overseas_en", "overseas_en.md", "text/markdown", "\n".join(out_en).rstrip() + "\n", {"glossary_terms": len(tir["bilingual_glossary"])})
    if t == "rebuttal_matrix":
        rows = [f"# {title} — Rebuttal Matrix", "", "| Reviewer Point | Author Action | Anchor |", "| --- | --- | --- |"] + [
            f"| R{i}: {s['heading'].replace('|', '/')[:48]} | {(s['paragraphs'][0] if s['paragraphs'] else 'Addressed').replace('|', '/')[:72]} | [Section/Table/Line] |"
            for i, s in enumerate(secs[:12], start=1)
        ]
        return DerivedArtifact("rebuttal_matrix", "rebuttal_matrix.md", "text/markdown", "\n".join(rows) + "\n", {"rows_count": min(12, len(secs))})
    if t == "ecommerce":
        hd = re.sub(r"\s+", "", title)[:10]
        evs = [f"- 已核对 [{f.fact_id}]: {f.raw_value} ({f.context[:48]})" for f in ledger.facts[:6]] if (ledger and ledger.facts) else ["- [NEED: 请补充真实文件数量与边界]"]
        pts = [re.sub(r"^[-*>\s]+", "", p) for s in secs for p in s["paragraphs"][:2]][:5]
        out = [
            f"# {title} (Grounded Listing)", "", "## 首图大字与锚点", f"- 主标题 (<=10字): {hd}",
            f"- 价格: {ledger.currencies[0] if ledger and ledger.currencies else '按实标价'}", "",
            "## 实测交付清单", *evs, "", "## 口语说明", *pts, "", "## 边界说明",
            "- 仅按清单内容交付，发出后请核对。",
        ]
        return DerivedArtifact("ecommerce", "ecommerce_listing.md", "text/markdown", "\n".join(out) + "\n", {"hero_headline": hd, "evidence_anchored_count": len(ledger.facts) if ledger else 0})
    bds = [f"# {title}", ""] + [ln for s in secs for ln in ([f"## {s['heading']}", ""] if s["heading"] != "Overview" else []) + [x for p in s["paragraphs"] for x in (p, "")]]
    return DerivedArtifact(t, f"{t}.md", "text/markdown", "\n".join(bds).rstrip() + "\n", {"title": title, "section_count": len(secs)})


__all__ = ["MODULE_MANIFEST", "render_markdown_view"]
