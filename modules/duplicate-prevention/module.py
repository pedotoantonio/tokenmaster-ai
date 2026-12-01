"""Module 10 - Duplicate Operation Prevention.

Detects a read-only tool call that is IDENTICAL to one already answered in the
current context while nothing has changed since:

    same session, same context epoch (no compaction/clear in between),
    same mutation sequence (no Edit/Write/non-read-only Bash in between),
    and, for searches and shell commands, within `dedupe.ttl_seconds`
    (files may also be changed outside Claude Code).

Policy "advise once, never block twice": the first duplicate is refused with a
pointer to the earlier result; repeating the same call again goes through and
is counted as a recovery, which the adaptive engine uses as a quality signal.
Read calls are handled by the intelligent-file-reader module with the same
storage and the same policy.
"""
from __future__ import annotations

import hashlib
import json
import time

from core import registry, shell, tokens

ID = "duplicate-prevention"
TOOLS = ("Grep", "Glob", "Bash")


def call_key(tool: str, tool_input: dict) -> str:
    canon = json.dumps(tool_input or {}, sort_keys=True, separators=(",", ":"), default=str)
    return tool + ":" + hashlib.sha1(canon.encode("utf-8", "replace")).hexdigest()


def lookup(ctx, key: str):
    return ctx.con.execute("SELECT * FROM tool_calls WHERE session=? AND key=?", (ctx.session, key)).fetchone()


def remember(ctx, key: str, tool: str, state: str = "", summary: str = "") -> None:
    """Upsert after a successful call. `warned` survives while the state is the
    same, so an already-advised call is never refused again."""
    st = ctx.state
    row = lookup(ctx, key)
    same = (bool(row) and row["epoch"] == st["epoch"] and (row["state"] or "") == state
            and (tool == "Read" or row["mut_seq"] == st["mut_seq"]))
    ctx.con.execute(
        "INSERT INTO tool_calls(session,key,tool,epoch,mut_seq,state,ts,hits,warned,summary) VALUES(?,?,?,?,?,?,?,1,0,?) "
        "ON CONFLICT(session,key) DO UPDATE SET tool=excluded.tool, epoch=excluded.epoch, mut_seq=excluded.mut_seq, "
        "state=excluded.state, ts=excluded.ts, hits=hits+1, warned=?, summary=excluded.summary",
        (ctx.session, key, tool, st["epoch"], st["mut_seq"], state, time.time(), summary,
         (row["warned"] if same else 0) if row else 0))


def _eligible(ctx) -> bool:
    if ctx.tool not in TOOLS or ctx.profile.get("dedupe") != "on" or not ctx.session:
        return False
    if ctx.tool == "Bash":
        cmd = str(ctx.tool_input.get("command") or "")
        if ctx.tool_input.get("run_in_background") or not shell.is_readonly(cmd):
            return False
        fam = shell.analyze(cmd)["primary"]
        if fam and fam[0] in ("date", "ps", "df", "du", "tm", "echo", "pwd", "whoami", "hostname", "uname"):
            return False  # cheap or time-dependent: never worth a refusal
    return True


def pre_tool(ctx) -> None:
    if not _eligible(ctx) or ctx.veto("dedupe"):
        return
    key = call_key(ctx.tool, ctx.tool_input)
    row = lookup(ctx, key)
    if not row:
        return
    st = ctx.state
    ttl = float(ctx.cfg.get("dedupe", {}).get("ttl_seconds", 120))
    age = time.time() - (row["ts"] or 0)
    if row["epoch"] != st["epoch"] or row["mut_seq"] != st["mut_seq"] or age > ttl:
        return
    saved = int(row["summary"] or 0)
    if row["warned"]:
        # second identical request: the model insists -> allow, record the signal
        try:
            registry.load("adaptive-engine").recovery(ctx.con, ID, ctx.tool)
        except Exception:
            pass
        ctx.event_log(ID, "retry", ctx.tool, 0, saved, meta={"key": key})
        return
    if saved < 150:
        return  # refusing would cost about as much as the repeated result
    verdict = {"bypass": False}
    try:
        verdict = registry.load("adaptive-engine").decide(ctx, ID, ctx.tool)
    except Exception:
        pass
    if verdict.get("bypass"):
        return
    ctx.con.execute("UPDATE tool_calls SET warned=1 WHERE session=? AND key=?", (ctx.session, key))
    reason = ("TokenMaster: identical %s call ran %ds ago and nothing has changed since (no edits, no compaction); "
              "its result is already in this conversation. If you still need it, repeat the same call - it will run."
              % (ctx.tool, int(age)))
    ctx.deny_once(reason, ID)
    ctx.event_log(ID, "duplicate-avoided", ctx.tool, saved, tokens.estimate(reason), meta={"key": key})
    try:
        registry.load("adaptive-engine").record(ctx, ID, ctx.tool, saved, tokens.estimate(reason), 0.0)
    except Exception:
        pass


def post_tool(ctx) -> None:
    if not _eligible(ctx):
        return
    resp = ctx.payload.get("tool_response")
    text = ctx.output_text()
    if text is None:
        try:
            text = json.dumps(resp, default=str)
        except (TypeError, ValueError):
            text = ""
    remember(ctx, call_key(ctx.tool, ctx.tool_input), ctx.tool, "", str(tokens.estimate(text)))
