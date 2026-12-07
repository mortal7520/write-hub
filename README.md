<div align="center">

# WriteHub v9.0

**Zero-dependency Python writing orchestrator built on a strict 5-layer / 6-stage architecture, wiring 25 local open-source engines + 8 optional local sibling bridges together with provenance boundary auditing, clause-aware fact & live retraction verification, dialogue-aware Chinese craft, unbounded manuscript RTM, unified LSP, A2A discovery, and a 4-stage local Studio (`:5292`).**

[English](README.md) | [简体中文](README.zh-CN.md) | [Live Static Studio](https://mortal7520.github.io/write-hub/) | [Releases](https://github.com/mortal7520/write-hub/releases)

[![WriteHub CI](https://github.com/mortal7520/write-hub/actions/workflows/ci.yml/badge.svg)](https://github.com/mortal7520/write-hub/actions/workflows/ci.yml)
[![GitHub Pages](https://github.com/mortal7520/write-hub/actions/workflows/pages.yml/badge.svg)](https://mortal7520.github.io/write-hub/)
[![Release](https://img.shields.io/github/v/release/mortal7520/write-hub)](https://github.com/mortal7520/write-hub/releases/latest)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776ab)](pyproject.toml)
[![Dependencies](https://img.shields.io/badge/runtime%20deps-0%20(stdlib%20only)-2f6f4e)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-b85a3a)](LICENSE)

</div>

---

## Why WriteHub v9.0

WriteHub v9.0 eliminates legacy junk-drawer folders, artificial line-count/truncation caps, and silent heuristic bugs in favor of a clean, AST-enforced 5-layer / 6-stage architecture:

1. **Strict 5-Layer / 6-Stage Topology (AST-Enforced)**:
   - `L1 writehub/kernel/` — Domain contracts (`WritingTask`, `Diagnostic`, `StageResult`, `ArtifactBundle`), declarative 14-module / 32-slot manifest with 4-state contract verification (`READY` / `DETACHED` / `DEGRADED` / `MISSING_CONTRACT`), reverse-derived `UsedBy` blast radius, out-of-tree receipts & hash-chained changelogs, cached dialogue-aware `DocumentIR`, incremental CJK trigram SQLite FTS5 store, sanitizer, and AST layering auditor.
   - `L2 writehub/connectors/` — Fail-honest adapters for 25 local OSS binaries (parallel `ThreadPoolExecutor` + content-hash caching, zero silent truncation) plus 8 optional local sibling bridges (`WebSearchCrawl`, `CollabHub`, `AnchorWheel`, `Ego-Lite`, `CuaDriver`, `Gmail`, `cf`, `NotebookLM`).
   - `L3 writehub/stages/` — Six strictly isolated lifecycle stages with **zero cross-stage imports**: `intake`, `knowledge`, `truth`, `craft`, `longform`, and `publish`.
   - `L4 writehub/surfaces/` & `public/` — Thin unified `WriteHubService` facade, `wh` CLI, loopback HTTP `:5292` + `/.well-known/agent-card.json` A2A card, 12-tool MCP server, unified LSP (`wh lsp --engine writehub`), hooks, TUI, and a 4-stage local Studio (`1. Brief` / `2. Truth` / `3. Craft` / `4. Publish`) with working offline mode.
2. **Real Science & Honest Deterministic Facts**:
   - **Truth Stage**: Prompt-vs-evidence provenance firewall (`assignment_prompt` vs `evidence_text` + exemplar isolation), scoped & direction-aware (CN/EN rise/fall) 5-state claim verification preserving caveat clauses, token-similarity BibTeX/DOI matching, and 3-tier Retraction Watch + OpenAlex + Crossref checks.
   - **Craft Stage**: Dialogue-exempt Chinese lint with soft/hard gate separation, full 6-dimension Voice DNA drift, negation-aware hostile review, facts-only dynamic exemplar calibration, and FCP Pareto + GEPA iterative rewriting.
   - **Longform & Publish**: Narrative craft facts & chapter propagation debts, unbounded multi-file `.md/.tex/.typ/.qmd` manuscript RTM (cross-links, include DAG, undefined acronyms), semantic format router (`pdf`, `docx`, `redline`, `epub`, `slides`, `wechat`, `screenplay`, `card`, plus legacy aliases), human-gated Draftbox (`cf`/`notebooklm`/`gmail`), and post-publish telemetry flywheel.
3. **Zero Artificial Caps, Real Quality Guards**:
   - Zero PyPI runtime dependencies (`dependencies = []`), zero GPL/AGPL/EPL/SSPL/BUSL, zero middle dots (`U+00B7`/`U+30FB`), zero silent finding truncations, and full SSRF / CSRF / ReDoS / path-confinement hardening.

```mermaid
flowchart LR
    L1["L1 writehub/kernel\nContracts | Manifest 4-State | Cached IR + Dialogue | CJK FTS5 | AST Audit"]
    L2["L2 writehub/connectors\n25 Local OSS Engines (Parallel + Cached) | 8 Sibling Bridges"]
    S1["intake\nCapture / Recon / Prewrite / Recipes"]
    S2["knowledge\nKB Graph / AnchorWheel->CIPHER"]
    S3["truth\nProvenance / Fact / Live Cite"]
    S4["craft\nCN Lint+Polish / 6D Voice / Editorial / GEPA"]
    S5["longform\nNarrative / World State / Manuscript RTM"]
    S6["publish\nSemantic Router / DOCX / EPUB3 / Draftbox / Telemetry"]
    L4["L4 writehub/surfaces + public/\nFacade | CLI | HTTP :5292 + A2A | 12 MCP | Unified LSP | 4-Stage Studio"]

    L1 --> L2
    L1 --> S1 & S2 & S3 & S4 & S5 & S6
    L2 --> S1 & S2 & S3 & S4 & S5 & S6
    S1 & S2 & S3 & S4 & S5 & S6 --> L4
```

## 25 Upstream OSS Engines + 8 Optional Sibling Bridges

All external engines and sibling bridges are declared in [modules.json](modules.json) (SPDX & SHA-256 metadata in [docs/provenance.json](docs/provenance.json)). Absent or detached providers degrade cleanly and report `status: "unavailable"` or `DEGRADED`.

| Layer | Engines / Bridges | Role in WriteHub v9.0 |
| --- | --- | --- |
| **Lint & QA (Parallel + Cached)** | `Harper`, `Vale` (8 Packs), `Lychee`, `AutoCorrect`, `rumdl`, `typos` | Parallel English grammar/style, broken-link/anchor verification, CJK typography, Markdown AST lint, typo autofix |
| **Convert & Publish** | `Weavon`, `Typst`, `Tinymist`, `Typlite`, `Tylax`, `zhconv-rs`, `resvg`, `Ink`, `Marp`, `Wenyan`, `Afterwriting` | Sandboxed universal conversion, GB/T 7714 PDFs, Typst/LaTeX/MD interop, SVG->PNG cards, slides, WeChat MP, screenplays |
| **Capture & Local GPU** | `MarkItDown`, `Defuddle`, `wsc`, `yt-dlp`, `llama.cpp`, `ffmpeg` | Multi-source capture, loopback local-LLM (`/v1/chat/completions`) & perplexity, read-aloud proofing, AV muxing |
| **Optional Sibling Bridges** | `WebSearchCrawl`, `CollabHub`, `AnchorWheel`, `Ego-Lite`, `CuaDriver`, `Gmail`, `cf`, `NotebookLM` | Live task recon, cross-family review status, sidebar edit diff -> CIPHER auto-learning, human-gated draftbox CLIs |

## Quick Start

Requires **Python 3.10+** only (zero pip dependencies).

```bash
git clone https://github.com/mortal7520/write-hub.git
cd write-hub

# 1. Inspect 14 converged modules, 25 local OSS engines & 8 sibling bridges
python -m writehub.cli module doctor --json

# 2. Lint with parallel Harper + Vale 8-Pack + AutoCorrect + rumdl + typos + Lychee + SARIF 2.1.0
python -m writehub.cli lint --file draft.md --domain technical_doc --links --sarif

# 3. Fact & live scholarly citation/retraction check
python -m writehub.cli fact verify --file draft.md --evidence notes.md
python -m writehub.cli fact cite --file refs.bib --live-cite

# 4. Unbounded multi-file manuscript RTM audit (.md/.tex/.typ/.qmd)
python -m writehub.cli manuscript .

# 5. Semantic publish (pdf, docx, redline, epub, slides, wechat, screenplay, card)
python -m writehub.cli publish docx --file draft.md --out draft.docx
python -m writehub.cli publish pdf --file draft.md --out draft.pdf

# 6. Start the 4-stage local Studio UI + MCP + A2A Agent Card
python -m writehub.cli serve --host 127.0.0.1 --port 5292
```

### MCP Server Configuration (12 Tools + SEP-1865 Studio Resource)

```json
{
  "mcpServers": {
    "write-hub": {
      "command": "python",
      "args": ["-m", "writehub.cli", "mcp"],
      "env": {
        "PYTHONUTF8": "1",
        "PYTHONPATH": "/path/to/write-hub"
      }
    }
  }
}
```

## Architecture & Security Gates

Verified on **Ubuntu & Windows** across **Python 3.10 & 3.12**:

```bash
python -m writehub.cli arch-audit --strict --json   # 5-layer AST guard, 0 cross-stage imports, 0 tombstones, UI safety
python -m writehub.cli module verify --json         # 14/14 4-state contract verification + out-of-tree receipt
python -m writehub.cli eval --strict --json         # 1.0000 mean F1, 0.00 Formal FPR, 1.00 invariant+idempotency
python -m writehub.cli sanitize . --strict --json   # 0 personal paths, secrets, copyleft markers, or middle dots
python -m unittest discover -s tests -p "test_*.py" -v
```

- **Hardened Local HTTP (`127.0.0.1:5292`)**: Loopback `Host`, `Origin`, `Sec-Fetch-Site`, `application/json` CSRF guards, CSP + `X-Frame-Options: DENY`, sandboxed `<iframe sandbox="">` live preview, confined `/mcp` parity, and sandboxed `weavon`/`lychee`/`resvg`/`inklecate` invocations. See [SECURITY.md](SECURITY.md).
- **Pre-Refactor Archive**: The earlier v1-v6 monolith is preserved immutably at [`archive/v6-monolith`](https://github.com/mortal7520/write-hub/tree/archive/v6-monolith).
