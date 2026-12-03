"""Optional deterministic PEP 273 zipimport bundler & modular source verifier for WriteHub v4.0."""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import sys
import zipfile
import zipimport
from pathlib import Path
from typing import Any, Dict, List, Optional

FIXED_DT = (2026, 1, 1, 0, 0, 0)


def pack_plugins(src_dir: Path, out_pyz: Path, *, repo_root: Optional[Path] = None) -> Dict[str, Any]:
    root = (Path(repo_root) if repo_root is not None else src_dir.resolve().parent).resolve()
    target = out_pyz.resolve()
    forbidden = (root / "writehub" / "plugins.pyz").resolve()
    if target == forbidden:
        raise ValueError("Refusing to write tombstoned writehub/plugins.pyz; pack into dist/plugins.pyz or custom path.")
    srcs = sorted(p for p in src_dir.rglob("*.py") if p.is_file() and "__pycache__" not in p.parts)
    if not srcs:
        raise ValueError(f"No packable .py files found in {src_dir}")
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for fp in srcs:
            rel = fp.relative_to(src_dir).as_posix()
            zi = zipfile.ZipInfo(f"writehub/{rel}", date_time=FIXED_DT)
            zi.create_system = 3
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o644 << 16
            zf.writestr(zi, fp.read_bytes().replace(b"\r\n", b"\n"), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    raw = target.read_bytes()
    return {
        "ok": True,
        "out_pyz": str(target),
        "modules": len(srcs),
        "bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }


def unpack_plugins(pyz_path: Path, dst_dir: Path) -> Dict[str, Any]:
    dst_dir.mkdir(parents=True, exist_ok=True)
    ext: List[str] = []
    with zipfile.ZipFile(pyz_path, "r") as zf:
        for zi in zf.infolist():
            if zi.is_dir() or not zi.filename.endswith(".py"):
                continue
            rel = zi.filename[len("writehub/"):] if zi.filename.startswith("writehub/") else zi.filename
            out_fp = dst_dir / rel
            out_fp.parent.mkdir(parents=True, exist_ok=True)
            out_fp.write_bytes(zf.read(zi.filename))
            ext.append(rel)
    return {"ok": True, "dst_dir": str(dst_dir), "extracted": len(ext)}


def verify_bundle_or_tree(repo_root: Path, pyz_path: Optional[Path] = None) -> Dict[str, Any]:
    root = repo_root.resolve()
    if (root / "writehub" / "plugins.pyz").exists():
        raise RuntimeError("Tombstoned writehub/plugins.pyz must not exist in source tree.")
    checked: List[str] = []
    pyz_resolved = Path(pyz_path).resolve() if pyz_path is not None else None
    if pyz_resolved is not None and pyz_resolved.is_file():
        with zipfile.ZipFile(pyz_resolved, "r") as zf:
            for zi in zf.infolist():
                if zi.is_dir() or not zi.filename.endswith(".py"):
                    continue
                if zi.create_system != 3:
                    raise RuntimeError(f"Non-deterministic create_system on {zi.filename}: {zi.create_system}")
                raw = zf.read(zi.filename).decode("utf-8")
                if "\u00b7" in raw or "\u30fb" in raw:
                    raise ValueError(f"Middle dot forbidden in {zi.filename}")
                compile(raw, f"{pyz_resolved}!/{zi.filename}", "exec")
                checked.append(zi.filename)
        zimp = zipimport.zipimporter(str(pyz_resolved))
        if zimp.find_spec("writehub") is None:
            raise RuntimeError("zipimporter failed to locate 'writehub' package inside bundle.")
    else:
        for fp in sorted((root / "writehub").rglob("*.py")):
            if "__pycache__" in fp.parts:
                continue
            raw = fp.read_text(encoding="utf-8")
            if "\u00b7" in raw or "\u30fb" in raw:
                raise ValueError(f"Middle dot forbidden in {fp}")
            compile(raw, str(fp), "exec")
            checked.append(fp.relative_to(root).as_posix())
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    import writehub

    importlib.reload(writehub)
    from writehub.cli import build_parser
    from writehub.contracts import _DISPATCH_CACHE, discover_plugins
    from writehub.kernel.module_bus import is_module_enabled
    from writehub.mcp_server import list_mcp_tools

    _DISPATCH_CACHE.clear()
    caps = discover_plugins()
    unexpected = [c.module for c in caps if not c.loaded and is_module_enabled(c.module.rsplit(".", 1)[-1])]
    if len(caps) != 16 or unexpected:
        raise RuntimeError(f"Plugins failed: {unexpected}")
    cmds = sum(
        len(a.choices)
        for a in build_parser()._actions
        if getattr(a, "dest", "") == "command" and isinstance(getattr(a, "choices", None), dict)
    )
    if cmds < 37 or "bench" not in build_parser().format_help():
        raise RuntimeError(f"Expected >=37 CLI commands with valid help, got {cmds}")
    mcp_full = len(list_mcp_tools("full"))
    return {
        "ok": True,
        "mode": "pyz" if (pyz_resolved is not None and pyz_resolved.is_file()) else "modular_tree",
        "pyz": str(pyz_resolved) if (pyz_resolved is not None and pyz_resolved.is_file()) else None,
        "pyz_bytes": pyz_resolved.stat().st_size if (pyz_resolved is not None and pyz_resolved.is_file()) else 0,
        "compiled_members": len(checked),
        "plugins_loaded": len(caps),
        "mcp_tools": mcp_full,
        "cli_commands": cmds,
    }


def main(argv: Optional[List[str]] = None) -> int:
    root = Path(__file__).resolve().parent.parent
    default_dist_pyz = str(root / "dist" / "plugins.pyz")
    ap = argparse.ArgumentParser(description="Optional dist/plugins.pyz bundler & modular tree verifier")
    ap.add_argument("--src", default=str(root / "writehub"))
    ap.add_argument("--pyz", default="")
    ap.add_argument("--pack", "--out", dest="pack", nargs="?", const=default_dist_pyz, default=None, help="Pack writehub/ into optional .pyz (default: dist/plugins.pyz)")
    ap.add_argument("--unpack", default="")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--verify", action="store_true")
    a = ap.parse_args(argv)
    out: Dict[str, Any] = {}
    target_pyz = Path(a.pack) if a.pack else (Path(a.pyz) if a.pyz else None)
    if a.pack is not None:
        out = pack_plugins(Path(a.src), Path(a.pack), repo_root=root)
        if a.verify:
            out.update(verify_bundle_or_tree(root, Path(a.pack)))
        print(json.dumps(out, indent=2))
        return 0
    if a.unpack:
        if target_pyz is None:
            target_pyz = Path(default_dist_pyz)
        print(json.dumps(unpack_plugins(target_pyz, Path(a.unpack)), indent=2))
        return 0
    if a.list:
        if target_pyz is None:
            target_pyz = Path(default_dist_pyz)
        with zipfile.ZipFile(target_pyz, "r") as zf:
            print(json.dumps([zi.filename for zi in zf.infolist() if not zi.is_dir()], indent=2))
        return 0
    print(json.dumps(verify_bundle_or_tree(root, target_pyz), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
