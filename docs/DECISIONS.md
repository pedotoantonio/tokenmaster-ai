# Architecture decisions (1.0.0)

Short record of the decisions that shaped TokenMaster, with the evidence behind each one.

| # | Decision | Why | Evidence |
|---|---|---|---|
| 1 | Filter command output **after** execution (`PostToolUse` + `updatedToolOutput`) instead of rewriting the command in `PreToolUse` | The command line, its side effects, exit status and the permission flow stay exactly as the user and their allow/deny rules expect. A rewrite needs `permissionDecision: allow` to avoid extra prompts, which widens the permission surface | Claude Code hooks reference; RTK issue tracker (rewrites dropping `npx`, hidden merge commits) |
| 2 | No MCP server | Tool definitions are sent with every request; on short tasks this fixed cost can exceed the saving | Context Mode issue #1426 (maintainer-confirmed +2.2% on six short tasks) |
| 3 | Style rules injected once per context, 60–130 tokens, no per-turn reminder | A terse "voice" alone yields only a few percent; the rules must cost less than they save | Caveman author benchmarks (~3% vs a plain "be concise" baseline; ruleset ~1,160 tokens) |
| 4 | Python standard library only, SQLite FTS5 for every index | Installable anywhere Claude Code runs without a package manager, Node or a compiler | Context Mode needs Node 24+; claude-mem needs Bun + uv + Node |
| 5 | "Advise once, never block twice" for duplicate reads and searches | A wrong refusal must cost one extra call at most, never block work | Context Mode issue #1419 (non-configurable Read deny) |
| 6 | Failed commands and content commands (`cat`, `grep`, `git diff`, SQL, pipes) are never restructured | Their output is evidence; a lossy filter there changes conclusions | RTK issue #1853 |
| 7 | The adaptive engine acts only in AUTO and only on local measurements (yield, recoveries) | An explicit mode chosen by the user must behave as documented; no model call to decide how to save tokens | Requirement "prefer local deterministic algorithms" |
| 8 | Savings are reported as estimates, separately from real transcript usage | No local tokenizer exists; quota accounting is server-side | Claude Code status line and transcript fields |
| 9 | Per-project databases under `~/.tokenmaster`, never inside the repository | No working-tree changes, no accidental commits of memory or raw output, clean separation between projects | - |
| 10 | Modules are folders with a manifest, imported lazily per event and per tool | A hook pays only for the modules that can act on that call | Measured hook latency (see benchmarks) |
| 11 | The installer registers the plugin through `claude plugin` and edits only `statusLine` (opt-in) | Hooks cannot be duplicated or overwritten because none are written to `settings.json` | `tests/test_install.py` |
| 12 | Error text from tool output never enters the PreCompact instruction channel; injected recovery data is labelled as data | Tool output is untrusted and must not gain instruction authority | Security review, 2026-11-30 |
