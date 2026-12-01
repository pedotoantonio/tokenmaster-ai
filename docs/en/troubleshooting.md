# Troubleshooting

Start with:

```
tm doctor
```

It reports each check as OK, FAIL, WARN or INFO, runs a real hook round trip in an isolated data directory and prints its latency. Outside Claude Code use `python3 <repository>/scripts/tm.py doctor`.

## Symptoms and fixes

| Symptom | Cause and fix |
|---|---|
| Output looks truncated and something is missing | Use `tm raw <id>` (the id is in the footer), or `tm raw <id> --grep <regex>` / `--lines A-B` |
| `raw output N not found (expired or never stored)` | Raw outputs expire after `terminal.raw_retention_days` (7); re-run the command |
| A Read, Grep, Glob or Bash call was refused by TokenMaster | Repeat the identical call: it always goes through the second time |
| Refusals are unwanted for this work | `tm debug` or `tm security` (no duplicate advice), or `tm modules disable duplicate-prevention` / `intelligent-file-reader` |
| Answer style did not change after switching mode | Style rules are injected at session start and after compaction; start a new session or compact |
| Nothing is optimized | Check `tm status`: mode may be `off`, `TOKENMASTER_DISABLE=1` may be set, or the output is below `terminal.min_chars` (1200) |
| Mode differs from the one just set | `TOKENMASTER_MODE` overrides the configuration; a project setting overrides a global one. `tm <mode>` prints the effective mode |
| Hooks do not run on Windows | Hook commands need a POSIX shell: install Git for Windows. `tm doctor` shows `bash available for hooks` |
| `tm` is not found in your own terminal | `tm` is on the `PATH` of the Bash tool only. Use `python3 <repository>/scripts/tm.py ...` (on Windows: `python <repository>\scripts\tm.py ...`) |
| Index is empty or stale | `tm index build`, or `tm index build --full` to rebuild from scratch |
| `tm index search` finds nothing in a file you expect | The file may be excluded: larger than `index.max_file_bytes`, ignored by git, a lock or generated file, or a sensitive path |
| Symbols missing or ranges wrong for non-Python code | Non-Python languages use regular expressions; ranges are approximate |
| `tm stats` shows "not available" for real usage | No transcript of this project was found for the period under `~/.claude/projects` (or `CLAUDE_CONFIG_DIR`) |
| `context: n/a` in `tm status` | The real context percentage comes from the TokenMaster status line; install it with the installer option `--statusline` |
| Previous status line disappeared | It is chained after TokenMaster's; check `tm config get statusline.chain`. Uninstalling restores it |
| `tm update --verify` reports `checksums.json is missing or unreadable` | The copy has no `marketplace/checksums.json`; generate it with `python3 scripts/package.py checksums` in a trusted checkout |
| `doctor` warns about overlapping optimizers | Another tool acts on the same content; follow the advice printed (see [admin-manual.md](admin-manual.md)) |
| `doctor` warns `hook latency < 1000 ms` | Starting Python is slow on this machine; hooks still work, each call just takes longer |
| `module X is disabled` | `tm modules enable X` |
| Dashboard: `cannot listen on ...` | The port is busy: `tm dashboard --once --port N` |
| Dashboard shows a 403 page | Open the full URL printed in the terminal; it contains the access token |
| Memory entry refused | It matched a secret pattern, or the content exceeds 4000 characters: store a summary and a file reference |

## Disabling quickly

| Scope | Command |
|---|---|
| One session or shell | `TOKENMASTER_DISABLE=1` |
| This project | `tm off` |
| All projects | `tm off --global` (projects with their own mode keep it) |

## Logs

```
tm config set logging.level debug --global
```

The log file is `~/.tokenmaster/logs/tokenmaster.log`. Errors inside a hook are written there and never shown to Claude Code. Set the level back to `warn` afterwards.

## Starting clean

```
tm reset all --yes        # statistics, adaptive data, caches, index, project settings
tm memory wipe --yes      # project memory (kept by reset all)
```

The data location is `~/.tokenmaster/` (override with `TOKENMASTER_HOME`).

## Reporting a problem

Include the output of `tm doctor`, `tm status`, the relevant lines of the log file, and for filter problems the command, the footer line and whether `tm raw <id>` showed the missing text.
