# TokenMaster AI documentation

TokenMaster AI – Intelligent Adaptive Token Optimization System (`tokenmaster-ai`, version 1.0.0, author Antonio Pedoto, Apache-2.0) is a Claude Code plugin. It runs locally, uses only the Python standard library and SQLite, and makes no model calls of its own.

What it does, in one paragraph: it trims noisy command output after the command has run, advises once against identical repeated reads and searches, keeps a local code index, a per-project memory and session checkpoints, and reports real token usage next to estimated savings.

Read this before anything else:

- Token savings are estimates (about 4 characters per token). Real usage comes only from the `usage` fields of Claude Code transcripts. Savings are not a guaranteed reduction of your subscription quota. The 30–70% figure is an experimental target, not a guarantee.
- The numbers in [benchmarks.md](benchmarks.md) come from an offline, synthetic corpus and apply to tool output only.

## Guides

| Guide | Content |
|---|---|
| [installation.md](installation.md) | Prerequisites, installer options, scopes, status line, verification |
| [user-manual.md](user-manual.md) | Daily use: modes, recovering output, memory, plans, examples |
| [admin-manual.md](admin-manual.md) | Operating procedures: rollout, data, retention, health checks |
| [technical-manual.md](technical-manual.md) | Entry points, hook contract, database schema, tests |
| [architecture.md](architecture.md) | Hook flow, coordination rules, AUTO profile, adaptive rules |
| [modules.md](modules.md) | The 14 modules: purpose, events, CLI, configuration, limits |
| [configuration.md](configuration.md) | Configuration files, keys, modes, environment variables |
| [security.md](security.md) | Security model, redaction, dashboard, known limits |
| [troubleshooting.md](troubleshooting.md) | Symptoms and fixes |
| [module-development.md](module-development.md) | How to add a module |
| [benchmarks.md](benchmarks.md) | Methodology, measured numbers, how to read them |
| [publishing-github.md](publishing-github.md) | Publishing the repository as a marketplace |
| [updates.md](updates.md) | Updating, integrity check, rollback |
| [uninstallation.md](uninstallation.md) | Removing the plugin and its data |
| [third-party-licenses.md](third-party-licenses.md) | Projects studied and their licences |

## Quick reference

```
tm status                 mode, modules, index, memory, session savings
tm <mode> [--global]      auto, eco, lite, balanced, aggressive, maximum, development,
                          debug, documentation, security, research, architect, off
tm stats                  real usage and estimated savings
tm raw <id>               full text of a trimmed command output
tm doctor                 self-diagnosis
tm off                    disable every optimization for this project
```

Inside Claude Code the same commands are available through the skill: `/tokenmaster-ai:tokenmaster <arguments>`.

Kill switches: `tm off`, environment variable `TOKENMASTER_DISABLE=1`, environment variable `TOKENMASTER_MODE=<mode>`.
