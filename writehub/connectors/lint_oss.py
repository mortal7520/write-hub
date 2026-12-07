"""Deep OSS linting & autofix: Harper v3.3 (+autofix), Vale v3.30 (8 packs incl. ai-tells/Readability/Microsoft/RedHat), Lychee v0.24, AutoCorrect, rumdl & typos."""

from __future__ import annotations

import concurrent.futures
import copy
import hashlib
import json
import os
import re
import subprocess
import tempfile
import threading
from collections import OrderedDict
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from ..kernel.manifest import get_slot_provider, is_module_enabled, load_local_resources, resolve_home_dir
from .convert_oss import run_lychee_check
from .registry import find_binary, run_subprocess, validate_safe_token

_OSS_LINT_CACHE: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()
_OSS_LINT_CACHE_LOCK = threading.Lock()
_OSS_LINT_CACHE_SIZE = 64

_HARPER_REPL_RE = re.compile(r'^Replace with:\s*[“"](.+)[”"]$')
_SAFE_EXT_RE = re.compile(r"^\.[A-Za-z0-9]{1,10}$")


def _safe_ext(ext: str, default: str = ".md") -> str:
    s = (ext or default).strip()
    return s if _SAFE_EXT_RE.match(s) else default
_VALE_PROFILE_STYLES: Dict[str, Tuple[str, ...]] = {
    "academic": ("Vale", "proselint", "Google", "Readability", "ai-tells"),
    "technical_doc": ("Vale", "Google", "Microsoft", "RedHat", "Readability", "ai-tells"),
    "launch_marketing": ("Vale", "Google", "write-good", "alex", "Readability", "ai-tells"),
    "business_memo": ("Vale", "Google", "Microsoft", "write-good", "ai-tells"),
    "editorial_wechat": ("Vale", "proselint", "write-good", "Readability", "ai-tells"),
}


def _resolve_harper_dict(project_dir: Optional[Path] = None) -> Optional[Path]:
    cands = ([Path(project_dir) / ".harper-dictionary.txt"] if project_dir else []) + [resolve_home_dir() / "local" / ".harper-dictionary.txt"]
    return next((fp for fp in cands if fp.is_file()), None)


def _resolve_vale_styles_dir(config_path: Optional[Path] = None) -> Tuple[Optional[Path], Optional[Path]]:
    cfg = Path(config_path) if config_path and Path(config_path).is_file() else None
    if cfg is None:
        hints = load_local_resources()
        if hints.get("vale_config") and Path(str(hints["vale_config"])).is_file():
            cfg = Path(str(hints["vale_config"]))
        else:
            cand = resolve_home_dir() / "local" / "vale" / ".vale.ini"
            cfg = cand if cand.is_file() else None
    styles_dir = (cfg.parent / "styles") if cfg and (cfg.parent / "styles").is_dir() else None
    return cfg, styles_dir


def run_harper_lint(
    text: str,
    *,
    dialect: str = "us",
    ext: str = ".md",
    project_dir: Optional[Path] = None,
    weirpacks: Sequence[str] = (),
    only: str = "",
    ignore: str = "",
) -> Dict[str, Any]:
    """Run Automattic/harper (Rust, Apache-2.0) with dialect, user-dict, weirpacks & rule filters."""
    if not is_module_enabled("connectors.lint_oss") or get_slot_provider("english_grammar") == "disabled":
        return {"ok": True, "status": "detached", "engine": "harper-cli", "available": False, "findings_count": 0, "findings": []}
    exe = find_binary("harper-cli")
    if not exe:
        return {"ok": False, "status": "unavailable", "engine": "harper-cli", "available": False, "findings_count": 0, "findings": [], "error": "harper-cli not installed"}

    suffix = _safe_ext(ext)
    with tempfile.TemporaryDirectory() as tmp:
        fp = Path(tmp) / f"doc{suffix}"
        fp.write_text(text or "", encoding="utf-8", newline="")
        safe_dialect = validate_safe_token(dialect, default="us")
        cmd = [exe, "lint", "--format", "json", "--dialect", safe_dialect, "--quiet"]
        if (ud := _resolve_harper_dict(project_dir)):
            cmd.extend(["--user-dict-path", str(ud)])
        for wp in weirpacks:
            if Path(wp).is_file():
                cmd.extend(["--weirpacks", str(wp)])
        if only:
            cmd.extend(["--only", validate_safe_token(only)])
        if ignore:
            cmd.extend(["--ignore", validate_safe_token(ignore)])
        cmd.append(str(fp))
        res = run_subprocess(cmd, timeout_sec=20.0)
        if res["status"] == "timeout":
            return {"ok": False, "status": "timeout", "engine": "harper-cli", "available": True, "findings_count": 0, "findings": [], "error": res["stderr"]}
        findings: List[Dict[str, Any]] = []
        raw = res["stdout"].strip()
        if not raw and res["returncode"] != 0:
            return {"ok": False, "status": "error", "engine": "harper-cli", "available": True, "findings_count": 0, "findings": [], "error": res["stderr"].strip()[:300]}
        if raw:
            try:
                parsed = json.loads(raw)
                for it in (parsed if isinstance(parsed, list) else [parsed]):
                    if isinstance(it, Mapping) and isinstance(it.get("lints"), list):
                        for lnt in it["lints"]:
                            if isinstance(lnt, Mapping):
                                sp = lnt.get("span") if isinstance(lnt.get("span"), Mapping) else {}
                                findings.append({
                                    "engine": "harper",
                                    "rule": str(lnt.get("rule") or lnt.get("kind") or lnt.get("lint_kind") or "Grammar"),
                                    "severity": "review_required",
                                    "line": int(lnt.get("line") or sp.get("start_line") or 1),
                                    "column": int(lnt.get("column") or 1),
                                    "char_start": sp.get("char_start"),
                                    "char_end": sp.get("char_end"),
                                    "match": str(lnt.get("matched_text") or "")[:80],
                                    "message": str(lnt.get("message") or ""),
                                    "suggestions": list(lnt.get("suggestions") or ())[:4],
                                })
            except ValueError:
                return {"ok": False, "status": "error", "engine": "harper-cli", "available": True, "findings_count": 0, "findings": [], "error": raw[:300]}
        return {"ok": True, "status": "ok", "engine": "harper-cli", "upstream": "Automattic/harper", "license": "Apache-2.0", "available": True, "findings_count": len(findings), "findings": findings}


def run_vale_lint(
    text: str,
    *,
    ext: str = ".md",
    profile_id: str = "",
    config_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Run errata-ai/vale (Go, MIT) with profile-scoped BasedOnStyles & WriteHub Vocab across .md/.typ/.tex/.html."""
    if not is_module_enabled("connectors.lint_oss") or get_slot_provider("english_style") == "disabled":
        return {"ok": True, "status": "detached", "engine": "vale", "available": False, "findings_count": 0, "findings": []}
    exe = find_binary("vale")
    if not exe:
        return {"ok": False, "status": "unavailable", "engine": "vale", "available": False, "findings_count": 0, "findings": [], "error": "vale not installed"}

    base_cfg, styles_dir = _resolve_vale_styles_dir(config_path)
    suffix = _safe_ext(ext)
    with tempfile.TemporaryDirectory() as tmp:
        fp = Path(tmp) / f"doc{suffix}"
        fp.write_text(text or "", encoding="utf-8", newline="")
        eff_cfg = base_cfg
        active_styles = "default"
        if styles_dir is not None and profile_id in _VALE_PROFILE_STYLES:
            avail_names = {p.name for p in styles_dir.iterdir() if p.is_dir()} | {"Vale"}
            chosen = [s for s in _VALE_PROFILE_STYLES[profile_id] if s in avail_names] or ["Vale"]
            active_styles = ", ".join(chosen)
            dyn = Path(tmp) / ".vale.ini"
            vocab_ok = (styles_dir / "config" / "vocabularies" / "WriteHub").is_dir()
            lines = [f"StylesPath = {styles_dir.as_posix()}", "MinAlertLevel = suggestion"]
            if vocab_ok:
                lines.append("Vocab = WriteHub")
            lines.extend(["", f"[*{suffix}]", f"BasedOnStyles = {active_styles}"])
            dyn.write_text("\n".join(lines) + "\n", encoding="utf-8")
            eff_cfg = dyn
        elif eff_cfg is None:
            dyn = Path(tmp) / ".vale.ini"
            dyn.write_text(f"MinAlertLevel = suggestion\n\n[*{suffix}]\nBasedOnStyles = Vale\n", encoding="utf-8")
            eff_cfg = dyn
        cmd = [exe, "--output=JSON", "--no-exit"]
        if eff_cfg is not None:
            cmd.extend(["--config", str(eff_cfg)])
        cmd.append(str(fp))
        res = run_subprocess(cmd, timeout_sec=25.0)
        if res["status"] == "timeout":
            return {"ok": False, "status": "timeout", "engine": "vale", "available": True, "findings_count": 0, "findings": [], "error": res["stderr"]}
        findings: List[Dict[str, Any]] = []
        raw = res["stdout"].strip()
        if not raw and res["returncode"] != 0:
            return {"ok": False, "status": "error", "engine": "vale", "available": True, "findings_count": 0, "findings": [], "error": res["stderr"].strip()[:300]}
        if raw:
            try:
                data = json.loads(raw)
                if isinstance(data, Mapping):
                    for arr in data.values():
                        for it in (arr if isinstance(arr, list) else ()):
                            if not isinstance(it, Mapping):
                                continue
                            vsev = str(it.get("Severity") or "suggestion").lower()
                            sev = "blocking" if vsev == "error" else ("review_required" if vsev == "warning" else "advisory")
                            findings.append({"engine": "vale", "rule": str(it.get("Check") or ""), "severity": sev, "line": int(it.get("Line") or 1), "match": str(it.get("Match") or ""), "message": str(it.get("Message") or "")})
            except ValueError:
                return {"ok": False, "status": "error", "engine": "vale", "available": True, "findings_count": 0, "findings": [], "error": (res["stderr"] or raw)[:300]}
        return {"ok": True, "status": "ok", "engine": "vale", "upstream": "errata-ai/vale", "license": "MIT", "available": True, "profile_styles": active_styles, "findings_count": len(findings), "findings": findings}


def run_autocorrect_lint(text: str, *, ext: str = ".md") -> Dict[str, Any]:
    """Run huacnlee/autocorrect (Rust, MIT) AST-aware CJK-English typography linter via zero-disk stdin."""
    if not is_module_enabled("connectors.lint_oss") or get_slot_provider("cjk_formatter") in ("disabled", "stdlib-fallback"):
        return {"ok": True, "status": "detached", "engine": "autocorrect", "available": False, "findings_count": 0, "findings": []}
    exe = find_binary("autocorrect")
    if not exe:
        return {"ok": False, "status": "unavailable", "engine": "autocorrect", "available": False, "findings_count": 0, "findings": [], "error": "autocorrect not installed"}
    ftype = validate_safe_token(_safe_ext(ext).lstrip("."), default="md")
    res = run_subprocess([exe, "--lint", "--stdin", "--type", ftype, "--format", "json"], stdin_text=text or "", timeout_sec=15.0)
    findings: List[Dict[str, Any]] = []
    raw = res["stdout"].strip()
    if raw:
        try:
            data = json.loads(raw)
            for msg in (data.get("messages") or ()):
                for ln in (msg.get("lines") or ()):
                    findings.append({"engine": "autocorrect", "rule": "cjk-typography", "severity": "advisory", "line": int(ln.get("l") or 1), "match": str(ln.get("old") or "")[:80], "message": f"Suggest: {str(ln.get('new') or '')[:80]}"})
        except ValueError:
            return {"ok": False, "status": "error", "engine": "autocorrect", "available": True, "findings_count": 0, "findings": [], "error": raw[:300]}
    return {"ok": True, "status": "ok", "engine": "autocorrect", "upstream": "huacnlee/autocorrect", "license": "MIT", "available": True, "findings_count": len(findings), "findings": findings}


def run_autocorrect_fix(text: str, *, file_type: str = "md") -> Dict[str, Any]:
    """Format CJK-English spacing & punctuation via Rust huacnlee/autocorrect (--stdin)."""
    if not is_module_enabled("connectors.lint_oss") or get_slot_provider("cjk_formatter") in ("disabled", "stdlib-fallback"):
        return {"ok": False, "status": "detached", "text": text}
    exe = find_binary("autocorrect")
    if not exe:
        return {"ok": False, "status": "unavailable", "text": text}
    res = run_subprocess([exe, "--stdin", "--type", validate_safe_token(file_type, default="md")], stdin_text=text or "", timeout_sec=15.0)
    if res["status"] != "ok":
        return {"ok": False, "status": res["status"], "text": text, "error": res["stderr"][:200]}
    fixed = res["stdout"].lstrip("\ufeff")
    if not (text or "").endswith("\n") and fixed.endswith("\n"):
        fixed = fixed[:-1]
    return {"ok": True, "status": "ok", "engine": "autocorrect", "text": fixed, "changed": fixed != (text or "")}


def run_rumdl_lint(text: str) -> Dict[str, Any]:
    """Run rvben/rumdl (Rust, MIT) 60+ rule AST Markdown structural linter."""
    if not is_module_enabled("connectors.lint_oss") or get_slot_provider("markdown_linter") == "disabled":
        return {"ok": True, "status": "detached", "engine": "rumdl", "available": False, "findings_count": 0, "findings": []}
    exe = find_binary("rumdl")
    if not exe:
        return {"ok": False, "status": "unavailable", "engine": "rumdl", "available": False, "findings_count": 0, "findings": [], "error": "rumdl not installed"}
    with tempfile.TemporaryDirectory() as tmp:
        fp = Path(tmp) / "doc.md"
        fp.write_text(text or "", encoding="utf-8", newline="")
        res = run_subprocess([exe, "check", "--no-cache", "--output-format", "json", str(fp)], cwd=Path(tmp), timeout_sec=15.0)
        findings: List[Dict[str, Any]] = []
        raw = res["stdout"].strip()
        if raw:
            try:
                arr = json.loads(raw)
                for it in (arr if isinstance(arr, list) else ()):
                    if isinstance(it, Mapping):
                        findings.append({"engine": "rumdl", "rule": str(it.get("rule") or "MD"), "severity": "advisory", "line": int(it.get("line") or 1), "message": str(it.get("message") or ""), "fixable": bool(it.get("fixable"))})
            except ValueError:
                return {"ok": False, "status": "error", "engine": "rumdl", "available": True, "findings_count": 0, "findings": [], "error": raw[:300]}
        return {"ok": True, "status": "ok", "engine": "rumdl", "upstream": "rvben/rumdl", "license": "MIT", "available": True, "findings_count": len(findings), "findings": findings}


def run_rumdl_fix(text: str) -> Dict[str, Any]:
    """Auto-fix Markdown structural issues via Rust rvben/rumdl fmt."""
    if not is_module_enabled("connectors.lint_oss") or get_slot_provider("markdown_linter") == "disabled":
        return {"ok": False, "status": "detached", "text": text}
    exe = find_binary("rumdl")
    if not exe:
        return {"ok": False, "status": "unavailable", "text": text}
    with tempfile.TemporaryDirectory() as tmp:
        fp = Path(tmp) / "doc.md"
        fp.write_text(text or "", encoding="utf-8", newline="")
        res = run_subprocess([exe, "fmt", "--no-cache", str(fp)], cwd=Path(tmp), timeout_sec=15.0)
        if res["status"] != "ok":
            return {"ok": False, "status": res["status"], "engine": "rumdl", "text": text, "changed": False, "error": (res["stderr"] or res["stdout"]).strip()[:200]}
        with fp.open("r", encoding="utf-8", newline="") as fh:
            fixed = fh.read()
        if not (text or "").endswith("\n") and fixed.endswith("\n"):
            fixed = fixed[:-1]
        return {"ok": True, "status": "ok", "engine": "rumdl", "text": fixed, "changed": fixed != (text or "")}


def run_typos_lint(text: str, *, ext: str = ".md") -> Dict[str, Any]:
    """Run crate-ci/typos (Rust, MIT/Apache-2.0) zero-false-positive code & prose spell checker."""
    if not is_module_enabled("connectors.lint_oss") or get_slot_provider("typo_checker") == "disabled":
        return {"ok": True, "status": "detached", "engine": "typos", "available": False, "findings_count": 0, "findings": []}
    exe = find_binary("typos")
    if not exe:
        return {"ok": False, "status": "unavailable", "engine": "typos", "available": False, "findings_count": 0, "findings": [], "error": "typos not installed"}
    with tempfile.TemporaryDirectory() as tmp:
        fp = Path(tmp) / f"doc{_safe_ext(ext)}"
        fp.write_text(text or "", encoding="utf-8", newline="")
        res = run_subprocess([exe, "--format", "json", str(fp)], timeout_sec=15.0)
        findings: List[Dict[str, Any]] = []
        for ln in res["stdout"].splitlines():
            st = ln.strip()
            if not st:
                continue
            try:
                it = json.loads(st)
                if it.get("type") == "typo":
                    corrs = list(it.get("corrections") or ())
                    findings.append({"engine": "typos", "rule": "typo", "severity": "review_required", "line": int(it.get("line_num") or 1), "match": str(it.get("typo") or ""), "message": f"Typo '{it.get('typo')}' -> {', '.join(corrs[:3])}"})
            except ValueError:
                continue
        return {"ok": True, "status": "ok", "engine": "typos", "upstream": "crate-ci/typos", "license": "MIT OR Apache-2.0", "available": True, "findings_count": len(findings), "findings": findings}


def run_typos_fix(text: str, *, ext: str = ".md") -> Dict[str, Any]:
    """Auto-fix high-confidence typos via Rust crate-ci/typos --write-changes."""
    if not is_module_enabled("connectors.lint_oss") or get_slot_provider("typo_checker") == "disabled":
        return {"ok": False, "status": "detached", "text": text}
    exe = find_binary("typos")
    if not exe:
        return {"ok": False, "status": "unavailable", "text": text}
    with tempfile.TemporaryDirectory() as tmp:
        fp = Path(tmp) / f"doc{_safe_ext(ext)}"
        fp.write_text(text or "", encoding="utf-8", newline="")
        res = run_subprocess([exe, "--write-changes", str(fp)], timeout_sec=15.0)
        if res["status"] not in ("ok",) and res.get("returncode") not in (0, 2):
            return {"ok": False, "status": res["status"], "engine": "typos", "text": text, "changed": False, "error": (res["stderr"] or res["stdout"]).strip()[:200]}
        with fp.open("r", encoding="utf-8", newline="") as fh:
            fixed = fh.read()
        return {"ok": True, "status": "ok", "engine": "typos", "text": fixed, "changed": fixed != (text or "")}


def run_english_oss_lint(
    text: str,
    *,
    use_harper: bool = True,
    use_vale: bool = True,
    use_autocorrect: bool = True,
    use_rumdl: bool = True,
    use_typos: bool = True,
    profile_id: str = "",
    dialect: str = "us",
    ext: str = ".md",
    project_dir: Optional[Path] = None,
    use_cache: bool = True,
) -> Dict[str, Any]:
    """Orchestrate the full Rust/Go OSS lint pipeline in parallel with content-hash caching."""
    runners = [
        ("harper", use_harper, lambda: run_harper_lint(text, dialect=dialect, ext=ext, project_dir=project_dir)),
        ("vale", use_vale, lambda: run_vale_lint(text, ext=ext, profile_id=profile_id)),
        ("autocorrect", use_autocorrect, lambda: run_autocorrect_lint(text, ext=ext)),
        ("rumdl", use_rumdl, lambda: run_rumdl_lint(text)),
        ("typos", use_typos, lambda: run_typos_lint(text, ext=ext)),
    ]
    active = [(name, fn) for name, enabled, fn in runners if enabled]
    if not active:
        return {"ok": True, "status": "ok", "available": False, "engines": {}, "findings_count": 0, "findings": []}

    slot_sig = "|".join(
        f"{s}={get_slot_provider(s)}"
        for s in ("english_grammar", "english_style", "cjk_formatter", "markdown_linter", "typo_checker")
    )
    mod_sig = "1" if is_module_enabled("connectors.lint_oss") else "0"
    dict_sig = ""
    for dp in (
        resolve_home_dir() / "local" / ".harper-dictionary.txt",
        resolve_home_dir() / "local" / "vale" / ".vale.ini",
        (project_dir / ".harper-dictionary.txt") if project_dir is not None else None,
    ):
        if dp is not None and dp.is_file():
            try:
                st = dp.stat()
                dict_sig += f"|{dp}:{st.st_mtime_ns}:{st.st_size}"
            except OSError:
                pass
    dis_env = os.environ.get("WRITEHUB_DISABLE_OSS_BINS", "")
    ck_raw = f"{mod_sig}|{dis_env}|{slot_sig}|{profile_id}|{dialect}|{ext}|{project_dir or ''}|{dict_sig}|{','.join(n for n, _ in active)}|{text or ''}"
    ck = hashlib.blake2s(ck_raw.encode("utf-8", errors="replace"), digest_size=16).hexdigest()
    if use_cache:
        with _OSS_LINT_CACHE_LOCK:
            if ck in _OSS_LINT_CACHE:
                _OSS_LINT_CACHE.move_to_end(ck)
                hit = copy.deepcopy(_OSS_LINT_CACHE[ck])
                hit["cached"] = True
                return hit

    engines: Dict[str, Any] = {}
    findings: List[Dict[str, Any]] = []
    ordered_results: Dict[str, Dict[str, Any]] = {}
    if len(active) == 1:
        n0, fn0 = active[0]
        ordered_results[n0] = fn0()
    else:
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(5, len(active))) as pool:
            futs = {pool.submit(fn): name for name, fn in active}
            for fut in concurrent.futures.as_completed(futs):
                name = futs[fut]
                try:
                    ordered_results[name] = fut.result()
                except Exception as exc:
                    ordered_results[name] = {"ok": False, "status": "error", "available": False, "findings_count": 0, "findings": [], "error": f"{type(exc).__name__}: {exc}"}

    for name, _ in active:
        r = ordered_results[name]
        engines[name] = {k: v for k, v in r.items() if k != "findings"}
        findings.extend(r.get("findings") or ())
    any_avail = any(e.get("available") for e in engines.values())
    out: Dict[str, Any] = {
        "ok": True,
        "status": "ok" if any_avail else "unavailable",
        "available": any_avail,
        "cached": False,
        "engines": engines,
        "findings_count": len(findings),
        "findings": findings,
    }
    any_err = any(e.get("status") in ("error", "timeout") for e in engines.values())
    if use_cache and any_avail and not any_err:
        with _OSS_LINT_CACHE_LOCK:
            _OSS_LINT_CACHE[ck] = copy.deepcopy(out)
            if len(_OSS_LINT_CACHE) > _OSS_LINT_CACHE_SIZE:
                _OSS_LINT_CACHE.popitem(last=False)
    return out


def run_harper_fix(text: str, *, dialect: str = "us", ext: str = ".md", project_dir: Optional[Path] = None) -> Dict[str, Any]:
    """Apply unambiguous single-suggestion Harper grammar fixes with exact matched_text verification."""
    rep = run_harper_lint(text, dialect=dialect, ext=ext, project_dir=project_dir)
    if not rep.get("ok") or not rep.get("available"):
        return {"ok": False, "status": rep.get("status", "unavailable"), "text": text, "applied": 0}
    src = text or ""
    edits: List[Tuple[int, int, str]] = []
    for f in rep.get("findings") or ():
        s, e, sugs = f.get("char_start"), f.get("char_end"), f.get("suggestions") or []
        if not (isinstance(s, int) and isinstance(e, int) and 0 <= s < e <= len(src) and len(sugs) == 1):
            continue
        mt = str(f.get("match") or "")
        if mt and src[s:e] != mt:
            continue
        sg = str(sugs[0]).strip()
        if sg.lower() == "remove":
            edits.append((s, e, ""))
        elif (m := _HARPER_REPL_RE.match(sg)):
            edits.append((s, e, m.group(1)))
    edits.sort(key=lambda x: (x[0], x[1]))
    clean_edits: List[Tuple[int, int, str]] = []
    last_end = -1
    for ed in edits:
        if ed[0] >= last_end:
            clean_edits.append(ed)
            last_end = ed[1]
    out = src
    for s, e, repl in reversed(clean_edits):
        out = out[:s] + repl + out[e:]
    return {"ok": True, "status": "ok", "engine": "harper-cli", "text": out, "changed": out != src, "applied": len(clean_edits)}


def spawn_harper_ls(extra_args: Optional[List[str]] = None) -> int:
    """Delegate `wh lsp` directly to native Rust Automattic/harper-ls or tinymist per writing_lsp slot."""
    prov = get_slot_provider("writing_lsp")
    if prov == "disabled":
        return 1
    if prov == "tinymist":
        from .convert_oss import spawn_tinymist_lsp
        return spawn_tinymist_lsp(extra_args)
    exe = find_binary("harper-ls")
    return 127 if not exe else int(subprocess.run([exe, "--stdio", *(extra_args or [])], check=False).returncode)


__all__ = [
    "run_autocorrect_fix",
    "run_autocorrect_lint",
    "run_english_oss_lint",
    "run_harper_fix",
    "run_harper_lint",
    "run_lychee_check",
    "run_rumdl_fix",
    "run_rumdl_lint",
    "run_typos_fix",
    "run_typos_lint",
    "run_vale_lint",
    "spawn_harper_ls",
]
