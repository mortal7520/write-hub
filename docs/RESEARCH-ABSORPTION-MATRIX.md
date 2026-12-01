# Research & Engineering Absorption Matrix

WriteHub synthesizes empirical NLP research and open editorial engineering patterns into a clean-room MIT Python stdlib core with zero external runtime dependencies.

| Pattern | Research / Engineering Source | License Boundary | WriteHub Implementation |
| --- | --- | --- | --- |
| Declarative lint packs & markup masking | `vale-cli/vale` | MIT | `writehub/rule_engine.py` + `packs/*.json` (15 declarative packs) |
| CJK spacing, punctuation & register protection | `sparanoid/chinese-copywriting-guidelines`, `huacnlee/autocorrect`, `LifelongLazyLearner/qu-ai-wei` | MIT | `mask_protected_spans()`, formal/clinical exemptions, secret blocker |
| Multi-register stylometry & model fingerprints | `Nanako0129/sepia`, `EQ-Bench/Slop-Forensics`, `NousResearch/autonovel` | MIT / Public Research | `writehub/stylometry_v2.py` (burstiness CV, modifier bloat, QUD, model calibration) |
| Voice-DNA & Voice-Dissolver protected spans | `taxueseek/plainspoken-writing`, `weijt606/anti-vibe-writing` | MIT | `writehub/voice_dna.py` (`extract_voice_dna`, `build_protected_spans`, drift audit) |
| Fact-lock vs. voice-transfer drift detection | `benikigai/timbre`, `cgallic/kai-cmo-harness` | Public / MIT (`scripts/quality_gates/`) | `writehub/evidence_lock.py`, E/C/O separation, `[NEED: ...]` unlocks |
| Situation A/B/C, Seven Sweeps & Swap Test | `coreyhaines31/marketingskills`, `mikiarlo3/ai-copywriter`, `cdeistopened/content-os` | MIT | `writehub/blueprints.py`, `writehub/conversion_engine.py` |
| Anti-overlap edit lock & ad-law compliance | `hirekarl/verbatim`, `Jackywxsz/Jacky-Content-OS`, `feichanggege/ecommerce-visual-copywriting-skill` | MIT | `writehub/span_lock.py`, `writehub/compliance_guard.py`, `packs/ad_law_cn.json` |
| Multi-view publishing & 9:16 script bridge | `Yann-ar/zh-longform`, `adongwanai/adong-media-desk` | MIT / Architecture-only | `writehub/deriver.py`, `writehub/script_bridge.py` |
| Four-persona cold-read council & Elo ranking | `haowjy/creative-writing-skills`, `NousResearch/autonovel` | Apache-2.0 / Architecture-only | `writehub/editorial_council.py` |
| Event-sourced continuity & knowledge bounds | `Magnet`, `SCORE`, `STORYTELLER`, `jingtai123/Novel-Control-Station-Skill` | Academic / MIT | `writehub/canon_engine.py` (`CanonStateEngine`, propagation debts, `reveal_floor_unit`) |
| Peer MCP App & A2A interop | `modelcontextprotocol`, `a2aproject/A2A` | Apache-2.0 / MIT | `writehub/mcp_server.py` (SEP-1865 UI), `writehub/http_server.py` (`/.well-known/agent-card.json`) |
