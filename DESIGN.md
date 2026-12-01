# WriteHub Design Specification (Editorial Broadsheet)

> Preset: `editorial-broadsheet` (Warm Paper & Vermilion Ink) | Companion to CollabHub Warm Ivory

## 1. Visual Direction & Rationale

WriteHub is a craft-first writing and editorial studio. Its surface resembles fine archival broadsheet paper paired with editorial proofreader ink rather than generic SaaS neon cards. Users spend hours drafting, diagnosing AI prose tells, and reviewing derived channel layouts; low-glare warm surfaces and restrained vermilion/moss ink markers preserve reading stamina and legibility.

## 2. Color Tokens (CSS Custom Properties)

### Light Theme (`data-theme="light"`, Default)
- `--bg-canvas`: `#FAF9F5` (Warm Archival Paper)
- `--bg-surface`: `#FFFFFF` (Crisp Manuscript Sheet)
- `--bg-muted`: `#F3EFE6` (Stone Margin Band)
- `--bg-code`: `#F6F3EC` (Warm Monospace Inset)
- `--ink-primary`: `#181715` (Deep Carbon Ink)
- `--ink-secondary`: `#57534C` (Graphite Note Ink)
- `--ink-muted`: `#6F6A61` (Margin Annotation Ink, >= 4.5:1 on white)
- `--border-subtle`: `#E5DFD3` (Paper Rule Line)
- `--border-strong`: `#CFC6B4` (Active Hairline Rule)
- `--accent-primary`: `#B85A3A` (Editorial Vermilion)
- `--accent-hover`: `#9D472B` (Pressed Vermilion)
- `--accent-soft`: `rgba(184, 90, 58, 0.10)`
- `--status-ok`: `#2E6B4E` (Proof Verified Moss)
- `--status-warn`: `#9A6315` (Review Amber)
- `--status-bad`: `#B63E2E` (Blocking Crimson)

### Dark Theme (`data-theme="dark"`)
- `--bg-canvas`: `#151412` (Warm Espresso Ink Ground)
- `--bg-surface`: `#1E1C19` (Dark Folio Sheet)
- `--bg-muted`: `#26231F` (Warm Slate Band)
- `--bg-code`: `#1A1815` (Dark Terminal Inset)
- `--ink-primary`: `#ECE8DF` (Archival Parchment Ink)
- `--ink-secondary`: `#B6B0A4` (Soft Stone Text)
- `--ink-muted`: `#969084` (Muted Marginalia)
- `--border-subtle`: `#312D27`
- `--border-strong`: `#474139`
- `--accent-primary`: `#D97757` (Warm Terracotta)
- `--accent-hover`: `#E78A6B`
- `--accent-soft`: `rgba(217, 119, 87, 0.14)`
- `--status-ok`: `#4FA87D`
- `--status-warn`: `#E0A646`
- `--status-bad`: `#E26D5C`

## 3. Typography & Rhythm

- **Display / Editorial Serif**: `Georgia, "Noto Serif SC", "Songti SC", "SimSun", serif` for masthead title, pull-quotes, and WeChat preview headings.
- **UI Sans-Serif**: `system-ui, -apple-system, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif` (zero external Google Fonts or CDN links).
- **Monospace Telemetry**: `ui-monospace, "Cascadia Code", "Consolas", monospace` for metrics, rule IDs, SHA-256 receipts, and HTML source output.
- **Separator Rule**: Never use Unicode middle dots (`U+00B7` or `U+30FB`) in badges, telemetry, headings, or copy. Use `|` slashes, vertical dividers, or CSS pill spacing.

## 4. Six-Workspace Layout & Hard Craft Rules

1. **Write & Brief (`studio`)**: Task intent router + Situation A/B/C Pre-Write Brief compiler + Long-Form STORM/AgentWrite planner + Everyday correspondence helper + Draft/Evidence split workspace.
2. **Polish & Learn (`polish`)**: 5-mode deterministic structural polisher (`subtle`, `balanced`, `full`, `voice-match`, `formal-safe`) with protected-span verification badges, side-by-side edit comparison, and interactive `PRELUDE`/`CIPHER` diff rule extraction into SQLite memory.
3. **Audit & Claims (`audit`)**: Stylometry (`edit_mode` deltas) and conversion metric grid + 11-plugin filterable findings list + `SAFE`/`FActScore` atomic Claim-Evidence Graph + `[NEED: ...]` unlock blockers + Edit Span Conflict checker.
4. **Derive & Arena (`derive`)**: Single-master output switcher (`WeChat 2026 HTML`, `XHS 3:4 Cards`, `9:16 Spoken Script`, `Marketplace Listing`, `Overseas EN`) with live HTML preview plus Schwartz 5-stage visual funnel & Bradley-Terry pairwise Copy Arena comparator.
5. **Voice, Memory & Bridge (`voice`)**: Live Voice-DNA extractor + governed memory lineage browser (FTS5/BM25 search) + 12-domain firewall matrix + `CollabHub` peer health, A2A card, OTLP traces, and SHA-256 cold-read handoff builder.
6. **Recipes & Pack Library (`recipes`)**: Searchable library of 24 composable editorial workflows across Everyday, Tech/OSS, Copy/Media, and Narrative categories with one-click Studio prefill.

### Anti-Slop Guarantees
- Zero purple/indigo-to-pink linear gradients.
- Zero stacked generic eyebrow pills above every section heading.
- Zero dead CTA buttons (`href="#"` or no-op click handlers); every button executes real backend API calls or deterministic offline demo JS when hosted statically (`?demo=1`).
- Accessible `:focus-visible` outlines, semantic landmarks (`header`, `nav`, `main`), `<meta name="viewport">`, and tested desktop (`1440x900`) + mobile (`390x844`) responsive stacking without horizontal overflow.
