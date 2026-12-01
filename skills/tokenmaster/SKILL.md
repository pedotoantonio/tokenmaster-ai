---
name: tokenmaster
description: Control TokenMaster AI, the local token-optimization engine - switch mode (auto, eco, lite, balanced, aggressive, maximum, development, debug, documentation, security, research, architect, off) or run status, stats, report, benchmark, doctor, config, modules, memory, index, context, reset, update, help. Use when the user invokes /tokenmaster-ai:tokenmaster or asks about token savings, optimization modes or TokenMaster.
argument-hint: "[mode | status | stats | report | benchmark | doctor | config | modules | memory | index | context | reset | update | off | help]"
allowed-tools: Bash(tm status:*) Bash(tm stats:*) Bash(tm report:*) Bash(tm doctor:*) Bash(tm help:*) Bash(tm modules:*) Bash(tm index:*) Bash(tm ctx:*) Bash(tm benchmark:*) Bash(tm update:*) Bash(tm auto:*) Bash(tm eco:*) Bash(tm lite:*) Bash(tm balanced:*) Bash(tm aggressive:*) Bash(tm maximum:*) Bash(tm development:*) Bash(tm debug:*) Bash(tm documentation:*) Bash(tm security:*) Bash(tm research:*) Bash(tm architect:*) Bash(tm off:*)
---
Run `tm $ARGUMENTS` with the Bash tool (no arguments: `tm status`) and relay the result in at most three lines, keeping numbers exact. If `tm` is not on PATH, use `python "${CLAUDE_PLUGIN_ROOT}/scripts/tm.py" $ARGUMENTS`.

- `reset`, `config set` and `memory` changes are not pre-approved: the user confirms them. `reset` and `memory wipe` delete data.
- Savings are estimates; real usage comes from transcripts. Never present them as guaranteed quota savings.
- `update` only prints instructions; do not update anything unless the user asks.
- Read a reference only when the request needs it: [commands](references/commands.md), [modes](references/modes.md), [modules](references/modules.md), [troubleshooting](references/troubleshooting.md), [workflows](examples/workflows.md).
