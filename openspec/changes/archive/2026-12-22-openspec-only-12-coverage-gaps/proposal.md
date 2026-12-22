# Proposal

Depends on: openspec-only-6-bdd-scenarios, openspec-only-11-jest-coverage

## Why

A maintainer who removes a scenario cannot see that code written for it stays behind without a test. The check
also says nothing about code that no test runs, or about a file that no test loads.

## What Changes

- `earnest check` reports the executable Python and TypeScript code that no measured test runs, by file and line.
  This includes files that no test loads, which Earnest reads without running them.
- It compares those gaps with the measured code in the last main assessment. Code that has lost its last test is a
  warning of its own. Every other gap is a note.
- Without a reliable comparison it still reports the gaps and says why the comparison is unavailable.
- A file that no runner could measure is reported as unmeasured, apart from measured zero coverage.
- These findings leave the exit code, the trace levels and the source files as they are.

## Who it is for

The [repo maintainer, coding agent and CI pipeline](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#who-it-is-for)
in `openspec-only-0-design`.

## Success criteria

[SC13](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#sc13) reports uncovered code and coverage lost with a
scenario. [SC12](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#sc12) supplies the original lines of each case.

## Scope

- Production files of the project that Earnest already scans, in Python and TypeScript. Test files, test helpers,
  typings, generated folders and nested projects are left out, as they are from evidence.
- One line is the unit. A line with some code that ran counts as run, also when another branch on it did not.
- The baseline is the main assessment, also when a change is selected. It holds the measured code of each
  requirement, so a warning names the requirement whose tests ran the code.
- The [change 9 exit scenario](specs/evidence-check/spec.md#scenario-the-code-that-a-requirements-tests-run-is-judged-and-broken)
  gains the gap on its unused function. The notice's judgement and mutation findings stay without it.

## Future directions

- An option that makes a gap or a loss fail the check.
- Branch gaps inside one line.

## Exit scenario

Specs approved (Claude under owner delegation, 2026-12-22)

The shortened statement of `earnest-req-52` was approved (Claude under owner delegation, 2026-12-22)

[Removing a scenario exposes only the lines that lost their final test](specs/evidence-check/spec.md#scenario-removing-a-scenario-exposes-only-the-lines-that-lost-their-final-test)
in `evidence-check`. From the repository root, run the scenario in `test_coverage_gaps.py` (new):

```bash
uv run --project packages/earnest pytest packages/earnest/tests/steps/test_coverage_gaps.py -k removing_a_scenario_exposes_only_the_lines_that_lost_their_final_test
```

Expect pytest exit 0 and one passing scenario. It uses a disposable Python project, a real change delta and an offline
judge. The [TypeScript counterpart](specs/evidence-check/spec.md#scenario-a-removed-jest-scenario-exposes-its-original-typescript-line)
runs against scripted Jest results in ordinary CI, and against real Jest with `EARNEST_TEST_REAL_JEST=1`.

## Capabilities

### Modified Capabilities

- `evidence-check` reports uncovered code and coverage that a removed scenario leaves behind.

## Impact

Three finding rules and one SARIF run property are new. Projects with untested code see more notes and the same exit
codes. The assessment keeps its format and version. No dependency is added.
