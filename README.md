# WriteHub v3.0
Zero-dependency Python >= 3.10 stdlib + ES2022 omni-context writing, exemplar-calibrated rubric, autonomous deep-research, multi-file manuscript systems, LaTeX-safe polishing, and 11-view derivation terminal (`CLI + Web Studio :5292 + TUI + 29 MCP tools + A2A`).

[English](./README.md) | [**简体中文**](./README.zh-CN.md) | [**Architecture**](./ARCHITECTURE.md) | [**Spec**](./SPEC.md) | [**Design**](./DESIGN.md) | [**Changelog**](./CHANGELOG.md)

## Key Capabilities
1. **32 Orthogonal Domains (7 Families) & 4-Axis Matrix**: Academic LaTeX/Thesis/Rebuttal, Patent Claims, Security/OSS/API/Agent specs, Legal/GB-T 9704 Gov/Finance/Resume/Crisis PR, Clinical/Courseware/5W1H News/L10n, WeChat/XHS/SKU/SaaS/Microblog/EDM, Video/Drama/Livestream/Keynote, Fiction/Screenplay/Everyday + **40 recipes** & **23 packs**.
2. **Dynamic Exemplar Calibration & Autonomous Deep Research (`wh recon`, `wh calibrate`, `wh research`)**: Induces task-specific mechanism-guided rubrics from retrieved/supplied exemplars (`arXiv:2608.29856` / `2610.13375`), executes multi-hop recon (`agent-reach` + OpenAlex/GitHub fallbacks), detects cross-source numeric contradictions, maps section gaps, and exports `BibTeX`/`GB/T 7714`.
3. **Heavy Multi-File Manuscript & Systems Engineering (`wh manuscript`)**: Verifies cross-file `\label`/`\ref`/`\cite`/Markdown links, cross-chapter math symbol & terminology consistency, acronym first-use expansion, ungrounded assertion density, Requirement Traceability Matrix (`RTM`), and TeX/Pandoc build manifests.
4. **LaTeX, Code & Placeholder-Safe Polisher (`wh polish`) & 16 Plugins**: PUA-masks frontmatter, fences, math (`$`/`$$`), `\cite`/`\ref`, Mermaid, `{var}`/`{{icu}}`/`%s`, URLs, and tables with SHA-256 rollback; 16 plugins incl. `xray_engine`, `dynamic_rubric`, `research_engine`, `manuscript_engine`, `revision_guard`, SAFE claims, Voice-DNA, Ad-Law, and Bradley-Terry Arena.
5. **11-View Derive & 3-Tier Performance (`wh derive`, `wh bench`)**: Trie C-regex + `DocumentIR` + PEP 273 `plugins.pyz` (`<=50%` size). Measured 3-tier speedups: **>=100x** warm memoized fast-path, **~3x-15x** cold single-pass unseen text, **>=100x** multi-doc unseen batch stream vs v2 CLI.

## Quickstart
```bash
python scripts/pack_pyz.py --verify && python -m writehub.cli doctor --json
python -m writehub.cli recon --topic "deterministic rubric synthesis" --json
python -m writehub.cli manuscript . --domain tech_security_report --json
python -m writehub.cli polish examples/sample_brief.md --mode formal-safe --json
python -m writehub.cli bench --iterations 60 --json
python -m writehub.cli sanitize . --strict --json
```
License: [MIT](./LICENSE)
