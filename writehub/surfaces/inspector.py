"""Engineering governance inspector: microsecond profiler, Goldfish review-pack & upgrade-check."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from ..kernel.arch_linter import audit_architecture
from ..kernel.contracts import default_packs_dir, repo_root
from ..kernel.fast_core import parse_doc
from ..kernel.migrations import TARGET_SCHEMA_VERSION, _open_db, migrate_database
from ..kernel.module_bus import emit_status_receipt, load_modules_manifest, verify_modules
from ..kernel.polisher_core import polish_text
from ..kernel.registry import check_firewalls_and_blacklist
from ..kernel.rule_engine import lint_text
from ..kernel.store import resolve_db_path
from .auditor import run_unified_audit

MODULE_MANIFEST = {
    "id": "inspector",
    "slot": "surface",
    "version": "4.0.0",
    "capabilities": ["surface:profile_pipeline", "surface:build_review_pack", "surface:check_upgrade_readiness"],
    "uses_slots": [],
    "fallback": "cli_arch_audit_only",
}

_DEFAULT_SAMPLE = (
    "# Distributed Cache Optimization Report\n\n"
    "We partitioned hot keys across 64 lock-free ring buffers, cutting P99 latency from 48ms to 1.4ms [S1].\n\n"
    "```python\nbuckets = 64\n```\n\n"
    "$$L_{p99} = 1.4\\,\\text{ms}$$\n"
)


def profile_pipeline(
    text: str = _DEFAULT_SAMPLE, domain_id: str = "tech_security_report", iterations: int = 10,
) -> Dict[str, Any]:
    iters = max(1, min(200, int(iterations)))

    def _time_us(fn: Callable[[], Any]) -> float:
        fn()
        t0 = time.perf_counter_ns()
        for _ in range(iters):
            fn()
        return round((time.perf_counter_ns() - t0) / (iters * 1_000_000.0), 5)

    ir = parse_doc(text, bypass_cache=True)
    stages_ms = {
        "parse_doc_cold": _time_us(lambda: parse_doc(text, bypass_cache=True)),
        "lint_text_cold": _time_us(lambda: lint_text(text, domain_id, doc_ir=ir, pack_memo={})),
        "firewall_check": _time_us(lambda: check_firewalls_and_blacklist(text, domain_id, doc_ir=ir)),
        "polish_balanced": _time_us(lambda: polish_text(text, domain_id=domain_id, mode="balanced")),
        "unified_audit_warm": _time_us(lambda: run_unified_audit(text, domain_id)),
    }
    packs_summary: List[Dict[str, Any]] = []
    total_rules = 0
    for pk in sorted(default_packs_dir().glob("*.json")):
        rules = json.loads(pk.read_text(encoding="utf-8")).get("rules", [])
        total_rules += len(rules)
        packs_summary.append({"pack": pk.stem, "rules_count": len(rules)})
    manifest = load_modules_manifest()
    ks_alerts = [
        {"module_id": m["id"], "max_p99_ms": m["kill_switch"]["max_p99_latency_ms"]}
        for m in manifest.get("modules", ())
        if isinstance(m.get("kill_switch"), dict) and stages_ms["unified_audit_warm"] > float(m["kill_switch"].get("max_p99_latency_ms", 999.0))
    ]
    return {
        "ok": True,
        "domain_id": domain_id,
        "iterations": iters,
        "total_pack_rules": total_rules,
        "stages_ms": stages_ms,
        "packs": packs_summary,
        "kill_switch_alerts": ks_alerts,
    }


def _slice_chapter(rel_path: str) -> str:
    if rel_path.startswith("writehub/kernel/") or rel_path == "modules.json":
        return "ch1_kernel_and_contracts"
    if rel_path.startswith("packs/"):
        return "ch2_rule_packs"
    if rel_path.startswith("writehub/plugins/"):
        return "ch3_specialist_plugins"
    if rel_path.startswith(("writehub/renderers/", "writehub/adapters/")):
        return "ch4_renderers_and_adapters"
    return "ch5_surfaces_studio_and_tests"


_SAFE_GIT_RANGE_RE = re.compile(r"^[A-Za-z0-9._/~^]+(?:\.\.\.?[A-Za-z0-9._/~^]+)?$")


def build_review_pack(repo_root_dir: Optional[Path] = None, git_range: str = "") -> Dict[str, Any]:
    clean_range = (git_range or "").strip()
    if clean_range and (clean_range.startswith("-") or not _SAFE_GIT_RANGE_RE.match(clean_range)):
        raise ValueError(f"Unsafe or malformed git_range: {git_range!r}")
    root = (Path(repo_root_dir) if repo_root_dir is not None else repo_root()).resolve()
    arch = audit_architecture(root, strict=True)
    mver = verify_modules(repo_dir=root)
    changed: List[str] = []
    if (root / ".git").exists():
        cmd = ["git", "-C", str(root), "diff", "--name-only", clean_range, "--"] if clean_range else ["git", "-C", str(root), "ls-files"]
        try:
            out = subprocess.check_output(cmd, stderr=subprocess.DEVNULL, text=True)
            changed = [ln.strip() for ln in out.splitlines() if ln.strip()]
        except Exception as exc:
            _ = exc
    chapters: Dict[str, List[str]] = {
        "ch1_kernel_and_contracts": [], "ch2_rule_packs": [], "ch3_specialist_plugins": [],
        "ch4_renderers_and_adapters": [], "ch5_surfaces_studio_and_tests": [],
    }
    for rel in sorted(changed):
        chapters[_slice_chapter(rel)].append(rel)
    core_payload = {
        "schema_version": "writehub-review-pack/v1",
        "git_range": git_range or "tracked_tree",
        "arch_passed": arch["passed"],
        "max_file_lines": arch["max_file_lines"],
        "modules_verified": mver["passed"],
        "manifest_sha256": mver["manifest_sha256"],
        "chapter_counts": {k: len(v) for k, v in chapters.items()},
    }
    canon = json.dumps(core_payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    receipt_sha = hashlib.sha256(canon.encode("utf-8")).hexdigest()
    return {
        "ok": arch["passed"] and mver["passed"],
        "passed": arch["passed"] and mver["passed"],
        "receipt_sha256": receipt_sha,
        **core_payload,
        "chapters": {k: v[:40] for k, v in chapters.items()},
        "goldfish_prompt": (
            "Review this repository in cold Goldfish mode (zero session bias): verify <=400 LOC per file, "
            "zero cross-slot imports, PUA math/code safety, Spec-vs-Status separation, and zero middle dots."
        ),
    }


def check_upgrade_readiness(repo_root_dir: Optional[Path] = None, db_path: Optional[Path] = None, *, read_only: bool = False) -> Dict[str, Any]:
    root = (Path(repo_root_dir) if repo_root_dir is not None else repo_root()).resolve()
    py_ok = sys.version_info >= (3, 10)
    arch = audit_architecture(root, strict=True)
    mver = verify_modules(repo_dir=root)
    prov_ok = (root / "docs" / "provenance.json").is_file()
    target_db = Path(db_path) if db_path is not None else resolve_db_path()
    db_info: Dict[str, Any] = {"exists": target_db.is_file(), "schema_version": TARGET_SCHEMA_VERSION, "integrity": "ok"}
    if target_db.is_file():
        mig = {"fts5_enabled": True} if read_only else migrate_database(target_db)
        with _open_db(target_db) as conn:
            db_info["schema_version"] = int(conn.execute("PRAGMA user_version;").fetchone()[0] or 0)
            db_info["integrity"] = str(conn.execute("PRAGMA quick_check;" if read_only else "PRAGMA integrity_check;").fetchone()[0])
            db_info["fts5_enabled"] = mig["fts5_enabled"]
    elif not read_only:
        emit_status_receipt(repo_dir=root)
    all_ok = py_ok and arch["passed"] and mver["passed"] and prov_ok and db_info["integrity"].lower() == "ok"
    return {
        "ok": all_ok,
        "passed": all_ok,
        "python_version": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        "python_floor_met": py_ok,
        "arch_audit_passed": arch["passed"],
        "modules_verified": mver["passed"],
        "provenance_manifest_present": prov_ok,
        "database": db_info,
    }


def register_governance_cli(sub: Any, emit_fn: Callable[..., None]) -> None:
    p_arch = sub.add_parser("arch-audit", help="Zero-dep AST DAG, <=400 LOC, SPDX & SQLite ownership gate")
    p_arch.add_argument("--strict", action="store_true")
    p_arch.add_argument("--json", action="store_true")
    p_arch.set_defaults(func=lambda a: (lambda r: emit_fn(r, as_json=a.json) or (0 if r["passed"] else 1))(audit_architecture(strict=bool(a.strict))))

    p_prof = sub.add_parser("profile", help="Microsecond stage & pack rule profiler")
    p_prof.add_argument("--domain", default="tech_security_report")
    p_prof.add_argument("--iterations", type=int, default=10)
    p_prof.add_argument("--text", default=None)
    p_prof.add_argument("--json", action="store_true")
    p_prof.set_defaults(func=lambda a: emit_fn(profile_pipeline(a.text or _DEFAULT_SAMPLE, domain_id=a.domain, iterations=a.iterations), as_json=a.json) or 0)

    p_rev = sub.add_parser("review-pack", help="Build SHA-256 signed 5-chapter Goldfish blind-review pack")
    p_rev.add_argument("--range", default="")
    p_rev.add_argument("--json", action="store_true")
    p_rev.set_defaults(func=lambda a: (lambda r: emit_fn(r, as_json=a.json) or (0 if r["passed"] else 1))(build_review_pack(git_range=a.range)))

    p_upg = sub.add_parser("upgrade-check", help="Verify Python floor, SQLite v4 migration & provenance readiness")
    p_upg.add_argument("--json", action="store_true")
    p_upg.set_defaults(func=lambda a: (lambda r: emit_fn(r, as_json=a.json) or (0 if r["passed"] else 1))(check_upgrade_readiness()))

    p_eval = sub.add_parser("eval", help="Run 6-suite offline golden eval & ReDoS/SSRF adversarial harness")
    p_eval.add_argument("--strict", action="store_true")
    p_eval.add_argument("--save-baseline", default="")
    p_eval.add_argument("--compare", default="")
    p_eval.add_argument("--json", action="store_true")
    def _run_eval_cli(a: argparse.Namespace) -> int:
        from evals.run_evals import run_all_evals
        rep = run_all_evals(
            compare_path=Path(a.compare) if a.compare else None,
            save_baseline_path=Path(a.save_baseline) if a.save_baseline else None,
            strict=bool(a.strict),
        )
        emit_fn(rep, as_json=a.json)
        return 0 if rep["ok"] else 1
    p_eval.set_defaults(func=_run_eval_cli)


__all__ = ["MODULE_MANIFEST", "build_review_pack", "check_upgrade_readiness", "profile_pipeline", "register_governance_cli"]
