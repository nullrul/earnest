---
name: verify-earnest
description: "Drive the earnest CLI (`earnest lint` and `earnest check`) against a fixture project folder and capture proof of its behavior, meaning exit code, SARIF on stdout, summary on stderr, and the `.earnest/assessment.json` record. Use to confirm a change to packages/earnest works in the real CLI, not just in pytest."
---

# Verify earnest

earnest is a CLI with no server. A verification run copies a fixture into a throwaway folder, runs `earnest` inside it, and keeps the output as evidence. Every run gets its own folder, so runs can go side by side.

Keep verification offline. Unset `EARNEST_JUDGE` before launch. For each manual `check`, explicitly select
`stub:<path>` with the fixture's JSON file, except when testing a missing selector. Never use an inherited
selector or live Claude Code. The [process example](features/judge.md#offline-process-example) uses a fake executable inside pytest.

Paths below use `$SK` for this skill directory (`.claude/skills/verify-earnest`) and `$PKG` for `<repo root>/packages/earnest`. Run from the repo root or worktree root.

## Launch

Launch means build one fixture folder; the CLI starts per command. `uv` installs the package on first use (`uv run --project`).

```bash
unset EARNEST_JUDGE
SK=.claude/skills/verify-earnest
REPO=$($SK/scripts/build-fixture.sh)
```

`build-fixture.sh [overlay ...]` makes `${TMPDIR:-/tmp}/verify-earnest/scratch.XXXXXX/seeded-change`, as `packages/earnest/tests/conftest.py` does: it copies the fixture, leaving out the overlays, the canned verdicts and bytecode, then copies each named overlay over it, in the order given. An overlay is a folder of `packages/earnest/tests/fixtures/seeded-change/`, such as `override` or `evidence`. An unknown name exits 2 before a folder is made. `evidence` has been built and run as well as the bare build and `override`.

| Need | Build |
| --- | --- |
| `earnest lint`, the main specs and no model | `build-fixture.sh` |
| `earnest check` with the canned verdicts (`judge-verdicts.json`) | `build-fixture.sh override` |

Ready means the doctor below lists the five files.

## Doctor

Read-only. Run first, and whenever anything looks off:

```bash
( cd "$REPO" && find . -type f | sort )
uv run --quiet --project packages/earnest earnest --help
```

The listing is `./openspec/specs/lockout/spec.md`, `./pytest.ini`, `./src/checkout/auth.py`, `./tests/lockout.feature` and `./tests/test_auth.py`, for every build. An overlay changes file text, not the list; `evidence` also changes `src/checkout/auth.py` and `tests/test_auth.py`. `--help` must exit 0. A longer list means the fixture folder gained a file, or conftest's `_BESIDE` gained an entry that `build-fixture.sh`'s exclude list (`EXCL`) lacks.

## Drive

Use the capture helper so the exit code comes straight from `$?`:

```bash
mkdir -p "${TMPDIR:-/tmp}/verify-earnest/evidence"
EV=$(mktemp -d "${TMPDIR:-/tmp}/verify-earnest/evidence/$(date +%Y%m%dT%H%M%S).XXXXXX")
$SK/scripts/run-earnest.sh "$REPO" "$EV" <label> <earnest args...>
```

It runs `uv run --quiet --project $PKG earnest <args>` inside `$REPO` and writes `<label>.cmd`, `.stdout` (SARIF 2.1.0), `.stderr` (summary), `.exit`, and, only when `.earnest/assessment.json` exists after the run, `.record.json` (a copy of it, which may come from an earlier run). It exits with earnest's own code.

Expect exit `0` with no errors, `1` for an error-level finding and `2` when Earnest cannot run, for example when `check` has no judge selector.

- [lint](features/check.md): `earnest lint`, no model.
- [judge](features/judge.md): `earnest check` with the stub model.

A configured check measures the fixture's tests again even when it reuses verdicts. Mandatory evidence
must pass before judgement, reuse or mutation testing. For the separate mutation example, build `evidence`
and run the following from the repository root with that fixture as `$REPO`.

```bash
EARNEST_JUDGE="stub:$PWD/packages/earnest/tests/fixtures/seeded-change/evidence-verdicts.json" \
  "$SK/scripts/run-earnest.sh" "$REPO" "$EV" evidence check
```

Expect exit `1` and stderr starting with `traced 100%, judged 66%, evidenced 33%`.

## Evidence

For CLI evidence, run `earnest` inside the fixture. Keep the helper's exact command (`.cmd`), exit code from
`$?`, SARIF and stderr. If driving the CLI by hand, use `rtk proxy` and `echo $?` to preserve the exit code.
Check `ruleId` and `level` in `runs[0].results`. Only `check` writes `.earnest/assessment.json` (version 4),
with judged requirements in `judge.requirements` and mutation evidence in `evidence`. Verify absence in
the fixture when a recipe expects no record. Keep the fake process test result separate from the CLI captures.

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
