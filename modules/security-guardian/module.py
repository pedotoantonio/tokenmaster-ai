"""Module 14 - Quality & Security Guardian.

Has absolute priority. It never optimizes anything; it only
  * vetoes optimizations that could hide diagnostics or change meaning,
  * redacts secrets before anything is written to TokenMaster storage,
  * decides which paths are too sensitive to index, cache or remember.
"""
from __future__ import annotations

import fnmatch
import os
import re

ID = "security-guardian"

_SECRET_PATTERNS = [
    ("private-key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)")),
    ("aws-access-key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("github-token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}\b|\bgithub_pat_[A-Za-z0-9_]{40,}\b")),
    ("anthropic-key", re.compile(r"\bsk-ant-[A-Za-z0-9_\-]{20,}\b")),
    ("api-key", re.compile(r"\bsk-[A-Za-z0-9_\-]{24,}\b")),
    ("slack-token", re.compile(r"\bxox[abprs]-[A-Za-z0-9\-]{10,}\b")),
    ("google-key", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b")),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_\-]{8,}\.eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\b")),
    ("url-credentials", re.compile(r"(?<=://)[^\s/:@]{1,64}:[^\s/@]{3,}(?=@)")),
    ("bearer", re.compile(r"(?i)(?<=\bbearer )[A-Za-z0-9_\-\.=]{16,}")),
    ("assignment", re.compile(
        r"(?i)(?<![A-Za-z])(?:password|passwd|pwd|secret|token|api[_\-]?key|access[_\-]?key|auth|credential)s?"
        r"[\"']?\s*[:=]\s*[\"']?(?!\s)([^\s\"',;]{6,})")),
]

SENSITIVE_GLOBS = [
    ".env", ".env.*", "*.pem", "*.key", "*.pfx", "*.p12", "*.jks", "*.keystore", "*.kdbx",
    "id_rsa*", "id_dsa*", "id_ecdsa*", "id_ed25519*", ".netrc", ".npmrc", ".pypirc", ".htpasswd",
    "credentials", "credentials.*", "secrets.*", "secret.*", "*.secret", "*.secrets",
    "*_history", ".git-credentials", "wallet.dat", "*.ovpn", "terraform.tfstate*", "*.tfvars",
]
SENSITIVE_DIRS = {".ssh", ".aws", ".gnupg", ".azure", ".kube", ".docker", "secrets", ".secrets"}

# Tools/commands whose output is primary evidence: never restructure it.
_CONTENT_COMMANDS = {"cat", "head", "tail", "sed", "awk", "grep", "rg", "egrep", "fgrep", "find", "ls",
                     "dir", "tree", "type", "more", "less", "bat", "jq", "yq", "diff", "cmp", "xxd",
                     "hexdump", "strings", "wc", "sort", "uniq", "cut", "echo", "printf", "tm",
                     "get-content", "select-string", "get-childitem"}
_CONTENT_GIT = {"diff", "show", "blame", "grep", "cat-file", "ls-files", "ls-tree", "log", "reflog", "stash"}


def scan_secrets(text: str) -> list:
    """Names of secret patterns found in `text` (empty list when clean)."""
    found = []
    for name, rx in _SECRET_PATTERNS:
        if rx.search(text or ""):
            found.append(name)
    return found


def redact(text: str) -> str:
    """Replace secret-looking substrings with a fixed marker. Used before any
    text is persisted (raw outputs, checkpoints, memory, logs)."""
    if not text:
        return text or ""
    for name, rx in _SECRET_PATTERNS:
        if name == "assignment":
            text = rx.sub(lambda m: m.group(0).replace(m.group(1), "[REDACTED]"), text)
        else:
            text = rx.sub("[REDACTED:%s]" % name, text)
    return text


def is_sensitive_path(path: str) -> bool:
    p = (path or "").replace("\\", "/")
    parts = [x for x in p.split("/") if x]
    if not parts:
        return False
    if any(part.lower() in SENSITIVE_DIRS for part in parts[:-1]):
        return True
    base = parts[-1].lower()
    return any(fnmatch.fnmatch(base, g) for g in SENSITIVE_GLOBS)


def is_content_command(family_tokens: list) -> bool:
    """True when the command prints content the model asked to see verbatim."""
    if not family_tokens:
        return False
    exe = family_tokens[0]
    if exe in _CONTENT_COMMANDS:
        return True
    return exe == "git" and len(family_tokens) > 1 and family_tokens[1] in _CONTENT_GIT


def veto(optimization: str, ctx) -> str | None:
    """Return a reason string to forbid `optimization`, or None to allow it.

    optimization: 'terminal' | 'dedupe' | 'reader' | 'context' | 'response'
    """
    prof = ctx.profile
    mode = prof.get("name")
    payload = ctx.payload
    tool_input = payload.get("tool_input") or {}
    if ctx.cfg.get("mode") == "off":
        return "mode off"
    if optimization in ("dedupe", "reader"):
        if mode in ("security", "debug") and optimization == "dedupe":
            return "re-running is intentional in %s mode" % mode
        path = tool_input.get("file_path") or tool_input.get("path") or ""
        if path and is_sensitive_path(path):
            return "sensitive path: left untouched"
        if payload.get("agent_id"):
            return "subagent context is separate"
    if optimization == "terminal":
        if payload.get("hook_event_name") == "PostToolUseFailure":
            return "failed commands are passed through verbatim"
        if tool_input.get("run_in_background"):
            return "background command"
    return None


def protect_lines(lines: list) -> set:
    """Indexes of lines that must survive any truncation (errors, warnings,
    stack frames, summaries)."""
    return {i for i, ln in enumerate(lines) if IMPORTANT.search(ln)}


IMPORTANT = re.compile(
    r"(?i)\b(error|errors|err!|fail|failed|failure|failures|failing|fatal|exception|traceback|panic|panicked|"
    r"warn|warning|warnings|denied|refused|not found|no such|cannot|can't|unable|undefined|unresolved|"
    r"segfault|segmentation|killed|timeout|timed out|critical|assert|assertion|conflict|rejected|invalid|"
    r"missing|mismatch\w*|unexpected|expected|deprecated|vulnerab\w+|unauthorized|forbidden|abort\w*|corrupt\w*|leak\w*|deadlock)\b"
    r"|[A-Za-z]+(?:Error|Exception|Warning|Failure|Fault)\b|\b(?:FAIL|FAILED|ERROR)\b"
    r"|^\s*(E|W|F)\d{3,5}\b|^\s*\^+~*\s*$|^\s+at .+\(.+:\d+|^\s*File \".+\", line \d+")


def cli(args, ctx) -> int:
    import json
    sub = args[0] if args else "status"
    if sub == "scan":
        text = open(args[1], encoding="utf-8", errors="replace").read() if len(args) > 1 else ""
        hits = scan_secrets(text)
        print(json.dumps({"file": args[1] if len(args) > 1 else None, "secrets": hits}))
        return 1 if hits else 0
    print("security guardian: ON (always). mode=%s profile=%s" % (ctx.cfg.get("mode"), ctx.profile.get("name")))
    print("- failed commands: passed through verbatim")
    print("- sensitive paths: never indexed, cached or deduplicated (%d patterns)" % len(SENSITIVE_GLOBS))
    print("- stored data: secrets redacted (%d patterns); memory refuses secrets" % len(_SECRET_PATTERNS))
    print("- telemetry: %s; dashboard bound to: %s" % (
        "off" if not ctx.cfg.get("telemetry") else "ON", ctx.cfg.get("dashboard", {}).get("host")))
    return 0
