"""Module 05 - Intelligent File Reader.

Two behaviours on the Read tool, both "advise once, never block twice":

  re-read   the file was read IN FULL earlier in this context and is byte-for-
            byte unchanged (same size and content hash): the first repeat is
            refused with a pointer to the earlier read;
  outline   (profile reader = guide) a full read of a very large source file
            is answered once with the file outline (symbols + line ranges) so
            the model can read just the ranges it needs.

Repeating the exact same Read always succeeds. Ranged reads (offset/limit),
small files, binary/media files, sensitive paths and subagent reads are never
touched.
"""
from __future__ import annotations

import hashlib
import os

from core import registry, tokens

ID = "intelligent-file-reader"
_MEDIA = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".pdf", ".ipynb", ".ico", ".svg"}


def _key(path: str) -> str:
    return "Read:" + hashlib.sha1(os.path.normcase(os.path.abspath(path)).encode("utf-8", "replace")).hexdigest()


def file_state(path: str) -> str | None:
    """Content fingerprint; None when the file cannot be read."""
    try:
        st = os.stat(path)
        h = hashlib.sha1()
        with open(path, "rb") as fh:
            for block in iter(lambda: fh.read(1 << 20), b""):
                h.update(block)
        return "%d:%s" % (st.st_size, h.hexdigest())
    except OSError:
        return None


def _count_lines(path: str, cap_bytes: int = 20_000_000) -> int:
    n, read = 0, 0
    try:
        with open(path, "rb") as fh:
            for block in iter(lambda: fh.read(1 << 20), b""):
                n += block.count(b"\n")
                read += len(block)
                if read > cap_bytes:
                    break
    except OSError:
        return 0
    return n + 1


def _dedupe():
    return registry.load("duplicate-prevention")


def pre_tool(ctx) -> None:
    if ctx.tool != "Read" or not ctx.session:
        return
    mode = ctx.profile.get("reader", "off")
    if mode == "off":
        return
    ti = ctx.tool_input
    path = ti.get("file_path") or ""
    if not path or ti.get("offset") or ti.get("limit") or ti.get("pages"):
        return
    if os.path.splitext(path)[1].lower() in _MEDIA or ctx.veto("reader"):
        return
    try:
        size = os.path.getsize(path)
    except OSError:
        return
    key = _key(path)
    row = _dedupe().lookup(ctx, key)
    st = ctx.state
    adaptive = None
    try:
        adaptive = registry.load("adaptive-engine")
    except Exception:
        pass

    # --- unchanged re-read ----------------------------------------------------
    if row and row["epoch"] == st["epoch"] and (row["summary"] or "").startswith("full"):
        state = file_state(path)
        if state and state == row["state"]:
            est = max(1, size // 4)
            if row["warned"]:
                if adaptive:
                    adaptive.recovery(ctx.con, ID, "reread")
                ctx.event_log(ID, "retry", "reread", 0, est, meta={"path": os.path.basename(path)})
                return
            min_lines = int(ctx.cfg.get("reader", {}).get("min_lines_for_dedupe", 40))
            lines = int((row["summary"] or "full:0").split(":")[1] or 0)
            if lines < min_lines or (adaptive and adaptive.decide(ctx, ID, "reread")["bypass"]):
                return
            ctx.con.execute("UPDATE tool_calls SET warned=1 WHERE session=? AND key=?", (ctx.session, key))
            reason = ("TokenMaster: %s is unchanged since you read it in full earlier in this conversation "
                      "(%d lines, same content hash); that text is still in context. Use offset/limit for a "
                      "specific part, or repeat this exact Read to load it again." % (path, lines))
            ctx.deny_once(reason, ID)
            ctx.event_log(ID, "reread-avoided", "reread", est, tokens.estimate(reason), meta={"path": os.path.basename(path)})
            if adaptive:
                adaptive.record(ctx, ID, "reread", est, tokens.estimate(reason), 0.0)
            return

    # --- outline first for very large files -----------------------------------
    threshold = int(ctx.profile.get("large_file_lines", 0) or 0)
    if mode != "guide" or threshold <= 0 or size < threshold * 12:
        return
    okey = key + ":outline"
    orow = _dedupe().lookup(ctx, okey)
    state = "%d:%d" % (size, int(os.path.getmtime(path)))
    if orow and orow["epoch"] == st["epoch"] and orow["state"] == state:
        if adaptive:
            adaptive.recovery(ctx.con, ID, "outline")
        ctx.event_log(ID, "retry", "outline", 0, int(orow["summary"] or 0), meta={"path": os.path.basename(path)})
        return  # already advised for this version of the file: let it through
    lines = _count_lines(path)
    if lines < threshold:
        return
    if adaptive and adaptive.decide(ctx, ID, "outline")["bypass"]:
        return
    try:
        ci = registry.load("codebase-intelligence")
        syms = ci.outline(ctx, path, limit=50)
        body = ci.format_outline(syms) if syms else ""
    except Exception:
        body = ""
    if not body:
        return  # nothing useful to offer instead: do not interfere
    est = max(1, size // 4)
    reason = ("TokenMaster: %s has %d lines (~%d tokens est.). Outline:\n%s\n"
              "Read only the ranges you need with offset/limit, or repeat this exact Read to load the whole file."
              % (path, lines, est, body))
    saved_if_ranged = max(0, est - tokens.estimate(reason))
    ctx.con.execute(
        "INSERT INTO tool_calls(session,key,tool,epoch,mut_seq,state,ts,hits,warned,summary) VALUES(?,?,?,?,?,?,strftime('%s','now'),1,1,?) "
        "ON CONFLICT(session,key) DO UPDATE SET epoch=excluded.epoch, mut_seq=excluded.mut_seq, state=excluded.state, "
        "ts=excluded.ts, warned=1, summary=excluded.summary",
        (ctx.session, okey, "Read", st["epoch"], st["mut_seq"], state, str(est)))
    ctx.deny_once(reason, ID)
    ctx.event_log(ID, "outline-first", "outline", est, tokens.estimate(reason), meta={"path": os.path.basename(path), "lines": lines})
    if adaptive:
        adaptive.record(ctx, ID, "outline", est, est - saved_if_ranged, 0.0)


def post_tool(ctx) -> None:
    """Remember what was read (and whether it was the whole file)."""
    if ctx.tool != "Read" or not ctx.session or ctx.payload.get("agent_id"):
        return
    ti = ctx.tool_input
    path = ti.get("file_path") or ""
    if not path or ctx.guardian().is_sensitive_path(path):
        return
    resp = ctx.payload.get("tool_response")
    info = resp.get("file") if isinstance(resp, dict) and isinstance(resp.get("file"), dict) else {}
    num, total = info.get("numLines"), info.get("totalLines")
    full = not ti.get("offset") and not ti.get("limit") and (num is None or total is None or num >= total)
    if not full:
        return
    state = file_state(path)
    if state:
        _dedupe().remember(ctx, _key(path), "Read", state, "full:%d" % int(total or num or 0))
