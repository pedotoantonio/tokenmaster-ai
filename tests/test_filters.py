import re
import unittest

from helpers import TMTestCase, load  # noqa: F401  (helpers sets sys.path)
import corpus
from core import shell, tokens


class FilterQualityGate(unittest.TestCase):
    """No level may drop a line the corpus marks as essential."""

    def setUp(self):
        self.g = load("security-guardian")
        self.t = load("terminal-optimizer")

    def _run(self, level, cap):
        total_o = total_n = 0
        for case in corpus.all_cases():
            new, meta = self.t.optimize_text(case["text"], case["command"], level, cap, self.g)
            for needle in case["must_keep"]:
                self.assertIn(needle, new, "%s lost %r at level %d" % (case["name"], needle, level))
            total_o += tokens.estimate(case["text"])
            total_n += tokens.estimate(new)
        return total_o, total_n

    def test_level1(self):
        self._run(1, 400)

    def test_level2_saves_substantially(self):
        o, n = self._run(2, 250)
        self.assertLess(n, o * 0.5)

    def test_level3(self):
        self._run(3, 60)

    def test_content_commands_are_verbatim(self):
        case = corpus.git_diff_small()
        new, meta = self.t.optimize_text(case["text"], case["command"], 3, 200, self.g)
        self.assertTrue(meta["content"])
        self.assertEqual(new.split("\n"), case["text"].rstrip("\n").split("\n")[:len(new.split("\n"))])

    def test_piped_and_sql_output_is_content(self):
        self.assertTrue(self.t.classify("npm test | tail -50", self.g)[1])
        self.assertTrue(self.t.classify('psql -c "select 1"', self.g)[1])
        self.assertFalse(self.t.classify("cd app && npm install", self.g)[1])
        self.assertEqual(self.t.classify("cd app && npm install", self.g)[0], "npm")

    def test_unknown_command_output_within_cap_keeps_every_row(self):
        rows = "\n".join("user %d: score %d" % (i, i * 7 % 100) for i in range(180))
        new, meta = self.t.optimize_text(rows, "python3 report.py", 2, 250, self.g)
        self.assertEqual(new, rows)
        longer = "\n".join("user %d: score %d" % (i, i * 7 % 100) for i in range(900))
        new, _ = self.t.optimize_text(longer, "python3 report.py", 2, 250, self.g)
        self.assertIn("similar lines omitted", new)

    def test_nothing_is_invented(self):
        """Every output line is an input line, an input line with a count
        suffix, or an explicit omission marker."""
        f = self.t._filters()
        marker = re.compile(r"^\s+\.\.\. \[\d+ .*omitted\]$|^\[diagnostics by code: ")
        for case in corpus.all_cases():
            new, _ = self.t.optimize_text(case["text"], case["command"], 3, 80, self.g)
            src = set(f.clean(case["text"]))
            for line in new.split("\n"):
                base = re.sub(r"  \[x\d+( similar)?\]$", "", line)
                self.assertTrue(line in src or base in src or marker.match(line) or not line.strip(),
                                "%s: invented line %r" % (case["name"], line))

    def test_ansi_and_carriage_returns(self):
        f = self.t._filters()
        text = "\x1b[32mok\x1b[0m\nDownloading 10%\rDownloading 55%\rDownloading 100%\n\n\n\nend\x1b[K"
        self.assertEqual(f.clean(text), ["ok", "Downloading 100%", "", "end"])

    def test_errors_survive_truncation(self):
        f = self.t._filters()
        lines = ["line %d" % i for i in range(1000)]
        lines[500] = "ValueError: boom at step 500"
        out, omitted = f.truncate(lines, 40, self.g.IMPORTANT)
        self.assertIn("ValueError: boom at step 500", out)
        self.assertIn("line 499", out)                      # context before the diagnostic
        self.assertLessEqual(len(out), 46)
        self.assertGreater(omitted, 900)

    def test_distinct_errors_are_not_merged(self):
        f = self.t._filters()
        lines = ["src/a.ts(%d,1): error TS2322: bad" % i for i in range(10)]
        self.assertEqual(f.collapse_similar(lines, important=self.g.IMPORTANT), lines)
        noise = ["step %d done" % i for i in range(10)]
        self.assertEqual(len(f.collapse_similar(noise, important=self.g.IMPORTANT)), 3)


class ShellAnalysis(unittest.TestCase):
    def test_readonly(self):
        ro = ["git status", "git log --oneline -5", "ls -la", "cat a.txt | grep x", "cd src && git diff", "rg foo src/",
              "docker ps", "kubectl get pods -n prod", "git branch", "FOO=1 git status"]
        rw = ["rm -rf build", "git commit -m x", "npm install", "echo hi > file.txt", "git branch -D old new", "pytest",
              "find . -name '*.pyc' -delete", "ls $(rm -rf x)", "sed -i s/a/b/ f", "python script.py", ""]
        for c in ro:
            self.assertTrue(shell.is_readonly(c), c)
        for c in rw:
            self.assertFalse(shell.is_readonly(c), c)

    def test_segments_respect_quotes(self):
        info = shell.analyze("git commit -m 'a && b; c | d' && npm test")
        self.assertEqual(len(info["segments"]), 2)
        self.assertFalse(info["pipe"])
        self.assertEqual(info["primary"][0], "npm")

    def test_wrappers_and_paths(self):
        self.assertEqual(shell.family_tokens("sudo -E /usr/bin/docker build .")[:2], ["docker", "build"])
        self.assertEqual(shell.family_tokens("python -m pytest -q")[0], "pytest")
        self.assertEqual(shell.family_tokens("npx jest --ci")[0], "jest")
        self.assertEqual(shell.family_tokens(r"C:\tools\cargo.exe test")[:2], ["cargo", "test"])

    def test_redirect_to_devnull_is_not_a_write(self):
        self.assertTrue(shell.is_readonly("git status 2>/dev/null"))
        self.assertTrue(shell.is_readonly("ls 2>&1"))


if __name__ == "__main__":
    unittest.main()
