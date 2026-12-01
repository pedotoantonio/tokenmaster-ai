# Technical manual

## Repository layout

```
.claude-plugin/plugin.json        plugin manifest (name, version, licence)
.claude-plugin/marketplace.json   marketplace manifest, plugin source "./"
hooks/hooks.json                  eight hook events -> scripts/hook.py
scripts/hook.py                   hook entry point (always exits 0)
scripts/tm.py                     command line
scripts/statusline.py             status line
scripts/installer.py              installer used by install.* / uninstall.*
scripts/package.py                checksums, verify, build
core/                             engine, config, registry, db, classify, paths, shell, tokens, log
modules/<id>/module.json|module.py   the 14 modules
config/defaults.json, modes.json  default settings and mode profiles
skills/tokenmaster/               skill and its references
agents/tm-scout.md, tm-worker.md  subagents (haiku, sonnet)
adapters/                         detection of other tools; optional Tree-sitter adapter
dashboard/server.py, index.html   optional local dashboard
benchmarks/                       corpus, offline benchmark, opt-in live harness
tests/                            unittest suite
bin/tm, bin/tm.cmd                launchers
```

Runtime dependencies: none beyond Python 3.9+ and its bundled SQLite with FTS5.

## Hook contract

`hooks/hooks.json` registers one command per event:

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/hook.py" <Event> 2>/dev/null || python "${CLAUDE_PLUGIN_ROOT}/scripts/hook.py" <Event>
```

| Event | Matcher | Timeout |
|---|---|---|
| SessionStart | all | 15 s |
| UserPromptSubmit | all | 10 s |
| PreToolUse | `Read\|Grep\|Glob\|Bash` | 10 s |
| PostToolUse | `Bash\|Read\|Grep\|Glob\|Edit\|Write\|MultiEdit\|NotebookEdit\|TodoWrite` | 10 s |
| PostToolUseFailure | `Bash` | 10 s |
| PreCompact, Stop, SessionEnd | all | 10 s |

`hook.py` reads the JSON payload on stdin, calls `core.engine.handle(event, payload)` and writes the result. It exits 0 in every case; with `TOKENMASTER_DISABLE=1` it exits before reading anything.

Output of `handle()`:

- `None`: nothing is printed.
- PreCompact: plain text (at most 9000 characters) used as compaction instructions.
- Otherwise a JSON object `{"hookSpecificOutput": {"hookEventName": ...}}` with any of:
  - `additionalContext` (SessionStart, UserPromptSubmit, PreToolUse, PostToolUse);
  - `permissionDecision: "deny"` plus `permissionDecisionReason` (PreToolUse only). TokenMaster never emits `allow`;
  - `updatedToolOutput` (PostToolUse only): the original response object with `stdout` replaced, or a string when the response was a string.

Character budgets for `additionalContext`: SessionStart 2400, UserPromptSubmit 600, PreToolUse 1800, PostToolUse 600.

## Session state

Stored as JSON in table `session_state`, written only when it changed. Keys set by the core: `epoch`, `mut_seq`, `turn`, `task`, `task_prev`, `route`, `source`, `started`, `model`. Modules add `style`, `task_noted`, `route_hinted`, `goal`, `prompts`, `files`, `checks`, `todos`, `last_checkpoint`.

- `epoch` increases at SessionStart with source `compact` or `clear`.
- `mut_seq` increases after Edit, Write, MultiEdit, NotebookEdit and after any Bash command that `core/shell.py` does not classify as read-only.
- `turn` increases at every UserPromptSubmit.

## Database

One file per project: `~/.tokenmaster/projects/<id>/tm.db`, WAL mode, schema version 1 (`PRAGMA user_version`), forward-only migrations applied on open.

| Table | Content |
|---|---|
| `events` | one row per optimization, injection, checkpoint, adaptive decision (module, kind, family, original and delivered tokens, ms) |
| `session_state` | per-session state |
| `tool_calls` | duplicate and read tracking (key, epoch, mut_seq, state, warned) |
| `raw_outputs` | metadata of stored raw outputs |
| `memory`, `memory_fts`, `memory_history` | project memory, FTS5 index, previous versions |
| `files`, `symbols`, `imports`, `code_fts` | code index |
| `docs`, `doc_fts` | document and long-output index |
| `checkpoints` | session checkpoints |
| `plans`, `plan_steps` | task plans |
| `adaptive` | per (module, family) statistics and state |
| `usage_cache` | parsed transcript usage keyed by file mtime and size |

Event kinds counted as savings: `optimize`, `duplicate-avoided`, `reread-avoided`, `outline-first`; `retry` and `recovery` carry tokens that came back and are subtracted. `inject` and `resume` are tokens TokenMaster added.

## Token figures

`core/tokens.py` estimates `len(text) / 4`, with a denser ratio (down to 2.5) for non-ASCII text measured on the first 4000 characters. Every figure derived from it is an estimate. Real usage is read by `token-analytics` from transcript lines of type `assistant` with a `message.usage` object, de-duplicated by message id and request id.

## Shell analysis

`core/shell.py` never executes anything. It splits a command line on `;`, `&&`, `||`, `|` outside quotes, strips wrappers (`sudo`, `env`, `npx`, `uv run`, `python -m`, ...), and decides whether a command is read-only (fixed lists; redirections to a file, `$(` and backticks make it not read-only).

## Command line

`tm.py` dispatches core commands (modes, `status`, `modules`, `config`, `reset`, `doctor`, `update`, `resume`) and module commands (`raw`, `ctx`/`context`, `index`, `memory`, `route`, `mcp`, `checkpoint`, `plan`, `stats`, `report`, `adaptive`, `guardian`, `style`). `benchmark`, `dashboard` and `statusline` load their own scripts. CLI commands bind to the most recently active session of the project. Exit codes: 0 success, 1 failure or nothing found, 2 usage error.

## Logging

`~/.tokenmaster/logs/tokenmaster.log`, level from `logging.level` (`debug`, `info`, `warn`, `error`, `off`; default `warn`). Lines are capped at 2000 characters; the file rotates at 1 MB.

## Tests

```
python3 -m unittest discover -s tests
```

78 test methods in five files. Every test runs against a temporary data directory and a temporary project. What is verified:

| File | Subject |
|---|---|
| `test_filters.py` | quality gate per filter level, content commands verbatim, nothing invented, errors survive truncation, distinct errors not merged, shell analysis |
| `test_engine.py` | replacement and recovery of large output, mode off and disable switch, redaction of stored output, advise-once behaviour for reads and searches, invalidation by edits and TTL, subagent calls ignored, session lifecycle, fail-open entry point, adaptive rules |
| `test_modules.py` | guardian, memory, code index, context manager, analytics, configuration precedence, classifier, CLI, status line, planner, MCP audit without secrets |
| `test_install.py` | status line chaining and restore, dry run, rollback, manifest consistency, checksum round trip, no network client or dynamic code in the runtime, optional Tree-sitter adapter |
| `test_dashboard.py` | access control, self-contained page, overview and actions |

The Tree-sitter test is skipped when no grammar bundle is installed.

## Packaging

`python3 scripts/package.py checksums|verify|build`. See [publishing-github.md](publishing-github.md) and [updates.md](updates.md).
