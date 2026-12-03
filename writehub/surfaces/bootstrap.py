"""Cold-start corpus bootstrap ('wh bootstrap') & GEPA local blueprint evolution ('wh evolve')."""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import time
from typing import Any, Callable, Dict, List, Optional

from ..kernel.contracts import SCHEMA_VERSION
from ..kernel.module_bus import invoke_capability, resolve_home_dir
from ..kernel.registry import get_domain, route_task
from ..kernel.store import WriteHubStore
from ..kernel.tokenizer import segment_zh_compounds

MODULE_MANIFEST = {
    "id": "bootstrap",
    "slot": "surface",
    "version": "4.0.0",
    "capabilities": ["surface:bootstrap_corpus", "surface:evolve_blueprints"],
    "uses_slots": [],
    "fallback": "manual_setup_only",
}

_CORPUS_EXTS = frozenset({".md", ".mdx", ".tex", ".typ", ".qmd", ".txt", ".rst"})
_SKIP_DIRS = frozenset({".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", ".superpowers"})


def bootstrap_from_corpus(
    corpus_dir: str | Path,
    *,
    domain_id: Optional[str] = None,
    store: Optional[WriteHubStore] = None,
    max_files: int = 80,
) -> Dict[str, Any]:
    root = Path(corpus_dir).resolve()
    if not root.is_dir():
        raise ValueError(f"Corpus directory not found: {corpus_dir}")
    st = store if store is not None else WriteHubStore()
    by_domain: Dict[str, List[str]] = {}
    files_scanned = 0
    for fp in sorted(root.rglob("*")):
        if files_scanned >= max_files:
            break
        if not fp.is_file() or fp.is_symlink() or fp.suffix.lower() not in _CORPUS_EXTS:
            continue
        if any(part in _SKIP_DIRS for part in fp.relative_to(root).parts[:-1]):
            continue
        try:
            txt = fp.read_text(encoding="utf-8-sig", errors="replace").strip()
        except OSError:
            continue
        if len(txt) < 24:
            continue
        files_scanned += 1
        dom = domain_id or str(route_task(txt[:1200] or fp.name)["domain_id"])
        by_domain.setdefault(dom, []).append(txt)

    voices_created = 0
    calibrations_created = 0
    memories_created = 0
    for dom, samples in sorted(by_domain.items()):
        vd_res = invoke_capability(
            "voice_dna:extract",
            {"samples": samples[:12], "profile_name": f"bootstrap_{dom}", "domain_id": dom},
            fallback_fn=lambda: None,
        )["result"]
        if isinstance(vd_res, dict) and (vd_res.get("profile_name") or vd_res.get("sentence_mean") is not None):
            st.save_voice_profile(
                name=f"bootstrap_{dom}",
                domain_id=dom,
                metrics=vd_res,
                sample_count=len(samples[:12]),
            )
            voices_created += 1

        cal_res = invoke_capability(
            "dynamic_rubric:induce_standard",
            {"exemplars": samples[:10], "domain_id": dom, "goal": "corpus_bootstrap"},
            fallback_fn=lambda: None,
        )["result"]
        if isinstance(cal_res, dict) and cal_res.get("spec_id"):
            st.save_calibration_spec(cal_res)
            calibrations_created += 1

        joined = "\n".join(samples[:10])
        terms = Counter(dict(segment_zh_compounds(joined)))
        en_terms = Counter(m.group(0) for m in re.finditer(r"\b[A-Z][A-Za-z0-9_-]{2,18}\b", joined))
        top_terms = [w for w, _ in terms.most_common(8)] + [w for w, _ in en_terms.most_common(6)]
        if top_terms:
            st.upsert_memory(
                slug=f"bootstrap-glossary-{dom}",
                kind="glossary",
                domain_id=dom,
                title=f"Bootstrapped Terms ({dom})",
                body=", ".join(dict.fromkeys(top_terms)),
                tags=["bootstrap", dom],
                trust_tier="observed",
            )
            memories_created += 1

    return {
        "schema_version": SCHEMA_VERSION,
        "ok": True,
        "corpus_dir": str(root),
        "files_scanned": files_scanned,
        "domains_detected": sorted(by_domain),
        "voices_created": voices_created,
        "calibrations_created": calibrations_created,
        "memories_created": memories_created,
    }


def evolve_local_blueprints(
    domain_id: str,
    *,
    home_dir: Optional[Path] = None,
    store: Optional[WriteHubStore] = None,
) -> Dict[str, Any]:
    prof = get_domain(domain_id)
    st = store if store is not None else WriteHubStore()
    out_dir = resolve_home_dir(home_dir) / "local" / "evolved"
    out_dir.mkdir(parents=True, exist_ok=True)

    learned = st.list_learned_rules(domain_id=prof.domain_id, min_tier="speculative", limit=24)
    voices = st.list_voice_profiles(domain_id=prof.domain_id, active_only=True, limit=2)
    memories = st.list_memories(domain_id=prof.domain_id, limit=12)

    curated_rules = [
        {
            "rule_key": r.get("rule_key"),
            "summary": r.get("summary"),
            "trust_tier": r.get("trust_tier", "speculative"),
            "occurrences": int(r.get("occurrences", 1) or 1),
        }
        for r in learned
        if int(r.get("occurrences", 1) or 1) >= 1
    ]
    payload = {
        "schema_version": "writehub-evolved-blueprint/v4",
        "domain_id": prof.domain_id,
        "family": prof.family,
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "curated_preferences": curated_rules,
        "active_voice_profile": (voices[0].get("name") or voices[0].get("profile_name")) if voices else None,
        "domain_memories_count": len(memories),
        "anti_checklist_guard": "Preserve author voice quirks and concrete stakes; never pad word count or fabricate anecdotes.",
    }
    payload["blueprint_sha256"] = hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
    target_file = out_dir / f"{prof.domain_id}.json"
    target_file.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {
        "ok": True,
        "domain_id": prof.domain_id,
        "evolved_path": str(target_file),
        "curated_preferences_count": len(curated_rules),
        "blueprint_sha256": payload["blueprint_sha256"],
    }


def register_bootstrap_cli(sub: Any, emit_fn: Callable[[Any, bool], None]) -> None:
    p_boot = sub.add_parser("bootstrap", help="Scan historical corpus into Voice-DNA, glossary & dynamic rubrics")
    p_boot.add_argument("corpus_dir", nargs="?", default=".")
    p_boot.add_argument("--domain", default=None)
    p_boot.add_argument("--max-files", type=int, default=80)
    p_boot.add_argument("--json", action="store_true")

    def _run_boot(a: argparse.Namespace) -> int:
        res = bootstrap_from_corpus(a.corpus_dir, domain_id=a.domain, max_files=a.max_files)
        emit_fn(res, a.json)
        return 0

    p_boot.set_defaults(func=_run_boot)

    p_ev = sub.add_parser("evolve", help="Curate verified preferences into local evolved domain blueprint")
    p_ev.add_argument("--domain", required=True)
    p_ev.add_argument("--json", action="store_true")

    def _run_ev(a: argparse.Namespace) -> int:
        res = evolve_local_blueprints(a.domain)
        emit_fn(res, a.json)
        return 0

    p_ev.set_defaults(func=_run_ev)


__all__ = ["MODULE_MANIFEST", "bootstrap_from_corpus", "evolve_local_blueprints", "register_bootstrap_cli"]
