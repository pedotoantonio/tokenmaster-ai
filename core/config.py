"""Configuration: defaults < global (~/.tokenmaster/config.json) < project.

Project configuration is stored in the TokenMaster data directory, never inside
the repository, so enabling the plugin does not dirty the working tree. A
repository may still ship a `.tokenmaster.json` with team defaults; it is read
as untrusted data and may only change whitelisted, non-sensitive keys.
"""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path

from . import paths

MODES = ["off", "auto", "eco", "lite", "balanced", "aggressive", "maximum", "development",
         "debug", "documentation", "security", "research", "architect"]

# Keys a repository-provided .tokenmaster.json is allowed to set.
_REPO_SAFE_KEYS = {"mode", "index", "terminal", "reader", "dedupe", "memory", "checkpoint"}


def _load_json(p: Path) -> dict:
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _merge(base: dict, over: dict) -> dict:
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _merge(base[k], v)
        else:
            base[k] = v
    return base


_DEFAULTS = None
_MODES = None


def defaults() -> dict:
    global _DEFAULTS
    if _DEFAULTS is None:
        _DEFAULTS = _load_json(paths.PLUGIN_ROOT / "config" / "defaults.json")
    return copy.deepcopy(_DEFAULTS)


def mode_profiles() -> dict:
    global _MODES
    if _MODES is None:
        _MODES = {k: v for k, v in _load_json(paths.PLUGIN_ROOT / "config" / "modes.json").items()
                  if not k.startswith("_")}
    return _MODES


def global_path() -> Path:
    return paths.home() / "config.json"


def project_path(root: Path) -> Path:
    return paths.project_dir(root) / "config.json"


def load(root: Path | None = None) -> dict:
    cfg = defaults()
    _merge(cfg, _load_json(global_path()))
    if root is not None:
        repo = _load_json(Path(root) / ".tokenmaster.json")
        _merge(cfg, {k: v for k, v in repo.items() if k in _REPO_SAFE_KEYS})
        _merge(cfg, _load_json(project_path(root)))
    env_mode = os.environ.get("TOKENMASTER_MODE", "").lower()
    if env_mode in MODES:
        cfg["mode"] = env_mode
    if cfg.get("mode") not in MODES:
        cfg["mode"] = "auto"
    # A repository file must never be able to expose the dashboard or enable telemetry.
    return cfg


def _write(p: Path, data: dict) -> None:
    import tempfile                      # lazy: keeps hook start-up fast
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(p.parent), suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, sort_keys=True)
    os.replace(tmp, p)


def _coerce(value: str):
    low = value.lower()
    if low in ("true", "false"):
        return low == "true"
    try:
        return int(value)
    except ValueError:
        pass
    try:
        return float(value)
    except ValueError:
        pass
    if value[:1] in "[{":
        try:
            return json.loads(value)
        except ValueError:
            pass
    return value


def set_value(key: str, value, root: Path | None = None) -> None:
    """Set dotted `key` in the project config (if root given) or the global one."""
    if not key or any(not part.replace("-", "").replace("_", "").isalnum() for part in key.split(".")):
        raise ValueError("invalid config key: %r" % key)
    p = project_path(root) if root is not None else global_path()
    data = _load_json(p)
    node = data
    parts = key.split(".")
    ref = defaults()
    for part in parts[:-1]:
        ref = ref.get(part) if isinstance(ref, dict) else None
        node = node.setdefault(part, {})
        if not isinstance(node, dict):
            raise ValueError("config key %r is not a section" % part)
    if not isinstance(ref, dict) or parts[-1] not in ref:
        raise ValueError("unknown config key: %s" % key)
    if isinstance(value, str):
        value = _coerce(value)
    if key == "mode" and value not in MODES:
        raise ValueError("unknown mode: %s (valid: %s)" % (value, ", ".join(MODES)))
    node[parts[-1]] = value
    _write(p, data)


def get_value(cfg: dict, key: str, default=None):
    node = cfg
    for part in key.split("."):
        if not isinstance(node, dict) or part not in node:
            return default
        node = node[part]
    return node


def reset(root: Path | None = None) -> None:
    p = project_path(root) if root is not None else global_path()
    if p.exists():
        p.unlink()


def profile(cfg: dict, task: str | None = None) -> dict:
    """Effective optimization profile. In AUTO, `task` (a classified task kind)
    selects the matching specialised profile; otherwise the conservative AUTO
    profile is used."""
    modes = mode_profiles()
    mode = cfg.get("mode", "auto")
    name = mode
    # ordinary development work keeps the conservative AUTO profile; only the
    # specialised kinds of task (debug, security, documentation, research,
    # architect) switch to their own profile
    if mode == "auto" and task and task in modes and task not in ("off", "auto", "development"):
        name = task
    prof = dict(modes.get(name) or modes["auto"])
    prof["name"] = name
    prof["mode"] = mode
    return prof


def module_enabled(cfg: dict, module_id: str) -> bool:
    if cfg.get("mode") == "off":
        return False
    return bool(get_value(cfg, "modules.%s.enabled" % module_id, True))
