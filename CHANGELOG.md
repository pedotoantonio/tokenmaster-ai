# Changelog

All notable changes to TokenMaster AI are recorded here. The format follows Keep a Changelog; versions follow SemVer.

## [1.0.0] - 2026-11-30

First release.

### Added
- TokenMaster Core: hook orchestrator with per-event module dispatch, time budget, fail-open behaviour,
  one decision per tool call and one transformation per tool output.
- 14 modules: response-compression, terminal-optimizer, context-manager, codebase-intelligence,
  intelligent-file-reader, project-memory, model-router, mcp-optimizer, session-recovery, duplicate-prevention,
  task-planner, token-analytics, adaptive-engine, security-guardian.
- 13 modes (off, auto, eco, lite, balanced, aggressive, maximum, development, debug, documentation, security,
  research, architect) with global and per-project configuration.
- `tokenmaster` skill (`/tokenmaster-ai:tokenmaster`) and the `tm` command line.
- Subagents `tm-scout` (Haiku) and `tm-worker` (Sonnet).
- Status line with chaining of a pre-existing status line.
- Optional local dashboard (loopback only, per-run token, English and Italian, light and dark).
- Installer for bash and PowerShell: dry run, user/project/local scope, update, repair, reinstall, uninstall,
  rollback, backups, installation report.
- Offline benchmark with a quality gate; opt-in live A/B harness (not executed for this release).
- Packaging: reproducible zip, SHA-256, `marketplace/checksums.json`, `tm update --verify`.
- Documentation in English and Italian.

### Known limitations
- Hook latency of roughly 160-280 ms per call on Windows, depending on the interpreter (Python process start-up).
- Regular-expression parsing for non-Python languages; the Tree-sitter adapter is experimental and unverified.
- No embedding-based semantic search; no automatic model switching (not supported by Claude Code hooks).
- No live comparison against Caveman, RTK or Context Mode was run.
