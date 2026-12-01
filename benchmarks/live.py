#!/usr/bin/env python3
"""Opt-in LIVE A/B benchmark. It runs real Claude Code sessions and therefore
CONSUMES YOUR SUBSCRIPTION QUOTA (or API credit). It never runs by itself.

    python3 benchmarks/live.py --i-accept-quota-usage [--repeat 3] [--model sonnet] [--repo PATH]

Method (kept comparable on purpose)
  * the same task prompts, the same model, the same starting repository state
    (a fresh copy per run), the same plugin directory in both arms;
  * arm A "off":  TOKENMASTER_DISABLE=1  (hooks start and exit immediately)
    arm B "on":   TokenMaster enabled in AUTO mode
  * each task is run `--repeat` times per arm; token figures are read from the
    `usage` object Claude Code prints with `--output-format json` (REAL data);
  * the report shows medians and the per-task spread. With fewer than 3
    repetitions the result is an anecdote, not a measurement.

Status: this harness was NOT executed for the 1.0.0 release (no paid runs were
authorised). Treat it as untested until you have run it once; if the JSON
schema of your Claude Code version differs, the script says which field is
missing instead of guessing. Other tools (Caveman, RTK, Context Mode) can be
compared by installing them yourself and adding an arm in ARMS.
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
TASKS = [
    ("repo-analysis", "Explain in at most 10 lines how configuration is loaded and merged in this repository. Cite files."),
    ("bug-fix", "Run the unit tests in tests/test_filters.py, and if any fail explain the cause in 5 lines. Do not edit files."),
    ("log-analysis", "Run `python3 benchmarks/print_case.py app_log` and tell me what went wrong and when."),
    ("test-run", "Run `python3 benchmarks/print_case.py pytest_fail` as if it were the test suite and list the failing tests with their cause."),
    ("docs", "Write a 15-line summary of what the terminal-optimizer module does, based on its source."),
]
ARMS = {"off": {"TOKENMASTER_DISABLE": "1"}, "on": {"TOKENMASTER_MODE": "auto"}}
FIELDS = ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")


def run_once(repo, prompt, env_extra, model, home):
    env = dict(os.environ, TOKENMASTER_HOME=home, TOKENMASTER_NO_BACKGROUND="1")
    env.pop("TOKENMASTER_DISABLE", None)
    env.pop("TOKENMASTER_MODE", None)
    env.update(env_extra)
    exe = shutil.which("claude")
    cmd = [exe, "-p", prompt, "--output-format", "json", "--plugin-dir", ROOT, "--model", model]
    if os.name == "nt" and exe.lower().endswith((".cmd", ".bat")):
        cmd = ["cmd", "/c"] + cmd
    t0 = time.time()
    r = subprocess.run(cmd, cwd=repo, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=1800)
    try:
        data = json.loads(r.stdout)
    except ValueError:
        raise SystemExit("claude did not return JSON (exit %d): %s" % (r.returncode, (r.stdout or r.stderr)[:300]))
    usage = data.get("usage")
    if not isinstance(usage, dict):
        raise SystemExit("no `usage` object in the JSON output of this Claude Code version; keys: %s" % sorted(data))
    row = {f: int(usage.get(f) or 0) for f in FIELDS}
    row.update({"seconds": round(time.time() - t0, 1), "turns": data.get("num_turns"), "cost_usd": data.get("total_cost_usd"),
                "is_error": bool(data.get("is_error"))})
    return row


def main(argv):
    if "--i-accept-quota-usage" not in argv:
        print(__doc__)
        print("Refusing to run without --i-accept-quota-usage.")
        return 2
    if not shutil.which("claude"):
        print("claude CLI not found", file=sys.stderr)
        return 1
    repeat, model, repo_src = 3, "sonnet", ROOT
    for i, a in enumerate(argv):
        if a == "--repeat":
            repeat = int(argv[i + 1])
        elif a == "--model":
            model = argv[i + 1]
        elif a == "--repo":
            repo_src = argv[i + 1]
    tmp = tempfile.mkdtemp(prefix="tm-live-")
    results = {}
    try:
        for name, prompt in TASKS:
            for arm, env_extra in ARMS.items():
                for n in range(repeat):
                    repo = os.path.join(tmp, "%s-%s-%d" % (name, arm, n))
                    shutil.copytree(repo_src, repo, ignore=shutil.ignore_patterns(".git", "__pycache__", "dist"))
                    os.makedirs(os.path.join(repo, ".git"), exist_ok=True)
                    row = run_once(repo, prompt, env_extra, model, os.path.join(tmp, "home-%s-%s-%d" % (name, arm, n)))
                    results.setdefault(name, {}).setdefault(arm, []).append(row)
                    print("%-14s %-3s run %d: in %d out %d cache-w %d cache-r %d  %.0fs" % (
                        name, arm, n + 1, row["input_tokens"], row["output_tokens"], row["cache_creation_input_tokens"],
                        row["cache_read_input_tokens"], row["seconds"]), flush=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("\nMedians (REAL usage). fresh = input + cache write; total = fresh + output")
    for name, arms in results.items():
        med = {}
        for arm, rows in arms.items():
            fresh = statistics.median(r["input_tokens"] + r["cache_creation_input_tokens"] for r in rows)
            out = statistics.median(r["output_tokens"] for r in rows)
            med[arm] = (fresh, out, fresh + out)
        delta = 100.0 * (med["off"][2] - med["on"][2]) / med["off"][2] if med["off"][2] else 0.0
        print("%-14s off: fresh %d out %d | on: fresh %d out %d | change in total: %+.1f%% (%d runs per arm)" % (
            name, med["off"][0], med["off"][1], med["on"][0], med["on"][1], -delta, repeat))
    out_dir = os.path.join(ROOT, "benchmarks", "results")
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "live-%s.json" % time.strftime("%Y%m%d-%H%M%S")), "w", encoding="utf-8") as fh:
        json.dump({"model": model, "repeat": repeat, "results": results}, fh, indent=2)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
