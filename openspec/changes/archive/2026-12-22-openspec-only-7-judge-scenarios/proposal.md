# Proposal

Depends on: openspec-only-9-code-from-coverage, openspec-only-10-current-evidence

## Why

A requirement can leave a boundary case to one of its scenarios. The judge sees those steps when comparing
two versions of the requirement, but sees only the statement when judging the code and tests. The maintainer
can therefore get a positive verdict for code that breaks a stated example.

## What Changes

- [Read the whole requirement](/openspec/specs/judge-check/spec.md#requirement-the-judge-reads-the-shall-statement).
  For both the implementation and test verdicts, present the statement and every current scenario together as
  untrusted text. Exclude the requirement's `Needs:` and `Override:` lines. Keep the SHALL or MUST check on
  the statement itself.
- [Compare the old and new obligations](/openspec/specs/judge-check/spec.md#requirement-a-changed-requirement-first-gets-the-change-question).
  With compatible history and verified prior text, a wording edit alone preserves valid verdicts when code
  and tests are unchanged. Removing only a scenario preserves positive and negative verdicts under the same
  conditions. Removing its linked test changes the inputs.
- [Judge a new demand in full](/openspec/specs/judge-check/spec.md#requirement-a-requirement-whose-demand-changed-is-judged-again-in-full).
  Use all current measured code and linked tests against the statement and every current scenario. Do the
  same when history is incompatible or the prior text needed for comparison cannot be verified.
- [Judge changed regions by diff](/openspec/specs/judge-check/spec.md#requirement-changed-code-or-tests-are-judged-again-from-their-diff).
  When the obligation is unchanged, show edits and removals against the saved regions, include new regions
  in full and keep all current scenarios in view.
- **BREAKING**: [Apply an override while its fingerprint matches](/openspec/specs/judge-check/spec.md#requirement-an-override-holds-while-its-code-or-tests-are-unchanged).
  A matching override remains in force. When its fingerprint changes, the drift warning at the override
  line carries both the maintainer's verdict and the judge's current verdict. Use the judge's verdict to
  determine the requirement's trace level. A negative verdict also produces the usual
  [unsatisfied verdict warning](/openspec/specs/judge-check/spec.md#requirement-unsatisfied-verdicts-are-findings)
  at the location the judge cites.

## Who it is for

See the [actors](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#who-it-is-for) in `openspec-only-0-design`.

## Success criteria

This change serves [SC3](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#sc3) for scenario violations
and [SC11](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#sc11) for wording edits and changed demands.

## Scope

Keep the existing judge interface and use an offline judge for verification. Each `earnest check` must
establish current passing mandatory evidence before asking any question, reusing a verdict or applying an
override. Keep `earnest lint` read-only.

## Future directions

The [build sequence](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design.md#change-sequence) assigns the Claude Code
subscription transport and one invocation per verdict pair to change 13. Change 14 independently verifies
local completion and output correctness.

## Exit scenario

Specs approved (Astra under owner delegation, 2026-12-21)

[Code that meets the SHALL statement and breaks a scenario is reported](specs/judge-check/spec.md#scenario-code-that-meets-the-shall-statement-and-breaks-a-scenario-is-reported) in `judge-check`.
Run from the repository root.

```bash
uv run --project packages/earnest pytest packages/earnest/tests/steps/test_judge_check.py -k code_that_meets_the_shall_statement_and_breaks_a_scenario_is_reported
```

One scenario passes with pytest exit 0. In a disposable project, the required tests pass and measure code
that meets the statement but violates one of two scenarios. The offline judge checks the rendered question
against that code. The SARIF warning identifies the requirement, the offending line and the reason. Correcting
the code clears that implementation warning.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `judge-check` evaluates each requirement with its scenarios and uses the current verdict when an override drifts.

## Impact

The revised prompt makes verdicts from the statement-only prompt incompatible. The next eligible check
judges those requirements in full. An unchanged repeat remeasures the tests and reuses compatible verdicts
without calling the judge. A stale override can no longer make an unsatisfied requirement count as judged.
