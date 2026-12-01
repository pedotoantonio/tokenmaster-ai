"""Module 12 - Token Analytics Engine.

Three kinds of figures, never mixed:

  REAL        token usage written by Claude Code in the session transcripts
              (`message.usage` of assistant turns: input, output, cache write,
              cache read), de-duplicated by message id + request id.
  ESTIMATED   tokens TokenMaster kept out of the context: for each optimization
              (original size - delivered size), minus what was later recovered.
              Sizes are converted with ~4 characters per token.
  N/A         anything Claude Code does not expose locally (for example the
              exact share of the subscription quota a session consumed).

A token saved is not the same as a quota percentage saved: plan limits weigh
models and cache reads differently and are computed server-side.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path

from core import db, paths, tokens

ID = "token-analytics"
_FIELDS = ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")


def _config_dirs() -> list:
    env = os.environ.get("CLAUDE_CONFIG_DIR")
    dirs = [Path(p) for p in env.split(",") if p.strip()] if env else [Path.home() / ".claude", Path.home() / ".config" / "claude"]
    return [d for d in dirs if (d / "projects").is_dir()]


def transcripts(root: Path) -> list:
    """Transcript files of the project (Claude Code encodes the project path by
    replacing every non-alphanumeric character with '-')."""
    enc = re.sub(r"[^A-Za-z0-9]", "-", str(root))
    out = []
    for d in _config_dirs():
        base = d / "projects"
        for cand in (base / enc,):
            if cand.is_dir():
                out.extend(str(p) for p in cand.glob("*.jsonl"))
        if not out:  # case-insensitive match (Windows drive letters)
            for p in base.iterdir():
                if p.is_dir() and p.name.lower() == enc.lower():
                    out.extend(str(x) for x in p.glob("*.jsonl"))
    return sorted(out)


def parse_transcript(path: str) -> dict:
    """{'models': {model: {field: n, 'turns': n}}, 'days': {date: {...}}, 'tools': n, 'first': ts, 'last': ts}"""
    models, days, by_key = {}, {}, {}
    tools, first, last, anon = 0, None, None, 0
    try:
        fh = open(path, encoding="utf-8", errors="replace")
    except OSError:
        return {"models": {}, "days": {}, "tools": 0, "first": None, "last": None}
    with fh:
        for line in fh:
            if '"usage"' not in line:
                continue
            try:
                d = json.loads(line)
            except ValueError:
                continue
            msg = d.get("message")
            if d.get("type") != "assistant" or not isinstance(msg, dict) or not isinstance(msg.get("usage"), dict):
                continue
            model = str(msg.get("model") or "unknown")
            if model.startswith("<"):
                continue
            content = msg.get("content") if isinstance(msg.get("content"), list) else []
            tools += sum(1 for c in content if isinstance(c, dict) and c.get("type") == "tool_use")
            key = (msg.get("id"), d.get("requestId"))
            if key == (None, None):
                anon += 1
                key = ("anon", anon)
            # one API response is written as several lines (one per content block)
            # that repeat the usage object; the last one carries the final counts
            by_key[key] = (model, str(d.get("timestamp") or ""), msg["usage"])
    for model, ts, u in by_key.values():
        day = ts[:10]
        m = models.setdefault(model, dict.fromkeys(_FIELDS + ("turns",), 0))
        dd = days.setdefault(day, dict.fromkeys(_FIELDS + ("turns",), 0))
        for f in _FIELDS:
            v = int(u.get(f) or 0)
            m[f] += v
            dd[f] += v
        m["turns"] += 1
        dd["turns"] += 1
        if ts:
            first = ts if first is None or ts < first else first
            last = ts if last is None or ts > last else last
    return {"models": models, "days": days, "tools": tools, "first": first, "last": last}


def real_usage(con, root: Path, days: int = 30) -> dict:
    """Aggregate REAL usage for the project; per-file results are cached by
    (mtime, size) so unchanged transcripts are not parsed again."""
    cutoff = time.time() - days * 86400
    cutoff_day = time.strftime("%Y-%m-%d", time.gmtime(cutoff))
    agg = {"models": {}, "days": {}, "sessions": 0, "tools": 0, "available": False}
    for f in transcripts(root):
        try:
            st = os.stat(f)
        except OSError:
            continue
        if st.st_mtime < cutoff:
            continue
        row = con.execute("SELECT mtime, size, data FROM usage_cache WHERE transcript=?", (f,)).fetchone()
        if row and abs(row["mtime"] - st.st_mtime) < 1e-6 and row["size"] == st.st_size:
            data = json.loads(row["data"])
        else:
            data = parse_transcript(f)
            con.execute("INSERT INTO usage_cache(transcript,mtime,size,data) VALUES(?,?,?,?) ON CONFLICT(transcript) DO UPDATE "
                        "SET mtime=excluded.mtime, size=excluded.size, data=excluded.data",
                        (f, st.st_mtime, st.st_size, json.dumps(data, separators=(",", ":"))))
        if not data["models"]:
            continue
        agg["available"] = True
        agg["sessions"] += 1
        agg["tools"] += data.get("tools", 0)
        for model, vals in data["models"].items():
            m = agg["models"].setdefault(model, dict.fromkeys(_FIELDS + ("turns",), 0))
            for k in m:
                m[k] += vals.get(k, 0)
        for day, vals in data["days"].items():
            if day < cutoff_day:
                continue
            dd = agg["days"].setdefault(day, dict.fromkeys(_FIELDS + ("turns",), 0))
            for k in dd:
                dd[k] += vals.get(k, 0)
    agg["total"] = {k: sum(m[k] for m in agg["models"].values()) for k in _FIELDS + ("turns",)}
    return agg


_SAVING_KINDS = ("optimize", "duplicate-avoided", "reread-avoided", "outline-first", "retry", "recovery")


def savings(con, days: int = 30, session: str | None = None) -> dict:
    """ESTIMATED savings from the events table. 'retry'/'recovery' events carry
    the tokens that came back into the context and are subtracted."""
    cutoff = time.time() - days * 86400
    where, args = "ts>=? AND kind IN (%s)" % ",".join("?" * len(_SAVING_KINDS)), [cutoff] + list(_SAVING_KINDS)
    if session:
        where += " AND session=?"
        args.append(session)
    out = {"modules": {}, "families": {}, "days": {}, "orig": 0, "delivered": 0, "saved": 0, "events": 0, "overhead_ms": 0.0}
    for r in con.execute("SELECT module, kind, family, orig_tokens, opt_tokens, ms, ts FROM events WHERE " + where, args):
        saved = r["orig_tokens"] - r["opt_tokens"]
        day = time.strftime("%Y-%m-%d", time.localtime(r["ts"]))
        for bucket, key in ((out["modules"], r["module"]), (out["families"], "%s/%s" % (r["module"], r["family"] or "-")), (out["days"], day)):
            b = bucket.setdefault(key, {"orig": 0, "saved": 0, "events": 0, "ms": 0.0})
            b["orig"] += r["orig_tokens"]
            b["saved"] += saved
            b["events"] += 1 if r["kind"] not in ("retry", "recovery") else 0
            b["ms"] += r["ms"] or 0
        out["orig"] += r["orig_tokens"]
        out["saved"] += saved
        out["events"] += 1 if r["kind"] not in ("retry", "recovery") else 0
        out["overhead_ms"] += r["ms"] or 0
    out["delivered"] = out["orig"] - out["saved"]
    out["pct_of_processed"] = tokens.pct(out["saved"], out["orig"])
    inj = con.execute("SELECT COALESCE(SUM(opt_tokens),0) FROM events WHERE ts>=? AND kind IN ('inject','resume')", (cutoff,)).fetchone()[0]
    out["injected"] = int(inj)          # tokens TokenMaster itself added to the context
    out["net_saved"] = out["saved"] - out["injected"]
    return out


def counters(con, days: int = 30) -> dict:
    cutoff = time.time() - days * 86400
    rows = con.execute("SELECT kind, COUNT(*) FROM events WHERE ts>=? GROUP BY kind", (cutoff,)).fetchall()
    return {r[0]: r[1] for r in rows}


def overview(ctx, days: int = 30) -> dict:
    real = real_usage(ctx.con, ctx.root, days)
    est = savings(ctx.con, days)
    ctx_in = real["total"]["input_tokens"] + real["total"]["cache_creation_input_tokens"] if real["available"] else None
    return {"project": str(ctx.root), "days": days, "real": real, "estimated": est, "counters": counters(ctx.con, days),
            "notes": ["REAL figures come from transcript usage fields.",
                      "ESTIMATED savings use ~4 chars/token and are not a guaranteed quota reduction.",
                      "Quota share per plan is not exposed locally: N/A."],
            "fresh_input_real": ctx_in}


def _k(n) -> str:
    n = int(n or 0)
    return "%.1fM" % (n / 1e6) if n >= 1e6 else ("%.1fk" % (n / 1e3) if n >= 1000 else str(n))


def render_text(ov: dict) -> str:
    real, est = ov["real"], ov["estimated"]
    L = ["TokenMaster stats - last %d days - %s" % (ov["days"], ov["project"]), ""]
    L.append("REAL usage (from transcripts)")
    if real["available"]:
        t = real["total"]
        L.append("  sessions %d | assistant turns %d | tool calls %d" % (real["sessions"], t["turns"], real["tools"]))
        L.append("  input %s | output %s | cache write %s | cache read %s" % (
            _k(t["input_tokens"]), _k(t["output_tokens"]), _k(t["cache_creation_input_tokens"]), _k(t["cache_read_input_tokens"])))
        for model, m in sorted(real["models"].items(), key=lambda kv: -kv[1]["output_tokens"]):
            L.append("  %-32s in %s out %s cache-w %s cache-r %s turns %d" % (
                model[:32], _k(m["input_tokens"]), _k(m["output_tokens"]), _k(m["cache_creation_input_tokens"]),
                _k(m["cache_read_input_tokens"]), m["turns"]))
    else:
        L.append("  not available (no transcripts found for this project in the period)")
    L += ["", "ESTIMATED savings (TokenMaster optimizations, ~4 chars/token)"]
    if est["events"]:
        L.append("  kept out of context: ~%s tokens over %d optimizations (%.1f%% of the content processed)" % (
            _k(est["saved"]), est["events"], est["pct_of_processed"]))
        L.append("  added by TokenMaster (style/resume/digests): ~%s tokens -> net ~%s" % (_k(est["injected"]), _k(est["net_saved"])))
        L.append("  filter time: %.0f ms total" % est["overhead_ms"])
        for mod, b in sorted(est["modules"].items(), key=lambda kv: -kv[1]["saved"]):
            L.append("  %-26s ~%s saved in %d events (%.1f%%)" % (mod, _k(b["saved"]), b["events"], tokens.pct(b["saved"], b["orig"])))
    else:
        L.append("  no optimizations recorded yet")
    L += ["", "NOT AVAILABLE locally: share of subscription limits consumed (see /usage or the status line)."]
    return "\n".join(L)


def render_markdown(ov: dict) -> str:
    real, est = ov["real"], ov["estimated"]
    L = ["# TokenMaster report", "", "- Project: `%s`" % ov["project"], "- Period: last %d days" % ov["days"],
         "- Generated: %s" % time.strftime("%Y-%m-%d %H:%M"), "", "## Real usage (transcripts)", ""]
    if real["available"]:
        L += ["| Model | Input | Output | Cache write | Cache read | Turns |", "|---|---:|---:|---:|---:|---:|"]
        for model, m in sorted(real["models"].items(), key=lambda kv: -kv[1]["output_tokens"]):
            L.append("| %s | %d | %d | %d | %d | %d |" % (model, m["input_tokens"], m["output_tokens"],
                     m["cache_creation_input_tokens"], m["cache_read_input_tokens"], m["turns"]))
        L += ["", "Sessions: %d. Tool calls: %d." % (real["sessions"], real["tools"])]
    else:
        L.append("Not available for this period.")
    L += ["", "## Estimated savings (~4 chars/token)", ""]
    if est["events"]:
        L += ["| Module | Processed | Saved | Saved % | Events |", "|---|---:|---:|---:|---:|"]
        for mod, b in sorted(est["modules"].items(), key=lambda kv: -kv[1]["saved"]):
            L.append("| %s | %d | %d | %.1f | %d |" % (mod, b["orig"], b["saved"], tokens.pct(b["saved"], b["orig"]), b["events"]))
        L += ["", "Total kept out of context: **~%d tokens** (%.1f%% of processed content). Added by TokenMaster: ~%d. Net: ~%d."
              % (est["saved"], est["pct_of_processed"], est["injected"], est["net_saved"])]
    else:
        L.append("No optimizations recorded yet.")
    L += ["", "## Not available", "", "The share of subscription limits consumed is computed server-side and is not exposed "
          "locally. Estimated token savings are not a guaranteed reduction of quota usage."]
    return "\n".join(L)


def cli(args, ctx) -> int:
    days, fmt, out = 30, "text", None
    it = iter(args)
    sub = "stats"
    for a in it:
        if a in ("stats", "report"):
            sub = a
        elif a.startswith("--days"):
            days = int(a.split("=", 1)[1]) if "=" in a else int(next(it, "30"))
        elif a == "--json":
            fmt = "json"
        elif a.startswith("--format"):
            fmt = a.split("=", 1)[1] if "=" in a else next(it, "md")
        elif a in ("-o", "--output"):
            out = next(it, None)
    ov = overview(ctx, days)
    if sub == "report" and fmt == "text":
        fmt = "md"
    text = json.dumps(ov, indent=2) if fmt == "json" else (render_markdown(ov) if fmt in ("md", "markdown") else render_text(ov))
    if out:
        Path(out).write_text(text, encoding="utf-8")
        print("report written to %s" % out)
    else:
        sys.stdout.write(text + "\n")
    return 0
