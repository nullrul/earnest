# Proposal

Depends on: openspec-only-16-capacity-contract, openspec-only-14-local-completion

## Why

The [capacity counter](/examples/capacity-counter/openspec/specs/remaining-capacity/spec.md#requirement-return-the-number-of-unoccupied-slots)
has a reviewed contract. A proof about a different definition would say nothing about the
program that ran. A passing proof would also leave the maintainer unable to tell whether
the four required examples ran against that program.

## What Changes

- Verify the reviewed contract again before generating a proof. Have Lean check the
  theorem about the counter that the example runs.
- Record the exact inputs, proof, checked build and toolchain. A change to any bound
  input leaves prior evidence stale, even when the words change without affecting behavior.
- Plan five executions before running them. Keep the four original scenarios and the extra
  unit case in that plan even if a test is missing. Compare each test and actual invocation
  with its expected inputs and result. Show contract validation, checked proof and test
  evidence separately in the decision for that attempt.

## Who it is for

The [repo maintainer, coding agent and CI pipeline](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#who-it-is-for)
in `openspec-only-0-design`.

## Success criteria

[SC14](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#sc14) requires current passing evidence.
[SC16](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#sc16) requires a checked proof for the
same implementation and a demonstration that the proof alone cannot complete a run.

## Scope

Use the [frozen contract](/examples/capacity-counter/frozen-v1/Contract.lean) and the original four
scenarios. Check one hand-written Lean counter and exercise the same compiled definition
through Lean’s interpreter. The [contract checks](/openspec/specs/capacity-contract/spec.md)
and [local completion rules](/openspec/specs/local-completion/spec.md) continue to apply.
A verified example supplies evidence for the counter. General project completion still
requires the current project check, both verdicts and mutation evidence.
The example requires the previously pinned Lean 4.19.0 release build on the path.

## Future directions

Other programs and proof strategies would require their own plans. The
[remaining changes](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design.md#change-sequence)
include production cancellation, which requires its own independent evidence.

## Exit scenario

Specs approved (Astra under owner delegation, 2026-12-22)

[Lean verifies the actual executable counter while missing behavior evidence still blocks completion](specs/capacity-proof/spec.md#scenario-lean-verifies-the-actual-executable-counter-while-missing-behavior-evidence-still-blocks-completion)
in `capacity-proof` (new). Run the new scenario from the repository root with the pinned
Lean executable available. The test switch requires the real compiler.

```bash
EARNEST_TEST_REAL_LEAN=1 uv run --project packages/earnest pytest packages/earnest/tests/steps/test_capacity_proof.py -k lean_verifies_the_actual_executable_counter_while_missing_behavior_evidence_still_blocks_completion
```

Expect one passing scenario and pytest exit 0. First the proof checks and all four
behaviors pass. A fresh attempt without the over-capacity BDD test still has a checked
proof and stays incomplete. An offline process fixture can test the protocol in CI.
Only the real Lean run supplies the example’s proof evidence.

## Capabilities

### New Capabilities

- `capacity-proof` (new) checks the counter theorem and the corresponding executions.

## Impact

Add `Counter.lean`, `prove.py`, `tests/remaining.feature` and `tests/test_counter.py`
(all new) under `examples/capacity-counter/`. Extend the package’s Lean checks and local supervision.
Document the command, version bindings and negative controls. Preserve the existing
`earnest lint` and `earnest check` interfaces, assessments and frozen files.
