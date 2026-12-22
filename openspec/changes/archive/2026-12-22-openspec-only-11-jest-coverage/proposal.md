# Proposal

Depends on: openspec-only-10-current-evidence

## Why

A project can pass its Jest suite while the tests linked to one requirement miss a broken
branch. A suite total gives the maintainer no way to tell which test ran that branch or
whether a different requirement caught the mistake.

## What Changes

- Measure each Jest test against original TypeScript files. Use the same evidence rules
  for pytest, Jest and projects with both.
- Require the current unit, integration and feature cases to pass with individual
  production hits before judging, reusing a verdict or testing a mutation.
- Exercise changes to the measured TypeScript with each requirement’s own tests.
  Report a surviving change at the original location. Keep a tool failure distinct
  from an assertion that detected a change.
- Keep file-only lint independent of both runners. Reuse detection evidence only while
  the code, tests, bindings and relevant tools still match.

## Who it is for

The [repo maintainer, coding agent and CI pipeline](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#who-it-is-for)
in `openspec-only-0-design`.

## Success criteria

[SC4](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#sc4) identifies broken code the linked tests missed.
[SC12](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#sc12) requires per-case attribution to original lines.
[SC14](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#sc14) requires current, passing mandatory evidence.

## Scope

Check TypeScript in one project with an existing Jest 30 and Babel TypeScript toolchain.
Start with serial tests and feature examples in a Node environment. Check actual
original locations as well as shared and distinct branches. Reject ambiguous registrations
and unsupported transformations before assigning evidence.
Preserve the [pytest and mutation behavior](/openspec/specs/evidence-check/spec.md) and
the [one-to-one feature link](/openspec/specs/spec-lint/spec.md). Keep a single project
root and the current main or selected-change scope. Work on disposable copies.
Exercise the total and shipping boundary from [the earlier example](https://github.com/nullrul/earnest/pull/46)
with stable IDs and an unrelated test that also exercises the boundary.

## Future directions

[Change 12](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design.md#change-sequence) reports
uncovered lines and the loss of the last test for a region.

## Exit scenario

Specs approved (Astra under owner delegation, 2026-12-22)

[Two Jest cases share one original TypeScript line and each owns only its branch](specs/evidence-check/spec.md#scenario-two-jest-cases-share-one-original-typescript-line-and-each-owns-only-its-branch)
in `evidence-check`. From the repository root with Node and the example’s Jest and Babel
packages available in the repository’s `node_modules`, run the focused scenario in
`test_jest_coverage.py` (new). If the fixture toolchain lives in a separate project,
set `EARNEST_TEST_JEST_ROOT` to that project’s root for this test only.

```bash
EARNEST_TEST_REAL_JEST=1 uv run --project packages/earnest pytest packages/earnest/tests/steps/test_jest_coverage.py -k two_jest_cases_share_one_original_typescript_line_and_each_owns_only_its_branch
```

Use an offline recording judge in a disposable project. Expect pytest exit 0 and one
passing scenario. Check the original hit sets and the two judged regions. The first
check asks four questions and the second asks none. Each reports four observations.
With the switch set, the test must fail if real Jest cannot run.

The original-line demonstration used Node 24.24.0, Jest, jest-circus, jest-environment-node
and babel-jest 30.2.0, @babel/core and @babel/parser 7.29.21, @babel/preset-typescript
and @babel/plugin-transform-modules-commonjs 7.27.1. In a separate Jest run the two
branches shared lines 4 and 5, then hit 6 or 8 in either order. The Earnest exit checks
the integrated result. Babel transpilation alone supplies no type-check verdict.

## Capabilities

### Modified Capabilities

- `evidence-check` applies measurement, mutation and reuse rules to TypeScript.

## Impact

Add `jest_runner.py` (new) and its packaged Node support to the existing runner boundary.
Update source attribution, case selection, evidence keys and the offline tests. Document
the supported test forms, prerequisites and diagnostics. The project supplies its own
test tools. Earnest installs nothing and keeps the existing command and report formats.
