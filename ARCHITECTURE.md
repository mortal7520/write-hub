# WriteHub Architecture (v4.0.0)
Standalone zero-dependency Python >= 3.10 stdlib + ES2022 modular writing terminal (`:5292`), peer to CollabHub (`:5290`).

## 6-Layer Detachable Micro-Kernel (`modules.json`)
- **L0 Kernel (`writehub/kernel/`)**: `fast_core.py` (`DocumentIR`, `blake2s` cache), `tokenizer.py` (CJK+Latin reading-beat + `PMI` compounds), `_pack_compiler.py` & `rule_engine.py` (Prefix-Trie `_sre` + `"md"` dialogue mask, `651` rules), `_quant.py` & `evidence_lock.py`, `transcreate_ir.py`, `store.py` + `migrations.py` (`user_version=4`), `module_bus.py`, `arch_linter.py`, `telemetry.py`, `sanitize_audit.py`.
- **L1 Specialist Plugins (`writehub/plugins/`, 17 detachable slots)**: `vitality_guard`, `dynamic_rubric` (`zlib` `NCD` + `PARL`), `research_engine`, `manuscript_engine` (`.md`/`.tex`/`.typ`/`.qmd` + Requirement Traceability Matrix (`RTM`)), `xray_engine`, `revision_guard` (negation & epistemic locks), `claim_graph` (5-tuple numeric entailment), `canon_engine` (incremental delta + opt-in `SVO`), `stylometry_v2`, `voice_dna`, `editorial_council`, `compliance_guard`, `conversion_engine`, `span_lock`, `script_bridge`, `degeneration_guard`, `translationese_guard`, `preference_learner` (`CIPHER` $k$-NN), `copy_arena` (5-judge Bradley-Terry), `polisher_core` + `rewrite_runner` (`163` reversible passes + Private Use Area (`PUA`) checkpoints).
- **L2 Renderers (`writehub/renderers/`)**: Zero-dep Open Office XML (`OOXML`) `docx_native` (`gbt9704` / `academic` / `memo`), `svg_cards.py` (`1080x1440` `SVG`), WeChat 4-theme HTML, `SRT`, slides.
- **L3 External Adapters (`writehub/adapters/`)**: `cite_verifier` (Crossref/OpenAlex/S2/arXiv/DBLP + `GB/T 7714`), `wsc_bridge` (`WebSearchCrawl` / `agent-reach`), `collab_bridge` (`CollabHub` `:5290` consensus), `typst_compiler`.
- **L4 Surfaces (`writehub/surfaces/`)**: `CLI`, `HTTP` `:5292` (`canvas.js` + `gutter.js` + `/api/span-apply` + `<2ms` `/api/hook`), `MCP` `2025-11-25` (`32` tools + `40` prompts + `SEP-1865` UI), `pipeline.py`, `deriver.py` (`14` views), `bootstrap.py`, `inspector.py`, `TUI`.
- **L5 Root Compat Loader (`writehub/__init__.py`)**: PEP 562 + `sys.meta_path` lazy compatibility shim preserving every v1-v3 `writehub.<module>` import (`tombstones`: `writehub/plugins.pyz` retired; optional archive outputs to `dist/plugins.pyz`).

## 5 Governance Pillars
Audit (`wh arch-audit --strict`) | Eval (`wh eval --strict`) | Profile (`wh profile`) | Review (`wh review-pack`) | Upgrade (`wh upgrade-check`)
