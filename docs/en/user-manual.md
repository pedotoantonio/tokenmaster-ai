# User manual

## What changes when the plugin is enabled

- Long output of Bash commands is trimmed after the command has run. A footer tells you how to get the full text.
- The first identical repeat of an unchanged Read, Grep, Glob or read-only Bash call is refused with an explanation. Repeating the identical call again always succeeds ("advise once, never block twice").
- A short answer-style block is added once per context (session start and after compaction or clear). There is no per-turn reminder.
- At session start Claude gets one line about the code index and one about project memory, when they have content.
- Checkpoints are taken automatically so that work survives compaction.

What does not change: commands are never rewritten, permissions are untouched, failed commands are passed through verbatim, and the output of content commands (`cat`, `grep`, `git diff`, SQL clients, piped commands) is only cleaned of control codes and, when extremely long, capped with a visible marker.

Savings shown anywhere are estimates (about 4 characters per token). They are not a guaranteed reduction of your subscription quota.

## Running commands

Inside Claude Code:

```
/tokenmaster-ai:tokenmaster status
/tokenmaster-ai:tokenmaster eco
/tokenmaster-ai:tokenmaster stats
```

The skill runs `tm <arguments>` and relays the result. Without arguments it runs `tm status`. Read-only commands and mode changes are pre-approved for the skill; `reset`, `config set` and `memory` changes are not, so Claude Code asks you to confirm them. You can also ask Claude to run `tm ...` directly, or use `python3 <repository>/scripts/tm.py ...` in your own terminal from the project directory.

## Choosing a mode

```
tm auto            # default: profile chosen per prompt
tm eco             # terse answers, family filters, cap 150 lines
tm debug           # light filtering, no duplicate advice, cap 600 lines
tm off             # everything disabled for this project
tm eco --global    # for every project without its own setting
```

A mode is stored per project unless `--global` is given. Style rules take effect from the next session or compaction; output filters take effect immediately. The full table is in [configuration.md](configuration.md).

Use `debug` or `security` when you want maximum detail: duplicate advice is off and output caps are high. Use `documentation` when you want full prose answers.

## Reading a trimmed output

```
[tokenmaster: 1840->96 lines, ~21000->1100 tokens (est.) | full output: tm raw 12]
```

```
tm raw 12                       # the complete output (secrets redacted)
tm raw 12 --grep "test_login"   # matching lines with line numbers
tm raw 12 --lines 200-260       # a line range
tm raw list                     # the last 20 stored outputs
```

Inside the text, omissions are always marked, for example `... [118 already-satisfied requirements omitted]` or `... [40 lines omitted]`. Raw outputs expire after 7 days by default.

## When a call is refused

The refusal text starts with `TokenMaster:` and explains why (unchanged file already read in full, identical search with nothing changed, or a very large file for which an outline is offered). You can:

- use the earlier result, or read a range with `offset`/`limit`;
- repeat the identical call: it runs.

## Use cases

Find code without reading files:

```
tm index search "retry backoff"      # ranked files with matching symbols/lines
tm index symbol parse_config         # definition with line range
tm index outline src/server.py       # symbols and ranges, then Read with offset/limit
tm index map src/                    # compact map of a directory
```

Keep durable knowledge:

```
tm memory add convention "API errors" "Handlers return problem+json; never raise through the router" --refs src/api/errors.py
tm memory search "error handling"
tm memory verify                     # entries whose referenced files changed
```

Long task across compactions:

```
tm plan new "Migrate auth to OIDC"
tm plan add "Add OIDC client" --files src/auth/oidc.py
tm plan add "Switch login route" --after 1
tm plan done 1
tm checkpoint save "client done, route next"
tm resume                            # compact state block
```

Large document or log:

```
tm ctx index docs/spec.md
tm ctx search "rate limit headers"
tm ctx get docs/spec.md 120-160
```

Which model for a task:

```
tm route "rename the config loader and update its tests"
```

The router only recommends. Hooks cannot switch the session model; delegation to the subagents `tm-scout` (Haiku, read-only search) and `tm-worker` (Sonnet, well-specified edits) does the actual routing.

## Checking the effect

```
tm status      # mode, profile, context %, savings of this session and of 30 days
tm stats       # REAL usage from transcripts and ESTIMATED savings, kept separate
tm report -o report.md
```

`tm stats` also shows the tokens TokenMaster itself added (style block, resume block, digests) and the net figure. The share of subscription limits consumed is not available locally.

## Turning it off

| Scope | How |
|---|---|
| This project | `tm off` (re-enable with `tm auto`) |
| One session or shell | environment variable `TOKENMASTER_DISABLE=1` |
| Force a mode from the environment | `TOKENMASTER_MODE=<mode>` |
| One module | `tm modules disable <id>` |
