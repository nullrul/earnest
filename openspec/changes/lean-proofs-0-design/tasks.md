# Tasks

Each change is archived when its definition of done holds. [Change sequence](design.md#change-sequence) says what each
one delivers and depends on. The owner approved building on 2026-12-25. The
[approvals](design/architecture.md#open-approvals) say what they must still allow: live judge requests before the first change
is archived, and retiring the capacity requirements before the last one starts.

## 1. Build changes

- [ ] 1.1 `lean-proofs-1-checked-model` is archived; exit scenario: A sound proof is accepted and a skipped one is rejected
- [ ] 1.2 `lean-proofs-2-python-answers` is archived; exit scenario: A planted bug fails the Python comparison while the rule stays proved
- [ ] 1.3 `lean-proofs-3-typescript-answers` is archived; exit scenario: A planted bug fails the TypeScript comparison while the rule stays proved
- [ ] 1.4 `lean-proofs-4-capacity-example` is archived; exit scenario: The capacity counter is checked like any other project
