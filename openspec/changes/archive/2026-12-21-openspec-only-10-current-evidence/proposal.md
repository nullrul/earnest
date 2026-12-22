# Proposal

Depends on: openspec-only-9-code-from-coverage

## Why

A passing test can hide a skipped test or one that reaches no production code for the same requirement.
A saved verdict says what the judge decided earlier. The maintainer needs to know whether every required
test passed against the files being checked now.

## What Changes

- **BREAKING**: `earnest check` measures the current tests before asking the judge, reusing a verdict or
  running mutations. Establish the required cases from the existing links independently of the reported
  outcomes. A missing required link or a missing, skipped, deselected or failing required case stops the
  whole check with a nonzero exit. An optional skip stays optional.
- Require each result and measurement to match the case, run, project, scope and inputs. Reject stale or
  unrelated reports and missing measurements. If inputs change during the run, preserve the prior assessment.
- Attribute shared Python lines to both tests and distinct branches only to the tests that ran them. Report
  a passing required test with zero production hits as a gap at the requirement's file and line, even when
  another linked test reached the code. Stop before judgement, reuse or mutation.
- **BREAKING**: migrate the version 3 assessment atomically on the next successful check. Preserve compatible
  entries and extensions. Treat a missing cache key as a miss and reject newer unsupported formats.
  An aborted check leaves the previous assessment intact.

## Who it is for

See the [actors](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#who-it-is-for) in `openspec-only-0-design`.

## Success criteria

This change serves [SC1](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#sc1),
the pytest portion of [SC12](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#sc12)
and the current evidence and reuse rules of [SC14](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#sc14).

## Scope

Use the existing pytest cases and links, per-test coverage and an offline judge. Keep `earnest lint` read-only.
Preserve unrelated lint diagnostics and the findings of completed negative assessments. A completed check
can still report a surviving mutation and exit 1.

## Future directions

The [build sequence](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design.md#change-sequence) separately covers
BDD scenario links, Jest attribution, coverage history and the subscription judge. Local supervision and
verified remote cancellation require their own evidence.

## Exit scenario

Specs approved (Astra under owner delegation, 2026-12-21)

[Missing mandatory evidence blocks both fresh and cached judgement](specs/evidence-check/spec.md#scenario-missing-mandatory-evidence-blocks-both-fresh-and-cached-judgement) in `evidence-check`.
Run the new scenario from the repository root using `packages/earnest/tests/steps/test_current_evidence.py` (new).

```bash
uv run --project packages/earnest pytest packages/earnest/tests/steps/test_current_evidence.py -k missing_mandatory_evidence_blocks_both
```

One scenario passes with pytest exit 0. In an isolated disposable project, each `earnest check` runs pytest
afresh. With and without a compatible saved verdict, missing required evidence must make the inner check exit
nonzero with no judge questions, reused verdicts, mutation run or assessment replacement. With all mandatory
evidence passing, an unchanged repeat must measure the tests again and reuse valid verdicts without any new
judge questions.

## Capabilities

### Modified Capabilities

- `evidence-check` validates current pytest results, per-case attribution and compatible assessment migration.
- `judge-check` requires fresh mandatory evidence before judgement or reuse.
- `spec-lint` distinguishes a missing required link from a linked case with no production hits.

## Impact

Consumers of the assessment must support the new format. A check stopped by missing mandatory evidence
returns no judge verdicts, even if a previous run saved them. Lint can still display compatible history.
