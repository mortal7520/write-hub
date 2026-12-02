# WriteHub Specification (OpenSpec v3.0)
> Status: Active Contract | Peer to CollabHub (`127.0.0.1:5290`) | Port: `5292` | MIT

## 1. Mission & Sibling Boundary
Standalone zero-dependency Python >= 3.10 stdlib (`3` core modules + PEP 273 `writehub/plugins.pyz`) and ES2022 Web Studio. **CollabHub (`:5290`)** handles multi-agent code orchestration; **WriteHub (`:5292`)** owns all writing across academic LaTeX, patents, GB/T 9704 official docs, legal contracts, clinical guides, 5W1H news, L10n, tech specs, commercial copy, AV scripts, fiction, and everyday correspondence.

## 2. Scope, Goals & Non-Goals
- **32 Orthogonal Domains (7 Families) + 4-Axis Matrix**: `Domain x Audience x Medium x RegisterShift` with strict cross-domain firewalls (`23` packs).
- **LaTeX/Code/Placeholder-Safe Polisher (`polisher.py`)**: PUA-masks frontmatter, code, math (`$`/`$$`), `\cite`/`\ref`, Mermaid, GFM alerts, `{var}`/`{{icu}}`/`%s`, URLs, and tables with byte-checksum rollback.
- **16 Specialist Plugins**: `dynamic_rubric` (exemplar-induced standards), `research_engine` (multi-hop recon/contradiction/BibTeX dossier), `manuscript_engine` (multi-file cross-ref/symbol/RTM), `xray_engine`, `revision_guard`, `stylometry_v2`, `voice_dna`, `editorial_council`, `compliance_guard`, `conversion_engine`, `span_lock`, `script_bridge`, `degeneration_guard`, `translationese_guard`, `preference_learner`, `copy_arena`.
- **Speed & Size**: 3-tier verified (`>=100x` warm memoized & batch vs v2 CLI, `~3x-15x` cold single-pass unseen) and `<=50%` repo/package/public/pack footprint (`plugins.pyz`).
- **Non-Goals**: Core audit/polish make zero unsolicited LLM calls; live web recon in `research_engine` runs strictly opt-in (`allow_live_web=True` / `--live`); overlays stay in `$WRITEHUB_HOME/local/`.

## 3. Interfaces & Acceptance
- CLI (36 cmds), MCP (29 tools: `12`/`21`/`29`, TOON, SEP-1865), HTTP `:5292` (6-tab Studio `?demo=1`, A2A, `/llms.txt`, `/api/{calibrate,recon,research,manuscript,bench,xray}`, OTLP).
- Pass bar: 100% Windows + Linux unit tests, `16/16` plugins, `speed_100x_passed`, `size_half_passed`, and archive-aware `sanitize . --strict` with 0 findings.
