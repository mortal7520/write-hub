# Changelog

All notable changes to WriteHub are documented in this file.

## [2.0.0] - 2026-12-01

### Added
- **Deterministic Structural Polisher (`writehub/polisher.py`)**: Added 5 intensity modes (`subtle`, `balanced`, `full`, `voice-match`, `formal-safe`), PUA invariant masking (`\uE000WH...`) with byte-identical preservation + auto-rollback for frontmatter, nested backtick/tilde code fences, inline code spans, balanced-paren URLs, Markdown tables, and heading anchors, plus CJK typography normalization and `compose_everyday_blueprint()` for daily emails, replies, and notes.
- **Chinese Translationese & Degeneration Guards (`writehub/translationese_guard.py`, `writehub/degeneration_guard.py`)**: Added Specialist Plugins #8 and #9 covering zero-width characters, reasoning-trace/citation residue, verbatim/adjacent loops, censored-pinyin checks with acronym/unit immunity (`VIP`, `3cm`, `iPhone`), Chinese `的`-chain analysis with technical compound allowlists, formal/legal nominalization exemptions, `被...所` detection, and `arXiv:2610.36717` over-defensive hedging filtering.
- **PRELUDE/CIPHER Preference Learner & AnchorWheel Evolution (`writehub/preference_learner.py`)**: Added Specialist Plugin #10 extracting positive/negative writing preferences from real user edits, ingesting AnchorWheel `RECENT_USER_EDITS.md` logs with SHA-256 deduplication, and promoting rules across `speculative -> observed -> verified`.
- **SAFE Claim-Evidence Graph & Long-Form DAG (`writehub/claim_graph.py`, `writehub/longform_planner.py`)**: Added atomic claim decomposition with `factuality_precision`, `factuality_recall`, and `factuality_f1` plus STORM multi-perspective outlining, exact-sum AgentWrite word-budget DAG partitioning, and 22 web-novel subgenre templates.
- **Copy Arena & 24 Composable Recipes (`writehub/copy_arena.py`, `writehub/recipes.py`)**: Added Specialist Plugin #11 implementing Schwartz 5 awareness stages, 14 commercial funnel modules, 5-slide visual briefs, Bradley-Terry pairwise tournament ranking, and 24 built-in editorial recipes.
- **SQLite FTS5/CJK-BM25 Memory Lineage & OTLP GenAI Spans (`writehub/store.py`)**: Added 5 v2 tables (`voice_profiles`, `writing_memories`, `edit_diff_events`, `writing_projects`, `otlp_spans`), `supersedes_slug` / `superseded_by` governed lineage, and `GET /api/traces/otlp`.
- **Expanded Interfaces & 6-Workspace Web Studio v2**: Expanded CLI to 26 commands (`polish`, `everyday`, `learn-diff`, `plan-longform`, `claim-graph`, `arena`, `recipes`, `memory`, `hook`, `hud`), MCP Server to 20 tools across `core|studio|full` profiles, HTTP Server with `/llms.txt`, `/manifest.webmanifest`, session-aware `/mcp`, and v2 `/api/*` endpoints, lifecycle hooks (`SessionStart`, `PostToolUse`, `Stop`) + TrueColor status HUD, and a 6-workspace Web Studio (`studio`, `polish`, `audit`, `derive`, `voice`, `recipes`).

### Changed
- Bumped package version to `2.0.0` (`SCHEMA_VERSION = "writehub_v2"`) with `11/11` specialist plugins loaded via `discover_plugins()`.
- Extended `writehub/stylometry_v2.py` with `edit_mode`, `lexical_density`, `char_entropy`, and edit-mode deltas (`arXiv:2608.27855`), and `writehub/auditor.py` with `writer_surgical_brief` + atomic `claim_graph`.
- Hardened `scripts/sync_clients.py` non-destructive Claude `settings.json` hook merging and cross-platform command escaping.

## [1.0.0] - 2026-11-29

### Added
- Initial clean-room MIT release of WriteHub: 12 orthogonal domains, Situation A/B/C pre-write blueprint compiler, EvidenceLedger fact locking with `[NEED: ...]` unlock blocks, 7 specialist plugins (`stylometry_v2`, `voice_dna`, `editorial_council`, `compliance_guard`, `conversion_engine`, `span_lock`, `script_bridge`), declarative rule packs, event-sourced story canon engine, multi-channel deriver, CLI (`wh`), ANSI TUI, MCP Server + SEP-1865 App, HTTP Studio (:5292), CollabHub A2A/handoff bridge, and repository sanitization gate (`writehub sanitize`).
