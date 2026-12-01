# WriteHub Specification (OpenSpec v1.0)

> Status: Active Contract | Companion to CollabHub (port 5290) | Standalone Port: 5292 | License: MIT

## 1. Mission & Positioning

**WriteHub** is a zero-dependency, local-first **Universal Writing, Copywriting, and Prose Engineering Terminal** for coding agents and human writers. It replaces scattered prompt fragments, fragile keyword blacklists, and ad-hoc editing scripts with an executable multi-gate pipeline accessible via CLI (`wh` / `write-hub`), Python library, JSON-RPC 2.0 MCP Server + SEP-1865 App, A2A-discoverable REST API (`127.0.0.1:5292`), and a 4-workspace Editorial Web Studio.

WriteHub stands beside **CollabHub**:
- **CollabHub (5290)** owns multi-agent engineering orchestration, Dual-Graph code impact, Git worktrees, and execution approvals.
- **WriteHub (5292)** owns every word written on the machine: task routing, pre-write brief compilation, voice DNA extraction, multi-register stylometry, evidence fact-locking, ad-law and platform compliance, multi-channel derivation, and repository leak sanitization before GitHub publication.
- Both run independently. When CollabHub is offline, WriteHub continues operating locally with zero degraded core functionality. When both are online, WriteHub exchanges SHA-256 audit receipts and spoiler-free cross-family review briefs with CollabHub.

## 2. Scope, Goals, and Non-Goals

### Goals
1. Cover **12 orthogonal writing domains** (`novel_male`, `novel_female`, `drama_vertical`, `wechat_article`, `xhs_cards`, `short_video_script`, `ecommerce_listing`, `overseas_en_copy`, `tech_security_report`, `general_prose_biz`, `everyday_writing`, `open_source_launch`).
2. Enforce strict **register and medium firewalls** so screenplay tags, e-commerce urgency, or chatbot filler never bleed into fiction, formal specs, or daily correspondence.
3. Require **pre-write brief compilation** (`compile_writing_brief`) before multi-section drafting so structural units, evidence anchors, and audience constraints are locked upfront.
4. Provide **100% deterministic, zero-runtime-dependency core engines** in Python 3.10+ stdlib plus an offline-capable ES2022 Web Studio (`public/`).
5. Guarantee **clean-room MIT licensing** and zero leakage of local machine paths, private business rules, or credentials via `writehub sanitize`.

### Non-Goals
- WriteHub does not replace external LLM providers or make outbound API calls to proprietary LLM endpoints from core Python modules.
- WriteHub never stores machine-specific secrets, browser cookies, or personal business blacklists inside the open-source repository; those live exclusively in user-local overlay directories (`WRITEHUB_HOME/local/`).
- WriteHub never forces clinical, legal, or formal technical writing into fake-casual colloquial tone.

## 3. Six-Stage Prose & Copywriting Pipeline

1. **Route (`registry.py`)**: Classify task prompt or draft into one of the 12 domains and load its register constraints, length bounds, and forbidden cross-domain markers.
2. **Pre-Write Brief (`blueprints.py`)**: Run Situation A/B/C diagnosis, assemble structural beats, extract `EvidenceLedger` facts, and optionally bind a corpus-derived `voice_dna` profile.
3. **Rule Pack & Protected-Span Lint (`rule_engine.py`)**: Mask YAML frontmatter, fenced/inline code, URLs, blockquotes, and file paths; evaluate declarative JSON packs (`existence`, `substitution`, `occurrence`, `repetition`, `conditional`, `metric`) plus secret/residual artifact checks.
4. **Quantitative Stylometry & Voice Audit (`stylometry_v2.py`, `voice_dna.py`)**: Measure sentence burstiness (CV), adjacent delta, long pre-nominal modifier chains, `-de` manner-adverb density, contrast symmetry, adaptive bigram MATTR, model-family fingerprint tells, and voice drift while protecting locked anchor spans.
5. **Evidence, Compliance & Script Verification (`evidence_lock.py`, `compliance_guard.py`, `conversion_engine.py`, `script_bridge.py`, `span_lock.py`, `canon_engine.py`)**: Block claim inflation, emit `[NEED: ...]` unlock prompts for missing data, enforce ad-law/homophone/internal-leak rules, compute spoken CPM pacing, prevent overlapping span edits, and validate story continuity (`CanonIR`).
6. **Multi-Channel Derive & Cold-Read (`deriver.py`, `editorial_council.py`, `collab_bridge.py`)**: Derive WeChat 2026 safe inline HTML, Xiaohongshu 3:4 card decks, 9:16 spoken scripts, peer-seller listings, and bilingual summaries from one canonical master; produce 4-persona cold-read review packets and CollabHub SHA-256 handoff payloads.

## 4. External Interfaces & Verification Bar

- **CLI**: `write-hub` / `wh` supporting `doctor`, `domains`, `route`, `init`, `brief`, `lint`, `fact-lock`, `derive`, `audit`, `voice-dna`, `canon-check`, `sanitize`, `collab-status`, `serve`, `tui`, `mcp`.
- **HTTP (`127.0.0.1:5292`)**: `GET /`, `GET /health`, `GET /.well-known/agent-card.json`, `GET /api/domains`, `GET /api/plugins`, `GET /api/runs`, `POST /api/route`, `POST /api/brief`, `POST /api/lint`, `POST /api/fact-lock`, `POST /api/audit`, `POST /api/derive`, `POST /api/voice-dna`, `POST /api/canon`, `POST /api/collab/handoff`, `POST /mcp`.
- **MCP (`stdio` + `/mcp`)**: JSON-RPC 2.0 `tools/list`, `tools/call`, and SEP-1865 `resources/list` + `resources/read` (`ui://write-hub/studio.html`).
- **Pass Criteria**:
  - 100% unit test pass on both Windows and Linux (Python 3.10+).
  - 7/7 specialist peer plugins loaded via `discover_plugins()`.
  - `sanitize [path] --strict` exits 0 with zero private path, credential, copyleft, or middle-dot findings.
  - Web Studio passes headless desktop (`1440x900`) and mobile (`390x844`) audits with zero console errors, zero external CDN requests, and zero horizontal overflow.
