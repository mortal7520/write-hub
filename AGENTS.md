# WriteHub Contributor & Agent Guidelines (v3.0)
1. Keep `writehub/` (`3` loose modules + PEP 273 `plugins.pyz`) 100% Python >= 3.10 stdlib and `public/` vanilla ES2022 without CDN calls.
2. Follow `SPEC.md` & `DESIGN.md` (`editorial-broadsheet`); zero purple gradients or middle dots (`U+00B7`/`U+30FB`).
3. Route via `registry.py` (`compile_context_matrix`) across 32 domains; ground facts or emit `[NEED: ...]`.
4. Unpack/repack `plugins.pyz` via `scripts/pack_pyz.py`; verify `unittest`, `wh sanitize . --strict --json`, and `wh bench --json`.
