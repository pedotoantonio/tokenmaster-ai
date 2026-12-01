# Modes

| Mode | Answer style | Terminal filter | Reader | Dedupe | Output cap (lines) |
|---|---|---|---|---|---|
| off | - | - | - | - | - |
| auto (default) | lite | family filters | guide (files >= 2000 lines) | on | 250 |
| lite | lite | cleaning only | off | off | 400 |
| balanced / development | standard | family filters | guide (>= 1500) | on | 200 |
| eco | terse | family filters | guide (>= 1000) | on | 150 |
| aggressive | terse | tight | guide (>= 800) | on | 100 |
| maximum | ultra | tight | guide (>= 500) | on | 60 |
| debug | lite | cleaning only | re-read advice only | off | 600 |
| documentation | none (full prose) | family filters | guide | on | 200 |
| security | lite | cleaning only | off | off | 800 |
| research / architect | lite | family filters | re-read advice only | on | 250 |

AUTO classifies each prompt locally (keywords, EN/IT) and applies the matching profile: debug, security, documentation,
research, architect, otherwise the conservative AUTO profile. When the real context usage reported by the status line
reaches 70%, AUTO tightens the output cap by 40% (never in debug/security). The adaptive engine only acts in AUTO.

Always true, in every mode: failed commands are passed through verbatim; `cat/grep/git diff`-style output is only cleaned;
a refused Read/Grep/Glob/Bash call succeeds when repeated; full output is recoverable with `tm raw <id>`.
