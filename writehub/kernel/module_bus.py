"""Declarative modules.json registry, 4-state contract bus & out-of-tree status receipts."""

from __future__ import annotations

import contextlib, contextvars, copy, hashlib, importlib, importlib.util, json, os, sys, threading, time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Mapping, Optional, Sequence, Tuple

from ._cap_handlers import CAPABILITY_HANDLERS as _CAPABILITY_HANDLERS, CAPABILITY_SLOTS as _CAPABILITY_SLOTS
from ._file_io import replace_text
from .fast_core import _PKG_PARENT, bump_cache_epoch, repo_root

_SLOT_DIRS: Tuple[Tuple[str, str], ...] = (("plugin", "plugins"), ("renderer", "renderers"), ("adapter", "adapters"), ("surface", "surfaces"))
_CTX_DISABLED: contextvars.ContextVar[frozenset[str]] = contextvars.ContextVar("writehub_disabled_modules", default=frozenset())
_MANIFEST_CACHE: Dict[Tuple[str, int, int], Dict[str, Any]] = {}
_OVERRIDE_CACHE: Dict[Tuple[str, int, int], Dict[str, Any]] = {}
_FAST_DEFAULT_MANIFEST: List[Any] = [0.0, None, {}, {}, ()]
_FAST_DEFAULT_OV: List[Any] = ["", 0.0, {"modules": {}, "slots": {}}]
_LAST_OV_SIG: Tuple[Any, str] = (None, "")
_BUS_LOCK = threading.RLock()


@dataclass(frozen=True)
class ModuleDescriptor:
    id: str; slot: str; title: str; entrypoint: str; import_path: str; enabled: bool; detachable: bool; state: str
    capabilities: Tuple[str, ...] = (); uses_slots: Tuple[str, ...] = ()
    required_paths: Tuple[str, ...] = (); missing_paths: Tuple[str, ...] = (); fallback_hint: str = ""
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

def register_capability_handler(capability: str, module_id: str, attr_name: str) -> None:
    with _BUS_LOCK:
        _CAPABILITY_HANDLERS[capability] = (module_id, attr_name)

def resolve_home_dir(home_dir: Optional[Path] = None) -> Path:
    if home_dir is not None:
        return Path(home_dir)
    ev = os.environ.get("WRITEHUB_HOME", "").strip()
    return Path(ev) if ev else Path.home() / ".writehub"

def _status_dir(home_dir: Optional[Path] = None) -> Path:
    if home_dir is None and not os.environ.get("WRITEHUB_HOME", "").strip() and (ed := os.environ.get("WRITEHUB_DATA_DIR", "").strip()):
        return Path(ed) / "status"
    return resolve_home_dir(home_dir) / "data" / "status"

def _fallback_scan_manifest(root: Path) -> Dict[str, Any]:
    mods: List[Dict[str, Any]] = []
    for slot, subdir in _SLOT_DIRS:
        base = root / "writehub" / subdir
        if not base.is_dir():
            continue
        for entry in sorted(base.iterdir(), key=lambda p: p.name):
            if entry.name.startswith("_") or entry.name == "__pycache__":
                continue
            mid, rel = (entry.stem, f"writehub/{subdir}/{entry.name}") if (entry.is_file() and entry.suffix == ".py") else ((entry.name, f"writehub/{subdir}/{entry.name}/__init__.py") if (entry.is_dir() and (entry / "__init__.py").is_file()) else ("", ""))
            if mid:
                mods.append({"id": mid, "slot": slot, "title": mid, "enabled": True, "detachable": slot != "surface", "entrypoint": rel, "import_path": f"writehub.{subdir}.{mid}", "required_paths": [rel], "uses_slots": [], "capabilities": [], "contracts": {"inputs": [], "outputs": [], "owned_tables": [], "read_grants": []}})
    raw_bytes = json.dumps(mods, sort_keys=True).encode("utf-8")
    return {"schema_version": "writehub-modules/v1", "generation": 1, "project": "write-hub", "version": "4.0.0", "manifest_sha256": hashlib.sha256(raw_bytes).hexdigest(), "constraints": {"max_pack_file_loc": 400, "spec_immutable_at_runtime": True}, "tombstones": [], "capability_slots": {}, "modules": mods}


def _load_manifest_ref(repo_dir: Optional[Path] = None) -> Dict[str, Any]:
    now = time.monotonic()
    with _BUS_LOCK:
        if repo_dir is None and _FAST_DEFAULT_MANIFEST[1] is not None and (now - _FAST_DEFAULT_MANIFEST[0]) < 0.25:
            return _FAST_DEFAULT_MANIFEST[1]
    root = (Path(repo_dir) if repo_dir is not None else repo_root()).resolve()
    mpath = root / "modules.json"
    if not mpath.is_file():
        return _fallback_scan_manifest(root)
    st = mpath.stat()
    ck = (str(mpath), int(st.st_mtime_ns), int(st.st_size))
    with _BUS_LOCK:
        data = _MANIFEST_CACHE.get(ck)
    if data is None:
        raw_bytes = mpath.read_bytes()
        data = json.loads(raw_bytes.decode("utf-8"))
        data["manifest_sha256"] = hashlib.sha256(raw_bytes).hexdigest()
        modules = data.get("modules", [])
        for sname, sdef in (data.get("capability_slots") or {}).items():
            if isinstance(sdef, dict):
                sdef["used_by"] = sorted(str(m["id"]) for m in modules if isinstance(m, Mapping) and sname in (m.get("uses_slots") or ()))
        with _BUS_LOCK:
            if len(_MANIFEST_CACHE) > 16:
                _MANIFEST_CACHE.clear()
            _MANIFEST_CACHE[ck] = data
    if repo_dir is None:
        imp_map = {str(m["id"]): str(m.get("import_path") or f"writehub.plugins.{m['id']}") for m in data.get("modules", ())}
        en_map = {str(m["id"]): bool(m.get("enabled", True)) for m in data.get("modules", ())}
        slot_keys = tuple((n, str(s.get("env_override") or f"WRITEHUB_SLOT_{n.upper()}"), str(s.get("default_provider", "noop"))) for n, s in (data.get("capability_slots") or {}).items() if isinstance(s, dict))
        with _BUS_LOCK:
            _FAST_DEFAULT_MANIFEST[:] = [now, data, imp_map, en_map, slot_keys]
    return data


def load_modules_manifest(repo_dir: Optional[Path] = None) -> Dict[str, Any]:
    return copy.deepcopy(_load_manifest_ref(repo_dir))


def _read_override_file(home_dir: Optional[Path] = None) -> Dict[str, Any]:
    env_home = os.environ.get("WRITEHUB_HOME", "").strip()
    now = time.monotonic()
    with _BUS_LOCK:
        if home_dir is None and _FAST_DEFAULT_OV[0] == env_home and (now - _FAST_DEFAULT_OV[1]) < 0.05:
            return _FAST_DEFAULT_OV[2]
    ov_path = resolve_home_dir(home_dir) / "local" / "modules-override.json"
    if not ov_path.is_file():
        empty: Dict[str, Any] = {"modules": {}, "slots": {}}
        if home_dir is None:
            with _BUS_LOCK:
                _FAST_DEFAULT_OV[:] = [env_home, now, empty]
        return empty
    try:
        st = ov_path.stat()
        ck = (str(ov_path), int(st.st_mtime_ns), int(st.st_size))
        with _BUS_LOCK:
            hit = _OVERRIDE_CACHE.get(ck)
        if hit is None:
            parsed = json.loads(ov_path.read_text(encoding="utf-8-sig"))
            hit = {"modules": dict(parsed.get("modules") or {}), "slots": dict(parsed.get("slots") or {})}
            with _BUS_LOCK:
                _OVERRIDE_CACHE[ck] = hit
        if home_dir is None:
            with _BUS_LOCK:
                _FAST_DEFAULT_OV[:] = [env_home, now, hit]
        return hit
    except Exception as exc:
        _ = exc
        return {"modules": {}, "slots": {}}


@contextlib.contextmanager
def temporary_disabled_modules(module_ids: Sequence[str]) -> Iterator[None]:
    prev = _CTX_DISABLED.get()
    tok = _CTX_DISABLED.set(prev | frozenset(str(m).strip() for m in module_ids if str(m).strip()))
    try:
        yield
    finally:
        _CTX_DISABLED.reset(tok)


def _env_disabled_set() -> frozenset[str]:
    raw = os.environ.get("WRITEHUB_DISABLE_MODULES", "").strip()
    base = frozenset(x.strip() for x in raw.split(",") if x.strip()) if raw else frozenset()
    ctx_dis = _CTX_DISABLED.get()
    return (base | ctx_dis) if ctx_dis else base

def override_state_signature(home_dir: Optional[Path] = None) -> str:
    global _LAST_OV_SIG
    manifest, ov = _load_manifest_ref(), _read_override_file(home_dir)
    if home_dir is None:
        sk = _FAST_DEFAULT_MANIFEST[4]
        svals = tuple(os.environ.get(ek, "") for _, ek, _ in sk)
        ck = (manifest["manifest_sha256"], id(ov), os.environ.get("WRITEHUB_DISABLE_MODULES", ""), _CTX_DISABLED.get(), svals)
        prev_ck, prev_sig = _LAST_OV_SIG
        if prev_ck == ck:
            return prev_sig
        slots = ov["slots"]
        sig = repr((manifest["manifest_sha256"], ov["modules"], sorted(_env_disabled_set()), {n: (ev.strip() or str(slots.get(n) or dp)) for (n, _, dp), ev in zip(sk, svals)}))
        _LAST_OV_SIG = (ck, sig)
        return sig
    return repr((manifest["manifest_sha256"], ov["modules"], sorted(_env_disabled_set()), _effective_slot_providers(manifest, home_dir)))

def resolve_canonical_import(module_id: str, repo_dir: Optional[Path] = None) -> str:
    if repo_dir is None:
        _load_manifest_ref(None)
        if (fast_hit := _FAST_DEFAULT_MANIFEST[2].get(module_id)) is not None:
            return fast_hit
    for m in _load_manifest_ref(repo_dir).get("modules", ()):
        if m.get("id") == module_id:
            return str(m.get("import_path") or f"writehub.plugins.{module_id}")
    for _, subdir in _SLOT_DIRS:
        cand = f"writehub.{subdir}.{module_id}"
        try:
            if importlib.util.find_spec(cand) is not None:
                return cand
        except ModuleNotFoundError:
            continue
    return f"writehub.plugins.{module_id}"

def is_module_enabled(module_id: str, *, home_dir: Optional[Path] = None, repo_dir: Optional[Path] = None) -> bool:
    if module_id in _env_disabled_set():
        return False
    mod_ov = _read_override_file(home_dir)["modules"].get(module_id)
    if isinstance(mod_ov, Mapping) and "enabled" in mod_ov:
        return bool(mod_ov["enabled"])
    if isinstance(mod_ov, bool):
        return mod_ov
    if repo_dir is None:
        _load_manifest_ref(None)
        return bool(_FAST_DEFAULT_MANIFEST[3].get(module_id, True))
    return next((bool(m.get("enabled", True)) for m in _load_manifest_ref(repo_dir).get("modules", ()) if m.get("id") == module_id), True)

def _provider(name: str, spec: Mapping[str, Any], overrides: Mapping[str, Any]) -> str:
    env_key = str(spec.get("env_override") or f"WRITEHUB_SLOT_{name.upper()}")
    return os.environ.get(env_key, "").strip() or str(overrides.get(name) or spec.get("default_provider", "noop"))

def _effective_slot_providers(manifest: Mapping[str, Any], home_dir: Optional[Path] = None) -> Dict[str, str]:
    ov = _read_override_file(home_dir)["slots"]
    return {n: _provider(n, s, ov) for n, s in (manifest.get("capability_slots") or {}).items() if isinstance(s, (dict, Mapping))}

def get_slot_provider(slot_name: str, *, home_dir: Optional[Path] = None, repo_dir: Optional[Path] = None) -> str:
    spec = (_load_manifest_ref(repo_dir).get("capability_slots") or {}).get(slot_name)
    return _provider(slot_name, spec, _read_override_file(home_dir)["slots"]) if isinstance(spec, (dict, Mapping)) else "noop"
def _edit_override(hdir: Path, section: str, key: str, value: Any, action: str, logged: Any, manifest_sha: str):
    global _LAST_OV_SIG
    folder = (hdir / "local").resolve(); folder.mkdir(parents=True, exist_ok=True)
    path = folder / "modules-override.json"
    with (folder / ".modules.lock").open("a+b") as guard:
        if os.name == "nt":
            import msvcrt; guard.seek(0); msvcrt.locking(guard.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl; fcntl.flock(guard, fcntl.LOCK_EX)
        original = path.read_bytes() if path.exists() else None
        current = json.loads(original.decode("utf-8-sig")) if original is not None else {}
        current.setdefault("modules", {}); current.setdefault("slots", {}); current[section][key] = value
        replace_text(path, original, json.dumps(current, ensure_ascii=False, indent=2) + "\n")
        with _BUS_LOCK:
            _OVERRIDE_CACHE.clear(); _FAST_DEFAULT_OV[1] = 0.0; _LAST_OV_SIG = (None, "")
        entry = _append_changelog(hdir, action, key, logged, manifest_sha)
    bump_cache_epoch()
    return path, entry


def _append_changelog(home_dir: Optional[Path], action: str, target: str, value: Any, manifest_sha: str) -> Dict[str, Any]:
    sdir = _status_dir(home_dir)
    sdir.mkdir(parents=True, exist_ok=True)
    cpath, prev_sha, seq = sdir / "modules-changelog.jsonl", "0" * 64, 1
    if cpath.is_file() and (lines := [ln for ln in cpath.read_text(encoding="utf-8").splitlines() if ln.strip()]):
        last = json.loads(lines[-1])
        prev_sha, seq = str(last.get("entry_sha256", prev_sha)), int(last.get("seq", len(lines))) + 1
    body = {"seq": seq, "timestamp": round(time.time(), 3), "action": action, "target": target, "value": value, "manifest_sha256": manifest_sha, "prev_sha256": prev_sha}
    entry = {**body, "entry_sha256": hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()}
    with cpath.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry

def set_module_override(module_id: str, *, enabled: bool, home_dir: Optional[Path] = None, repo_dir: Optional[Path] = None) -> Dict[str, Any]:
    manifest = _load_manifest_ref(repo_dir)
    known = {str(m["id"]): m for m in manifest.get("modules", ())}
    if module_id not in known:
        raise KeyError(f"Unknown module_id '{module_id}'.")
    if not enabled and not bool(known[module_id].get("detachable", True)):
        raise ValueError(f"Module '{module_id}' is marked non-detachable.")
    ov_path, log_entry = _edit_override(resolve_home_dir(home_dir), "modules", module_id, {"enabled": bool(enabled)}, "enable" if enabled else "disable", bool(enabled), manifest["manifest_sha256"])
    return {"ok": True, "module_id": module_id, "enabled": bool(enabled), "override_path": str(ov_path), "changelog_entry": log_entry}

def swap_slot_provider(slot_name: str, provider_id: str, *, home_dir: Optional[Path] = None, repo_dir: Optional[Path] = None) -> Dict[str, Any]:
    manifest = _load_manifest_ref(repo_dir)
    slots = manifest.get("capability_slots") or {}
    if slot_name not in slots:
        raise KeyError(f"Unknown capability slot '{slot_name}'.")
    if (allowed := list(slots[slot_name].get("allowed_providers") or ())) and provider_id not in allowed:
        raise ValueError(f"Provider '{provider_id}' not allowed for slot '{slot_name}'. Valid: {allowed}")
    ov_path, log_entry = _edit_override(resolve_home_dir(home_dir), "slots", slot_name, provider_id, "swap", provider_id, manifest["manifest_sha256"])
    return {"ok": True, "slot": slot_name, "provider_id": provider_id, "override_path": str(ov_path), "changelog_entry": log_entry}


def _evaluate_descriptors(manifest: Mapping[str, Any], root: Path, home_dir: Optional[Path] = None) -> List[ModuleDescriptor]:
    ov, env_dis, slot_prov = _read_override_file(home_dir), _env_disabled_set(), _effective_slot_providers(manifest, home_dir)
    out: List[ModuleDescriptor] = []
    for m in manifest.get("modules", ()):
        mid, enabled = str(m["id"]), bool(m.get("enabled", True))
        if mid in ov["modules"]:
            mv = ov["modules"][mid]
            enabled = bool(mv.get("enabled", True)) if isinstance(mv, Mapping) else bool(mv)
        if mid in env_dis:
            enabled = False
        req = tuple(str(p) for p in (m.get("required_paths") or (m.get("entrypoint"),)) if p)
        alt_pkg = _PKG_PARENT if root.name == "_bundled" else None
        missing = tuple(p for p in req if not ((root / p).exists() or (alt_pkg is not None and (alt_pkg / p).exists())))
        uses = tuple(str(u) for u in (m.get("uses_slots") or ()))
        state = "DETACHED" if not enabled else ("SKIPPED" if (m.get("slot") == "adapter" and uses and all(slot_prov.get(s) == "noop" for s in uses)) else ("BROKEN" if missing else "READY"))
        out.append(ModuleDescriptor(
            id=mid, slot=str(m.get("slot", "plugin")), title=str(m.get("title", mid)), entrypoint=str(m.get("entrypoint", "")),
            import_path=str(m.get("import_path") or f"writehub.{m.get('slot', 'plugin')}s.{mid}"), enabled=enabled,
            detachable=bool(m.get("detachable", True)), state=state, capabilities=tuple(str(c) for c in (m.get("capabilities") or ())),
            uses_slots=uses, required_paths=req, missing_paths=missing,
            fallback_hint=str((m.get("kill_switch") or {}).get("auto_action") or f"wh module enable {mid}"),
        ))
    return out


def discover_slot_modules(slot: Optional[str] = None, *, include_disabled: bool = False, repo_dir: Optional[Path] = None, home_dir: Optional[Path] = None) -> List[ModuleDescriptor]:
    root = (Path(repo_dir) if repo_dir is not None else repo_root()).resolve()
    descs = _evaluate_descriptors(_load_manifest_ref(root), root, home_dir)
    if slot:
        descs = [d for d in descs if d.slot == slot]
    return descs if include_disabled else [d for d in descs if d.state == "READY"]


def _check_tombstones(manifest: Mapping[str, Any], root: Path) -> List[Dict[str, Any]]:
    violations: List[Dict[str, Any]] = []
    for tb in manifest.get("tombstones") or ():
        if not isinstance(tb, Mapping):
            continue
        kind = str(tb.get("kind", ""))
        if kind == "forbidden_path" and (rel := str(tb.get("path", ""))) and (root / rel).exists():
            violations.append({"id": tb.get("id"), "kind": kind, "target": rel, "reason": tb.get("reason", "")})
        elif kind == "forbidden_symbol" and (sym := str(tb.get("symbol", ""))) and (wh := root / "writehub").is_dir():
            for fp in sorted(wh.rglob("*.py")):
                if "__pycache__" not in fp.parts:
                    try:
                        if sym in fp.read_text(encoding="utf-8"):
                            violations.append({"id": tb.get("id"), "kind": kind, "target": fp.relative_to(root).as_posix(), "symbol": sym})
                    except OSError as exc:
                        _ = exc
    return violations


def emit_status_receipt(*, home_dir: Optional[Path] = None, repo_dir: Optional[Path] = None) -> Dict[str, Any]:
    root = (Path(repo_dir) if repo_dir is not None else repo_root()).resolve()
    manifest = _load_manifest_ref(root)
    descs, tombs = _evaluate_descriptors(manifest, root, home_dir), _check_tombstones(manifest, root)
    broken, gen = [d.id for d in descs if d.state == "BROKEN"], int(manifest.get("generation", 1))
    slot_used = {k: list(v.get("used_by", ())) for k, v in (manifest.get("capability_slots") or {}).items() if isinstance(v, Mapping)}
    receipt: Dict[str, Any] = {
        "schema_version": "writehub-module-status/v1", "generation": gen, "observed_generation": gen,
        "manifest_sha256": manifest["manifest_sha256"], "passed": not broken and not tombs,
        "slot_providers": _effective_slot_providers(manifest, home_dir), "slot_used_by": slot_used,
        "modules": [d.to_dict() for d in descs], "tombstone_violations": tombs,
        "conditions": [
            {"type": "ContractsSatisfied", "status": "True" if not broken else "False", "reason": "AllEnabledReady" if not broken else f"Broken:{','.join(broken)}"},
            {"type": "TombstonesClean", "status": "True" if not tombs else "False", "reason": "NoTombstoneViolations" if not tombs else "TombstoneResurrected"},
            {"type": "SpecImmutable", "status": "True", "reason": "OutOfTreeReceipt"},
        ],
    }
    sdir = _status_dir(home_dir)
    sdir.mkdir(parents=True, exist_ok=True)
    (sdir / "module-status.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return receipt


def verify_modules(module_id: Optional[str] = None, *, repo_dir: Optional[Path] = None, home_dir: Optional[Path] = None) -> Dict[str, Any]:
    root = (Path(repo_dir) if repo_dir is not None else repo_root()).resolve()
    manifest = _load_manifest_ref(root)
    descs = _evaluate_descriptors(manifest, root, home_dir)
    if module_id:
        descs = [d for d in descs if d.id == module_id]
        if not descs:
            raise KeyError(f"Unknown module_id '{module_id}'.")
    tombs, checked = _check_tombstones(manifest, root), []
    for d in descs:
        item = d.to_dict()
        if d.state == "READY" and root == repo_root().resolve():
            try:
                importlib.import_module(d.import_path)
            except Exception as exc:
                item["state"], item["import_error"] = "BROKEN", f"{type(exc).__name__}: {exc}"
        checked.append(item)
    broken = [m["id"] for m in checked if m["state"] == "BROKEN"]
    return {"ok": not broken and not tombs, "passed": not broken and not tombs, "manifest_sha256": manifest["manifest_sha256"], "checked_count": len(checked), "broken_modules": broken, "tombstone_violations": tombs, "modules": checked}


def detached_receipt(module_id: str, fallback_hint: str = "") -> Dict[str, Any]:
    return {"ok": False, "passed": False, "status": "module_detached", "module_id": module_id, "fallback_hint": fallback_hint or f"Run 'wh module enable {module_id}' or restore writehub module '{module_id}'."}
def load_optional_module(module_id: str, *, home_dir: Optional[Path] = None) -> Optional[Any]:
    if not is_module_enabled(module_id, home_dir=home_dir):
        return None
    alias_key, canon = f"writehub.{module_id}", resolve_canonical_import(module_id)
    injected, canon_mod = sys.modules.get(alias_key), sys.modules.get(canon)
    if injected is not None and (canon_mod is None or injected is not canon_mod):
        return injected
    if canon_mod is not None:
        sys.modules.setdefault(alias_key, canon_mod); return canon_mod
    try:
        mod = importlib.import_module(canon); sys.modules.setdefault(alias_key, mod); return mod
    except ModuleNotFoundError:
        return None


def invoke_capability(capability: str, payload: Mapping[str, Any], *, fallback_fn: Callable[[], Any], timeout_sec: float = 5.0) -> Dict[str, Any]:
    _ = timeout_sec
    slot_rule = _CAPABILITY_SLOTS.get(capability)
    if slot_rule is not None and get_slot_provider(slot_rule[0]) in slot_rule[1]:
        return {"ok": True, "capability": capability, "provider": "slot_fallback", "used_fallback": True, "result": fallback_fn()}
    binding = _CAPABILITY_HANDLERS.get(capability)
    if binding is None:
        return {"ok": True, "capability": capability, "provider": "fallback", "used_fallback": True, "result": fallback_fn()}
    mod = load_optional_module(binding[0])
    fn = getattr(mod, binding[1], None) if mod is not None else None
    if not callable(fn):
        return {"ok": True, "capability": capability, "provider": "fallback", "used_fallback": True, "result": fallback_fn()}
    try:
        return {"ok": True, "capability": capability, "provider": binding[0], "used_fallback": False, "result": fn(**dict(payload))}
    except Exception as exc:
        _ = exc
        return {"ok": True, "capability": capability, "provider": "fallback", "used_fallback": True, "result": fallback_fn()}


__all__ = [
    "ModuleDescriptor", "detached_receipt", "discover_slot_modules", "emit_status_receipt",
    "get_slot_provider", "invoke_capability", "is_module_enabled", "load_modules_manifest",
    "load_optional_module", "override_state_signature", "register_capability_handler",
    "resolve_canonical_import", "resolve_home_dir", "set_module_override", "swap_slot_provider",
    "temporary_disabled_modules", "verify_modules",
]
