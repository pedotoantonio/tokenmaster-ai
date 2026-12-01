"""Minimal local logger. Messages pass through the guardian's secret redaction
and never leave the machine."""
from __future__ import annotations

import os
import time

from . import paths

_LEVELS = {"debug": 10, "info": 20, "warn": 30, "error": 40, "off": 100}
_level = 30
_MAX_BYTES = 1_000_000


def configure(cfg: dict) -> None:
    global _level
    _level = _LEVELS.get(str(cfg.get("logging", {}).get("level", "warn")).lower(), 30)


def write(level: str, msg: str) -> None:
    if _LEVELS.get(level, 30) < _level:
        return
    try:
        try:
            from . import registry
            msg = registry.load("security-guardian").redact(str(msg))
        except Exception:
            pass
        p = paths.log_file()
        if p.exists() and p.stat().st_size > _MAX_BYTES:
            old = p.with_suffix(".log.1")
            if old.exists():
                old.unlink()
            os.replace(p, old)
        line = "%s %-5s %s\n" % (time.strftime("%Y-%m-%dT%H:%M:%S"), level.upper(), str(msg).replace("\n", " | ")[:2000])
        with open(p, "a", encoding="utf-8") as fh:
            fh.write(line)
    except OSError:
        pass


def prune(cfg: dict) -> None:
    days = int(cfg.get("logging", {}).get("retention_days", 30) or 0)
    if days <= 0:
        return
    cutoff = time.time() - days * 86400
    try:
        for f in paths.log_file().parent.iterdir():
            if f.is_file() and f.stat().st_mtime < cutoff:
                f.unlink()
    except OSError:
        pass
