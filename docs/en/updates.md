# Updates

Updates are never applied automatically and TokenMaster never contacts a server on its own.

## Checking the installed version

```
tm update
```

Prints the version, the database schema version, the update instructions and the path of `CHANGELOG.md` in the plugin root.

```
tm update --verify
```

Compares every installed file with `marketplace/checksums.json` (SHA-256, text files with LF line endings). Output is `integrity: OK` or a list of `modified`, `missing` and `not in manifest` entries; the exit code is 1 on a mismatch. If the copy has no `marketplace/checksums.json`, the check reports that the file is missing.

```
tm update --check
```

Only when the plugin directory is a git checkout and git is installed: runs `git ls-remote --tags --refs origin` and prints the latest published tag. This is the only command in TokenMaster that uses the network, and only when you run it. For a copy installed from a marketplace cache it prints that updates come through the marketplace.

## Updating

Through Claude Code:

```
claude plugin marketplace update tokenmaster
claude plugin update tokenmaster-ai@tokenmaster
```

Or through the installer, from the (updated) repository:

```
git pull                    # when the marketplace is a local clone
./install.sh --update       # Windows: .\install.ps1 --update
```

`--update` refreshes the marketplace and runs `claude plugin update tokenmaster-ai@tokenmaster --scope <scope>`, then runs the diagnostics. Add `--scope` if the plugin was not installed at user scope, and `--dry-run` to see the commands first.

Start a new Claude Code session afterwards and run `/tokenmaster-ai:tokenmaster doctor`.

## What is preserved

| Item | On update |
|---|---|
| Configuration (`~/.tokenmaster/config.json`, project `config.json`) | kept |
| Project databases (memory, index, statistics, checkpoints, plans) | kept; migrated automatically when first opened |
| Raw outputs, logs, backups | kept |
| Status line setting | kept; if the plugin path changed, re-run the installer with `--statusline` to point it to the new path |

The database schema is versioned (`PRAGMA user_version`, version 1 in release 1.0.0). Migrations are forward-only: a newer plugin upgrades the database; an older plugin does not downgrade it.

## Repair and reinstall

```
./install.sh --reinstall      # same as --repair
```

Uninstalls the plugin keeping its data, then installs it again from the registered marketplace. Use it when `tm doctor` reports failed manifests or modules, or after `tm update --verify` reports modified files.

## Rollback

```
./install.sh --rollback       # or ./uninstall.sh --rollback
```

Restores the files recorded in the most recent backup under `~/.tokenmaster/backups/<timestamp>/` and uninstalls the plugin, keeping the data. The installer creates a backup only when it edits a user file, which in version 1.0.0 means `settings.json` during `--statusline`. If no backup exists, the command reports it and exits with 1.

To return to an older plugin version, check out the corresponding tag in the marketplace clone and reinstall:

```
git checkout v1.0.0
./install.sh --reinstall
```

## Before a major update

1. `tm doctor` on the current version.
2. Export memory for the projects you care about: `tm memory export memory-backup.json`.
3. Copy `~/.tokenmaster/` if you want a full backup.
4. Update, start a new session, run `tm doctor` and `tm status`.

## After an update

- Style rules of a new version apply from the next session or compaction.
- `tm index build` refreshes the code index if the indexer changed.
- `tm adaptive reset` clears learned decisions if filters changed and you want a fresh measurement.
