"""Module 13 - Adaptive Optimization Engine.

Keeps a small rolling record per (module, family) and applies three local,
deterministic rules. No model calls, no network.

  R1  low yield      after `min_samples` observations, an optimization that
                     saves less than `min_saving_pct` is BYPASSED for that
                     family (the filter is not even executed);
  R2  quality signal when the full/original content is requested back too
                     often (`max_recovery_rate`), the optimization is softened
                     one level for that family (level_delta -1, at most -2);
  R3  re-probe       a bypassed family is tried again after `reprobe_after`
                     skipped calls, with a fresh measurement window.

"Recovery" = the model asked for what was removed (`tm raw <id>`, or repeating
a call after a one-time advice). It is the only quality-loss signal that can be
measured locally, so it drives R2.
"""
from __future__ import annotations

import time

ID = "adaptive-engine"
_DECAY_AT = 200


def _row(con, module, family):
    r = con.execute("SELECT * FROM adaptive WHERE module=? AND family=?", (module, family)).fetchone()
    if r is None:
        con.execute("INSERT OR IGNORE INTO adaptive(module,family,updated) VALUES(?,?,?)",
                    (module, family, time.time()))
        r = con.execute("SELECT * FROM adaptive WHERE module=? AND family=?", (module, family)).fetchone()
    return r


def _enabled(ctx) -> bool:
    from core import config
    return config.module_enabled(ctx.cfg, ID) and ctx.cfg.get("mode") == "auto"


def decide(ctx, module: str, family: str) -> dict:
    """{'bypass': bool, 'delta': int}. Adaptation only acts in AUTO mode: an
    explicit mode chosen by the user is always applied as configured."""
    if not _enabled(ctx):
        return {"bypass": False, "delta": 0}
    a = ctx.cfg.get("adaptive", {})
    r = _row(ctx.con, module, family)
    if r["state"] == "bypassed":
        since = r["since_change"] + 1
        if since >= int(a.get("reprobe_after", 50)):
            ctx.con.execute("UPDATE adaptive SET state='active', n=0, orig=0, opt=0, ms=0, recoveries=0, "
                            "since_change=0, updated=? WHERE module=? AND family=?", (time.time(), module, family))
            ctx.event_log(ID, "reprobe", family, meta={"module": module})
            return {"bypass": False, "delta": r["level_delta"]}
        ctx.con.execute("UPDATE adaptive SET since_change=? WHERE module=? AND family=?", (since, module, family))
        return {"bypass": True, "delta": r["level_delta"]}
    return {"bypass": False, "delta": r["level_delta"]}


def record(ctx, module: str, family: str, orig: int, opt: int, ms: float) -> None:
    """Register one observation and re-evaluate the rules for this family."""
    con = ctx.con
    r = _row(con, module, family)
    n, o, p, m = r["n"] + 1, r["orig"] + int(orig), r["opt"] + int(opt), r["ms"] + float(ms)
    rec, since = r["recoveries"], r["since_change"] + 1
    if n > _DECAY_AT:                       # exponential forgetting keeps the window recent
        n, o, p, m, rec = n // 2, o // 2, p // 2, m / 2, rec // 2
    state, delta = r["state"], r["level_delta"]
    if _enabled(ctx):
        a = ctx.cfg.get("adaptive", {})
        min_n = int(a.get("min_samples", 8))
        if n >= min_n and since >= min_n and o > 0:
            saving = 100.0 * (o - p) / o
            if saving < float(a.get("min_saving_pct", 5.0)):
                state, since = "bypassed", 0
                ctx.event_log(ID, "bypass", family, meta={"module": module, "saving_pct": round(saving, 1), "n": n})
            elif rec / float(n) > float(a.get("max_recovery_rate", 0.3)) and delta > -2:
                delta, rec, since = delta - 1, 0, 0
                ctx.event_log(ID, "soften", family, meta={"module": module, "delta": delta})
    con.execute("UPDATE adaptive SET n=?, orig=?, opt=?, ms=?, recoveries=?, state=?, level_delta=?, since_change=?, "
                "updated=? WHERE module=? AND family=?", (n, o, p, m, rec, state, delta, since, time.time(), module, family))


def recovery(con, module: str, family: str) -> None:
    _row(con, module, family)
    con.execute("UPDATE adaptive SET recoveries=recoveries+1, updated=? WHERE module=? AND family=?",
                (time.time(), module, family))


def table(con) -> list:
    rows = []
    for r in con.execute("SELECT * FROM adaptive ORDER BY module, family"):
        saving = 100.0 * (r["orig"] - r["opt"]) / r["orig"] if r["orig"] else 0.0
        rows.append({"module": r["module"], "family": r["family"], "n": r["n"], "saving_pct": round(saving, 1),
                     "avg_ms": round(r["ms"] / r["n"], 1) if r["n"] else 0.0, "recoveries": r["recoveries"],
                     "state": r["state"], "level_delta": r["level_delta"]})
    return rows


def cli(args, ctx) -> int:
    sub = args[0] if args else "show"
    if sub == "reset":
        ctx.con.execute("DELETE FROM adaptive")
        print("adaptive statistics reset")
        return 0
    rows = table(ctx.con)
    if "--json" in args:
        import json
        print(json.dumps(rows))
        return 0
    if not rows:
        print("adaptive: no observations yet")
        return 0
    print("adaptive (acts only in AUTO mode; current mode: %s)" % ctx.cfg.get("mode"))
    print("%-24s %-14s %5s %8s %7s %4s %-9s %s" % ("module", "family", "n", "saving%", "avg ms", "rec", "state", "delta"))
    for r in rows:
        print("%-24s %-14s %5d %8.1f %7.1f %4d %-9s %+d" % (r["module"], r["family"], r["n"], r["saving_pct"],
                                                          r["avg_ms"], r["recoveries"], r["state"], r["level_delta"]))
    return 0
