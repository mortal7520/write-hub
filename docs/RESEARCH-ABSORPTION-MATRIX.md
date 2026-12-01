# Research & Engineering Absorption Matrix

WriteHub synthesizes peer-reviewed 2024-2026 NLP/HCI research and verified permissive open-source patterns into a clean-room MIT Python stdlib core with zero external runtime dependencies.

| Pattern | Verified Research / OSS Source | License Boundary | WriteHub v2.0 Implementation |
| --- | --- | --- | --- |
| Declarative lint packs & markup masking | `vale-cli/vale`, `amperser/proselint` | MIT / BSD-3-Clause | `writehub/rule_engine.py` + `packs/*.json` (17 packs) |
| Structure-preserving PUA span polisher | Clean-room PUA bracketing (`\uE000WH...`) + `huacnlee/autocorrect` | MIT | `writehub/polisher.py` (byte-identical frontmatter, nested fences, inline code, URLs, tables, headings + auto-rollback) |
| Chinese translationese & formal exemptions | `op7418/Humanizer-zh` (`f4518a8eab97`), formal-register linguistics | MIT | `writehub/translationese_guard.py` (`的`-chains w/ tech compound allowlist, reducible nominalizations, `被...所`, pronoun bloat) |
| Over-defensive hedging filter | `arXiv:2610.36717v1` (2026-10) | Academic | `writehub/translationese_guard.py` & `writehub/auditor.py` filtering empty editorial hedging while retaining evidence blockers |
| Degeneration & trace residue scanner | `zenstory-ai/oh-story-claudecode` (`7f2eb1c11d61`), `blader/humanizer`, `hardikpandya/stop-slop` | MIT | `writehub/degeneration_guard.py` (zero-width chars, trace/citation tags, loops, pinyin censorship w/ acronym immunity) |
| Stylometry & edit-mode delta calibration | `arXiv:2608.27855v2` (2026-08), `arXiv:2504.07532v3` (`WQRM`), `arXiv:2510.14616v2`, `arXiv:2509.19163v3` | Academic | `writehub/stylometry_v2.py` (`lexical_density`, `char_entropy`, `edit_mode` deltas vs unedited baseline) |
| Continuous user preference learning | `arXiv:2404.15269v3` (`PRELUDE`/`CIPHER`), `arXiv:2505.23815v1` (`PROSE`), `weijt606/anti-vibe-writing` (`c92b36064fad`) | Academic / MIT | `writehub/preference_learner.py` (diff rule extraction, `speculative -> observed -> verified`, `AnchorWheel` log ingestion) |
| Governed memory & epistemic lineage | `caura-ai/caura` (Apache-2.0) | Apache-2.0 | `writehub/store.py` (SQLite WAL + FTS5/CJK-BM25 fallback + `supersedes_slug` lineage) |
| Atomic claim verification (`SAFE`) | `google-deepmind/long-form-factuality` (`arXiv:2403.18802v4`) | Apache-2.0 / Academic | `writehub/claim_graph.py` (atomic claims, bipartite evidence edges, `factuality_f1`, `[NEED: ...]` unlocks) |
| Long-form multi-perspective planning | `stanford-oval/storm`, `THUDM/LongWriter` (`AgentWrite`) | MIT / Apache-2.0 | `writehub/longform_planner.py` (STORM perspective outline + exact-sum AgentWrite DAG + 22 subgenres) |
| Schwartz funnel & Bradley-Terry arena | `kangarooking/viral-copywriting-skill` (`4828df5a62e6`), `feichanggege/ecommerce-visual-copywriting-skill` (`7fd4abaa5a28`), `Jakeschincariol/instagram-agent-skill`, `jnMetaCode/agency-agents-zh` | MIT | `writehub/copy_arena.py` (5 awareness stages, 14 funnel modules, 5-slide deck, Bradley-Terry tournament) |
| Composable editorial recipes | `danielmiessler/Fabric` (MIT, 44,816 stars) | MIT | `writehub/recipes.py` (24 recipes across 4 categories) |
| Everyday correspondence triage | Clean-room social/workplace register rules | MIT | `writehub/polisher.py` (`compose_everyday_blueprint`, 7 recipients x 7+ intents) |
| MCP Apps, A2A, TOON & OTLP traces | `modelcontextprotocol/ext-apps`, `toon-format/toon`, `a2aproject/A2A`, `open-telemetry/semantic-conventions-genai` | MIT / Apache-2.0 | `writehub/mcp_server.py` (20 tools, 3 profiles), `writehub/http_server.py`, `writehub/store.py` (`otlp_spans`) |
