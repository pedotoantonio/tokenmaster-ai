"""Module 01 - Intelligent Response Compression.

Injects a short style block ONCE per context (session start and after every
compaction/clear). There is no per-turn reminder: measured public data shows a
terse "voice" alone saves only a few percent, so the rules must stay cheaper
than what they save. The whole block is 60-130 tokens depending on the level.

The guard clause is part of every level and is never removed.
"""
from __future__ import annotations

from core import tokens

ID = "response-compression"

LEVELS = {
    "lite": "Answer first. No preamble, no restating the question, no recap of what you just did.",
    "standard": "Answer first. No preamble, no restating the question, no recap of what you just did. "
                "Prefer short sentences and lists. Show only changed code with minimal context. "
                "Do not narrate between tool calls.",
    "terse": "Answer first; no preamble, recap or hedging. Fragments are fine, one idea per line. "
             "Show only changed code with minimal context. Do not narrate between tool calls.",
    "ultra": "Telegraphic answers: result first, drop articles and connectives where unambiguous, no preamble, "
             "recap or hedging. Changed lines only. No narration between tool calls.",
}
GUARD = ("Never shorten code, commands, paths, exact error text, numbers or negations. Use full detail for security "
         "warnings, irreversible or order-sensitive steps, and whatever the user asks to have explained or documented. "
         "Keep the user's language.")
TASK_NOTES = {
    "debug": "task=debug: give full diagnostic detail; output filters are relaxed.",
    "security": "task=security: give complete findings and evidence; output filters are relaxed.",
    "documentation": "task=documentation: write the requested document in full prose; brevity rules apply only to chat.",
    "architect": "task=architecture: explain trade-offs fully; brevity applies to chatter, not reasoning.",
    "research": "task=research: report findings with sources and caveats in full.",
}


def block(level: str) -> str:
    if level not in LEVELS:
        return ""
    return "[TokenMaster style: %s] %s %s" % (level, LEVELS[level], GUARD)


def on_session_start(ctx) -> None:
    if ctx.payload.get("agent_type"):
        return
    level = ctx.profile.get("response", "off")
    text = block(level)
    if text:
        ctx.add_context(text, ID)
        ctx.state["style"] = level
        ctx.event_log(ID, "inject", level, 0, tokens.estimate(text))


def on_prompt(ctx) -> None:
    """In AUTO, tell the model once when the detected task changes the rules."""
    if ctx.cfg.get("mode") != "auto":
        return
    task, prev = ctx.state.get("task"), ctx.state.get("task_prev")
    if task == prev or ctx.state.get("task_noted") == task:
        return
    note = TASK_NOTES.get(task)
    ctx.state["task_noted"] = task
    if note:
        ctx.add_context("[TokenMaster] " + note, ID)
    elif prev in TASK_NOTES:
        ctx.add_context("[TokenMaster] task=%s: normal brevity rules apply again." % (task or "development"), ID)


def cli(args, ctx) -> int:
    level = args[0] if args else ctx.profile.get("response", "off")
    text = block(level)
    print("level: %s (~%d tokens est.)" % (level, tokens.estimate(text)))
    print(text or "(no style rules injected at this level)")
    return 0
