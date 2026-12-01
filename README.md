<div align="center">

# WriteHub

**Local-first, zero-dependency universal writing, copywriting, and prose engineering terminal (`CLI + Web Studio + ANSI TUI + MCP + A2A + HTTP :5292`).**

[![Zero Runtime Dependencies](https://img.shields.io/badge/python-%3E%3D3.10_stdlib_only-2e6b4e?style=flat)](./pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-b85a3a?style=flat)](./LICENSE)
[![Interactive Web Studio](https://img.shields.io/badge/studio-live_demo-181715?style=flat)](https://mortal7520.github.io/write-hub/)

[English](./README.md) | [**简体中文**](./README.zh-CN.md) | [**Architecture**](./ARCHITECTURE.md) | [**Spec**](./SPEC.md) | [**Design**](./DESIGN.md)

</div>

---

## Why WriteHub?

Most AI writing helpers fail in two opposite ways: either a loose prompt washes formal specs, product listings, and daily emails into identical chatbot filler, or style rewriting silently invents benchmarks, prices, and file counts that never existed.

WriteHub turns writing into a deterministic **6-stage local terminal** built purely on Python >= 3.10 standard library (zero runtime packages) and vanilla ES2022 Web Studio assets:

1. **12 Orthogonal Domains & Register Firewalls** - Routes prompts across `novel_male`, `novel_female`, `drama_vertical`, `wechat_article`, `xhs_cards`, `short_video_script`, `ecommerce_listing`, `overseas_en_copy`, `tech_security_report`, `general_prose_biz`, `everyday_writing`, and `open_source_launch` while blocking cross-domain bleed.
2. **Pre-Write Blueprint Compiler (`writehub brief`)** - Diagnoses Situation A/B/C before drafting, compiles structural beats, locks `EvidenceLedger` facts upfront, and binds optional author `voice_dna` profiles.
3. **7 Pluggable Specialist Engines (`7/7` Stdlib Core)** - Multi-register stylometry (`stylometry_v2`), `Voice-Dissolver` protected-span preservation (`voice_dna`), 4-persona cold-read council + pairwise Elo (`editorial_council`), Ad-Law & internal-leak checks (`compliance_guard`), Seven-Sweeps + spoken CPM pacing (`conversion_engine`), anti-overlap edit locking (`span_lock`), and 9:16 audiovisual linting (`script_bridge`).
4. **Evidence Fact-Lock & `[NEED: ...]` Gap Unlocks** - Extracts numbers, prices, versions, dates, URLs, and HTTP statuses into an immutable ledger and refuses fabricated superlatives or silent metric inflation.
5. **Single-Master Multi-Channel Deriver** - Compiles one canonical master into WeChat editor-safe inline HTML (`<section><p>`), Xiaohongshu 3:4 card JSON, `[Visual | Sec | Spoken]` short-video beats, grounded SKU copy, and bilingual docs.
6. **Warm Paper Editorial Studio & Sibling CollabHub Bridge** - Runs standalone on `127.0.0.1:5292` (plus offline static mode on GitHub Pages) while cooperating loosely with sibling [CollabHub](https://github.com/mortal7520/collab-hub) (`127.0.0.1:5290`) via A2A agent cards, SEP-1865 MCP Apps, and SHA-256 handoff contracts.

---

## 30-Second Quickstart

Requires **Python >= 3.10** (zero `pip install` packages required).

```bash
git clone https://github.com/mortal7520/write-hub.git
cd write-hub

# Inspect system health, 12 domains, 15 rule packs, and 7 loaded specialist plugins
python -m writehub.cli doctor --json

# Compile a pre-write blueprint before drafting
python -m writehub.cli brief --prompt "Write a GitHub README for a zero-dep CLI" --evidence examples/sample_evidence.txt --json

# Run the unified 6-gate audit against locked evidence
python -m writehub.cli audit examples/sample_brief.md --domain ecommerce_listing --evidence examples/sample_evidence.txt --json

# Derive WeChat HTML, XHS cards, spoken video beats, and grounded listing from one master
python -m writehub.cli derive examples/sample_brief.md --targets wechat,xhs,short_video,ecommerce --evidence examples/sample_evidence.txt --out out/demo

# Launch the 4-workspace Warm Paper Web Studio at http://127.0.0.1:5292
python -m writehub.cli serve --port 5292

# Run pre-release sanitization check (personal paths, secrets, copyleft, middle dots)
python -m writehub.cli sanitize . --json
```

---

## Interfaces

| Surface | Entry | Capabilities |
| --- | --- | --- |
| CLI (`write-hub` / `wh`) | `python -m writehub.cli <cmd>` | `doctor`, `domains`, `route`, `init`, `brief`, `lint`, `fact-lock`, `derive`, `audit`, `voice-dna`, `canon-check`, `sanitize`, `collab-status`, `tui`, `serve`, `mcp` |
| Editorial Web Studio | `http://127.0.0.1:5292` | 4-workspace Warm Paper & Ink UI (`Write & Brief`, `Audit & Surgery`, `Multi-Channel Derive`, `Voice Vault & CollabHub`), light/dark theme, EN/ZH toggle, `Ctrl+K`, static `?demo=1` |
| Stdio & HTTP MCP | `write-hub mcp` / `POST /mcp` | JSON-RPC 2.0 with 12 tools, `_format="toon"`, and SEP-1865 UI resources (`ui://write-hub/studio.html`) |
| A2A Discovery | `GET /.well-known/agent-card.json` | Machine-readable A2A v1.0 Agent Card for peer orchestration |

Preview client MCP configuration (dry-run by default):

```bash
python scripts/sync_clients.py
```

---

## License

[MIT](./LICENSE)
