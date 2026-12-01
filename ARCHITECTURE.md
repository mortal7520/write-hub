# WriteHub Architecture (v2.0.0)

WriteHub is an independent, local-first autonomous writing, deterministic polishing, preference-learning, and copywriting terminal designed as a clean sibling to multi-agent engineering control planes such as CollabHub (`127.0.0.1:5290`). Every runtime component relies solely on Python >= 3.10 standard library modules and vanilla ES2022 browser assets.

## Layered System Design

```text
+-------------------------------------------------------------------------+
| L0 Interfaces: CLI (wh / write-hub) | Web Studio :5292 | TUI | MCP (20) |
|                A2A Agent Card | /llms.txt | Lifecycle Hooks | Status HUD|
+-------------------------------------------------------------------------+
| L1 12-Domain Firewalls, Everyday Triage & 24 Recipes                    |
|    (registry.py, polisher.compose_everyday_blueprint, recipes.py)       |
+-------------------------------------------------------------------------+
| L2 Pre-Write Blueprints & Long-Form DAG (blueprints.py,longform_planner)|
+-------------------------------------------------------------------------+
| L3 Deterministic Structural Polisher & Proof-Locking                    |
|    (polisher.py PUA invariants, evidence_lock.py, claim_graph.py SAFE)  |
+-------------------------------------------------------------------------+
| L4 Declarative Rule Packs & Span Masking (rule_engine.py, 17 packs)     |
+-------------------------------------------------------------------------+
| L5 Specialist Engines (contracts.discover_plugins - 11/11 loaded):      |
|    - stylometry_v2, voice_dna, editorial_council, compliance_guard      |
|    - conversion_engine, span_lock, script_bridge, degeneration_guard    |
|    - translationese_guard, preference_learner, copy_arena               |
+-------------------------------------------------------------------------+
| L6 Derivation, Memory Lineage & Telemetry (store.py SQLite WAL + FTS5/  |
|    CJK BM25, deriver.py, canon_engine.py, OTLP GenAI spans, hooks.py)   |
+-------------------------------------------------------------------------+
| L7 Isolated Machine Overlay ($WRITEHUB_HOME/local/) & Sanitize Gate     |
+-------------------------------------------------------------------------+
```

## Twelve Orthogonal Domains

1. `novel_male` - Cold modern Chinese serial fiction (`14%-35%` dialogue, pressure units, anti-dialect).
2. `novel_female` - Slow-burn literary/emotional fiction (`8%-24%` dialogue, close FID, somatic detail).
3. `drama_vertical` - 9:16 vertical motion comic and micro-drama scripts (3s hook, shootable micro-acting, VO cap).
4. `wechat_article` - Longform columns and empirical explainers (mobile paragraph scannability, safe `<section><p>` HTML).
5. `xhs_cards` - 3:4 visual card decks (`cover <= 12` chars, `body <= 45` chars/slide, anti-throttle checks).
6. `short_video_script` - Spoken video timelines (`[Visual | Sec | Spoken]`, 180-220 chars/min stopwatch).
7. `ecommerce_listing` - Grounded peer-seller digital/SKU copy bound strictly to `EvidenceLedger`.
8. `overseas_en_copy` - Concrete SaaS landing pages passing Seven Sweeps and the Competitor Swap Test.
9. `tech_security_report` - Clinical vulnerability reports, RFCs, and postmortems (protected code/repro spans).
10. `general_prose_biz` - Formal proposals, announcements, and executive memos preserving formal/legal registers.
11. `everyday_writing` - Everyday emails, messages, replies, and personal prose without chatbot templates (`compose_everyday_blueprint`).
12. `open_source_launch` - Bilingual GitHub READMEs, Release Notes, and Show HN copy anchored in verified commands and numbers.

## Sibling Cooperation With CollabHub

- **Standalone Resilience**: All WriteHub CLI, TUI, MCP (`core`/`studio`/`full`), HTTP (`127.0.0.1:5292`), lifecycle hooks, and SQLite WAL + FTS5/BM25 features operate completely independently if CollabHub (`127.0.0.1:5290`) is stopped.
- **Bidirectional Peer Handshake**: `writehub/collab_bridge.py` probes CollabHub, issues SHA-256 audit handoffs compatible with `/api/v4/handoffs/validate`, and produces spoiler-free cross-family blind review prompts.
- **Non-Destructive Hook & Config Merging**: `scripts/sync_clients.py` merges WriteHub MCP entries, skills, rules, and hooks alongside CollabHub while verifying pre-existing user and CollabHub hook commands are preserved intact.
- **Clean Open-Source Boundary**: Personal workspace paths, machine-specific stop-loss blacklists, voice corpora, and custom local packs reside exclusively inside `$WRITEHUB_HOME/local/`, verified by `writehub sanitize`.
