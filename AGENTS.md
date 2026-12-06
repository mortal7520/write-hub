# WriteHub v7.0 Agent Contract

- Thin zero-dep Python (`>=3.10`, `dependencies = []`, `<10k` LOC total, `<=400` LOC/file).
- Real MIT/Apache-2.0 OSS engines first: Harper, Vale, Typst, Marp, Wenyan, Afterwriting, MarkItDown, llama.cpp.
- Keep `modules.json` declarative; machine-local paths/keys stay out-of-tree under `WRITEHUB_HOME/local/`.
- Verify before push: `wh arch-audit --strict`, `wh module verify`, `wh eval --strict`, `wh sanitize . --strict`, `unittest`.
