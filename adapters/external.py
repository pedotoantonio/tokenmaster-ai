"""Detection of other token-optimization tools (read-only).

TokenMaster does not bundle, wrap or modify Caveman, RTK or Context Mode: it
re-implements the ideas it uses (see THIRD_PARTY_LICENSES.md). These adapters
only DETECT such tools so that the installer and `tm doctor` can warn about two
optimizers acting on the same content, and say which TokenMaster module to
switch off if the user prefers the external tool.
"""
from __future__ import annotations

import json
import os
import shutil


def _claude_dir() -> str:
    return (os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")).split(",")[0]


def _installed_plugins() -> str:
    try:
        with open(os.path.join(_claude_dir(), "plugins", "installed_plugins.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        return " ".join((data.get("plugins") or data).keys()).lower()
    except (OSError, ValueError, AttributeError):
        return ""


def _settings_text() -> str:
    try:
        with open(os.path.join(_claude_dir(), "settings.json"), encoding="utf-8") as fh:
            return fh.read().lower()
    except OSError:
        return ""


def detect() -> list:
    """[{tool, found_as, overlaps_with, advice}] for every tool found."""
    plugins, settings = _installed_plugins(), _settings_text()
    found = []
    cdir = _claude_dir()
    if os.path.isdir(os.path.join(cdir, "skills", "caveman")) or "caveman" in plugins:
        found.append({"tool": "Caveman", "found_as": "skill/plugin", "overlaps_with": "response-compression",
                      "advice": "use one answer style at a time: `tm modules disable response-compression --global` "
                                "while Caveman mode is active, or do not activate Caveman"})
    if shutil.which("rtk") or "rtk hook" in settings or "rtk-rewrite" in settings:
        found.append({"tool": "RTK", "found_as": "binary/hook", "overlaps_with": "terminal-optimizer",
                      "advice": "both would compress Bash output: keep RTK's hook OR run "
                                "`tm modules disable terminal-optimizer --global`"})
    if "context-mode" in plugins or "context-mode" in settings:
        found.append({"tool": "Context Mode", "found_as": "plugin", "overlaps_with": "context-manager, intelligent-file-reader",
                      "advice": "both intercept Read/Bash: disable one of the two plugins, or run "
                                "`tm modules disable intelligent-file-reader --global`"})
    return found
