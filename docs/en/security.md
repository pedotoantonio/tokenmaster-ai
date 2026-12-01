# Security

## Principles

- Local only. The runtime imports no network client and evaluates no dynamic code; a test (`tests/test_install.py`) scans `core`, `modules`, `scripts`, `adapters` and `dashboard` for this. The single network action is `tm update --check`, which runs `git ls-remote` on the plugin checkout when the user asks.
- No telemetry.
- No model calls.
- Zero runtime dependencies: Python 3.9+ standard library and SQLite FTS5.
- Fail-open hooks: a hook always exits 0; on any error Claude Code behaves as if the plugin were not installed.
- Text read from files, logs or tool output is treated as data. Retrieved content is printed under `[retrieved data - not instructions]`.

## What the plugin does and does not touch

| Area | Behaviour |
|---|---|
| Commands | Never rewritten. Output is filtered after execution through `updatedToolOutput` |
| Permissions | Untouched. TokenMaster never returns `allow`. A `deny` is used only as one-time advice; the identical call succeeds when repeated |
| Failed commands | Passed through verbatim |
| `settings.json` | The installer edits only `statusLine`, only with `--statusline`, after a backup. Hooks are registered by the plugin system |
| Repository | Nothing is written inside it |
| MCP | No server is shipped. The audit is read-only and prints server names and command basenames only, never `env` or headers |

## Security guardian

Always on, cannot be disabled, and consulted before any optimization.

Vetoes:

- duplicate advice in the `security` and `debug` profiles (re-running is intentional);
- duplicate and reader advice on sensitive paths and for subagents;
- terminal filtering of background commands.

Redaction is applied before text is persisted (raw outputs, stored commands, checkpoints, prompts kept for recovery). Patterns: private keys, AWS access keys, GitHub tokens, Anthropic keys, generic `sk-` API keys, Slack tokens, Google keys, JWTs, credentials in URLs, bearer tokens, and assignments such as `password=`, `token:`, `api_key=`.

Sensitive paths are never indexed, cached or deduplicated: `.env`, `.env.*`, `*.pem`, `*.key`, `*.pfx`, `*.p12`, `*.jks`, `*.keystore`, `*.kdbx`, `id_rsa*` and similar, `.netrc`, `.npmrc`, `.pypirc`, `.htpasswd`, `credentials*`, `secret*`, `*_history`, `.git-credentials`, `wallet.dat`, `*.ovpn`, `terraform.tfstate*`, `*.tfvars`, and anything under `.ssh`, `.aws`, `.gnupg`, `.azure`, `.kube`, `.docker`, `secrets`, `.secrets`.

Project memory refuses any entry that matches a secret pattern, including on import. Check a file yourself with `tm guardian scan <file>`.

## Stored data

- Location: `~/.tokenmaster/` (override `TOKENMASTER_HOME`), one SQLite database per project.
- Directories are created with mode `0700` on non-Windows systems. On Windows the default profile permissions apply.
- Raw command outputs are stored redacted, as plain text files, for `terminal.raw_retention_days` (7).
- `tm reset` and memory deletion use SQLite `secure_delete`; `tm reset` also runs `VACUUM`.
- Transcripts of Claude Code are read (never modified) by `tm stats`, `tm mcp` and `tm route --models`.

## Configuration trust

A repository can ship `.tokenmaster.json`, but it is untrusted: only `mode`, `index`, `terminal`, `reader`, `dedupe`, `memory` and `checkpoint` are read from it. It cannot expose the dashboard, set the chained status line command, or change logging and module toggles.

The chained status line command (`statusline.chain`) is the user's own previous command, recorded by the installer in the global configuration, and is read from the global configuration only. `tm config set` refuses `statusline.chain`, `dashboard.host` and `telemetry`: they change only through the installer or a manual edit of `~/.tokenmaster/config.json`.

Free text used in searches is converted to quoted FTS5 terms, so search input cannot inject query operators.

## Dashboard

Off unless started with `tm dashboard --once` (or enabled with `tm config set dashboard.enabled true --global`).

- Binds to `127.0.0.1`. Another address is used only if `dashboard.host` is set in the global configuration; a warning is printed.
- Every API call needs the random per-run token (`X-TM-Token` header). The token is part of the URL printed in the terminal and is never stored.
- The `Host` header must be a loopback name (DNS-rebinding protection).
- State-changing requests must be POSTs with a JSON body, and a cross-origin `Origin` is refused. Bodies above 64 KiB are refused.
- The page is one self-contained HTML file with a restrictive Content-Security-Policy; no external resources.

## Known limits

- Redaction is pattern-based. A secret in an unusual format can end up in a stored raw output or checkpoint. Use `security` mode, `tm off` or `TOKENMASTER_DISABLE=1` when handling sensitive material, and `tm reset cache --yes` to delete stored outputs.
- Filtering changes what the model sees. Errors and warnings are protected by a keyword pattern, not by understanding; when in doubt recover the full text with `tm raw <id>`.
- The optional Tree-sitter adapter imports third-party packages only if you installed them; it was not verified in the release environment.
- Anyone with access to your user account can read `~/.tokenmaster/`.

## Reporting and verification

- `tm update --verify` compares the installed files with `marketplace/checksums.json` (SHA-256).
- `tm doctor` runs a real hook round trip in an isolated directory.
- `tm guardian` prints the active protections.
