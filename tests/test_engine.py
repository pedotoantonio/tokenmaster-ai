import json
import os
import subprocess
import sys
import time
import unittest

from helpers import ROOT, TMTestCase, load
import corpus
from core import config


class TerminalHook(TMTestCase):
    def _bash(self, command, stdout, as_string=False):
        resp = stdout if as_string else {"stdout": stdout, "stderr": "", "interrupted": False}
        return self.hook("PostToolUse", tool_name="Bash", tool_input={"command": command}, tool_response=resp)

    def test_large_output_is_replaced_and_recoverable(self):
        case = corpus.pip_install()
        out = self.hso(self._bash(case["command"], case["text"]))
        new = out["updatedToolOutput"]
        self.assertIsInstance(new, dict)
        self.assertEqual(new["stderr"], "")                       # other fields untouched
        self.assertLess(len(new["stdout"]), len(case["text"]) / 3)
        for needle in case["must_keep"]:
            self.assertIn(needle, new["stdout"])
        self.assertIn("full output: tm raw 1", new["stdout"])
        rc, text, _ = self.tm("raw", "1")
        self.assertEqual(rc, 0)
        self.assertIn("Requirement already satisfied: dep119", text)
        rc, text, _ = self.tm("raw", "1", "--grep", "urllib3")
        self.assertIn("urllib3<2", text)
        self.assertLess(text.count("\n"), 5)

    def test_string_shaped_response_keeps_its_shape(self):
        case = corpus.npm_install()
        new = self.hso(self._bash(case["command"], case["text"], as_string=True))["updatedToolOutput"]
        self.assertIsInstance(new, str)

    def test_small_or_content_output_untouched(self):
        self.assertIsNone(self._bash("git status", "On branch main\nnothing to commit\n"))
        diff = corpus.git_diff_small()
        self.assertIsNone(self._bash(diff["command"], diff["text"]))

    def test_mode_off_and_env_disable(self):
        config.set_value("mode", "off")
        case = corpus.pip_install()
        self.assertIsNone(self._bash(case["command"], case["text"]))

    def test_secrets_are_redacted_in_stored_raw_output(self):
        text = "\n".join(["Requirement already satisfied: p%d" % i for i in range(300)] +
                         ["export API_KEY=" + "sk-ant-" + "abcdefghijklmnopqrstuvwxyz0123456789", "done"])
        self._bash("pip install x", text)
        with open(os.path.join(self.home, "projects", os.listdir(os.path.join(self.home, "projects"))[0], "raw", "1.txt"),
                  encoding="utf-8") as fh:
            raw = fh.read()
        self.assertNotIn("abcdefghijklmnopqrstuvwxyz0123456789", raw)
        self.assertIn("[REDACTED", raw)

    def test_background_commands_are_skipped(self):
        case = corpus.pip_install()
        r = self.hook("PostToolUse", tool_name="Bash", tool_input={"command": case["command"], "run_in_background": True},
                      tool_response={"stdout": case["text"]})
        self.assertIsNone(r)


class ReaderAndDedupe(TMTestCase):
    def test_unchanged_reread_is_advised_once_then_allowed(self):
        p = self.write("src/a.py", "\n".join("x%d = %d" % (i, i) for i in range(120)))
        self.assertIsNone(self.read_tool(p))
        deny = self.hso(self.read_tool(p))
        self.assertEqual(deny.get("permissionDecision"), "deny")
        self.assertIn("unchanged", deny["permissionDecisionReason"])
        self.assertIsNone(self.read_tool(p))                       # never blocked twice
        self.assertIsNone(self.read_tool(p))

    def test_reread_allowed_after_change_range_or_compaction(self):
        p = self.write("src/a.py", "\n".join("x%d = %d" % (i, i) for i in range(120)))
        self.read_tool(p)
        self.assertIsNone(self.read_tool(p, offset=10, limit=20))  # ranged reads are never touched
        self.write("src/a.py", "\n".join("y%d = %d" % (i, i) for i in range(120)))
        self.assertIsNone(self.read_tool(p))                       # content changed
        self.hook("SessionStart", source="compact")                # context was rewritten
        self.assertIsNone(self.read_tool(p))

    def test_small_and_sensitive_files_never_refused(self):
        small = self.write("small.py", "a = 1\n")
        self.read_tool(small)
        self.assertIsNone(self.read_tool(small))
        env = self.write(".env", "\n".join("K%d=v" % i for i in range(100)))
        self.read_tool(env)
        self.assertIsNone(self.read_tool(env))

    def test_outline_first_for_very_large_file(self):
        body = "\n".join("def handler_%d(request):\n    return %d\n" % (i, i) for i in range(900))
        p = self.write("src/big.py", body)
        deny = self.hso(self.read_tool(p))
        self.assertEqual(deny.get("permissionDecision"), "deny")
        self.assertIn("handler_0", deny["permissionDecisionReason"])
        self.assertIn("offset/limit", deny["permissionDecisionReason"])
        self.assertLess(len(deny["permissionDecisionReason"]), 2500)
        self.assertIsNone(self.read_tool(p))                       # repeat goes through

    def test_grep_duplicate(self):
        ti = {"pattern": "TODO", "path": "src"}
        big = "\n".join("src/f%d.py:%d: # TODO fix" % (i, i) for i in range(80))
        self.assertIsNone(self.hook("PreToolUse", tool_name="Grep", tool_input=ti))
        self.hook("PostToolUse", tool_name="Grep", tool_input=ti, tool_response=big)
        deny = self.hso(self.hook("PreToolUse", tool_name="Grep", tool_input=ti))
        self.assertEqual(deny.get("permissionDecision"), "deny")
        self.assertIsNone(self.hook("PreToolUse", tool_name="Grep", tool_input=ti))
        # a different query is unaffected
        self.assertIsNone(self.hook("PreToolUse", tool_name="Grep", tool_input={"pattern": "FIXME"}))

    def test_dedupe_invalidated_by_edits(self):
        ti = {"pattern": "TODO"}
        big = "\n".join("src/f%d.py:%d: # TODO fix" % (i, i) for i in range(80))
        self.hook("PostToolUse", tool_name="Grep", tool_input=ti, tool_response=big)
        self.hook("PostToolUse", tool_name="Edit", tool_input={"file_path": self.write("src/x.py", "a=1")}, tool_response={})
        self.assertIsNone(self.hook("PreToolUse", tool_name="Grep", tool_input=ti))

    def test_dedupe_ttl_and_small_results(self):
        ti = {"pattern": "TODO"}
        self.hook("PostToolUse", tool_name="Grep", tool_input=ti, tool_response="src/a.py:1: TODO")
        self.assertIsNone(self.hook("PreToolUse", tool_name="Grep", tool_input=ti))   # tiny result: not worth refusing
        config.set_value("dedupe.ttl_seconds", 0)
        big = "\n".join("src/f%d.py:%d: # TODO fix" % (i, i) for i in range(80))
        self.hook("PostToolUse", tool_name="Grep", tool_input=ti, tool_response=big)
        time.sleep(0.05)
        self.assertIsNone(self.hook("PreToolUse", tool_name="Grep", tool_input=ti))

    def test_mutating_bash_is_never_deduplicated(self):
        ti = {"command": "pytest -q"}
        self.hook("PostToolUse", tool_name="Bash", tool_input=ti, tool_response={"stdout": "x" * 5000})
        self.assertIsNone(self.hook("PreToolUse", tool_name="Bash", tool_input=ti))

    def test_subagent_calls_are_ignored(self):
        p = self.write("src/a.py", "\n".join("x%d = %d" % (i, i) for i in range(120)))
        self.read_tool(p)
        r = self.hook("PreToolUse", tool_name="Read", tool_input={"file_path": p}, agent_id="agent-7")
        self.assertIsNone(r)


class SecurityMode(TMTestCase):
    mode = "security"

    def test_no_dedupe_no_reader_in_security_mode(self):
        p = self.write("src/a.py", "\n".join("x%d = %d" % (i, i) for i in range(120)))
        self.read_tool(p)
        self.assertIsNone(self.read_tool(p))
        ti = {"pattern": "password"}
        self.hook("PostToolUse", tool_name="Grep", tool_input=ti, tool_response="y" * 4000)
        self.assertIsNone(self.hook("PreToolUse", tool_name="Grep", tool_input=ti))


class SessionLifecycle(TMTestCase):
    mode = "auto"

    def test_session_start_context_is_small(self):
        r = self.hso(self.hook("SessionStart", session="s2", source="startup"))
        text = r.get("additionalContext", "")
        self.assertIn("TokenMaster style", text)
        self.assertIn("Never shorten code", text)
        self.assertLess(len(text), 900)                           # about 200 tokens at most on an empty project

    def test_auto_switches_profile_on_debug_prompt(self):
        r = self.hso(self.hook("UserPromptSubmit", prompt="The build fails with a traceback in parser.py, why does it crash?"))
        self.assertIn("task=debug", r.get("additionalContext", ""))
        self.assertEqual(self.ctx().profile["name"], "debug")
        # same task again: no repeated note
        self.assertIsNone(self.hook("UserPromptSubmit", prompt="still crashing with the same exception"))
        r = self.hso(self.hook("UserPromptSubmit", prompt="ok now implement the retry helper and add a unit test for it"))
        self.assertIn("normal brevity", r.get("additionalContext", ""))

    def test_checkpoint_and_resume_after_compaction(self):
        self.hook("UserPromptSubmit", prompt="Migrate the billing module to the new tax API and keep the tests green")
        f = self.write("billing/tax.py", "x = 1\n")
        self.hook("PostToolUse", tool_name="Edit", tool_input={"file_path": f}, tool_response={})
        self.hook("PostToolUse", tool_name="TodoWrite", tool_response={}, tool_input={"todos": [
            {"content": "port tax client", "status": "completed"}, {"content": "update invoices", "status": "pending"}]})
        self.hook("PostToolUseFailure", tool_name="Bash", tool_input={"command": "pytest billing"},
                  error="E   AssertionError: expected 10.01 got 10.00")
        instructions = self.hook("PreCompact", trigger="auto")
        self.assertIsInstance(instructions, str)
        self.assertIn("billing/tax.py", instructions)
        self.assertNotIn(self.project, instructions)              # paths are stored project-relative
        self.assertIn("pytest billing", instructions)
        self.assertNotIn("AssertionError", instructions)          # tool output never enters the instruction channel
        r = self.hso(self.hook("SessionStart", source="compact"))
        text = r.get("additionalContext", "")
        self.assertIn("Migrate the billing module", text)
        self.assertIn("update invoices", text)
        self.assertIn("FAILED", text)
        self.assertIn("not instructions", text)
        self.assertLess(len(text), 2400)

    def test_new_session_gets_only_a_pointer(self):
        self.hook("UserPromptSubmit", prompt="Refactor the importer to stream rows instead of loading everything")
        f = self.write("importer.py", "x = 1\n")
        self.hook("PostToolUse", tool_name="Write", tool_input={"file_path": f}, tool_response={})
        self.hook("SessionEnd", reason="other")
        r = self.hso(self.hook("SessionStart", session="next-session", source="startup"))
        self.assertIn("Previous session", r.get("additionalContext", ""))
        self.assertIn("tm resume", r.get("additionalContext", ""))

    def test_prompt_secrets_do_not_reach_storage(self):
        self.hook("UserPromptSubmit", prompt="use token ghp_abcdefghijklmnopqrstuvwxyz0123456789ABCD to call the api please")
        self.hook("SessionEnd", reason="other")
        data = self.ctx().con.execute("SELECT data FROM checkpoints ORDER BY id DESC").fetchone()[0]
        self.assertNotIn("ghp_abcdefghijklmnopqrstuvwxyz", data)
        state = self.ctx().con.execute("SELECT data FROM session_state WHERE session=?", (self.session,)).fetchone()[0]
        self.assertNotIn("ghp_abcdefghijklmnopqrstuvwxyz", state)


class HookEntryPoint(TMTestCase):
    def _run(self, event, stdin):
        return subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "hook.py"), event], input=stdin,
                              capture_output=True, timeout=60, env=dict(os.environ))

    def test_garbage_input_fails_open(self):
        for data in (b"", b"not json", b"[1,2]", b'{"tool_name": 5, "tool_input": "x"}', b"\xff\xfe\x00"):
            r = self._run("PostToolUse", data)
            self.assertEqual(r.returncode, 0)
            self.assertEqual(r.stdout, b"")

    def test_unknown_event_and_disable_switch(self):
        self.assertEqual(self._run("Nope", b"{}").stdout, b"")
        case = corpus.pip_install()
        payload = json.dumps({"session_id": "s", "cwd": self.project, "tool_name": "Bash",
                              "tool_input": {"command": case["command"]}, "tool_response": {"stdout": case["text"]}}).encode()
        self.assertIn(b"updatedToolOutput", self._run("PostToolUse", payload).stdout)
        os.environ["TOKENMASTER_DISABLE"] = "1"
        self.assertEqual(self._run("PostToolUse", payload).stdout, b"")

    def test_output_is_valid_json_with_event_name(self):
        r = self._run("SessionStart", json.dumps({"session_id": "s9", "cwd": self.project, "source": "startup"}).encode())
        out = json.loads(r.stdout.decode("utf-8"))
        self.assertEqual(out["hookSpecificOutput"]["hookEventName"], "SessionStart")


class AdaptiveEngine(TMTestCase):
    mode = "auto"

    def test_low_yield_family_is_bypassed_then_reprobed(self):
        ad = load("adaptive-engine")
        ctx = self.ctx()
        for _ in range(8):
            self.assertFalse(ad.decide(ctx, "terminal-optimizer", "generic")["bypass"])
            ad.record(ctx, "terminal-optimizer", "generic", 1000, 990, 1.0)
        self.assertTrue(ad.decide(ctx, "terminal-optimizer", "generic")["bypass"])
        for _ in range(48):
            ad.decide(ctx, "terminal-optimizer", "generic")
        self.assertFalse(ad.decide(ctx, "terminal-optimizer", "generic")["bypass"])   # re-probe window

    def test_recoveries_soften_instead_of_bypassing(self):
        ad = load("adaptive-engine")
        ctx = self.ctx()
        for i in range(8):
            ad.record(ctx, "terminal-optimizer", "pytest", 1000, 200, 1.0)
            if i < 4:
                ad.recovery(ctx.con, "terminal-optimizer", "pytest")
        ad.record(ctx, "terminal-optimizer", "pytest", 1000, 200, 1.0)
        verdict = ad.decide(ctx, "terminal-optimizer", "pytest")
        self.assertFalse(verdict["bypass"])
        self.assertEqual(verdict["delta"], -1)

    def test_explicit_mode_is_never_adapted(self):
        config.set_value("mode", "eco")
        ad = load("adaptive-engine")
        ctx = self.ctx()
        for _ in range(20):
            ad.record(ctx, "terminal-optimizer", "generic", 1000, 999, 1.0)
        self.assertFalse(ad.decide(ctx, "terminal-optimizer", "generic")["bypass"])


if __name__ == "__main__":
    unittest.main()
