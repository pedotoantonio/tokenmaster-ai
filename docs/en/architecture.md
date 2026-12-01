# Architecture

## Design choices

- One engine, many modules. A hook invocation is one call to `core.engine.handle()`; modules are imported lazily and only for the events and tools they declare.
- Command output is filtered after execution, through PostToolUse and `updatedToolOutput`. Commands are never rewritten and the permission flow is untouched.
- No MCP server is shipped: tool schemas would add a fixed cost to every context.
- The answer-style block is injected once per context, with no per-turn reminder.
- Local and deterministic: no model calls, no network, Python standard library and SQLite FTS5 only.

## Hook flow

```mermaid
flowchart TD
    A[Claude Code hook event] --> B["hooks/hooks.json runs scripts/hook.py EVENT"]
    B --> C{TOKENMASTER_DISABLE=1?}
    C -- yes --> Z[exit 0, no output]
    C -- no --> D["core.engine.handle(event, payload)"]
    D --> E["Context: config, effective profile, session state, SQLite"]
    E --> F{mode off?}
    F -- yes --> Z
    F -- no --> G["Bookkeeping: epoch, mut_seq, turn, task"]
    G --> H["registry.for_event: enabled modules for this event and tool"]
    H --> I["Module handlers in priority order, inside the time budget"]
    I --> J["Merge: additionalContext, deny, updatedToolOutput, compaction text"]
    J --> K[One JSON document on stdout, exit 0]
```

Priority order (lower runs first): `security-guardian` 1, `adaptive-engine` 15, `duplicate-prevention` 20, `response-compression` 20, `intelligent-file-reader` 25, `terminal-optimizer` 30, `context-manager` 40, `session-recovery` 45, `project-memory` 50, `task-planner` 55, `codebase-intelligence` 60, `model-router` 70, `mcp-optimizer` 80, `token-analytics` 90. The guardian and the adaptive engine subscribe to no event: other modules call them (`ctx.veto()`, `adaptive.decide()`).

## Coordination rules

These are enforced by the engine, not by the modules:

| Rule | Implementation |
|---|---|
| Fail-open | Any exception in a module or in the engine is logged and means "no optimization"; the hook still exits 0 |
| One decision per tool call | The first `deny_once()` wins and stops the dispatch; later modules are skipped |
| One transformation per content | `replace_output()` succeeds only for the first caller |
| Bounded injected context | Hard character budget per event (SessionStart 2400, UserPromptSubmit 600, PreToolUse 1800, PostToolUse 600) |
| Guardian first | A module asks `ctx.veto(<optimization>)` before acting; if the guardian itself fails, the optimization is vetoed |
| Time budget | Dispatch stops once `hooks.time_budget_ms` (1500) is exceeded, except at SessionStart |

"Advise once, never block twice" is a module-level policy built on the first rule: a refused Read, Grep, Glob or Bash call always succeeds when repeated identically, and that repeat is recorded as a recovery.

## Shared bookkeeping

| Counter | Changes when | Used for |
|---|---|---|
| `epoch` | SessionStart with source `compact` or `clear` | earlier results are no longer in context: read and duplicate tracking is invalidated |
| `mut_seq` | Edit, Write, MultiEdit, NotebookEdit, or a Bash command that is not read-only | a search or command may give a different result: duplicate tracking is invalidated |
| `turn` | every user prompt | checkpoint data |
| `task` | prompt classification | AUTO profile selection |

## AUTO profile selection

With mode `auto`, every prompt is classified by `core/classify.py`: keyword scoring in English and Italian, no model call. The categories are `security`, `debug`, `architect`, `research`, `documentation`, `development` (ties resolved in that order; documentation and research give way to development when action verbs are at least as frequent). Short prompts without keywords ("ok", "continue") keep the current task.

For the specialised tasks (`security`, `debug`, `architect`, `research`, `documentation`) the profile with the same name is applied from `config/modes.json`. Ordinary `development` work, and the time before any prompt has been classified, use the conservative `auto` profile. When the task changes to or from a relaxed profile, `response-compression` tells the model once.

The classifier also yields a complexity (1 to 3) and a recommended tier (haiku, sonnet, opus) used by the model router.

Context-pressure rule: when the TokenMaster status line is installed, it caches the real context percentage reported by Claude Code. If that figure is less than 30 minutes old and at least 70%, and the profile is not `debug` or `security`, `max_lines` is multiplied by 0.6 (minimum 40) and `large_file_lines` by 0.6 (minimum 300). This applies in AUTO only.

An explicit mode chosen by the user is applied exactly as configured: no task switching, no pressure rule, no adaptation.

## Adaptive rules

`adaptive-engine` keeps a rolling record per (module, family), for example (`terminal-optimizer`, `pip`) or (`intelligent-file-reader`, `reread`). Rules are local and deterministic and act only in AUTO.

| Rule | Condition | Effect |
|---|---|---|
| R1 low yield | at least `adaptive.min_samples` (8) observations and saving below `adaptive.min_saving_pct` (5%) | the family is bypassed: the filter is not executed |
| R2 quality signal | recoveries divided by observations above `adaptive.max_recovery_rate` (0.3) | the optimization is softened one level for that family (`level_delta` -1, at most -2) |
| R3 re-probe | `adaptive.reprobe_after` (50) skipped calls on a bypassed family | the family is tried again with a fresh measurement window |

A recovery is the only locally measurable sign of quality loss: `tm raw <id>`, or repeating a call after a one-time advice. Counters are halved after 200 observations so that the window stays recent.

## Data layout

```
~/.tokenmaster/                         (override: TOKENMASTER_HOME)
|-- config.json                         global configuration
|-- statusline/<session>.json           real context % and rate-limit % (cache)
|-- statusline/last.json
|-- statusline-previous.json            previous status line, when chained
|-- install-report-<timestamp>.md
|-- backups/<timestamp>/                settings.json copy + manifest.json
|-- logs/tokenmaster.log                (+ tokenmaster.log.1)
`-- projects/<id>/                      id = first 16 hex chars of SHA-256(project path)
    |-- meta.json                       project path and name
    |-- config.json                     project configuration
    |-- tm.db                           SQLite: events, state, memory, index, checkpoints, plans
    `-- raw/<n>.txt                     full command outputs (redacted, expiring)
```

The project root is the nearest ancestor directory containing `.git`, otherwise the working directory. Nothing is written inside the repository.

## Known limits of the design

- Hooks cannot switch the session model; the router recommends and the subagents `tm-scout` (haiku) and `tm-worker` (sonnet) do the routing.
- Each hook is a new Python process (see [benchmarks.md](benchmarks.md) for measured overhead).
- Hook commands need a POSIX shell.
- Search is FTS5/BM25; semantic or embedding search is not implemented.
