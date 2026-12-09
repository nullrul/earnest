# Tasks

Each change is archived when its definition of done holds. [Change sequence](design.md#change-sequence) says what each
one delivers and depends on.

## 1. Build changes

- [x] 1.1 `openspec-only-1-remove-ai-dlc` is archived; exit scenario: Every seeded broken link is a finding at its file and line
- [x] 1.2 `openspec-only-2-no-git` is archived; exit scenario: An override whose code has changed is reported, and both verdicts show
- [x] 1.3 `openspec-only-3-main-specs` is archived; exit scenario: Every broken ID and every gap in the main specs is a finding at its file and line
- [x] 1.4 `openspec-only-4-lint-and-check` is archived; exit scenario: A reworded requirement keeps its verdict, and a requirement whose demand changed is judged again
- [ ] 1.9 `openspec-only-9-code-from-coverage` is archived; exit scenario: The code that a requirement's tests run is judged and broken
- [ ] 1.5 `openspec-only-5-open-changes` is archived; exit scenario: Archiving a finished change leaves the findings the same
- [ ] 1.6 `openspec-only-6-bdd-scenarios` is archived; exit scenario: Every spec scenario and BDD scenario without its match is a finding
- [ ] 1.7 `openspec-only-7-judge-scenarios` is archived; exit scenario: Code that meets the SHALL statement and breaks a scenario is reported
- [ ] 1.8 `openspec-only-8-lint-itself` is archived; exit scenario: `earnest lint` passes on this repository and fails on a copy with a broken ID
