# WriteHub Architecture (v3.0.0)
Standalone Python >= 3.10 stdlib + ES2022 terminal (`:5292`), peer to CollabHub (`:5290`).

## Layered Design
- **L0 Surfaces**: CLI (`36` cmds) | Studio `:5292` (`?demo=1`) | TUI | MCP (`29` tools) | A2A | `/llms.txt` | Hooks & HUD
- **L1 Omni-Context (`registry.py`, `recipes.py`, `longform_planner.py`)**: 32 domains across 7 families, 4-axis Context Matrix, 40 recipes, STORM+AgentWrite DAG
- **L2 Automaton Kernel (`fast_core.py`, `rule_engine.py`)**: Single-pass `DocumentIR`, `bisect_right` line index, Prefix-Trie `_sre` automaton, epoch-guarded LRU (`>=100x` warm & batch, `~3x-15x` cold single-pass)
- **L3 Polisher & SAFE (`polisher.py`, `claim_graph.py`)**: PUA-invariant masking + rollback (`formal-safe` math/table lock) + unit-bound atomic claim verification (`[NEED: ...]`)
- **L4 16 Plugins (`writehub/plugins.pyz` PEP 273 + loose core)**: `dynamic_rubric`, `research_engine`, `manuscript_engine`, `xray_engine`, `revision_guard`, `stylometry_v2`, `voice_dna`, `editorial_council`, `compliance_guard`, `conversion_engine`, `span_lock`, `script_bridge`, `degeneration_guard`, `translationese_guard`, `preference_learner`, `copy_arena`
- **L5 Derive & Storage (`deriver.py`, `store.py`)**: 11 views (`wechat` 4 themes, `xhs`, `short_video`, `srt`, `slides`, `academic_abstract`, `rebuttal_matrix`, `ecommerce`, `overseas_en`, `tech_security`, `general_prose`) + SQLite WAL/FTS5 (calibration specs, research dossiers, memories, voice) + OTLP
- **L6 Isolation (`sanitize_audit.py`)**: Scans loose files + `.pyz`/`.zip` members; local overlays stay in `$WRITEHUB_HOME/local/`

## 7 Macro-Families (32 Domains)
Academic/IP (4) | Tech/Agent (4) | Biz/Gov/Legal (6) | Med/Edu/News/L10n (4) | Media/Commerce (6) | AV/Spoken (4) | Narrative/Everyday (4)
