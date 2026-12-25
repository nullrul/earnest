# Tasks

Each change is archived when its definition of done holds. [Change sequence](design.md#change-sequence) says what each
one delivers and depends on. The owner has not approved building: the
[open approvals](design/architecture.md#open-approvals) say what they must allow before the first change starts and before
a change can finish.

## 1. Build changes

- [ ] 1.1 `lean-proofs-1-approved-proof` is archived; exit scenario: A sound proof of the approved rule is accepted and a skipped one is rejected
- [ ] 1.2 `lean-proofs-2-python-answers` is archived; exit scenario: A planted bug fails the Python comparison while the rule stays proved
- [ ] 1.3 `lean-proofs-3-typescript-answers` is archived; exit scenario: A planted bug fails the TypeScript comparison while the rule stays proved
- [ ] 1.4 `lean-proofs-4-capacity-example` is archived; exit scenario: The capacity counter is checked like any other project
