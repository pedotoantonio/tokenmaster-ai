import json
import os
import shutil
import subprocess
import sys
import unittest

from helpers import ROOT, TMTestCase
import installer
import package
from core import config


class StatusLineIntegration(TMTestCase):
    """The installer's only edit to user settings: must be idempotent and reversible."""

    def setUp(self):
        super().setUp()
        self.cdir = os.path.join(self.tmp, "claude")
        os.makedirs(self.cdir)
        self._cfg = os.environ.get("CLAUDE_CONFIG_DIR")
        os.environ["CLAUDE_CONFIG_DIR"] = self.cdir
        self.settings = os.path.join(self.cdir, "settings.json")

    def tearDown(self):
        if self._cfg is None:
            os.environ.pop("CLAUDE_CONFIG_DIR", None)
        else:
            os.environ["CLAUDE_CONFIG_DIR"] = self._cfg
        super().tearDown()

    def _write(self, data):
        with open(self.settings, "w", encoding="utf-8") as fh:
            json.dump(data, fh)

    def _read(self):
        with open(self.settings, encoding="utf-8") as fh:
            return json.load(fh)

    def test_existing_statusline_is_chained_and_restored(self):
        original = {"theme": "dark", "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "echo mine"}]}]},
                    "statusLine": {"type": "command", "command": "echo custom-line", "padding": 2}}
        self._write(original)
        inst = installer.Installer(["--statusline"])
        inst.install_statusline(inst.load_settings())
        after = self._read()
        self.assertIn("statusline.py", after["statusLine"]["command"])
        self.assertEqual(after["hooks"], original["hooks"])                 # user hooks untouched
        self.assertEqual(after["theme"], "dark")
        self.assertEqual(config.load()["statusline"]["chain"], "echo custom-line")
        backups = os.listdir(os.path.join(self.home, "backups"))
        self.assertEqual(len(backups), 1)
        with open(os.path.join(self.home, "backups", backups[0], "settings.json"), encoding="utf-8") as fh:
            self.assertEqual(json.load(fh), original)
        # idempotent
        inst2 = installer.Installer(["--statusline"])
        inst2.install_statusline(inst2.load_settings())
        self.assertEqual(self._read(), after)
        self.assertEqual(config.load()["statusline"]["chain"], "echo custom-line")
        # the chained command really runs and is appended
        rc, out, _ = self.tm("statusline", stdin=b'{"model": {"display_name": "Sonnet"}}')
        self.assertTrue(out.rstrip().endswith("| custom-line"), out)
        # reversible
        installer.Installer(["--uninstall"]).remove_statusline()
        self.assertEqual(self._read(), original)
        self.assertEqual(config.load()["statusline"]["chain"], "")

    def test_no_previous_statusline_and_foreign_one_untouched(self):
        self._write({"theme": "dark"})
        inst = installer.Installer(["--statusline"])
        inst.install_statusline(inst.load_settings())
        self.assertIn("statusLine", self._read())
        installer.Installer([]).remove_statusline()
        self.assertEqual(self._read(), {"theme": "dark"})
        self._write({"statusLine": {"type": "command", "command": "echo someone-else"}})
        installer.Installer([]).remove_statusline()
        self.assertEqual(self._read()["statusLine"]["command"], "echo someone-else")

    def test_dry_run_changes_nothing(self):
        self._write({"theme": "dark"})
        inst = installer.Installer(["--statusline", "--dry-run"])
        inst.install_statusline(inst.load_settings())
        self.assertEqual(self._read(), {"theme": "dark"})
        self.assertFalse(os.path.isdir(os.path.join(self.home, "backups")))

    def test_rollback_restores_backup(self):
        self._write({"theme": "dark"})
        inst = installer.Installer(["--statusline"])
        inst.install_statusline(inst.load_settings())
        inst2 = installer.Installer(["--rollback"])
        inst2.plugin_state = lambda: (False, False)          # do not call the real CLI in a unit test
        inst2.rollback()
        self.assertEqual(self._read(), {"theme": "dark"})


class Packaging(unittest.TestCase):
    def test_manifests_are_consistent(self):
        with open(os.path.join(ROOT, ".claude-plugin", "plugin.json"), encoding="utf-8") as fh:
            plugin = json.load(fh)
        with open(os.path.join(ROOT, ".claude-plugin", "marketplace.json"), encoding="utf-8") as fh:
            market = json.load(fh)
        from core import __version__
        self.assertEqual(plugin["name"], "tokenmaster-ai")
        self.assertEqual(plugin["version"], __version__)
        self.assertEqual(market["plugins"][0]["name"], plugin["name"])
        self.assertTrue(market["plugins"][0]["source"].startswith("./"))
        with open(os.path.join(ROOT, "hooks", "hooks.json"), encoding="utf-8") as fh:
            hooks = json.load(fh)["hooks"]
        from core import engine
        self.assertEqual(set(hooks), set(engine.HANDLERS))
        for event, groups in hooks.items():
            for g in groups:
                for h in g["hooks"]:
                    self.assertIn("${CLAUDE_PLUGIN_ROOT}/scripts/hook.py", h["command"])
                    self.assertIn(" %s" % event, h["command"])
                    self.assertLessEqual(h["timeout"], 15)

    def test_skill_is_light_and_references_exist(self):
        skill = os.path.join(ROOT, "skills", "tokenmaster", "SKILL.md")
        with open(skill, encoding="utf-8") as fh:
            text = fh.read()
        self.assertLess(len(text), 2200, "SKILL.md must stay small (it is loaded on every invocation)")
        self.assertIn("name: tokenmaster", text)
        import re
        for rel in re.findall(r"\]\(([^)]+\.md)\)", text):
            self.assertTrue(os.path.isfile(os.path.join(os.path.dirname(skill), rel)), rel)

    def test_every_module_has_manifest_and_code(self):
        from core import registry
        mf = registry.manifests()
        self.assertEqual(sorted(m["number"] for m in mf.values()), list(range(1, 15)))
        for mid, m in mf.items():
            mod = registry.load(mid)
            from core import engine as eng
            for event in m["events"]:
                self.assertTrue(callable(getattr(mod, eng.HANDLERS[event], None)), "%s lacks handler for %s" % (mid, event))

    def test_checksum_roundtrip(self):
        import tempfile
        tmp = tempfile.mkdtemp(prefix="tm-pkg-")
        try:
            dst = os.path.join(tmp, "copy")
            shutil.copytree(ROOT, dst, ignore=shutil.ignore_patterns(".git", "__pycache__", "dist", "results"))
            package.write_checksums(dst)
            self.assertEqual(package.verify(dst), [])
            with open(os.path.join(dst, "core", "tokens.py"), "a", encoding="utf-8") as fh:
                fh.write("# tampered\n")
            self.assertEqual(package.verify(dst), ["modified: core/tokens.py"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_no_network_or_dynamic_code_in_runtime(self):
        """Local-first guarantee: the runtime never imports a network client and
        never evaluates dynamic code. (`tm update --check` shells out to git
        only when the user asks; the dashboard only listens on loopback.)"""
        import re
        banned = re.compile(r"^\s*(import|from)\s+(urllib\.request|http\.client|requests|socket|ftplib|smtplib|telnetlib)\b|"
                            r"\b(eval|exec)\s*\(|os\.system\s*\(|shell\s*=\s*True")
        allowed = {os.path.join("scripts", "statusline.py"),      # runs the user's own previous status line command
                   os.path.join("dashboard", "server.py")}        # loopback HTTP server
        for base in ("core", "modules", "scripts", "adapters", "dashboard"):
            for dirpath, _, files in os.walk(os.path.join(ROOT, base)):
                for fn in files:
                    if not fn.endswith(".py"):
                        continue
                    path = os.path.join(dirpath, fn)
                    rel = os.path.relpath(path, ROOT)
                    if rel in allowed:
                        continue
                    with open(path, encoding="utf-8") as fh:
                        for n, line in enumerate(fh, 1):
                            if "spec.loader.exec_module" in line:
                                continue
                            self.assertIsNone(banned.search(line), "%s:%d: %s" % (rel, n, line.strip()))


class TreeSitterAdapter(unittest.TestCase):
    def test_adapter_is_optional(self):
        from adapters import treesitter_adapter as ts
        if not ts.available():
            self.assertIsNone(ts.parse("function a() {}", "javascript"))
            self.skipTest("tree-sitter grammar bundle not installed: adapter unverified here")
        syms, _ = ts.parse("class A { m() {} }\nfunction f() {}\n", "javascript")
        self.assertEqual({s[0] for s in syms}, {"A", "m", "f"})


if __name__ == "__main__":
    unittest.main()
