# Design

earnest reads requirements and scenarios from the OpenSpec main specs, lays each open change's deltas over them, and
checks the result against the IDs in code, tests and BDD scenarios. The same run works as a linter. The judge and the
mutation evidence are optional layers on top. Everything that reads AI-DLC records is removed.

## Design files

| File | Question it answers | Status |
| --- | --- | --- |
| [proposal.md](proposal.md) | Why, for whom, and how success is measured | approved (user, 2026-12-02); Git, calibration, two criteria that only proved an absence removed and the ID form changed at the user's request the same day |
| [design/architecture.md](design/architecture.md) | Which parts there are, what each one does and how data flows | approved (user, 2026-12-02), with calibration removed |
| [design/structure.md](design/structure.md) | Where the code lives | approved (user, 2026-12-02) |
| [Change sequence](#change-sequence) | Which build changes there are, and in what order | approved (user, 2026-12-02) |

## Key decisions

- earnest reads the spec files itself: [D1](design/architecture.md#d1).
- A scenario's ID is the same text in the spec and in the `.feature` file: [D2](design/architecture.md#d2).
- `earnest check` is the linter: [D3](design/architecture.md#d3).
- Work that an unfinished change has yet to do is a note: [D4](design/architecture.md#d4).
- Changed text needs a higher revision: [D5](design/architecture.md#d5).
- A folder with its own `openspec/` is a separate project: [D6](design/architecture.md#d6).
- earnest runs without Git: [D9](design/architecture.md#d9).
- An ID is the project name, the kind, a counter and the revision: [D11](design/architecture.md#d11).
- A judge override names a fingerprint of the code: [D10](design/architecture.md#d10).
- `earnest calibrate` is removed: [D12](design/architecture.md#d12).

## Change sequence

Each build change leaves earnest working and all its BDD scenarios passing. It is done when its exit scenario passes.
Changes 1 and 2 mostly remove things, so their exit scenarios are existing ones that have to keep working.

```mermaid
flowchart LR
  c1["1 remove-ai-dlc"]
  c2["2 no-git"]
  c3["3 main-specs"]
  c4["4 open-changes"]
  c5["5 bdd-scenarios"]
  c6["6 judge-scenarios"]
  c7["7 lint-itself"]
  c1 --> c2
  c1 --> c3
  c3 --> c4
  c3 --> c6
  c4 --> c5
  c2 --> c7
  c5 --> c7
  classDef done fill:#d4edda,stroke:#28a745,color:#155724
  class c1,c2,c3 done
```

Changes 2 and 3 can be built at the same time, and change 6 alongside 4 and 5.

| Change | Exit scenario | Feature file | Criteria | Depends on |
| --- | --- | --- | --- | --- |
| `openspec-only-1-remove-ai-dlc` | Every seeded broken link is a finding at its file and line (existing) | `trace_check` | none, a removal | none |
| `openspec-only-2-no-git` | An override whose code has changed is reported, and both verdicts show (existing, reworded for the fingerprint) | `judge_check` | none, a removal | 1 |
| `openspec-only-3-main-specs` | Every broken ID and every gap in the main specs is a finding at its file and line | `spec_lint` | [SC1](proposal.md#sc1), [SC4](proposal.md#sc4), [SC5](proposal.md#sc5), [SC6](proposal.md#sc6), [SC8](proposal.md#sc8) | 1 |
| `openspec-only-4-open-changes` | Archiving a finished change leaves the findings the same | `open_changes` | [SC2](proposal.md#sc2), [SC5](proposal.md#sc5), [SC8](proposal.md#sc8) | 3 |
| `openspec-only-5-bdd-scenarios` | Every spec scenario and BDD scenario without its match is a finding | `spec_lint` | [SC9](proposal.md#sc9) | 4 |
| `openspec-only-6-judge-scenarios` | Code that meets the SHALL statement and breaks a scenario is reported | `judge_check` | [SC3](proposal.md#sc3) | 3 |
| `openspec-only-7-lint-itself` | The lint step passes on this repository and fails on a copy with a broken ID | `spec_lint` | [SC10](proposal.md#sc10) | 2, 5 |

What each one delivers, and what a fresh session reads first besides this index, the proposal and the architecture.
Source paths are below `packages/earnest/`.

| Change | Delivers | Read first |
| --- | --- | --- |
| 1 | The plan, the stage, intent and task options, the three approval checks and `earnest calibrate` are gone ([D12](design/architecture.md#d12)), with their tests, fixtures, demo and skill pages. `impact.py` becomes `evidence.py`. The ID rule is in `openspec/config.yaml` and pytest-bdd accepts ID tags, so every change from here on writes IDs in its specs and `.feature` files. | `src/earnest/cli.py`, `plan.py`, `impact.py`, `reporter.py`, `tests/conftest.py` |
| 2 | The folder walk that leaves out nested projects and generated folders, the override with a fingerprint, the evidence copy without Git ([D6](design/architecture.md#d6), [D9](design/architecture.md#d9), [D10](design/architecture.md#d10)). `git.py` is gone. | `src/earnest/git.py`, `adapters/__init__.py`, `judge/__init__.py`, `evidence.py` |
| 3 | `specs.py` reads requirements and scenarios from the main specs, with the new IDs and the next free number ([D1](design/architecture.md#d1), [D11](design/architecture.md#d11)). The other item types, `ears.py` and `adapters/markdown.py` are gone. The judge reads the SHALL statement. The fixtures hold `openspec/`. | `src/earnest/index.py`, `structural.py`, `ears.py`, `adapters/markdown.py`, `tests/fixtures/` |
| 4 | Deltas laid over the main specs, notes for unfinished work, the revision check, and the errors for a dropped ID and for two changes on one requirement ([D4](design/architecture.md#d4), [D5](design/architecture.md#d5)) | `src/earnest/specs.py`, `structural.py`, `reporter.py` |
| 5 | Spec scenarios and BDD scenarios matched one to one, in main specs and open changes ([D2](design/architecture.md#d2), [D8](design/architecture.md#d8)) | `src/earnest/adapters/gherkin.py` as it was before change 3 deleted it (in Git's history), `index.py`, `structural.py` |
| 6 | One question for the statement and all its scenarios ([D7](design/architecture.md#d7)) | `src/earnest/judge/`, `tests/features/judge_check.feature` |
| 7 | The lint step in the Makefile, the pre-commit hook and CI ([D3](design/architecture.md#d3)). earnest's own code and tests carry the IDs of its specs. `README.md`, `CLAUDE.md` and the `verify-earnest` skill describe OpenSpec alone. | `Makefile`, `.pre-commit-config.yaml` and `.github/workflows/ci.yml` at the top level, `openspec/specs/` |

Of the 21 BDD scenarios in the three feature files that stay, change 1 deletes two: the judge without a calibration, and
the plan after an evidence run. Change 3 replaces one, the requirement that is not an EARS sentence. A change that
alters what one of the others expects also writes its spec scenario, and change 7 writes the ones still missing.
