"""Declarative modules.json registry, Spec-vs-Status separation, slot swaps & machine-local overlay resolution."""

from __future__ import annotations

import contextlib
import hashlib
import importlib
import json
import os
from pathlib import Path
from typing import Any, Dict, Iterator, List, Mapping, Optional, Sequence, Set, Tuple

from .. import __version__

_MANIFEST_CACHE: Dict[str, Tuple[int, int, Dict[str, Any]]] = {}


def repo_root() -> Path:
    """Resolve repo root (or bundled wheel asset root if installed via pip)."""
    here = Path(__file__).resolve().parents[2]
    if (here / "modules.json").is_file():
        return here
    bundled = Path(__file__).resolve().parents[1] / "_bundled"
    if (bundled / "modules.json").is_file():
        return bundled
    return here


def asset_path(*parts: str) -> Path:
    """Locate repo-root runtime asset (modules.json, packs/, public/, docs/) across dev and wheel installs."""
    root = repo_root()
    cand = root.joinpath(*parts)
    if cand.exists():
        return cand
    bundled = Path(__file__).resolve().parents[1] / "_bundled"
    bcand = bundled.joinpath(*parts)
    return bcand if bcand.exists() else cand


def resolve_home_dir() -> Path:
    """Resolve machine-local runtime directory (never inside public git)."""
    env = os.environ.get("WRITEHUB_HOME", "").strip()
    if env:
        return Path(env)
    return Path.home() / ".writehub"


def resolve_data_dir() -> Path:
    env = os.environ.get("WRITEHUB_DATA_DIR", "").strip()
    if env:
        return Path(env)
    return resolve_home_dir() / "data"


def load_local_resources() -> Dict[str, Any]:
    """Load machine-local untracked resources.json hints (extra_bin_dirs, default_kb_dir, vale_config)."""
    fp = resolve_home_dir() / "local" / "resources.json"
    if not fp.is_file():
        return {}
    try:
        raw = json.loads(fp.read_text(encoding="utf-8-sig"))
        return dict(raw) if isinstance(raw, Mapping) else {}
    except (OSError, ValueError):
        return {}


def load_overlay() -> Dict[str, Any]:
    """Load optional machine-local overlay specified by WRITEHUB_OVERLAY_PATH."""
    ov = os.environ.get("WRITEHUB_OVERLAY_PATH", "").strip()
    if not ov:
        return {}
    fp = Path(ov)
    if not fp.is_file():
        return {}
    try:
        raw = json.loads(fp.read_text(encoding="utf-8-sig"))
        return dict(raw) if isinstance(raw, Mapping) else {}
    except (OSError, ValueError):
        return {}


def load_manifest() -> Dict[str, Any]:
    """Read immutable declarative modules.json with mtime/size cache (never mutates tracked file)."""
    fp = asset_path("modules.json")
    st = fp.stat()
    key = str(fp)
    hit = _MANIFEST_CACHE.get(key)
    if hit is not None and hit[0] == st.st_mtime_ns and hit[1] == st.st_size:
        return hit[2]
    data = json.loads(fp.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError("modules.json must contain a JSON object.")
    _MANIFEST_CACHE[key] = (st.st_mtime_ns, st.st_size, data)
    return data


def _override_path() -> Path:
    return resolve_home_dir() / "local" / "modules-override.json"


def load_local_overrides() -> Dict[str, Any]:
    """Load out-of-tree enable/disable/swap overrides so tracked modules.json stays clean."""
    fp = _override_path()
    if not fp.is_file():
        return {"disabled_modules": [], "slot_overrides": {}}
    try:
        raw = json.loads(fp.read_text(encoding="utf-8-sig"))
        if isinstance(raw, Mapping):
            return {
                "disabled_modules": [str(x) for x in (raw.get("disabled_modules") or ())],
                "slot_overrides": {str(k): str(v) for k, v in (raw.get("slot_overrides") or {}).items()},
            }
    except (OSError, ValueError):
        pass
    return {"disabled_modules": [], "slot_overrides": {}}


def _save_local_overrides(data: Mapping[str, Any]) -> Path:
    fp = _override_path()
    fp.parent.mkdir(parents=True, exist_ok=True)
    tmp = fp.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, fp)
    return fp


def disabled_modules() -> Set[str]:
    """Compute effective disabled module IDs from manifest + local override + env var."""
    man = load_manifest()
    out: Set[str] = set()
    for mid, meta in (man.get("modules") or {}).items():
        if isinstance(meta, Mapping) and not meta.get("enabled", True) and not meta.get("required", False):
            out.add(str(mid))
    for mid in load_local_overrides().get("disabled_modules", ()):
        out.add(str(mid))
    env = os.environ.get("WRITEHUB_DISABLE_MODULES", "")
    for tok in env.split(","):
        t = tok.strip()
        if t:
            out.add(t)
    # Required core modules cannot be detached.
    for mid, meta in (man.get("modules") or {}).items():
        if isinstance(meta, Mapping) and meta.get("required", False):
            out.discard(str(mid))
    return out


def is_module_enabled(module_id: str) -> bool:
    return module_id not in disabled_modules()


def get_slot_provider(slot_name: str) -> str:
    """Resolve active provider for a capability slot (env > local override > manifest default)."""
    man = load_manifest()
    slots = man.get("slots") or {}
    meta = slots.get(slot_name)
    if not isinstance(meta, Mapping):
        return "disabled"
    env_key = str(meta.get("env_override") or f"WRITEHUB_SLOT_{slot_name.upper()}")
    env_val = os.environ.get(env_key, "").strip()
    if env_val:
        return env_val
    ov = load_local_overrides().get("slot_overrides", {})
    if slot_name in ov and ov[slot_name]:
        return str(ov[slot_name])
    return str(meta.get("default") or "disabled")


def set_module_state(module_id: str, *, enabled: bool) -> Dict[str, Any]:
    """Enable or disable a non-required module in out-of-tree local override (never edits git-tracked modules.json)."""
    man = load_manifest()
    mods = man.get("modules") or {}
    if module_id not in mods:
        raise KeyError(f"Unknown module '{module_id}'.")
    if not enabled and mods[module_id].get("required", False):
        raise ValueError(f"Module '{module_id}' is required and cannot be detached.")
    ov = load_local_overrides()
    dis = set(ov["disabled_modules"])
    if enabled:
        dis.discard(module_id)
    else:
        dis.add(module_id)
    ov["disabled_modules"] = sorted(dis)
    fp = _save_local_overrides(ov)
    return {"ok": True, "module": module_id, "enabled": enabled, "override_file": str(fp)}


def swap_slot_provider(slot_name: str, provider: str) -> Dict[str, Any]:
    """Swap an external capability slot provider in out-of-tree local override."""
    man = load_manifest()
    slots = man.get("slots") or {}
    if slot_name not in slots:
        raise KeyError(f"Unknown capability slot '{slot_name}'.")
    allowed = list(slots[slot_name].get("providers") or ())
    if provider not in allowed:
        raise ValueError(f"Provider '{provider}' not in allowed providers for '{slot_name}': {allowed}")
    ov = load_local_overrides()
    ov["slot_overrides"][slot_name] = provider
    fp = _save_local_overrides(ov)
    return {"ok": True, "slot": slot_name, "provider": provider, "override_file": str(fp)}


@contextlib.contextmanager
def temporary_disabled_modules(module_ids: Sequence[str]) -> Iterator[None]:
    """Temporarily detach modules via env override for chaos/fallback testing."""
    key = "WRITEHUB_DISABLE_MODULES"
    prev = os.environ.get(key)
    cur = [x.strip() for x in (prev or "").split(",") if x.strip()]
    merged = sorted(set(cur) | {str(m).strip() for m in module_ids if str(m).strip()})
    os.environ[key] = ",".join(merged)
    try:
        yield
    finally:
        if prev is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = prev


def verify_modules() -> Dict[str, Any]:
    """Verify every declared module in modules.json imports cleanly (respecting detached state) and emit SHA-256 receipt."""
    man = load_manifest()
    mods = man.get("modules") or {}
    dis = disabled_modules()
    root = repo_root()
    results: List[Dict[str, Any]] = []
    errors: List[Dict[str, str]] = []
    raw_bytes = asset_path("modules.json").read_bytes()
    spec_sha = hashlib.sha256(raw_bytes).hexdigest()[:16]

    for mid, meta in mods.items():
        if mid in dis:
            results.append({"id": mid, "status": "DETACHED", "fallback": meta.get("fallback", "")})
            continue
        mod_name = f"writehub.{mid}"
        try:
            importlib.import_module(mod_name)
            rel = str(meta.get("path") or "")
            exists = (root / rel).is_file() or (Path(__file__).resolve().parents[1] / rel.removeprefix("writehub/")).is_file()
            if not exists:
                errors.append({"id": mid, "error": f"Declared file missing: {rel}"})
                results.append({"id": mid, "status": "MISSING_FILE", "path": rel})
            else:
                results.append({"id": mid, "status": "READY", "kind": meta.get("kind", "")})
        except Exception as exc:
            errors.append({"id": mid, "error": f"{type(exc).__name__}: {exc}"})
            results.append({"id": mid, "status": "ERROR", "error": str(exc)})

    slots_status = {
        sname: {
            "provider": get_slot_provider(sname),
            "default": smeta.get("default", ""),
            "upstream": smeta.get("upstream", ""),
            "license": smeta.get("license", ""),
        }
        for sname, smeta in (man.get("slots") or {}).items()
    }
    passed = len(errors) == 0
    return {
        "ok": passed,
        "passed": passed,
        "version": man.get("version", __version__),
        "spec_sha256": spec_sha,
        "modules_total": len(mods),
        "ready_count": sum(1 for r in results if r["status"] == "READY"),
        "detached_count": sum(1 for r in results if r["status"] == "DETACHED"),
        "errors": errors,
        "modules": results,
        "slots": slots_status,
    }


__all__ = [
    "asset_path",
    "disabled_modules",
    "get_slot_provider",
    "is_module_enabled",
    "load_local_overrides",
    "load_local_resources",
    "load_manifest",
    "load_overlay",
    "repo_root",
    "resolve_data_dir",
    "resolve_home_dir",
    "set_module_state",
    "swap_slot_provider",
    "temporary_disabled_modules",
    "verify_modules",
]
