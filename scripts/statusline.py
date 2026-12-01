#!/usr/bin/env python3
"""TokenMaster status line. Reads the JSON Claude Code passes on stdin, prints
one line. No model calls, no network, no heavy imports.

Example:  TM AUTO | Sonnet 5.5 | CTX 28% | saved ~12.3k (41%) | idx 412 | mem 14 | SEC ON | 5h 23% 7d 9%

It also writes ~/.tokenmaster/statusline/<session>.json (model, real context
percentage, official rate-limit percentages) so the engine can adapt to context
pressure without any API call.

If `statusline.chain` holds the command of a status line that was configured
before TokenMaster, that command is executed with the same stdin and its
output is appended, so the previous status line is preserved.
"""
import json
import os
import sqlite3
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def _k(n):
    n = int(n or 0)
    return "%.1fM" % (n / 1e6) if n >= 1e6 else ("%.1fk" % (n / 1e3) if n >= 1000 else str(n))


def main() -> int:
    raw = b""
    try:
        raw = sys.stdin.buffer.read()
        data = json.loads(raw.decode("utf-8", "replace")) if raw.strip() else {}
    except ValueError:
        data = {}
    try:
        line = render(data)
    except Exception:
        line = "TM"
    chain = ""
    try:
        from core import config
        cmd = config.load().get("statusline", {}).get("chain") or ""
        if cmd:
            r = subprocess.run(cmd, shell=True, input=raw, capture_output=True, timeout=4)
            chain = r.stdout.decode("utf-8", "replace").strip().splitlines()[0] if r.stdout.strip() else ""
    except Exception:
        chain = ""
    out = line + ((" | " + chain) if chain else "")
    sys.stdout.buffer.write(out.encode("utf-8", "replace"))
    return 0


def render(data: dict) -> str:
    from core import config, paths
    ws = data.get("workspace") or {}
    root = paths.find_project_root(ws.get("project_dir") or ws.get("current_dir") or data.get("cwd"))
    cfg = config.load(root)
    session = str(data.get("session_id") or "")
    model = data.get("model") or {}
    model_name = model.get("display_name") or model.get("id") or "" if isinstance(model, dict) else str(model)
    cw = data.get("context_window") or {}
    pct = cw.get("used_percentage")
    limits = data.get("rate_limits") or {}
    five = (limits.get("five_hour") or {}).get("used_percentage")
    seven = (limits.get("seven_day") or {}).get("used_percentage")

    # cache for the engine (real figures, written only from official fields)
    try:
        d = paths.home() / "statusline"
        d.mkdir(parents=True, exist_ok=True)
        rec = json.dumps({"ts": time.time(), "model": model_name, "ctx_pct": pct, "ctx_size": cw.get("context_window_size"),
                          "five_hour": five, "seven_day": seven})
        for name in ([session] if session else []) + ["last"]:
            (d / (name + ".json")).write_text(rec, encoding="utf-8")
    except OSError:
        pass

    mode = str(cfg.get("mode", "auto")).upper()
    seg = {"mode": "TM " + mode, "model": model_name}
    if mode == "OFF":
        return " | ".join(x for x in (seg["mode"], seg["model"]) if x)
    seg["ctx"] = "CTX %d%%" % round(pct) if isinstance(pct, (int, float)) else ""
    db_path = paths.project_dir(root) / "tm.db"
    if db_path.exists():
        try:
            con = sqlite3.connect("file:%s?mode=ro" % str(db_path).replace("\\", "/"), uri=True, timeout=0.5)
            kinds = ("optimize", "duplicate-avoided", "reread-avoided", "outline-first", "retry", "recovery")
            q = "SELECT COALESCE(SUM(orig_tokens),0), COALESCE(SUM(orig_tokens-opt_tokens),0) FROM events WHERE kind IN (%s)" % ",".join("?" * len(kinds))
            args = list(kinds)
            if session:
                q += " AND session=?"
                args.append(session)
            orig, saved = con.execute(q, args).fetchone()
            if saved > 0:
                seg["saved"] = "saved ~%s (%d%%)" % (_k(saved), round(100.0 * saved / orig) if orig else 0)
            files = con.execute("SELECT COUNT(*) FROM files").fetchone()[0]
            mem = con.execute("SELECT COUNT(*) FROM memory").fetchone()[0]
            seg["idx"] = "idx %d" % files if files else ""
            seg["mem"] = "mem %d" % mem if mem else ""
            row = con.execute("SELECT data FROM session_state WHERE session=?", (session,)).fetchone() if session else None
            if row:
                st = json.loads(row[0])
                task = st.get("task")
                if mode == "AUTO" and task and task != "development":
                    seg["mode"] += ":" + task
                rec_model = (st.get("route") or {}).get("model")
                if rec_model and model_name and rec_model not in model_name.lower() and seg["model"]:
                    seg["model"] += " (rec %s)" % rec_model
            con.close()
        except (sqlite3.Error, ValueError):
            pass
    seg["sec"] = "SEC ON"
    lim = []
    if isinstance(five, (int, float)):
        lim.append("5h %d%%" % round(five))
    if isinstance(seven, (int, float)):
        lim.append("7d %d%%" % round(seven))
    seg["limits"] = " ".join(lim)
    order = cfg.get("statusline", {}).get("segments") or ["mode", "model", "ctx", "saved", "idx", "mem", "sec", "limits"]
    return " | ".join(seg[k] for k in order if seg.get(k))


if __name__ == "__main__":
    sys.exit(main())
