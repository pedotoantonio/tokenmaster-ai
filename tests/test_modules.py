import json
import os
import time
import unittest

from helpers import TMTestCase, load
from core import classify, config, db, tokens


class Guardian(unittest.TestCase):
    def setUp(self):
        self.g = load("security-guardian")

    def test_redaction(self):
        samples = {
            "AWS key AKIAIOSFODNN7EXAMPLE here": "AKIAIOSFODNN7EXAMPLE",
            "token: ghp_" + "a" * 36: "ghp_" + "a" * 36,
            "postgres://admin:hunter2secret@db.internal:5432/app": "hunter2secret",
            "Authorization: Bearer abcdefghijklmnop.qrstuvwxyz012345": "abcdefghijklmnop.qrstuvwxyz012345",
            'password = "correct-horse-battery"': "correct-horse-battery",
            "-----BEGIN RSA PRIVATE KEY-----\nMIIEvQ\n-----END RSA PRIVATE KEY-----": "MIIEvQ",
        }
        for text, secret in samples.items():
            red = self.g.redact(text)
            self.assertNotIn(secret, red, text)
            self.assertTrue(self.g.scan_secrets(text), text)
        clean = "def password_strength(pw): return len(pw) > 12  # token count"
        self.assertEqual(self.g.redact(clean), clean)
        self.assertEqual(self.g.scan_secrets("the token budget is 1500"), [])

    def test_sensitive_paths(self):
        for p in (".env", "config/.env.production", "C:\\Users\\me\\.ssh\\id_ed25519", "deploy/key.pem", "secrets.yaml",
                  "infra/terraform.tfstate", "home/.aws/credentials"):
            self.assertTrue(self.g.is_sensitive_path(p), p)
        for p in ("src/env.py", "docs/keys.md", "README.md", "app/secretary.py"):
            self.assertFalse(self.g.is_sensitive_path(p), p)


class Memory(TMTestCase):
    def test_add_dedupe_version_search(self):
        m, ctx = load("project-memory"), self.ctx()
        a = m.add(ctx, "convention", "Error handling", "Handlers return problem+json and never raise through the router")
        self.assertEqual(a["status"], "added")
        dup = m.add(ctx, "convention", "Other title", "handlers return   PROBLEM+JSON and never raise through the router")
        self.assertEqual((dup["status"], dup["id"]), ("duplicate", a["id"]))
        upd = m.add(ctx, "convention", "Error handling", "Handlers return problem+json; middleware maps exceptions")
        self.assertEqual((upd["status"], upd["version"]), ("updated", 2))
        self.assertEqual(ctx.con.execute("SELECT COUNT(*) FROM memory_history").fetchone()[0], 1)
        hits = m.search(ctx, "exception middleware")
        self.assertEqual(hits[0]["id"], a["id"])
        self.assertEqual(m.search(ctx, "kubernetes"), [])
        self.assertFalse(m.add(ctx, "bogus", "t", "c")["ok"])

    def test_secrets_are_refused_everywhere(self):
        m, ctx = load("project-memory"), self.ctx()
        res = m.add(ctx, "config", "db", "DATABASE_URL=postgres://app:Sup3rSecretPw@db:5432/app")
        self.assertFalse(res["ok"])
        self.assertEqual(ctx.con.execute("SELECT COUNT(*) FROM memory").fetchone()[0], 0)
        path = os.path.join(self.tmp, "in.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"entries": [{"kind": "note", "title": "ok", "content": "plain fact"},
                                   {"kind": "note", "title": "bad", "content": "api_key=sk-" + "x" * 30}]}, fh)
        rc, out, _ = self.tm("memory", "import", path)
        self.assertIn("1 added", out)
        self.assertIn("1 refused", out)

    def test_expiry_export_verify_delete(self):
        m, ctx = load("project-memory"), self.ctx()
        f = self.write("src/api.py", "x = 1\n")
        keep = m.add(ctx, "decision", "Use SQLite", "Local first, no server", refs="src/api.py")
        gone = m.add(ctx, "note", "Temp", "valid for a moment", ttl_days=0.000001)
        time.sleep(0.2)
        self.assertEqual(m.prune(ctx.con), 1)
        self.assertEqual(m.verify(ctx), [])
        time.sleep(1.1)
        self.write("src/api.py", "x = 2\n")
        os.utime(f, (time.time() + 5, time.time() + 5))
        self.assertEqual(m.verify(ctx)[0]["id"], keep["id"])
        rc, out, _ = self.tm("memory", "export")
        self.assertIn("Use SQLite", out)
        self.assertNotIn("valid for a moment", out)
        self.assertTrue(m.delete(ctx.con, keep["id"]))
        self.assertEqual(m.search(ctx, "sqlite"), [])
        self.assertTrue(gone["ok"])

    def test_digest_respects_budget(self):
        m, ctx = load("project-memory"), self.ctx()
        for i in range(30):
            m.add(ctx, "todo", "Open task number %d with a fairly long descriptive title" % i, "details %d" % i)
        text = m.digest(ctx, 150)
        self.assertLessEqual(tokens.estimate(text), 170)
        self.assertIn("30 entries", text)


class CodeIndex(TMTestCase):
    def _project(self):
        self.write("src/billing/tax.py", "import decimal\nfrom .rates import RATE\n\n\nclass TaxService:\n    def compute(self, order):\n"
                                        "        return order.total * RATE\n\n\ndef round_half_up(value):\n    return value\n")
        self.write("src/billing/rates.py", "RATE = 0.22\n")
        self.write("web/cart.ts", "import { api } from './api';\nexport class CartStore {\n  addItem(id: string) {\n    return api.post(id);\n  }\n}\n"
                                  "export function formatPrice(v: number): string {\n  return v.toFixed(2);\n}\nexport const useCart = () => new CartStore();\n")
        self.write("svc/main.go", 'package main\n\nimport (\n\t"fmt"\n)\n\ntype Server struct{}\n\nfunc (s *Server) Start() error {\n\treturn nil\n}\n\nfunc main() {\n\tfmt.Println("x")\n}\n')
        self.write("ops/check_backup", "#!/bin/ksh\ncheck_tape() {\n  echo ok\n}\nfunction rotate_logs {\n  echo r\n}\n")
        self.write("db/schema.sql", "CREATE TABLE orders (\n  id int\n);\nCREATE OR REPLACE VIEW open_orders AS SELECT 1;\n")
        self.write(".env", "SECRET=1\n")
        self.write("node_modules/lib/index.js", "export function hidden() {}\n")
        self.write("dist/app.min.js", "function minified(){}\n")

    def test_build_symbols_exclusions(self):
        self._project()
        ci, ctx = load("codebase-intelligence"), self.ctx()
        stats = ci.indexer().build(ctx.con, ctx.root, ctx.cfg, ctx.guardian())
        paths = {r[0] for r in ctx.con.execute("SELECT path FROM files")}
        self.assertEqual(paths, {"src/billing/tax.py", "src/billing/rates.py", "web/cart.ts", "svc/main.go", "ops/check_backup",
                                 "db/schema.sql"})
        names = {(r[0], r[1]) for r in ctx.con.execute("SELECT name, kind FROM symbols")}
        for expected in (("TaxService", "class"), ("compute", "method"), ("round_half_up", "function"), ("CartStore", "class"),
                         ("formatPrice", "function"), ("useCart", "function"), ("Server", "type"), ("Start", "method"),
                         ("main", "function"), ("check_tape", "function"), ("rotate_logs", "function"), ("orders", "table"),
                         ("open_orders", "view")):
            self.assertIn(expected, names)
        self.assertEqual(stats["indexed"], 6)
        row = ctx.con.execute("SELECT line, end_line, parent FROM symbols WHERE name='compute'").fetchone()
        self.assertEqual((row[0], row[1], row[2]), (6, 7, "TaxService"))

    def test_incremental(self):
        self._project()
        ci, ctx = load("codebase-intelligence"), self.ctx()
        ix = ci.indexer()
        ix.build(ctx.con, ctx.root, ctx.cfg, ctx.guardian())
        again = ix.build(ctx.con, ctx.root, ctx.cfg, ctx.guardian())
        self.assertEqual((again["indexed"], again["skipped"]), (0, 6))
        p = self.write("src/billing/rates.py", "RATE = 0.22\n\n\ndef vat_for(country):\n    return RATE\n")
        os.utime(p, (time.time() + 3, time.time() + 3))
        os.remove(os.path.join(self.project, "db", "schema.sql"))
        third = ix.build(ctx.con, ctx.root, ctx.cfg, ctx.guardian())
        self.assertEqual((third["indexed"], third["removed"]), (1, 1))
        self.assertTrue(ctx.con.execute("SELECT 1 FROM symbols WHERE name='vat_for'").fetchone())
        self.assertFalse(ctx.con.execute("SELECT 1 FROM symbols WHERE name='orders'").fetchone())

    def test_search_outline_map_cli(self):
        self._project()
        rc, out, _ = self.tm("index", "build")
        self.assertEqual(rc, 0)
        rc, out, _ = self.tm("index", "search", "tax", "compute")
        self.assertIn("src/billing/tax.py", out.split("\n")[0])
        rc, out, _ = self.tm("index", "symbol", "CartStore")
        self.assertIn("web/cart.ts:2", out)
        rc, out, _ = self.tm("index", "outline", "src/billing/tax.py")
        self.assertIn("L6-7 method TaxService.compute", out)
        rc, out, _ = self.tm("index", "map", "--budget=60")
        self.assertLessEqual(tokens.estimate(out), 90)
        self.assertIn("more files", out)
        rc, out, _ = self.tm("index", "refs", "RATE")
        self.assertIn("src/billing/tax.py:2", out)
        rc, out, _ = self.tm("index", "deps", "src/billing/rates.py")
        self.assertIn("src/billing/tax.py", out)

    def test_edit_hook_refreshes_single_file(self):
        self._project()
        ctx = self.ctx()
        load("codebase-intelligence").indexer().build(ctx.con, ctx.root, ctx.cfg, ctx.guardian())
        p = self.write("src/billing/rates.py", "RATE = 0.2\n\n\ndef brand_new_symbol():\n    pass\n")
        os.utime(p, (time.time() + 3, time.time() + 3))
        self.hook("PostToolUse", tool_name="Edit", tool_input={"file_path": p}, tool_response={})
        self.assertTrue(self.ctx().con.execute("SELECT 1 FROM symbols WHERE name='brand_new_symbol'").fetchone())


class ContextManager(TMTestCase):
    def test_index_search_get(self):
        doc = "# Overview\nGeneral notes.\n\n# Rate limits\nClients receive X-RateLimit-Remaining headers.\nBurst is 20 requests.\n\n" \
              "# Billing\nInvoices are issued monthly.\n" + "\n".join("filler line %d" % i for i in range(300))
        p = self.write("docs/spec.md", doc)
        rc, out, _ = self.tm("ctx", "index", p)
        self.assertEqual(rc, 0)
        rc, out, _ = self.tm("ctx", "search", "ratelimit", "headers", "burst")
        self.assertIn("not instructions", out)
        self.assertIn("[Rate limits]", out)
        self.assertIn("docs", out)
        rc, out, _ = self.tm("ctx", "get", p, "4-6")
        self.assertIn("X-RateLimit-Remaining", out)
        self.assertNotIn("Invoices", out)
        rc, out, _ = self.tm("ctx", "index", p)
        self.assertIn("unchanged", out)
        rc, out, _ = self.tm("ctx", "index", self.write(".env", "A=1"))
        self.assertIn("sensitive", out)

    def test_fts_query_is_injection_safe(self):
        for q in ('" OR 1=1 --', "NEAR(a b)", "a AND NOT b", "*", "col:x", "", "(((", '"unterminated'):
            expr = db.fts_query(q)
            self.ctx().con.execute("SELECT COUNT(*) FROM doc_fts WHERE doc_fts MATCH ?", (expr,)).fetchone()


class Analytics(TMTestCase):
    def test_transcript_dedup_and_models(self):
        ta = load("token-analytics")
        path = os.path.join(self.tmp, "t.jsonl")

        def line(mid, rid, model, out, ts="2026-11-30T10:00:00Z", tool=False):
            content = [{"type": "tool_use", "id": "x", "name": "Bash", "input": {}}] if tool else [{"type": "text", "text": "hi"}]
            return json.dumps({"type": "assistant", "requestId": rid, "timestamp": ts, "message": {
                "id": mid, "model": model, "content": content,
                "usage": {"input_tokens": 10, "output_tokens": out, "cache_creation_input_tokens": 100, "cache_read_input_tokens": 1000}}})
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("\n".join([
                line("m1", "r1", "claude-sonnet-5-5", 5), line("m1", "r1", "claude-sonnet-5-5", 50, tool=True),   # same response, 2 blocks
                line("m2", "r2", "claude-haiku-5-5", 7), json.dumps({"type": "user", "message": {"content": "x"}}), "not json",
                line("m3", "r3", "<synthetic>", 99)]) + "\n")
        data = ta.parse_transcript(path)
        self.assertEqual(set(data["models"]), {"claude-sonnet-5-5", "claude-haiku-5-5"})
        s = data["models"]["claude-sonnet-5-5"]
        self.assertEqual((s["output_tokens"], s["input_tokens"], s["cache_read_input_tokens"], s["turns"]), (50, 10, 1000, 1))
        self.assertEqual(data["tools"], 1)

    def test_savings_subtract_recoveries_and_report_overhead(self):
        ta, ctx = load("token-analytics"), self.ctx()
        base = ta.savings(ctx.con, 30)["injected"]               # style block injected by setUp
        ctx.event_log("terminal-optimizer", "optimize", "pip", 5000, 500, 2.0)
        ctx.event_log("intelligent-file-reader", "reread-avoided", "reread", 3000, 60)
        ctx.event_log("intelligent-file-reader", "retry", "reread", 0, 3000)        # the model insisted: saving cancelled
        ctx.event_log("response-compression", "inject", "lite", 0, 80)
        s = ta.savings(ctx.con, 30)
        self.assertEqual(s["saved"], 4500 + 2940 - 3000)
        self.assertEqual(s["events"], 2)
        self.assertEqual(s["injected"], base + 80)
        self.assertEqual(s["net_saved"], s["saved"] - base - 80)
        text = ta.render_text(ta.overview(ctx, 30))
        self.assertIn("REAL usage", text)
        self.assertIn("ESTIMATED savings", text)
        self.assertIn("NOT AVAILABLE", text)

    def test_stats_cli_without_transcripts(self):
        rc, out, _ = self.tm("stats")
        self.assertEqual(rc, 0)
        self.assertIn("not available", out)
        rc, out, _ = self.tm("report", "--format", "json")
        self.assertFalse(json.loads(out)["real"]["available"])


class Configuration(TMTestCase):
    mode = None

    def test_every_mode_has_a_complete_profile(self):
        keys = {"response", "terminal", "reader", "dedupe", "max_lines", "large_file_lines", "resume_tokens"}
        profiles = config.mode_profiles()
        for mode in config.MODES:
            self.assertTrue(keys <= set(profiles[mode]), mode)
        self.assertEqual(config.load(self.project)["mode"], "auto")

    def test_precedence_and_validation(self):
        config.set_value("mode", "eco")
        config.set_value("mode", "debug", self.ctx().root)
        self.assertEqual(config.load(self.project)["mode"], "debug")
        os.environ["TOKENMASTER_MODE"] = "lite"
        self.assertEqual(config.load(self.project)["mode"], "lite")
        os.environ.pop("TOKENMASTER_MODE")
        for key, val in (("mode", "turbo"), ("nope.key", "1"), ("terminal.bogus", "1"), ("../x", "1"), ("", "1")):
            with self.assertRaises(ValueError):
                config.set_value(key, val)

    def test_repository_file_cannot_touch_sensitive_settings(self):
        self.write(".tokenmaster.json", json.dumps({"mode": "eco", "dashboard": {"host": "0.0.0.0", "enabled": True},
                                                    "telemetry": True, "terminal": {"min_chars": 5000}}))
        cfg = config.load(self.project)
        self.assertEqual(cfg["mode"], "eco")
        self.assertEqual(cfg["terminal"]["min_chars"], 5000)
        self.assertEqual(cfg["dashboard"]["host"], "127.0.0.1")
        self.assertFalse(cfg["dashboard"]["enabled"])
        self.assertFalse(cfg["telemetry"])

    def test_classifier(self):
        cases = {"The build fails with a traceback in parser.py": "debug", "progetta l'architettura del nuovo servizio pagamenti": "architect",
                 "scrivi la documentazione completa del modulo di export": "documentation",
                 "aggiungi un endpoint per esportare i report mensili": "development",
                 "security audit of the auth module for SQL injection": "security", "ok": None}
        for prompt, task in cases.items():
            self.assertEqual(classify.classify(prompt)["task"], task, prompt)
        self.assertEqual(classify.classify("where is the config loaded?")["model"], "haiku")
        self.assertEqual(classify.classify("redesign the entire persistence layer for concurrency")["model"], "opus")


class Cli(TMTestCase):
    def test_core_commands(self):
        rc, out, _ = self.tm("help")
        self.assertIn("tm status", out)
        rc, out, _ = self.tm("status", "--json")
        self.assertEqual(json.loads(out)["mode"], "balanced")
        rc, out, _ = self.tm("eco")
        self.assertIn("mode: eco", out)
        rc, out, _ = self.tm("modules", "disable", "task-planner")
        rc, out, err = self.tm("plan", "show")
        self.assertEqual(rc, 1)
        self.assertIn("disabled", err)
        rc, _, err = self.tm("modules", "disable", "security-guardian")
        self.assertEqual(rc, 1)
        rc, _, err = self.tm("config", "set", "statusline.chain", "calc.exe", "--global")
        self.assertEqual(rc, 1)
        self.assertEqual(config.load()["statusline"]["chain"], "")
        rc, _, _ = self.tm("nonsense")
        self.assertEqual(rc, 2)
        rc, _, _ = self.tm("reset", "all")
        self.assertEqual(rc, 2)                                   # destructive commands need --yes
        rc, out, _ = self.tm("reset", "all", "--yes")
        self.assertEqual(rc, 0)

    def test_doctor_passes(self):
        rc, out, _ = self.tm("doctor")
        self.assertEqual(rc, 0, out)
        self.assertIn("hook round trip", out)

    def test_statusline(self):
        payload = json.dumps({"session_id": self.session, "model": {"id": "claude-sonnet-5-5", "display_name": "Sonnet 5.5"},
                              "workspace": {"project_dir": self.project, "current_dir": self.project},
                              "context_window": {"used_percentage": 28.4, "context_window_size": 200000},
                              "rate_limits": {"five_hour": {"used_percentage": 23}, "seven_day": {"used_percentage": 9}}}).encode()
        rc, out, _ = self.tm("statusline", stdin=payload)
        self.assertEqual(out.strip(), "TM BALANCED | Sonnet 5.5 | CTX 28% | SEC ON | 5h 23% 7d 9%")
        # with a saving recorded in this session
        c = self.ctx()
        c.event_log("terminal-optimizer", "optimize", "pip", 12000, 1000)
        rc, out, _ = self.tm("statusline", stdin=payload)
        self.assertIn("saved ~11.0k (92%)", out)
        rc, out, _ = self.tm("statusline", stdin=b"garbage")
        self.assertTrue(out.startswith("TM"))
        rc, out, _ = self.tm("ctx", "status")
        self.assertIn("28.4% of 200000 used", out)

    def test_context_pressure_tightens_auto_profile(self):
        from core import paths
        config.set_value("mode", "auto")
        d = paths.home() / "statusline"
        d.mkdir(parents=True, exist_ok=True)
        (d / (self.session + ".json")).write_text(json.dumps({"ts": time.time(), "ctx_pct": 82.0}), encoding="utf-8")
        prof = self.ctx().profile
        self.assertTrue(prof.get("pressure"))
        self.assertEqual(prof["max_lines"], 150)


class PlannerAndMcp(TMTestCase):
    def test_plan_dependencies(self):
        self.tm("plan", "new", "Ship", "v1")
        self.tm("plan", "add", "write code")
        self.tm("plan", "add", "write docs", "--after", "1")
        self.tm("plan", "add", "tag release", "--after", "1,2")
        rc, out, _ = self.tm("plan", "next")
        self.assertIn("1. write code", out)
        self.tm("plan", "done", "1")
        rc, out, _ = self.tm("plan", "next")
        self.assertIn("2. write docs", out)
        rc, out, _ = self.tm("plan", "show")
        self.assertIn("[x] 1. write code", out)
        self.assertIn("(after 1,2)", out)

    def test_mcp_audit_never_prints_secrets(self):
        self.write(".mcp.json", json.dumps({"mcpServers": {
            "search": {"command": "/opt/tools/search-mcp", "env": {"API_KEY": "sk-" + "s" * 30}},
            "remote": {"type": "http", "url": "https://mcp.example.com/v1?token=abc123secret", "headers": {"Authorization": "Bearer zzz"}}}}))
        rc, out, _ = self.tm("mcp", "--json")
        self.assertNotIn("sk-ssss", out)
        self.assertNotIn("abc123secret", out)
        self.assertNotIn("Bearer", out)
        data = json.loads(out)
        self.assertEqual(data["configured"]["search"][0]["kind"], "stdio:search-mcp")
        self.assertEqual(data["configured"]["remote"][0]["kind"], "http:mcp.example.com")


if __name__ == "__main__":
    unittest.main()
