# Contributing to WriteHub

WriteHub stays intentionally portable, auditable, and dependency-free:

1. **Zero Runtime Dependencies**: Core modules under `writehub/` must use Python >= 3.10 standard library only.
2. **Permissive Clean-Room Code Only**: All code and default rule packs under this repository are MIT-licensed original implementations. Do not paste code or prompt dumps from GPL, AGPL, SSPL, or unlicensed upstream repositories.
3. **Register & Style Firewall Separation**: Respect domain style boundaries across fiction, vertical script, nonfiction columns, visual cards, spoken video, e-commerce listings, overseas English copy, technical/security reports, and formal prose.
4. **Evidence First**: Never fabricate benchmark timings, file counts, prices, or citations in rule tests or derived copy.
5. **Pre-Commit Verification**: Run unit tests and the built-in sanitization scanner before committing:

```bash
python -m unittest discover -s tests -p "test_*.py" -v
python -m writehub.cli sanitize . --json
```
