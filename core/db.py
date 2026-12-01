"""Per-project SQLite storage with forward-only schema migrations."""
from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

from . import paths

SCHEMA_VERSION = 1

_MIGRATIONS = {
    1: """
    CREATE TABLE IF NOT EXISTS events(
        id INTEGER PRIMARY KEY, ts REAL NOT NULL, session TEXT, module TEXT NOT NULL,
        kind TEXT NOT NULL, family TEXT, orig_tokens INTEGER DEFAULT 0, opt_tokens INTEGER DEFAULT 0,
        ms REAL DEFAULT 0, meta TEXT);
    CREATE INDEX IF NOT EXISTS events_ts ON events(ts);
    CREATE INDEX IF NOT EXISTS events_mod ON events(module, family);

    CREATE TABLE IF NOT EXISTS session_state(
        session TEXT PRIMARY KEY, data TEXT NOT NULL, updated REAL NOT NULL);

    CREATE TABLE IF NOT EXISTS tool_calls(
        session TEXT NOT NULL, key TEXT NOT NULL, tool TEXT, epoch INTEGER, mut_seq INTEGER,
        state TEXT, ts REAL, hits INTEGER DEFAULT 1, warned INTEGER DEFAULT 0, summary TEXT,
        PRIMARY KEY(session, key));

    CREATE TABLE IF NOT EXISTS raw_outputs(
        id INTEGER PRIMARY KEY, ts REAL, session TEXT, command TEXT, path TEXT,
        orig_tokens INTEGER, opt_tokens INTEGER, recovered INTEGER DEFAULT 0, family TEXT);

    CREATE TABLE IF NOT EXISTS memory(
        id INTEGER PRIMARY KEY, kind TEXT NOT NULL, title TEXT NOT NULL, content TEXT NOT NULL,
        hash TEXT NOT NULL UNIQUE, tags TEXT DEFAULT '', created REAL, updated REAL,
        expires REAL, version INTEGER DEFAULT 1, verified REAL, source TEXT DEFAULT 'manual',
        refs TEXT DEFAULT '');
    CREATE VIRTUAL TABLE IF NOT EXISTS memory_fts USING fts5(title, content, tags, tokenize='porter unicode61');
    CREATE TABLE IF NOT EXISTS memory_history(
        id INTEGER PRIMARY KEY, memory_id INTEGER, version INTEGER, title TEXT, content TEXT, ts REAL);

    CREATE TABLE IF NOT EXISTS files(
        id INTEGER PRIMARY KEY, path TEXT NOT NULL UNIQUE, hash TEXT, mtime REAL, size INTEGER,
        lang TEXT, lines INTEGER, indexed REAL);
    CREATE TABLE IF NOT EXISTS symbols(
        id INTEGER PRIMARY KEY, file_id INTEGER NOT NULL, name TEXT NOT NULL, kind TEXT,
        line INTEGER, end_line INTEGER, signature TEXT, parent TEXT);
    CREATE INDEX IF NOT EXISTS symbols_file ON symbols(file_id);
    CREATE INDEX IF NOT EXISTS symbols_name ON symbols(name);
    CREATE TABLE IF NOT EXISTS imports(file_id INTEGER NOT NULL, target TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS imports_file ON imports(file_id);
    CREATE INDEX IF NOT EXISTS imports_target ON imports(target);
    CREATE VIRTUAL TABLE IF NOT EXISTS code_fts USING fts5(path, names, body, tokenize='unicode61');

    CREATE TABLE IF NOT EXISTS docs(
        id INTEGER PRIMARY KEY, source TEXT NOT NULL, hash TEXT, ts REAL, chunks INTEGER, tokens INTEGER);
    CREATE VIRTUAL TABLE IF NOT EXISTS doc_fts USING fts5(source UNINDEXED, heading, body, lines UNINDEXED,
        tokenize='porter unicode61');

    CREATE TABLE IF NOT EXISTS checkpoints(
        id INTEGER PRIMARY KEY, ts REAL, session TEXT, kind TEXT, note TEXT, data TEXT);

    CREATE TABLE IF NOT EXISTS plans(
        id INTEGER PRIMARY KEY, ts REAL, goal TEXT, status TEXT DEFAULT 'open');
    CREATE TABLE IF NOT EXISTS plan_steps(
        id INTEGER PRIMARY KEY, plan_id INTEGER, pos INTEGER, text TEXT, status TEXT DEFAULT 'todo',
        deps TEXT DEFAULT '', files TEXT DEFAULT '', updated REAL);

    CREATE TABLE IF NOT EXISTS adaptive(
        module TEXT NOT NULL, family TEXT NOT NULL, n INTEGER DEFAULT 0, orig INTEGER DEFAULT 0,
        opt INTEGER DEFAULT 0, ms REAL DEFAULT 0, recoveries INTEGER DEFAULT 0,
        state TEXT DEFAULT 'active', level_delta INTEGER DEFAULT 0, since_change INTEGER DEFAULT 0,
        updated REAL, PRIMARY KEY(module, family));

    CREATE TABLE IF NOT EXISTS usage_cache(
        transcript TEXT PRIMARY KEY, mtime REAL, size INTEGER, data TEXT);
    """,
}


def connect(root: Path | str | None = None, path: Path | str | None = None) -> sqlite3.Connection:
    if path is None:
        path = paths.project_dir(Path(root) if root else paths.find_project_root()) / "tm.db"
    con = sqlite3.connect(str(path), timeout=3.0, isolation_level=None)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA synchronous=NORMAL")
    con.execute("PRAGMA busy_timeout=3000")
    migrate(con)
    return con


def migrate(con: sqlite3.Connection) -> None:
    cur = con.execute("PRAGMA user_version").fetchone()[0]
    if cur >= SCHEMA_VERSION:
        return
    for v in range(cur + 1, SCHEMA_VERSION + 1):
        con.executescript("BEGIN;" + _MIGRATIONS[v] + "PRAGMA user_version=%d;COMMIT;" % v)


def log_event(con, session, module, kind, family="", orig=0, opt=0, ms=0.0, meta=None) -> None:
    con.execute(
        "INSERT INTO events(ts,session,module,kind,family,orig_tokens,opt_tokens,ms,meta) VALUES(?,?,?,?,?,?,?,?,?)",
        (time.time(), session or "", module, kind, family or "", int(orig), int(opt), float(ms),
         json.dumps(meta, separators=(",", ":")) if meta else None))


def get_state(con, session: str) -> dict:
    row = con.execute("SELECT data FROM session_state WHERE session=?", (session or "",)).fetchone()
    if row:
        try:
            return json.loads(row[0])
        except ValueError:
            pass
    return {}


def set_state(con, session: str, data: dict) -> None:
    con.execute(
        "INSERT INTO session_state(session,data,updated) VALUES(?,?,?) "
        "ON CONFLICT(session) DO UPDATE SET data=excluded.data, updated=excluded.updated",
        (session or "", json.dumps(data, separators=(",", ":")), time.time()))


def fts_query(text: str, prefix: bool = True) -> str:
    """Build a safe FTS5 MATCH expression from free text (no operator injection)."""
    import re
    terms = [t for t in re.findall(r"[\w]+", text or "", re.UNICODE) if len(t) > 1][:12]
    if not terms:
        return '""'
    return " OR ".join('"%s"%s' % (t.replace('"', ""), "*" if prefix else "") for t in terms)
