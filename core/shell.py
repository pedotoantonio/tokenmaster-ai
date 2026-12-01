"""Read-only analysis of shell command strings. Nothing here executes anything."""
from __future__ import annotations

import re
import shlex

_WRAPPERS = {"sudo", "time", "nice", "env", "command", "exec", "nohup", "stdbuf", "npx", "bunx", "pnpx",
             "uv", "poetry", "pipenv", "winpty", "call"}
_WRAPPER_SUBS = {"run", "exec", "tool", "x", "dlx"}
_ENV_ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")

# Commands that only inspect state. Used for mutation tracking and dedupe.
_READONLY = {"ls", "dir", "pwd", "cat", "head", "tail", "wc", "grep", "rg", "egrep", "fgrep", "find", "tree",
             "stat", "file", "which", "where", "whoami", "hostname", "date", "df", "du", "ps", "env",
             "printenv", "echo", "type", "sort", "uniq", "cut", "diff", "jq", "uname", "id", "tm",
             "get-content", "get-childitem", "select-string", "test"}
_READONLY_SUB = {
    "git": {"status", "log", "diff", "show", "branch", "remote", "blame", "ls-files", "ls-tree", "rev-parse",
            "describe", "tag", "config", "shortlog", "reflog", "grep", "cat-file"},
    "docker": {"ps", "images", "logs", "inspect", "version", "info", "top", "stats", "port"},
    "kubectl": {"get", "describe", "logs", "top", "version", "explain", "api-resources", "cluster-info"},
    "npm": {"ls", "list", "view", "outdated", "config", "root", "prefix", "version"},
    "pip": {"list", "show", "freeze", "check", "config"},
    "cargo": {"tree", "metadata", "version"},
    "go": {"list", "version", "env", "doc"},
    "systemctl": {"status", "is-active", "is-enabled", "list-units", "list-unit-files", "show"},
}


def split_segments(cmd: str) -> tuple:
    """Split on ; && || | outside quotes. Returns (segments, has_pipe, has_redirect)."""
    segs, cur, quote, i = [], [], "", 0
    has_pipe = has_redirect = False
    n = len(cmd)
    while i < n:
        ch = cmd[i]
        if quote:
            cur.append(ch)
            if ch == "\\" and quote == '"' and i + 1 < n:
                cur.append(cmd[i + 1])
                i += 1
            elif ch == quote:
                quote = ""
        elif ch in "'\"":
            quote = ch
            cur.append(ch)
        elif ch == "\\" and i + 1 < n:
            cur.append(ch + cmd[i + 1])
            i += 1
        elif cmd.startswith("&&", i) or cmd.startswith("||", i):
            segs.append("".join(cur))
            cur = []
            i += 1
        elif ch == "|":
            has_pipe = True
            segs.append("".join(cur))
            cur = []
        elif ch in ";\n":
            segs.append("".join(cur))
            cur = []
        else:
            if ch == ">" and not cmd.startswith(">&", i) and not (i > 0 and cmd[i - 1] in "&0123456789" and
                                                                      cmd[i + 1:i + 3] in ("&1", "&2")):
                nxt = cmd[i + 1:].lstrip(">").lstrip()
                if not nxt.startswith("/dev/null") and not nxt.startswith("&"):
                    has_redirect = True
            cur.append(ch)
        i += 1
    segs.append("".join(cur))
    return [s.strip() for s in segs if s.strip()], has_pipe, has_redirect


def family_tokens(segment: str) -> list:
    """Normalized [executable, subcommand, ...] for one command segment."""
    segment = segment.replace("\\", "/")      # analysis only: Windows paths must survive shlex
    try:
        toks = shlex.split(segment, posix=True)
    except ValueError:
        toks = segment.split()
    out = []
    i = 0
    while i < len(toks):
        t = toks[i]
        if not out and (_ENV_ASSIGN.match(t) or t in ("(", "{", "!")):
            i += 1
            continue
        base = t.replace("\\", "/").rsplit("/", 1)[-1].lower()
        for ext in (".exe", ".cmd", ".bat", ".ps1", ".sh"):
            if base.endswith(ext):
                base = base[: -len(ext)]
        if not out and base in _WRAPPERS:
            i += 1
            while i < len(toks) and (toks[i].startswith("-") or toks[i] in _WRAPPER_SUBS
                                     or _ENV_ASSIGN.match(toks[i])):
                i += 1
            continue
        if not out and base in ("python", "python3", "py") and i + 2 < len(toks) + 1 and toks[i + 1:i + 2] == ["-m"]:
            i += 2
            continue
        out.append(base if not out else t)
        i += 1
    # first non-flag argument is the subcommand
    if len(out) > 1:
        subs = [t for t in out[1:] if not t.startswith("-")]
        out = [out[0]] + ([subs[0].lower()] if subs else []) + [t for t in out[1:]]
    return out


def analyze(cmd: str) -> dict:
    segs, has_pipe, has_redirect = split_segments(cmd or "")
    fams = [family_tokens(s) for s in segs]
    fams = [f for f in fams if f]
    return {"segments": segs, "families": fams, "pipe": has_pipe, "redirect": has_redirect,
            "primary": fams[-1] if fams else []}


def is_readonly(cmd: str) -> bool:
    info = analyze(cmd)
    if info["redirect"] or not info["families"]:
        return False
    if "$(" in cmd or "`" in cmd:
        return False
    for f in info["families"]:
        exe = f[0]
        if exe in ("cd", "pushd", "popd", "true", ":"):
            continue
        if exe in _READONLY:
            if exe == "find" and any(t in ("-delete", "-exec", "-execdir", "-ok") for t in f):
                return False
            continue
        subs = _READONLY_SUB.get(exe)
        if subs and len(f) > 1 and f[1] in subs:
            if exe == "git" and f[1] in ("branch", "tag", "config", "remote") and len(
                    [t for t in f[2:] if not t.startswith("-")]) > 1:
                return False
            continue
        return False
    return True
