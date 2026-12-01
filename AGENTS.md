# WriteHub Contributor & Agent Guidelines

1. **Zero Runtime Dependencies**: Keep `writehub/` 100% pure Python >= 3.10 standard library and `public/` vanilla ES2022 HTML/CSS/JS with zero external CDN requests.
2. **Specifications & Design Contracts**: Follow `SPEC.md` and `DESIGN.md` (`editorial-broadsheet` Warm Paper & Vermilion Ink). Never introduce generic purple gradients or Unicode middle dots (`U+00B7` or `U+30FB`).
3. **12-Domain Isolation**: Route through `registry.py` and `blueprints.py` before generating prose; keep `EvidenceLedger` facts strictly grounded or emit `[NEED: ...]`.
4. **Verification & Sanitization**: Always run `python -m unittest discover -s tests -p "test_*.py" -v` and `python -m writehub.cli sanitize . --json` after edits and before committing. Keep private paths, blacklists, and credentials strictly in user-local overlay files outside this repository.
