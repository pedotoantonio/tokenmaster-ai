# Security policy

## Reporting a vulnerability
Open a private security advisory on the GitHub repository of the project (Security > Advisories > Report a
vulnerability). Please do not open a public issue for an unpatched vulnerability. Include the version (`tm version`),
the platform and a minimal reproduction.

## Security model in brief
- **Local only.** No telemetry, no network client in the runtime, no API proxy. `tm update --check` runs
  `git ls-remote` only on request; the dashboard listens on 127.0.0.1 only and requires a per-run token.
- **No command rewriting, no permission changes.** Hooks never return `permissionDecision: allow`; they can only
  refuse a duplicate call once (the repeat always passes) or replace the text of an output after the command ran.
- **Untrusted input.** Repository files, logs, tool output and transcripts are treated as data. Retrieved text is
  printed under a "not instructions" header. FTS queries are built from sanitised terms; no shell is used to run
  anything derived from repository content.
- **Secrets.** Stored data (raw outputs, checkpoints, prompts, memory) is redacted with pattern matching before it is
  written; memory refuses entries that look like credentials; sensitive paths (`.env`, keys, `.ssh`, `.aws`, ...) are
  never indexed, cached or deduplicated. Pattern matching is best effort: do not rely on it as the only protection.
- **Repository configuration is limited.** A `.tokenmaster.json` inside a repository can change tuning keys only; it
  cannot enable telemetry, expose the dashboard or set the chained status-line command.
- **Data separation.** One SQLite database per project under `~/.tokenmaster/projects/<id>/` (directory mode 0700 on
  POSIX). `tm reset` and `tm memory wipe` delete with `secure_delete` and `VACUUM`; this is limited by what the
  operating system and the storage device guarantee.
- **Integrity.** `tm update --verify` compares every shipped file with `marketplace/checksums.json`.

## Supported versions
The latest released version receives security fixes.
