# Contributing

Thanks for helping. A few rules keep TokenMaster trustworthy.

## Ground rules
- **Quality before savings.** A change that saves tokens but can hide an error, a failing test or a diff is a bug.
- **No runtime dependencies.** Python 3.9+ standard library only. Optional integrations go in `adapters/` and must
  degrade to the built-in behaviour when their package is missing.
- **Local and deterministic.** No network access, no model calls, no telemetry in `core/`, `modules/` or `scripts/`
  (enforced by `tests/test_install.py`).
- **Fail open.** A hook must never break a tool call: on any error it exits 0 with no output.
- **Measure.** Every new filter needs a corpus case with `must_keep` lines in `benchmarks/corpus.py`.

## Workflow
1. Fork, create a branch, make the change.
2. `python3 -m unittest discover -s tests` must pass.
3. `python3 scripts/tm.py benchmark` must report PASS for every mode.
4. Update `CHANGELOG.md` and the docs in both `docs/en` and `docs/it`.
5. Open a pull request describing what was measured.

## Adding a module
See `docs/en/module-development.md`. In short: `modules/<id>/module.json` + `module.py`, an `enabled` flag in
`config/defaults.json`, handlers named as in `core/engine.py:HANDLERS`, tests using `tests/helpers.py`.

## Licensing of contributions
Contributions are accepted under Apache-2.0 (see `LICENSE`). Do not paste code from projects whose licence is not
compatible (for example Elastic License 2.0, BUSL-1.1, GPL); re-implement ideas and credit them in
`THIRD_PARTY_LICENSES.md`.
