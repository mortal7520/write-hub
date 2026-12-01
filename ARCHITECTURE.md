# WriteHub Architecture

WriteHub is an independent, local-first universal writing and copywriting terminal designed as a clean peer to multi-agent engineering control planes such as CollabHub (`127.0.0.1:5290`). Every runtime component relies solely on Python >= 3.10 standard library modules and vanilla ES2022 browser assets.

## Layered System Design

```text
+-------------------------------------------------------------------------+
| L0 Interfaces: CLI (write-hub / wh) | Web Studio :5292 | TUI | MCP | A2A|
+-------------------------------------------------------------------------+
| L1 12-Domain Orthogonal Router & Firewalls (registry.py)                |
+-------------------------------------------------------------------------+
| L2 Pre-Write Blueprint Compiler & Situation A/B/C Triage (blueprints.py)|
+-------------------------------------------------------------------------+
| L3 Fact-Lock & Provenance Gate (evidence_lock.py + [NEED: ...])         |
+-------------------------------------------------------------------------+
| L4 Declarative Rule Packs & Protected-Span Masking (rule_engine.py)     |
+-------------------------------------------------------------------------+
| L5 Specialist Engines (contracts.discover_plugins - 7/7 loaded):        |
|    - stylometry_v2, voice_dna, editorial_council                        |
|    - compliance_guard, conversion_engine, span_lock, script_bridge      |
+-------------------------------------------------------------------------+
| L6 Event-Sourced Story Canon & Multi-View Deriver (canon_engine,deriver)|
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
11. `everyday_writing` - Everyday emails, messages, replies, and personal prose without chatbot templates.
12. `open_source_launch` - Bilingual GitHub READMEs, Release Notes, and Show HN copy anchored in verified commands and numbers.

## Sibling Cooperation With CollabHub

- **Standalone Resilience**: All WriteHub CLI, TUI, MCP, HTTP (`127.0.0.1:5292`), and SQLite WAL features operate completely independently if CollabHub (`127.0.0.1:5290`) is stopped.
- **Bidirectional Peer Handshake**: `writehub/collab_bridge.py` probes CollabHub, issues SHA-256 audit handoffs compatible with `/api/v4/handoffs/validate`, and produces spoiler-free cross-family blind review prompts.
- **Clean Open-Source Boundary**: Personal workspace paths, machine-specific stop-loss blacklists, and custom local packs reside exclusively inside `$WRITEHUB_HOME/local/`, verified by `writehub sanitize`.
