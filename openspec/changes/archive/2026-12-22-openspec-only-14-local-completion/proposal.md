# Proposal

Depends on: openspec-only-6-bdd-scenarios, openspec-only-7-judge-scenarios

## Why

A worker can report success before it produces an atlas. It can also deliver an atlas that
disagrees with the manifest. A maintainer needs to know which attempt finished on time,
what it produced and whether independent checks support accepting that output.

## What Changes

- Add a local supervisor that records the attempt, its deadline, project inputs, required
  tests and expected files before starting the worker.
- Inspect fresh outputs independently. Use a current Earnest check on the same project and
  scope. Look at both verdicts even when the command exits zero.
- Return **Incomplete**, **Failed** or **Complete** with reasons. Keep the attempt's evidence
  separate from reusable assessments.

## Who it is for

The [repo maintainer, coding agent and CI pipeline](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#who-it-is-for)
in `openspec-only-0-design`.

## Success criteria

[SC2](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#sc2) selects the asset change.
[SC14](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#sc14) requires current evidence and a timely, correct result.

## Scope

Supervise a local worker through a Python API. Use the same main or single selected scope
as `earnest check`. Verify a synthetic atlas in the repository tests and repeat the exercise
against the real frame validator in an isolated copy of the selected asset change with
synthetic inputs and an offline judge.

## Future directions

The [build sequence](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design.md#change-sequence) assigns authenticated remote
supervision and production cancellation to change 15 and the executable proof to change 17.
These remain separate release requirements.

## Exit scenario

Specs approved (Astra under owner delegation, 2026-12-22)

[An unfinished atlas stays incomplete, a wrong one fails and a fresh correct one completes](specs/local-completion/spec.md#scenario-an-unfinished-atlas-stays-incomplete-a-wrong-one-fails-and-a-fresh-correct-one-completes)
in `local-completion`. Run from the repository root.

```bash
uv run --project packages/earnest pytest packages/earnest/tests/steps/test_local_completion.py -k an_unfinished_atlas_stays_incomplete_a_wrong_one_fails_and_a_fresh_correct_one_completes
```

Expect one passing scenario and pytest exit 0. A missing atlas leaves the attempt incomplete.
A bad frame fails despite worker success. A fresh correct atlas completes after its checks
pass. Repeating the successful attempt with a new identity measures the tests again and
makes zero new judge calls.

## Capabilities

### New Capabilities

- `local-completion` (new) records and decides one supervised local attempt.

## Impact

Add `supervisor.py` and `outputs.py` to the Python package. Make current evidence available
to the supervisor while preserving the two existing commands, their reports and the
assessment format. Add focused tests and a usage example. The local result grants no
authority over remote workers or publication.
