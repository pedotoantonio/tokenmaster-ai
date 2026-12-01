"""Shared test fixtures: every test runs against a throw-away data directory
and a throw-away project, never against the user's real TokenMaster data."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for p in (ROOT, os.path.join(ROOT, "benchmarks"), os.path.join(ROOT, "scripts")):
    if p not in sys.path:
        sys.path.insert(0, p)

from core import config, engine, registry  # noqa: E402


class TMTestCase(unittest.TestCase):
    mode = "balanced"

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tm-test-")
        self.home = os.path.join(self.tmp, "home")
        self.project = os.path.join(self.tmp, "project")
        os.makedirs(self.project)
        os.makedirs(os.path.join(self.project, ".git"))        # marks the project root
        self._env = {k: os.environ.get(k) for k in ("TOKENMASTER_HOME", "TOKENMASTER_MODE", "CLAUDE_PROJECT_DIR", "TOKENMASTER_DISABLE")}
        os.environ["TOKENMASTER_HOME"] = self.home
        os.environ["CLAUDE_PROJECT_DIR"] = self.project
        os.environ.pop("TOKENMASTER_MODE", None)
        os.environ.pop("TOKENMASTER_DISABLE", None)
        os.environ["TOKENMASTER_NO_BACKGROUND"] = "1"
        self.session = "sess-1"
        if self.mode:
            config.set_value("mode", self.mode)
        self.hook("SessionStart", source="startup")

    def tearDown(self):
        for k, v in self._env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(self.tmp, ignore_errors=True)

    # -- helpers ---------------------------------------------------------------
    def hook(self, event, session=None, **payload):
        payload.setdefault("session_id", session or self.session)
        payload.setdefault("cwd", self.project)
        payload.setdefault("hook_event_name", event)
        return engine.handle(event, payload)

    def hso(self, result):
        return (result or {}).get("hookSpecificOutput", {}) if isinstance(result, dict) else {}

    def ctx(self):
        c = engine.cli_context(self.project)
        self.addCleanup(c.close)
        return c

    def write(self, rel, text):
        path = os.path.join(self.project, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        return path

    def read_tool(self, path, offset=None, limit=None):
        """Simulate a complete Read round trip (PreToolUse then PostToolUse)."""
        ti = {"file_path": path}
        if offset:
            ti["offset"] = offset
        if limit:
            ti["limit"] = limit
        pre = self.hook("PreToolUse", tool_name="Read", tool_input=ti)
        if self.hso(pre).get("permissionDecision") == "deny":
            return pre
        with open(path, encoding="utf-8") as fh:
            lines = fh.read().split("\n")
        n = len(lines) if not limit else min(limit, len(lines))
        self.hook("PostToolUse", tool_name="Read", tool_input=ti,
                  tool_response={"type": "text", "file": {"filePath": path, "content": "x", "numLines": n, "startLine": offset or 1,
                                                          "totalLines": len(lines)}})
        return pre

    def tm(self, *args, stdin=None):
        env = dict(os.environ)
        r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "tm.py")] + list(args), cwd=self.project,
                           capture_output=True, input=stdin, env=env, timeout=120)
        return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")


def load(module_id):
    return registry.load(module_id)


def dumps(obj):
    return json.dumps(obj).encode("utf-8")
