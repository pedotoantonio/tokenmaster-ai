import json
import os
import sys
import threading
import unittest
import urllib.error
import urllib.request

from helpers import ROOT, TMTestCase
import corpus
from core import config

sys.path.insert(0, os.path.join(ROOT, "dashboard"))
import server  # noqa: E402


class Dashboard(TMTestCase):
    def setUp(self):
        super().setUp()
        case = corpus.pip_install()
        self.hook("PostToolUse", tool_name="Bash", tool_input={"command": case["command"]}, tool_response={"stdout": case["text"]})
        self.srv = server.make_server("127.0.0.1", 0)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.pid = os.listdir(os.path.join(self.home, "projects"))[0]

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        super().tearDown()

    def req(self, path, body=None, token=True, headers=None):
        h = {"X-TM-Token": server.TOKEN} if token else {}
        if body is not None:
            h["Content-Type"] = "application/json"
        h.update(headers or {})
        r = urllib.request.Request("http://127.0.0.1:%d%s" % (self.port, path), headers=h,
                                   data=json.dumps(body).encode() if body is not None else None)
        try:
            with urllib.request.urlopen(r, timeout=30) as resp:
                return resp.status, resp.read(), dict(resp.headers)
        except urllib.error.HTTPError as e:
            return e.code, e.read(), dict(e.headers)

    def test_access_control(self):
        self.assertEqual(self.req("/api/projects", token=False)[0], 401)
        self.assertEqual(self.req("/")[0], 403)                                   # page needs the token in the URL
        self.assertEqual(self.req("/api/projects", headers={"Host": "evil.example.com"})[0], 403)   # DNS rebinding
        self.assertEqual(self.req("/api/mode", {"mode": "eco", "scope": "global"}, token=False)[0], 403)
        self.assertEqual(self.req("/api/mode", {"mode": "eco", "scope": "global"}, headers={"Origin": "https://evil.example.com"})[0], 403)
        r = urllib.request.Request("http://127.0.0.1:%d/api/mode" % self.port, data=b"mode=eco",
                                   headers={"X-TM-Token": server.TOKEN, "Content-Type": "text/plain"})
        with self.assertRaises(urllib.error.HTTPError) as cm:
            urllib.request.urlopen(r, timeout=30)
        self.assertEqual(cm.exception.code, 415)
        self.assertEqual(config.load()["mode"], "balanced")                        # nothing changed

    def test_page_is_self_contained(self):
        code, body, headers = self.req("/?t=" + server.TOKEN)
        self.assertEqual(code, 200)
        html = body.decode("utf-8")
        self.assertIn("default-src 'none'", headers["Content-Security-Policy"])
        import re
        self.assertEqual(re.findall(r"""(?:src|href)\s*=\s*["']https?://""", html), [])
        self.assertNotIn("@import", html)
        self.assertNotIn(server.TOKEN, html)                                       # the token is never written into the page

    def test_overview_and_actions(self):
        code, body, _ = self.req("/api/projects")
        projects = json.loads(body)["projects"]
        self.assertEqual(projects[0]["id"], self.pid)
        code, body, _ = self.req("/api/overview?project=%s&days=30" % self.pid)
        ov = json.loads(body)
        self.assertEqual(code, 200)
        self.assertGreater(ov["estimated"]["saved"], 1000)
        self.assertEqual(len(ov["modules"]), 14)
        self.assertEqual(ov["status"]["mode"], "balanced")
        self.assertEqual(self.req("/api/mode", {"mode": "eco", "scope": "project", "project": self.pid})[0], 200)
        self.assertEqual(config.load(self.project)["mode"], "eco")
        self.assertEqual(self.req("/api/mode", {"mode": "warp", "scope": "project", "project": self.pid})[0], 400)
        self.assertIn("error", json.loads(self.req("/api/module", {"id": "security-guardian", "enabled": False, "project": self.pid})[1]))
        self.assertEqual(self.req("/api/overview?project=nope")[0], 200)
        self.assertIn("error", json.loads(self.req("/api/overview?project=nope")[1]))
        code, body, _ = self.req("/api/report?project=%s" % self.pid)
        self.assertIn("# TokenMaster report", json.loads(body)["markdown"])
        self.assertEqual(self.req("/api/nothing")[0], 404)


if __name__ == "__main__":
    unittest.main()
