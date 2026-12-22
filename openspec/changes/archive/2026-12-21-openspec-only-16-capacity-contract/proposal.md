# Proposal

Depends on: openspec-only-4-lint-and-check

## Why

A proof can establish the wrong property. Before the capacity counter gets a proof, the maintainer needs
to know whether the contract admits a wrong answer or rules out a correct one.

## What Changes

- Translate the [counter specification](/examples/capacity-counter/openspec/specs/remaining-capacity/spec.md)
  into a candidate Lean contract. Keep its requirement and scenario IDs.
- Compare Lean's decisions with cases written independently from the specification. Show exactly where
  the two deliberately faulty translations disagree. Bring unresolved rules to the maintainer.
- Freeze a reviewed contract and its evidence together. Check the frozen version by redoing the work
  from the same inputs and comparing the result.

## Who it is for

The [repo maintainer and coding agent](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#who-it-is-for)
review a single translation before it can become a proof target.

## Success criteria

This change serves [SC15](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#sc15)
in [`openspec-only-0-design`](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design.md#change-sequence).

## Scope

One reviewed requirement over natural numbers, its four scenarios and independent boundary cases. A tool
failure cannot establish that a contract was rejected. The example uses an existing Lean 4.19.0 installation.
The ordinary lint and check commands need no Lean installation.

## Future directions

[Change 17](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design.md#change-sequence) checks the theorem against
the executable counter and requires separate behavioral evidence. This change establishes only contract validity
against the reviewed cases.

## Exit scenario

Specs approved (Astra under owner delegation, 2026-12-21 UTC)

Independent review tightened two checks within the approved scope. Remove the equality rule only in a
disposable copy and demonstrate that a correct but unreviewed translation cannot be frozen. The technical
review of the generated contract remains separate.

[Independent checks reject both permissive and overstrict counter contracts](specs/capacity-contract/spec.md#scenario-independent-checks-reject-both-permissive-and-overstrict-counter-contracts), in `capacity-contract` (new).
Run from the repository root with Lean 4.19.0 on PATH.

```bash
uv run --project packages/earnest python examples/capacity-counter/validate.py verify &&
  uv run --project packages/earnest pytest packages/earnest/tests/steps/test_capacity_contract.py -k independent_checks_reject_both
```

The example command (new) must obtain fresh observations from Lean, find both specified counterexamples
and match the reviewed contract. The named behavior test (new) checks the decisions against the independent
expectations. Both commands must exit 0. Package CI alone cannot establish that Lean ran.

## Capabilities

### New Capabilities

- `capacity-contract` validates the translation and checks whether its reviewed evidence remains current.

## Impact

The example gains a validator, an independent set of cases and a versioned contract. The Python package gains
checks for the contract evidence. The example specification and the assessment format stay unchanged.
