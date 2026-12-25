# Design

Every requirement is expected to have a proof beside its tests. The coding agent writes a short Lean file with a summary in
plain words, a model, a rule, examples and inputs, and a second one with the proof. `earnest check` has Lean check the
proof, has the judge confirm that the model states the requirement, saves the model's answers, and requires a linked pytest
or Jest test to fail when each answer is changed. A requirement without a model passes with a warning that it was not proved.
The report never says that code is proved.

Status of this design: on 2026-12-25 the owner chose the promise ([D1](design/architecture.md#d1)), made proof the default with
a warning where there is none ([D2](design/architecture.md#d2)) and dropped the approval of models
([D5](design/architecture.md#d5)). The rest was written under the owner's standing instruction of 2026-12-23: "You
shouldn't wait on me to review. Just land MRs and we'll review." **Building is not approved**, and no build change starts before
the owner allows it. The [open approvals](design/architecture.md#open-approvals) list what still needs their answer.

## Design files

| File | Question it answers | Status |
| --- | --- | --- |
| [proposal.md](proposal.md) | What has to work and for whom? | draft; revised after the owner's comments of 2026-12-25, not approved by the owner |
| [design/architecture.md](design/architecture.md) | Which component decides what, and what can still pass falsely? | draft; revised after the owner's comments of 2026-12-25, not approved by the owner |
| [design/structure.md](design/structure.md) | Where does each part live, what does it reuse and how large may it be? | draft; revised after the owner's comments of 2026-12-25, not approved by the owner |
| [Change sequence](#change-sequence) | What must each change prove before the next? | draft; revised after the owner's comments of 2026-12-25, not approved by the owner |

## Key decisions

- [Prove the model, test the code](design/architecture.md#d1).
- [Every requirement, and a warning where there is no model](design/architecture.md#d2).
- Keep [three files in the test folder](design/architecture.md#d3) with [one fixed form of rule](design/architecture.md#d4).
- [The judge, not a person, confirms the model](design/architecture.md#d5), without seeing the code.
- [Lean's comparator judges the proof](design/architecture.md#d6), on [one pinned release](design/architecture.md#d10).
- [Lean's kernel confirms each saved answer](design/architecture.md#d7).
- [Swap one answer at a time](design/architecture.md#d8) and count only a failed assertion.
- [Check an existing model as mandatory evidence](design/architecture.md#d9): fresh in each check, without a new level.
- [Retire the special case](design/architecture.md#d11) in the last change.

## Change sequence

Nothing here starts before the owner [approves building](design/architecture.md#open-approvals). Then propose one eligible
build change at a time. An arrow requires a dated archive. Changes 3 and 4 can run in parallel.

```mermaid
flowchart LR
  c1["1 · Checked model"]
  c2["2 · Python answers"]
  c3["3 · TypeScript answers"]
  c4["4 · Capacity example"]
  c1 --> c2
  c2 --> c3
  c2 --> c4
```

Until change 2 is archived, no requirement with a model can pass: change 1 ends the check of each one with an error, because nothing compares the code with the model yet. The error is added
after the judge's question about the model and stops nothing, so that question can be tried from change 1 on. Until change 3
is archived the same error stands for a requirement with a model and a linked Jest case. Change 3 also adds the warning for a requirement without a model,
once a model is possible in both languages. Until then such a requirement passes without one, as today.

| Change | Exit scenario | Criteria | Depends on |
| --- | --- | --- | --- |
| `lean-proofs-1-checked-model` | A sound proof is accepted and a skipped one is rejected | [SC1](proposal.md#sc1), [SC2](proposal.md#sc2), [SC3](proposal.md#sc3), [SC8](proposal.md#sc8) | none |
| `lean-proofs-2-python-answers` | A planted bug fails the Python comparison while the rule stays proved | [SC4](proposal.md#sc4), [SC6](proposal.md#sc6), [SC7](proposal.md#sc7) | 1 |
| `lean-proofs-3-typescript-answers` | A planted bug fails the TypeScript comparison while the rule stays proved | [SC2](proposal.md#sc2), [SC5](proposal.md#sc5), [SC6](proposal.md#sc6) | 2 |
| `lean-proofs-4-capacity-example` | The capacity counter is checked like any other project | [SC9](proposal.md#sc9) | 2 |

Read the change's own documents, this index, the proposal and both linked designs in a fresh session. The paths below
start at the repository root.

| Change | Delivers | Read first |
| --- | --- | --- |
| 1 | The model file with its summary and examples, the comparator run, the judge's question about the model, and the first note. Its first task is the [trial with the real release](design/architecture.md#open-questions), which needs the [building and download approvals](design/architecture.md#open-approvals). | `packages/earnest/src/earnest/judge/equivalent.py`, `packages/earnest/src/earnest/judge/claude_code.py`, `packages/earnest/src/earnest/lean.py`, `packages/earnest/src/earnest/cli.py` |
| 2 | The answers file, the swapped answers under pytest, the second note and the answers file in the saved evidence key. | `packages/earnest/src/earnest/pytest_runner.py`, `packages/earnest/src/earnest/pytest_observer.py`, `packages/earnest/src/earnest/evidence.py`, `packages/earnest/src/earnest/coverage.py` |
| 3 | The swapped answers under Jest, and the warning for each requirement without a model, with the [edits of existing specs and tests](design/structure.md#line-budget) that it needs. | `packages/earnest/src/earnest/jest_runner.py`, `packages/earnest/src/earnest/jest_environment.cjs` |
| 4 | The counter as an ordinary example project, and the removal of the [special case](design/structure.md#what-the-capacity-code-becomes). | `examples/capacity-counter/`, `openspec/specs/capacity-contract/spec.md`, `openspec/specs/capacity-proof/spec.md`, `packages/earnest/src/earnest/supervisor.py`, `packages/earnest/src/earnest/outputs.py` |
