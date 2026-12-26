# Proposal

Depends on: lean-proofs-1-checked-model

Belongs to [lean-proofs-0-design](/openspec/changes/lean-proofs-0-design/design.md#change-sequence).

## Why

A proved model says nothing about the project's code. Today `earnest check` therefore fails every requirement that has one.
This change delivers the other half of the promise for Python: Earnest saves the model's answers, the project's own tests
compare the code with them, and Earnest shows that they really do.

## What Changes

- `earnest check` writes the kernel's answers to `proofs/<requirement ID>/answers.json` once Lean accepted the proof. If the
  file was missing or different, the check fails and says so. The next check finds it exact.
- A linked pytest test reads this file and compares the real code with each answer.
- Earnest changes one saved answer at a time in a private copy and runs the requirement's own tests. If none of their
  assertions fails, nothing compares that answer, and the requirement fails.
- The report gains a second note, apart from the one about the proof: a linked test failed when each saved answer was changed.
  No message says that the code is proved.
- A model is refused if its answers hold a whole number that a JSON reader could round, an optional value directly inside
  another one, or one and the same output for every input.
- A requirement with a proved model and linked pytest cases can now pass. The temporary error of
  [earnest-req-204](/openspec/changes/lean-proofs-1-checked-model/specs/model-proof/spec.md#requirement-a-proved-model-alone-completes-no-requirement)
  stays only for a requirement with a linked Jest case, also when it has pytest cases beside it.

## Who it is for

The [repo maintainer, coding agent and CI pipeline](/openspec/changes/lean-proofs-0-design/proposal.md#who-it-is-for) of the
design change.

## Success criteria

This change serves these criteria of the design change:

- [SC4](/openspec/changes/lean-proofs-0-design/proposal.md#sc4): a planted bug in Python code fails the comparison, and the
  rule stays proved about the model.
- [SC6](/openspec/changes/lean-proofs-0-design/proposal.md#sc6), for pytest: a saved answer that no test compares fails its
  requirement. A crash does not count.
- [SC7](/openspec/changes/lean-proofs-0-design/proposal.md#sc7): a missing, outdated or edited answers file supports no pass.

## Scope

- Python code whose linked cases run under pytest, pytest-bdd scenarios included, in main or one selected open change.
- One list of fixed inputs for each model: its examples and its further inputs.
- The rules are fixed. There is no option, no setting and no limit on the number of answers.
- What a check with a model needs stays as [change 1](/openspec/changes/lean-proofs-1-checked-model/proposal.md#scope) says.

### What a project with Jest tests sees until change 3

| Linked cases of a requirement with a proved model | What `earnest check` says |
| --- | --- |
| pytest only | Both notes, and no error if every answer is compared |
| Jest only | The note about the proof, and the error that TypeScript code cannot be compared with a model yet: exit 1 |
| pytest and Jest | The same as for Jest only. No answer is changed for it |

Earnest writes the answers file for all three, so a Jest test can already read it. A requirement without a proof folder is
checked as before, in both languages.

## Future directions

- The comparison under Jest, and the warning for each requirement without a model: `lean-proofs-3-typescript-answers`.
- The capacity counter as an ordinary example: `lean-proofs-4-capacity-example`.
- Several changed-answer runs at the same time, if real projects find them too slow.

## Exit scenario

[A planted bug fails the Python comparison while the rule stays
proved](specs/model-proof/delta.md#scenario-a-planted-bug-fails-the-python-comparison-while-the-rule-stays-proved) in
`model-proof`. From the repository root:

```bash
uv run --project packages/earnest pytest packages/earnest/tests/steps/test_model_proof.py -k planted_bug_fails_the_python
```

Expect pytest exit 0 and one passing scenario, not a skipped one. As root it is skipped. Without `EARNEST_TEST_REAL_LEAN=1`
it uses a stand-in for Lean. The evidence for this change is the run in the CI job `test-real-tools`, with the real Lean
4.37.0 and a user without administrator rights. That job already runs the whole file.

Building was [approved by the owner](/openspec/changes/lean-proofs-0-design/design/architecture.md#open-approvals) on
2026-12-25. This change needs no further download, dependency or spending.

Specs accepted by Claude to proceed on 2026-12-26, under the owner's standing instruction of 2026-12-23 ("You shouldn't wait
on me to review. Just land MRs and we'll review."). The owner has not reviewed them.

**Not ready to build.** `lean-proofs-1-checked-model` must be archived first, and its archive waits for the [live
trial](/openspec/changes/lean-proofs-1-checked-model/tasks.md#4-definition-of-done) that only the owner can start. Until then
the spec delta is kept as [delta.md](specs/model-proof/delta.md) and not as `spec.md`, for the reason in
[D7](design.md#d7).

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `model-proof`: the answers file, the comparison under pytest, the second note, the evidence key, and the temporary error,
  which stays only for a requirement with a linked Jest case.

## Impact

- `earnest check` now writes a second file into the project, `answers.json`, and commits nothing. A formatter that rewrites
  this file has to leave it out, because every byte counts.
- A requirement with N answers starts pytest N + 2 more times in every check.
- The saved evidence of a requirement with an answers file gains a digest of that file. All other keys, the version of
  the assessment and the exit codes stay as they are.
- `earnest check` can exit 0 in a Python project with a model, for the first time.
- A project without a folder `proofs/` sees no change.
