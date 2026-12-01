<div align="center">

# WriteHub v2.0

**Local-first, zero-dependency autonomous writing, deterministic polishing, preference-learning, and copywriting terminal (`CLI + 6-Workspace Web Studio + ANSI TUI + MCP + A2A + HTTP :5292 + Hooks/HUD`).**

[![Zero Runtime Dependencies](https://img.shields.io/badge/python-%3E%3D3.10_stdlib_only-2e6b4e?style=flat)](./pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-b85a3a?style=flat)](./LICENSE)
[![Interactive Web Studio](https://img.shields.io/badge/studio-live_demo-181715?style=flat)](https://mortal7520.github.io/write-hub/)

[English](./README.md) | [**简体中文**](./README.zh-CN.md) | [**Architecture**](./ARCHITECTURE.md) | [**Spec**](./SPEC.md) | [**Design**](./DESIGN.md) | [**Changelog**](./CHANGELOG.md)

</div>

---

## Why WriteHub v2?

Most AI writing helpers fail in two opposite ways: either a loose prompt washes formal specs, technical reports, product listings, and daily emails into identical chatbot filler, or destructive rewriting silently corrupts Markdown code fences, URLs, benchmarks, prices, and file counts.

WriteHub v2.0 converges every writing, polishing, correspondence, fact-checking, and copywriting workflow into a **zero-runtime-dependency Python >= 3.10 standard library terminal** and vanilla ES2022 Web Studio:

1. **12 Orthogonal Domains, Everyday Triage & 24 Recipes** - Routes tasks across `novel_male`, `novel_female`, `drama_vertical`, `wechat_article`, `xhs_cards`, `short_video_script`, `ecommerce_listing`, `overseas_en_copy`, `tech_security_report`, `general_prose_biz`, `everyday_writing` (`compose_everyday_blueprint`), and `open_source_launch`, backed by 24 structured recipes and 17 declarative rule packs.
2. **Deterministic Structure-Preserving Polisher (`wh polish`)** - Masks YAML frontmatter, nested backtick/tilde code fences, inline code spans, balanced-paren URLs, pipe tables, and heading anchors into Private Use Area tokens (`\uE000WH...`), applies 5 polishing modes (`subtle`, `balanced`, `full`, `voice-match`, `formal-safe`) + CJK typography normalization, and auto-rolls back on any structural checksum drift.
3. **11 Pluggable Specialist Engines (`11/11` Stdlib Core)** - `stylometry_v2` (with `arXiv:2608.27855` `edit_mode` deltas), `voice_dna`, `editorial_council`, `compliance_guard`, `conversion_engine`, `span_lock`, `script_bridge`, `degeneration_guard` (traces/loops/zero-width), `translationese_guard` (Chinese `的`-chains & formal exemptions), `preference_learner` (`PRELUDE`/`CIPHER` + `AnchorWheel` diff ingestion), and `copy_arena` (Schwartz 5 stages + 14 funnel modules + Bradley-Terry pairwise tournament).
4. **Atomic Claim Graph & Long-Form DAG (`wh claim-graph`, `wh plan-longform`)** - Decomposes drafts via `SAFE`/`FActScore` (`factuality_f1` + `[NEED: ...]` unlock blocks) and generates multi-perspective `STORM` outlines with exact-sum `AgentWrite` word-budget schedules and 22 web-novel subgenres.
5. **Continuous Preference Evolution & Governed Memory** - Captures real human diff edits (`wh learn-diff`), promotes rules across `speculative -> observed -> verified`, retrieves project writing memories via SQLite FTS5 / CJK-bigram BM25 with `supersedes_slug` lineage, and records metadata-only OTLP GenAI spans (`/api/traces/otlp`).
6. **6-Workspace Web Studio & Sibling CollabHub Bridge** - Runs standalone on `127.0.0.1:5292` (plus offline `?demo=1` mode on GitHub Pages) while cooperating loosely with sibling [CollabHub](https://github.com/mortal7520/collab-hub) (`127.0.0.1:5290`) via A2A agent cards, `/llms.txt`, SEP-1865 MCP Apps, and SHA-256 handoff contracts.

---

## 30-Second Quickstart

Requires **Python >= 3.10** (zero `pip install` packages required).

```bash
git clone https://github.com/mortal7520/write-hub.git
cd write-hub

# Inspect system health, 12 domains, 17 rule packs, 24 recipes, and 11 loaded plugins
python -m writehub.cli doctor --json

# Polish Markdown deterministically while preserving code, URLs, and tables byte-identically
python -m writehub.cli polish examples/sample_brief.md --mode balanced --json

# Plan an everyday email/message or compile a pre-write blueprint
python -m writehub.cli everyday --prompt "Reply to confirm Friday API release schedule" --recipient peer --intent confirm --json
python -m writehub.cli brief --prompt "Write a GitHub README for a zero-dep CLI" --evidence examples/sample_evidence.txt --json

# Plan long-form content or rank copy variants with Bradley-Terry tournament
python -m writehub.cli plan-longform --prompt "Write a deep systems architecture retrospective" --words 4000 --json
python -m writehub.cli audit examples/sample_brief.md --domain ecommerce_listing --evidence examples/sample_evidence.txt --json

# Launch the 6-workspace Warm Paper Web Studio at http://127.0.0.1:5292
python -m writehub.cli serve --port 5292

# Run pre-release sanitization check (personal paths, secrets, copyleft, middle dots)
python -m writehub.cli sanitize . --strict --json
```

---

## Interfaces

| Surface | Entry | Capabilities |
| --- | --- | --- |
| CLI (`write-hub` / `wh`) | `python -m writehub.cli <cmd>` | `doctor`, `domains`, `route`, `init`, `brief`, `polish`, `everyday`, `learn-diff`, `plan-longform`, `claim-graph`, `arena`, `recipes`, `memory`, `lint`, `fact-lock`, `derive`, `audit`, `voice-dna`, `canon-check`, `sanitize`, `collab-status`, `hook`, `hud`, `tui`, `serve`, `mcp` |
| Editorial Web Studio | `http://127.0.0.1:5292` | 6-workspace Warm Paper & Ink UI (`studio`, `polish`, `audit`, `derive`, `voice`, `recipes`), light/dark theme, EN/ZH toggle, `Ctrl+K`, static `?demo=1` |
| Stdio & HTTP MCP | `wh mcp --profile full` / `POST /mcp` | JSON-RPC 2.0 with 20 tools (`core`=10, `studio`=16, `full`=20), `_format="toon"`, session headers, and SEP-1865 UI (`ui://write-hub/studio.html`) |
| Discovery & Telemetry | `GET /.well-known/agent-card.json`, `/llms.txt`, `/api/traces/otlp` | A2A v1.0 Agent Card, AI agent discovery index, and OTLP GenAI metadata traces |

Preview client MCP, skill, policy, and hook configuration (dry-run by default):

```bash
python scripts/sync_clients.py
```

---

## Documentation

- [Architecture](./ARCHITECTURE.md)
- [OpenSpec v2.0 Contract](./SPEC.md)
- [Design System](./DESIGN.md)
- [Upstream Reuse Matrix](./docs/UPSTREAM-REUSE.md)
- [Research Absorption Matrix](./docs/RESEARCH-ABSORPTION-MATRIX.md)
- [Changelog](./CHANGELOG.md)

## License

[MIT](./LICENSE)
