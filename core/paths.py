"""Filesystem layout. All TokenMaster data lives under one local home directory.

    ~/.tokenmaster/
        config.json                 global configuration
        projects/<id>/tm.db         per-project database (memory, index, stats)
        projects/<id>/raw/          raw command outputs (recoverable, auto-expiring)
        projects/<id>/meta.json     project path + name
        logs/tokenmaster.log
        backups/                    installer backups
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parent.parent


def _secure_mkdir(p: Path) -> Path:
    p.mkdir(parents=True, exist_ok=True)
    if os.name != "nt":
        try:
            os.chmod(p, 0o700)
        except OSError:
            pass
    return p


def home() -> Path:
    env = os.environ.get("TOKENMASTER_HOME")
    return _secure_mkdir(Path(env) if env else Path.home() / ".tokenmaster")


def find_project_root(cwd: str | os.PathLike | None = None) -> Path:
    """Nearest ancestor containing a .git entry; otherwise the directory itself."""
    start = Path(cwd or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())
    try:
        start = start.resolve()
    except OSError:
        pass
    cur = start
    for _ in range(40):
        if (cur / ".git").exists():
            return cur
        if cur.parent == cur:
            break
        cur = cur.parent
    return start


def project_id(root: Path) -> str:
    key = os.path.normcase(str(root)).replace("\\", "/").rstrip("/")
    return hashlib.sha256(key.encode("utf-8", "replace")).hexdigest()[:16]


def project_dir(root: Path) -> Path:
    d = _secure_mkdir(home() / "projects" / project_id(root))
    meta = d / "meta.json"
    if not meta.exists():
        try:
            meta.write_text(json.dumps({"path": str(root), "name": root.name}), encoding="utf-8")
        except OSError:
            pass
    return d


def raw_dir(root: Path) -> Path:
    return _secure_mkdir(project_dir(root) / "raw")


def log_file() -> Path:
    return _secure_mkdir(home() / "logs") / "tokenmaster.log"


def all_projects() -> list[dict]:
    out = []
    base = home() / "projects"
    if not base.is_dir():
        return out
    for d in sorted(base.iterdir()):
        db = d / "tm.db"
        if not db.exists():
            continue
        info = {"id": d.name, "db": str(db), "path": "", "name": d.name}
        try:
            info.update(json.loads((d / "meta.json").read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass
        out.append(info)
    return out
