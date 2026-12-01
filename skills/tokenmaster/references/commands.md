# tm command reference

| Skill argument | Command | Effect |
|---|---|---|
| *(none)*, `status` | `tm status` | mode, profile, modules, context %, savings, index, memory |
| `<mode>` | `tm <mode> [--global]` | set mode for this project, or all projects |
| `off` | `tm off` | disable every optimization (hooks stay installed, do nothing) |
| `stats` | `tm stats [--days N] [--json]` | REAL usage (transcripts) + ESTIMATED savings |
| `report` | `tm report [--format md or json] [-o FILE]` | exportable report |
| `benchmark` | `tm benchmark [--json]` | offline, deterministic benchmark (no API calls) |
| `doctor` | `tm doctor` | self-diagnosis incl. hook round trip and latency |
| `config` | `tm config [show, get K, set K V, path] [--global]` | configuration |
| `modules` | `tm modules [enable or disable <id>] [--global]` | list / toggle the 14 modules |
| `memory` | `tm memory add, search, list, show, update, delete, verify, export, import, wipe` | project memory |
| `index` | `tm index build, status, search, symbol, outline, map, deps, refs, clear` | code index |
| `context` | `tm ctx status, index, search, get, list, drop` | large-document / output index |
| `reset` | `tm reset <stats, adaptive, cache, index, config, all> --yes` | delete local data |
| `update` | `tm update [--check or --verify]` | version, integrity check, update instructions |
| `help` | `tm help` | one-screen help |

Also available: `tm raw <id> [--grep RX] [--lines A-B]`, `tm checkpoint save/list/show`, `tm resume`, `tm plan ...`,
`tm route "<task>"`, `tm mcp`, `tm adaptive`, `tm guardian`, `tm dashboard --once`.

Memory kinds: architecture, goal, tech, convention, decision, dependency, fix, error, done, todo, install, test, config, note.
