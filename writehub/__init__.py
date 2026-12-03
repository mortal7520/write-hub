"""WriteHub v4.0 — Modular plug-and-play omni-context writing & content engineering terminal."""

from __future__ import annotations

import importlib
import importlib.abc
import importlib.machinery
import importlib.util
import sys
from types import ModuleType
from typing import Dict, Optional, Sequence

__version__ = "4.0.0"

LEGACY_MODULE_MAP: Dict[str, str] = {
    "writehub.contracts": "writehub.kernel.contracts",
    "writehub.module_bus": "writehub.kernel.module_bus",
    "writehub.tokenizer": "writehub.kernel.tokenizer",
    "writehub.transcreate_ir": "writehub.kernel.transcreate_ir",
    "writehub.fast_core": "writehub.kernel.fast_core",
    "writehub.polisher": "writehub.kernel.polisher_core",
    "writehub.polisher_core": "writehub.kernel.polisher_core",
    "writehub.registry": "writehub.kernel.registry",
    "writehub.rule_engine": "writehub.kernel.rule_engine",
    "writehub.store": "writehub.kernel.store",
    "writehub.sanitize_audit": "writehub.kernel.sanitize_audit",
    "writehub.arch_linter": "writehub.kernel.arch_linter",
    "writehub.migrations": "writehub.kernel.migrations",
    "writehub.telemetry": "writehub.kernel.telemetry",
    "writehub.inspector": "writehub.surfaces.inspector",
    "writehub.claim_graph": "writehub.plugins.claim_graph",
    "writehub.evidence_lock": "writehub.plugins.evidence_lock",
    "writehub.dynamic_rubric": "writehub.plugins.dynamic_rubric",
    "writehub.stylometry_v2": "writehub.plugins.stylometry_v2",
    "writehub.voice_dna": "writehub.plugins.voice_dna",
    "writehub.preference_learner": "writehub.plugins.preference_learner",
    "writehub.manuscript_engine": "writehub.plugins.manuscript_engine",
    "writehub.canon_engine": "writehub.plugins.canon_engine",
    "writehub.editorial_council": "writehub.plugins.editorial_council",
    "writehub.copy_arena": "writehub.plugins.copy_arena",
    "writehub.compliance_guard": "writehub.plugins.compliance_guard",
    "writehub.conversion_engine": "writehub.plugins.conversion_engine",
    "writehub.degeneration_guard": "writehub.plugins.degeneration_guard",
    "writehub.translationese_guard": "writehub.plugins.translationese_guard",
    "writehub.revision_guard": "writehub.plugins.revision_guard",
    "writehub.span_lock": "writehub.plugins.span_lock",
    "writehub.script_bridge": "writehub.plugins.script_bridge",
    "writehub.vitality_guard": "writehub.plugins.vitality_guard",
    "writehub.xray_engine": "writehub.plugins.xray_engine",
    "writehub.wechat_html": "writehub.renderers.wechat_html",
    "writehub.srt_captions": "writehub.renderers.srt_captions",
    "writehub.markdown_views": "writehub.renderers.markdown_views",
    "writehub.docx_native": "writehub.renderers.docx_native",
    "writehub.svg_cards": "writehub.renderers.svg_cards",
    "writehub.typst_compiler": "writehub.adapters.typst_compiler",
    "writehub.research_engine": "writehub.adapters.research_engine",
    "writehub.collab_bridge": "writehub.adapters.collab_bridge",
    "writehub.rewrite_runner": "writehub.adapters.rewrite_runner",
    "writehub.cite_verifier": "writehub.adapters.cite_verifier",
    "writehub.wsc_bridge": "writehub.adapters.wsc_bridge",
    "writehub.auditor": "writehub.surfaces.auditor",
    "writehub.pipeline": "writehub.surfaces.pipeline",
    "writehub.bootstrap": "writehub.surfaces.bootstrap",
    "writehub.blueprints": "writehub.surfaces.blueprints",
    "writehub.longform_planner": "writehub.surfaces.longform_planner",
    "writehub.recipes": "writehub.surfaces.recipes",
    "writehub.deriver": "writehub.surfaces.deriver",
    "writehub.batch_runner": "writehub.surfaces.batch_runner",
    "writehub.cli": "writehub.surfaces.cli",
    "writehub.mcp_server": "writehub.surfaces.mcp_server",
    "writehub.http_server": "writehub.surfaces.http_server",
    "writehub.hooks": "writehub.surfaces.hooks",
    "writehub.hud": "writehub.surfaces.hud",
    "writehub.tui": "writehub.surfaces.tui",
}


class _LegacyAliasLoader(importlib.abc.InspectLoader):
    def __init__(self, alias_name: str, target_name: str) -> None:
        self.alias_name = alias_name
        self.target_name = target_name
        self._orig_attrs: Optional[tuple[str, Optional[str], Any]] = None

    def create_module(self, spec: importlib.machinery.ModuleSpec) -> ModuleType:
        _ = spec
        mod = importlib.import_module(self.target_name)
        self._orig_attrs = (mod.__name__, mod.__package__, mod.__spec__)
        sys.modules[self.alias_name] = mod
        pkg = sys.modules.get("writehub")
        if pkg is not None:
            setattr(pkg, self.alias_name.rsplit(".", 1)[-1], mod)
        return mod

    def exec_module(self, module: ModuleType) -> None:
        if self._orig_attrs is not None:
            module.__name__, module.__package__, module.__spec__ = self._orig_attrs
        sys.modules[self.alias_name] = module

    def is_package(self, fullname: str) -> bool:
        _ = fullname
        spec = importlib.util.find_spec(self.target_name)
        return bool(spec and spec.submodule_search_locations is not None)

    def get_source(self, fullname: str) -> str:
        _ = fullname
        return (
            f"import importlib as _il, sys as _s\n"
            f"_m = _il.import_module({self.target_name!r})\n"
            f"globals().update({{k: v for k, v in _m.__dict__.items() if k not in ('__name__', '__spec__', '__package__', '__loader__')}})\n"
            f"if __name__ == '__main__' and hasattr(_m, 'main'):\n"
            f"    raise SystemExit(_m.main())\n"
        )

    def get_code(self, fullname: str) -> Any:
        return compile(self.get_source(fullname), f"<alias:{fullname}>", "exec")


class _LegacyAliasFinder(importlib.abc.MetaPathFinder):
    _writehub_alias_finder = True

    def find_spec(
        self,
        fullname: str,
        path: Optional[Sequence[str]],
        target: Optional[ModuleType] = None,
    ) -> Optional[importlib.machinery.ModuleSpec]:
        _ = (path, target)
        target_name = LEGACY_MODULE_MAP.get(fullname)
        if target_name is None:
            return None
        try:
            target_spec = importlib.util.find_spec(target_name)
        except ModuleNotFoundError:
            target_spec = None
        if target_spec is None:
            return None
        return importlib.machinery.ModuleSpec(
            fullname,
            _LegacyAliasLoader(fullname, target_name),
            origin=target_spec.origin,
            is_package=target_spec.submodule_search_locations is not None,
        )


sys.meta_path[:] = [f for f in sys.meta_path if not getattr(f, "_writehub_alias_finder", False)]
sys.meta_path.insert(0, _LegacyAliasFinder())


def __getattr__(name: str) -> ModuleType:
    target_name = LEGACY_MODULE_MAP.get(f"writehub.{name}")
    if target_name is not None:
        mod = importlib.import_module(target_name)
        sys.modules.setdefault(f"writehub.{name}", mod)
        globals()[name] = mod
        return mod
    raise AttributeError(f"module 'writehub' has no attribute {name!r}")


__all__ = ["LEGACY_MODULE_MAP", "__version__"]
