# Third-party licences

## Summary

- TokenMaster AI is licensed under Apache-2.0 (see `LICENSE` in the repository root). Author: Antonio Pedoto.
- It has zero runtime dependencies: it uses only the Python standard library (Python 3.9 or newer) and the SQLite FTS5 extension bundled with Python.
- No third-party code is bundled, vendored, wrapped or copied.
- No MCP server and no binary are shipped.

## Projects studied

The following projects were studied for ideas while designing TokenMaster. Ideas only: no source code was copied from any of them, and TokenMaster re-implements what it uses. Licences are listed as they were known when version 1.0.0 was prepared; check each project for its current terms. The notice file shipped with the code is `THIRD_PARTY_LICENSES.md` in the repository root; if the two differ, that file prevails.

| Project | Licence | Related TokenMaster area |
|---|---|---|
| Caveman | Apache-2.0 (from v3) | answer style (`response-compression`) |
| RTK | Apache-2.0 for the CLI; engine/proxy under BUSL-1.1 | command output filtering (`terminal-optimizer`) |
| Context Mode | Elastic License 2.0 (ideas only) | large-output indexing (`context-manager`, `intelligent-file-reader`) |
| ccusage | MIT | usage from transcripts (`token-analytics`) |
| claude-mem | Apache-2.0 | project memory (`project-memory`) |
| codebase-memory-mcp | MIT | code index (`codebase-intelligence`) |
| aider repo-map | Apache-2.0 | repository map (`tm index map`) |
| Serena | GPL-3.0 (application) | symbol-level navigation (`codebase-intelligence`) |
| claude-context | MIT | code search (`codebase-intelligence`) |
| claude-code-router | MIT | model recommendation (`model-router`) |

Notes on the restrictive licences:

- Context Mode is under the Elastic License 2.0 and parts of RTK are under BUSL-1.1. Neither licence was relied upon: only publicly described ideas were considered, and nothing was derived from their source code.
- Serena is distributed under GPL-3.0. No GPL code is included in or linked by TokenMaster.

## Design differences

TokenMaster is not a fork or a wrapper of these tools, and it differs deliberately in three points:

- Command output is filtered after execution through the PostToolUse hook and `updatedToolOutput`. Commands are never rewritten and permissions are untouched.
- No MCP server is shipped, because tool schemas would add a fixed cost to every context.
- The answer-style block is injected once per context, with no per-turn reminder.

## Detection of other tools

`adapters/external.py` only detects Caveman, RTK and Context Mode (by looking for a skill folder, an installed plugin name, a binary on `PATH` or a hook reference in `settings.json`) so that the installer and `tm doctor` can warn about two optimizers acting on the same content. It does not run, modify or configure them.

## Optional packages

The experimental Tree-sitter adapter (`adapters/treesitter_adapter.py`) is used only if you have installed one of the grammar bundles `tree_sitter_language_pack` or `tree_sitter_languages` yourself. They are not required, not bundled and not installed by TokenMaster, and they carry their own licences. The adapter was not verified in the 1.0.0 release environment.

## Third-party figures

The offline benchmark quotes published figures for three tools. They are reported by the authors of those tools and were not reproduced: the tools were not installed and no live A/B benchmark against them was run.

| Tool | Figure quoted | Source as cited |
|---|---|---|
| Caveman | terse voice about 3% shorter than a plain "answer concisely" baseline; ruleset about 1,160 input tokens | project README/benchmarks (author-reported) |
| RTK | 60–90% of Bash output bytes on supported commands (bytes/4 estimate) | project docs (author-reported) |
| Context Mode | median 99.4% of output bytes on rows of at least 10 KB; +2.2% total cost on six short tasks (issue #1426) | project benchmark and issue tracker (author-reported) |

## Trademarks

Claude and Claude Code are products of Anthropic. Project names above belong to their respective owners. Their mention here does not imply endorsement or affiliation.
