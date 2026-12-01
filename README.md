# TokenMaster AI

**Intelligent Adaptive Token Optimization System for Claude Code** · v1.0.0 · Apache-2.0 · by Antonio Pedoto
[Italiano](README.it.md) · [System overview](SYSTEM_OVERVIEW.md) · [Documentation](docs/en/README.md)

TokenMaster is one Claude Code plugin with one engine that decides, locally and deterministically, when saving tokens is
worth it and when it is not. It keeps noisy tool output, repeated reads and lost context out of the conversation, and it
steps aside whenever an optimization could hide something you need.

Quality always has priority over savings.

## What it does

| Area | Module | In practice |
|---|---|---|
| Command output | terminal-optimizer | `pip`, `npm`, test runners, builds, Docker, logs: progress noise is folded, errors and summaries stay, the full output is one `tm raw <id>` away |
| File reads | intelligent-file-reader, duplicate-prevention | an unchanged file read twice, or the same search repeated with nothing changed, is pointed out once; very large files get an outline first |
| Finding code | codebase-intelligence | incremental symbol / import / full-text index: `tm index search`, `symbol`, `outline`, `map` |
| Large documents | context-manager | local FTS index; fetch only the chunk you need |
| Continuity | session-recovery, task-planner, project-memory | checkpoints survive compaction; a compact resume block; searchable per-project memory |
| Answers | response-compression | a 60–130 token style block, injected once per context |
| Models | model-router | deterministic tier recommendation plus `tm-scout` (Haiku) and `tm-worker` (Sonnet) subagents |
| Insight | token-analytics, mcp-optimizer | real usage from transcripts, estimated savings, read-only MCP audit |
| Control | adaptive-engine, security-guardian | measures every strategy per command family and switches off what does not pay; vetoes anything risky |

## Design decisions that differ from similar tools

- **Commands are never rewritten.** Output is filtered after execution through the official `PostToolUse`
  `updatedToolOutput` field, so the command line, its exit status and your permission rules are untouched.
- **No MCP server.** Tool schemas cost context on every request; TokenMaster uses hooks and a small CLI (`tm`).
- **No per-turn reminders.** The style block is injected once per context.
- **Advise once, never block twice.** A refused Read/Grep/Glob/Bash call always succeeds when repeated.
- **Failed commands are never touched**, and `cat` / `grep` / `git diff` / SQL output is only cleaned.
- **Zero dependencies.** Python 3.9+ standard library and SQLite FTS5. No telemetry, no network, no proxy.

## Install

```sh
git clone https://github.com/pedotoantonio/tokenmaster-ai.git && cd tokenmaster-ai
./install.sh --dry-run          # shows every step, changes nothing
./install.sh                    # user scope; add --statusline for the status line
```

Windows: `.\install.ps1` (Git for Windows is required for hooks). Manual alternative:

```sh
claude plugin marketplace add /path/to/tokenmaster-ai
claude plugin install tokenmaster-ai@tokenmaster
```

Try it for one session without installing: `claude --plugin-dir /path/to/tokenmaster-ai`.

## Use

```
/tokenmaster-ai:tokenmaster            status
/tokenmaster-ai:tokenmaster eco        switch mode (auto, eco, lite, balanced, aggressive, maximum,
                                       development, debug, documentation, security, research, architect, off)
/tokenmaster-ai:tokenmaster stats      real usage + estimated savings
/tokenmaster-ai:tokenmaster doctor     self-diagnosis
```

Everything is also available from the shell as `tm <command>` (`tm help`).

## Measured results (offline benchmark, this repository)

`tm benchmark` replays a synthetic corpus of 16 realistic command outputs through the filters. Every mode must pass a
quality gate: no line marked essential (errors, failing tests, summaries) may be lost.

| Mode | Tool-output tokens kept out (estimated) | Quality gate |
|---|---:|---|
| lite | 36.5% | pass |
| auto / balanced / eco | 84.3% | pass |
| aggressive | 88.5% | pass |
| maximum | 91.2% | pass |
| debug | 21.4% | pass |
| security | 10.0% | pass |

A scripted workload (reads, repeated reads, searches, builds, tests) replayed through the real hooks: 63.4% of tool-output tokens kept out in AUTO, 77.9% in ECO.

Read these numbers correctly: they are estimates (~4 characters per token) on **tool output only**, from a synthetic
corpus. A real session also contains prompts, reasoning, edits and cached context that TokenMaster does not touch, so
whole-session savings are lower and depend on your work. They are not a guaranteed reduction of subscription quota.
Use `tm stats` for your own figures. No live A/B run against other tools was performed; see
[benchmarks](docs/en/benchmarks.md).

## Limits you should know

- Each hook is a short Python process: about 160–280 ms per hook call on the Windows 11 development machine, depending on the Python interpreter (40–75 ms of that is interpreter start-up alone).
- Hooks cannot switch the model of a running session; the router recommends and the subagents route.
- Non-Python languages are indexed with regular expressions (optional, experimental Tree-sitter adapter).
- Search is lexical (FTS5/BM25); there is no embedding-based semantic search.

## Repository layout

```
.claude-plugin/   plugin and marketplace manifests        hooks/        hook registration
core/             engine, config, storage, classifier     modules/      the 14 modules
skills/           the `tokenmaster` skill                  agents/       tm-scout, tm-worker
scripts/          tm CLI, hook entry, installer, packaging dashboard/    optional local dashboard
adapters/         optional integrations                    benchmarks/   offline + opt-in live benchmark
tests/            unit and integration tests               docs/         manuals (en, it)
```

## Development

```sh
python3 -m unittest discover -s tests     # 79 tests
python3 scripts/tm.py benchmark --save
python3 scripts/package.py build          # zip + sha256 + checksums
```

See [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md) and
[THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).
