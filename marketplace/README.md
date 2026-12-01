# Marketplace and integrity

The marketplace manifest Claude Code reads is `.claude-plugin/marketplace.json` at the repository root (marketplace
name `tokenmaster`, plugin `tokenmaster-ai`, source `./`). This folder holds what belongs to distribution:

- `checksums.json` - SHA-256 of every shipped file, written by `python3 scripts/package.py checksums` (or `build`).
  Verify a copy with `tm update --verify` or `python3 scripts/package.py verify`.

Local marketplace:

    claude plugin marketplace add /path/to/tokenmaster-ai
    claude plugin install tokenmaster-ai@tokenmaster

From GitHub, once the repository is published:

    claude plugin marketplace add <owner>/<repo>
    claude plugin install tokenmaster-ai@tokenmaster
