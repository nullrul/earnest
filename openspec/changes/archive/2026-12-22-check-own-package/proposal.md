# Proposal

Depends on: none

## Why

A trial of `earnest check` on this repository found two faults. Earnest's pytest plugin ran from the project under test
when that project was Earnest itself. The plugin's own lines then counted as production hits, so tests that ran nothing
passed the evidence gate. The check also stopped with exit 2 in the repository's real layout, because it runs pytest
beside `openspec/` and the package's pytest settings lie in `packages/earnest/`.

## What Changes

- The plugin that observes the run becomes `pytest_observer.py` (new). Each run loads a private copy from outside the
  project, so that its lines belong to no project file.
- `earnest.toml` (new) can name the one folder in which pytest and mutmut run. This repository names `packages/earnest`.
- This repository's pytest settings put `src` on the import path, so that the measured copy tests its own code.

## Who it is for

The [repo maintainer, coding agent and CI pipeline](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#who-it-is-for)
in `openspec-only-0-design`.

## Success criteria

### SC1

In a copy of Earnest's own package, a passing test that runs no production code is a gap and the check exits 1.

### SC2

A test that calls the observer's code is credited with the lines that it runs.

### SC3

A project whose package and pytest settings lie below `openspec/` reaches the evidenced level.

## Scope

- One folder for each project, for pytest and mutmut.
- Jest stays as it is. Its bridge runs from Earnest's own folder, and only the project's TypeScript files are measured.

## Future directions

- Several Python packages in one check.
- Mutation of code outside the named folder.

## Exit scenario

Specs approved (Claude under owner delegation, 2026-12-22)

[Tests that run nothing are gaps in Earnest's own package below the top folder](specs/evidence-check/spec.md#scenario-tests-that-run-nothing-are-gaps-in-earnests-own-package-below-the-top-folder)
in `evidence-check`. From the repository root, run the scenario in `test_own_package.py` (new):

```bash
uv run --project packages/earnest pytest packages/earnest/tests/steps/test_own_package.py -k run_nothing_are_gaps
```

Expect pytest exit 0 and one passing scenario.

## Capabilities

### Modified Capabilities

- `evidence-check` gains the origin of a hit and the folder of the Python tests.

## Impact

A project without `earnest.toml` keeps its behaviour. pytest's root folder is now always the folder it runs in. No
dependency is added, and saved assessments stay valid.
