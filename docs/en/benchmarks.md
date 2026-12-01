# Benchmarks

## What these numbers are

All figures on this page come from the offline benchmark (`benchmarks/run.py`). It makes no API calls and uses a synthetic corpus. Token figures are estimates (about 4 characters per token). They apply to tool output only, not to a whole session, and they are not a guaranteed reduction of subscription quota. The 30–70% whole-session figure is an experimental target, not a guarantee.

## Methodology

| Section | What is measured |
|---|---|
| A | Terminal filters on the synthetic corpus (16 cases), per mode: estimated tokens before and after, filter time, quality gate |
| B | Hook overhead: wall-clock time of a real hook process, end to end, median of 12 runs |
| C | A scripted workload (reads, repeated reads, searches, edits, commands) replayed through the real hooks: tokens entering the context with and without TokenMaster. It is a model of a session, not a recording |
| D | Fixed cost: estimated tokens of the style block injected once per context, per mode |
| E | Code index: build time, and outline size against a full read of a large file |
| F | Other tools: not measured; published figures quoted as author-reported |

The corpus (`benchmarks/corpus.py`) is deterministic. Each case models the shape of a real tool's output (progress noise, repeated lines, a few lines that matter) and contains no private data.

### Quality gate

Every case lists `must_keep` substrings: the information a developer needs (error messages, failing test names, summaries). A mode passes only if every `must_keep` string of every case survives filtering. A mode that fails is reported `FAILED` and the benchmark exits with 1, whatever it saved. The same replacement rule as the hook is applied: an output is replaced only when at least 60 estimated tokens and 10% are saved.

## Running it

```
tm benchmark                 # print the report
tm benchmark --save          # also write benchmarks/results/latest.txt and latest.json
tm benchmark --json          # machine-readable
tm benchmark --runs=20       # repetitions for section B (minimum 3)
```

Outside Claude Code: `python3 benchmarks/run.py --save`.

## Results

Saved run: 2026-11-30, Python 3.13.5, Windows (the development machine). Exact content of `benchmarks/results/latest.txt`:

```
TokenMaster AI offline benchmark  (estimates, ~4 chars/token; no API calls)

A. Terminal filters on the synthetic corpus (16 cases)
   mode           before     after    saved filter ms  quality gate
   lite            90902     57730    36.5%      83.7  PASS
   auto            90902     14302    84.3%     151.2  PASS
   balanced        90902     14302    84.3%     147.2  PASS
   eco             90902     14302    84.3%     143.6  PASS
   aggressive      90902     10428    88.5%     148.3  PASS
   maximum         90902      7980    91.2%     152.9  PASS
   debug           90902     71444    21.4%      47.3  PASS
   security        90902     81776    10.0%      30.1  PASS

   per case, mode auto:
   pip install                                pip             5522 ->    499   91.0%
   npm install                                npm             3583 ->    129   96.4%
   pytest (all pass, verbose)                 pytest         10950 ->    170   98.4%
   pytest (failures)                          pytest           744 ->    450   39.5%
   cargo build (error)                        cargo           2272 ->    160   93.0%
   docker build (error)                       docker          9142 ->    250   97.3%
   git clone                                  git-transfer    4842 ->     91   98.1%
   mvn package (error)                        maven           7653 ->    189   97.5%
   go test -v (one failure)                   go              5535 ->    366   93.4%
   application log (kubectl logs)             log            25825 ->    184   99.3%
   tsc (70 errors)                            compiler        1991 ->   1991    0.0%
   jest (one failure)                         jest            1909 ->    151   92.1%
   gradle build (test failure)                gradle          1423 ->    161   88.7%
   psql query (500 rows)                      sql             8784 ->   8784    0.0%
   git diff (content, must stay verbatim)     generic          714 ->    714    0.0%
   short output (must not be touched)         git-status        13 ->     13    0.0%

B. Hook overhead (real process, median of 12 runs)
   PreToolUse (Read)                          188.8 ms (max 237.2)
   PostToolUse (small Bash output)            202.0 ms (max 210.8)
   PostToolUse (large Bash output)            278.0 ms (max 335.5)
   UserPromptSubmit                           215.0 ms (max 253.8)
   python interpreter start (reference)        70.6 ms (max 70.6)

C. Scripted workload replayed through the hooks (a model, not a recorded session)
   auto  tool output without TokenMaster: 91747 tok | entering context with TokenMaster: 33554 tok | saved 63.4%  (18 calls, 2 advised once, 6 outputs trimmed)
   eco   tool output without TokenMaster: 92675 tok | entering context with TokenMaster: 20468 tok | saved 77.9%  (20 calls, 3 advised once, 6 outputs trimmed)

D. Fixed cost: style block injected once per context (tokens)
   off 0, lite 88, balanced 117, eco 108, aggressive 108, maximum 109, development 117, debug 88, documentation 0, security 88, research 88, architect 88, auto 88

E. Code index: 12 files, 700 symbols | first build 214 ms | incremental 29 ms
   large file: full read ~14494 tok | outline ~403 tok | one 60-line range ~447 tok

F. Other tools - NOT measured here (not installed; live A/B runs consume quota and need consent):
   Caveman       terse voice ~3% shorter than a plain 'answer concisely' baseline; ruleset ~1,160 input tokens  [project README/benchmarks (author-reported)]
   RTK           60-90% of Bash output bytes on supported commands (bytes/4 estimate)  [project docs (author-reported)]
   Context Mode  median 99.4% of output bytes on rows >= 10 KB; +2.2% total cost on six short tasks (issue #1426)  [project benchmark and issue tracker (author-reported)]

Reading the numbers: A and C apply to tool output only. A session also contains prompts, reasoning, file edits and
cached context that TokenMaster does not touch, so whole-session savings are lower. Measure yours with `tm stats`.
```

## How to read it

- Section A is a best case for noisy commands: the corpus is made of long, repetitive outputs. The 0.0% rows are intended: 70 distinct compiler errors, query rows, a diff and a short output must stay as they are.
- `debug` and `security` save little by design.
- Section B is the price of every hook call on that machine: 189–278 ms median; a bare interpreter start took 70.6 ms in the same run. Your machine will differ; `tm doctor` prints your own figure.
- Token columns are deterministic. Timing figures (filter ms, section B, build times in E) change from run to run, also on the same machine.
- Section C counts tool output only. Prompts, reasoning, file edits and cached context are untouched, so whole-session savings are lower.
- Section D is what TokenMaster adds to each context before it saves anything.
- Section F is not a comparison. Those tools were not installed and no live A/B run against them was made; the figures are vendor-reported and were not reproduced.

## What is not measured

- Real Claude sessions and real quota consumption.
- Answer quality. The quality gate checks that required lines survive, not that the model reaches the same conclusion.
- Any third-party tool.
- The optional Tree-sitter adapter.

Measure your own sessions with `tm stats` (real usage from transcripts next to estimated savings).

## Opt-in live harness

`benchmarks/live.py` runs real Claude Code sessions and therefore consumes subscription quota or API credit. It never runs by itself and refuses to start without an explicit flag:

```
python3 benchmarks/live.py --i-accept-quota-usage [--repeat 3] [--model sonnet] [--repo PATH]
```

It runs five fixed tasks in two arms on a fresh copy of the repository per run: `off` (`TOKENMASTER_DISABLE=1`) and `on` (AUTO mode). Token figures are read from the `usage` object of `claude -p ... --output-format json` (real data), and medians per task are reported and saved as `benchmarks/results/live-<timestamp>.json`. With fewer than 3 repetitions the result is an anecdote, not a measurement.

Status: this harness was not executed for the 1.0.0 release. Treat it as untested until you have run it once.
