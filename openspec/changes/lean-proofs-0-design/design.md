# Design

A requirement can ask for a proof beside its tests. A person approves a short Lean file with a model, a rule, examples
and inputs. `earnest check` has Lean check the proof of that rule, saves the model's answers, and requires a linked
pytest or Jest test to fail when each answer is changed. The report says that the rule is proved about the
model and, separately, that the tests failed on each changed answer. It never says that the code is proved.

Status of this design: the owner chose the promise and the writing of this design on 2026-12-25
([D1](design/architecture.md#d1)). **Building is not approved**, and no build change starts before the owner allows it. The
files below were written afterwards without a stop at each row, under the
owner's standing instruction of 2026-12-23: "You shouldn't wait on me to review. Just land MRs and we'll review." The
owner had seen none of these files when the table was filled in. Open choices follow the recommendation of the author,
and the [open approvals](design/architecture.md#open-approvals) list what still needs the owner's own answer.

## Design files

| File | Question it answers | Status |
| --- | --- | --- |
| [proposal.md](proposal.md) | What has to work and for whom? | draft; accepted by Claude to proceed (2026-12-25), not reviewed by the owner |
| [design/architecture.md](design/architecture.md) | Which component decides what, and what can still pass falsely? | draft; accepted by Claude to proceed (2026-12-25), not reviewed by the owner |
| [design/structure.md](design/structure.md) | Where does each part live, what does it reuse and how large may it be? | draft; accepted by Claude to proceed (2026-12-25), not reviewed by the owner |
| [Change sequence](#change-sequence) | What must each change prove before the next? | draft; accepted by Claude to proceed (2026-12-25), not reviewed by the owner |

## Key decisions

- [Prove the model, test the code](design/architecture.md#d1), when a requirement [asks for it](design/architecture.md#d2).
- Keep [three files in the test folder](design/architecture.md#d3) with [one fixed form of rule](design/architecture.md#d4).
- [A person's line approves one fingerprint](design/architecture.md#d5).
- [Lean's comparator judges the proof](design/architecture.md#d6), on [one pinned release](design/architecture.md#d10).
- [Lean's kernel confirms each saved answer](design/architecture.md#d7).
- [Swap one answer at a time](design/architecture.md#d8) and count only a failed assertion.
- [Treat it as mandatory evidence](design/architecture.md#d9): before the judge, fresh in each check, without a new level.
- [Retire the special case](design/architecture.md#d11) in the last change.

## Change sequence

Nothing here starts before the owner [approves building](design/architecture.md#open-approvals). Then propose one eligible
build change at a time. An arrow requires a dated archive. Changes 3 and 4 can run in parallel.

```mermaid
flowchart LR
  c1["1 · Approved proof"]
  c2["2 · Python answers"]
  c3["3 · TypeScript answers"]
  c4["4 · Capacity example"]
  c1 --> c2
  c2 --> c3
  c2 --> c4
```

Until change 2 is archived, no requirement that asks for a proof can pass: change 1 reports the proof and then stops the
check with an error, because nothing compares the code with the model yet. Until change 3 is archived the same error
stands for a requirement with a linked Jest case. No step of the sequence allows a pass that a later one would refuse.

| Change | Exit scenario | Criteria | Depends on |
| --- | --- | --- | --- |
| `lean-proofs-1-approved-proof` | A sound proof of the approved rule is accepted and a skipped one is rejected | [SC1](proposal.md#sc1), [SC2](proposal.md#sc2), [SC3](proposal.md#sc3), [SC8](proposal.md#sc8) | none |
| `lean-proofs-2-python-answers` | A planted bug fails the Python comparison while the rule stays proved | [SC4](proposal.md#sc4), [SC6](proposal.md#sc6), [SC7](proposal.md#sc7) | 1 |
| `lean-proofs-3-typescript-answers` | A planted bug fails the TypeScript comparison while the rule stays proved | [SC5](proposal.md#sc5), [SC6](proposal.md#sc6) | 2 |
| `lean-proofs-4-capacity-example` | The capacity counter is checked like any other project | [SC9](proposal.md#sc9) | 2 |

Read the change's own documents, this index, the proposal and both linked designs in a fresh session. The paths below
start at the repository root.

| Change | Delivers | Read first |
| --- | --- | --- |
| 1 | The word `proof`, the approval line, the gap in lint, the examples, the comparator run and its note. Its first task is the [trial with the real release](design/architecture.md#open-questions), which needs the [building and download approvals](design/architecture.md#open-approvals). | `packages/earnest/src/earnest/specs.py`, `packages/earnest/src/earnest/structural.py`, `packages/earnest/src/earnest/lean.py`, `packages/earnest/src/earnest/cli.py` |
| 2 | The answers file, the swapped answers under pytest, the second note and the new part of the saved evidence key. | `packages/earnest/src/earnest/pytest_runner.py`, `packages/earnest/src/earnest/pytest_observer.py`, `packages/earnest/src/earnest/evidence.py`, `packages/earnest/src/earnest/coverage.py` |
| 3 | The swapped answers under Jest. | `packages/earnest/src/earnest/jest_runner.py`, `packages/earnest/src/earnest/jest_environment.cjs` |
| 4 | The counter as an ordinary example project, and the removal of the [special case](design/structure.md#what-the-capacity-code-becomes). | `examples/capacity-counter/`, `openspec/specs/capacity-contract/spec.md`, `openspec/specs/capacity-proof/spec.md`, `packages/earnest/src/earnest/supervisor.py`, `packages/earnest/src/earnest/outputs.py` |
