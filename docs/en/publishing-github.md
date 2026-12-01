# Publishing on GitHub

This guide describes how to publish the repository so that others can add it as a Claude Code marketplace. It does not state that the project has been published.

## How the marketplace works

The repository is both the marketplace and the plugin:

- `.claude-plugin/marketplace.json` declares the marketplace `tokenmaster` with one plugin, `tokenmaster-ai`, whose `source` is `./` (the repository root).
- `.claude-plugin/plugin.json` declares the plugin name, version and licence.

Users therefore install `tokenmaster-ai@tokenmaster`.

## Before publishing

1. Version. It must be the same in `core/__init__.py` (`__version__`), `.claude-plugin/plugin.json` and `.claude-plugin/marketplace.json`. A test checks the first two.
2. Tests:

   ```
   python3 -m unittest discover -s tests
   ```

3. Diagnostics and benchmark quality gate:

   ```
   python3 scripts/tm.py doctor
   python3 scripts/tm.py benchmark
   ```

4. Check that nothing private is in the tree. `.gitignore` already excludes `__pycache__/`, `*.pyc`, `dist/`, `.pytest_cache/`, `*.tmp` and `.tokenmaster.json`. User data lives in `~/.tokenmaster/`, outside the repository.

## Build the package

```
python3 scripts/package.py build
```

This command:

- writes `marketplace/checksums.json` with the SHA-256 of every shipped file (text files are hashed with LF line endings, so a checkout with CRLF conversion still verifies);
- creates `dist/tokenmaster-ai-1.0.0.zip` with all files under a `tokenmaster-ai/` folder and fixed timestamps (a reproducible archive);
- writes `dist/tokenmaster-ai-1.0.0.zip.sha256`;
- prints the number of files and the archive digest.

Not shipped: `.git`, `__pycache__`, `dist`, editor folders, `*.pyc`, `*.tmp`, `*.log` and `benchmarks/results/`.

Related commands:

```
python3 scripts/package.py checksums   # only rewrite marketplace/checksums.json
python3 scripts/package.py verify      # compare the tree with marketplace/checksums.json
```

Commit `marketplace/checksums.json` before tagging, so that users can run `tm update --verify`. Any later change to a shipped file, including documentation, requires regenerating it.

## Create the repository and push

1. Create an empty repository on GitHub (for example `<owner>/tokenmaster-ai`).
2. From the project root:

   ```
   git init                                   # if the folder is not a repository yet
   git add .
   git commit -m "TokenMaster AI 1.0.0"
   git branch -M main
   git remote add origin https://github.com/<owner>/<repo>.git
   git push -u origin main
   ```

## Tag the release

```
git tag v1.0.0
git push origin v1.0.0
```

`tm update --check` lists the tags of `origin` and reports the highest version, so tags should follow the `vMAJOR.MINOR.PATCH` form.

Optionally create a GitHub release for the tag and attach `dist/tokenmaster-ai-1.0.0.zip` and `dist/tokenmaster-ai-1.0.0.zip.sha256`. Users who download the archive can check it:

```
sha256sum -c tokenmaster-ai-1.0.0.zip.sha256
```

## How users install it

```
claude plugin marketplace add <owner>/<repo>
claude plugin install tokenmaster-ai@tokenmaster
```

Then, in a new session: `/tokenmaster-ai:tokenmaster doctor`.

Users who prefer the installer (status line, dry run, report) clone the repository and run `./install.sh` or `.\install.ps1`; see [installation.md](installation.md). The installer registers the local clone as the marketplace.

## Publishing an update

1. Change the version in the three files listed above.
2. Run the tests and the benchmark.
3. `python3 scripts/package.py build`, commit, tag `v<version>`, push the branch and the tag.
4. Users update with:

   ```
   claude plugin marketplace update tokenmaster
   claude plugin update tokenmaster-ai@tokenmaster
   ```

Database schema changes must be added as a new forward-only migration in `core/db.py`; existing databases are migrated when first opened.

## What to state honestly in the repository description

- Savings are estimates; real usage comes from transcripts; no guaranteed quota reduction.
- Benchmark numbers are offline, synthetic and for tool output only.
- No live A/B benchmark against other tools was run; third-party figures are vendor-reported.
- Hooks need a POSIX shell (Git for Windows on Windows) and each hook call starts a Python process.
- Licence: Apache-2.0 (`LICENSE`). Third-party notes: [third-party-licenses.md](third-party-licenses.md).
