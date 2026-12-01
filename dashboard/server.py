#!/usr/bin/env python3
"""TokenMaster local dashboard (optional, off unless you start it: `tm dashboard`).

Security model
  * binds to 127.0.0.1 by default; another address is used only if the user
    set `dashboard.host` in the GLOBAL config (a repository file cannot);
  * every API call needs the random per-run token (X-TM-Token header); the
    token is printed in the terminal as part of the URL and never stored;
  * the Host header must be a loopback name (DNS-rebinding protection) and
    state-changing requests must be same-origin POSTs with a JSON body;
  * no external resources: the page is one self-contained HTML file;
  * no model calls: everything is read from the local SQLite databases.
"""
import json
import os
import secrets
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from core import __version__, config, engine, paths, registry  # noqa: E402

TOKEN = secrets.token_urlsafe(24)
LOOPBACK = ("127.0.0.1", "localhost", "[::1]")
_lock = threading.Lock()


def _project_root(pid: str):
    for p in paths.all_projects():
        if p["id"] == pid and p.get("path"):
            return p["path"]
    return None


def _ctx(pid: str):
    root = _project_root(pid)
    return engine.cli_context(root) if root else None


def api_projects(_q):
    out = []
    for p in paths.all_projects():
        out.append({"id": p["id"], "name": p.get("name") or p["id"], "path": p.get("path", "")})
    return {"version": __version__, "projects": out, "mode_global": config.load().get("mode"), "modes": config.MODES}


def api_overview(q):
    ctx = _ctx(q.get("project", ""))
    if ctx is None:
        return {"error": "unknown project"}
    try:
        days = max(1, min(int(q.get("days", 30)), 365))
        ta = registry.load("token-analytics")
        ov = ta.overview(ctx, days)
        con = ctx.con
        ov["status"] = {
            "mode": ctx.cfg["mode"], "profile": ctx.profile, "task": ctx.state.get("task"),
            "index": {"files": con.execute("SELECT COUNT(*) FROM files").fetchone()[0],
                      "symbols": con.execute("SELECT COUNT(*) FROM symbols").fetchone()[0],
                      "langs": [list(r) for r in con.execute("SELECT lang, COUNT(*) FROM files GROUP BY lang ORDER BY 2 DESC LIMIT 8")]},
            "memory": con.execute("SELECT COUNT(*) FROM memory").fetchone()[0],
            "checkpoints": con.execute("SELECT COUNT(*) FROM checkpoints").fetchone()[0],
            "context": registry.load("context-manager").context_status(ctx)}
        ov["modules"] = registry.status(ctx.cfg)
        ov["adaptive"] = registry.load("adaptive-engine").table(con)
        return ov
    finally:
        ctx.close()


def api_memory(q):
    ctx = _ctx(q.get("project", ""))
    if ctx is None:
        return {"error": "unknown project"}
    try:
        rows = ctx.con.execute("SELECT id, kind, title, content, version, updated FROM memory ORDER BY updated DESC LIMIT 300")
        return {"entries": [dict(r) for r in rows]}
    finally:
        ctx.close()


def api_logs(_q):
    try:
        with open(paths.log_file(), encoding="utf-8", errors="replace") as fh:
            return {"lines": fh.read().splitlines()[-200:]}
    except OSError:
        return {"lines": []}


def api_benchmark(_q):
    try:
        with open(os.path.join(ROOT, "benchmarks", "results", "latest.json"), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {"missing": True}


def api_doctor(_q):
    import subprocess
    r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "tm.py"), "doctor", "--json"], capture_output=True,
                       timeout=90, env=dict(os.environ, TOKENMASTER_NO_BACKGROUND="1"))
    try:
        return {"checks": json.loads(r.stdout.decode("utf-8", "replace"))}
    except ValueError:
        return {"checks": [], "error": "doctor produced no output"}


def api_update(_q):
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    import package
    try:
        with open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8") as fh:
            changelog = fh.read()[:6000]
    except OSError:
        changelog = ""
    return {"version": __version__, "integrity": package.verify(ROOT), "changelog": changelog,
            "how": "claude plugin update tokenmaster-ai@tokenmaster"}


def api_report(q):
    ctx = _ctx(q.get("project", ""))
    if ctx is None:
        return {"error": "unknown project"}
    try:
        ta = registry.load("token-analytics")
        return {"markdown": ta.render_markdown(ta.overview(ctx, max(1, min(int(q.get("days", 30)), 365))))}
    finally:
        ctx.close()


def post_mode(b):
    mode, scope = str(b.get("mode", "")), b.get("scope")
    root = _project_root(str(b.get("project", ""))) if scope != "global" else None
    if scope != "global" and not root:
        return {"error": "unknown project"}
    from pathlib import Path
    config.set_value("mode", mode, Path(root) if root else None)
    return {"ok": True}


def post_module(b):
    mid = str(b.get("id", ""))
    if mid not in registry.manifests() or mid == "security-guardian":
        return {"error": "this module cannot be changed"}
    root = _project_root(str(b.get("project", "")))
    if not root:
        return {"error": "unknown project"}
    from pathlib import Path
    config.set_value("modules.%s.enabled" % mid, bool(b.get("enabled")), Path(root))
    return {"ok": True}


def post_memory_delete(b):
    ctx = _ctx(str(b.get("project", "")))
    if ctx is None:
        return {"error": "unknown project"}
    try:
        return {"ok": registry.load("project-memory").delete(ctx.con, int(b.get("id", -1)))}
    finally:
        ctx.close()


def post_index_build(b):
    ctx = _ctx(str(b.get("project", "")))
    if ctx is None:
        return {"error": "unknown project"}
    try:
        ci = registry.load("codebase-intelligence")
        return {"ok": True, "stats": ci.indexer().build(ctx.con, ctx.root, ctx.cfg, ctx.guardian(), full=bool(b.get("full")))}
    finally:
        ctx.close()


GET = {"/api/projects": api_projects, "/api/overview": api_overview, "/api/memory": api_memory, "/api/logs": api_logs,
       "/api/benchmark": api_benchmark, "/api/doctor": api_doctor, "/api/update": api_update, "/api/report": api_report}
POST = {"/api/mode": post_mode, "/api/module": post_module, "/api/memory/delete": post_memory_delete,
        "/api/index/build": post_index_build}


class Handler(BaseHTTPRequestHandler):
    server_version = "TokenMaster"

    def log_message(self, *_args):
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; "
                         "img-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(data)

    def _host_ok(self):
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0].lower()
        return host in LOOPBACK or host == str(self.server.server_address[0]).lower()

    def _authorized(self):
        return secrets.compare_digest(self.headers.get("X-TM-Token") or "", TOKEN)

    def do_GET(self):
        if not self._host_ok():
            return self._send(403, {"error": "forbidden host"})
        url = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        if url.path == "/":
            if not secrets.compare_digest(q.get("t", ""), TOKEN):
                return self._send(403, b"TokenMaster dashboard: open the full URL printed in the terminal (it contains the access token).",
                                  "text/plain; charset=utf-8")
            with open(os.path.join(ROOT, "dashboard", "index.html"), "rb") as fh:
                return self._send(200, fh.read(), "text/html; charset=utf-8")
        fn = GET.get(url.path)
        if fn is None:
            return self._send(404, {"error": "not found"})
        if not self._authorized():
            return self._send(401, {"error": "missing or wrong token"})
        try:
            self._send(200, fn(q))
        except Exception as exc:
            self._send(500, {"error": str(exc)[:300]})

    def do_POST(self):
        if not self._host_ok() or not self._authorized():
            return self._send(403, {"error": "forbidden"})
        origin = self.headers.get("Origin")
        if origin and urlparse(origin).hostname not in ("127.0.0.1", "localhost", "::1", self.server.server_address[0]):
            return self._send(403, {"error": "cross-origin request refused"})
        if "application/json" not in (self.headers.get("Content-Type") or ""):
            return self._send(415, {"error": "JSON body required"})
        fn = POST.get(urlparse(self.path).path)
        if fn is None:
            return self._send(404, {"error": "not found"})
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if n > 65536:
                return self._send(413, {"error": "body too large"})
            body = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
            if not isinstance(body, dict):
                raise ValueError("object expected")
            with _lock:
                self._send(200, fn(body))
        except ValueError as exc:
            self._send(400, {"error": str(exc)[:300]})
        except Exception as exc:
            self._send(500, {"error": str(exc)[:300]})


def make_server(host="127.0.0.1", port=0):
    return ThreadingHTTPServer((host, port), Handler)


def main(argv=None) -> int:
    argv = list(argv or [])
    cfg = config.load()                    # global config only: a repository cannot expose the dashboard
    host = str(cfg.get("dashboard", {}).get("host") or "127.0.0.1")
    port = int(cfg.get("dashboard", {}).get("port") or 8765)
    for i, a in enumerate(argv):
        if a == "--port" and i + 1 < len(argv):
            port = int(argv[i + 1])
        elif a.startswith("--port="):
            port = int(a.split("=", 1)[1])
    if host not in ("127.0.0.1", "localhost", "::1"):
        print("WARNING: dashboard.host is %s - the dashboard will be reachable from other machines." % host, file=sys.stderr)
    try:
        srv = make_server(host, port)
    except OSError as exc:
        print("cannot listen on %s:%d (%s) - try --port N" % (host, port, exc), file=sys.stderr)
        return 1
    url = "http://%s:%d/?t=%s" % ("127.0.0.1" if host in ("127.0.0.1", "localhost") else host, srv.server_address[1], TOKEN)
    print("TokenMaster dashboard: %s\n(local only, no AI calls; Ctrl+C to stop)" % url, flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
