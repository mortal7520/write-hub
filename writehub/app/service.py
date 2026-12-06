"""Unified WriteHub v7.0 orchestration facade connecting core/, engines/ (real OSS) & craft/."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

from ..core.doc import parse_document
from ..core.manifest import is_module_enabled, verify_modules
from ..core.profiles import list_profiles, resolve_profile
from ..core.store import WriteHubStore
from ..craft.cite_check import verify_bibliography
from ..craft.cn_lint import audit_aigc_fp_risk, build_origin_proof_bundle, lint_cn_and_vertical
from ..craft.cn_polish import learn_from_diff, polish_text
from ..craft.derive_views import derive_markdown_views, render_svg_card
from ..craft.editorial import analyze_de_spin, evaluate_dfquad, run_editorial_playbook, run_hostile_review
from ..craft.epub3 import compile_epub3
from ..craft.fact_verify import audit_summary_disagreement, check_bound_prose_drift, compile_data_bound_prose, verify_claims
from ..craft.narrative import (
    audit_golden_three,
    build_revision_pages,
    build_rolling_arc_plan,
    check_pov_firewall,
    extract_lorebook,
    fdx_to_fountain,
    fountain_to_fdx,
)
from ..craft.redline_docx import build_docx, build_redline_docx
from ..craft.voice_span import audit_revision_integrity, audit_voice_drift, extract_voice_dna, reconcile_span_edits
from ..engines.capture_oss import capture_to_kb, clean_voice_dictation, parse_highlights
from ..engines.draftbox import prepare_draftbox
from ..engines.kb import build_closed_bundle, check_docs_drift, default_kb_dir, expand_human_anchors, expand_partials, ingest_note, lint_kb, query_kb, reindex_kb
from ..engines.lint_oss import run_english_oss_lint, run_harper_lint, run_vale_lint
from ..engines.media_gpu import build_av_timeline, pareto_rank_candidates, score_gpu_perplexity
from ..engines.publish_oss import compile_afterwriting, compile_marp, compile_typst, publish_wenyan_draft, render_wenyan
from ..engines.registry import probe_engines


class WriteHubService:
    """Single orchestration surface shared by CLI, HTTP (:5292) & 12-tool MCP server."""

    def __init__(self, *, store: Optional[WriteHubStore] = None, with_store: bool = True) -> None:
        if store is not None:
            self.store: Optional[WriteHubStore] = store
        elif with_store and is_module_enabled("core.store"):
            self.store = WriteHubStore()
        else:
            self.store = None

    def lint(self, text: str, domain_id: str = "everyday_bilingual", *, use_oss: bool = True, project_dir: Optional[Path] = None) -> Dict[str, Any]:
        ir = parse_document(text or "")
        prof = resolve_profile(domain_id)
        cn = lint_cn_and_vertical(text, domain_id, doc_ir=ir, project_dir=project_dir)
        findings = list(cn.get("findings") or ())
        oss_info: Dict[str, Any] = {"skipped": True}
        has_latin = int(ir.metrics.get("word_count") or 0) >= 3
        if use_oss:
            oss = run_english_oss_lint(
                text,
                use_harper=bool(has_latin and prof.get("use_harper")),
                use_vale=bool(has_latin and prof.get("use_vale")),
                use_autocorrect=True,
                use_rumdl=True,
                use_typos=has_latin,
                profile_id=prof["id"],
                project_dir=project_dir,
            )
            oss_info = {"status": oss["status"], "available": oss["available"], "engines": oss["engines"], "findings_count": oss["findings_count"]}
            findings.extend(oss.get("findings") or ())
        blocking = sum(1 for f in findings if f.get("severity") == "blocking")
        review = sum(1 for f in findings if f.get("severity") == "review_required")
        advisory = sum(1 for f in findings if f.get("severity") == "advisory")
        return {
            "ok": True,
            "profile_id": prof["id"],
            "domain_id": domain_id,
            "passed": blocking == 0 and review == 0,
            "blocking_count": blocking,
            "review_count": review,
            "advisory_count": advisory,
            "metrics": dict(ir.metrics),
            "oss_english": oss_info,
            "findings": findings,
        }

    def polish(self, text: str, domain_id: str = "everyday_bilingual", *, mode: str = "balanced", use_oss: bool = True, project_dir: Optional[Path] = None) -> Dict[str, Any]:
        return polish_text(text, domain_id=domain_id, mode=mode, use_oss=use_oss, project_dir=project_dir, store=self.store)

    def audit(
        self,
        text: str,
        domain_id: str = "everyday_bilingual",
        *,
        evidence_text: str = "",
        bib_text: str = "",
        custom_bib_index: Optional[Sequence[Mapping[str, Any]]] = None,
        use_oss: bool = False,
        project_dir: Optional[Path] = None,
    ) -> Dict[str, Any]:
        lint_rep = self.lint(text, domain_id, use_oss=use_oss, project_dir=project_dir)
        fact_rep = verify_claims(text, evidence_text, store=self.store) if evidence_text.strip() else None
        cite_rep = verify_bibliography(bib_text, custom_index=custom_bib_index) if bib_text.strip() else None
        prof = resolve_profile(domain_id)
        aigc_rep = audit_aigc_fp_risk(text) if "aigc_fp" in (prof.get("cn_gates") or ()) else None

        passed = bool(lint_rep["passed"])
        if fact_rep is not None and not fact_rep["passed"]:
            passed = False
        if cite_rep is not None and not cite_rep["passed"]:
            passed = False

        if self.store is not None:
            self.store.record_audit_run(domain_id, passed, lint_rep["blocking_count"], {"findings": len(lint_rep["findings"])})

        return {
            "ok": True,
            "passed": passed,
            "domain_id": domain_id,
            "profile_id": prof["id"],
            "lint": lint_rep,
            "fact_verify": fact_rep,
            "cite_check": cite_rep,
            "aigc_fp_risk": aigc_rep,
        }

    def fact(self, action: str, **kw: Any) -> Dict[str, Any]:
        if not is_module_enabled("craft.fact_verify") and action != "cite":
            return {"ok": True, "status": "module_detached", "module": "craft.fact_verify"}
        act = (action or "verify").strip().lower()
        if act == "verify":
            ev_txt = kw.get("evidence_text", "")
            kb = Path(kw["kb_dir"]) if kw.get("kb_dir") else (default_kb_dir() if not str(ev_txt).strip() else None)
            return verify_claims(kw.get("text", ""), ev_txt, kb_dir=kb, store=self.store, scope_keywords=kw.get("scope_keywords") or ())
        if act == "cite":
            return verify_bibliography(kw.get("bib_text", ""), custom_index=kw.get("custom_index"))
        if act == "bind":
            return compile_data_bound_prose(kw.get("text", ""), base_dir=Path(kw["base_dir"]), strict=bool(kw.get("strict", True)))
        if act == "drift":
            return check_bound_prose_drift(kw.get("rendered_text", ""), kw.get("bindings") or (), base_dir=Path(kw["base_dir"]))
        if act == "disagreement":
            return audit_summary_disagreement(kw.get("source_text", ""), kw.get("summaries") or ())
        raise ValueError(f"Unknown fact action: {action}")

    def editorial(self, action: str, **kw: Any) -> Dict[str, Any]:
        if not is_module_enabled("craft.editorial"):
            return {"ok": True, "status": "module_detached", "module": "craft.editorial"}
        act = (action or "playbook").strip().lower()
        if act == "playbook":
            return run_editorial_playbook(kw.get("text", ""), kw.get("playbook", "amazon_prfaq"), spec=kw.get("spec"))
        if act == "de_spin":
            return analyze_de_spin(kw.get("text", ""))
        if act == "dfquad":
            return evaluate_dfquad(kw.get("nodes") or (), kw.get("edges") or (), iterations=int(kw.get("iterations", 8)))
        if act == "hostile":
            return run_hostile_review(kw.get("text", ""), persona=kw.get("persona", "reviewer2"))
        raise ValueError(f"Unknown editorial action: {action}")

    def narrative(self, action: str, **kw: Any) -> Dict[str, Any]:
        if not is_module_enabled("craft.narrative"):
            return {"ok": True, "status": "module_detached", "module": "craft.narrative"}
        act = (action or "golden3").strip().lower()
        if act == "golden3":
            return audit_golden_three(kw.get("chapters") or (), platform=kw.get("platform", "qidian"))
        if act == "lorebook":
            return extract_lorebook(kw.get("chapters") or ())
        if act == "pov_firewall":
            return check_pov_firewall(kw.get("text", ""), pov_character=kw.get("pov_character", ""), chapter_num=int(kw.get("chapter_num", 1)), secrets=kw.get("secrets") or ())
        if act == "arc_plan":
            return build_rolling_arc_plan(int(kw.get("current_chapter", 1)), arc_length=int(kw.get("arc_length", 12)), active_threads=kw.get("active_threads") or ())
        if act == "fountain_to_fdx":
            return fountain_to_fdx(kw.get("text", ""), title=kw.get("title", "Untitled Script"), out_path=Path(kw["out_path"]) if kw.get("out_path") else None)
        if act == "fdx_to_fountain":
            return fdx_to_fountain(kw.get("fdx_xml", ""))
        if act == "revision_pages":
            return build_revision_pages(kw.get("before", ""), kw.get("after", ""), color=kw.get("color", "Blue"))
        raise ValueError(f"Unknown narrative action: {action}")

    def publish(self, fmt: str, text: str, **kw: Any) -> Dict[str, Any]:
        f = (fmt or "typst_pdf").strip().lower()
        out_p = Path(kw["out_path"]) if kw.get("out_path") else None
        if f in ("typst", "typst_pdf", "typst_svg"):
            return compile_typst(text, title=kw.get("title", "Document"), fmt="svg" if f == "typst_svg" else "pdf", template=kw.get("template", "default"), bib_text=kw.get("bib_text", ""), out_path=out_p, raw_typst=bool(kw.get("raw_typst", False)))
        if f in ("marp_html", "marp_pptx", "marp_pdf", "marp_notes", "marp_png", "marp"):
            mf = f.split("_", 1)[1] if "_" in f else "html"
            return compile_marp(text, fmt=mf, theme=kw.get("theme", "default"), title=kw.get("title", ""), author=kw.get("author", ""), out_path=out_p)
        if f in ("wenyan", "wechat"):
            return render_wenyan(text, theme=kw.get("theme", "default"), highlight=kw.get("highlight", "github"), title=kw.get("title", ""), cover=kw.get("cover", ""))
        if f == "wenyan_publish":
            return publish_wenyan_draft(Path(kw["markdown_file"]), theme=kw.get("theme", "default"), confirm_draftbox=bool(kw.get("confirm_draftbox", False)))
        if f == "afterwriting":
            return compile_afterwriting(text, out_pdf=out_p)
        if f == "docx":
            return build_docx(text, title=kw.get("title", "Document"), style=kw.get("style", "memo"), out_path=out_p)
        if f == "redline_docx":
            return build_redline_docx(text, revised_text=kw.get("revised_text"), edits=kw.get("edits") or (), comments=kw.get("comments") or (), author=kw.get("author", "WriteHub Editor"), out_path=out_p)
        if f == "epub3":
            return compile_epub3(text, title=kw.get("title", "Untitled Book"), author=kw.get("author", "Author"), language=kw.get("language", "zh-CN"), chapters=kw.get("chapters"), out_path=out_p)
        if f == "origin_proof":
            trail = self.store.get_trail(kw.get("doc_id", "doc")) if self.store else ()
            return build_origin_proof_bundle(kw.get("doc_id", "doc"), text, trail_events=kw.get("trail_events") or trail, snapshots=kw.get("snapshots") or (), source_notes=kw.get("source_notes") or (), out_zip=out_p)
        if f == "views":
            return derive_markdown_views(text, title=kw.get("title", "Update"), views=kw.get("views") or ("x_thread", "xiaohongshu", "exec_tldr", "release_notes"))
        if f == "svg_card":
            return render_svg_card(kw.get("title", "Card"), text, footer=kw.get("footer", "WriteHub v7.0"), ratio=kw.get("ratio", "3:4"), out_path=out_p)
        raise ValueError(f"Unsupported publish format: {fmt}")

    def voice_dna(self, samples: Sequence[str] | str, *, profile_name: str = "custom", draft_text: str = "") -> Dict[str, Any]:
        dna = extract_voice_dna(samples, profile_name=profile_name)
        if draft_text.strip():
            return {"ok": True, "reference": dna, "audit": audit_voice_drift(draft_text, dna)}
        return dna

    def span_edits(self, source_text: str, edits: Sequence[Mapping[str, Any]], *, raise_on_conflict: bool = True) -> Dict[str, Any]:
        return reconcile_span_edits(source_text, edits, raise_on_conflict=raise_on_conflict)

    def revision_guard(self, before_text: str, after_text: str, *, max_bloat_ratio: float = 1.35) -> Dict[str, Any]:
        return audit_revision_integrity(before_text, after_text, max_bloat_ratio=max_bloat_ratio)

    def capture(self, source: str, *, kb_dir: Optional[Path] = None, kind: str = "auto", title: str = "", tags: Sequence[str] = (), source_url: str = "", allow_live_tools: bool = False) -> Dict[str, Any]:
        return capture_to_kb(source, kb_dir or default_kb_dir(), kind=kind, title=title, tags=tags, source_url=source_url, allow_live_tools=allow_live_tools, store=self.store)

    def kb(self, action: str, **kw: Any) -> Dict[str, Any]:
        kb_d = Path(kw["kb_dir"]) if kw.get("kb_dir") else default_kb_dir()
        act = (action or "query").strip().lower()
        if act == "query":
            return query_kb(kb_d, kw.get("query", ""), limit=int(kw.get("limit", 6)), store=self.store)
        if act == "ingest":
            return ingest_note(kb_d, title=kw.get("title", "Note"), content=kw.get("content", ""), source_url=kw.get("source_url", ""), tags=kw.get("tags") or (), store=self.store)
        if act == "reindex":
            if self.store is None:
                return {"ok": False, "error": "Store disabled"}
            return reindex_kb(kb_d, self.store)
        if act == "lint":
            return lint_kb(kb_d)
        if act == "expand":
            return expand_partials(kw.get("text", ""), kb_d)
        if act == "anchors":
            return expand_human_anchors(kw.get("anchors_markdown", ""), kb_d, store=self.store)
        if act == "bundle":
            return build_closed_bundle(kb_d, kw.get("rel_paths") or ())
        if act == "drift":
            return check_docs_drift(Path(kw.get("repo_dir") or kb_d), glossary_pairs=kw.get("glossary_pairs") or ())
        raise ValueError(f"Unknown kb action: {action}")

    def draftbox(self, title: str, text: str, **kw: Any) -> Dict[str, Any]:
        return prepare_draftbox(
            title,
            text,
            target=kw.get("target", "wechat_clipboard"),
            out_dir=Path(kw["out_dir"]) if kw.get("out_dir") else None,
            recipient=kw.get("recipient", ""),
            subject=kw.get("subject", ""),
            wechat_theme=kw.get("wechat_theme", "default"),
            tags=kw.get("tags") or (),
            execute_local=bool(kw.get("execute_local", False)),
        )

    def gpu(self, action: str, **kw: Any) -> Dict[str, Any]:
        if not is_module_enabled("engines.media_gpu"):
            return {"ok": True, "status": "module_detached", "module": "engines.media_gpu"}
        act = (action or "perplexity").strip().lower()
        if act == "perplexity":
            return score_gpu_perplexity(kw.get("text", ""), server_url=kw.get("server_url", ""), model_path=kw.get("model_path", ""))
        if act == "pareto":
            dom = kw.get("domain_id", "everyday_bilingual")
            return pareto_rank_candidates(kw.get("candidates") or (), evidence_text=kw.get("evidence_text", ""), reference_voice=kw.get("reference_voice", ""), lint_fn=lambda t: self.lint(t, dom, use_oss=False))
        if act == "av_timeline":
            return build_av_timeline(kw.get("text", ""), title=kw.get("title", "Segment"), out_dir=Path(kw["out_dir"]) if kw.get("out_dir") else None, execute_ffmpeg=bool(kw.get("execute_ffmpeg", False)))
        raise ValueError(f"Unknown gpu action: {action}")

    def manuscript_audit(self, root_dir: Path, domain_id: str = "technical_doc") -> Dict[str, Any]:
        root = Path(root_dir).resolve()
        skip = {".git", "__pycache__", "node_modules", ".venv", "build", "dist", "build_wheel_check", ".superpowers"}
        files = [fp for fp in sorted(root.rglob("*.md")) if not (set(fp.relative_to(root).parts[:-1]) & skip)]
        per_file: List[Dict[str, Any]] = []
        blocking = 0
        for fp in files[:80]:
            rep = self.lint(fp.read_text(encoding="utf-8", errors="replace"), domain_id, use_oss=False)
            blocking += rep["blocking_count"]
            per_file.append({"file": fp.relative_to(root).as_posix(), "passed": rep["passed"], "blocking": rep["blocking_count"], "findings": len(rep["findings"])})
        return {"ok": True, "passed": blocking == 0, "files_checked": len(per_file), "blocking_total": blocking, "files": per_file}

    def bench(self, iterations: int = 60) -> Dict[str, Any]:
        sample = "# Latency Report\n\nRoot cause was bucket contention at 12,000 QPS. Moving hot keys cut P99 from 48ms to 2.4ms.\n"
        t0 = time.perf_counter()
        n = max(1, int(iterations))
        for _ in range(n):
            self.lint(sample, "tech_security_report", use_oss=False)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return {"ok": True, "passed": (elapsed_ms / n) < 10.0, "iterations": n, "total_ms": round(elapsed_ms, 2), "ms_per_doc": round(elapsed_ms / n, 4)}

    def doctor(self) -> Dict[str, Any]:
        mods = verify_modules()
        oss = probe_engines()
        return {"ok": mods["passed"], "version": "7.0.0", "modules": mods, "oss_engines": oss, "profiles_count": len(list_profiles())}

    def learn_diff(self, before: str, after: str, *, domain_id: str = "general", rationale: str = "") -> Dict[str, Any]:
        return learn_from_diff(before, after, domain_id=domain_id, rationale=rationale, store=self.store)

    def harper(self, text: str, dialect: str = "us") -> Dict[str, Any]:
        return run_harper_lint(text, dialect=dialect)

    def vale(self, text: str) -> Dict[str, Any]:
        return run_vale_lint(text)


__all__ = ["WriteHubService", "clean_voice_dictation", "parse_highlights"]
