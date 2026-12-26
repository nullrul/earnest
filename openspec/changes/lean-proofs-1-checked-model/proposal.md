# Proposal

Depends on: none

Belongs to [lean-proofs-0-design](/openspec/changes/lean-proofs-0-design/design.md#change-sequence).

## Why

A maintainer wants to know that a rule holds for every input, not only for the inputs of a few tests. This first change
delivers the half of that promise that needs no comparison with the code: Lean checks a proof about a small model, and the
judge confirms that the model states the requirement.

## What Changes

- A requirement can have the folder `proofs/<requirement ID>/` with `Model.lean` and `Proof.lean`. `earnest lint` and
  `earnest check` report an incomplete folder and one under an unknown ID.
- `earnest check` has Lean's kernel compute the model's answers and compares them with the results that its scenarios state.
  Lean 4.37.0 judges the proof in its sandbox, against a rule that Earnest builds itself. A wrong model or a bad proof stops
  the check before any test runs.
- A sandbox hides the project and the user's home folder from the model file and from the proof file.
- The report says that the rule is proved about the model, repeats the author's summary, and says nothing of the kind about
  the code. A scenario without an example is a warning.
- The judge gets one question of its own for each model, without the code. A refusal fails the requirement.
- Every requirement with a proved model still fails, with an error that says why: nothing compares the code with the model
  before `lean-proofs-2-python-answers`.
- CI downloads Lean 4.37.0, beside the Lean 4.19.0 of the capacity counter. Its sandbox is already on the runner.

## Who it is for

The [repo maintainer, coding agent and CI pipeline](/openspec/changes/lean-proofs-0-design/proposal.md#who-it-is-for) of the
design change.

## Success criteria

This change serves these criteria of the design change:

- [SC1](/openspec/changes/lean-proofs-0-design/proposal.md#sc1): a sound proof is accepted and a bad one fails.
- [SC2](/openspec/changes/lean-proofs-0-design/proposal.md#sc2), in part: no model needs no Lean, and a proof that cannot
  be checked ends with exit 2. The warning for a requirement without a model comes with `lean-proofs-3-typescript-answers`.
- [SC3](/openspec/changes/lean-proofs-0-design/proposal.md#sc3): examples, rejects, scenarios without an example and
  folders under an unknown ID.
- [SC8](/openspec/changes/lean-proofs-0-design/proposal.md#sc8): only a confirmed model counts, and a refusal stays.

## Scope

- Finding and reading proof folders, for main and one selected open change.
- One computation of each model's answers, one comparator run for each proof and one question to the judge for each model.
- The stub judge and Claude Code, under the existing rules.
- A project with a model in scope: `earnest check` on Linux, as a user without administrator rights. `earnest lint`, and
  every project without a model: wherever Earnest runs today.

## Future directions

- The answers file, its value limits and the comparison with Python code: `lean-proofs-2-python-answers`.
- The comparison with TypeScript code, and the warning for each requirement without a model:
  `lean-proofs-3-typescript-answers`.
- Checking a model as root, by starting the comparator as an unprivileged user ([D3](design.md#d3)).
- Saving a refusal at once instead of at the end of the check ([D7](design.md#d7)).

## Exit scenario

[A sound proof is accepted and a skipped one is
rejected](specs/model-proof/spec.md#scenario-a-sound-proof-is-accepted-and-a-skipped-one-is-rejected) in `model-proof`. From
the repository root, run the scenario in `test_model_proof.py` (new):

```bash
uv run --project packages/earnest pytest packages/earnest/tests/steps/test_model_proof.py -k sound_proof_is_accepted
```

Expect pytest exit 0 and one passing scenario, not a skipped one. As root it is skipped. Without
`EARNEST_TEST_REAL_LEAN=1` it uses a stand-in for Lean and proves nothing about a proof. The evidence for this change is the
run in the CI job `test-real-tools`, with the real Lean 4.37.0 and a user without administrator rights.

Building approved (owner, 2026-12-25 at 16:25 UTC): the owner chose "Yes, build it" on the question "Build the Lean proofs
now, including the Lean download?". The option read: "CI downloads Lean 4.37.0 and its sandbox, and a project with a
model can then only be checked on Linux, not as administrator."

Specs accepted by Claude to proceed on 2026-12-25, under the owner's standing instruction of 2026-12-23 ("You shouldn't wait
on me to review. Just land MRs and we'll review."). The owner has not reviewed them. Claude changed them later on the same
day after the [trial](design.md#results-of-the-trial), under the same instruction: the kernel computes the answers, a model
file cannot bend the rule, and a proof file cannot read the project.

They changed once more that day, after the reviews of the build: a model file is read only in a sandbox
([earnest-req-206](specs/model-proof/spec.md#requirement-a-model-file-is-read-only-in-a-sandbox)), a refusal holds whatever
outputs a model computes, and lint gives no finding about proof folders when `earnest.toml` is unusable. The owner has not
reviewed these changes either.

Live judge requests are not approved. They are needed [before this change is archived](tasks.md#4-definition-of-done),
and a person has to start them.

## Capabilities

### New Capabilities

- `model-proof`: proof folders, the checked model, the judged proof, the judge's confirmation and what the report says.

### Modified Capabilities

- `judge-check`: the place of the proof and of the question about a model in `earnest check`, and an unusable canned answer
  about a model.

## Impact

- A project without a folder `proofs/` keeps its results, exit codes and saved assessment. A project that already has a
  folder of that name for something else gets an `earnest/orphaned` error for each folder in it.
- In a project with a model `earnest check` always exits 1 until the next change is archived, and exits 2 on macOS, as
  root and in cloud sessions that run as root.
- The assessment stays at version 4. The `judge` slot of a scope gains the part `models` (new).
- On Ubuntu 24.04 root has to load [a profile](design.md#d10) for the sandbox once. Without it a project with a model ends
  with exit 2.
- Some common text and sorting functions of Lean [cannot be used in a
  model](/openspec/changes/lean-proofs-0-design/design/architecture.md#d7).
- The Python package gains one Lean file and no dependency. CI gains a [download of 661 MB](design.md#d8).
