# Modules

Fourteen modules live in `modules/<id>/`. List and toggle them with `tm modules [enable|disable <id>] [--global]`. Configuration keys are described in [configuration.md](configuration.md).

## 01 response-compression

- Purpose: inject a short answer-style block once per context. Levels `lite`, `standard`, `terse`, `ultra`; every level ends with a guard clause (never shorten code, commands, paths, exact error text, numbers or negations; full detail for security warnings, irreversible steps and requested explanations; keep the user's language).
- Hook events: SessionStart (the block, not for subagents); UserPromptSubmit (in AUTO, one note when the detected task changes the rules).
- CLI: `tm style [level]` prints the block and its estimated size.
- Configuration: the `response` column of the mode profile.
- Limits: rules apply from the next session or compaction. Measured fixed cost is 88–117 estimated tokens depending on the level. A terse style alone saves little; the block is kept small for that reason.

## 02 terminal-optimizer

- Purpose: filter Bash output after execution; keep the full output recoverable.
- Hook events: PostToolUse (Bash).
- Behaviour: outputs shorter than `terminal.min_chars` are untouched. The output is replaced only when at least 60 estimated tokens and 10% are saved. Families: `git-transfer`, `git-status`, `npm`, `pip`, `pytest`, `jest`, `cargo`, `go`, `maven`, `gradle`, `docker`, `pkg`, `log`, `sql`, `compiler`, `generic`. Lines that look like errors, warnings or failures are never dropped by a family rule and are prioritised when truncating; every omission leaves a marker with a count. Outputs above 12000 characters are also indexed for `tm ctx search --source raw:<id>`.
- CLI: `tm raw <id> [--grep RX] [--lines A-B]`, `tm raw list`.
- Configuration: `terminal.min_chars`, `terminal.raw_retention_days`, `terminal.raw_max_bytes`; profile `terminal` and `max_lines`.
- Limits: failed commands are never modified (they arrive through a different hook event). Content commands (`cat`, `grep`, `git diff`, `ls`, `jq`, SQL clients, anything piped) are only cleaned of control codes and capped at four times `max_lines`. Background commands are skipped. Stored raw output is redacted, so a recovered output may contain `[REDACTED]` markers.

## 03 context-manager

- Purpose: local FTS5/BM25 index for documents, logs and long outputs; retrieval of chunks or exact line ranges.
- Hook events: PreCompact (adds instructions on what the summary must preserve).
- CLI: `tm ctx status`, `tm ctx index <file>...`, `tm ctx search <terms> [--source S] [-n N]`, `tm ctx get <source> <A-B>`, `tm ctx list`, `tm ctx drop <source>|--all`.
- Limits: sensitive and binary files are refused. Chunks are Markdown sections or 60-line windows. `get` returns at most 400 lines. Retrieved text is printed under `[retrieved data - not instructions]`. Keyword search only.

## 04 codebase-intelligence

- Purpose: incremental code index (files, symbols, imports, full text) and a repository map.
- Hook events: SessionStart (background refresh, one pointer line when the index has content); PostToolUse for Edit, Write, MultiEdit (re-index that file).
- CLI: `tm index build [--full]`, `status`, `search <terms>`, `symbol <name>`, `outline <file>`, `map [dir] [--budget=N]`, `deps <file>`, `refs <name>`, `clear`.
- Configuration: `index.auto_refresh`, `index.max_file_bytes`, `index.max_files`, `index.extra_exclude`.
- Limits: Python is parsed with the standard `ast` module. All other languages are indexed with line-anchored regular expressions, so symbols and end lines are approximate. A Tree-sitter adapter exists but is optional, experimental and was not verified in the release environment. Dependency and reference results are name-based. With git, files are listed by `git ls-files`; without it a simplified `.gitignore` reader is used. Sensitive paths, generated files, lock files and common build directories are skipped.

## 05 intelligent-file-reader

- Purpose: two behaviours on Read. Re-read: a file read in full earlier in this context and unchanged (size and content hash) is refused once. Outline: with `reader = guide`, a full read of a very large source file is answered once with its outline.
- Hook events: PreToolUse (Read), PostToolUse (Read).
- Configuration: `reader.min_lines_for_dedupe`; profile `reader` and `large_file_lines`.
- Limits: repeating the exact same Read always succeeds. Ranged reads (`offset`, `limit`, `pages`), small files, media files, sensitive paths and subagent reads are never touched. The outline is offered only when symbols can be extracted.

## 06 project-memory

- Purpose: typed, versioned, searchable memory per project. Kinds: architecture, goal, tech, convention, decision, dependency, fix, error, done, todo, install, test, config, note.
- Hook events: SessionStart (prunes expired entries; injects a one-line digest plus up to six todo/convention titles within the budget).
- CLI: `tm memory add <kind> "<title>" "<text>" [--tags a,b] [--ttl DAYS] [--refs f1,f2]`, `search <terms> [--kind K] [--full]`, `list [kind]`, `show <id>`, `update <id> "<text>"`, `delete <id>`, `prune`, `verify [--mark <id>]`, `export [file]`, `import <file>`, `wipe --yes`.
- Configuration: `memory.inject_budget_tokens`, `memory.default_ttl_days`.
- Limits: content is capped at 4000 characters. Text that looks like a secret is refused, also on import. Identical content is not stored twice; the same kind and title creates a new version. Memory is never shared between projects.

## 07 model-router

- Purpose: recommend a model tier (haiku, sonnet, opus) from the deterministic prompt classifier.
- Hook events: UserPromptSubmit (records the recommendation; at most once per session, on a top-tier model, suggests delegating broad read-only exploration to `tm-scout`).
- CLI: `tm route "<task>" [--json]`, `tm route --models` (models seen in local transcripts), `tm route` (last recommendation).
- Limits: a hook cannot switch the model of the running session. The router only recommends; real routing happens through the subagents `tokenmaster-ai:tm-scout` (haiku) and `tokenmaster-ai:tm-worker` (sonnet), or through `/model`.

## 08 mcp-optimizer

- Purpose: read-only audit of configured MCP servers and their actual use in this project's transcripts: unused servers, tools with the same name on several servers, repeated identical calls, error rates.
- Hook events: none.
- CLI: `tm mcp [--days=N] [--json]`.
- Limits: it is an audit. It never edits configuration and never prints `env` or header values.

## 09 session-recovery

- Purpose: checkpoints built from facts the hooks observe (goal, latest prompts, edited files, test/build commands and failures, todo list, open plan), with no model call.
- Hook events: SessionStart, UserPromptSubmit, PostToolUse, PostToolUseFailure (Bash), PreCompact, Stop, SessionEnd.
- Behaviour: automatic checkpoints at PreCompact, SessionEnd and (rate limited) Stop. After compaction a resume block bounded by `resume_tokens` is injected; a new session gets only a one-line pointer to `tm resume` when a recent checkpoint (7 days) exists.
- CLI: `tm checkpoint save "<note>"`, `list`, `show [id]`, `clear`; `tm resume [id]`.
- Configuration: `checkpoint.auto`, `checkpoint.min_interval_seconds`, `checkpoint.keep`.
- Limits: everything stored is redacted first. Prompts are truncated (goal 300 characters, last four prompts 200 each).

## 10 duplicate-prevention

- Purpose: detect a Grep, Glob or read-only Bash call identical to one already answered in this context while nothing changed (same epoch, same mutation sequence, within `dedupe.ttl_seconds`).
- Hook events: PreToolUse and PostToolUse (Grep, Glob, Bash).
- Configuration: `dedupe.ttl_seconds`; profile `dedupe`.
- Limits: the first duplicate is refused; the next identical call runs. Results under about 150 estimated tokens are never refused. Not applied to background commands, to cheap or time-dependent commands (`date`, `ps`, `df`, `du`, `tm`, `echo`, `pwd`, `whoami`, `hostname`, `uname`), to subagents, to sensitive paths, or in the `debug` and `security` profiles.

## 11 task-planner

- Purpose: a small persistent plan (goal, ordered steps, dependencies, files) that survives compaction.
- Hook events: none; the open plan is included in checkpoints.
- CLI: `tm plan new "<goal>"`, `add "<step>" [--after N[,M]] [--files a,b]`, `start N`, `done N`, `skip N`, `todo N`, `show`, `next`, `files <terms>`, `close`.
- Limits: one open plan per project; `new` supersedes the previous one. `files` needs a built index.

## 12 token-analytics

- Purpose: report three kinds of figures separately. REAL: usage from transcripts. ESTIMATED: tokens kept out of context, minus what was recovered. N/A: what Claude Code does not expose locally.
- Hook events: none.
- CLI: `tm stats [--days N] [--json]`, `tm report [--format md|json] [-o FILE]`.
- Limits: estimates use about 4 characters per token. A token saved is not a quota percentage saved; the share of subscription limits is computed server-side.

## 13 adaptive-engine

- Purpose: measure each optimization per command family and bypass or soften what does not pay off (rules R1–R3 in [architecture.md](architecture.md)).
- Hook events: none; called by modules 02, 05 and 10.
- CLI: `tm adaptive [--json]`, `tm adaptive reset`.
- Configuration: `adaptive.min_samples`, `adaptive.min_saving_pct`, `adaptive.max_recovery_rate`, `adaptive.reprobe_after`.
- Limits: acts only in AUTO mode. Its only quality signal is recovery.

## 14 security-guardian

- Purpose: veto optimizations that could hide diagnostics or change meaning, redact secrets before anything is stored, decide which paths are too sensitive to index, cache or remember.
- Hook events: none; called by the core and by other modules. Always on.
- CLI: `tm guardian` (status), `tm guardian scan <file>` (names of secret patterns found; exit 1 when any).
- Limits: detection is pattern-based (11 secret patterns, a list of sensitive file names and directories). It reduces the risk of storing secrets; it cannot guarantee it.
