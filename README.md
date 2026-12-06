# WriteHub v4.0

WriteHub helps a writer study a field and make an original piece for its audience. A paper needs an argument that survives scrutiny. A buyer needs enough evidence to decide. A novelist can let a reader notice a discrepancy before a character gives it a name.

A research dossier records why each example was selected, how much of it was available to read, and which editorial moves are worth trying. Recent publication, emerging methods, audience popularity and representative status each call for different evidence. The writer supplies the new work's material and makes the final choices. Short messages can go straight to a brief.


[English](./README.md) | [**简体中文**](./README.zh-CN.md) | [**Changelog**](./CHANGELOG.md) | [**Security**](./SECURITY.md)

## Start with something you need to say

```bash
python -m writehub.cli brief --prompt "Write a message to Mum. I'll be home late. Please eat without me." --domain everyday_writing --audience "Mum"
```

The brief keeps the assignment in your words. One possible message is “Home late tonight, Mum. Eat without me.” The writer supplies the final wording.

For a product listing, pass the source material separately. Here the requested 80% saving is a target. The supplied file describes what the buyer actually gets.

```bash
python -m writehub.cli brief --prompt "Describe the product. We hope to save 80% of the time but have not measured it." --domain ecommerce_listing --evidence examples/sample_evidence.txt
```

## Key Capabilities
1. **Modular & Physically Detachable Micro-Kernel (`modules.json`, `wh module`)**: 6-layer Directed Acyclic Graph (`DAG`: `kernel -> plugins / renderers / adapters -> surfaces -> facade`), 45 manifest units (`41` detachable + `4` core surfaces) & `8` capability slots (`READY | DETACHED | SKIPPED | BROKEN`), `<= 400` lines per `.py` file, Spec-vs-Status separation, and SQLite `set_authorizer` table ownership.
2. **32 Orthogonal Domains (7 Families) & Anti-Checklist Vitality (`vitality_guard`)**: Empirical Chinese/English de-AI tell detection (`arXiv:2605.12474`, `lieflat` 2.83M-char corpus), dialogue-masked fiction rules (`"md": true`), staccato punch exemption, clinical negation conservation, and **653 compiled Trie rules** across **23 packs** + **40 recipes**.
3. **5-tuple Numeric Entailment, Live 5-Index Citations & `PARL` Rubric (`wh cite-check`, `wh calibrate`, `wh pipeline`)**: Verifies polarity/entity-swap/SI-unit/ratio claims, checks BibTeX/`DOI` records across Crossref/OpenAlex/Semantic Scholar/arXiv/DBLP (`retracted` / `identifier_hijacked` / `citation_laundering` + `GB/T 7714`), runs `zlib` marginal-gain dynamic rubrics, and executes checkpointed Private Use Area (`PUA`) `prepare -> commit` rewrites.
4. **14-View Native Derivation & Typst/Quarto Manuscript Systems (`wh derive`, `wh manuscript`)**: Emits zero-dep Open Office XML (`OOXML`) `.docx` (`gbt9704` `37/35/28/26mm` twips, `academic`, `memo`), `1080x1440` 3:4 `xhs_svg` decks, `typst_pdf`, 4 WeChat themes, `SRT`, slides, and audits `.md`/`.tex`/`.typ`/`.qmd` cross-references and Requirement Traceability Matrix (`RTM`).
5. **5-Pillar Governance & >=100x Speed (`wh arch-audit`, `wh eval`, `wh profile`, `wh review-pack`, `wh upgrade-check`)**: Abstract Syntax Tree (`AST`) architecture linter, gold-corpus F1/FPR regression gate, deterministic code-review pack, SQLite backup migration verifier, inline heatmap Studio Canvas + `/api/span-apply` surgical gutter, and `>=100x` warm/batch speedups.

## Quickstart
```bash
python -m writehub.cli arch-audit --strict --json && python -m writehub.cli module verify --json
python -m writehub.cli eval --strict --json
python -m writehub.cli pipeline examples/sample_brief.md --action polish --json
python -m writehub.cli cite-check examples/sample_brief.md --offline --json
python -m writehub.cli manuscript . --domain tech_security_report --json
python -m writehub.cli sanitize . --strict --json
```
License: [MIT](./LICENSE)
