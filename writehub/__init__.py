"""WriteHub v6.0 — Modular plug-and-play omni-context writing & content engineering terminal."""

from __future__ import annotations

import importlib
import importlib.abc
import importlib.machinery
import importlib.util
import sys
from types import ModuleType
from typing import Any, Dict, Optional, Sequence

__version__ = "6.0.0"

_LEGACY_GROUPS = {
    "kernel": (
        "contracts module_bus tokenizer transcreate_ir fast_core polisher_core registry "
        "rule_engine store sanitize_audit arch_linter migrations telemetry "
    ).split(),
    "surfaces": (
        "inspector auditor pipeline bootstrap blueprints longform_planner recipes deriver "
        "batch_runner cli mcp_server http_server hooks hud tui lsp_server "
    ).split(),
    "plugins": (
        "claim_graph evidence_lock provenance_boundary dynamic_rubric stylometry_v2 voice_dna preference_learner "
        "manuscript_engine canon_engine editorial_council copy_arena compliance_guard "
        "conversion_engine degeneration_guard translationese_guard revision_guard span_lock "
        "script_bridge vitality_guard xray_engine editorial_playbooks data_bound_prose "
        "four_state_verifier argument_forensics fiction_craft "
    ).split(),
    "renderers": (
        "wechat_html srt_captions markdown_views docx_native svg_cards epub_native pro_exports "
        "script_fdx speech_media "
    ).split(),
    "adapters": (
        "typst_compiler research_engine collab_bridge rewrite_runner cite_verifier wsc_bridge "
        "local_kb local_resources capture_pipeline draftbox_hub local_gpu_engine "
    ).split(),
}
LEGACY_MODULE_MAP: Dict[str, str] = {
    f"writehub.{name}": f"writehub.{group}.{name}"
    for group, names in _LEGACY_GROUPS.items()
    for name in names
}
LEGACY_MODULE_MAP["writehub.polisher"] = "writehub.kernel.polisher_core"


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
