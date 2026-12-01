"""Module registry.

Every module lives in modules/<id>/ with a `module.json` manifest and a
`module.py` implementation. Modules are imported lazily and only for the hook
events they declare, so a hook invocation pays for what it uses.
"""
from __future__ import annotations

import importlib.util
import json
import sys

from . import config, paths

MODULES_DIR = paths.PLUGIN_ROOT / "modules"
_manifests = None
_loaded = {}


def manifests() -> dict:
    global _manifests
    if _manifests is None:
        found = {}
        for d in sorted(MODULES_DIR.iterdir()) if MODULES_DIR.is_dir() else []:
            mf = d / "module.json"
            if not mf.is_file():
                continue
            try:
                data = json.loads(mf.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            data.setdefault("id", d.name)
            data.setdefault("priority", 50)
            data.setdefault("events", [])
            found[data["id"]] = data
        _manifests = found
    return _manifests


def load(module_id: str):
    """Import modules/<id>/module.py (cached). Raises on unknown id."""
    if module_id in _loaded:
        return _loaded[module_id]
    if module_id not in manifests():
        raise KeyError("unknown module: %s" % module_id)
    path = MODULES_DIR / module_id / "module.py"
    name = "tokenmaster_mod_" + module_id.replace("-", "_")
    spec = importlib.util.spec_from_file_location(name, str(path))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    _loaded[module_id] = mod
    return mod


def for_event(event: str, cfg: dict, tool: str = "") -> list:
    """Enabled module ids subscribed to `event` (and, for tool events, to this
    tool), lowest priority number first. Modules that cannot act on the call
    are not even imported."""
    out = []
    for mid, mf in manifests().items():
        if event not in mf.get("events", []):
            continue
        wanted = (mf.get("tools") or {}).get(event)
        if wanted and tool and tool not in wanted:
            continue
        if mid != "security-guardian" and not config.module_enabled(cfg, mid):
            continue
        out.append((mf.get("priority", 50), mid))
    return [mid for _, mid in sorted(out)]


def status(cfg: dict) -> list:
    rows = []
    for mid, mf in sorted(manifests().items(), key=lambda kv: kv[1].get("number", 99)):
        rows.append({
            "id": mid, "number": mf.get("number"), "name": mf.get("name", mid),
            "enabled": mid == "security-guardian" or config.module_enabled(cfg, mid),
            "events": mf.get("events", []), "description": mf.get("description", ""),
        })
    return rows
