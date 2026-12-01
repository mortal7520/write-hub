# WriteHub Specification (OpenSpec v2.0)

> Status: Active Contract | Companion to CollabHub (port 5290) | Standalone Port: 5292 | License: MIT

## 1. Mission & Positioning

**WriteHub** is a zero-dependency, local-first **Autonomous Writing, Deterministic Polishing, Preference-Learning, and Copywriting Terminal** for AI coding agents and human writers. It replaces scattered prompt fragments, fragile keyword blacklists, and destructive regex sweeps with an executable, structure-preserving multi-gate pipeline accessible via CLI (`wh` / `write-hub`), Python library, JSON-RPC 2.0 MCP Server + SEP-1865 App (profile-filtered 20 tools), A2A-discoverable REST API (`127.0.0.1:5292`), host lifecycle hooks/HUD, and a 6-workspace Editorial Web Studio.

WriteHub stands beside **CollabHub**:
- **CollabHub (5290)** owns multi-agent engineering orchestration, Dual-Graph code impact, Git worktrees, and execution approvals.
- **WriteHub (5292)** owns every word written on the machine: task routing, everyday correspondence/note blueprints, long-form STORM + AgentWrite planning, structural-invariant deterministic polishing, continuous PRELUDE/CIPHER preference evolution, voice DNA extraction, multi-register stylometry, atomic SAFE fact verification, ad-law and platform compliance, Bradley-Terry variant ranking, multi-channel derivation, and repository leak sanitization before GitHub publication.
- Both run independently. When CollabHub is offline, WriteHub continues operating locally with zero degraded core functionality. When both are online, WriteHub exchanges SHA-256 audit receipts and spoiler-free cross-family review briefs with CollabHub.

## 2. Scope, Goals, and Non-Goals

### Goals
1. Cover **12 orthogonal writing domains** (`novel_male`, `novel_female`, `drama_vertical`, `wechat_article`, `xhs_cards`, `short_video_script`, `ecommerce_listing`, `overseas_en_copy`, `tech_security_report`, `general_prose_biz`, `everyday_writing`, `open_source_launch`).
2. Enforce strict **register and medium firewalls** so screenplay tags, e-commerce urgency, or chatbot filler never bleed into fiction, formal specs, or daily correspondence, while exempting legitimate legal/technical/contractual register terms.
3. Preserve structural invariants (`frontmatter`, exact-length code fences, inline code spans, balanced-paren URLs, Markdown tables, heading anchors) **byte-identically** during deterministic polishing (`polisher.py`).
4. Learn continuously and non-destructively from real human diff edits (`PRELUDE`/`CIPHER` + `AnchorWheel` `RECENT_USER_EDITS.md`) through epistemic lifecycle promotion (`speculative -> observed -> verified`), SQLite FTS5/BM25 memory retrieval with lineage (`supersedes_slug`), and opt-in telemetry metadata (`otlp_spans`).
5. Provide **100% deterministic, zero-runtime-dependency core engines** in Python 3.10+ stdlib plus an offline-capable ES2022 Web Studio (`public/`).
6. Guarantee **clean-room MIT licensing** and zero leakage of local machine paths, private business rules, or credentials via `writehub sanitize`.

### Non-Goals
- WriteHub does not replace external LLM providers or make outbound API calls to proprietary LLM endpoints from core Python modules.
- WriteHub never stores machine-specific secrets, browser cookies, or personal business blacklists inside the open-source repository; those live exclusively in user-local overlay directories (`WRITEHUB_HOME/local/`).
- WriteHub never forces clinical, legal, or formal technical writing into fake-casual colloquial tone.

## 3. Seven-Stage Prose, Polish & Evolution Pipeline

1. **Route & Everyday Triage (`registry.py`, `polisher.py`, `recipes.py`)**: Classify task prompt or draft into one of the 12 domains, match relevant structured recipes (24 built-in), or compile tailored `everyday_writing` blueprints (`recipient x intent`).
2. **Pre-Write Brief & Long-Form DAG (`blueprints.py`, `longform_planner.py`)**: Run Situation A/B/C diagnosis, assemble structural beats, compile multi-perspective STORM outlines + integer-partitioned AgentWrite word-budget schedules (`sum == target_words`), extract `EvidenceLedger` facts, and inject top learned CIPHER rules + voice DNA profile.
3. **Deterministic Structural Polisher (`polisher.py`)**: Mask protected spans into Private Use Area tokens (`\uE000WH...`), normalize CJK typography and safe AI/translationese tells across 5 intensity modes (`subtle`, `balanced`, `full`, `voice-match`, `formal-safe`), restore invariants, and auto-rollback on byte checksum mismatch.
4. **Rule Pack & Protected-Span Lint (`rule_engine.py`, `packs/*.json`)**: Mask protected regions and evaluate 17 declarative JSON packs (`existence`, `substitution`, `occurrence`, `repetition`, `conditional`, `metric`) plus secret and residual-citation scanners.
5. **11 Specialist Audit Engines (`contracts.discover_plugins()`)**: Execute stylometry v2 (`edit_mode` deltas), Voice DNA drift guard, 4-persona editorial council (filtering over-defensive hedging objections), compliance guard, conversion & spoken CPM engine, anti-overlap span lock, 9:16 script bridge, degeneration guard, Chinese translationese guard, preference learner, and Bradley-Terry Copy Arena.
6. **Evidence, Atomic Claim Graph & Canon (`evidence_lock.py`, `claim_graph.py`, `canon_engine.py`)**: Decompose claims via SAFE/FActScore, align claims against `EvidenceLedger`, emit `[NEED: ...]` unlock prompts, and verify story continuity (`CanonIR`).
7. **Multi-Channel Derive, Diff Evolution & Federation (`deriver.py`, `collab_bridge.py`, `hooks.py`, `hud.py`)**: Derive WeChat 2026 safe inline HTML, Xiaohongshu 3:4 card decks, 9:16 spoken scripts, marketplace listings, and bilingual summaries; capture diff rules into SQLite WAL store; and emit CollabHub SHA-256 handoff payloads.

## 4. External Interfaces & Verification Bar

- **CLI**: `write-hub` / `wh` supporting `doctor`, `domains`, `route`, `init`, `brief`, `polish`, `everyday`, `learn-diff`, `plan-longform`, `claim-graph`, `arena`, `recipes`, `memory`, `lint`, `fact-lock`, `derive`, `audit`, `voice-dna`, `canon-check`, `sanitize`, `collab-status`, `hook`, `hud`, `serve`, `tui`, `mcp`.
- **HTTP (`127.0.0.1:5292`)**: `GET /`, `GET /health`, `GET /llms.txt`, `GET /manifest.webmanifest`, `GET /.well-known/agent-card.json`, `GET /api/domains`, `GET /api/plugins`, `GET /api/recipes`, `GET /api/runs`, `GET /api/memories`, `GET /api/voice-profiles`, `GET /api/traces/otlp`, `POST /api/route`, `POST /api/brief`, `POST /api/polish`, `POST /api/everyday`, `POST /api/learn-diff`, `POST /api/plan-longform`, `POST /api/claim-graph`, `POST /api/arena`, `POST /api/lint`, `POST /api/fact-lock`, `POST /api/audit`, `POST /api/derive`, `POST /api/voice-dna`, `POST /api/canon`, `POST /api/collab/handoff`, `GET/POST /mcp`.
- **MCP (`stdio` + `/mcp`)**: JSON-RPC 2.0 with 20 tools across `--profile core|studio|full` (10 / 16 / 20), `_format="toon"` compact encoding, and SEP-1865 UI resources (`ui://write-hub/studio.html`).
- **Pass Criteria**:
  - 100% unit test pass on both Windows and Linux (Python 3.10+).
  - 11/11 specialist peer plugins loaded via `discover_plugins()`.
  - `sanitize [path] --strict` exits 0 with zero private path, credential, copyleft, or middle-dot findings.
  - Web Studio passes headless desktop (`1440x900`) and mobile (`390x844`) audits across all 6 workspaces with zero console errors, zero external CDN requests, and zero horizontal overflow.
