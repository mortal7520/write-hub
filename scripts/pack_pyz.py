"""Deterministic PEP 273 zipimport packer/unpacker/verifier for WriteHub plugins."""
from __future__ import annotations
import argparse, hashlib, importlib, json, sys, zipfile
from pathlib import Path
LOOSE_FILES = frozenset({"__init__.py", "contracts.py", "fast_core.py"})
EXPECTED_PYZ = frozenset({"auditor.py", "batch_runner.py", "blueprints.py", "canon_engine.py", "claim_graph.py", "cli.py", "collab_bridge.py", "compliance_guard.py", "conversion_engine.py", "copy_arena.py", "degeneration_guard.py", "deriver.py", "dynamic_rubric.py", "editorial_council.py", "evidence_lock.py", "hooks.py", "http_server.py", "hud.py", "longform_planner.py", "manuscript_engine.py", "mcp_server.py", "polisher.py", "preference_learner.py", "recipes.py", "registry.py", "research_engine.py", "revision_guard.py", "rule_engine.py", "sanitize_audit.py", "script_bridge.py", "span_lock.py", "store.py", "stylometry_v2.py", "translationese_guard.py", "tui.py", "voice_dna.py", "xray_engine.py"})
FIXED_DT = (2026, 1, 1, 0, 0, 0)
def pack_plugins(src_dir: Path, out_pyz: Path, *, include_loose: bool = False) -> dict:
 srcs = sorted(p for p in src_dir.glob("*.py") if p.is_file() and (include_loose or p.name not in LOOSE_FILES))
 if not srcs:
  raise ValueError(f"No packable .py files found in {src_dir}")
 out_pyz.parent.mkdir(parents=True, exist_ok=True)
 with zipfile.ZipFile(out_pyz, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
  for fp in srcs:
   zi = zipfile.ZipInfo(f"writehub/{fp.name}", date_time=FIXED_DT)
   zi.create_system = 3
   zi.compress_type, zi.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
   zf.writestr(zi, fp.read_bytes().replace(b"\r\n", b"\n"), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
 return {"ok": True, "out_pyz": str(out_pyz), "modules": len(srcs), "bytes": out_pyz.stat().st_size, "sha256": hashlib.sha256(out_pyz.read_bytes()).hexdigest()}
def unpack_plugins(pyz_path: Path, dst_dir: Path) -> dict:
 dst_dir.mkdir(parents=True, exist_ok=True); ext = []
 with zipfile.ZipFile(pyz_path, "r") as zf:
  for zi in zf.infolist():
   if zi.is_dir() or not zi.filename.endswith(".py") or (n := Path(zi.filename).name) in LOOSE_FILES:
    continue
   (dst_dir / n).write_bytes(zf.read(zi.filename)); ext.append(n)
 return {"ok": True, "dst_dir": str(dst_dir), "extracted": len(ext)}
def verify_pyz(repo_root: Path, pyz_path: Path | None = None) -> dict:
 pyz = (Path(pyz_path) if pyz_path is not None else (repo_root / "writehub" / "plugins.pyz")).resolve()
 if not pyz.is_file():
  raise FileNotFoundError(f"Missing {pyz}")
 chk = []
 with zipfile.ZipFile(pyz, "r") as zf:
  for zi in zf.infolist():
   if zi.is_dir() or not zi.filename.endswith(".py"):
    continue
   raw = zf.read(zi.filename).decode("utf-8")
   if "\u00b7" in raw or "\u30fb" in raw:
    raise ValueError(f"Middle dot forbidden in {zi.filename}")
   compile(raw, f"{pyz}!/{zi.filename}", "exec"); chk.append(zi.filename)
 exp_paths = {f"writehub/{n}" for n in EXPECTED_PYZ}
 if len(chk) != len(EXPECTED_PYZ) or set(chk) != exp_paths:
  raise RuntimeError(f"PYZ path mismatch: missing={sorted(exp_paths - set(chk))}, extra={sorted(set(chk) - exp_paths)}")
 if str(repo_root) not in sys.path:
  sys.path.insert(0, str(repo_root))
 import writehub; importlib.reload(writehub)
 pyz_sub = str(pyz / "writehub")
 writehub.__path__ = [pyz_sub, str(repo_root / "writehub")]
 for mn in [k for k in list(sys.modules) if k.startswith("writehub.") and Path(f"{k.split('.')[1]}.py").name not in LOOSE_FILES]:
  sys.modules.pop(mn, None)
 from writehub.cli import build_parser
 from writehub.contracts import _DISPATCH_CACHE, discover_plugins
 from writehub.mcp_server import list_mcp_tools
 _DISPATCH_CACHE.clear()
 caps = discover_plugins()
 if any(not c.loaded for c in caps):
  raise RuntimeError(f"Plugins failed: {[c.module for c in caps if not c.loaded]}")
 for lm in ("cli", "hooks", "http_server", "hud", "mcp_server", "tui"):
  mod = importlib.import_module(f"writehub.{lm}")
  if str(pyz) not in str(getattr(mod, "__file__", "")):
   raise RuntimeError(f"writehub.{lm} did not load from verified pyz")
 cmds = sum(len(a.choices) for a in build_parser()._actions if getattr(a, "dest", "") == "command" and isinstance(getattr(a, "choices", None), dict))
 if cmds != 36 or "bench" not in build_parser().format_help():
  raise RuntimeError(f"Expected 36 CLI commands with valid help, got {cmds}")
 return {"ok": True, "pyz": str(pyz), "pyz_bytes": pyz.stat().st_size, "compiled_members": len(chk), "plugins_loaded": len(caps), "mcp_tools": len(list_mcp_tools("full")), "cli_commands": cmds}
def main(argv: list[str] | None = None) -> int:
 root = Path(__file__).resolve().parent.parent
 ap = argparse.ArgumentParser(description="Pack/unpack/verify writehub/plugins.pyz")
 ap.add_argument("--src", default=str(root / "writehub")); ap.add_argument("--pyz", default=str(root / "writehub" / "plugins.pyz"))
 ap.add_argument("--pack", action="store_true"); ap.add_argument("--unpack", default=""); ap.add_argument("--list", action="store_true"); ap.add_argument("--verify", action="store_true")
 a = ap.parse_args(argv); pyz = Path(a.pyz)
 if a.pack:
  print(json.dumps(pack_plugins(Path(a.src), pyz), indent=2))
 elif a.unpack:
  print(json.dumps(unpack_plugins(pyz, Path(a.unpack)), indent=2))
 elif a.list:
  with zipfile.ZipFile(pyz, "r") as zf:
   print(json.dumps([zi.filename for zi in zf.infolist() if not zi.is_dir()], indent=2))
 else:
  print(json.dumps(verify_pyz(root, pyz), indent=2))
 return 0
if __name__ == "__main__":
 raise SystemExit(main())
