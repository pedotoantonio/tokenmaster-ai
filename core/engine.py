"""TokenMaster Core - the orchestrator.

One hook invocation = one `handle()` call. The engine
  1. builds a context (config, effective profile, per-session state, database),
  2. keeps the shared bookkeeping every module relies on (context epoch,
     mutation sequence, turn counter),
  3. dispatches to the enabled modules subscribed to the event, in priority
     order, inside a time budget,
  4. merges their outputs into the single JSON document Claude Code expects.

Coordination rules enforced here, not in the modules:
  * fail-open: any error means "no optimization", never a broken tool call;
  * one decision per tool call (first deny wins, later modules are skipped);
  * one transformation per content (a tool output is rewritten at most once);
  * injected context has a hard character budget per event;
  * the guardian runs first and can veto everything.
"""
from __future__ import annotations

import json
import os
import time

from . import config, db, log, paths, registry, shell, tokens

HANDLERS = {
    "SessionStart": "on_session_start",
    "UserPromptSubmit": "on_prompt",
    "PreToolUse": "pre_tool",
    "PostToolUse": "post_tool",
    "PostToolUseFailure": "post_tool_failure",
    "PreCompact": "pre_compact",
    "Stop": "on_stop",
    "SessionEnd": "on_session_end",
}
MUTATING_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
CONTEXT_BUDGET_CHARS = {"SessionStart": 2400, "UserPromptSubmit": 600, "PreToolUse": 1800, "PostToolUse": 600}


class Context:
    def __init__(self, event: str, payload: dict | None = None, root=None):
        self.event = event
        self.payload = payload or {}
        self.t0 = time.perf_counter()
        cwd = os.environ.get("CLAUDE_PROJECT_DIR") or self.payload.get("cwd")
        self.root = paths.find_project_root(root or cwd)
        self.cfg = config.load(self.root)
        log.configure(self.cfg)
        self.session = str(self.payload.get("session_id") or "")
        self.con = db.connect(self.root)
        self.state = db.get_state(self.con, self.session) if self.session else {}
        self._state_before = json.dumps(self.state, sort_keys=True)
        for k, v in (("epoch", 0), ("mut_seq", 0), ("turn", 0), ("task", None)):
            self.state.setdefault(k, v)
        self.profile = _effective_profile(self)
        self.tool = self.payload.get("tool_name") or ""
        self.tool_input = self.payload.get("tool_input") or {}
        self._context = []
        self.decision = None          # (kind, reason, module)
        self.new_output = None        # replacement tool output text
        self.transformed_by = None
        self.compact_instructions = []
        self.stop = False
        self.persist_state = True

    # ---- helpers for modules -------------------------------------------------
    def elapsed_ms(self) -> float:
        return (time.perf_counter() - self.t0) * 1000.0

    def guardian(self):
        return registry.load("security-guardian")

    def veto(self, optimization: str):
        try:
            return self.guardian().veto(optimization, self)
        except Exception as exc:  # a failing guardian must fail closed for optimizations
            return "guardian error: %s" % exc

    def add_context(self, text: str, module: str) -> None:
        if text and text.strip():
            self._context.append((module, text.strip()))

    def deny_once(self, reason: str, module: str) -> None:
        """Refuse this tool call with an explanation. Callers guarantee that the
        same call is allowed when repeated (advise once, never block twice)."""
        if self.decision is None:
            self.decision = ("deny", reason, module)
            self.stop = True

    def output_text(self):
        """Text of the tool output for tools whose output we may rewrite."""
        resp = self.payload.get("tool_response")
        if isinstance(resp, str):
            return resp
        if isinstance(resp, dict) and isinstance(resp.get("stdout"), str):
            return resp["stdout"]
        return None

    def replace_output(self, text: str, module: str) -> bool:
        if self.transformed_by is not None:
            return False
        self.new_output = text
        self.transformed_by = module
        return True

    def event_log(self, module, kind, family="", orig=0, opt=0, ms=0.0, meta=None):
        try:
            db.log_event(self.con, self.session, module, kind, family, orig, opt, ms, meta)
        except Exception as exc:
            log.write("warn", "event log failed: %s" % exc)

    # ---- result --------------------------------------------------------------
    def result(self):
        ev = self.event
        if ev == "PreCompact":
            text = "\n".join(self.compact_instructions).strip()
            return text[:9000] or None
        hso = {"hookEventName": ev}
        budget = CONTEXT_BUDGET_CHARS.get(ev, 0)
        if self._context and budget:
            parts, used = [], 0
            for _, text in self._context:
                if used + len(text) > budget:
                    text = text[: max(0, budget - used)]
                if text:
                    parts.append(text)
                    used += len(text) + 1
            if parts:
                hso["additionalContext"] = "\n".join(parts)
        if ev == "PreToolUse" and self.decision:
            hso["permissionDecision"] = "deny"
            hso["permissionDecisionReason"] = self.decision[1]
        if ev == "PostToolUse" and self.new_output is not None:
            resp = self.payload.get("tool_response")
            if isinstance(resp, dict):
                new = dict(resp)
                new["stdout"] = self.new_output
                hso["updatedToolOutput"] = new
            else:
                hso["updatedToolOutput"] = self.new_output
        if len(hso) == 1:
            return None
        return {"hookSpecificOutput": hso}

    def close(self):
        try:
            # write only when something changed: most hook calls then touch no database page
            if self.session and self.persist_state and json.dumps(self.state, sort_keys=True) != self._state_before:
                db.set_state(self.con, self.session, self.state)
            self.con.close()
        except Exception:
            pass


def _effective_profile(ctx: Context) -> dict:
    """Profile for the current task, tightened when the context window is
    filling up (AUTO only; real figure from the status line cache if present)."""
    prof = config.profile(ctx.cfg, ctx.state.get("task"))
    if prof.get("mode") == "auto":
        pct = _context_pct(ctx.session)
        if pct is not None:
            prof["ctx_pct"] = pct
            if pct >= 70 and prof["name"] not in ("debug", "security"):
                prof["max_lines"] = max(40, int(prof.get("max_lines", 200) * 0.6))
                if prof.get("large_file_lines"):
                    prof["large_file_lines"] = max(300, int(prof["large_file_lines"] * 0.6))
                prof["pressure"] = True
    return prof


def _context_pct(session: str):
    try:
        data = json.loads((paths.home() / "statusline" / ("%s.json" % session)).read_text(encoding="utf-8"))
        if time.time() - float(data.get("ts", 0)) < 1800 and data.get("ctx_pct") is not None:
            return float(data["ctx_pct"])
    except (OSError, ValueError, TypeError):
        pass
    return None


def _bookkeeping(ctx: Context) -> None:
    st, ev, p = ctx.state, ctx.event, ctx.payload
    if ev == "SessionStart":
        src = p.get("source") or "startup"
        st["source"] = src
        if src == "startup":
            log.prune(ctx.cfg)               # apply logging.retention_days
        st.setdefault("started", time.time())
        if src in ("compact", "clear"):
            st["epoch"] = st.get("epoch", 0) + 1
        model = p.get("model")
        if model:
            st["model"] = model if isinstance(model, str) else (model.get("id") or model.get("display_name"))
    elif ev == "UserPromptSubmit":
        st["turn"] = st.get("turn", 0) + 1
        from . import classify
        res = classify.classify(str(p.get("prompt") or ""))
        st["task_prev"] = st.get("task")
        if res["task"]:
            st["task"] = res["task"]
        st["route"] = {"model": res["model"], "complexity": res["complexity"]}
        ctx.profile = _effective_profile(ctx)
    elif ev == "PostToolUse":
        tool = ctx.tool
        if tool in MUTATING_TOOLS:
            st["mut_seq"] = st.get("mut_seq", 0) + 1
        elif tool == "Bash" and not shell.is_readonly(str(ctx.tool_input.get("command") or "")):
            st["mut_seq"] = st.get("mut_seq", 0) + 1


def handle(event: str, payload: dict | None):
    """Entry point for hooks. Returns a dict (JSON), a str (plain stdout) or None."""
    if event not in HANDLERS:
        return None
    ctx = None
    try:
        ctx = Context(event, payload)
        if ctx.cfg.get("mode") == "off":
            return None
        _bookkeeping(ctx)
        budget = float(ctx.cfg.get("hooks", {}).get("time_budget_ms", 1500))
        handler = HANDLERS[event]
        for mid in registry.for_event(event, ctx.cfg, ctx.tool):
            if ctx.stop:
                break
            if ctx.elapsed_ms() > budget and event != "SessionStart":
                log.write("warn", "%s: time budget exceeded before %s" % (event, mid))
                break
            try:
                fn = getattr(registry.load(mid), handler, None)
                if fn:
                    fn(ctx)
            except Exception:
                import traceback
                log.write("error", "%s/%s failed: %s" % (event, mid, traceback.format_exc()[-1500:]))
        return ctx.result()
    except Exception:
        import traceback
        log.write("error", "%s failed: %s" % (event, traceback.format_exc()[-1500:]))
        return None
    finally:
        if ctx is not None:
            ctx.close()


def cli_context(root=None) -> Context:
    """Context for CLI commands: bound to the most recently active session."""
    ctx = Context("CLI", {}, root=root or os.getcwd())
    ctx.persist_state = False
    row = ctx.con.execute("SELECT session, data FROM session_state WHERE session!='' "
                          "ORDER BY updated DESC LIMIT 1").fetchone()
    if row:
        ctx.session = row[0]
        try:
            ctx.state = json.loads(row[1])
        except ValueError:
            pass
        for k, v in (("epoch", 0), ("mut_seq", 0), ("turn", 0), ("task", None)):
            ctx.state.setdefault(k, v)
        ctx.profile = _effective_profile(ctx)
    return ctx


__all__ = ["Context", "handle", "cli_context", "tokens"]
