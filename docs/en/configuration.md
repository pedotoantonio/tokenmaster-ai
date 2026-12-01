# Configuration

## Where settings live

Settings are merged in this order, later entries winning:

1. `config/defaults.json` in the plugin.
2. Global: `~/.tokenmaster/config.json`.
3. Repository file `.tokenmaster.json` in the project root (optional, team defaults). Only these top-level keys are accepted: `mode`, `index`, `terminal`, `reader`, `dedupe`, `memory`, `checkpoint`.
4. Project: `~/.tokenmaster/projects/<id>/config.json`.
5. Environment variable `TOKENMASTER_MODE`, for the mode only.

An unknown mode falls back to `auto`. Project settings are stored in the data directory, never in the repository.

## Commands

```
tm config                      # effective settings (without the modules section)
tm config get terminal.min_chars
tm config set terminal.min_chars 2000            # this project
tm config set logging.level debug --global       # every project
tm config path                                   # the three file locations
tm reset config --yes [--global]                 # delete the project (or global) file
```

`set` accepts only keys that exist in `defaults.json`; values are converted (`true`/`false`, integers, decimals, JSON arrays and objects). Unknown keys and unknown modes are rejected.

Three keys cannot be changed with `tm config set`, because they could run a command or expose data: `statusline.chain`, `dashboard.host` and `telemetry`. They are changed only by the installer or by editing the global file `~/.tokenmaster/config.json` yourself.

## Modes

```
tm <mode> [--global]
```

| Mode | `response` | `terminal` | `reader` | `dedupe` | `max_lines` | `large_file_lines` | `resume_tokens` |
|---|---|---|---|---|---|---|---|
| off | off | 0 | off | off | 0 | 0 | 0 |
| lite | lite | 1 | off | off | 400 | 0 | 250 |
| balanced | standard | 2 | guide | on | 200 | 1500 | 300 |
| eco | terse | 2 | guide | on | 150 | 1000 | 250 |
| aggressive | terse | 3 | guide | on | 100 | 800 | 200 |
| maximum | ultra | 3 | guide | on | 60 | 500 | 150 |
| development | standard | 2 | guide | on | 200 | 1500 | 300 |
| debug | lite | 1 | advise | off | 600 | 3000 | 400 |
| documentation | off | 2 | guide | on | 200 | 1500 | 300 |
| security | lite | 1 | off | off | 800 | 0 | 400 |
| research | lite | 2 | advise | on | 250 | 2000 | 400 |
| architect | lite | 2 | advise | on | 250 | 2000 | 400 |
| auto | lite | 2 | guide | on | 250 | 2000 | 300 |

Meaning of the columns:

- `response`: answer-style level (`off`, `lite`, `standard`, `terse`, `ultra`).
- `terminal`: 0 off, 1 cleaning and identical-line collapse, 2 family filters, 3 family filters plus template grouping of long outputs.
- `reader`: `off`; `advise` (unchanged re-read advice only); `guide` (also outline-first for very large files).
- `dedupe`: duplicate advice for Grep, Glob and read-only Bash.
- `max_lines`: line cap of an optimized command output (content commands: four times this value).
- `large_file_lines`: full reads of files with at least this many lines get an outline first (0 = never).
- `resume_tokens`: budget of the resume block after compaction.

In `auto`, the row named after the classified task is applied; see [architecture.md](architecture.md). The profiles themselves are in `config/modes.json` and are not editable with `tm config`.

## Keys

| Key | Default | Meaning |
|---|---|---|
| `mode` | `auto` | active mode |
| `modules.<id>.enabled` | `true` | module toggle (`tm modules enable\|disable <id>`); ignored for `security-guardian` |
| `terminal.min_chars` | 1200 | shorter outputs are never touched |
| `terminal.raw_retention_days` | 7 | lifetime of stored raw outputs |
| `terminal.raw_max_bytes` | 5000000 | cap of one stored raw output |
| `reader.min_lines_for_dedupe` | 40 | smaller files are never subject to re-read advice |
| `dedupe.ttl_seconds` | 120 | a search or command is a duplicate only within this window |
| `memory.inject_budget_tokens` | 150 | budget of the memory digest at session start |
| `memory.default_ttl_days` | 0 | default expiry of new entries (0 = never) |
| `checkpoint.auto` | `true` | automatic checkpoints (PreCompact, Stop, SessionEnd) |
| `checkpoint.min_interval_seconds` | 300 | minimum gap between automatic Stop checkpoints |
| `checkpoint.keep` | 30 | checkpoints kept per project |
| `index.auto_refresh` | `true` | background index refresh at session start |
| `index.max_file_bytes` | 600000 | larger files are not indexed |
| `index.max_files` | 20000 | maximum indexed files |
| `index.extra_exclude` | `[]` | additional glob patterns to exclude |
| `adaptive.min_samples` | 8 | observations before rules R1/R2 apply |
| `adaptive.min_saving_pct` | 5.0 | R1 threshold |
| `adaptive.max_recovery_rate` | 0.3 | R2 threshold |
| `adaptive.reprobe_after` | 50 | R3: skipped calls before a retry |
| `hooks.time_budget_ms` | 1500 | dispatch budget per hook call |
| `logging.level` | `warn` | `debug`, `info`, `warn`, `error`, `off` |
| `dashboard.host` | `127.0.0.1` | bind address; read from the global configuration only |
| `dashboard.port` | 8765 | default port (`tm dashboard --once --port N` overrides) |
| `statusline.segments` | `["mode","model","ctx","saved","idx","mem","sec","limits"]` | segments and their order |
| `statusline.chain` | `""` | command of a previous status line, set by the installer |

`dashboard.enabled` (false) gates `tm dashboard`: when false the dashboard starts only with `tm dashboard --once`. `logging.retention_days` (30) is applied at session start-up. `telemetry` is a declaration only: it is displayed by `tm guardian` and there is no telemetry code. `statusline.chain`, `dashboard.host` and `telemetry` cannot be changed with `tm config set`.

## Environment variables

| Variable | Effect |
|---|---|
| `TOKENMASTER_HOME` | data directory instead of `~/.tokenmaster` |
| `TOKENMASTER_DISABLE=1` | every hook exits immediately |
| `TOKENMASTER_MODE=<mode>` | overrides the configured mode |
| `TOKENMASTER_NO_BACKGROUND=1` | no background index build at session start |
| `CLAUDE_PROJECT_DIR` | project directory used to locate the project root |
| `CLAUDE_CONFIG_DIR` | Claude Code configuration directory instead of `~/.claude` |

## Examples

Team default in the repository (`.tokenmaster.json`):

```json
{"mode": "balanced", "index": {"extra_exclude": ["fixtures/*", "*.generated.ts"]}}
```

Less aggressive duplicate advice for one project:

```
tm config set dedupe.ttl_seconds 60
tm config set reader.min_lines_for_dedupe 200
```

Shorter status line:

```
tm config set statusline.segments '["mode","ctx","saved"]' --global
```
