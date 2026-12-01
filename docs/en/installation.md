# Installation

## Prerequisites

| Requirement | Notes |
|---|---|
| Claude Code 2.1.0 or newer | The installer checks the version (plugin hooks with `updatedToolOutput`) |
| Python 3.9 or newer on `PATH` | Standard library only; SQLite must include FTS5 |
| POSIX shell for hooks | On Windows install Git for Windows (`bash`). Without it the hooks do not run |
| git (optional) | Exact `.gitignore` handling for the code index, and `tm update --check` |

No third-party Python package is required. No MCP server is installed.

## Installer

From the repository root:

```
./install.sh                 # Linux, macOS, WSL2, Git Bash
.\install.ps1                # Windows 10/11, PowerShell 5.1+
```

Both wrappers find a Python 3.9+ interpreter and run `scripts/installer.py` with the same arguments.

| Option | Effect |
|---|---|
| `--scope user\|project\|local` | Scope passed to `claude plugin install` (default `user`) |
| `--statusline` | Also configure the TokenMaster status line (see below) |
| `--dry-run` | Print every action and perform none |
| `--yes` | Confirm destructive steps (needed with `--purge-data`) |
| `--update` | Refresh the marketplace and run `claude plugin update` |
| `--reinstall`, `--repair` | Uninstall (keeping data) and install again; both options do the same |
| `--uninstall [--purge-data]` | See [uninstallation.md](uninstallation.md) |
| `--rollback` | Restore the most recent backup, see [updates.md](updates.md) |
| `-h`, `--help` | Print usage |

The installer is idempotent: a second run reports "plugin already installed - nothing to do".

### What the installer does

1. Reports operating system and Python version.
2. Checks that the `claude` CLI exists and is at least 2.1.0. If not, it stops.
3. Reads `settings.json` (in `~/.claude`, or `CLAUDE_CONFIG_DIR`) and reports existing hooks, plugins, status line, skills and the number of MCP servers. Nothing is changed.
4. Reports other optimizers that overlap (Caveman, RTK, Context Mode) with advice.
5. Checks Python, SQLite FTS5, git and, on Windows, `bash`.
6. Runs `claude plugin marketplace add <repository root>` and `claude plugin install tokenmaster-ai@tokenmaster --scope <scope> --yes`.
7. Lists the hook events registered by the plugin, the skill and the two subagents, and loads the 14 modules.
8. Optionally sets the status line.
9. Runs `tm doctor` and prints every line that is not OK.
10. Writes a report to `~/.tokenmaster/install-report-<timestamp>.md` (not in a dry run).

The installer never writes hooks into `settings.json`: hooks and skill are owned by the Claude Code plugin system. The only key it may edit is `statusLine`, and only with `--statusline`.

### Scopes

The scope is handed to Claude Code unchanged: `user` enables the plugin for all your projects, `project` for the current repository (shared settings), `local` for the current repository on your machine only.

## Manual installation (local marketplace)

```
claude plugin marketplace add <path-to-repository>
claude plugin install tokenmaster-ai@tokenmaster
```

The marketplace is named `tokenmaster`; its manifest is `.claude-plugin/marketplace.json`.

## Session-only trial

```
claude --plugin-dir <path-to-repository>
```

The plugin is active for that session only. Nothing is registered.

## Dry run

```
./install.sh --dry-run --statusline
```

Mutating `claude` commands are printed as "would run", `settings.json` is not written, and the data directory is not created (diagnostics use a temporary directory).

## Status line

`--statusline` sets `statusLine` in `settings.json` to a command that runs `scripts/statusline.py`. Example output:

```
TM AUTO | Sonnet 5.5 | CTX 28% | saved ~12.3k (41%) | idx 412 | mem 14 | SEC ON | 5h 23% 7d 9%
```

- `settings.json` is copied to `~/.tokenmaster/backups/<timestamp>/` before the edit.
- An existing status line is preserved by chaining: its command is stored in `statusline.chain` (global config) and in `~/.tokenmaster/statusline-previous.json`; it is executed with the same input and the first line of its output is appended after ` | `.
- The status line also caches the real context percentage, which AUTO mode uses to tighten output caps (see [architecture.md](architecture.md)).

## Verification

Start a new Claude Code session, then run:

```
/tokenmaster-ai:tokenmaster doctor
/tokenmaster-ai:tokenmaster status
```

`doctor` checks Python, FTS5, the data directory, the manifests, the 14 modules, database integrity, a real PostToolUse hook round trip in an isolated data directory, hook latency (warning above 1000 ms), the `claude` CLI, git, `bash` on Windows, overlapping optimizers and the status line. It exits with 1 only when a check fails; warnings do not fail it.

From your own terminal the CLI is `python3 <repository>/scripts/tm.py <command>`. Inside Claude Code, `tm` is on the Bash tool `PATH` while the plugin is enabled.
