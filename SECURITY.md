# Security Policy

## Local-First Trust Model

- **Loopback-Only HTTP (`127.0.0.1:5292`)**: The HTTP server binds strictly to loopback and enforces non-empty loopback `Host` (DNS rebinding guard), loopback `Origin`, `Sec-Fetch-Site` (`same-origin` / `none`), and `Content-Type: application/json` (CSRF guard) on all `POST` requests.
- **HTTP Path & Execution Confinement**: HTTP routes strip arbitrary filesystem path arguments (`out_path`, `out_dir`, `kb_dir`, `base_dir`, `repo_dir`) and local-execution flags (`execute_local`, `execute_ffmpeg`, `confirm_draftbox`, `allow_live_tools`), confining KB access to the configured local KB and restricting local GPU URL probes to loopback `http://`.
- **Subprocess Safety**: Windows `.cmd` / `.bat` wrappers reject shell metacharacters (`&`, `|`, `<`, `>`, `^`, `%`, `"`, `\r`, `\n`), and option tokens (`theme`, `highlight`, `dialect`) are validated against strict allowlists.
- **Public vs Private Separation**: Personal paths, private overlays, and local credentials belong strictly under `$WRITEHUB_HOME/local/` or `$WRITEHUB_OVERLAY_PATH`, never in git. `writehub.kernel.sanitize.audit_repo_sanitization` (`wh sanitize . --strict`) scans all repository files and embedded archives on every CI run.

## Reporting Issues

If you discover a sanitization bypass, CSRF issue, or path-confinement flaw, please open a minimal issue description without pasting live credentials or private data.
