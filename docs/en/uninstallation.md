# Uninstallation

## Temporary alternatives

If you only want TokenMaster out of the way, you do not need to uninstall:

| Scope | How |
|---|---|
| One session or shell | environment variable `TOKENMASTER_DISABLE=1` |
| One project | `tm off` |
| All projects | `tm off --global` |

With mode `off` the hooks stay installed and do nothing.

## Uninstaller

From the repository root:

```
./uninstall.sh                # Linux, macOS, WSL2, Git Bash
.\uninstall.ps1               # Windows 10/11, PowerShell 5.1+
```

| Option | Effect |
|---|---|
| `--scope user\|project\|local` | scope the plugin was installed with (default `user`) |
| `--dry-run` | print every action and perform none |
| `--purge-data --yes` | also delete the TokenMaster data directory |
| `--rollback` | restore the most recent backup instead (see [updates.md](updates.md)) |

Steps performed:

1. `claude plugin uninstall tokenmaster-ai@tokenmaster --scope <scope> --yes` (with `--keep-data` unless `--purge-data` is given), if the plugin is installed.
2. `claude plugin marketplace remove tokenmaster`, if the marketplace is registered.
3. Status line: if `statusLine` in `settings.json` is TokenMaster's, `settings.json` is backed up first; the previous status line is restored from `~/.tokenmaster/statusline-previous.json`, or the `statusLine` key is removed when there was none. A status line that is not TokenMaster's is left untouched.
4. Data: kept by default. The location is printed.

Hooks and the skill disappear with the plugin, because they were registered by the Claude Code plugin system and never written to `settings.json`.

## Removing the data

```
./uninstall.sh --purge-data --yes
```

Deletes everything in `~/.tokenmaster/` (or `TOKENMASTER_HOME`): global configuration, every project database (memory, index, statistics, checkpoints, plans), raw outputs, logs, earlier backups and installer reports. Only the backup taken during this very run is kept. Without `--yes` the uninstaller stops, explains what would be deleted and exits with code 2.

Preview first:

```
./uninstall.sh --purge-data --dry-run
```

To keep something, export it before purging:

```
tm memory export memory-backup.json
tm report -o report.md
```

## Removing the data of one project only

Run inside that project, while the plugin is still installed:

```
tm reset all --yes
tm memory wipe --yes
```

## Manual uninstallation

If the repository is no longer available:

```
claude plugin uninstall tokenmaster-ai@tokenmaster
claude plugin marketplace remove tokenmaster
```

Then:

- if you used the TokenMaster status line, remove or replace the `statusLine` key in `settings.json` (in `~/.claude`, or `CLAUDE_CONFIG_DIR`). The previous one, if any, is saved in `~/.tokenmaster/statusline-previous.json`;
- delete `~/.tokenmaster/` to remove the data.

## What is not touched

- Your own hooks, skills, other plugins and MCP configuration.
- Claude Code transcripts (TokenMaster only reads them).
- Repositories: TokenMaster stores nothing inside them. A team file `.tokenmaster.json`, if you created one, is yours to delete.

## Verifying

```
claude plugin list
```

`tokenmaster-ai` should no longer be listed. In a new session the footer lines `[tokenmaster: ...]` no longer appear and `/tokenmaster-ai:tokenmaster` is no longer available.

An uninstall report is written to `~/.tokenmaster/install-report-<timestamp>.md` unless the run was a dry run.
