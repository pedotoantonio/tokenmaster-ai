"""Module 02 - Terminal Output Optimization.

Works AFTER the command has run (PostToolUse + updatedToolOutput): the command
line, its side effects, its exit status and the permission flow are untouched.
Failed commands arrive through a different hook event and are never rewritten.
The complete output is kept locally (secrets redacted) and can be recalled
with `tm raw <id>`.
"""
from __future__ import annotations

import importlib.util
import os
import sys
import time
from pathlib import Path

from core import paths, registry, shell, tokens

ID = "terminal-optimizer"
_HERE = Path(__file__).resolve().parent


def _filters():
    name = "tokenmaster_terminal_filters"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, str(_HERE / "filters.py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def classify(command: str, guardian) -> tuple:
    """(family, is_content) for a full command line."""
    f = _filters()
    info = shell.analyze(command)
    fams = [x for x in info["families"] if x[0] not in ("cd", "pushd", "popd", "export", "source", ".", "set", "echo")]
    if not fams:
        fams = info["families"]
    content = info["pipe"] or any(guardian.is_content_command(x) for x in fams)
    names = {f.detect_family(x, info["pipe"]) for x in fams}
    family = names.pop() if len(names) == 1 else "generic"
    if family == "sql":
        content = True      # query rows are the answer, not noise
    return family, content


def optimize_text(text: str, command: str, level: int, max_lines: int, guardian) -> tuple:
    """Pure helper shared by the hook, the CLI and the benchmarks."""
    f = _filters()
    family, content = classify(command, guardian)
    new, meta = f.optimize(text, family, level, max_lines, guardian.IMPORTANT, content)
    meta["content"] = content
    return new, meta


def _store_raw(ctx, command: str, text: str, family: str, orig: int, opt: int) -> int:
    cfg = ctx.cfg.get("terminal", {})
    red = ctx.guardian().redact(text)
    cap = int(cfg.get("raw_max_bytes", 5_000_000))
    if len(red) > cap:
        red = red[:cap] + "\n[tokenmaster: raw output truncated at %d bytes]\n" % cap
    cur = ctx.con.execute(
        "INSERT INTO raw_outputs(ts,session,command,path,orig_tokens,opt_tokens,family) VALUES(?,?,?,?,?,?,?)",
        (time.time(), ctx.session, ctx.guardian().redact(command)[:500], "", orig, opt, family))
    rid = cur.lastrowid
    path = paths.raw_dir(ctx.root) / ("%d.txt" % rid)
    path.write_text(red, encoding="utf-8", errors="replace")
    ctx.con.execute("UPDATE raw_outputs SET path=? WHERE id=?", (str(path), rid))
    if rid % 20 == 0:
        prune(ctx)
    return rid


def prune(ctx) -> int:
    days = float(ctx.cfg.get("terminal", {}).get("raw_retention_days", 7))
    cutoff = time.time() - days * 86400
    n = 0
    for r in ctx.con.execute("SELECT id, path FROM raw_outputs WHERE ts<? AND path!=''", (cutoff,)).fetchall():
        try:
            os.remove(r["path"])
        except OSError:
            pass
        ctx.con.execute("UPDATE raw_outputs SET path='' WHERE id=?", (r["id"],))
        n += 1
    return n


def post_tool(ctx) -> None:
    if ctx.tool != "Bash":
        return
    level = int(ctx.profile.get("terminal", 0))
    if level <= 0:
        return
    text = ctx.output_text()
    if not text or len(text) < int(ctx.cfg.get("terminal", {}).get("min_chars", 1200)):
        return
    if ctx.veto("terminal"):
        return
    command = str(ctx.tool_input.get("command") or "")
    guardian = ctx.guardian()
    family, content = classify(command, guardian)
    adaptive = None
    try:
        adaptive = registry.load("adaptive-engine")
        verdict = adaptive.decide(ctx, ID, family)
    except Exception:
        verdict = {"bypass": False, "delta": 0}
    if verdict["bypass"]:
        return
    level = max(1, level + int(verdict["delta"]))
    max_lines = int(ctx.profile.get("max_lines", 200))
    t0 = time.perf_counter()
    new, meta = _filters().optimize(text, family, level, max_lines, guardian.IMPORTANT, content)
    ms = (time.perf_counter() - t0) * 1000.0
    orig, opt = tokens.estimate(text), tokens.estimate(new)
    worth = (orig - opt) >= 60 and opt <= orig * 0.9
    if not worth:
        if adaptive:
            adaptive.record(ctx, ID, family, orig, orig, ms)
        return
    rid = _store_raw(ctx, command, text, family, orig, opt)
    hint = ""
    if len(text) > 12000:
        try:
            cm = registry.load("context-manager")
            cm.index_text(ctx.con, "raw:%d" % rid, guardian.redact(text))
            hint = ' | search it: tm ctx search "<terms>" --source raw:%d' % rid
        except Exception:
            pass
    footer = "[tokenmaster: %d->%d lines, ~%d->%d tokens (est.) | full output: tm raw %d%s]" % (
        meta["lines_in"], meta.get("lines_out", 0), orig, opt, rid, hint)
    final = new + "\n" + footer
    opt = tokens.estimate(final)
    if ctx.replace_output(final, ID):
        ctx.event_log(ID, "optimize", family, orig, opt, ms, {"raw": rid, "level": level, "content": content})
        if adaptive:
            adaptive.record(ctx, ID, family, orig, opt, ms)


def cli(args, ctx) -> int:
    """tm raw <id> [--grep RX] [--lines A-B] | tm raw list"""
    import re
    if not args or args[0] == "list":
        rows = ctx.con.execute("SELECT id, ts, command, orig_tokens, opt_tokens, path FROM raw_outputs "
                               "ORDER BY id DESC LIMIT 20").fetchall()
        for r in rows:
            print("%4d  %s  ~%d->%d tok  %s%s" % (r["id"], time.strftime("%m-%d %H:%M", time.localtime(r["ts"])),
                                                 r["orig_tokens"], r["opt_tokens"], r["command"][:70],
                                                 "" if r["path"] else "  (expired)"))
        if not rows:
            print("no stored outputs")
        return 0
    try:
        rid = int(args[0])
    except ValueError:
        print("usage: tm raw <id> [--grep REGEX] [--lines A-B] | tm raw list", file=sys.stderr)
        return 2
    r = ctx.con.execute("SELECT * FROM raw_outputs WHERE id=?", (rid,)).fetchone()
    if not r or not r["path"] or not os.path.exists(r["path"]):
        print("raw output %d not found (expired or never stored)" % rid, file=sys.stderr)
        return 1
    lines = Path(r["path"]).read_text(encoding="utf-8", errors="replace").split("\n")
    if "--lines" in args:
        try:
            a, b = args[args.index("--lines") + 1].split("-")
            lines = lines[max(0, int(a) - 1):int(b)]
        except (ValueError, IndexError):
            print("--lines expects A-B", file=sys.stderr)
            return 2
    if "--grep" in args:
        try:
            rx = re.compile(args[args.index("--grep") + 1], re.I)
        except (re.error, IndexError) as exc:
            print("bad --grep pattern: %s" % exc, file=sys.stderr)
            return 2
        lines = ["%d: %s" % (i + 1, ln) for i, ln in enumerate(lines) if rx.search(ln)]
    sys.stdout.write("\n".join(lines) + "\n")
    ctx.con.execute("UPDATE raw_outputs SET recovered=recovered+1 WHERE id=?", (rid,))
    try:
        registry.load("adaptive-engine").recovery(ctx.con, ID, r["family"] or "generic")
        partial = "--grep" in args or "--lines" in args
        ctx.event_log(ID, "recovery", r["family"] or "generic", 0, 0 if partial else max(0, r["orig_tokens"] - r["opt_tokens"]),
                      meta={"raw": rid, "partial": partial})
    except Exception:
        pass
    return 0
