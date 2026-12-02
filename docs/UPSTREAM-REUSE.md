# Upstream Reuse & Clean-Room Matrix (v3.0)
Zero runtime dependencies; 100% clean-room Python >= 3.10 stdlib & ES2022; zero GPL/AGPL code.

| Domain | Reference Projects | Boundary | WriteHub Module |
| --- | --- | --- | --- |
| Automaton & `.pyz` | `flashtext` (MIT), `harper` (Apache-2.0), `typos` (Apache-2.0), `vale` (MIT) | Permissive | `fast_core.py`, `rule_engine.py`, `pack_pyz.py` |
| X-Ray & Omni-Context | `write-good` (MIT), `paper-audit-skill` (MIT), `local-citation-verifier` (MIT); Excluded: `texlab`, `translate` (GPL-3.0) | GPL Excluded | `registry.py` (32), `xray_engine.py`, `packs/` (23) |
| CJK & Polisher | `Humanizer-zh`, `chinese-copywriting-guidelines`, `autocorrect` (MIT) | MIT | `polisher.py`, `translationese_guard.py` |
| De-AI & Guards | `humanizer`, `stop-slop`, `im-not-ai`, `oh-story-claudecode` (MIT) | MIT | `degeneration_guard.py`, `revision_guard.py` |
| Memory, Arena & MCP | `anti-vibe-writing` (MIT), `long-form-factuality` / `caura` (Apache-2.0), `storm` / `ext-apps` / `toon` (MIT) | Permissive | `preference_learner.py`, `claim_graph.py`, `store.py`, `deriver.py`, `recipes.py`, `mcp_server.py` |
