#!/usr/bin/env python3
"""TokenMaster AI command line (`tm`). Local only: no network unless the user
explicitly runs `tm update --check`."""
import json
import os
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from core import __version__, config, db, engine, paths, registry, tokens  # noqa: E402

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

MODULE_COMMANDS = {
    "raw": "terminal-optimizer", "ctx": "context-manager", "context": "context-manager", "index": "codebase-intelligence",
    "memory": "project-memory", "route": "model-router", "mcp": "mcp-optimizer", "checkpoint": "session-recovery",
    "plan": "task-planner", "stats": "token-analytics", "report": "token-analytics", "adaptive": "adaptive-engine",
    "guardian": "security-guardian", "style": "response-compression",
}

HELP = """TokenMaster AI %s - adaptive token optimization for Claude Code (local, deterministic)

modes     tm <auto|eco|lite|balanced|aggressive|maximum|development|debug|documentation|security|research|architect|off>
          [--global]            set the mode for this project (or for every project)
status    tm status             mode, modules, index, memory, session savings
          tm stats [--days N] [--json]        REAL usage + ESTIMATED savings
          tm report [--format md|json] [-o FILE]
          tm doctor             self-diagnosis          tm modules [enable|disable <id>] [--global]
          tm config [get K|set K V|path] [--global]     tm reset <stats|adaptive|cache|index|config|all> --yes
output    tm raw <id> [--grep RX] [--lines A-B] | tm raw list      recover a full command output
context   tm ctx [status|index <file>|search <terms>|get <src> <A-B>|list|drop <src>]
code      tm index [build|status|search <terms>|symbol <name>|outline <file>|map [dir]|deps <file>|refs <name>]
memory    tm memory [add <kind> "<title>" "<text>"|search <terms>|list|show <id>|update|delete|verify|export|import|wipe]
session   tm checkpoint [save "<note>"|list|show [id]]   tm resume [id]
planning  tm plan [new "<goal>"|add "<step>"|done N|show|next|files <terms>|close]
models    tm route "<task>" | tm route --models         mcp: tm mcp [--days=N] [--json]
other     tm adaptive [reset] | tm guardian | tm benchmark [--save] | tm dashboard --once [--port N] | tm update [--check|--verify]
""" % __version__


# keys that could run a command or expose data: never settable through `tm config set`
PROTECTED_KEYS = {"statusline.chain", "dashboard.host", "telemetry"}


def _scope(args):
    is_global = "--global" in args
    return [a for a in args if a != "--global"], is_global


def cmd_mode(mode, args, ctx):
    args, is_global = _scope(args)
    config.set_value("mode", mode, None if is_global else ctx.root)
    cfg = config.load(ctx.root)
    prof = config.profile(cfg)
    eff = cfg["mode"]
    note = "" if eff == mode else " (overridden by %s: effective mode is %s)" % (
        "the project setting" if is_global else "TOKENMASTER_MODE", eff)
    print("TokenMaster mode: %s [%s]%s" % (mode, "global" if is_global else "this project", note))
    if mode == "off":
        print("all optimizations disabled; hooks stay installed but do nothing")
    else:
        print("style=%s terminal=%s reader=%s dedupe=%s max_lines=%s  (style rules apply from the next session or compaction)"
              % (prof["response"], prof["terminal"], prof["reader"], prof["dedupe"], prof["max_lines"]))
    return 0


def cmd_status(args, ctx):
    cfg, con = ctx.cfg, ctx.con
    prof = ctx.profile
    mods = registry.status(cfg)
    on = [m for m in mods if m["enabled"]]
    ta = registry.load("token-analytics")
    sess = ta.savings(con, 3650, ctx.session) if ctx.session else {"saved": 0, "events": 0, "pct_of_processed": 0}
    allp = ta.savings(con, 30)
    files = con.execute("SELECT COUNT(*) FROM files").fetchone()[0]
    syms = con.execute("SELECT COUNT(*) FROM symbols").fetchone()[0]
    mem = con.execute("SELECT COUNT(*) FROM memory").fetchone()[0]
    cps = con.execute("SELECT COUNT(*) FROM checkpoints").fetchone()[0]
    cst = registry.load("context-manager").context_status(ctx)
    data = {"version": __version__, "mode": cfg["mode"], "profile": prof["name"], "task": ctx.state.get("task"),
            "modules_enabled": len(on), "modules_total": len(mods), "index": {"files": files, "symbols": syms},
            "memory": mem, "checkpoints": cps, "session_saved_est": sess["saved"], "saved_30d_est": allp["saved"],
            "saved_30d_pct_of_processed": allp["pct_of_processed"], "context": cst, "security": "on"}
    if "--json" in args:
        print(json.dumps(data))
        return 0
    print("TokenMaster AI %s | mode %s%s | %d/%d modules | SEC ON" % (
        __version__, cfg["mode"].upper(), (" (profile %s)" % prof["name"]) if prof["name"] != cfg["mode"] else "", len(on), len(mods)))
    print("profile: style=%s terminal=%s reader=%s dedupe=%s max_lines=%s%s" % (
        prof["response"], prof["terminal"], prof["reader"], prof["dedupe"], prof["max_lines"],
        " [context pressure]" if prof.get("pressure") else ""))
    print("context: %s" % ("%s%% used (real, via status line)" % cst["used_pct"] if cst.get("used_pct") is not None else "n/a"))
    print("saved (est.): this session ~%d tok in %d optimizations | 30 days ~%d tok (%.1f%% of processed output)" % (
        sess["saved"], sess["events"], allp["saved"], allp["pct_of_processed"]))
    print("index: %d files, %d symbols | memory: %d entries | checkpoints: %d" % (files, syms, mem, cps))
    off = [m["id"] for m in mods if not m["enabled"]]
    if off:
        print("disabled: " + ", ".join(off))
    return 0


def cmd_modules(args, ctx):
    args, is_global = _scope(args)
    if args and args[0] in ("enable", "disable"):
        if len(args) < 2 or args[1] not in registry.manifests():
            print("usage: tm modules %s <id>   ids: %s" % (args[0], ", ".join(registry.manifests())), file=sys.stderr)
            return 2
        if args[1] == "security-guardian" and args[0] == "disable":
            print("the security guardian cannot be disabled (use `tm off` to disable all optimizations)", file=sys.stderr)
            return 1
        config.set_value("modules.%s.enabled" % args[1], args[0] == "enable", None if is_global else ctx.root)
        print("%s: %sd [%s]" % (args[1], args[0], "global" if is_global else "this project"))
        return 0
    rows = registry.status(ctx.cfg)
    if "--json" in args:
        print(json.dumps(rows))
        return 0
    for m in rows:
        print("%02d %-3s %-24s %s" % (m["number"] or 0, "on" if m["enabled"] else "off", m["id"], m["description"][:86]))
    return 0


def cmd_config(args, ctx):
    args, is_global = _scope(args)
    sub = args[0] if args else "show"
    if sub == "path":
        print("global:  %s\nproject: %s\nrepo defaults (optional, read-only keys): %s" % (
            config.global_path(), config.project_path(ctx.root), os.path.join(str(ctx.root), ".tokenmaster.json")))
        return 0
    if sub == "get" and len(args) > 1:
        print(json.dumps(config.get_value(ctx.cfg, args[1])))
        return 0
    if sub == "set" and len(args) > 2:
        if args[1] in PROTECTED_KEYS:
            print("%s can only be changed by the installer or by editing %s yourself" % (args[1], config.global_path()), file=sys.stderr)
            return 1
        try:
            config.set_value(args[1], args[2], None if is_global else ctx.root)
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 2
        print("%s = %s [%s]" % (args[1], args[2], "global" if is_global else "this project"))
        return 0
    if sub == "show":
        cfg = dict(ctx.cfg)
        cfg.pop("modules", None)
        print(json.dumps(cfg, indent=1, sort_keys=True))
        return 0
    print("usage: tm config [show|get <key>|set <key> <value>|path] [--global]", file=sys.stderr)
    return 2


def cmd_reset(args, ctx):
    what = args[0] if args and not args[0].startswith("--") else ""
    if what not in ("stats", "adaptive", "cache", "index", "config", "all") or "--yes" not in args:
        print("usage: tm reset <stats|adaptive|cache|index|config|all> --yes\n"
              "  stats: events and usage cache | adaptive: learned decisions | cache: duplicate/read tracking and raw outputs\n"
              "  index: code + document index | config: this project's settings (add --global for global)\n"
              "  all: everything above for this project. Memory is kept (use `tm memory wipe --yes`).", file=sys.stderr)
        return 2
    con = ctx.con
    con.execute("PRAGMA secure_delete=ON")
    if what in ("stats", "all"):
        con.execute("DELETE FROM events")
        con.execute("DELETE FROM usage_cache")
    if what in ("adaptive", "all"):
        con.execute("DELETE FROM adaptive")
    if what in ("cache", "all"):
        con.execute("DELETE FROM tool_calls")
        con.execute("DELETE FROM raw_outputs")
        shutil.rmtree(str(paths.raw_dir(ctx.root)), ignore_errors=True)
    if what in ("index", "all"):
        for tbl in ("symbols", "imports", "code_fts", "files", "doc_fts", "docs"):
            con.execute("DELETE FROM %s" % tbl)
    if what in ("config", "all"):
        config.reset(None if "--global" in args else ctx.root)
    con.execute("VACUUM")
    print("reset done: %s" % what)
    return 0


def _run(cmd, timeout=15):
    exe = shutil.which(cmd[0])
    if exe and os.name == "nt" and exe.lower().endswith((".cmd", ".bat")):
        cmd = ["cmd", "/c", exe] + list(cmd[1:])     # constant arguments only
    elif exe:
        cmd = [exe] + list(cmd[1:])
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout or r.stderr or "").strip()
    except (OSError, subprocess.SubprocessError) as exc:
        return 127, str(exc)


def cmd_doctor(args, ctx):
    checks = []

    def add(name, ok, detail="", level="error"):
        checks.append({"check": name, "ok": bool(ok), "detail": detail, "level": "ok" if ok else level})

    add("python >= 3.9", sys.version_info >= (3, 9), sys.version.split()[0])
    try:
        import sqlite3
        c = sqlite3.connect(":memory:")
        c.execute("CREATE VIRTUAL TABLE t USING fts5(x)")
        add("sqlite fts5", True, sqlite3.sqlite_version)
    except Exception as exc:
        add("sqlite fts5", False, str(exc))
    missing = []
    for name in ("http.server", "html.entities", "unittest", "difflib", "zipfile"):
        try:
            __import__(name)
        except Exception:
            missing.append(name)
    add("python standard library complete", not missing, ("missing: %s - this interpreter (%s) is damaged; hooks and CLI work, "
        "dashboard/tests need another Python" % (", ".join(missing), sys.executable)) if missing else "", "warn")
    home = paths.home()
    try:
        probe = home / ".probe"
        probe.write_text("x")
        probe.unlink()
        add("data directory writable", True, str(home))
    except OSError as exc:
        add("data directory writable", False, str(exc))
    for rel in (".claude-plugin/plugin.json", "hooks/hooks.json", "config/defaults.json", "config/modes.json"):
        try:
            json.loads((paths.PLUGIN_ROOT / rel).read_text(encoding="utf-8"))
            add(rel, True)
        except Exception as exc:
            add(rel, False, str(exc))
    bad = []
    for mid in registry.manifests():
        try:
            registry.load(mid)
        except Exception as exc:
            bad.append("%s: %s" % (mid, exc))
    add("modules load (%d)" % len(registry.manifests()), not bad and len(registry.manifests()) == 14, "; ".join(bad))
    try:
        add("database integrity", ctx.con.execute("PRAGMA quick_check").fetchone()[0] == "ok")
    except Exception as exc:
        add("database integrity", False, str(exc))
    # hook round trip through the real entry point, in an isolated data directory
    import tempfile
    tmp = tempfile.mkdtemp(prefix="tm-doctor-")
    try:
        env = dict(os.environ, TOKENMASTER_HOME=tmp)
        env.pop("TOKENMASTER_DISABLE", None)
        env.pop("TOKENMASTER_MODE", None)
        big = "\n".join("Requirement already satisfied: pkg%d in /x" % i for i in range(400)) + "\nSuccessfully installed x-1.0\n"
        payload = {"session_id": "doctor", "cwd": tmp, "hook_event_name": "PostToolUse", "tool_name": "Bash",
                   "tool_input": {"command": "pip install -r requirements.txt"}, "tool_response": {"stdout": big, "stderr": ""}}
        t0 = time.perf_counter()
        r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "hook.py"), "PostToolUse"],
                           input=json.dumps(payload).encode(), capture_output=True, timeout=30, env=env)
        ms = (time.perf_counter() - t0) * 1000
        out = json.loads(r.stdout.decode("utf-8")) if r.stdout.strip() else {}
        new = out.get("hookSpecificOutput", {}).get("updatedToolOutput", {})
        ok = r.returncode == 0 and isinstance(new, dict) and "Successfully installed" in new.get("stdout", "") \
            and len(new["stdout"]) < len(big) / 5
        add("hook round trip (PostToolUse)", ok, "%.0f ms end to end" % ms)
        add("hook latency < 1000 ms", ms < 1000, "%.0f ms" % ms, "warn")
    except Exception as exc:
        add("hook round trip (PostToolUse)", False, str(exc))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    rc, out = _run(["claude", "--version"]) if shutil.which("claude") else (127, "not on PATH")
    add("claude CLI", rc == 0, out[:60], "warn")
    add("git (exact .gitignore handling)", bool(shutil.which("git")), "", "warn")
    if os.name == "nt":
        add("bash available for hooks (Git for Windows)", bool(shutil.which("bash")), "", "warn")
    cdir = os.path.join(os.path.expanduser("~"), ".claude")
    try:
        from adapters import external
        overlaps = ["%s (%s): %s" % (d["tool"], d["overlaps_with"], d["advice"]) for d in external.detect()]
    except Exception:
        overlaps = []
    add("no overlapping optimizers", not overlaps, "; ".join(overlaps), "warn")
    try:
        sl = json.loads(open(os.path.join(cdir, "settings.json"), encoding="utf-8").read()).get("statusLine")
        add("status line", bool(sl) and "statusline.py" in json.dumps(sl), "optional: installer --statusline" if not sl else "", "info")
    except (OSError, ValueError):
        add("status line", False, "settings.json not readable", "info")
    if "--json" in args:
        print(json.dumps(checks))
    else:
        for c in checks:
            print("[%s] %s%s" % ({"ok": " OK ", "error": "FAIL", "warn": "WARN", "info": "INFO"}[c["level"]], c["check"],
                                (" - " + c["detail"]) if c["detail"] else ""))
        fails = sum(1 for c in checks if c["level"] == "error")
        print("doctor: %d checks, %d failed, %d warnings" % (len(checks), fails, sum(1 for c in checks if c["level"] == "warn")))
    return 1 if any(c["level"] == "error" for c in checks) else 0


def cmd_update(args, ctx):
    print("TokenMaster AI %s (database schema v%d, migrated automatically on open)" % (__version__, db.SCHEMA_VERSION))
    if "--verify" in args:
        sys.path.insert(0, os.path.join(ROOT, "scripts"))
        import package
        bad = package.verify(ROOT)
        print("integrity: %s" % ("OK (all files match marketplace/checksums.json)" if not bad else "MISMATCH:\n  " + "\n  ".join(bad[:30])))
        return 1 if bad else 0
    if "--check" in args:
        if not os.path.isdir(os.path.join(ROOT, ".git")) or not shutil.which("git"):
            print("this copy is not a git checkout: update through the marketplace it was installed from")
        else:
            rc, out = _run(["git", "-C", ROOT, "ls-remote", "--tags", "--refs", "origin"], 30)
            tags = sorted((ln.rsplit("/", 1)[-1] for ln in out.splitlines() if "refs/tags/" in ln),
                          key=lambda t: [int(x) if x.isdigit() else 0 for x in t.lstrip("v").split(".")])
            print("latest published tag: %s" % (tags[-1] if rc == 0 and tags else "unknown (%s)" % out[:80]))
    print("Updates are never applied automatically. To update:\n"
          "  claude plugin marketplace update tokenmaster\n"
          "  claude plugin update tokenmaster-ai@tokenmaster\n"
          "or re-run the installer with --update (configuration and data in ~/.tokenmaster are kept).\n"
          "Changelog: %s" % os.path.join(ROOT, "CHANGELOG.md"))
    return 0


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("help", "-h", "--help"):
        print(HELP)
        return 0
    cmd, args = argv[0].lower(), argv[1:]
    if cmd in ("version", "--version"):
        print(__version__)
        return 0
    if cmd == "statusline":
        sys.path.insert(0, os.path.join(ROOT, "scripts"))
        import statusline
        return statusline.main()
    if cmd == "benchmark":
        sys.path.insert(0, os.path.join(ROOT, "benchmarks"))
        import run as bench
        return bench.main(args)
    if cmd == "dashboard":
        if not config.load().get("dashboard", {}).get("enabled") and "--once" not in args:
            print("The dashboard is disabled by default. Start it once with `tm dashboard --once`, or enable it with "
                  "`tm config set dashboard.enabled true --global`. It listens on 127.0.0.1 only.", file=sys.stderr)
            return 1
        sys.path.insert(0, os.path.join(ROOT, "dashboard"))
        import server
        return server.main(args)
    ctx = engine.cli_context()
    try:
        if cmd == "mode" and args:
            cmd, args = args[0].lower(), args[1:]
        if cmd in config.MODES:
            return cmd_mode(cmd, args, ctx)
        if cmd == "status":
            return cmd_status(args, ctx)
        if cmd == "modules":
            return cmd_modules(args, ctx)
        if cmd == "config":
            return cmd_config(args, ctx)
        if cmd == "reset":
            return cmd_reset(args, ctx)
        if cmd == "doctor":
            return cmd_doctor(args, ctx)
        if cmd == "update":
            return cmd_update(args, ctx)
        if cmd == "resume":
            return registry.load("session-recovery").cli(["resume"] + args, ctx)
        if cmd in MODULE_COMMANDS:
            mid = MODULE_COMMANDS[cmd]
            if mid != "security-guardian" and not config.get_value(ctx.cfg, "modules.%s.enabled" % mid, True):
                print("module %s is disabled (tm modules enable %s)" % (mid, mid), file=sys.stderr)
                return 1
            if cmd in ("stats", "report"):
                args = [cmd] + args
            return registry.load(mid).cli(args, ctx)
        print("unknown command: %s (tm help)" % cmd, file=sys.stderr)
        return 2
    except BrokenPipeError:
        return 0
    finally:
        ctx.close()


if __name__ == "__main__":
    sys.exit(main())
