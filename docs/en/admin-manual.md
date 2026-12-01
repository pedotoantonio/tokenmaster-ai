# Administrator manual

Operating procedures for whoever installs and maintains TokenMaster AI on one or more machines.

## Rollout

1. Run the installer in dry-run mode and read the report: `./install.sh --dry-run`.
2. Install with the scope you want: `./install.sh --scope user` (see [installation.md](installation.md)).
3. Start a new session and run `/tokenmaster-ai:tokenmaster doctor`.
4. Leave the mode on `auto` for the first days and review `tm stats` and `tm adaptive`.

Team defaults can be shipped in the repository as `.tokenmaster.json`. It is read as untrusted data and may only set these top-level keys: `mode`, `index`, `terminal`, `reader`, `dedupe`, `memory`, `checkpoint`. It cannot change the dashboard, the status line, logging or module toggles. A user's own project or global setting for the same key overrides or underlies it as described in [configuration.md](configuration.md).

## Coexistence with other optimizers

`tm doctor` and the installer detect three tools and warn when two optimizers would act on the same content:

| Tool detected | Overlaps with | Advice printed |
|---|---|---|
| Caveman (skill or plugin) | `response-compression` | `tm modules disable response-compression --global` while Caveman mode is active |
| RTK (binary or hook) | `terminal-optimizer` | keep RTK's hook or `tm modules disable terminal-optimizer --global` |
| Context Mode (plugin) | `context-manager`, `intelligent-file-reader` | disable one plugin or `tm modules disable intelligent-file-reader --global` |

Detection is read-only. TokenMaster does not bundle, wrap or modify these tools.

## Data and retention

Everything is under `~/.tokenmaster/` (override with `TOKENMASTER_HOME`). There is one SQLite database per project. Nothing is written inside the repository and there is no telemetry.

| Data | Location | Retention |
|---|---|---|
| Global configuration | `config.json` | until changed |
| Project database | `projects/<id>/tm.db` | until reset |
| Raw command outputs | `projects/<id>/raw/<n>.txt` | `terminal.raw_retention_days` (7); pruned every 20th stored output |
| Checkpoints | in `tm.db` | newest `checkpoint.keep` (30) |
| Memory | in `tm.db` | until deleted, or per-entry expiry |
| Log | `logs/tokenmaster.log` | rotated at 1 MB, one previous file (`tokenmaster.log.1`) |
| Installer backups and reports | `backups/<timestamp>/`, `install-report-*.md` | until deleted |
| Status line cache | `statusline/<session>.json`, `last.json` | overwritten |

`<id>` is the first 16 hexadecimal characters of the SHA-256 of the project path; `projects/<id>/meta.json` holds the path and name.

Backup: copy `~/.tokenmaster/` while no session is running. Memory alone can be exported with `tm memory export memory.json` and restored with `tm memory import memory.json` (secrets are refused on import).

## Routine procedures

Health check:

```
tm doctor            # exit code 1 when a check fails
tm doctor --json
```

Review what the adaptive engine decided (AUTO mode only):

```
tm adaptive          # per module/family: samples, saving %, recoveries, state, level delta
tm adaptive reset
```

Audit MCP servers (read-only, never edits configuration, never prints `env` or header values):

```
tm mcp --days=30
```

Disable or enable a module:

```
tm modules                       # list with on/off
tm modules disable duplicate-prevention
tm modules enable duplicate-prevention --global
```

The security guardian cannot be disabled.

Reset data of the current project (all need `--yes`):

| Command | Deletes |
|---|---|
| `tm reset stats --yes` | events and the usage cache |
| `tm reset adaptive --yes` | learned adaptive decisions |
| `tm reset cache --yes` | duplicate/read tracking and raw outputs |
| `tm reset index --yes` | code and document index |
| `tm reset config --yes` | project settings (`--global` for global settings) |
| `tm reset all --yes` | all of the above; memory is kept |
| `tm memory wipe --yes` | project memory |

Resets use SQLite `secure_delete` and `VACUUM`.

Raise the log level while investigating, then restore it:

```
tm config set logging.level debug --global
tm config set logging.level warn --global
```

## Dashboard

The dashboard is off unless started:

```
tm dashboard --once [--port N]
```

It prints a URL containing a random token valid for that run only, binds to `127.0.0.1` (default port 8765) and makes no model calls. It shows usage, savings, modules, adaptive table, memory, logs, the saved benchmark, doctor and update information, and can change mode, toggle a module, delete a memory entry and rebuild the index. Stop it with Ctrl+C. Details in [security.md](security.md).

## Performance expectations

Every hook is a separate Python process. In the saved benchmark run on the Windows 11 development machine the median was 189–278 ms per hook call, against 70.6 ms for a bare interpreter start; timings vary from run to run (see [benchmarks.md](benchmarks.md)). The engine stops dispatching modules when `hooks.time_budget_ms` (1500) is exceeded, except at SessionStart. Hook timeouts in `hooks/hooks.json` are 15 s for SessionStart and 10 s for the others.

## Emergency stop

- One project: `tm off`.
- A shell or CI job: `TOKENMASTER_DISABLE=1` (the hook exits immediately).
- Everything: uninstall, see [uninstallation.md](uninstallation.md).

Hooks always exit 0. On any internal error TokenMaster produces no output and Claude Code behaves as if the plugin were not installed.
