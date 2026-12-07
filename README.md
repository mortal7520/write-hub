<div align="center">

# WriteHub v7.0

**A thin, zero-dependency Python writing orchestrator (`< 8,000` LOC) that wires real MIT / Apache-2.0 open-source engines together with focused CJK, fact-checking, editorial, narrative, and Word/EPUB craft kernels.**

[English](README.md) | [简体中文](README.zh-CN.md) | [Live Static Studio](https://mortal7520.github.io/write-hub/) | [Releases](https://github.com/mortal7520/write-hub/releases)

[![WriteHub CI](https://github.com/mortal7520/write-hub/actions/workflows/ci.yml/badge.svg)](https://github.com/mortal7520/write-hub/actions/workflows/ci.yml)
[![GitHub Pages](https://github.com/mortal7520/write-hub/actions/workflows/pages.yml/badge.svg)](https://mortal7520.github.io/write-hub/)
[![Release](https://img.shields.io/github/v/release/mortal7520/write-hub)](https://github.com/mortal7520/write-hub/releases/latest)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776ab)](pyproject.toml)
[![Dependencies](https://img.shields.io/badge/runtime%20deps-0%20(stdlib%20only)-2f6f4e)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-b85a3a)](LICENSE)

</div>

---

## Why WriteHub v7.0

Most AI writing tools either wrap an LLM prompt in thin glue or reimplement fragile regex copies of grammar checkers, Markdown linters, and PDF exporters. WriteHub v7.0 takes the opposite approach:

1. **Delegate everything mature OSS already solves** to real, prebuilt **Rust / Go / Node MIT & Apache-2.0 binaries** (`Harper`, `Vale`, `AutoCorrect`, `rumdl`, `typos`, `Typst`, `Marp`, `Wenyan`, `Afterwriting`, `MarkItDown`, `llama.cpp`) behind a fail-honest, detachable slot registry.
2. **Keep custom Python strictly for genuine gaps** that upstream permissive-licensed tools do not cover: Chinese compliance & PUA-safe idempotent polishing, 5-state atomic claim verification, data-bound prose (`{{csv/json/kv}}`), human editorial playbooks, Neuro-Symbolic DF-QuAD argumentation, Novelcrafter-style POV epistemic firewalls, and zero-dep Word Track Changes (`.docx`) + EPUB 3 compilers (keeping copyleft tools out of buyer deliverables).
3. **Stay small, fast, and auditable**: `28` Python modules (`<= 400` LOC each), `7,670` total repository LOC, `0` runtime PyPI dependencies, `0.66 ms/doc` core lint speed, and `12` compact MCP tools.

```mermaid
flowchart LR
    Input["Draft / KB / Evidence / BibTeX"] --> Core["writehub/core\nIR, Store FTS5, Profiles, Manifest"]
    Core --> OSS["writehub/engines (Real MIT/Apache-2.0 OSS)\nHarper | Vale | AutoCorrect | rumdl | typos\nTypst | Marp | Wenyan | Afterwriting | llama.cpp"]
    Core --> Craft["writehub/craft (Genuine Gaps Only)\nCN Lint/Polish | 5-State Fact | Cite | Editorial\nNarrative/POV | Voice/Span | Redline DOCX | EPUB3"]
    OSS --> App["writehub/app\nCLI (wh) | Local Studio (:5292) | 12 MCP Tools | LSP"]
    Craft --> App
```

## Real Upstream OSS Engines Orchestrated

All external engines are optional and declared in [modules.json](modules.json) (see [docs/provenance.json](docs/provenance.json) for SPDX metadata). When a binary is absent or detached, WriteHub reports `status: "unavailable"` or falls back cleanly instead of crashing.

| Engine | Upstream | Lang | License | Role in WriteHub |
| --- | --- | --- | --- | --- |
| **Harper** | [Automattic/harper](https://github.com/Automattic/harper) | Rust | Apache-2.0 | English grammar/spelling (`harper-cli`) & native LSP (`wh lsp` -> `harper-ls`) |
| **Vale** | [errata-ai/vale](https://github.com/errata-ai/vale) | Go | MIT | Profile-scoped AST prose style (`Google`, `write-good`, `proselint`, `alex` + `WriteHub` Vocab) |
| **AutoCorrect** | [huacnlee/autocorrect](https://github.com/huacnlee/autocorrect) | Rust | MIT | AST-safe CJK-English spacing & fullwidth/halfwidth punctuation (`--stdin`) |
| **rumdl** | [rvben/rumdl](https://github.com/rvben/rumdl) | Rust | MIT | 60+ rule Markdown AST linter & `rumdl fmt` auto-formatter |
| **typos** | [crate-ci/typos](https://github.com/crate-ci/typos) | Rust | MIT / Apache-2.0 | Zero-false-positive code & prose spell checker and fixer |
| **Typst** | [typst/typst](https://github.com/typst/typst) | Rust | Apache-2.0 | Multi-template PDF/SVG typesetter (`default`/`academic`/`zh_report`/`memo` + CJK fonts + BibTeX) |
| **Marp CLI** | [marp-team/marp-cli](https://github.com/marp-team/marp-cli) | Node | MIT | Markdown slide compiler (`html`, `pptx`, `pdf`, presenter `notes`, `png`) |
| **Wenyan CLI** | [caol64/wenyan-cli](https://github.com/caol64/wenyan-cli) | Node | Apache-2.0 | WeChat Official Account HTML renderer (8 themes) & human-gated draftbox publish |
| **Afterwriting** | [ifrost/afterwriting-labs](https://github.com/ifrost/afterwriting-labs) | Node | MIT | Industry Fountain screenplay to Hollywood PDF compiler |
| **Capture & GPU** | `markitdown`, `defuddle`, `yt-dlp`, `llama.cpp`, `ffmpeg` | Mixed | MIT / Unlicense / External CLI | Document/web/subtitle capture, Vulkan GPU perplexity, and local AV muxing |

## Genuine Custom Craft Kernels (`writehub/craft/`)

| Module | What It Solves Beyond Upstream OSS |
| --- | --- |
| [cn_lint.py](writehub/craft/cn_lint.py) & [cn_polish.py](writehub/craft/cn_polish.py) | Canonical source-line coordinate mapping, negation-aware CN ad-law & medical ISMP guards, machine-local overlay enforcement, PUA-safe idempotent polishing (`polish(polish(x)) == polish(x)`), pure-English paragraph skip, 4-layer user dictionary, CIPHER diff-rule learning, 6-signal AIGC false-positive audit, and Origin Proof ZIP. |
| [fact_verify.py](writehub/craft/fact_verify.py) & [cite_check.py](writehub/craft/cite_check.py) | 5-state atomic claim verification (`SUPPORTED`, `PARTIALLY_SUPPORTED`, `CONTRADICTED`, `UNVERIFIED`, `ABSTAINED`), signed numeric deltas, SI/CJK/currency normalization, entity-swap checks, `{{csv/json/kv}}` data-bound living prose with SHA-256 drift detection, multi-compressor summary disagreement audit, and fail-honest BibTeX/DOI verification. |
| [editorial.py](writehub/craft/editorial.py) | 5 human editorial playbooks (Amazon PR/FAQ, McKinsey Ghost Deck, PM Scope Lock, Controlled Explosion, negation-aware Legal Red/Amber/Green), Reverse De-Spin forensic reader, Neuro-Symbolic DF-QuAD acceptability propagation, and calibrated structural Hostile Review. |
| [narrative.py](writehub/craft/narrative.py) | Golden Three Chapters pacing audit, bilingual Lorebook with cross-chapter dead-character/destroyed-item detection, Novelcrafter Epistemic POV Firewall (`known_by`, `revealed_in_chapter`, 4-level injection visibility), 2-arc rolling outline, and Fountain <-> Final Draft (`.fdx`) XML. |
| [voice_span.py](writehub/craft/voice_span.py) & [derive_views.py](writehub/craft/derive_views.py) | Statistical Author Voice DNA drift auditing, parallel multi-agent Span Edit Lock (`<!-- lock:start -->`), anti-over-editing Revision Guard, one-source multi-view derivation (X thread, Xiaohongshu, TL;DR, Release notes), and zero-dep editorial SVG cards. |
| [redline_docx.py](writehub/craft/redline_docx.py) & [epub3.py](writehub/craft/epub3.py) | Zero-dependency native Word `.docx` (GB/T 9704-2012, academic, memo) with Track Changes (`w:ins`, `w:del`, `comments.xml`), and spec-valid EPUB 3 (uncompressed `mimetype` first entry). |

## Quick Start

Requires **Python 3.10+** only (zero pip dependencies).

```bash
git clone https://github.com/mortal7520/write-hub.git
cd write-hub

# 1. Inspect modular health & detected local OSS binaries
python -m writehub.cli module doctor --json

# 2. Lint with Harper + Vale + AutoCorrect + rumdl + typos + CN/vertical gates
python -m writehub.cli lint --file draft.md --domain technical_doc

# 3. Polish with PUA-safe idempotency + Rust AutoCorrect/typos/rumdl
python -m writehub.cli polish --file draft.md --mode balanced

# 4. Publish via Typst PDF, Marp PPTX, Wenyan WeChat, Redline DOCX, or EPUB 3
python -m writehub.cli publish typst_pdf --file draft.md --out draft.pdf
python -m writehub.cli publish redline_docx --file draft.md --revised revised.md --out redline.docx

# 5. Start the local-only Studio UI (Draft / Spar / Polish silence knob)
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

<details>
<summary><strong>12 MCP Tools &amp; Core CLI Verbs</strong></summary>

- **MCP Tools**: `wh_lint`, `wh_polish`, `wh_audit`, `wh_fact`, `wh_editorial`, `wh_narrative`, `wh_capture`, `wh_kb`, `wh_publish`, `wh_draftbox`, `wh_gpu`, `wh_admin`
- **CLI Verbs**: `lint`, `polish`, `audit`, `fact`, `editorial`, `narrative`, `capture`, `kb`, `publish`, `draftbox`, `gpu`, `module`, `serve`, `mcp`, `lsp`, `hud`, `hook`, `arch-audit`, `sanitize`, `eval`, `bench`, `manuscript`

</details>

## Architecture & Governance Gates

Every commit is verified across **Ubuntu & Windows** on **Python 3.10 & 3.12**:

```bash
python -m writehub.cli arch-audit --strict --json   # <=400 LOC/file, <10k repo LOC, stdlib AST, 0 cycles, UI safety
python -m writehub.cli module verify --json         # 28/28 declarative modules verified + SHA-256 spec receipt
python -m writehub.cli eval --strict --json         # 1.0000 mean F1, 0.00 Formal FPR, 1.00 invariant+idempotency
python -m writehub.cli sanitize . --strict --json   # 0 personal paths, secrets, copyleft markers, or middle dots
python -m unittest discover -s tests -p "test_*.py" -v
```

- **Hardened Local HTTP (`127.0.0.1:5292`)**: Enforces loopback `Host`, `Origin`, `Sec-Fetch-Site`, and `Content-Type: application/json` CSRF guards, plus path confinement and Windows `.cmd` metacharacter protection. See [SECURITY.md](SECURITY.md).
- **Pre-Refactor Archive**: The earlier v1-v6 monolith is preserved immutably at git tag [`archive/v6-monolith`](https://github.com/mortal7520/write-hub/tree/archive/v6-monolith).

## License

MIT. See [LICENSE](LICENSE).
