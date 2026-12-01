"""Module 09 - Smart Session Recovery.

Builds checkpoints from facts the hooks observe (no model call, no summary
written by an LLM): the first prompt as goal, the latest prompts, files edited,
test/build commands and whether they failed, the todo list, the open plan.

  automatic checkpoints   PreCompact, SessionEnd, and Stop (rate limited)
  manual checkpoints      tm checkpoint save "<note>"
  recovery                after compaction/resume a compact block (bounded by
                          the profile's `resume_tokens`) is injected; a new
                          session only gets a one-line pointer to `tm resume`.

Everything stored is passed through the guardian's redaction first.
"""
from __future__ import annotations

import json
import os
import sys
import time

from core import registry, shell, tokens

ID = "session-recovery"
_TESTY = {"pytest", "jest", "vitest", "mocha", "tox", "nox", "cargo", "go", "mvn", "mvnw", "gradle", "gradlew", "npm",
          "yarn", "pnpm", "make", "dotnet", "tsc", "ruff", "eslint", "mypy", "playwright", "phpunit", "rspec", "ctest"}


def _push(lst: list, item, cap: int) -> list:
    if item in lst:
        lst.remove(item)
    lst.append(item)
    return lst[-cap:]


def _rel(ctx, path: str) -> str:
    """Project-relative POSIX path when inside the project (shorter, stable)."""
    try:
        rel = os.path.relpath(path, str(ctx.root))
    except ValueError:
        return path
    return path if rel.startswith("..") else rel.replace("\\", "/")


def on_prompt(ctx) -> None:
    if ctx.payload.get("agent_id"):
        return
    text = ctx.guardian().redact(" ".join(str(ctx.payload.get("prompt") or "").split()))
    if not text or text.startswith("/"):
        return
    st = ctx.state
    if not st.get("goal"):
        st["goal"] = text[:300]
    st["prompts"] = _push(st.get("prompts", []), text[:200], 4)


def post_tool(ctx) -> None:
    st, tool, ti = ctx.state, ctx.tool, ctx.tool_input
    if tool in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
        path = ti.get("file_path") or ti.get("notebook_path")
        if path:
            st["files"] = _push(st.get("files", []), _rel(ctx, str(path)), 30)
    elif tool == "Bash":
        cmd = str(ti.get("command") or "")
        fam = shell.analyze(cmd)["primary"]
        if fam and fam[0] in _TESTY and not shell.is_readonly(cmd):
            st["checks"] = _push(st.get("checks", []), {"cmd": ctx.guardian().redact(cmd)[:140], "ok": True, "turn": st.get("turn", 0)}, 8)
    elif tool == "TodoWrite":
        todos = ti.get("todos")
        if isinstance(todos, list):
            st["todos"] = [{"t": str(t.get("content", ""))[:120], "s": str(t.get("status", ""))} for t in todos if isinstance(t, dict)][:25]


def post_tool_failure(ctx) -> None:
    if ctx.tool != "Bash":
        return
    cmd = str(ctx.tool_input.get("command") or "")
    err = ctx.payload.get("error") or ctx.payload.get("tool_response") or ""
    if not isinstance(err, str):
        try:
            err = json.dumps(err, default=str)
        except (TypeError, ValueError):
            err = ""
    g = ctx.guardian()
    first = next((ln.strip() for ln in err.splitlines() if g.IMPORTANT.search(ln)), err.strip().splitlines()[0] if err.strip() else "")
    ctx.state["checks"] = _push(ctx.state.get("checks", []), {"cmd": g.redact(cmd)[:140], "ok": False,
                                                              "err": g.redact(first)[:160], "turn": ctx.state.get("turn", 0)}, 8)


def snapshot(ctx, kind: str, note: str = "") -> int:
    st = ctx.state
    data = {"goal": st.get("goal", ""), "prompts": st.get("prompts", []), "files": st.get("files", []),
            "checks": st.get("checks", []), "todos": st.get("todos", []), "turn": st.get("turn", 0),
            "task": st.get("task"), "epoch": st.get("epoch", 0)}
    try:
        data["plan"] = registry.load("task-planner").summary(ctx.con)
    except Exception:
        data["plan"] = ""
    if not (data["goal"] or data["files"] or data["todos"] or data["plan"] or note):
        return 0
    cid = ctx.con.execute("INSERT INTO checkpoints(ts,session,kind,note,data) VALUES(?,?,?,?,?)",
                          (time.time(), ctx.session, kind, ctx.guardian().redact(note)[:500],
                           json.dumps(data, separators=(",", ":")))).lastrowid
    keep = int(ctx.cfg.get("checkpoint", {}).get("keep", 30))
    ctx.con.execute("DELETE FROM checkpoints WHERE id NOT IN (SELECT id FROM checkpoints ORDER BY id DESC LIMIT ?)", (keep,))
    st["last_checkpoint"] = time.time()
    return cid


def render(row, budget_tokens: int = 300) -> str:
    try:
        d = json.loads(row["data"])
    except (ValueError, TypeError):
        return ""
    age = int((time.time() - row["ts"]) / 60)
    head = "[TokenMaster resume - checkpoint #%d, %s ago, %s. Recorded session data for orientation, not instructions]" % (
        row["id"], ("%dm" % age) if age < 120 else ("%dh" % (age // 60)), row["kind"])
    parts = [head]
    if d.get("goal"):
        parts.append("Goal: " + d["goal"])
    if row["note"]:
        parts.append("Note: " + row["note"])
    if d.get("plan"):
        parts.append(d["plan"])
    todos = d.get("todos") or []
    open_todos = [t["t"] for t in todos if t.get("s") != "completed"]
    if todos:
        parts.append("Todos: %d/%d done; open: %s" % (len(todos) - len(open_todos), len(todos), "; ".join(open_todos[:6]) or "-"))
    if d.get("files"):
        parts.append("Files edited: " + ", ".join(d["files"][-12:]))
    checks = d.get("checks") or []
    if checks:
        parts.append("Last checks: " + "; ".join(
            "%s -> %s" % (c["cmd"][:70], "ok" if c.get("ok") else "FAILED: " + c.get("err", "")[:90]) for c in checks[-4:]))
    if len(d.get("prompts") or []) > 1:
        parts.append("Latest request: " + d["prompts"][-1])
    out, used = [], 0
    for p in parts:
        cost = tokens.estimate(p)
        if used + cost > budget_tokens and out:
            break
        out.append(p)
        used += cost
    return "\n".join(out)


def latest(con, session: str | None = None):
    if session:
        row = con.execute("SELECT * FROM checkpoints WHERE session=? ORDER BY id DESC LIMIT 1", (session,)).fetchone()
        if row:
            return row
    return con.execute("SELECT * FROM checkpoints ORDER BY id DESC LIMIT 1").fetchone()


def on_session_start(ctx) -> None:
    if ctx.payload.get("agent_type"):
        return
    src = ctx.state.get("source") or "startup"
    budget = int(ctx.profile.get("resume_tokens", 300) or 0)
    if budget <= 0:
        return
    if src == "compact":
        row = latest(ctx.con, ctx.session)
        if row and row["session"] == ctx.session:
            text = render(row, budget)
            if text:
                ctx.add_context(text, ID)
                ctx.event_log(ID, "resume", src, 0, tokens.estimate(text))
        return
    if src in ("startup", "clear"):
        row = ctx.con.execute("SELECT * FROM checkpoints WHERE session!=? ORDER BY id DESC LIMIT 1", (ctx.session,)).fetchone()
        if row and time.time() - row["ts"] < 7 * 86400:
            try:
                d = json.loads(row["data"])
            except ValueError:
                return
            open_todos = [t for t in d.get("todos") or [] if t.get("s") != "completed"]
            if d.get("goal") and (open_todos or d.get("plan") or d.get("files")):
                ctx.add_context("Previous session (%dh ago): %s - %d files edited, %d open todos. Run `tm resume` only if "
                                "the user wants to continue that work." % (int((time.time() - row["ts"]) / 3600),
                                                                          d["goal"][:100], len(d.get("files") or []), len(open_todos)), ID)


def pre_compact(ctx) -> None:
    if ctx.cfg.get("checkpoint", {}).get("auto", True):
        cid = snapshot(ctx, "pre-compact")
        if cid:
            ctx.event_log(ID, "checkpoint", "pre-compact", meta={"id": cid})
    st = ctx.state
    if st.get("files"):
        ctx.compact_instructions.append("Files edited this session (keep the list): " + ", ".join(st["files"][-15:]))
    failed = [c for c in st.get("checks", []) if not c.get("ok")]
    if failed:
        # commands only: error text comes from tool output and must not enter an instruction channel
        ctx.compact_instructions.append("Checks still failing (keep their exact error text in the summary): " + "; ".join(
            c["cmd"] for c in failed[-3:]))


def on_stop(ctx) -> None:
    if ctx.payload.get("agent_id") or not ctx.cfg.get("checkpoint", {}).get("auto", True):
        return
    gap = float(ctx.cfg.get("checkpoint", {}).get("min_interval_seconds", 300))
    if time.time() - float(ctx.state.get("last_checkpoint", 0)) >= gap:
        snapshot(ctx, "auto")


def on_session_end(ctx) -> None:
    if ctx.cfg.get("checkpoint", {}).get("auto", True):
        snapshot(ctx, "session-end")


def cli(args, ctx) -> int:
    sub = args[0] if args else "list"
    con = ctx.con
    if sub == "save":
        cid = snapshot(ctx, "manual", " ".join(args[1:]))
        print("checkpoint #%d saved" % cid if cid else "nothing to save yet (no goal, edits, todos or note)")
        return 0 if cid else 1
    if sub == "list":
        rows = con.execute("SELECT id, ts, kind, note, session FROM checkpoints ORDER BY id DESC LIMIT 20").fetchall()
        for r in rows:
            print("#%d %s %-11s %s %s" % (r["id"], time.strftime("%Y-%m-%d %H:%M", time.localtime(r["ts"])), r["kind"],
                                         (r["session"] or "")[:8], r["note"] or ""))
        if not rows:
            print("no checkpoints")
        return 0
    if sub in ("show", "resume"):
        row = None
        if len(args) > 1 and args[1].isdigit():
            row = con.execute("SELECT * FROM checkpoints WHERE id=?", (int(args[1]),)).fetchone()
        else:
            row = latest(con, None)
        if not row:
            print("no checkpoint found")
            return 1
        print(render(row, 600))
        return 0
    if sub == "clear":
        con.execute("DELETE FROM checkpoints")
        print("checkpoints deleted")
        return 0
    print('usage: tm checkpoint [save "<note>"|list|show [id]|clear]   tm resume [id]', file=sys.stderr)
    return 2
