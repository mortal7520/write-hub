<div align="center">

# WriteHub v8.0

**A thin, zero-dependency Python writing orchestrator (`< 10,000` LOC) wiring 25 local open-source engines (22 MIT/Apache-2.0 + Unlicense `yt-dlp` + local `wsc` + optional external `ffmpeg`) together with live scholarly retraction checks, stylometric anti-slop science, SARIF/CriticMarkup CI, and a live-preview local Studio (`:5292`).**

[English](README.md) | [简体中文](README.zh-CN.md) | [Live Static Studio](https://mortal7520.github.io/write-hub/) | [Releases](https://github.com/mortal7520/write-hub/releases)

[![WriteHub CI](https://github.com/mortal7520/write-hub/actions/workflows/ci.yml/badge.svg)](https://github.com/mortal7520/write-hub/actions/workflows/ci.yml)
[![GitHub Pages](https://github.com/mortal7520/write-hub/actions/workflows/pages.yml/badge.svg)](https://mortal7520.github.io/write-hub/)
[![Release](https://img.shields.io/github/v/release/mortal7520/write-hub)](https://github.com/mortal7520/write-hub/releases/latest)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776ab)](pyproject.toml)
[![Dependencies](https://img.shields.io/badge/runtime%20deps-0%20(stdlib%20only)-2f6f4e)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-b85a3a)](LICENSE)

</div>

---

## Why WriteHub v8.0

Most AI writing tools either wrap a prompt in thin glue or reimplement fragile regex copies of grammar checkers, document converters, and PDF exporters. WriteHub v8.0 takes the opposite approach:

1. **Orchestrate 25 real local OSS engines** (`Weavon`, `Harper`, `Vale` 8-pack, `Lychee`, `Typst`, `Tinymist`, `Typlite`, `Tylax`, `AutoCorrect`, `zhconv-rs`, `rumdl`, `typos`, `resvg`, `Ink`, `Marp`, `Wenyan`, `Afterwriting`, `MarkItDown`, `Defuddle`, `llama.cpp`, plus optional `yt-dlp`/`ffmpeg`/`wsc`) behind a fail-honest, hot-swappable declarative slot registry ([modules.json](modules.json)).
2. **Focus custom Python strictly on genuine gaps**: Chinese compliance & PUA-safe idempotent polishing, 5-state atomic claim verification with evidence quotes + `{{csv/json/kv}}` data-bound prose, 3-tier live OpenAlex/Crossref citation & retraction checking, `arXiv:2608.27855` stylometric edit-flattening alarms, CriticMarkup diffing, STORM/WriteHERE pre-write planning, EQ-Bench v3 anti-slop & Arena-Hard style-controlled comparison, ConStory/NST world-state ledgers, HyperFrames storyboard + RSS/Atom/JSON Feed emitters, and zero-dep OOXML Track Changes + EPUB 3.
3. **Stay disciplined, fast, and auditable**: `29` declarative modules (`<= 400` LOC per `.py` file), `< 10,000` total repo LOC, `0` runtime PyPI dependencies (`dependencies = []`), `< 5 ms/doc` core lint benchmark (`wh bench`), and `12` KV-cache-friendly MCP tools.

```mermaid
flowchart LR
    Input["Draft / KB / Evidence / BibTeX / DOIs"] --> Core["writehub/core\nIR, SARIF/rdjsonl, SQLite FTS5 + Cite Cache, 12 Profiles"]
    Core --> OSS["writehub/engines (25 Local OSS Engines)\nWeavon | Harper | Vale 8-Pack | Lychee | AutoCorrect | zhconv | rumdl | typos\nTypst | Tinymist | Typlite | Tylax | resvg | Ink | Marp | Wenyan | Afterwriting | llama.cpp"]
    Core --> Craft["writehub/craft (Genuine Gaps Only)\nCN Lint/Polish | 5-State Fact | Live Retraction | Editorial/EQ-Bench\nNarrative/NST/POV | Stylometrics/CriticMarkup | Storyboard/Feeds | DOCX/EPUB3"]
    OSS --> App["writehub/app\nCLI (wh) | Live-Preview Studio (:5292) | 12 MCP Tools | Harper & Tinymist LSP"]
    Craft --> App
```

## 25 Real Upstream OSS Engines Orchestrated

All external engines are optional and declared in [modules.json](modules.json) (SPDX & SHA-256 metadata in [docs/provenance.json](docs/provenance.json)). Absent or detached binaries report `status: "unavailable"` or degrade cleanly.

| Engine | Upstream | Lang | License | Role in WriteHub v8.0 |
| --- | --- | --- | --- | --- |
| **Weavon** | [weavon/weavon](https://github.com/weavon/weavon) | Rust | MIT / Apache-2.0 | Sandboxed Pandoc 3.14 drop-in (56 in / 83 out, built-in no-TeX PDF, semantic `diff` DOCX redlines, `audit` loss reports) |
| **Harper** | [Automattic/harper](https://github.com/Automattic/harper) | Rust | Apache-2.0 | English grammar/spelling lint, exact-span autofix (`wh polish`) & native LSP (`wh lsp`) |
| **Vale (8 Packs)** | [errata-ai/vale](https://github.com/errata-ai/vale) | Go | MIT | Profile-scoped AST style (`Google`, `Microsoft`, `Readability`, `RedHat`, `tbhb/vale-ai-tells`, `alex`, `proselint`, `write-good` + Vocab) |
| **Lychee** | [lycheeverse/lychee](https://github.com/lycheeverse/lychee) | Rust | MIT / Apache-2.0 | Async broken-link, anchor fragment & local-ref checker with private-IP SSRF & `file://` guards |
| **AutoCorrect & zhconv-rs** | [huacnlee/autocorrect](https://github.com/huacnlee/autocorrect), [Gowee/zhconv-rs](https://github.com/Gowee/zhconv-rs) | Rust | MIT / Apache-2.0 | CJK-English typography formatter (`--stdin`) + Simplified <-> Traditional & CN/TW/HK regional converter |
| **rumdl & typos** | [rvben/rumdl](https://github.com/rvben/rumdl), [crate-ci/typos](https://github.com/crate-ci/typos) | Rust | MIT / Apache-2.0 | 60+ rule Markdown AST linter/formatter (`--no-cache`) + zero-FP code/prose typo fixer |
| **Typst + Tinymist + Typlite + Tylax** | [typst/typst](https://github.com/typst/typst), [Myriad-Dreamin/tinymist](https://github.com/Myriad-Dreamin/tinymist), [scipenai/tylax](https://github.com/scipenai/tylax) | Rust | Apache-2.0 | 6-template PDF/SVG typesetter (tables, Hayagriva GB/T 7714 CSL, `json()` data binding), Typst LSP, Typst -> MD & Typst <-> LaTeX |
| **resvg & Ink** | [linebender/resvg](https://github.com/linebender/resvg), [inkle/ink](https://github.com/inkle/ink) | Rust / C# | MIT / Apache-2.0 | Sub-50ms SVG -> PNG social card rasterizer & interactive branching narrative compiler (`inklecate`) |
| **Marp, Wenyan & Afterwriting** | `marp-cli`, `wenyan-cli`, `afterwriting` | Node | MIT / Apache-2.0 | Slides (`html`/`pptx`/`pdf`/`notes`/`png`), WeChat MP (8 themes + draftbox) & Fountain screenplay PDF |
| **Capture, GPU & Audio** | `markitdown`, `defuddle`, `wsc`, `yt-dlp`, `llama.cpp`, `ffmpeg` | Mixed | MIT / Unlicense / External CLI | Multi-source capture, loopback local-LLM (`/v1/chat/completions`) & perplexity, read-aloud proofing & AV muxing |

## Genuine Craft & 2026 Science Kernels (`writehub/craft/`)

| Module | What It Solves Beyond Upstream OSS |
| --- | --- |
| [cn_lint.py](writehub/craft/cn_lint.py) & [cn_polish.py](writehub/craft/cn_polish.py) | Canonical source-line mapping, negation-aware CN ad-law & medical guards, local overlay enforcement, PUA-safe idempotent polishing (`Harper + AutoCorrect + typos + rumdl`), CIPHER diff-rule learning, 6-signal AIGC FP audit & Origin Proof ZIP. |
| [fact_verify.py](writehub/craft/fact_verify.py) & [cite_check.py](writehub/craft/cite_check.py) | 5-state atomic claim verifier with exact `evidence_quote`/`evidence_line` attribution & optional loopback local-LLM NLI, `{{csv/json/kv}}` data-bound prose with SHA-256 drift detection, and 3-tier BibTeX/DOI verifier (Retraction Watch CSV + SQLite cache + live HTTPS OpenAlex/Crossref). |
| [editorial.py](writehub/craft/editorial.py) & [voice_span.py](writehub/craft/voice_span.py) | 5 human playbooks, Reverse De-Spin, DF-QuAD math, STORM/WriteHERE pre-write planner, EQ-Bench v3 anti-slop audit, Arena-Hard-v2.0 style-controlled comparator, `arXiv:2608.27855` `AI_EDIT_FLATTENING` stylometric drift detector, CJK-granular CriticMarkup diff, Voice DNA & Span Lock. |
| [narrative.py](writehub/craft/narrative.py) & [derive_views.py](writehub/craft/derive_views.py) | Golden-3 pacing, ConStory-Bench / NstAgent `verify_world_state` ledger, Novelcrafter POV Firewall, MIT Character Card v3, Fountain <-> `.fdx`, HyperFrames Storyboard JSON + Podcast Chapters JSON, RSS 2.0 / Atom 1.0 / JSON Feed 1.1 & SVG/PNG cards. |
| [redline_docx.py](writehub/craft/redline_docx.py) & [epub3.py](writehub/craft/epub3.py) | Zero-dep Word `.docx` (GB/T 9704, academic, memo with tables & lists) + Track Changes (`w:ins`/`w:del`/`comments.xml` or `weavon diff`), and spec-valid EPUB 3 with tables/lists. |

## Quick Start

Requires **Python 3.10+** only (zero pip dependencies).

```bash
git clone https://github.com/mortal7520/write-hub.git
cd write-hub

# 1. Inspect 29 declarative modules & 25 local OSS engines
python -m writehub.cli module doctor --json

# 2. Lint with Harper + Vale 8-Pack + AutoCorrect + rumdl + typos + Lychee links + SARIF 2.1.0
python -m writehub.cli lint --file draft.md --domain technical_doc --links --sarif

# 3. Live scholarly citation & retraction check (OpenAlex + Crossref + SQLite cache)
python -m writehub.cli fact cite --file refs.bib --live-cite

# 4. Universal conversion & publishing (Weavon, Typst GB/T 7714, Tylax, resvg PNG, Redline DOCX, EPUB 3)
python -m writehub.cli publish weavon_docx --file draft.md --out draft.docx
python -m writehub.cli publish typst_pdf --file draft.md --out draft.pdf
python -m writehub.cli publish svg_png --file draft.md --title "Launch" --out card.svg

# 5. Start the live-preview local Studio UI (Draft / Spar / Polish)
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
python -m writehub.cli arch-audit --strict --json   # <=400 LOC/file, <10k repo LOC, stdlib AST, 0 cycles, UI safety
python -m writehub.cli module verify --json         # 29/29 declarative modules verified + SHA-256 spec receipt
python -m writehub.cli eval --strict --json         # 1.0000 mean F1, 0.00 Formal FPR, 1.00 invariant+idempotency
python -m writehub.cli sanitize . --strict --json   # 0 personal paths, secrets, copyleft markers, or middle dots
python -m unittest discover -s tests -p "test_*.py" -v
```

- **Hardened Local HTTP (`127.0.0.1:5292`)**: Loopback `Host`, `Origin`, `Sec-Fetch-Site`, `application/json` CSRF guards, CSP + `X-Frame-Options: DENY`, sandboxed `<iframe sandbox="">` live preview, confined `/mcp` parity, and sandboxed `weavon`/`lychee`/`resvg`/`inklecate` invocations. See [SECURITY.md](SECURITY.md).
- **Pre-Refactor Archive**: The earlier v1-v6 monolith is preserved immutably at [`archive/v6-monolith`](https://github.com/mortal7520/write-hub/tree/archive/v6-monolith).

## License

MIT. See [LICENSE](LICENSE).
