# Modules

| # | id | What it does | Hook events |
|---|---|---|---|
| 01 | response-compression | short style block once per context | SessionStart, UserPromptSubmit |
| 02 | terminal-optimizer | filters command output after execution; `tm raw` | PostToolUse (Bash) |
| 03 | context-manager | FTS index of large docs/outputs; `tm ctx` | PreCompact |
| 04 | codebase-intelligence | incremental symbol/import/text index; `tm index` | SessionStart, PostToolUse (Edit/Write) |
| 05 | intelligent-file-reader | unchanged re-read advice, outline-first for huge files | Pre/PostToolUse (Read) |
| 06 | project-memory | typed, versioned, searchable memory; `tm memory` | SessionStart |
| 07 | model-router | tier recommendation, `tm-scout` / `tm-worker` subagents | UserPromptSubmit |
| 08 | mcp-optimizer | read-only MCP audit; `tm mcp` | none |
| 09 | session-recovery | checkpoints and resume block; `tm checkpoint`, `tm resume` | SessionStart, UserPromptSubmit, PostToolUse, PostToolUseFailure, PreCompact, Stop, SessionEnd |
| 10 | duplicate-prevention | identical read-only calls on unchanged state | Pre/PostToolUse (Grep/Glob/Bash) |
| 11 | task-planner | compact persistent plan; `tm plan` | none |
| 12 | token-analytics | real vs estimated figures; `tm stats`, `tm report` | none |
| 13 | adaptive-engine | bypasses or softens strategies that do not pay off | none (called by other modules) |
| 14 | security-guardian | vetoes, secret redaction, sensitive paths (always on) | none (called by the core) |

Toggle: `tm modules disable <id>` / `enable <id>` (`--global` for all projects). The guardian cannot be disabled.
