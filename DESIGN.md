# WriteHub Design Specification (Editorial Broadsheet v4.0)
> Preset: `editorial-broadsheet` (Warm Paper & Vermilion Ink) | Peer to CollabHub (`127.0.0.1:5290`)

## 1. Visual Direction
Archival broadsheet paper paired with editorial proofreader ink reduces glare across sustained drafting, LaTeX, legal, clinical, fiction, and technical reviews.

## 2. Color Tokens
- **Light (`data-theme="light"`)**: `--c0` `#FAF9F5`, `--c1` `#FFFFFF`, `--c2` `#F3EFE6`, `--c3` `#F6F3EC`, `--c4` `#181715`, `--c5` `#57534C`, `--c6` `#6F6A61`, `--c7` `#E5DFD3`, `--c8` `#CFC6B4`, `--c9` `#B85A3A`, `--ca` `#9D472B`, `--ok` `#2E6B4E`, `--wn` `#9A6315`, `--bd` `#B63E2E`.
- **Dark (`data-theme="dark"`)**: `--c0` `#151412`, `--c1` `#1E1C19`, `--c2` `#26231F`, `--c3` `#1A1815`, `--c4` `#ECE8DF`, `--c5` `#B6B0A4`, `--c6` `#969084`, `--c7` `#312D27`, `--c8` `#474139`, `--c9` `#D97757`, `--ca` `#E78A6B`, `--ok` `#4FA87D`, `--wn` `#E0A646`, `--bd` `#E26D5C`.

## 3. Typography, Inline Heatmap Canvas & Workspaces
- **Fonts**: `--f0` `Georgia,"Noto Serif SC",serif`, `--f1` system sans, `--f2` `ui-monospace,Consolas,monospace`. Zero Unicode middle dots (`U+00B7`/`U+30FB`).
- **Inline Heatmap Canvas & Surgical Gutter (`canvas.js`, `gutter.js`)**: Scroll-synced `.canvas-backdrop` highlights shielded tokens (`.wh-shield`), style warnings (`.wh-slop`), and blocking issues (`.wh-blk`) directly behind `#draftInput`; `#surgicalGutter` applies `/api/span-apply` fixes with multi-step Undo; `#moduleSwitchboard` displays live detachable module states.
- **Six Workspaces**: `studio` (32 domains + 4-axis matrix + heatmap canvas), `polish` (5 math/table-safe modes + diff), `audit` (6-gate `KPI` + surgical gutter + X-Ray + Claim Graph + Recon + Research + Manuscript), `derive` (14 views incl. `xhs_svg` `DOM` preview, `docx`, `typst_pdf` + Bradley-Terry Arena), `voice` (Voice-DNA + `FTS5`/`BM25` + `CIPHER`/AnchorWheel), `recipes` (40 recipes + detachable module switchboard + `>=100x` bench + `A2A`/`OTLP`).
- **Guarantees**: Zero purple gradients, zero inline `style=` in `index.html`, semantic landmarks, `:focus-visible`, zero horizontal overflow on desktop (`1440x900`) and mobile (`390x844`).
