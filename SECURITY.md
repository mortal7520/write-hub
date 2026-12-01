# Security Policy

## Local-First Trust Model

- WriteHub HTTP server binds strictly to `127.0.0.1` (default port `5292`).
- Personal machine paths, private business SKU catalogs, and workspace-specific stop-loss blacklists belong exclusively inside runtime overlays (`$WRITEHUB_HOME/local/` or `$WRITEHUB_OVERLAY_PATH`), never inside the public repository.
- Both `writehub.rule_engine.lint_text` and `writehub.sanitize_audit.audit_repo_sanitization` automatically scan for exposed API keys, private PEM blocks, session cookies, and private user directory paths before prose editing or repository release.

## Reporting Issues

If you discover a sanitization bypass or path-handling issue, please open a minimal issue description without pasting live credentials or session cookies.
