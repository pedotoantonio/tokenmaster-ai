#!/bin/sh
# TokenMaster AI uninstaller. Options: --scope user|project|local  --purge-data --yes  --dry-run  --rollback
set -eu
ROOT="$(cd "$(dirname "$0")" && pwd)"
PY=""
for c in python3 python; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' 2>/dev/null; then PY="$c"; break; fi
done
if [ -z "$PY" ]; then echo "TokenMaster AI needs Python 3.9 or newer on PATH." >&2; exit 1; fi
case " $* " in *" --rollback "*) exec "$PY" "$ROOT/scripts/installer.py" "$@";; esac
exec "$PY" "$ROOT/scripts/installer.py" --uninstall "$@"
