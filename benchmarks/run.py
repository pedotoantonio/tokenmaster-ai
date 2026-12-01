#!/usr/bin/env python3
"""Offline, deterministic benchmark. No API calls, no network, no cost.

What it measures (and what it does not)
  A  terminal filters on the synthetic corpus, per mode: estimated tokens
     before/after, filter time, and a QUALITY GATE (every `must_keep` line of
     every case must survive). A mode that fails the gate is reported FAILED.
  B  hook overhead: wall-clock time of a real hook process, end to end.
  C  a scripted workload (reads, repeated reads, searches, edits) replayed
     through the real hooks: tokens entering the context with and without
     TokenMaster. It is a model of a session, not a recording of one.
  D  fixed cost: tokens TokenMaster injects at session start, per mode.
  E  index: build time and outline-vs-full-read size for a large file.

NOT measured here: real Claude sessions (they consume the subscription quota;
use benchmarks/live.py with explicit consent) and third-party tools (Caveman,
RTK, Context Mode are not installed; their published figures are quoted as
vendor-reported and were not reproduced).

All token figures are ESTIMATES (~4 characters per token).
"""
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for p in (ROOT, os.path.dirname(os.path.abspath(__file__))):
    if p not in sys.path:
        sys.path.insert(0, p)

import corpus  # noqa: E402
from core import config, engine, registry, tokens  # noqa: E402

MODES = ["lite", "auto", "balanced", "eco", "aggressive", "maximum", "debug", "security"]
VENDOR_REPORTED = [
    {"tool": "Caveman", "claim": "terse voice ~3% shorter than a plain 'answer concisely' baseline; ruleset ~1,160 input tokens",
     "source": "project README/benchmarks (author-reported)"},
    {"tool": "RTK", "claim": "60-90% of Bash output bytes on supported commands (bytes/4 estimate)", "source": "project docs (author-reported)"},
    {"tool": "Context Mode", "claim": "median 99.4% of output bytes on rows >= 10 KB; +2.2% total cost on six short tasks (issue #1426)",
     "source": "project benchmark and issue tracker (author-reported)"},
]


def bench_filters() -> dict:
    g = registry.load("security-guardian")
    t = registry.load("terminal-optimizer")
    profiles = config.mode_profiles()
    cases = corpus.all_cases()
    out = {}
    for mode in MODES:
        prof = profiles[mode]
        rows, o_tot, n_tot, ms_tot, failed = [], 0, 0, 0.0, []
        for c in cases:
            t0 = time.perf_counter()
            new, meta = t.optimize_text(c["text"], c["command"], int(prof["terminal"]), int(prof["max_lines"]), g)
            ms = (time.perf_counter() - t0) * 1000
            o, n = tokens.estimate(c["text"]), tokens.estimate(new)
            # same rule as the hook: replace only when it is worth it
            if not ((o - n) >= 60 and n <= o * 0.9) or len(c["text"]) < 1200:
                new, n = c["text"], o
            else:
                n += 22                                             # footer with the recovery pointer
            missing = [m for m in c["must_keep"] if m not in new]
            if missing:
                failed.append({"case": c["name"], "missing": missing})
            rows.append({"case": c["name"], "family": meta["family"], "orig": o, "opt": n, "saved_pct": tokens.pct(o - n, o), "ms": round(ms, 2)})
            o_tot, n_tot, ms_tot = o_tot + o, n_tot + n, ms_tot + ms
        out[mode] = {"orig": o_tot, "opt": n_tot, "saved_pct": tokens.pct(o_tot - n_tot, o_tot), "filter_ms": round(ms_tot, 1),
                     "quality_gate": "PASS" if not failed else "FAILED", "failed": failed, "cases": rows}
    return out


def bench_hook_overhead(n: int = 12) -> dict:
    tmp = tempfile.mkdtemp(prefix="tm-bench-")
    env = dict(os.environ, TOKENMASTER_HOME=os.path.join(tmp, "home"), TOKENMASTER_NO_BACKGROUND="1")
    env.pop("TOKENMASTER_DISABLE", None)
    env.pop("TOKENMASTER_MODE", None)
    hook = os.path.join(ROOT, "scripts", "hook.py")
    res = {}
    try:
        samples = {
            "PreToolUse (Read)": ("PreToolUse", {"tool_name": "Read", "tool_input": {"file_path": hook}}),
            "PostToolUse (small Bash output)": ("PostToolUse", {"tool_name": "Bash", "tool_input": {"command": "git status"},
                                                               "tool_response": {"stdout": "On branch main\n"}}),
            "PostToolUse (large Bash output)": ("PostToolUse", {"tool_name": "Bash", "tool_input": {"command": "pip install -r r.txt"},
                                                               "tool_response": {"stdout": corpus.pip_install()["text"]}}),
            "UserPromptSubmit": ("UserPromptSubmit", {"prompt": "add a unit test for the parser"}),
        }
        base = subprocess.run([sys.executable, "-c", "pass"], capture_output=True)
        t0 = time.perf_counter()
        for _ in range(n):
            subprocess.run([sys.executable, "-c", "pass"], capture_output=True)
        interp = (time.perf_counter() - t0) * 1000 / n
        for name, (event, payload) in samples.items():
            payload.update({"session_id": "bench", "cwd": tmp})
            data = json.dumps(payload).encode()
            times = []
            for _ in range(n):
                t0 = time.perf_counter()
                subprocess.run([sys.executable, hook, event], input=data, capture_output=True, env=env, timeout=60)
                times.append((time.perf_counter() - t0) * 1000)
            res[name] = {"median_ms": round(statistics.median(times), 1), "max_ms": round(max(times), 1)}
        res["python interpreter start (reference)"] = {"median_ms": round(interp, 1), "max_ms": round(interp, 1)}
        del base
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return res


def _make_project(root: str) -> dict:
    os.makedirs(os.path.join(root, ".git"))
    files = {}
    for m in range(12):
        body = ['"""Module %d."""' % m, "import os", ""]
        for f in range(40 if m else 260):                       # mod0 is a very large file
            body += ["def handler_%d_%d(request, context=None):" % (m, f), '    """Handle case %d."""' % f,
                     "    value = compute(request, %d)" % f, "    if value is None:", "        raise ValueError('bad input %d')" % f,
                     "    return {'status': 'ok', 'value': value, 'case': %d}" % f, ""]
        path = os.path.join(root, "src", "mod%d.py" % m)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("\n".join(body))
        files[path] = "\n".join(body)
    return files


def bench_workload() -> dict:
    """Replay a scripted session through the real hooks, in an isolated home."""
    tmp = tempfile.mkdtemp(prefix="tm-bench-")
    saved_env = {k: os.environ.get(k) for k in ("TOKENMASTER_HOME", "CLAUDE_PROJECT_DIR", "TOKENMASTER_MODE", "TOKENMASTER_NO_BACKGROUND")}
    results = {}
    try:
        for mode in ("auto", "eco"):
            home, proj = os.path.join(tmp, "home-" + mode), os.path.join(tmp, "proj-" + mode)
            os.environ.update({"TOKENMASTER_HOME": home, "CLAUDE_PROJECT_DIR": proj, "TOKENMASTER_NO_BACKGROUND": "1"})
            os.environ.pop("TOKENMASTER_MODE", None)
            files = _make_project(proj)
            config.set_value("mode", mode)
            paths_ = sorted(files)
            big, small = paths_[0], paths_[1:]
            grep_out = "\n".join("src/mod%d.py:%d:    raise ValueError('bad input %d')" % (i % 12, 5 + i * 7, i) for i in range(120))
            cases = {c["name"]: c for c in corpus.all_cases()}
            S = "bench-" + mode

            def hook(event, **p):
                p.update({"session_id": S, "cwd": proj})
                return engine.handle(event, p)

            base = with_tm = 0
            counts = {"denied": 0, "replaced": 0, "calls": 0}
            sess = hook("SessionStart", source="startup")
            with_tm += tokens.estimate(((sess or {}).get("hookSpecificOutput") or {}).get("additionalContext", ""))
            hook("UserPromptSubmit", prompt="Add input validation to the order handlers and keep the tests green")

            def read(path, offset=None, limit=None):
                nonlocal base, with_tm
                counts["calls"] += 1
                ti = {"file_path": path}
                text = files[path]
                lines = text.split("\n")
                if offset:
                    ti.update({"offset": offset, "limit": limit})
                    text = "\n".join(lines[offset - 1:offset - 1 + limit])
                base += tokens.estimate(text)
                pre = hook("PreToolUse", tool_name="Read", tool_input=ti)
                h = (pre or {}).get("hookSpecificOutput") or {}
                if h.get("permissionDecision") == "deny":
                    counts["denied"] += 1
                    with_tm += tokens.estimate(h["permissionDecisionReason"])
                    return False
                with_tm += tokens.estimate(text)
                hook("PostToolUse", tool_name="Read", tool_input=ti, tool_response={"type": "text", "file": {
                    "filePath": path, "numLines": len(text.split("\n")), "startLine": offset or 1, "totalLines": len(lines)}})
                return True

            def tool(name, ti, output):
                nonlocal base, with_tm
                counts["calls"] += 1
                base += tokens.estimate(output)
                pre = hook("PreToolUse", tool_name=name, tool_input=ti)
                h = (pre or {}).get("hookSpecificOutput") or {}
                if h.get("permissionDecision") == "deny":
                    counts["denied"] += 1
                    with_tm += tokens.estimate(h["permissionDecisionReason"])
                    return
                post = hook("PostToolUse", tool_name=name, tool_input=ti, tool_response={"stdout": output} if name == "Bash" else output)
                new = ((post or {}).get("hookSpecificOutput") or {}).get("updatedToolOutput")
                if new is not None:
                    counts["replaced"] += 1
                    output = new["stdout"] if isinstance(new, dict) else new
                with_tm += tokens.estimate(output)

            # --- the scripted session ------------------------------------------------
            tool("Grep", {"pattern": "raise ValueError"}, grep_out)
            for p in small[:5]:
                read(p)
            if not read(big):                      # outline first -> the model reads two ranges instead
                read(big, 1, 60)
                read(big, 900, 60)
            tool("Bash", {"command": "pip install -r requirements.txt"}, cases["pip install"]["text"])
            tool("Bash", {"command": "python -m pytest -v"}, cases["pytest (all pass, verbose)"]["text"])
            read(small[0])                         # habit: re-read an unchanged file
            read(small[1])
            tool("Grep", {"pattern": "raise ValueError"}, grep_out)      # identical search, nothing changed
            hook("PostToolUse", tool_name="Edit", tool_input={"file_path": small[0]}, tool_response={})
            files[small[0]] += "\n# edited\n"
            with open(small[0], "a", encoding="utf-8") as fh:
                fh.write("\n# edited\n")
            read(small[0])                         # changed: must go through
            tool("Bash", {"command": "pytest"}, cases["pytest (failures)"]["text"])
            tool("Bash", {"command": "git diff"}, cases["git diff (content, must stay verbatim)"]["text"])
            tool("Bash", {"command": "npm install"}, cases["npm install"]["text"])
            tool("Bash", {"command": "docker build -t shop:dev ."}, cases["docker build (error)"]["text"])
            tool("Bash", {"command": "kubectl logs deploy/api --since=15m"}, cases["application log (kubectl logs)"]["text"])
            results[mode] = {"tool_output_tokens_without": base, "context_tokens_with": with_tm,
                             "saved_pct": tokens.pct(base - with_tm, base), **counts}
    finally:
        for k, v in saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(tmp, ignore_errors=True)
    return results


def bench_fixed_cost() -> dict:
    rc = registry.load("response-compression")
    out = {}
    for mode, prof in config.mode_profiles().items():
        out[mode] = tokens.estimate(rc.block(prof.get("response", "off")))
    return out


def bench_index() -> dict:
    tmp = tempfile.mkdtemp(prefix="tm-bench-")
    saved = {k: os.environ.get(k) for k in ("TOKENMASTER_HOME", "CLAUDE_PROJECT_DIR")}
    try:
        proj = os.path.join(tmp, "proj")
        os.environ.update({"TOKENMASTER_HOME": os.path.join(tmp, "home"), "CLAUDE_PROJECT_DIR": proj})
        files = _make_project(proj)
        ctx = engine.cli_context(proj)
        ci = registry.load("codebase-intelligence")
        t0 = time.perf_counter()
        stats = ci.indexer().build(ctx.con, ctx.root, ctx.cfg, ctx.guardian())
        first = (time.perf_counter() - t0) * 1000
        t0 = time.perf_counter()
        ci.indexer().build(ctx.con, ctx.root, ctx.cfg, ctx.guardian())
        second = (time.perf_counter() - t0) * 1000
        big = sorted(files)[0]
        outline = ci.format_outline(ci.outline(ctx, big, limit=50))
        syms = ctx.con.execute("SELECT COUNT(*) FROM symbols").fetchone()[0]
        ctx.close()
        return {"files": stats["files"], "symbols": syms, "first_build_ms": round(first, 1), "incremental_ms": round(second, 1),
                "large_file_tokens": tokens.estimate(files[big]), "outline_tokens": tokens.estimate(outline),
                "range_read_tokens": tokens.estimate("\n".join(files[big].split("\n")[:60]))}
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(tmp, ignore_errors=True)


def render(res: dict) -> str:
    L = ["TokenMaster AI offline benchmark  (estimates, ~4 chars/token; no API calls)", "",
         "A. Terminal filters on the synthetic corpus (%d cases)" % len(corpus.CASES),
         "   %-11s %9s %9s %8s %9s  %s" % ("mode", "before", "after", "saved", "filter ms", "quality gate")]
    for mode, r in res["filters"].items():
        L.append("   %-11s %9d %9d %7.1f%% %9.1f  %s" % (mode, r["orig"], r["opt"], r["saved_pct"], r["filter_ms"], r["quality_gate"]))
    L += ["", "   per case, mode auto:"]
    for c in res["filters"]["auto"]["cases"]:
        L.append("   %-42s %-12s %7d -> %6d  %5.1f%%" % (c["case"][:42], c["family"], c["orig"], c["opt"], c["saved_pct"]))
    L += ["", "B. Hook overhead (real process, median of %d runs)" % res["runs"]]
    for name, r in res["hook_overhead"].items():
        L.append("   %-40s %7.1f ms (max %.1f)" % (name, r["median_ms"], r["max_ms"]))
    L += ["", "C. Scripted workload replayed through the hooks (a model, not a recorded session)"]
    for mode, r in res["workload"].items():
        L.append("   %-5s tool output without TokenMaster: %d tok | entering context with TokenMaster: %d tok | saved %.1f%%  "
                 "(%d calls, %d advised once, %d outputs trimmed)" % (mode, r["tool_output_tokens_without"], r["context_tokens_with"],
                                                                     r["saved_pct"], r["calls"], r["denied"], r["replaced"]))
    L += ["", "D. Fixed cost: style block injected once per context (tokens)",
          "   " + ", ".join("%s %d" % (m, v) for m, v in res["fixed_cost"].items())]
    i = res["index"]
    L += ["", "E. Code index: %d files, %d symbols | first build %.0f ms | incremental %.0f ms" % (
        i["files"], i["symbols"], i["first_build_ms"], i["incremental_ms"]),
        "   large file: full read ~%d tok | outline ~%d tok | one 60-line range ~%d tok" % (
            i["large_file_tokens"], i["outline_tokens"], i["range_read_tokens"]),
        "", "F. Other tools - NOT measured here (not installed; live A/B runs consume quota and need consent):"]
    for v in res["vendor_reported"]:
        L.append("   %-13s %s  [%s]" % (v["tool"], v["claim"], v["source"]))
    L += ["", "Reading the numbers: A and C apply to tool output only. A session also contains prompts, reasoning, file edits and",
          "cached context that TokenMaster does not touch, so whole-session savings are lower. Measure yours with `tm stats`."]
    return "\n".join(L)


def main(argv=None) -> int:
    argv = list(argv or [])
    runs = 12
    for a in argv:
        if a.startswith("--runs="):
            runs = max(3, int(a.split("=", 1)[1]))
    res = {"generated": time.strftime("%Y-%m-%d %H:%M:%S"), "python": sys.version.split()[0], "platform": sys.platform, "runs": runs,
           "filters": bench_filters(), "hook_overhead": bench_hook_overhead(runs), "workload": bench_workload(),
           "fixed_cost": bench_fixed_cost(), "index": bench_index(), "vendor_reported": VENDOR_REPORTED}
    if "--save" in argv:
        out_dir = os.path.join(ROOT, "benchmarks", "results")
        os.makedirs(out_dir, exist_ok=True)
        with open(os.path.join(out_dir, "latest.json"), "w", encoding="utf-8") as fh:
            json.dump(res, fh, indent=2)
        with open(os.path.join(out_dir, "latest.txt"), "w", encoding="utf-8") as fh:
            fh.write(render(res) + "\n")
    print(json.dumps(res, indent=2) if "--json" in argv else render(res))
    gate = all(r["quality_gate"] == "PASS" for r in res["filters"].values())
    return 0 if gate else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
