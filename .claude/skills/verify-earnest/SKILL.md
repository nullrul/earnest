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

Start with `rsync` and the prepared Earnest development environment. The seeded bindings need
`pytest-bdd` in the same Python environment that runs Earnest. The development group provides it.
Lint reads feature files without running pytest. Keep package access offline for these checks.

```bash
unset EARNEST_JUDGE
export UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never
SK=.claude/skills/verify-earnest
PKG="$PWD/packages/earnest"
REPO=$("$SK/scripts/build-fixture.sh")
```

`build-fixture.sh [overlay ...]` makes `${TMPDIR:-/tmp}/verify-earnest/scratch.XXXXXX/seeded-change`, as `packages/earnest/tests/conftest.py` does: it copies the fixture, leaving out the overlays, the canned verdicts and bytecode, then copies each named overlay over it, in the order given. An overlay is a folder of `packages/earnest/tests/fixtures/seeded-change/`, such as `override` or `evidence`. An unknown name exits 2 before a folder is made.

| Need | Build |
| --- | --- |
| `earnest lint`, the main specs and no model | `build-fixture.sh` |
| `earnest check` with the canned verdicts (`judge-verdicts.json`) | `build-fixture.sh override` |
| Mutation findings with `evidence-verdicts.json` | `build-fixture.sh evidence` |

Before running a check, confirm all six files in the new folder.

## Doctor

Run these commands before the first check in a fresh fixture.

```bash
( cd "$REPO" && find . -type f | sort )
uv run --quiet --project "$PKG" earnest --help
uv run --quiet --project "$PKG" python -c 'from importlib.metadata import version; print(version("pytest-bdd"))'
```

Expect `--help` to exit 0 and the locked development environment to report `8.1.0`.
The bare fixture and each overlay start with the same six paths.

```text
./openspec/specs/lockout/spec.md
./pytest.ini
./src/checkout/auth.py
./tests/lockout.feature
./tests/test_auth.py
./tests/test_lockout_bdd.py
```

The feature declares three scenarios. `tests/test_lockout_bdd.py` binds them and defines their steps.
The `evidence` overlay changes `src/checkout/auth.py` and `tests/test_auth.py`. If extra files appear,
compare the fixture and conftest's `_BESIDE` with the builder's `EXCL` list.

## Drive

Create a fresh evidence directory. This example captures lint on the bare build. Run commands with expected failures individually so the helper can record each exit.

```bash
mkdir -p "${TMPDIR:-/tmp}/verify-earnest/evidence"
EV=$(mktemp -d "${TMPDIR:-/tmp}/verify-earnest/evidence/$(date +%Y%m%dT%H%M%S).XXXXXX")
"$SK/scripts/run-earnest.sh" "$REPO" "$EV" baseline lint
```

It runs `uv run --quiet --project $PKG earnest <args>` inside `$REPO` and writes `<label>.cmd`, `.stdout` (SARIF 2.1.0), `.stderr` (summary), `.exit`, and, only when `.earnest/assessment.json` exists after the run, `.record.json` (a copy of it, which may come from an earlier run). It exits with earnest's own code.

Expect exit `0` with no errors, `1` for an error-level finding and `2` when Earnest cannot run, for example when `check` has no judge selector.

- [lint](features/check.md): `earnest lint`, no model.
- [judge](features/judge.md): `earnest check` with the stub model.

A configured check measures the tagged tests and each linked BDD case again before it can reuse verdicts.
See the [missing pair](features/check.md#missing-pair) and [missing binding](features/judge.md#missing-binding)
examples for the two failure modes. To check mutation findings, build a separate copy from the repository root.

```bash
MUTATION=$("$SK/scripts/build-fixture.sh" evidence)
EARNEST_JUDGE="stub:$PKG/tests/fixtures/seeded-change/evidence-verdicts.json" \
  "$SK/scripts/run-earnest.sh" "$MUTATION" "$EV" evidence check
```

Expect exit `1` and stderr starting with `traced 100%, judged 66%, evidenced 33%`. In `evidence.stdout`,
look for surviving mutations at `src/checkout/auth.py` lines 5, 10, 15 and 19 and a warning at
`tests/test_auth.py:17`. The two notice checks only test the prefix, so a change to the duration can survive.
The unused function at line 28 has only an `earnest/uncovered` note, whose message says that there is no main
assessment to compare with. The same reason stands in `coverageComparison` under `runs[0].properties` and in the
stderr line `coverage comparison: unavailable: there is no main assessment`.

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

Run it for each scratch folder you created, including failed attempts. Substitute the corresponding variable such as `$MUTATION`, `$PAIR` or `$UNBOUND` for `$REPO`. Never remove the evidence directory.

## Helpers

- `scripts/build-fixture.sh [overlay ...]` prints the repo path; `--clean <repo-path>` removes it.
- `scripts/run-earnest.sh <repo> <evidence-dir> <label> <earnest args...>` runs and records one command.
