# Third-party notices

TokenMaster AI 1.0.0 **bundles no third-party code and has no runtime dependencies** beyond the Python standard
library and the SQLite library shipped with Python (public domain).

The projects below were studied during design. Only ideas were reused; every implementation in this repository is
original. Where the licence of a project does not allow reuse of its code in an Apache-2.0 work, this is noted.

| Project | Licence | What was learned | Code reused |
|---|---|---|---|
| Caveman (JuliusBrussee/caveman) | Apache-2.0 from v3 (earlier parts MIT / BUSL-1.1); name and logo are trademarks | levels of terse answer style, the list of things that must never be shortened | none |
| RTK (rtk-ai/rtk) | CLI Apache-2.0; engine and proxy BUSL-1.1 | per-command-family output filters, fallback to raw output, savings tracking | none |
| Context Mode (mksglu/context-mode) | Elastic License 2.0 (source-available) | FTS index for large outputs, resume after compaction | none (ideas only) |
| ccusage (ryoppippi/ccusage) | MIT | reading usage from Claude Code transcripts, de-duplication by message and request id | none |
| claude-mem (thedotmack/claude-mem) | Apache-2.0 | compact memory digest at session start, details on demand | none |
| codebase-memory-mcp (DeusData) | MIT | persistent code graph in SQLite | none |
| aider repo-map (Aider-AI/aider) | Apache-2.0 | ranked repository map inside a token budget | none |
| Serena (oraios/serena) | GPL-3.0-or-later (application) | symbol-level retrieval | none (ideas only) |
| claude-context (zilliztech) | MIT | code search as a retrieval step | none |
| claude-code-router (musistudio) | MIT | rule-based model tier selection | none |

Licence and version information was collected on 2026-11-30 from each repository; verify it again before relying on it.

Optional, not bundled: if you install `tree_sitter_language_pack` or `tree_sitter_languages` yourself, the
experimental adapter in `adapters/treesitter_adapter.py` will use it. Those packages and their grammars carry their own
licences.

The names of the projects above belong to their owners; TokenMaster AI is not affiliated with or endorsed by them.
"Claude" and "Claude Code" are trademarks of Anthropic.
