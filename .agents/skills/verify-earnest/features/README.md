# earnest verification map

This directory is the maintained source for verifying the user-facing behavior of the earnest CLI. Read the index, then use the matching feature file as the recipe. If a recipe here disagrees with the matching `packages/earnest/tests/features/*.feature`, the `.feature` file wins; fix the recipe.

## Baseline preconditions

- Build and check a fixture as `SKILL.md` (Launch, Doctor) says: the bare build for `check`, `override` for the judge. The doctor needs `git status --porcelain | wc -l` to give `0`.
- `EARNEST_JUDGE` is unset except `stub:<verdicts.json>`. Never an `anthropic:` model.
- Never drive a repo this run did not build.

## Driving conventions

- Drive and capture with `scripts/run-earnest.sh` (see `SKILL.md`, Drive and Evidence).
- Start every recipe from a freshly built fixture unless its preconditions say otherwise (a run writes `.earnest/`).
- Assert on exit code, `ruleId` and `level` in `runs[0].results`, summary lines on stderr, and record keys, not on message prose.
- Treat each command literally.
- Cleanup removes scratch repos, never the evidence directory.

## Proof and skip reporting

- Proof per run is listed in `SKILL.md` (Evidence). Record the feature ID and fixture build with every artifact.
- Report an unreachable path with the attempted command and the unmet precondition. Do not report a skipped path as verified through another.

## Feature entry contract

Each feature file has an H1, one paragraph, then the H2s `Sub-features`, `How to get to it (user POV)`, `Driving it with run-earnest.sh`, `Gotchas`.

## Features

- [check](./check.md): `earnest check`, with no judge.
- [judge](./judge.md): `check --judge` with the stub model, its cache and its exit codes.

Not mapped: `check --evidence` (runs tests and mutmut; heavy).
