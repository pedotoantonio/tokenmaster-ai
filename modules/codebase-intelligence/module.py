"""Module 04 - Codebase Intelligence Engine (hooks + CLI over indexer.py)."""
from __future__ import annotations

import importlib.util
import os
import re
import subprocess
import sys
from pathlib import Path

from core import db, paths, tokens

ID = "codebase-intelligence"
_HERE = Path(__file__).resolve().parent


def indexer():
    name = "tokenmaster_code_indexer"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, str(_HERE / "indexer.py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def counts(con) -> dict:
    f = con.execute("SELECT COUNT(*), MAX(indexed) FROM files").fetchone()
    s = con.execute("SELECT COUNT(*) FROM symbols").fetchone()[0]
    return {"files": f[0], "symbols": s, "last": f[1]}


def _spawn_background_build(root: Path) -> None:
    """Refresh the index without delaying session start. Local process only."""
    if os.environ.get("TOKENMASTER_NO_BACKGROUND") == "1":
        return
    cmd = [sys.executable, str(paths.PLUGIN_ROOT / "scripts" / "tm.py"), "index", "build", "--quiet"]
    kwargs = {"cwd": str(root), "stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    if os.name == "nt":
        kwargs["creationflags"] = 0x00000008 | 0x00000200 | 0x08000000  # DETACHED | NEW_GROUP | NO_WINDOW
    else:
        kwargs["start_new_session"] = True
    try:
        subprocess.Popen(cmd, **kwargs)
    except OSError:
        pass


def on_session_start(ctx) -> None:
    if ctx.payload.get("agent_type"):
        return
    c = counts(ctx.con)
    if ctx.cfg.get("index", {}).get("auto_refresh", True) and ctx.state.get("source") in ("startup", "resume", None):
        _spawn_background_build(ctx.root)
    if c["files"]:
        ctx.add_context("Code index: %d files, %d symbols. Before broad Grep/Read use `tm index search <terms>`, "
                        "`tm index symbol <name>`, `tm index outline <file>`, `tm index map`." % (c["files"], c["symbols"]), ID)


def post_tool(ctx) -> None:
    """Keep the index fresh for files Claude edits (one file, a few ms)."""
    if ctx.tool not in ("Edit", "Write", "MultiEdit"):
        return
    path = ctx.tool_input.get("file_path")
    if not path:
        return
    ix = indexer()
    try:
        rel = os.path.relpath(path, str(ctx.root)).replace("\\", "/")
    except ValueError:
        return
    if rel.startswith("..") or ctx.guardian().is_sensitive_path(rel):
        return
    ext = os.path.splitext(rel)[1].lower()
    lang = ix.LANG_BY_EXT.get(ext)
    if not lang or ctx.con.execute("SELECT COUNT(*) FROM files").fetchone()[0] == 0:
        return
    try:
        st = os.stat(path)
        ix.index_file(ctx.con, ctx.root, rel, st.st_mtime, st.st_size, lang)
    except OSError:
        pass


def outline(ctx, path: str, limit: int = 60) -> list:
    """Symbols of one file as (line, end_line, kind, name, parent). Uses the
    index when it is current, otherwise parses the file on the fly."""
    ix = indexer()
    p = Path(path)
    if not p.is_absolute():
        p = Path(os.getcwd()) / p
    try:
        rel = os.path.relpath(str(p), str(ctx.root)).replace("\\", "/")
        st = p.stat()
    except (OSError, ValueError):
        return []
    row = ctx.con.execute("SELECT id, mtime, size FROM files WHERE path=?", (rel,)).fetchone()
    if row and abs((row["mtime"] or 0) - st.st_mtime) < 1e-6 and row["size"] == st.st_size:
        rows = ctx.con.execute("SELECT line, end_line, kind, name, parent FROM symbols WHERE file_id=? ORDER BY line",
                               (row["id"],)).fetchall()
        syms = [tuple(r) for r in rows]
    else:
        ext = p.suffix.lower()
        lang = ix.LANG_BY_EXT.get(ext) or ix._shebang_lang(str(p))
        if not lang:
            return []
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return []
        parsed, _ = ix.parse(text, lang)
        syms = [(s[2], s[3], s[1], s[0], s[5]) for s in parsed]
    if len(syms) > limit:  # keep the top-level structure first
        top = [s for s in syms if not s[4]]
        syms = (top if len(top) >= limit // 2 else syms)[:limit]
    return syms


def format_outline(syms: list) -> str:
    return "\n".join("  L%d-%d %s %s%s" % (s[0], s[1], s[2], (s[4] + "." if s[4] else ""), s[3]) for s in syms)


def search(ctx, query: str, limit: int = 8) -> list:
    q = db.fts_query(query)
    try:
        rows = ctx.con.execute(
            "SELECT rowid, path, bm25(code_fts, 8.0, 4.0, 1.0) AS score FROM code_fts WHERE code_fts MATCH ? "
            "ORDER BY score LIMIT ?", (q, max(1, min(limit, 30)))).fetchall()
    except Exception:
        return []
    terms = [t.lower() for t in re.findall(r"\w+", query) if len(t) > 1]
    out = []
    for r in rows:
        hits = []
        syms = ctx.con.execute("SELECT name, kind, line FROM symbols WHERE file_id=? ORDER BY line", (r["rowid"],)).fetchall()
        for s in syms:
            if any(t in s["name"].lower() for t in terms):
                hits.append("L%d %s %s" % (s["line"], s["kind"], s["name"]))
            if len(hits) >= 4:
                break
        if len(hits) < 3:
            try:
                with open(os.path.join(str(ctx.root), r["path"]), encoding="utf-8", errors="replace") as fh:
                    for i, ln in enumerate(fh, 1):
                        low = ln.lower()
                        if any(t in low for t in terms):
                            hits.append("L%d: %s" % (i, ln.strip()[:110]))
                            if len(hits) >= 4:
                                break
            except OSError:
                pass
        out.append({"path": r["path"], "hits": hits})
    return out


def repo_map(ctx, budget_tokens: int = 1200, prefix: str = "") -> str:
    """Compact map: directories -> files -> top-level symbols, most connected
    files first (imported-by count), cut at a token budget."""
    rows = ctx.con.execute(
        "SELECT f.id, f.path, f.lines, f.lang, (SELECT COUNT(*) FROM symbols s WHERE s.file_id=f.id) AS ns FROM files f "
        "WHERE f.path LIKE ? ORDER BY f.path", (prefix.replace("\\", "/") + "%",)).fetchall()
    if not rows:
        return ""
    stems = {}
    for r in rows:
        stems.setdefault(os.path.splitext(os.path.basename(r["path"]))[0].lower(), []).append(r["id"])
    rank = {}
    for t in ctx.con.execute("SELECT target FROM imports"):
        stem = re.split(r"[./\\:]", t[0].strip("./"))[-1].lower()
        for fid in stems.get(stem, []):
            rank[fid] = rank.get(fid, 0) + 1
    ordered = sorted(rows, key=lambda r: (-rank.get(r["id"], 0), -r["ns"], r["path"]))
    lines, used = [], 0
    shown = 0
    for r in ordered:
        syms = ctx.con.execute("SELECT name, kind FROM symbols WHERE file_id=? AND (parent='' OR parent IS NULL) "
                               "ORDER BY line LIMIT 12", (r["id"],)).fetchall()
        names = ", ".join(s["name"] for s in syms)
        line = "%s (%dL)%s" % (r["path"], r["lines"] or 0, (": " + names) if names else "")
        cost = tokens.estimate(line)
        if used + cost > budget_tokens:
            break
        lines.append(line)
        used += cost
        shown += 1
    if shown < len(rows):
        lines.append("... +%d more files (tm index map <dir> | tm index search <terms>)" % (len(rows) - shown))
    return "\n".join(lines)


def cli(args, ctx) -> int:
    sub = args[0] if args else "status"
    rest = [a for a in args[1:] if not a.startswith("--")]
    flags = {a for a in args[1:] if a.startswith("--")}
    ix = indexer()
    if sub == "build":
        stats = ix.build(ctx.con, ctx.root, ctx.cfg, ctx.guardian(), full="--full" in flags)
        if "--quiet" not in flags:
            print("index: %(files)d files (%(indexed)d indexed, %(touched)d touched, %(skipped)d unchanged, "
                  "%(removed)d removed, %(error)d unreadable) in %(seconds)ss" % stats)
        return 0
    if sub == "status":
        c = counts(ctx.con)
        langs = ctx.con.execute("SELECT lang, COUNT(*) FROM files GROUP BY lang ORDER BY 2 DESC LIMIT 8").fetchall()
        print("index: %d files, %d symbols%s" % (c["files"], c["symbols"], "" if c["files"] else " (run: tm index build)"))
        if langs:
            print("languages: " + ", ".join("%s %d" % (l[0], l[1]) for l in langs))
        return 0
    if sub == "search":
        if not rest:
            print("usage: tm index search <terms>", file=sys.stderr)
            return 2
        res = search(ctx, " ".join(rest))
        if not res:
            print("no matches (is the index built? tm index status)")
            return 1
        for r in res:
            print(r["path"])
            for h in r["hits"]:
                print("  " + h)
        return 0
    if sub == "symbol":
        if not rest:
            print("usage: tm index symbol <name>", file=sys.stderr)
            return 2
        name = rest[0]
        rows = ctx.con.execute(
            "SELECT s.name, s.kind, s.line, s.end_line, s.signature, s.parent, f.path FROM symbols s JOIN files f "
            "ON f.id=s.file_id WHERE s.name=? COLLATE NOCASE OR s.name LIKE ? ORDER BY (s.name=?) DESC, f.path LIMIT 25",
            (name, "%" + name.replace("%", "") + "%", name)).fetchall()
        if not rows:
            print("no symbol matching %r" % name)
            return 1
        for r in rows:
            print("%s:%d-%d %s %s%s  | %s" % (r["path"], r["line"], r["end_line"], r["kind"],
                                             (r["parent"] + "." if r["parent"] else ""), r["name"], r["signature"][:100]))
        return 0
    if sub == "outline":
        if not rest:
            print("usage: tm index outline <file>", file=sys.stderr)
            return 2
        syms = outline(ctx, rest[0], limit=200)
        if not syms:
            print("no symbols found in %s" % rest[0])
            return 1
        print(format_outline(syms))
        return 0
    if sub == "map":
        budget = 1200
        for a in flags:
            if a.startswith("--budget="):
                budget = int(a.split("=", 1)[1])
        text = repo_map(ctx, budget, rest[0] if rest else "")
        print(text or "index is empty (run: tm index build)")
        return 0 if text else 1
    if sub in ("deps", "refs"):
        if not rest:
            print("usage: tm index %s <%s>" % (sub, "file" if sub == "deps" else "name"), file=sys.stderr)
            return 2
        if sub == "deps":
            rel = os.path.relpath(os.path.abspath(rest[0]), str(ctx.root)).replace("\\", "/")
            row = ctx.con.execute("SELECT id FROM files WHERE path=?", (rel,)).fetchone()
            if not row:
                print("not indexed: %s" % rel)
                return 1
            imps = [r[0] for r in ctx.con.execute("SELECT target FROM imports WHERE file_id=? ORDER BY target", (row["id"],))]
            stem = os.path.splitext(os.path.basename(rel))[0]
            users = [r[0] for r in ctx.con.execute(
                "SELECT DISTINCT f.path FROM imports i JOIN files f ON f.id=i.file_id WHERE i.target LIKE ? AND f.id!=? "
                "ORDER BY f.path LIMIT 40", ("%" + stem + "%", row["id"]))]
            print("imports (%d): %s" % (len(imps), ", ".join(imps) or "-"))
            print("imported by (%d, name-based): %s" % (len(users), ", ".join(users) or "-"))
            return 0
        name = rest[0]
        rx = re.compile(r"\b%s\b" % re.escape(name))
        try:
            rows = ctx.con.execute("SELECT path FROM code_fts WHERE code_fts MATCH ? LIMIT 60",
                                   ('body:"%s"' % name.replace('"', ""),)).fetchall()
        except Exception:
            rows = []
        n = 0
        for r in rows:
            try:
                with open(os.path.join(str(ctx.root), r["path"]), encoding="utf-8", errors="replace") as fh:
                    for i, ln in enumerate(fh, 1):
                        if rx.search(ln):
                            print("%s:%d: %s" % (r["path"], i, ln.strip()[:120]))
                            n += 1
                            if n >= 60:
                                print("... (limit reached)")
                                return 0
            except OSError:
                continue
        if not n:
            print("no references to %r in indexed files" % name)
        return 0 if n else 1
    if sub == "clear":
        for tbl in ("symbols", "imports", "code_fts", "files"):
            ctx.con.execute("DELETE FROM %s" % tbl)
        print("index cleared")
        return 0
    print("usage: tm index [build [--full]|status|search <terms>|symbol <name>|outline <file>|map [dir] [--budget=N]|"
          "deps <file>|refs <name>|clear]", file=sys.stderr)
    return 2
