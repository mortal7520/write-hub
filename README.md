# WriteHub v7.0

A thin, zero-dependency Python writing orchestrator (`< 10,000` LOC across the entire repository, `<= 400` LOC per file, `dependencies = []`) that wires real, battle-tested **MIT / Apache-2.0 open-source writing engines** together with genuine CJK, fact-checking, editorial, narrative, and Word/EPUB craft kernels.

## Real Upstream Engines Orchestrated (Zero Reinvention)
- **English Grammar & LSP**: `Automattic/harper` (`harper-cli` + `harper-ls`, Rust, Apache-2.0)
- **AST-Scoped Prose Style**: `errata-ai/vale` (Go, MIT, profile-scoped `Google`, `write-good`, `proselint`, `alex` + `WriteHub` Vocab)
- **CJK-English Typography**: `huacnlee/autocorrect` (Rust, MIT — AST-safe CJK spacing & fullwidth punctuation)
- **Markdown AST Lint & Format**: `rvben/rumdl` (Rust, MIT — 60+ Markdown rules + `fmt` autofix)
- **Code & Prose Spellcheck**: `crate-ci/typos` (Rust, MIT/Apache-2.0 — zero-false-positive typo catcher & fixer)
- **Publication PDF / SVG**: `typst/typst` (Rust, Apache-2.0 — 4 templates with CJK font stack + native BibTeX)
- **Slide Decks (PPTX / HTML / PDF / Notes / PNG)**: `marp-team/marp-cli` (MIT)
- **WeChat Official Account**: `caol64/wenyan-cli` (Apache-2.0 — 8 themes + Draftbox publish) + Win32 `CF_HTML`
- **Hollywood Screenplay PDF**: `ifrost/afterwriting-labs` (MIT)
- **Capture & Local GPU**: `microsoft/markitdown` (MIT), `defuddle` (MIT), `llama.cpp` Vulkan (`llama-server` / `llama-perplexity`), `yt-dlp`, `ffmpeg`

## Genuine Custom Kernels (`writehub/craft/`)
Built only where MIT/Apache-2.0 upstream engines do not cover the gap (or where GPL tools like Pandoc cannot be bundled):
1. **Chinese & Vertical Compliance (`cn_lint.py`, `cn_polish.py`)**: Canonical source-line mapping, PUA-safe idempotent polishing (`polish(polish(x)) == polish(x)`), pure-English paragraph skip, 4-layer plain-text user dictionary, CIPHER editable diff rules, 6-signal AIGC false-positive audit, and Human Origin Proof ZIP.
2. **Fact & Citation Forensics (`fact_verify.py`, `cite_check.py`)**: 5-state atomic claim verification (`SUPPORTED`, `PARTIALLY_SUPPORTED`, `CONTRADICTED`, `UNVERIFIED`, `ABSTAINED`), signed numeric deltas, SI/CJK/currency normalization, entity-swap checks, data-bound living prose (`{{csv/json/kv}}` with SHA-256 drift), multi-compressor summary disagreement audit, and fail-honest BibTeX/DOI verification.
3. **Editorial & Argumentation (`editorial.py`)**: 5 human editorial playbooks (Amazon PR/FAQ, McKinsey Ghost Deck, PM Scope Lock, Controlled Explosion, negation-aware Legal Red/Amber/Green), Reverse De-Spin, Neuro-Symbolic DF-QuAD acceptability propagation, and calibrated Hostile Review.
4. **Narrative & Screenplay (`narrative.py`)**: Golden Three Chapters pacing, bilingual Lorebook with dead-character/destroyed-item detection, Novelcrafter Epistemic POV Firewall (`known_by`, `revealed_in_chapter`), 2-arc rolling outline, and Fountain <-> Final Draft (`.fdx`) XML.
5. **Zero-Dep Native Publishing (`redline_docx.py`, `epub3.py`)**: Native Word `.docx` (GB/T 9704-2012, academic, memo) with Track Changes (`w:ins`, `w:del`, `comments.xml`), and spec-valid EPUB 3.

## Architecture (4 Folders, 26 Python Files)
- `writehub/core/`: `manifest.py`, `doc.py`, `store.py`, `sanitize.py`, `arch_audit.py`, `profiles.py`
- `writehub/engines/`: `registry.py`, `lint_oss.py`, `publish_oss.py`, `draftbox.py`, `capture_oss.py`, `kb.py`, `media_gpu.py`
- `writehub/craft/`: `cn_lint.py`, `cn_polish.py`, `fact_verify.py`, `cite_check.py`, `editorial.py`, `narrative.py`, `redline_docx.py`, `epub3.py`
- `writehub/app/`: `service.py`, `cli.py`, `http_server.py`, `mcp_server.py` (12 KV-cache-friendly tools), `hooks.py`

## Quick Start
```bash
python -m writehub.cli module doctor --json
python -m writehub.cli lint --file draft.md --domain technical_doc
python -m writehub.cli publish typst_pdf --file draft.md --out draft.pdf
python -m writehub.cli serve --host 127.0.0.1 --port 5292
```

## Verification Gates
```bash
python -m writehub.cli arch-audit --strict --json
python -m writehub.cli module verify --json
python -m writehub.cli eval --strict --json
python -m writehub.cli sanitize . --strict --json
python -m unittest discover -s tests -p "test_*.py" -v
```
