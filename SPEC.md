# WriteHub Specification (OpenSpec v4.0)
> Status: Active Contract | Peer to CollabHub (`127.0.0.1:5290`) | Port: `5292` | `MIT`

## 1. Mission & Modular Invariants
Standalone zero-dependency Python >= 3.10 stdlib (`dependencies = []`, `<= 400` `LOC` per `.py` file, `modules.json` single declarative manifest) and modular `ES2022` Web Studio (`public/{index.html,styles.css,canvas.js,gutter.js,app.js}`). **CollabHub (`:5290`)** orchestrates code agents; **WriteHub (`:5292`)** governs writing across all 32 domains (7 families).

## 2. Core Contracts & Non-Goals
- **Detachable State Machine**: Every optional slot resolves deterministically to `READY | DETACHED | SKIPPED | BROKEN` without mutating `modules.json`; live receipts write out-of-tree under `$WRITEHUB_DATA_DIR/status/`.
- **Anti-Checklist Domain Craft**: Protects dialogue voice (`"md": true`), narrative cliffhangers, short punch lines, clinical `❌` safety negations, and epistemic modality while catching empirical structural AI tells (`vitality_guard`) and 5-tuple numeric/citation hallucinations.
- **Checkpointed `PUA` Pipeline & 14 Views**: `wh pipeline` masks code/LaTeX/`\cite`/`{var}`/URLs/tables with `SHA-256` verification; `wh derive` emits 14 views including native Open Office XML (`OOXML`) `.docx`, `1080x1440` `xhs_svg`, and `typst_pdf`.
- **Non-Goals**: Core audit/polish make zero unsolicited external `LLM` calls; online citation/recon checks degrade cleanly to `offline_syntax_only` / local corpus when offline; personal overlays stay in `$WRITEHUB_HOME/local/`.

## 3. Surface Budgets & Acceptance Gates
- **MCP (`2025-11-25`)**: Exactly **32** tools (`core=13`, `studio=23`, `full=32`), **40** `prompts`, `TOON` compact output, and `SEP-1865` UI (`ui://write-hub/studio.html`); governance commands remain `CLI` + `HTTP` `:5292` only (`mcp_allowed: False`).
- **Pass Bar**: 100% Windows + Linux unit tests, `arch-audit --strict`, `module verify`, `eval --strict`, Requirement Traceability Matrix (`RTM`) `manuscript .`, `speed_100x_passed`, `modular_health_passed`, and `sanitize . --strict` with 0 findings.
