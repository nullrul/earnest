---
name: verify-earnest
description: "Drive the earnest CLI (`earnest check`) against a fixture project folder and capture proof of its behavior, meaning exit code, SARIF on stdout, summary on stderr, and the `.earnest/assessment.json` record. Use to confirm a change to packages/earnest works in the real CLI, not just in pytest."
---

# Verify earnest

earnest is a CLI with no server. A verification run copies a fixture into a throwaway folder, runs `earnest` inside it, and keeps the output as evidence. Every run gets its own folder, so runs can go side by side.

The judge's only model is the stub: `EARNEST_JUDGE=stub:<verdicts.json>`. Never set `anthropic:...`.

Paths below use `$SK` for this skill directory (`.claude/skills/verify-earnest`) and `$PKG` for `<repo root>/packages/earnest`. Run from the repo root or worktree root.

## Launch

Launch means build one fixture folder; the CLI starts per command. `uv` installs the package on first use (`uv run --project`).

```bash
SK=.claude/skills/verify-earnest
REPO=$($SK/scripts/build-fixture.sh)
```

`build-fixture.sh [overlay ...]` makes `${TMPDIR:-/tmp}/verify-earnest/scratch.XXXXXX/seeded-change`, as `packages/earnest/tests/conftest.py` does: it copies the fixture, leaving out the overlays, the canned verdicts and bytecode, then copies each named overlay over it, in the order given. An overlay is a folder of `packages/earnest/tests/fixtures/seeded-change/`, such as `override`, `override-change` or `evidence`. An unknown name exits 2 before a folder is made. `override override-change` and `evidence` have been built and run as well as the bare build and `override`.

| Need | Build |
| --- | --- |
| Requirements and no judge | `build-fixture.sh` |
| Judge with the canned verdicts (`judge-verdicts.json`) | `build-fixture.sh override` |

Ready means the doctor below lists the six files.

## Doctor

Read-only. Run first, and whenever anything looks off:

```bash
( cd "$REPO" && find . -type f | sort )
uv run --quiet --project packages/earnest earnest --help
```

The listing is `./docs/requirements.md`, `./docs/scope.md`, `./pytest.ini`, `./src/checkout/auth.py`, `./tests/lockout.feature` and `./tests/test_auth.py`, for every build. An overlay changes file text, not the list, except `evidence`, which also changes `src/checkout/auth.py` and `tests/test_auth.py`. `--help` must exit 0. A longer list means the fixture folder gained a file, or conftest's `_BESIDE` gained an entry that `build-fixture.sh`'s exclude list (`EXCL`) lacks.

## Drive

Use the capture helper so the exit code comes straight from `$?`:

```bash
mkdir -p "${TMPDIR:-/tmp}/verify-earnest/evidence"
EV=$(mktemp -d "${TMPDIR:-/tmp}/verify-earnest/evidence/$(date +%Y%m%dT%H%M%S).XXXXXX")
$SK/scripts/run-earnest.sh "$REPO" "$EV" <label> <earnest args...>
```

It runs `uv run --quiet --project $PKG earnest <args>` inside `$REPO` and writes `<label>.cmd`, `.stdout` (SARIF 2.1.0), `.stderr` (summary), `.exit`, and, only when `.earnest/assessment.json` exists after the run, `.record.json` (a copy of it, which may come from an earlier run). It exits with earnest's own code.

Exit codes: `0` clean; `1` an error-level finding; `2` earnest could not run (bad flag value, no judge model, a folder it cannot read). Features, one file each:

- [check](features/check.md): `earnest check`, no judge.
- [judge](features/judge.md): `check --judge` with the stub model.

`check --evidence` runs tests and mutmut: heavy, and not mapped to a feature. Build `evidence`, set `EARNEST_JUDGE=stub:<packages/earnest/tests/fixtures/seeded-change/evidence-verdicts.json>`, and run `check --judge --evidence`. It exits `1`, and stderr starts `traced 100%, judged 66%, evidenced 33%`.

## Evidence

A proof is: the real CLI path (`earnest ...` inside a fixture folder, not a Python call or a test-only hook), the exact command (`.cmd`), the exit code captured directly with `$?` by the helper (never through `rtk`, which can mask exit codes; if you run earnest by hand, use `rtk proxy` and `echo $?`), the SARIF on stdout, the summary on stderr, and the record file `.earnest/assessment.json` as a side effect (of the mapped features, only `check --judge` writes it, keeping its answers in `judge.cache`; plain `check` writes none). Assert on ruleIds and levels in `runs[0].results`, not on prose. Where a feature says the run must leave no record, verify the absence in the repo.

Evidence goes to `${TMPDIR:-/tmp}/verify-earnest/evidence/<timestamp>.XXXXXX/` (one directory per drive, made by `mktemp -d`, so side-by-side drives never share one). Cleanup never touches it.

## Cleanup

Removes only a scratch directory the builder created. It resolves symlinks and `..` on both the repo's parent and the scratch root, requires the parent to be a `scratch.*` directory directly under `.../verify-earnest/` that holds the marker file `.verify-earnest-scratch`, else refuses:

```bash
$SK/scripts/build-fixture.sh --clean "$REPO"
```

Run it after every attempt, failed ones included. Never `rm` anything else, and never the evidence directory.

## Helpers

- `scripts/build-fixture.sh [overlay ...]` prints the repo path; `--clean <repo-path>` removes it.
- `scripts/run-earnest.sh <repo> <evidence-dir> <label> <earnest args...>` runs and records one command.
