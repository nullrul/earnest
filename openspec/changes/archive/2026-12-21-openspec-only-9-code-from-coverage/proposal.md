# Proposal

Depends on: openspec-only-4-lint-and-check

## Why

The [OpenSpec design](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design.md#change-sequence) still requires a demonstration that the judge and mutation
checks use the same production lines. PR #49 restored measurement. Current mutation accounting can nevertheless
treat a tool timeout, internal error or type-check rejection as a test detecting a fault. A strong test can also hide a weak one on shared code.

## What Changes

- Exercise the installed command with the existing offline fixture. Compare the measured implementation regions
  for one requirement with the two verdicts and the surviving mutations attributed to it.
- `earnest lint` reports missing test links. When all required links are present, `earnest check` reports a gap if none of the requirement's linked tests runs production code.
- Attribute detection to each requirement's own linked tests when they share a line.
- Distinguish real test detection from an inconclusive mutation run. Keep incompatible saved evidence from
  raising a level. Preserve unrelated assessment fields and the judge's verdicts.

## Who it is for

See the [actors](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#who-it-is-for) in `openspec-only-0-design`.

## Success criteria

This change serves [SC1](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#sc1) and [SC4](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#sc4).

## Scope

The existing pytest runner, measured regions, offline judge and mutation result boundary.
No new dependencies or changes to how tests are discovered. Limit the mutation process to one worker.
The existing assessment format stays readable. A new key identifies evidence based on executable detection.

## Future directions

The [sequence](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design.md#change-sequence) separately addresses mandatory-case freshness, the
subscription adapter, TypeScript attribution, historical coverage, independent completion and Lean.

## Exit scenario

Specs approved (Astra under owner delegation, 2026-12-21 UTC)

The delegated review preserved the existing scenarios and accepted five added cases. Review of shared code
clarified that each requirement needs detection by its own tests. A failed process also makes a run
incomplete even when it left a readable result. The decision stays within the approved scope.
It records neither a personal owner review nor a release decision.

[The code that a requirement's tests run is judged and broken](specs/evidence-check/spec.md#scenario-the-code-that-a-requirements-tests-run-is-judged-and-broken)
in `evidence-check`. Run from `packages/earnest`.

```bash
uv run pytest tests/steps/test_evidence_check.py -k the_code_that_a_requirement
```

One scenario passes with pytest exit 0. The inner check must exit 1 for the deliberately weak test.
Its report and assessment must agree on the requirement and covered source.

## Capabilities

### Modified Capabilities

- `evidence-check` verifies the measured regions, executable detection and compatibility of previous results.
- `spec-lint` distinguishes missing test links from requirements whose linked tests run no production code.

## Impact

An inconclusive mutation run exits 2 without replacing the prior assessment. Recheck once to establish
evidence under the new rule. Lint remains read-only. Only a disposable test project supplies sample data.
