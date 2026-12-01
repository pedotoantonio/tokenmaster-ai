"""Pure text filters for command output. No I/O, no side effects.

Design rules (enforced by tests):
  * lines matching the guardian's IMPORTANT pattern are never dropped by a
    family rule and are prioritised when truncating;
  * every omission leaves a visible marker with a count;
  * output of content commands (cat, grep, git diff, ...) is only cleaned,
    never restructured;
  * if a filter raises or would not save anything, the original text is used.
"""
from __future__ import annotations

import re

ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[@-Z\\-_]|[\x00-\x08\x0b\x0c\x0e-\x1f]")

_TEMPLATE_SUBS = [
    (re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I), "<uuid>"),
    (re.compile(r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:[.,]\d+)?(?:Z|[+-]\d{2}:?\d{2})?"), "<ts>"),
    (re.compile(r"\b\d{2}:\d{2}:\d{2}(?:[.,]\d+)?\b"), "<time>"),
    (re.compile(r"\b0x[0-9a-fA-F]+\b"), "<hex>"),
    (re.compile(r"\b[0-9a-f]{12,64}\b"), "<hash>"),
    (re.compile(r"\d+(?:\.\d+)?"), "#"),
]

# family -> list of (regex, label, keep_first). Matching lines are counted and
# replaced by one summary line; `keep_first` examples are kept verbatim.
RULES = {
    "git-transfer": [
        (r"^(remote: )?(Enumerating|Counting|Compressing|Receiving|Resolving|Writing|Unpacking) (objects|deltas)", "git progress lines", 0),
        (r"^(remote:\s*$|Delta compression|Updating files:|Filtering content:)", "git progress lines", 0),
    ],
    "git-status": [
        (r'^\s+\((use "git |commit or discard|all conflicts fixed)', "git hints", 0),
    ],
    "npm": [
        (r"^npm (warn|WARN) deprecated", "npm deprecation warnings", 2),
        (r"^npm (http|timing|verb|sill|info|notice)\b", "npm log lines", 0),
        (r"^(Progress: resolved|\s*[⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏]|Resolving:|\[#*\.*\])", "progress lines", 0),
        (r"^\s*(PASS|✓|√)\s", "passing tests/suites", 0),
    ],
    "pip": [
        (r"^Requirement already satisfied", "already-satisfied requirements", 0),
        (r"^\s*(Downloading|Using cached|Collecting|Obtaining|Preparing metadata|Building wheels?|Created wheel|"
         r"Stored in directory|Installing build dependencies|Getting requirements|Installing backend|"
         r"Attempting uninstall|Found existing installation|Uninstalling|Successfully uninstalled|Resolved|Prepared|Audited)\b",
         "pip progress lines", 0),
        (r"^\s*[━─╸╺ ]{6,}|^\s*\|[█▏▎▍▌▋▊▉ ]+\|", "progress bars", 0),
    ],
    "pytest": [
        (r"^\S+ (PASSED|SKIPPED|XFAIL|XPASS)\s*(\[\s*\d+%\])?$", "passed/skipped tests", 0),
        (r"^\S+\.py [.sx]+\s*(\[\s*\d+%\])?$", "all-pass progress lines", 0),
    ],
    "jest": [
        (r"^\s*(PASS|✓|√)\s", "passing tests/suites", 0),
        (r"^\s*(RUNS|RUN)\s", "progress lines", 0),
    ],
    "cargo": [
        (r"^\s*(Compiling|Downloading|Downloaded|Checking|Fresh|Updating|Locking|Adding|Blocking|Documenting|Unpacking|Installing)\b",
         "cargo build steps", 0),
        (r"^test \S.* \.\.\. (ok|ignored)$", "passed/ignored tests", 0),
    ],
    "go": [
        (r"^=== (RUN|PAUSE|CONT|NAME)\b", "go test progress lines", 0),
        (r"^\s*--- (PASS|SKIP)\b", "passed/skipped tests", 0),
        (r"^go: (downloading|finding|extracting)\b", "go module downloads", 0),
    ],
    "maven": [
        (r"^(\[INFO\] )?(Download(ing|ed)( from)?|Progress)\b", "maven downloads", 0),
        (r"^\[INFO\]\s*$|^\[INFO\] -{5,}", "separators", 0),
        (r"^\[INFO\] (Copying|Using|Nothing to compile|No sources|skip non existing|Changes detected|Compiling \d+)", "maven info lines", 0),
    ],
    "gradle": [
        (r"^> Task :\S+( UP-TO-DATE| NO-SOURCE| FROM-CACHE| SKIPPED)?$", "gradle tasks", 0),
        (r"^Download(ing)? https?://", "gradle downloads", 0),
        (r"^<[-=]*>?\s*\d+% ", "progress lines", 0),
    ],
    "docker": [
        (r"^#\d+ (sha256:|extracting|transferring|resolve|\.\.\.|\d+\.\d+ (Get:|Hit:|Fetched|Selecting|Preparing|Unpacking|"
         r"Setting up|Reading|Building dependency|Processing triggers|Collecting|Downloading|Requirement already|added \d+))",
         "build progress lines", 0),
        (r"^#\d+ (DONE|CACHED)\b", "completed build steps", 0),
        (r"^\s*---> ([0-9a-f]{12}|Running in|Using cache)|^Removing intermediate container", "layer ids", 0),
        (r"^[0-9a-f]{12}: (Pulling fs layer|Waiting|Downloading|Verifying Checksum|Download complete|Extracting|Pull complete|"
         r"Already exists|Pushed|Pushing|Preparing|Layer already exists|Mounted from)", "layer progress lines", 0),
    ],
    "pkg": [
        (r"^(Get:|Hit:|Ign:|Fetched|Selecting previously|Preparing to unpack|Unpacking|Setting up|Processing triggers|"
         r"Reading (package|state)|Building dependency|\(Reading database|==> (Downloading|Pouring|Fetching)|"
         r"Downloading |Installing : |Verifying +: )", "package manager progress lines", 0),
    ],
}

_DIAG_CODE = re.compile(r"\b(TS\d{3,5}|[EWFCR]\d{3,4}|CS\d{4}|error\[E\d{4}\]|[a-z][a-z0-9-]+/[a-z][a-z0-9-]+)\b")


def clean(text: str, collapse_blank: bool = True) -> list:
    """Strip ANSI/control codes, resolve carriage-return overwrites, trim
    trailing spaces and (optionally) collapse runs of blank lines."""
    text = ANSI.sub("", text.replace("\r\n", "\n"))
    out, blank = [], 0
    for raw in text.split("\n"):
        if "\r" in raw:
            parts = [p for p in raw.split("\r") if p.strip()]
            raw = parts[-1] if parts else ""
        line = raw.rstrip()
        if not line:
            blank += 1
            if blank > 1 and collapse_blank:
                continue
        else:
            blank = 0
        out.append(line)
    while out and not out[-1]:
        out.pop()
    while out and not out[0]:
        out.pop(0)
    return out


def template(line: str) -> str:
    t = line
    for rx, rep in _TEMPLATE_SUBS:
        t = rx.sub(rep, t)
    return t


def collapse_identical(lines: list) -> list:
    out, i, n = [], 0, len(lines)
    while i < n:
        j = i
        while j + 1 < n and lines[j + 1] == lines[i]:
            j += 1
        if j > i and lines[i].strip():
            out.append("%s  [x%d]" % (lines[i], j - i + 1))
        else:
            out.extend(lines[i:j + 1])
        i = j + 1
    return out


def collapse_similar(lines: list, min_run: int = 4, important=None) -> list:
    """Consecutive lines that differ only by numbers/ids/timestamps -> first,
    marker with count, last. Diagnostic lines (errors, warnings, failures) are
    never merged: two errors that differ only by a line number are two errors."""
    out, i, n = [], 0, len(lines)
    tpls = [template(ln) if ln.strip() and not (important is not None and important.search(ln) and not _benign(ln))
            else None for ln in lines]
    while i < n:
        j = i
        if tpls[i] is not None:
            while j + 1 < n and tpls[j + 1] == tpls[i]:
                j += 1
        run = j - i + 1
        if run >= min_run:
            out.append(lines[i])
            out.append("  ... [%d similar lines omitted]" % (run - 2))
            out.append(lines[j])
        else:
            out.extend(lines[i:j + 1])
        i = j + 1
    return out


def group_templates(lines: list, min_count: int = 3) -> list:
    """Log-style grouping: lines sharing a template anywhere in the output are
    reduced to their first occurrence plus a count. Order is preserved."""
    counts = {}
    tpls = []
    for ln in lines:
        t = template(ln) if ln.strip() else None
        tpls.append(t)
        if t is not None:
            counts[t] = counts.get(t, 0) + 1
    seen, out = set(), []
    for ln, t in zip(lines, tpls):
        if t is None or counts[t] < min_count:
            out.append(ln)
        elif t not in seen:
            seen.add(t)
            out.append("%s  [x%d similar]" % (ln, counts[t]))
    return out


def apply_rules(lines: list, family: str, important) -> tuple:
    rules = [(re.compile(rx), label, keep) for rx, label, keep in RULES.get(family, [])]
    if not rules:
        return lines, {}
    counts, kept, out = {}, {}, []
    first_pos = {}
    for ln in lines:
        hit = None
        for rx, label, keep in rules:
            if rx.search(ln):
                hit = (label, keep)
                break
        if hit is None or (important.search(ln) and hit[1] == 0 and not _benign(ln)):
            out.append(ln)
            continue
        label, keep = hit
        counts[label] = counts.get(label, 0) + 1
        if kept.get(label, 0) < keep:
            kept[label] = kept.get(label, 0) + 1
            out.append(ln)
        elif label not in first_pos:
            first_pos[label] = len(out)
            out.append(None)  # placeholder for the summary line
    summary = {}
    for label, pos in first_pos.items():
        omitted = counts[label] - kept.get(label, 0)
        out[pos] = "  ... [%d %s omitted]" % (omitted, label)
        summary[label] = omitted
    return [ln for ln in out if ln is not None], summary


_BENIGN = re.compile(r"(?i)\b(0 errors?|0 failed|0 failures|no errors?|0 warnings?|errors?: 0|failures?: 0)\b")


def _benign(line: str) -> bool:
    return bool(_BENIGN.search(line))


def diagnostics_summary(lines: list, important) -> str | None:
    codes = {}
    n = 0
    for ln in lines:
        if not important.search(ln):
            continue
        m = _DIAG_CODE.search(ln)
        if m:
            n += 1
            codes[m.group(1)] = codes.get(m.group(1), 0) + 1
    if n < 10 or len(codes) < 1:
        return None
    top = sorted(codes.items(), key=lambda kv: -kv[1])[:8]
    return "[diagnostics by code: %s]" % ", ".join("%s x%d" % kv for kv in top)


def truncate(lines: list, max_lines: int, important) -> tuple:
    """Keep head and tail; spend the remaining budget on important lines from
    the middle. Returns (lines, omitted_count)."""
    n = len(lines)
    if max_lines <= 0 or n <= max_lines:
        return lines, 0
    head = max(5, int(max_lines * 0.35))
    tail = max(5, int(max_lines * 0.35))
    budget = max(0, max_lines - head - tail)
    mid_idx = [i for i in range(head, n - tail) if important.search(lines[i]) and not _benign(lines[i])]
    chosen = set()
    for i in mid_idx:                      # a diagnostic line with two lines before and one after
        if len(chosen) >= budget:
            break
        for j in (i, i - 1, i + 1, i - 2):
            if head <= j < n - tail and len(chosen) < budget:
                chosen.add(j)
    out = list(lines[:head])
    last = head - 1
    omitted = 0
    for i in sorted(chosen):
        gap = i - last - 1
        if gap > 0:
            out.append("  ... [%d lines omitted]" % gap)
            omitted += gap
        out.append(lines[i])
        last = i
    gap = (n - tail) - last - 1
    if gap > 0:
        out.append("  ... [%d lines omitted]" % gap)
        omitted += gap
    out.extend(lines[n - tail:])
    return out, omitted


def detect_family(primary: list, piped: bool) -> str:
    """Map normalized command tokens to a filter family."""
    if not primary:
        return "generic"
    exe = primary[0]
    sub = primary[1] if len(primary) > 1 else ""
    rest = " ".join(primary[1:])
    if exe == "git":
        if sub in ("push", "pull", "fetch", "clone", "submodule"):
            return "git-transfer"
        if sub == "status":
            return "git-status"
        return "generic"
    if exe in ("pytest", "py.test", "tox", "nox") or (exe in ("python", "python3") and "pytest" in rest):
        return "pytest"
    if exe in ("jest", "vitest", "mocha", "ava", "playwright", "cypress"):
        return "jest"
    if exe in ("npm", "yarn", "pnpm", "bun"):
        return "npm"
    if exe in ("pip", "pip3", "pipx", "conda", "mamba"):
        return "pip"
    if exe == "cargo" or exe == "rustc":
        return "cargo"
    if exe == "go":
        return "go"
    if exe in ("mvn", "mvnw"):
        return "maven"
    if exe in ("gradle", "gradlew"):
        return "gradle"
    if exe in ("docker", "podman", "docker-compose", "nerdctl"):
        if "logs" in primary[1:4]:
            return "log"
        return "docker"
    if exe in ("kubectl", "oc", "helm"):
        return "log" if sub == "logs" else "generic"
    if exe in ("journalctl", "dmesg", "tail", "logcat"):
        return "log"
    if exe in ("apt", "apt-get", "dnf", "yum", "brew", "choco", "winget", "apk", "pacman", "zypper"):
        return "pkg"
    if exe in ("psql", "mysql", "mariadb", "mongosh", "mongo", "sqlite3", "sqlplus", "sqlcmd", "clickhouse-client"):
        return "sql"
    if exe in ("tsc", "eslint", "gcc", "g++", "cc", "clang", "clang++", "make", "cmake", "ninja", "msbuild", "dotnet",
               "javac", "ruff", "flake8", "mypy", "pylint", "pyright", "golangci-lint", "shellcheck", "swiftc",
               "xcodebuild", "webpack", "vite", "rollup", "esbuild", "next", "ng", "terraform"):
        return "compiler"
    return "generic"


def optimize(text: str, family: str, level: int, max_lines: int, important, content: bool = False) -> tuple:
    """Return (new_text, meta). meta: lines_in, lines_out, omitted, rules."""
    meta = {"lines_in": text.count("\n") + 1, "family": family, "rules": {}, "omitted": 0}
    if level <= 0:
        return text, meta
    if content:
        # verbatim evidence (file content, diffs, search hits, query rows): control
        # codes are stripped and only a very generous cap applies; nothing is merged
        lines = clean(text, collapse_blank=False)
        lines, omitted = truncate(lines, max_lines * 4 if max_lines else 0, important)
        meta["omitted"] = omitted
    else:
        lines = collapse_identical(clean(text))
        if level >= 2:
            lines, rules = apply_rules(lines, family, important)
            meta["rules"] = rules
            if family == "log" or (level >= 3 and len(lines) > max(80, max_lines)):
                lines = group_templates(lines)
            # For an unknown command the numbers may be the data (a table, a report):
            # similar lines are merged only when the output would be truncated anyway.
            if family != "generic" or len(lines) > max_lines > 0:
                lines = collapse_similar(lines, important=important)
            if family == "compiler":
                summ = diagnostics_summary(lines, important)
                if summ:
                    lines.append(summ)
        lines, omitted = truncate(lines, max_lines, important)
        meta["omitted"] = omitted
    meta["lines_out"] = len(lines)
    return "\n".join(lines), meta
