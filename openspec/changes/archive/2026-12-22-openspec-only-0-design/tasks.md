# Tasks

Each change is archived when its definition of done holds. [Change sequence](design.md#change-sequence) says what each
one delivers and depends on.

## 1. Build changes

- [x] 1.1 `openspec-only-1-remove-ai-dlc` is archived; exit scenario: Every seeded broken link is a finding at its file and line
- [x] 1.2 `openspec-only-2-no-git` is archived; exit scenario: An override whose code has changed is reported, and both verdicts show
- [x] 1.3 `openspec-only-3-main-specs` is archived; exit scenario: Every broken ID and every gap in the main specs is a finding at its file and line
- [x] 1.4 `openspec-only-4-lint-and-check` is archived; exit scenario: A reworded requirement keeps its verdict, and a requirement whose demand changed is judged again
- [x] 1.9 `openspec-only-9-code-from-coverage` is archived; exit scenario: The code that a requirement's tests run is judged and broken
- [x] 1.10 `openspec-only-10-current-evidence` is archived; exit scenario: Missing mandatory evidence blocks both fresh and cached judgement
- [x] 1.7 `openspec-only-7-judge-scenarios` is archived; exit scenario: Code that meets the SHALL statement and breaks a scenario is reported
- [x] 1.13 `openspec-only-13-subscription-judge` is archived; exit scenario: One valid CLI response supplies both verdicts and an unchanged repeat makes no call
- [x] 1.5 `openspec-only-5-open-changes` is archived; exit scenario: Archiving a finished change leaves the findings the same
- [x] 1.6 `openspec-only-6-bdd-scenarios` is archived; exit scenario: Every spec scenario and BDD scenario without its match is a finding
- [x] 1.14 `openspec-only-14-local-completion` is archived; exit scenario: An unfinished atlas stays incomplete, a wrong one fails and a fresh correct one completes
- [x] 1.11 `openspec-only-11-jest-coverage` is archived; exit scenario: Two Jest cases share one original TypeScript line and each owns only its branch
- [x] 1.12 `openspec-only-12-coverage-gaps` is archived; exit scenario: Removing a scenario exposes only the lines that lost their final test
- [x] 1.16 `openspec-only-16-capacity-contract` is archived; exit scenario: Independent checks reject both permissive and overstrict counter contracts
- [x] 1.17 `openspec-only-17-capacity-proof` is archived; exit scenario: Lean verifies the actual executable counter while missing behavior evidence still blocks completion
- [x] 1.8 `openspec-only-8-lint-itself` is archived; exit scenario: `earnest lint` passes on this repository and fails on a copy with a broken ID

Change 15 is dropped and number 1.15 stays unused (owner decision, 2026-12-22).

## Verification record

Recorded 2026-12-22 for candidate `b8621a7`, from the whole-project verification run before this archive.

- The gates exited 0.
- The exit scenario of each archived change passed. Change 11 used a real Jest 30.2.0.
- The verification with a real Lean 4.19.0 and the exit scenario of change 17 passed.
- Change 15 is dropped by owner decision.

Known limits:

- A requirement with nothing to mutate passes silently.
- Project-defined pytest hooks can earn credit.
- The self-trial passes only on part of
  [`earnest-req-48`](/openspec/specs/capacity-proof/spec.md#requirement-bind-proof-evidence-to-exact-versions).
  The full requirement exits 1 with 358 surviving mutants.
- No live judge was used on this candidate.
