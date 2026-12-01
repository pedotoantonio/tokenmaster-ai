#!/usr/bin/env python3
"""TokenMaster AI installer (used by install.sh / install.ps1 / uninstall.*).

Principles
  * Idempotent: running it twice changes nothing the second time.
  * Reversible: every file it edits is backed up first; `--rollback` restores.
  * Minimal footprint: the plugin is registered through the official
    `claude plugin` commands, so hooks and the skill are owned by Claude Code's
    plugin system. The installer never writes hooks into settings.json and
    therefore can neither duplicate nor overwrite existing hooks.
  * The only settings.json key it may touch is `statusLine`, and only with
    `--statusline`; a status line that already exists is preserved by chaining.
  * `--dry-run` prints every action and performs none.

Usage
  installer.py [--scope user|project|local] [--statusline] [--dry-run] [--yes]
  installer.py --update | --repair | --reinstall
  installer.py --uninstall [--purge-data] | --rollback
"""
import datetime
import json
import os
import platform
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
PLUGIN = "tokenmaster-ai"
MARKET = "tokenmaster"
REF = "%s@%s" % (PLUGIN, MARKET)
MIN_CLAUDE = (2, 1, 0)


class Installer:
    def __init__(self, args):
        self.args = args
        self.dry = "--dry-run" in args
        self.yes = "--yes" in args
        self.scope = "user"
        for i, a in enumerate(args):
            if a == "--scope" and i + 1 < len(args):
                self.scope = args[i + 1]
            elif a.startswith("--scope="):
                self.scope = a.split("=", 1)[1]
        if self.scope not in ("user", "project", "local"):
            raise SystemExit("invalid --scope (user|project|local)")
        self.claude_dir = (os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")).split(",")[0]
        self.settings_path = os.path.join(self.claude_dir, "settings.json")
        self.report = []
        self.step_no = 0
        self.failed = False
        self.backup_dir = None

    # ---- plumbing ------------------------------------------------------------
    def say(self, text):
        print(text)
        self.report.append(text)

    def step(self, title):
        self.step_no += 1
        self.say("\n[%d] %s" % (self.step_no, title))

    def claude(self, *cmd, mutate=True, timeout=180):
        exe = shutil.which("claude")
        if not exe:
            return 127, "claude CLI not found"
        shown = "claude " + " ".join(cmd)
        if mutate and self.dry:
            self.say("    would run: %s" % shown)
            return 0, ""
        full = ([exe] if not (os.name == "nt" and exe.lower().endswith((".cmd", ".bat"))) else ["cmd", "/c", exe]) + list(cmd)
        try:
            r = subprocess.run(full, capture_output=True, text=True, timeout=timeout, encoding="utf-8", errors="replace")
        except (OSError, subprocess.SubprocessError) as exc:
            return 1, str(exc)
        out = ((r.stdout or "") + (r.stderr or "")).strip()
        if mutate:
            self.say("    ran: %s -> exit %d" % (shown, r.returncode))
        return r.returncode, out

    def home(self):
        if self.dry:                                    # report the path without creating it
            return os.environ.get("TOKENMASTER_HOME") or os.path.join(os.path.expanduser("~"), ".tokenmaster")
        from core import paths
        return str(paths.home())

    def load_settings(self):
        try:
            with open(self.settings_path, encoding="utf-8") as fh:
                data = json.load(fh)
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def backup(self):
        """Copy every file this run may edit into ~/.tokenmaster/backups/<timestamp>/."""
        if self.backup_dir or self.dry:
            if self.dry:
                self.say("    would back up: %s" % self.settings_path)
            return
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        self.backup_dir = os.path.join(self.home(), "backups", stamp)
        os.makedirs(self.backup_dir, exist_ok=True)
        manifest = {"created": stamp, "files": []}
        for src in (self.settings_path,):
            if os.path.isfile(src):
                dst = os.path.join(self.backup_dir, os.path.basename(src))
                shutil.copy2(src, dst)
                manifest["files"].append({"original": src, "backup": dst})
        with open(os.path.join(self.backup_dir, "manifest.json"), "w", encoding="utf-8") as fh:
            json.dump(manifest, fh, indent=2)
        self.say("    backup: %s (%d file(s))" % (self.backup_dir, len(manifest["files"])))

    def write_settings(self, data):
        if self.dry:
            return
        tmp = self.settings_path + ".tm-tmp"
        with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        os.replace(tmp, self.settings_path)

    # ---- inspection ----------------------------------------------------------
    def plugin_state(self):
        rc, out = self.claude("plugin", "list", mutate=False, timeout=60)
        installed = rc == 0 and PLUGIN in out
        rc2, out2 = self.claude("plugin", "marketplace", "list", mutate=False, timeout=60)
        return installed, (rc2 == 0 and MARKET in out2.lower())

    def environment(self):
        self.step("Operating system")
        self.say("    %s %s (%s), Python %s" % (platform.system(), platform.release(), platform.machine(), sys.version.split()[0]))
        if "microsoft" in platform.release().lower():
            self.say("    WSL detected")
        self.step("Claude Code")
        rc, out = self.claude("--version", mutate=False, timeout=30)
        if rc != 0:
            self.say("    NOT FOUND: install Claude Code first (https://code.claude.com/docs/en/overview)")
            self.failed = True
            return
        self.say("    %s" % out.splitlines()[0])
        self.step("Version check")
        digits = []
        for part in out.split()[0].split("."):
            if part.isdigit():
                digits.append(int(part))
        ver = tuple(digits[:3])
        ok = ver >= MIN_CLAUDE
        self.say("    %s (needs >= %s for plugin hooks with updatedToolOutput)" % ("OK" if ok else "TOO OLD", ".".join(map(str, MIN_CLAUDE))))
        self.failed = self.failed or not ok

    def analyse(self):
        self.step("Existing configuration")
        s = self.load_settings()
        hooks = s.get("hooks") or {}
        n_hooks = sum(len(g.get("hooks", [])) for arr in hooks.values() if isinstance(arr, list) for g in arr if isinstance(g, dict))
        self.say("    settings: %s (%s)" % (self.settings_path, "found" if s else "absent or empty"))
        self.say("    user hooks: %d in %d event(s) - left untouched" % (n_hooks, len(hooks)))
        self.say("    enabled plugins: %s" % (", ".join(sorted((s.get("enabledPlugins") or {}).keys())) or "none"))
        sl = s.get("statusLine")
        self.say("    status line: %s" % ("TokenMaster" if sl and "statusline.py" in json.dumps(sl) and "tokenmaster" in json.dumps(sl).lower()
                                             else ("custom (will be chained if --statusline)" if sl else "none")))
        skills = os.path.join(self.claude_dir, "skills")
        if os.path.isdir(skills):
            self.say("    user skills: %d" % len([d for d in os.listdir(skills) if os.path.isdir(os.path.join(skills, d))]))
        try:
            from core import registry
            servers = registry.load("mcp-optimizer").configured(__import__("pathlib").Path(os.getcwd()))
            self.say("    MCP servers configured: %d (names only are read)" % len(servers))
        except Exception:
            self.say("    MCP servers: not inspected")
        self.step("Conflicts")
        try:
            from adapters import external
            found = external.detect()
        except Exception:
            found = []
        if not found:
            self.say("    none detected")
        for d in found:
            self.say("    %s overlaps with %s -> %s" % (d["tool"], d["overlaps_with"], d["advice"]))
        return s

    def dependencies(self):
        self.step("Dependencies")
        ok = sys.version_info >= (3, 9)
        self.say("    python >= 3.9: %s" % ("OK" if ok else "MISSING"))
        try:
            import sqlite3
            c = sqlite3.connect(":memory:")
            c.execute("CREATE VIRTUAL TABLE t USING fts5(x)")
            self.say("    sqlite fts5: OK (%s)" % sqlite3.sqlite_version)
        except Exception as exc:
            ok = False
            self.say("    sqlite fts5: MISSING (%s)" % exc)
        self.say("    git: %s" % ("OK" if shutil.which("git") else "not found (optional: exact .gitignore handling)"))
        if os.name == "nt":
            self.say("    bash for hooks: %s" % ("OK" if shutil.which("bash") else "NOT FOUND - install Git for Windows, hooks need it"))
        self.say("    third-party Python packages required: none")
        self.failed = self.failed or not ok

    # ---- status line ---------------------------------------------------------
    def statusline_command(self):
        script = os.path.join(ROOT, "scripts", "statusline.py").replace("\\", "/")
        py = "python" if os.name == "nt" else "python3"
        return '%s "%s"' % (py, script)

    def install_statusline(self, settings):
        from core import config
        current = settings.get("statusLine")
        mine = {"type": "command", "command": self.statusline_command(), "padding": 0}
        if isinstance(current, dict) and "statusline.py" in str(current.get("command", "")) and "tokenmaster" in str(current.get("command", "")).lower():
            if current.get("command") == mine["command"]:
                self.say("    status line already configured - nothing to do")
                return
            self.say("    status line points to another TokenMaster path - updating")
        elif isinstance(current, dict) and current.get("command"):
            self.say("    existing status line preserved: its command will be chained after TokenMaster's")
            if not self.dry:
                config.set_value("statusline.chain", str(current["command"]))
                with open(os.path.join(self.home(), "statusline-previous.json"), "w", encoding="utf-8") as fh:
                    json.dump(current, fh, indent=2)
        self.backup()
        settings["statusLine"] = mine
        self.write_settings(settings)
        self.say("    %s statusLine -> %s" % ("would set" if self.dry else "set", mine["command"]))

    def remove_statusline(self):
        settings = self.load_settings()
        current = settings.get("statusLine")
        if not (isinstance(current, dict) and "statusline.py" in str(current.get("command", "")) and "tokenmaster" in str(current.get("command", "")).lower()):
            self.say("    status line is not TokenMaster's - left untouched")
            return
        self.backup()
        prev_file = os.path.join(self.home(), "statusline-previous.json")
        previous = None
        try:
            with open(prev_file, encoding="utf-8") as fh:
                previous = json.load(fh)
        except (OSError, ValueError):
            pass
        if previous:
            settings["statusLine"] = previous
            self.say("    %s previous status line" % ("would restore" if self.dry else "restored"))
        else:
            settings.pop("statusLine", None)
            self.say("    %s statusLine key" % ("would remove" if self.dry else "removed"))
        self.write_settings(settings)
        if not self.dry:
            try:
                from core import config
                config.set_value("statusline.chain", "")
                if os.path.exists(prev_file):
                    os.remove(prev_file)
            except Exception:
                pass

    # ---- actions -------------------------------------------------------------
    def install(self, mode="install"):
        self.environment()
        if self.failed:
            return self.finish(1)
        settings = self.analyse()
        self.step("Backup")
        if "--statusline" in self.args:
            self.backup()
        else:
            self.say("    no user file is edited in this run (plugin registration is handled by `claude plugin`): nothing to back up")
        self.dependencies()
        if self.failed:
            return self.finish(1)
        self.step("Install TokenMaster AI (%s scope)" % self.scope)
        installed, market = self.plugin_state()
        if not market:
            rc, out = self.claude("plugin", "marketplace", "add", ROOT)
            if rc != 0:
                self.say("    marketplace add failed: %s" % out[-400:])
                return self.finish(1)
        else:
            self.say("    marketplace '%s' already registered" % MARKET)
            if mode in ("update", "reinstall"):
                self.claude("plugin", "marketplace", "update", MARKET)
        if installed and mode == "reinstall":
            self.claude("plugin", "uninstall", REF, "--scope", self.scope, "--keep-data", "--yes")
            installed = False
        if installed and mode == "update":
            rc, out = self.claude("plugin", "update", REF, "--scope", self.scope)
            self.say("    %s" % (out.splitlines()[-1] if out else "update requested"))
        elif installed:
            self.say("    plugin already installed - nothing to do (use --update, --repair or --reinstall)")
        else:
            rc, out = self.claude("plugin", "install", REF, "--scope", self.scope, "--yes")
            if rc != 0:
                self.say("    install failed: %s" % out[-400:])
                return self.finish(1)
        self.step("Hooks")
        try:
            with open(os.path.join(ROOT, "hooks", "hooks.json"), encoding="utf-8") as fh:
                events = sorted(json.load(fh)["hooks"])
            self.say("    registered by the plugin (not written to settings.json): %s" % ", ".join(events))
        except (OSError, ValueError, KeyError) as exc:
            self.say("    hooks.json unreadable: %s" % exc)
            self.failed = True
        self.step("Skill")
        self.say("    /%s:tokenmaster  (skills/tokenmaster/SKILL.md); subagents: tm-scout, tm-worker" % PLUGIN)
        self.step("Modules")
        from core import registry
        bad = []
        for mid in registry.manifests():
            try:
                registry.load(mid)
            except Exception as exc:
                bad.append("%s (%s)" % (mid, exc))
        self.say("    %d/14 modules load%s" % (len(registry.manifests()) - len(bad), ("; FAILED: " + ", ".join(bad)) if bad else ""))
        self.failed = self.failed or bool(bad)
        self.step("Status line (optional)")
        if "--statusline" in self.args:
            self.install_statusline(settings)
        else:
            self.say("    skipped (re-run with --statusline to enable; an existing status line is preserved by chaining)")
        self.step("Diagnostics")
        env = dict(os.environ, TOKENMASTER_NO_BACKGROUND="1")
        scratch = None
        if self.dry:                                    # a dry run must not create the data directory
            import tempfile
            scratch = tempfile.mkdtemp(prefix="tm-dryrun-")
            env["TOKENMASTER_HOME"] = scratch
        r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "tm.py"), "doctor"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", env=env)
        if scratch:
            shutil.rmtree(scratch, ignore_errors=True)
        for line in (r.stdout or "").splitlines():
            if not line.startswith("[ OK ]"):
                self.say("    " + line)
        self.failed = self.failed or r.returncode != 0
        return self.finish(1 if self.failed else 0)

    def uninstall(self):
        self.step("Uninstall TokenMaster AI")
        installed, market = self.plugin_state()
        if installed:
            cmd = ["plugin", "uninstall", REF, "--scope", self.scope, "--yes"]
            if "--purge-data" not in self.args:
                cmd.append("--keep-data")
            self.claude(*cmd)
        else:
            self.say("    plugin not installed")
        if market:
            self.claude("plugin", "marketplace", "remove", MARKET)
        self.step("Status line")
        self.remove_statusline()
        self.step("Data")
        home = self.home()
        if "--purge-data" in self.args:
            if not self.yes and not self.dry:
                self.say("    --purge-data deletes %s (memory, index, statistics, backups). Re-run with --yes to confirm." % home)
                return self.finish(2)
            if self.dry:
                self.say("    would delete %s" % home)
            else:
                keep = self.backup_dir
                for name in os.listdir(home):
                    p = os.path.join(home, name)
                    if keep and os.path.commonpath([p, keep]) == p:
                        continue                        # keep the backup taken during this very run
                    shutil.rmtree(p, ignore_errors=True) if os.path.isdir(p) else os.remove(p)
                self.say("    deleted TokenMaster data in %s" % home)
        else:
            self.say("    kept: %s (delete it with --purge-data --yes)" % home)
        return self.finish(0)

    def rollback(self):
        self.step("Rollback to the most recent backup")
        base = os.path.join(self.home(), "backups")
        stamps = sorted(d for d in os.listdir(base) if os.path.isfile(os.path.join(base, d, "manifest.json"))) if os.path.isdir(base) else []
        if not stamps:
            self.say("    no backup found in %s" % base)
            return self.finish(1)
        with open(os.path.join(base, stamps[-1], "manifest.json"), encoding="utf-8") as fh:
            manifest = json.load(fh)
        for f in manifest["files"]:
            if self.dry:
                self.say("    would restore %s from %s" % (f["original"], f["backup"]))
            else:
                shutil.copy2(f["backup"], f["original"])
                self.say("    restored %s" % f["original"])
        installed, _ = self.plugin_state()
        if installed:
            self.claude("plugin", "uninstall", REF, "--scope", self.scope, "--keep-data", "--yes")
        return self.finish(0)

    def finish(self, code):
        self.step("Report")
        status = {0: "SUCCESS", 2: "CONFIRMATION NEEDED"}.get(code, "FAILED")
        self.say("    result: %s%s" % (status, " (dry run: nothing was changed)" if self.dry else ""))
        if not self.dry:
            try:
                path = os.path.join(self.home(), "install-report-%s.md" % datetime.datetime.now().strftime("%Y%m%d-%H%M%S"))
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write("# TokenMaster AI installer report\n\n```\n%s\n```\n" % "\n".join(self.report))
                print("    report: %s" % path)
            except OSError:
                pass
        if code == 0 and not any(a in self.args for a in ("--uninstall", "--rollback")):
            print("\nNext: start a new Claude Code session, then run  /%s:tokenmaster status" % PLUGIN)
        return code


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if "-h" in args or "--help" in args:
        print(__doc__)
        return 0
    inst = Installer(args)
    print("TokenMaster AI installer%s" % (" - DRY RUN" if inst.dry else ""))
    if "--uninstall" in args:
        return inst.uninstall()
    if "--rollback" in args:
        return inst.rollback()
    mode = "update" if "--update" in args else ("reinstall" if "--reinstall" in args else ("repair" if "--repair" in args else "install"))
    if mode == "repair":
        mode = "reinstall"
    return inst.install(mode)


if __name__ == "__main__":
    sys.exit(main())
