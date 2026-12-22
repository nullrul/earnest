# earnest verification map

This directory is the maintained source for verifying the user-facing behavior of the earnest CLI. Read the index, then use the matching feature file as the recipe. If a recipe here disagrees with the matching `packages/earnest/tests/features/*.feature`, the `.feature` file wins; fix the recipe.

## Baseline preconditions

- Build and check a fixture as `SKILL.md` (Launch, Doctor) says: the bare build for `lint`, `override` for `check`. The doctor must list the six files.
- Unset `EARNEST_JUDGE` for `lint` and the missing-selector recipe. For all other manual checks set
  `EARNEST_JUDGE=stub:<path>` explicitly to the fixture's JSON file. Never use a live judge.
- Check the Claude Code adapter only through the isolated [fake process example](judge.md#offline-process-example).
  Count status processes, model requests and recorded observations separately.
- Never drive a folder this run did not build.

## Driving conventions

- Drive and capture with `scripts/run-earnest.sh` (see `SKILL.md`, Drive and Evidence).
- Use a fresh fixture unless the recipe needs a previous assessment. The fake process test creates its own fixture.
- Assert on exit code, `ruleId` and `level` in `runs[0].results`, summary lines on stderr, and record keys, not on message prose.
- Treat each command literally.
- Cleanup removes scratch folders, never the evidence directory.

## Proof and skip reporting

- Proof per run is listed in `SKILL.md` (Evidence). Record the feature ID and fixture build with every artifact.
- Report an unreachable path with the attempted command and the unmet precondition. Do not report a skipped path as verified through another.

## Feature entry contract

Each feature file has an H1, one paragraph, then the H2s `Sub-features`, `How to get to it (user POV)`, `Driving it with run-earnest.sh`, `Gotchas`.

## Features

- [lint](./check.md): `earnest lint`, with no model.
- [judge](./judge.md) covers offline verdicts, reuse in the version 4 assessment, exit codes and the fake process example.

The [repository's own lint](./check.md#this-repository-and-a-broken-copy) runs `make lint-specs` on this checkout and on a broken copy.

The [skill's evidence example](../SKILL.md#drive) covers a separate run with mutation findings.
