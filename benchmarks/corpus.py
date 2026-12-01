"""Deterministic synthetic corpus of command outputs for tests and benchmarks.

Each case models the SHAPE of a real tool's output (progress noise, repeated
lines, a few lines that matter). Every case lists `must_keep`: substrings that
carry the information a developer needs. A filter that drops one of them fails
the quality gate, whatever it saves.

The corpus is synthetic on purpose: it is reproducible, contains no private
data and needs no network. Real-session figures come from `tm stats`.
"""
from __future__ import annotations

import random


def _rng(seed):
    return random.Random(seed)


def pip_install():
    r = _rng(1)
    L = ["Collecting package%d==%d.%d.%d" % (i, r.randint(0, 9), r.randint(0, 20), r.randint(0, 9)) for i in range(60)]
    L += ["  Downloading package%d-1.0-py3-none-any.whl (%d kB)" % (i, r.randint(10, 900)) for i in range(60)]
    L += ["     ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ %d.%d/%d.%d MB 12.3 MB/s eta 0:00:00" % (i, i, i, i) for i in range(40)]
    L += ["Requirement already satisfied: dep%d>=1.0 in ./venv/lib/python3.12/site-packages (from package1) (2.%d)" % (i, i) for i in range(120)]
    L += ["WARNING: package7 1.0 does not provide the extra 'security'",
          "ERROR: pip's dependency resolver does not currently take into account all the packages that are installed.",
          "package3 2.1.0 requires urllib3<2, but you have urllib3 2.2.1 which is incompatible.",
          "Installing collected packages: " + ", ".join("package%d" % i for i in range(60)),
          "Successfully installed " + " ".join("package%d-1.0" % i for i in range(60))]
    return {"name": "pip install", "command": "pip install -r requirements.txt", "text": "\n".join(L),
            "must_keep": ["does not provide the extra 'security'", "requires urllib3<2", "Successfully installed"]}


def npm_install():
    L = ["npm warn deprecated lib%d@1.%d.0: this version is no longer supported" % (i, i) for i in range(45)]
    L += ["npm http fetch GET 200 https://registry.npmjs.org/pkg%d 12ms (cache hit)" % i for i in range(150)]
    L += ["", "added 1284 packages, and audited 1285 packages in 42s", "", "214 packages are looking for funding",
          "  run `npm fund` for details", "", "7 vulnerabilities (2 low, 3 moderate, 2 high)", "",
          "To address all issues, run:", "  npm audit fix"]
    return {"name": "npm install", "command": "npm install", "text": "\n".join(L),
            "must_keep": ["added 1284 packages", "7 vulnerabilities (2 low, 3 moderate, 2 high)", "npm warn deprecated lib0"]}


def pytest_pass():
    L = ["============================= test session starts ==============================",
         "platform linux -- Python 3.12.3, pytest-8.2.0, pluggy-1.5.0", "rootdir: /work/app", "collected 640 items", ""]
    L += ["tests/test_mod%d.py::test_case_%d PASSED%s[%3d%%]" % (i // 16, i, " " * 20, i * 100 // 640) for i in range(640)]
    L += ["", "=============================== warnings summary ===============================",
          "tests/test_mod3.py::test_case_50", "  /work/app/core/io.py:41: DeprecationWarning: utcnow() is deprecated",
          "    stamp = datetime.utcnow()", "", "-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html",
          "======================= 640 passed, 1 warning in 12.41s ========================"]
    return {"name": "pytest (all pass, verbose)", "command": "python -m pytest -v", "text": "\n".join(L),
            "must_keep": ["collected 640 items", "640 passed, 1 warning", "DeprecationWarning: utcnow() is deprecated"]}


def pytest_fail():
    L = ["============================= test session starts ==============================", "collected 320 items", ""]
    for f in range(20):
        dots = "." * 16
        if f == 7:
            dots = "......F........."
        if f == 13:
            dots = "..F..........E.."
        L.append("tests/test_mod%d.py %s%s[%3d%%]" % (f, dots, " " * 30, (f + 1) * 5))
    L += ["", "=================================== FAILURES ===================================",
          "______________________________ test_refund_rounding ______________________________", "",
          "    def test_refund_rounding():", "        order = make_order(total=Decimal('10.005'))",
          ">       assert refund(order) == Decimal('10.01')", "E       AssertionError: assert Decimal('10.00') == Decimal('10.01')",
          "E        +  where Decimal('10.00') = refund(<Order 1>)", "", "tests/test_mod7.py:88: AssertionError",
          "______________________________ test_retry_backoff ______________________________", "",
          "    def test_retry_backoff():", ">       assert delays == [1, 2, 4]", "E       assert [1, 2, 3] == [1, 2, 4]",
          "E         At index 2 diff: 3 != 4", "", "tests/test_mod13.py:31: AssertionError",
          "==================================== ERRORS ====================================",
          "_____________________ ERROR at setup of test_db_roundtrip ______________________",
          "E   sqlalchemy.exc.OperationalError: could not connect to server: Connection refused",
          "=========================== short test summary info ============================",
          "FAILED tests/test_mod7.py::test_refund_rounding - AssertionError: assert Decimal('10.00') == Decimal('10.01')",
          "FAILED tests/test_mod13.py::test_retry_backoff - assert [1, 2, 3] == [1, 2, 4]",
          "ERROR tests/test_mod13.py::test_db_roundtrip - sqlalchemy.exc.OperationalError: could not connect to server",
          "=================== 2 failed, 317 passed, 1 error in 9.80s ==================="]
    return {"name": "pytest (failures)", "command": "pytest", "text": "\n".join(L),
            "must_keep": ["assert Decimal('10.00') == Decimal('10.01')", "tests/test_mod7.py:88", "At index 2 diff: 3 != 4",
                          "Connection refused", "2 failed, 317 passed, 1 error", "tests/test_mod13.py ..F..........E.."]}


def cargo_build():
    L = ["    Updating crates.io index", "     Locking 212 packages to latest compatible versions"]
    L += ["  Downloaded crate%d v0.%d.%d" % (i, i % 9, i % 7) for i in range(90)]
    L += ["   Compiling crate%d v0.%d.%d" % (i, i % 9, i % 7) for i in range(210)]
    L += ["warning: unused variable: `cfg`", "  --> src/server.rs:42:9", "   |", "42 |     let cfg = Config::load()?;",
          "   |         ^^^ help: if this is intentional, prefix it with an underscore: `_cfg`", "   |",
          "   = note: `#[warn(unused_variables)]` on by default", "",
          "error[E0308]: mismatched types", "  --> src/handlers/order.rs:117:24", "    |",
          "117 |     let total: u32 = order.total();", "    |                ---   ^^^^^^^^^^^^^ expected `u32`, found `u64`",
          "", "error: could not compile `shop` (bin \"shop\") due to 1 previous error; 1 warning emitted"]
    return {"name": "cargo build (error)", "command": "cargo build", "text": "\n".join(L),
            "must_keep": ["error[E0308]: mismatched types", "src/handlers/order.rs:117:24", "expected `u32`, found `u64`",
                          "unused variable: `cfg`", "src/server.rs:42:9", "could not compile `shop`"]}


def docker_build():
    L = ["#1 [internal] load build definition from Dockerfile", "#1 transferring dockerfile: 1.21kB done", "#1 DONE 0.0s"]
    for step in range(2, 14):
        L.append("#%d [%d/12] RUN apt-get update && apt-get install -y lib%d" % (step, step - 1, step))
        L += ["#%d %d.%03d Get:%d http://deb.debian.org/debian bookworm/main amd64 pkg%d [%d kB]" % (step, i // 9, i * 7 % 1000, i, i, 100 + i)
              for i in range(30)]
        L += ["#%d %d.%03d Unpacking pkg%d (1.%d) ..." % (step, 4 + i // 9, i * 3 % 1000, i, i) for i in range(15)]
        L.append("#%d DONE %d.%ds" % (step, step * 2, step))
    L += ["#14 [12/12] RUN pip install -r requirements.txt", "#14 2.114 ERROR: Could not find a version that satisfies the requirement internal-sdk==4.2 (from versions: 4.0, 4.1)",
          "#14 2.115 ERROR: No matching distribution found for internal-sdk==4.2", "#14 ERROR: process \"/bin/sh -c pip install -r requirements.txt\" did not complete successfully: exit code: 1",
          "------", " > [12/12] RUN pip install -r requirements.txt:", "------", "Dockerfile:31", "--------------------",
          "  31 | >>> RUN pip install -r requirements.txt", "--------------------",
          "ERROR: failed to solve: process \"/bin/sh -c pip install -r requirements.txt\" did not complete successfully: exit code: 1"]
    return {"name": "docker build (error)", "command": "docker build -t shop:dev .", "text": "\n".join(L),
            "must_keep": ["No matching distribution found for internal-sdk==4.2", "(from versions: 4.0, 4.1)", "Dockerfile:31",
                          "[12/12] RUN pip install -r requirements.txt", "exit code: 1"]}


def git_clone():
    L = ["Cloning into 'monorepo'...", "remote: Enumerating objects: 184213, done."]
    L += ["remote: Counting objects: %3d%% (%d/4821)" % (i, i * 48) for i in range(0, 101, 1)]
    L += ["remote: Compressing objects: %3d%% (%d/3010)" % (i, i * 30) for i in range(0, 101, 1)]
    L += ["Receiving objects: %3d%% (%d/184213), %d.%d MiB | 8.2 MiB/s" % (i, i * 1842, i, i) for i in range(0, 101, 1)]
    L += ["Resolving deltas: %3d%% (%d/121880)" % (i, i * 1218) for i in range(0, 101, 1)]
    L += ["Updating files: 100% (9210/9210), done.", "warning: the following paths have collided (e.g. case-sensitive paths",
          "on a case-insensitive filesystem) and only one from the same colliding group is in the working tree:",
          "  'docs/README.md'", "  'docs/Readme.md'"]
    return {"name": "git clone", "command": "git clone https://example.com/org/monorepo.git", "text": "\n".join(L),
            "must_keep": ["Cloning into 'monorepo'", "paths have collided", "'docs/Readme.md'"]}


def maven_build():
    L = ["[INFO] Scanning for projects...", "[INFO] ", "[INFO] ------------------------< com.acme:billing >-------------------------"]
    L += ["[INFO] Downloading from central: https://repo.maven.apache.org/maven2/org/lib%d/lib%d-1.%d.pom" % (i, i, i) for i in range(140)]
    L += ["[INFO] Downloaded from central: https://repo.maven.apache.org/maven2/org/lib%d/lib%d-1.%d.pom (4.%d kB at 210 kB/s)" % (i, i, i, i) for i in range(140)]
    L += ["[INFO] ", "[INFO] --- compiler:3.11.0:compile (default-compile) @ billing ---", "[INFO] Changes detected - recompiling the module!",
          "[INFO] Compiling 212 source files with javac [debug release 17] to target/classes",
          "[WARNING] /work/billing/src/main/java/com/acme/Invoice.java:[88,17] [deprecation] getYear() in Date has been deprecated",
          "[ERROR] /work/billing/src/main/java/com/acme/TaxService.java:[141,32] incompatible types: possible lossy conversion from double to int",
          "[INFO] 1 error", "[INFO] -------------------------------------------------------------", "[INFO] BUILD FAILURE",
          "[INFO] Total time:  38.204 s",
          "[ERROR] Failed to execute goal org.apache.maven.plugins:maven-compiler-plugin:3.11.0:compile (default-compile) on project billing: Compilation failure"]
    return {"name": "mvn package (error)", "command": "mvn -q package", "text": "\n".join(L),
            "must_keep": ["TaxService.java:[141,32] incompatible types", "Invoice.java:[88,17]", "BUILD FAILURE", "Compilation failure"]}


def go_test():
    L = []
    for p in range(30):
        for t in range(12):
            L += ["=== RUN   TestPkg%dCase%d" % (p, t), "--- PASS: TestPkg%dCase%d (0.0%ds)" % (p, t, t)]
        if p == 11:
            L += ["=== RUN   TestLedgerBalance", "    ledger_test.go:64: balance mismatch: got 1199, want 1200",
                  "--- FAIL: TestLedgerBalance (0.01s)", "FAIL", "FAIL\texample.com/shop/ledger\t0.412s"]
        else:
            L += ["PASS", "ok  \texample.com/shop/pkg%d\t0.%03ds" % (p, 100 + p)]
    L.append("FAIL")
    return {"name": "go test -v (one failure)", "command": "go test -v ./...", "text": "\n".join(L),
            "must_keep": ["ledger_test.go:64: balance mismatch: got 1199, want 1200", "--- FAIL: TestLedgerBalance",
                          "FAIL\texample.com/shop/ledger"]}


def app_log():
    r = _rng(7)
    L = []
    for i in range(900):
        ts = "2026-11-30T10:%02d:%02d.%03dZ" % (i // 60, i % 60, r.randint(0, 999))
        if i == 412:
            L.append(ts + " ERROR payment-worker Charge failed for order 88213: gateway timeout after 30000ms (attempt 3/3)")
            L.append(ts + " ERROR payment-worker Traceback (most recent call last):")
            L.append('  File "/srv/app/payments/gateway.py", line 211, in charge')
            L.append("    resp = self.session.post(url, json=body, timeout=30)")
            L.append("requests.exceptions.ReadTimeout: HTTPSConnectionPool(host='psp.example.com', port=443): Read timed out.")
        elif i % 97 == 0:
            L.append(ts + " WARN  http Slow request GET /api/orders/%d took %dms" % (r.randint(1, 99999), r.randint(2000, 9000)))
        else:
            L.append(ts + " INFO  http GET /api/orders/%d 200 %dms request_id=%08x-%04x-%04x-%04x-%012x" % (
                r.randint(1, 99999), r.randint(3, 80), r.getrandbits(32), r.getrandbits(16), r.getrandbits(16), r.getrandbits(16), r.getrandbits(48)))
    return {"name": "application log (kubectl logs)", "command": "kubectl logs deploy/api --since=15m", "text": "\n".join(L),
            "must_keep": ["Charge failed for order 88213", "gateway.py\", line 211", "ReadTimeout", "Slow request GET"]}


def tsc_errors():
    L = []
    for i in range(70):
        code = ["TS2322", "TS7006", "TS2339", "TS2345"][i % 4]
        L.append("src/features/mod%d/view%d.tsx(%d,%d): error %s: Type 'string | undefined' is not assignable to type 'string'." % (
            i % 9, i, 10 + i, 5 + i % 20, code))
    L += ["", "Found 70 errors in 61 files.", "", "Errors  Files", "     2  src/features/mod0/view0.tsx:10"]
    return {"name": "tsc (70 errors)", "command": "npx tsc --noEmit", "text": "\n".join(L),
            "must_keep": ["Found 70 errors in 61 files.", "src/features/mod0/view0.tsx(10,5): error TS2322"]}


def jest_run():
    L = [" PASS  src/components/c%d/c%d.test.tsx" % (i, i) for i in range(180)]
    L += [" FAIL  src/cart/cart.test.ts", "  ● cart › applies percentage coupon", "",
          "    expect(received).toBe(expected) // Object.is equality", "", "    Expected: 90", "    Received: 89.99999999999999", "",
          "      41 |     const total = applyCoupon(cart, 'TEN');", "    > 42 |     expect(total).toBe(90);", "         |                   ^",
          "", "      at Object.<anonymous> (src/cart/cart.test.ts:42:19)", "",
          "Test Suites: 1 failed, 180 passed, 181 total", "Tests:       1 failed, 1422 passed, 1423 total", "Time:        48.117 s"]
    return {"name": "jest (one failure)", "command": "npx jest", "text": "\n".join(L),
            "must_keep": ["cart › applies percentage coupon", "Expected: 90", "Received: 89.99999999999999",
                          "src/cart/cart.test.ts:42:19", "Tests:       1 failed, 1422 passed"]}


def gradle_build():
    L = ["> Task :module%d:%s%s" % (i % 24, t, s) for i in range(24) for t, s in (
        ("compileJava", " UP-TO-DATE"), ("processResources", " NO-SOURCE"), ("classes", " UP-TO-DATE"), ("jar", " UP-TO-DATE"),
        ("compileTestJava", " FROM-CACHE"), ("test", ""))]
    L += ["", "> Task :module7:test FAILED", "", "InvoiceTest > roundsHalfUp() FAILED",
          "    org.opentest4j.AssertionFailedError: expected: <10.01> but was: <10.00>",
          "        at com.acme.InvoiceTest.roundsHalfUp(InvoiceTest.java:57)", "", "412 tests completed, 1 failed", "",
          "FAILURE: Build failed with an exception.", "", "* What went wrong:", "Execution failed for task ':module7:test'.",
          "> There were failing tests. See the report at: file:///work/module7/build/reports/tests/test/index.html", "",
          "BUILD FAILED in 1m 12s", "148 actionable tasks: 31 executed, 117 up-to-date"]
    return {"name": "gradle build (test failure)", "command": "./gradlew build", "text": "\n".join(L),
            "must_keep": ["> Task :module7:test FAILED", "expected: <10.01> but was: <10.00>", "InvoiceTest.java:57",
                          "412 tests completed, 1 failed", "BUILD FAILED"]}


def psql_table():
    L = [" id   | email                     | status   | created_at", "------+---------------------------+----------+---------------------"]
    L += [" %-4d | user%d@example.com%s | %-8s | 2026-11-%02d 10:%02d:00" % (i, i, " " * (12 - len(str(i))), ["active", "pending", "blocked"][i % 3], 1 + i % 28, i % 60)
          for i in range(1, 501)]
    L += ["(500 rows)", ""]
    return {"name": "psql query (500 rows)", "command": 'psql -c "select id,email,status,created_at from users limit 500"',
            "text": "\n".join(L), "must_keep": ["id   | email", "(500 rows)", "user1@example.com"]}


def git_diff_small():
    L = ["diff --git a/src/pricing.py b/src/pricing.py", "index 3f2a1c0..9b7d2e4 100644", "--- a/src/pricing.py", "+++ b/src/pricing.py"]
    for h in range(12):
        L += ["@@ -%d,7 +%d,7 @@ def price_%d(order):" % (10 + h * 20, 10 + h * 20, h), "     subtotal = sum(i.price for i in order.items)",
              "     tax = subtotal * RATE", "-    return round(subtotal + tax, 2)", "+    return quantize(subtotal + tax)",
              "     # keep in sync with invoice.py", "", ""]
    return {"name": "git diff (content, must stay verbatim)", "command": "git diff", "text": "\n".join(L), "content": True,
            "must_keep": ["-    return round(subtotal + tax, 2)", "+    return quantize(subtotal + tax)", "@@ -230,7 +230,7 @@ def price_11(order):"]}


def short_output():
    return {"name": "short output (must not be touched)", "command": "git status",
            "text": "On branch main\nnothing to commit, working tree clean\n", "must_keep": ["nothing to commit"], "untouched": True}


CASES = [pip_install, npm_install, pytest_pass, pytest_fail, cargo_build, docker_build, git_clone, maven_build, go_test,
         app_log, tsc_errors, jest_run, gradle_build, psql_table, git_diff_small, short_output]


def all_cases() -> list:
    return [c() for c in CASES]
