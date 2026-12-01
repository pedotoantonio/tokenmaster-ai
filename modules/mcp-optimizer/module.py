"""Module 08 - MCP Optimization Manager (read-only audit).

Reads the MCP configuration files Claude Code uses and the local transcripts
of this project, then reports:
  * configured servers and where each one is declared,
  * how often each server/tool was actually called,
  * servers never used in the analysed window (candidates to disable),
  * tools with the same name exposed by several servers (likely duplicates),
  * identical calls repeated within a session, and error rates.

It never edits any configuration and never prints `env`/header values (they
often hold credentials): only server names and the command's basename.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

ID = "mcp-optimizer"


def _claude_dir() -> Path:
    return Path((os.environ.get("CLAUDE_CONFIG_DIR") or str(Path.home() / ".claude")).split(",")[0])


def _load(p: Path) -> dict:
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _describe(spec) -> str:
    if not isinstance(spec, dict):
        return "?"
    if spec.get("command"):
        return "stdio:" + os.path.basename(str(spec["command"]))
    if spec.get("url"):
        from urllib.parse import urlparse
        return "%s:%s" % (spec.get("type", "http"), urlparse(str(spec["url"])).hostname or "?")
    return str(spec.get("type", "?"))


def configured(root: Path) -> dict:
    """{server: [{'scope':..., 'kind':...}]}"""
    out = {}

    def take(servers, scope):
        if isinstance(servers, dict):
            for name, spec in servers.items():
                out.setdefault(name, []).append({"scope": scope, "kind": _describe(spec)})
    user = _load(Path.home() / ".claude.json")
    take(user.get("mcpServers"), "user (~/.claude.json)")
    projects = user.get("projects") if isinstance(user.get("projects"), dict) else {}
    norm = os.path.normcase(str(root)).replace("\\", "/")
    for path, proj in projects.items():
        if os.path.normcase(str(path)).replace("\\", "/") == norm and isinstance(proj, dict):
            take(proj.get("mcpServers"), "local (~/.claude.json, this project)")
    take(_load(root / ".mcp.json").get("mcpServers"), "project (.mcp.json)")
    for name in ("settings.json", "settings.local.json"):
        take(_load(_claude_dir() / name).get("mcpServers"), "user (%s)" % name)
    plug = _claude_dir() / "plugins"
    if plug.is_dir():
        for f in list(plug.glob("cache/*/*/*/.mcp.json"))[:200]:
            data = _load(f)
            take(data.get("mcpServers", data), "plugin (%s)" % f.parent.parent.name)
    return out


def usage(root: Path, days: int = 30) -> dict:
    """Call statistics for mcp__* tools from this project's transcripts."""
    from core import registry
    ta = registry.load("token-analytics")
    cutoff = time.time() - days * 86400
    servers, tools, repeats, errors, sessions = {}, {}, 0, {}, 0
    for f in ta.transcripts(root):
        try:
            if os.path.getmtime(f) < cutoff:
                continue
        except OSError:
            continue
        sessions += 1
        seen, ids = set(), {}
        try:
            with open(f, encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    if "mcp__" not in line and "is_error" not in line:
                        continue
                    try:
                        d = json.loads(line)
                    except ValueError:
                        continue
                    content = (d.get("message") or {}).get("content") if isinstance(d.get("message"), dict) else None
                    if not isinstance(content, list):
                        continue
                    for c in content:
                        if not isinstance(c, dict):
                            continue
                        if c.get("type") == "tool_use" and str(c.get("name", "")).startswith("mcp__"):
                            parts = c["name"].split("__")
                            server, tool = parts[1], "__".join(parts[2:])
                            servers[server] = servers.get(server, 0) + 1
                            tools.setdefault(tool, {}).setdefault(server, 0)
                            tools[tool][server] += 1
                            ids[c.get("id")] = server
                            key = c["name"] + json.dumps(c.get("input"), sort_keys=True, default=str)
                            if key in seen:
                                repeats += 1
                            seen.add(key)
                        elif c.get("type") == "tool_result" and c.get("is_error") and c.get("tool_use_id") in ids:
                            s = ids[c["tool_use_id"]]
                            errors[s] = errors.get(s, 0) + 1
        except OSError:
            continue
    return {"sessions": sessions, "servers": servers, "tools": tools, "repeats": repeats, "errors": errors, "days": days}


def audit(root: Path, days: int = 30) -> dict:
    conf, use = configured(root), usage(root, days)
    # connector ids in tool names may differ from config names (e.g. UUIDs for claude.ai connectors)
    used_lower = {s.lower().replace("-", "_").replace(" ", "_") for s in use["servers"]}
    unused = sorted(n for n in conf if n.lower().replace("-", "_").replace(" ", "_") not in used_lower)
    dup = {t: s for t, s in use["tools"].items() if len(s) > 1}
    recs = []
    if use["sessions"] == 0:
        recs.append("No transcripts in the last %d days for this project: usage figures are unavailable." % days)
    elif unused:
        recs.append("%d configured server(s) were never called in %d session(s): consider disabling them for this "
                    "project (/mcp) - every enabled server adds tool definitions to the context." % (len(unused), use["sessions"]))
    if dup:
        recs.append("Tools with the same name on several servers: %s. Keep the one you actually use." % ", ".join(sorted(dup)[:6]))
    if use["repeats"]:
        recs.append("%d identical MCP calls were repeated inside a session: results could have been reused." % use["repeats"])
    for s, n in use["errors"].items():
        total = use["servers"].get(s, 0)
        if total and n / total >= 0.3:
            recs.append("Server %s failed in %d of %d calls: check its configuration/authentication." % (s, n, total))
    return {"configured": conf, "usage": use, "unused": unused, "duplicate_tools": dup, "recommendations": recs}


def cli(args, ctx) -> int:
    days = 30
    for a in args:
        if a.startswith("--days="):
            days = int(a.split("=", 1)[1])
    res = audit(ctx.root, days)
    if "--json" in args:
        print(json.dumps(res, indent=2))
        return 0
    print("MCP audit (read-only) - last %d days, %d session(s) analysed" % (days, res["usage"]["sessions"]))
    print("configured servers: %d" % len(res["configured"]))
    for name, decl in sorted(res["configured"].items()):
        calls = res["usage"]["servers"].get(name, 0)
        print("  %-28s %-22s calls=%-5d %s" % (name[:28], decl[0]["kind"][:22], calls, "; ".join(d["scope"] for d in decl)))
    extra = sorted(set(res["usage"]["servers"]) - set(res["configured"]))
    if extra:
        print("servers seen in transcripts but not in local config files (claude.ai connectors or removed):")
        for s in extra:
            print("  %-40s calls=%d errors=%d" % (s[:40], res["usage"]["servers"][s], res["usage"]["errors"].get(s, 0)))
    if res["unused"]:
        print("never called: " + ", ".join(res["unused"]))
    print("recommendations:")
    for r in res["recommendations"] or ["nothing to change"]:
        print("  - " + r)
    print("(no configuration was modified)", file=sys.stderr)
    return 0
