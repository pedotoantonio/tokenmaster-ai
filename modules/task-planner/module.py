"""Module 11 - Intelligent Task Planner.

A deliberately small persistent plan: a goal and ordered steps with optional
dependencies and files. It exists so that progress survives compaction and
session changes at a cost of a few dozen tokens, instead of re-deriving the
plan from history. `tm plan files` uses the code index to list the files worth
opening for a step, which avoids exploratory reads.
"""
from __future__ import annotations

import sys
import time

from core import registry

ID = "task-planner"
_MARK = {"todo": "[ ]", "doing": "[~]", "done": "[x]", "skipped": "[-]"}


def current(con):
    return con.execute("SELECT * FROM plans WHERE status='open' ORDER BY id DESC LIMIT 1").fetchone()


def steps(con, plan_id: int) -> list:
    return con.execute("SELECT * FROM plan_steps WHERE plan_id=? ORDER BY pos", (plan_id,)).fetchall()


def next_step(con, plan_id: int):
    rows = steps(con, plan_id)
    done = {r["pos"] for r in rows if r["status"] in ("done", "skipped")}
    for r in rows:
        if r["status"] in ("done", "skipped"):
            continue
        deps = [int(d) for d in (r["deps"] or "").split(",") if d.strip().isdigit()]
        if all(d in done for d in deps):
            return r
    return None


def summary(con, max_chars: int = 400) -> str:
    """One compact line for resume blocks; '' when there is no open plan."""
    plan = current(con)
    if not plan:
        return ""
    rows = steps(con, plan["id"])
    done = sum(1 for r in rows if r["status"] in ("done", "skipped"))
    nxt = next_step(con, plan["id"])
    text = "Plan #%d: %s - %d/%d steps done" % (plan["id"], plan["goal"][:120], done, len(rows))
    if nxt:
        text += "; next: %d. %s" % (nxt["pos"], nxt["text"][:140])
    return text[:max_chars]


def render(con, plan) -> str:
    out = ["Plan #%d (%s): %s" % (plan["id"], plan["status"], plan["goal"])]
    for r in steps(con, plan["id"]):
        extra = ""
        if r["deps"]:
            extra += " (after %s)" % r["deps"]
        if r["files"]:
            extra += " {%s}" % r["files"]
        out.append("%s %d. %s%s" % (_MARK.get(r["status"], "[ ]"), r["pos"], r["text"], extra))
    return "\n".join(out)


def _opt(args, name, default=""):
    if name in args:
        i = args.index(name)
        val = args[i + 1] if i + 1 < len(args) else default
        del args[i:i + 2]
        return val
    return default


def cli(args, ctx) -> int:
    args = list(args)
    sub = args.pop(0) if args else "show"
    con = ctx.con
    plan = current(con)
    if sub == "new":
        if not args:
            print('usage: tm plan new "<goal>"', file=sys.stderr)
            return 2
        if plan:
            con.execute("UPDATE plans SET status='superseded' WHERE id=?", (plan["id"],))
        pid = con.execute("INSERT INTO plans(ts,goal) VALUES(?,?)", (time.time(), " ".join(args)[:400])).lastrowid
        print("plan #%d created" % pid)
        return 0
    if sub in ("show", "next") and not plan:
        print("no open plan (tm plan new \"<goal>\")")
        return 1
    if sub == "show":
        print(render(con, plan))
        return 0
    if sub == "next":
        n = next_step(con, plan["id"])
        print("%d. %s%s" % (n["pos"], n["text"], (" {%s}" % n["files"]) if n["files"] else "") if n else "all steps done")
        return 0
    if sub == "files":
        if not args:
            print("usage: tm plan files <terms>", file=sys.stderr)
            return 2
        res = registry.load("codebase-intelligence").search(ctx, " ".join(args), limit=8)
        for r in res:
            print("%s%s" % (r["path"], ("  (" + "; ".join(r["hits"][:2]) + ")") if r["hits"] else ""))
        if not res:
            print("no candidates (is the index built?)")
        return 0 if res else 1
    if not plan:
        print("no open plan (tm plan new \"<goal>\")", file=sys.stderr)
        return 1
    if sub == "add":
        deps, files = _opt(args, "--after"), _opt(args, "--files")
        if not args:
            print('usage: tm plan add "<step>" [--after N[,M]] [--files a,b]', file=sys.stderr)
            return 2
        pos = (con.execute("SELECT COALESCE(MAX(pos),0) FROM plan_steps WHERE plan_id=?", (plan["id"],)).fetchone()[0]) + 1
        con.execute("INSERT INTO plan_steps(plan_id,pos,text,deps,files,updated) VALUES(?,?,?,?,?,?)",
                    (plan["id"], pos, " ".join(args)[:300], deps, files, time.time()))
        print("step %d added" % pos)
        return 0
    if sub in ("done", "skip", "start", "todo"):
        status = {"done": "done", "skip": "skipped", "start": "doing", "todo": "todo"}[sub]
        nums = [int(a) for a in args if a.isdigit()]
        if not nums:
            print("usage: tm plan %s <step number> [...]" % sub, file=sys.stderr)
            return 2
        for n in nums:
            con.execute("UPDATE plan_steps SET status=?, updated=? WHERE plan_id=? AND pos=?", (status, time.time(), plan["id"], n))
        print(summary(con))
        return 0
    if sub == "close":
        con.execute("UPDATE plans SET status='closed' WHERE id=?", (plan["id"],))
        print("plan #%d closed" % plan["id"])
        return 0
    print("usage: tm plan [new <goal>|add <step>|start N|done N|skip N|show|next|files <terms>|close]", file=sys.stderr)
    return 2
