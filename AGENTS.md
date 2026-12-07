# WriteHub v9.0 Agent Contract

- Zero-dependency Python (`>=3.10`, `dependencies = []`), strict 5-layer / 6-stage architecture (`kernel -> connectors -> stages.{intake,knowledge,truth,craft,longform,publish} -> surfaces`) with zero cross-stage imports and zero artificial LOC/truncation caps.
- Real OSS engines and sibling bridges first: 25 local OSS engines (Weavon, Harper, Vale 8-pack, Lychee, Typst, Tinymist, Marp, Wenyan, Afterwriting, llama.cpp, etc.) + optional sibling bridges (WebSearchCrawl, CollabHub, AnchorWheel, Ego-Lite, CuaDriver, Gmail, cf, NotebookLM).
- Keep `modules.json` declarative (14 converged modules, 32 capability slots, tombstones); machine-local overrides, receipts, and hash-chained changelogs stay out-of-tree under `WRITEHUB_HOME/{local,data/status}/`.
- Verify before push: `wh arch-audit --strict`, `wh module verify`, `wh eval --strict`, `wh sanitize . --strict`, `unittest`.
