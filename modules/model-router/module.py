"""Module 07 - Intelligent Model Router.

What Claude Code officially allows, and therefore what this module does:
  * a hook cannot switch the model of the running session, so the router only
    RECOMMENDS a tier (shown in the status line and by `tm route`);
  * real routing happens through the two subagents shipped with the plugin,
    whose `model` field is honoured by Claude Code:
        tokenmaster-ai:tm-scout   (haiku)  read-only search and summarising
        tokenmaster-ai:tm-worker  (sonnet) routine, well-specified edits
  * delegation is suggested only when it is expected to pay off: a subagent
    costs a fresh context, so trivial lookups stay in the main session.

Classification is the deterministic keyword scorer in core/classify.py.
"""
from __future__ import annotations

import glob
import json
import os
import sys

from core import classify

ID = "model-router"
TIERS = ["haiku", "sonnet", "opus"]


def tier_of(model: str | None) -> str | None:
    m = (model or "").lower()
    for t in TIERS:
        if t in m:
            return t
    if "fable" in m or "mythos" in m:
        return "opus"      # treated as the top tier for recommendation purposes
    return None


def recommend(prompt: str, current_model: str | None = None) -> dict:
    res = classify.classify(prompt)
    cur = tier_of(current_model)
    advice = "keep the current model"
    if cur and TIERS.index(res["model"]) < TIERS.index(cur):
        if res["complexity"] == 1:
            advice = "simple lookup: answer directly; for wide read-only searches delegate to tm-scout (haiku)"
        else:
            advice = "routine work: delegate well-specified edits to tm-worker (sonnet), or switch with /model"
    elif cur and TIERS.index(res["model"]) > TIERS.index(cur):
        advice = "complex task: consider /model %s for this piece of work" % res["model"]
    res.update({"current": cur, "advice": advice})
    return res


def on_prompt(ctx) -> None:
    """Record the recommendation for the status line. Injects one short hint,
    at most once per session, when a top-tier session starts wide exploration."""
    route = ctx.state.get("route") or {}
    cur = tier_of(ctx.state.get("model"))
    route["current"] = cur
    ctx.state["route"] = route
    if ctx.cfg.get("mode") == "off" or ctx.state.get("route_hinted") or cur != "opus":
        return
    prompt = str(ctx.payload.get("prompt") or "")
    if ctx.state.get("task") in ("research", "architect") and len(prompt) > 200:
        ctx.state["route_hinted"] = True
        ctx.add_context("[TokenMaster] For broad read-only exploration of the repository, delegate to the "
                        "`tokenmaster-ai:tm-scout` subagent (Haiku) and keep only its conclusions here.", ID)


def models_seen(limit_files: int = 40) -> dict:
    """Models found in local transcripts (the only local evidence of what this
    account can actually use). Read-only."""
    base = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")
    files = sorted(glob.glob(os.path.join(base.split(",")[0], "projects", "*", "*.jsonl")), key=os.path.getmtime)[-limit_files:]
    seen = {}
    for f in files:
        try:
            with open(f, encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    if '"model"' not in line:
                        continue
                    try:
                        m = (json.loads(line).get("message") or {}).get("model")
                    except ValueError:
                        continue
                    if m and not m.startswith("<"):
                        seen[m] = seen.get(m, 0) + 1
        except OSError:
            continue
    return seen


def cli(args, ctx) -> int:
    if args and args[0] == "--models":
        seen = models_seen()
        if not seen:
            print("no models found in local transcripts")
            return 1
        print("models seen in local transcripts (assistant turns):")
        for m, n in sorted(seen.items(), key=lambda kv: -kv[1]):
            print("  %-40s %6d  tier=%s" % (m, n, tier_of(m) or "?"))
        return 0
    if not args:
        r = ctx.state.get("route") or {}
        print("last prompt: recommended tier=%s complexity=%s current=%s task=%s" % (
            r.get("model", "-"), r.get("complexity", "-"), r.get("current") or tier_of(ctx.state.get("model")) or "?",
            ctx.state.get("task") or "-"))
        print('usage: tm route "<task description>" | tm route --models')
        return 0
    res = recommend(" ".join(args), ctx.state.get("model"))
    if "--json" in args:
        print(json.dumps(res))
        return 0
    print("task=%s complexity=%d recommended=%s current=%s" % (res["task"] or "development", res["complexity"],
                                                             res["model"], res["current"] or "?"))
    print("advice: " + res["advice"])
    print("note: recommendation only - hooks cannot switch the session model; subagents tm-scout/tm-worker can.",
          file=sys.stderr)
    return 0
