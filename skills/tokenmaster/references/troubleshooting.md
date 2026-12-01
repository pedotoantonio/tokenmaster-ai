# Troubleshooting

- First step: `tm doctor`. It runs a real hook round trip in an isolated data directory and reports latency.
- Output looks truncated and something is missing: `tm raw <id>` (the id is in the footer), or `tm raw <id> --grep <regex>`.
- A Read/Grep/Glob/Bash call was refused by TokenMaster: repeat the identical call, it always goes through the second time.
- Turn everything off for one session: environment variable `TOKENMASTER_DISABLE=1`. For the project: `tm off`.
- Style rules did not change after switching mode: they are injected at session start and after compaction.
- Index is empty or stale: `tm index build` (add `--full` to rebuild from scratch).
- Log file: `~/.tokenmaster/logs/tokenmaster.log` (`tm config set logging.level debug --global`).
- Hooks need a POSIX shell on Windows (Git for Windows). Without it the hooks do not run; the CLI still works through `bin\tm.cmd`.
- Data location: `~/.tokenmaster/` (override with `TOKENMASTER_HOME`). Delete the data of a project with `tm reset all --yes` and `tm memory wipe --yes`.
