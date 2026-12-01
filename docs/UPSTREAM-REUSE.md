# Upstream Reuse & Clean-Room Provenance Matrix

WriteHub is built with **100% clean-room Python 3.10+ standard library code** and **vanilla ES2022 HTML/CSS/JS**. Zero external dependencies are required at runtime, and zero GPL, AGPL, or proprietary code/prompts are copied into this repository.

| Capability Domain | Reference Patterns & Projects | License Boundary | WriteHub Clean-Room Implementation |
| --- | --- | --- | --- |
| Declarative Rule Packs & Span Masking | `vale-cli/vale` | MIT | `writehub/rule_engine.py` (`existence`, `substitution`, `occurrence`, `repetition`, `conditional`, `metric`, code/frontmatter masking) |
| CJK Copywriting & Typography | `sparanoid/chinese-copywriting-guidelines`, `huacnlee/autocorrect` | MIT | `writehub/rule_engine.py` CJK-Latin spacing, fullwidth punctuation, and residual-citation scanners |
| Multi-Register De-AI Scrubbing | `blader/humanizer`, `LifelongLazyLearner/qu-ai-wei`, `EQ-Bench/Slop-Forensics` | MIT / Public Research | `packs/common_zh_quaiwei.json`, `packs/common_en_humanizer.json`, `writehub/stylometry_v2.py` (8 register families, formal/legal protection) |
| Stylometry, QUD & Model Calibration | `Nanako0129/sepia`, `NousResearch/autonovel`, `PenglongHuang/chinese-novelist-skill`, `haowjy/creative-writing-skills` | MIT / Apache-2.0 / Architecture-only | `writehub/stylometry_v2.py`, `writehub/voice_dna.py`, `writehub/editorial_council.py` |
| Event-Sourced Story Canon | `Magnet`, `SCORE`, `STORYTELLER`, `jingtai123/Novel-Control-Station-Skill` | Academic / MIT | `writehub/canon_engine.py` (`EventSourcedCanon`, knowledge asymmetry floor, injury/prop locks, phonetic collision guard) |
| Pre-Write Brief & Conversion CRO | `coreyhaines31/marketingskills`, `mikiarlo3/ai-copywriter`, `cdeistopened/content-os` | MIT | `writehub/blueprints.py`, `writehub/conversion_engine.py` (Situation A/B/C, Seven Sweeps, Swap Test, McDonald's 3s Hook) |
| Evidence Lock & Provenance Audit | `benikigai/timbre`, `cgallic/kai-cmo-harness` | Public / MIT (`scripts/quality_gates/`) | `writehub/evidence_lock.py`, `[NEED: ...]` unlock blocks, E/C/O separation |
| Ad-Law & Anti-Overlap Span Guard | `Jackywxsz/Jacky-Content-OS`, `hirekarl/verbatim`, `feichanggege/ecommerce-visual-copywriting-skill` | MIT | `writehub/compliance_guard.py`, `writehub/span_lock.py`, `packs/ad_law_cn.json` |
| Multi-Channel Derivation | `Yann-ar/zh-longform`, `adongwanai/adong-media-desk` | MIT / Architecture-only | `writehub/deriver.py`, `writehub/script_bridge.py` (WeChat 2026 safe inline HTML, XHS 3:4 cards, 9:16 spoken scripts) |
| Peer Orchestration Interop | `modelcontextprotocol`, `a2aproject/A2A`, `CollabHub` | Apache-2.0 / MIT | `writehub/mcp_server.py` (SEP-1865 UI), `writehub/http_server.py` (A2A Agent Card), `writehub/collab_bridge.py` |
