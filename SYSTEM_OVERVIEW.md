# TokenMaster AI — System overview

**Intelligent Adaptive Token Optimization System for Claude Code**
Version 1.0.0 · Apache-2.0 · Author: Antonio Pedoto

This document describes what the system is, how it is built and what has been verified. For installation and daily use
see [README.md](README.md) and the manuals in [docs/en](docs/en/README.md) and [docs/it](docs/it/README.md).

## 1. Purpose

Claude Code sessions spend a large share of their context on material that carries little information: progress lines
from package managers, hundreds of passing tests, files read twice, searches repeated with nothing changed, and state
that is lost at every compaction. TokenMaster AI is a single Claude Code plugin that keeps this material out of the
conversation while leaving everything that matters untouched.

Its governing rule is that **quality has priority over savings**: any optimization that could hide an error, a failing
test, a diff or a security finding is not applied.

## 2. Scope

| In scope | Out of scope |
|---|---|
| Output of shell commands run by Claude Code | Changing or rewriting the commands themselves |
| Repeated file reads and searches | Blocking a read or a search the model insists on |
| Locating code through a local index | Embedding-based semantic search |
| Per-project memory, plans and session checkpoints | Storing credentials (refused by design) |
| Usage analytics from local transcripts | Altering authentication, quotas or their accounting |
| Model tier recommendations and routing subagents | Switching the model of a running session (not supported by hooks) |

## 3. Architecture

```
Claude Code hook event (JSON on stdin)
            │
            ▼
   scripts/hook.py ──► core/engine.py  — TokenMaster Core
                         1. configuration and effective profile (mode, task, context pressure)
                         2. shared bookkeeping: context epoch, mutation sequence, turn
                         3. registry: imports only the modules subscribed to this event and tool
                         4. runs them by priority inside a time budget, fail-open
                         5. merges their results into one JSON document
            │
            ▼
   additionalContext │ one-time deny with explanation │ updatedToolOutput
```

**Coordination rules enforced by the core**

- One decision per tool call and one transformation per tool output: modules cannot stack or conflict.
- Injected context has a hard character budget per event.
- The security guardian runs first and can veto any optimization.
- Any internal error results in "no optimization", never in a failed tool call.

**Storage.** One SQLite database per project under `~/.tokenmaster/`, outside the repository. It holds the code index,
the document index, project memory, checkpoints, plans, statistics and the adaptive engine's measurements.

**Technology.** Python 3.9+ standard library and SQLite FTS5. No third-party packages, no network access, no telemetry,
no background service.

## 4. Modules

| # | Module | Responsibility |
|---|---|---|
| 01 | response-compression | Short answer-style rules, injected once per context (60–130 tokens) |
| 02 | terminal-optimizer | Family-aware filtering of command output; full output recoverable with `tm raw` |
| 03 | context-manager | Full-text index for large documents and outputs; compaction guidance |
| 04 | codebase-intelligence | Incremental, hash-based index of symbols, imports and text; repository map |
| 05 | intelligent-file-reader | Detects unchanged re-reads; outline-first for very large files |
| 06 | project-memory | Typed, versioned, expiring, searchable memory with import and export |
| 07 | model-router | Deterministic task classification; `tm-scout` (Haiku) and `tm-worker` (Sonnet) subagents |
| 08 | mcp-optimizer | Read-only audit of configured MCP servers and their real usage |
| 09 | session-recovery | Automatic and manual checkpoints; compact resume block after compaction |
| 10 | duplicate-prevention | Identical read-only calls on unchanged state |
| 11 | task-planner | Small persistent plan with dependencies |
| 12 | token-analytics | Real usage from transcripts, estimated savings, always reported separately |
| 13 | adaptive-engine | Measures each strategy per command family; bypasses or softens what does not pay off |
| 14 | security-guardian | Vetoes, secret redaction, sensitive-path exclusion; cannot be disabled |

Every module is a folder with a manifest and an implementation, and can be enabled or disabled per project.

## 5. Operating modes

`off`, `auto` (default), `eco`, `lite`, `balanced`, `aggressive`, `maximum`, `development`, `debug`, `documentation`,
`security`, `research`, `architect`.

In `auto`, each prompt is classified locally by keyword scoring (English and Italian). Debugging, security,
documentation, research and architecture tasks switch to their own profile; ordinary development keeps the conservative
default. When the real context usage reported by the status line reaches 70%, output caps are tightened.

## 6. Design principles

1. **Filter after execution.** Output is replaced through the official `PostToolUse` `updatedToolOutput` field. The
   command line, its side effects, its exit status and the user's permission rules are never altered.
2. **No MCP server.** Tool definitions add a fixed cost to every request; the system uses hooks and a small CLI (`tm`).
3. **Advise once, never block twice.** A refused duplicate call always succeeds when repeated.
4. **Evidence stays verbatim.** Failed commands are never modified; output of `cat`, `grep`, `git diff`, SQL clients and
   piped commands is only cleaned of control codes.
5. **Local and deterministic.** No model call is made to decide how to save tokens.
6. **Measured, not assumed.** The adaptive engine keeps a strategy only where it demonstrably saves.
7. **Honest accounting.** Savings are estimates; real usage comes from transcripts; quota impact is not claimed.

## 7. Security model

- No telemetry, no network client in the runtime, no API proxy.
- Hooks never grant permissions; they can refuse a duplicate once or replace output text after a command has run.
- Content from repositories, logs and tools is treated as data and never enters an instruction channel.
- Stored data is redacted for secrets; memory refuses credential-like entries; sensitive paths are never indexed.
- A configuration file inside a repository can change tuning values only.
- The optional dashboard listens on the loopback interface with a per-run access token.

Details: [SECURITY.md](SECURITY.md).

## 8. Verification status

| Item | Result |
|---|---|
| Automated tests | 79 passing (unit and integration) |
| Plugin validation | `claude plugin validate` passes |
| Live session | Hooks observed firing; replaced output accepted by Claude Code; re-read advice behaves as designed |
| Installer | Install, uninstall and reinstall verified; user settings restored exactly on uninstall |
| Offline benchmark | Quality gate passed in every mode |

**Offline benchmark** (synthetic corpus of 16 command outputs, estimated at about 4 characters per token):

| Mode | Tool-output tokens kept out |
|---|---:|
| lite | 36.5% |
| auto / balanced / eco | 84.3% |
| aggressive | 88.5% |
| maximum | 91.2% |

These figures apply to tool output only. Whole-session savings are lower, depend on the work being done, and have not
been measured in live sessions. They are not a guaranteed reduction of subscription usage.

## 9. Known limitations

- Each hook is a short Python process: roughly 160–280 ms per call on the Windows 11 development machine.
- Verified on Windows 11 only; Linux, macOS, WSL2, Docker and SSH environments are untested.
- Non-Python languages are indexed with regular expressions; the optional Tree-sitter adapter is unverified.
- No live A/B comparison against other optimization tools has been run.
- On Windows, hooks require Git for Windows.

## 10. Related work

The design was informed by Caveman, RTK, Context Mode, ccusage, claude-mem, codebase-memory-mcp, aider, Serena,
claude-context and claude-code-router. Only ideas were reused; no third-party code is included. See
[THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).

## 11. Project status and contributions

Version 1.0.0 is the first public release. Issues, measurements from real projects and pull requests are welcome; see
[CONTRIBUTING.md](CONTRIBUTING.md). TokenMaster AI is an independent project and is not affiliated with Anthropic.
