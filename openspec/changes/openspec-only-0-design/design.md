# Design

earnest reads requirements and scenarios from the OpenSpec main specs, lays each open change's deltas over them, and
checks the result against the IDs in tests and BDD scenarios. Code carries no ID: a requirement's code is the lines its
tests run ([D17](design/architecture.md#d17)). It checks the coverage and completeness of code and
tests against the requirements only ([D16](design/architecture.md#d16)). `earnest lint` reads the files only. `earnest check`
runs the lint step, then one test run with per-test coverage, then the judge, then the mutation evidence, and asks the
model only where text, code or tests changed. Everything that reads AI-DLC records is removed.

Revised on 2026-12-07 (user decision): earnest never tags code. A requirement's code is the lines that its tests run, from
per-test coverage, which restores the decision of PR #41 ([D17](design/architecture.md#d17)). Change 9 becomes
`openspec-only-9-code-from-coverage` and comes before changes 5 to 8.

Revised on 2026-12-05 after the review of change 4: IDs lose the revision, `earnest lint` and `earnest check` are two
commands, the judge is part of `earnest check` and finds changed text itself, and the rule against two open changes on
one requirement is dropped, because earnest does not judge how changes depend on each other. The user made these
decisions the same day.

Revised on 2026-12-06 at the Layer review of change 4 (user decision): the judge calls the spec reader for old spec text,
the prompt of the change question lives in `judge/change.txt` and the comparison with the record entry in
`judge/change.py` (the build put the question itself in `judge/__init__.py`), a changed text with an unchanged verdict still
gets a new judgement when code or tests changed, the one Git call is a batched `git cat-file --batch` in `specs.py`, and
the assessment record is committed to the repository.

Revised again on 2026-12-05: the old text of an edited spec comes from Git, and the record keeps no spec text. The
record keeps the judged code and test regions and, per requirement, the commit of the spec it judged. The user decided
this the same day.

## Design files

| File | Question it answers | Status |
| --- | --- | --- |
| [proposal.md](proposal.md) | Why, for whom, and how success is measured | approved (user, 2026-12-02); Git, calibration, two criteria that only proved an absence removed and the ID form changed at the user's request the same day; revised 2026-12-05; revised 2026-12-07 (user decision, no code tags); review pending |
| [design/architecture.md](design/architecture.md) | Which parts there are, what each one does and how data flows | approved (user, 2026-12-02), with calibration removed; revised 2026-12-05; revised 2026-12-07 (user decision, no code tags); review pending |
| [design/structure.md](design/structure.md) | Where the code lives | approved (user, 2026-12-02); revised 2026-12-05; revised 2026-12-07 (user decision, no code tags); review pending |
| [Change sequence](#change-sequence) | Which build changes there are, and in what order | approved (user, 2026-12-02); revised 2026-12-05; revised 2026-12-07 (user decision, no code tags); review pending |

## Key decisions

- earnest reads the spec files itself: [D1](design/architecture.md#d1).
- A scenario's ID is the same text in the spec and in the `.feature` file: [D2](design/architecture.md#d2).
- `earnest lint` is the linter, and `earnest check` runs it, the tests, the judge and the mutation evidence:
  [D3](design/architecture.md#d3).
- Work that an unfinished change has yet to do is pending, not an error: [D4](design/architecture.md#d4).
- Changed text keeps its ID, and `earnest check` finds the change itself: [D5](design/architecture.md#d5).
- A folder with its own `openspec/` is a separate project: [D6](design/architecture.md#d6).
- earnest runs without Git, and reads only the old text of an edited spec from it: [D9](design/architecture.md#d9).
- An ID is the project name, the kind and a counter: [D11](design/architecture.md#d11).
- A judge override names a fingerprint of the code: [D10](design/architecture.md#d10).
- `earnest calibrate` is removed: [D12](design/architecture.md#d12).
- `earnest check` asks the model only when text, code or tests changed: [D13](design/architecture.md#d13).
- Changed text first gets one small question: does it alter what the requirement demands? [D14](design/architecture.md#d14).
- The record keeps the judged code and test regions and, per requirement, the commit of the spec it judged, and no spec
  text: [D15](design/architecture.md#d15).
- earnest checks coverage and completeness against requirements only: [D16](design/architecture.md#d16).
- Code carries no tag; a requirement's code is the lines its tests run, from per-test coverage:
  [D17](design/architecture.md#d17).

## Change sequence

Each build change leaves earnest working and all its BDD scenarios passing. It is done when its exit scenario passes.
Changes 1 and 2 mostly remove things, so their exit scenarios are existing ones that have to keep working.

```mermaid
flowchart LR
  c1["1 remove-ai-dlc"]
  c2["2 no-git"]
  c3["3 main-specs"]
  c4["4 lint-and-check"]
  c5["5 open-changes"]
  c6["6 bdd-scenarios"]
  c7["7 judge-scenarios"]
  c8["8 lint-itself"]
  c9["9 code-from-coverage"]
  c1 --> c2
  c1 --> c3
  c3 --> c4
  c4 --> c9
  c9 --> c5
  c9 --> c7
  c9 --> c8
  c5 --> c6
  c2 --> c8
  c6 --> c8
  classDef done fill:#d4edda,stroke:#28a745,color:#155724
  class c1,c2,c3,c4 done
```

Changes 2 and 3 can be built at the same time, and change 7 alongside 5 and 6.

Change 9 comes next, after change 4. The user decided on 2026-12-07 that code carries no tag
([D17](design/architecture.md#d17)), and change 9 ships in the pull request that re-lands PR #44, before changes 5 to 8.
It blocks these changes, because each one builds on how a requirement finds its code:

- 5: its pending rule for a requirement that lacks code becomes a finding of `earnest check`, not of `earnest lint`.
- 6: through change 5.
- 7: the judge reads the code regions that the test run gives.
- 8: earnest's own tests carry the IDs of its specs, and its code carries none.

It alters these changes:

- 5: the proposal on branch `openspec-only-5-open-changes` is revised. Its `Depends on:` line names change 9. Its pending
  rule splits: a missing test stays a finding of `earnest lint`, and a requirement whose tests run no code is a pending
  finding of `earnest check`. Its link to the `spec-lint` requirement "A requirement needs code and a unit test" follows
  the heading that change 9 gives that requirement.
- 6: the BDD scenarios of a requirement's scenarios join its tests, so the code they run joins its code regions.
- 7: its exit scenario's code is the code that the tests run, with no tag.
- 8: only earnest's tests carry IDs; `README.md`, `CLAUDE.md` and the `verify-earnest` skill say that code carries none.

Reporting code that no test runs, and code left behind when a scenario is removed, the hardening that change 9 held
before, is now a [future direction](proposal.md#future-directions).

| Change | Exit scenario | Feature file | Criteria | Depends on |
| --- | --- | --- | --- | --- |
| `openspec-only-1-remove-ai-dlc` | Every seeded broken link is a finding at its file and line (existing) | `trace_check` | none, a removal | none |
| `openspec-only-2-no-git` | An override whose code has changed is reported, and both verdicts show (existing, reworded for the fingerprint) | `judge_check` | none, a removal | 1 |
| `openspec-only-3-main-specs` | Every broken ID and every gap in the main specs is a finding at its file and line | `spec_lint` | [SC1](proposal.md#sc1), [SC4](proposal.md#sc4), [SC5](proposal.md#sc5), [SC6](proposal.md#sc6), [SC8](proposal.md#sc8) | 1 |
| `openspec-only-4-lint-and-check` | A reworded requirement keeps its verdict, and a requirement whose demand changed is judged again | `judge_check` | [SC10](proposal.md#sc10), [SC11](proposal.md#sc11) | 3 |
| `openspec-only-5-open-changes` | Archiving a finished change leaves the findings the same | `open_changes` | [SC2](proposal.md#sc2), [SC5](proposal.md#sc5) | 9 |
| `openspec-only-6-bdd-scenarios` | Every spec scenario and BDD scenario without its match is a finding | `spec_lint` | [SC9](proposal.md#sc9) | 5 |
| `openspec-only-7-judge-scenarios` | Code that meets the SHALL statement and breaks a scenario is reported | `judge_check` | [SC3](proposal.md#sc3) | 9 |
| `openspec-only-8-lint-itself` | `earnest lint` passes on this repository and fails on a copy with a broken ID | `spec_lint` | [SC10](proposal.md#sc10) | 2, 6, 9 |
| `openspec-only-9-code-from-coverage` | The code that a requirement's tests run is judged and broken | `evidence_check` | [SC1](proposal.md#sc1), [SC4](proposal.md#sc4) | 4 |

What each one delivers, and what a fresh session reads first besides this index, the proposal and the architecture.
Source paths are below `packages/earnest/`.

| Change | Delivers | Read first |
| --- | --- | --- |
| 1 | The plan, the stage, intent and task options, the three approval checks and `earnest calibrate` are gone ([D12](design/architecture.md#d12)), with their tests, fixtures, demo and skill pages. `impact.py` becomes `evidence.py`. The ID rule is in `openspec/config.yaml` and pytest-bdd accepts ID tags, so every change from here on writes IDs in its specs and `.feature` files. | `src/earnest/cli.py`, `plan.py`, `impact.py`, `reporter.py`, `tests/conftest.py` |
| 2 | The folder walk that leaves out nested projects and generated folders, the override with a fingerprint, the evidence copy without Git ([D6](design/architecture.md#d6), [D9](design/architecture.md#d9), [D10](design/architecture.md#d10)). `git.py` is gone. | `src/earnest/git.py`, `adapters/__init__.py`, `judge/__init__.py`, `evidence.py` |
| 3 | `specs.py` reads requirements and scenarios from the main specs, with the new IDs and the next free number ([D1](design/architecture.md#d1), [D11](design/architecture.md#d11)). The other item types, `ears.py` and `adapters/markdown.py` are gone. The judge reads the SHALL statement. The fixtures hold `openspec/`. | `src/earnest/index.py`, `structural.py`, `ears.py`, `adapters/markdown.py`, `tests/fixtures/` |
| 4 | IDs without the revision ([D11](design/architecture.md#d11)): the ID grammar, the tags and overrides, and every `~N` in code, tests, fixtures, docs, `openspec/specs/` and the ID rule in `openspec/config.yaml`. `earnest lint` for the ID checks, and `earnest check` for the lint step, the judge and the evidence, without `--judge`, and the evidence always runs ([D3](design/architecture.md#d3)). Change 4 edits only the ID rule in `openspec/config.yaml`, to drop `~N`. The judge asks only when text, code or tests changed, and asks first whether changed text alters what the requirement demands ([D5](design/architecture.md#d5), [D13](design/architecture.md#d13), [D14](design/architecture.md#d14), [D15](design/architecture.md#d15)) | `src/earnest/cli.py`, `index.py`, `judge/__init__.py`, `reporter.py`, `openspec/config.yaml` |
| 5 | Deltas laid over the main specs, the pending level of open work in an unfinished change ([D4](design/architecture.md#d4)), and the lint errors for a dropped ID and for a REMOVED delta that names a requirement the main spec does not hold. A requirement whose tests run no code is a pending finding of `earnest check` in an unfinished change | `src/earnest/specs.py`, `structural.py`, `reporter.py` |
| 6 | Spec scenarios and BDD scenarios matched one to one, in main specs and open changes ([D2](design/architecture.md#d2), [D8](design/architecture.md#d8)). The BDD scenarios of a requirement's scenarios join its tests, so the code they run joins its code regions ([D17](design/architecture.md#d17)) | `src/earnest/adapters/gherkin.py` as it was before change 3 deleted it (in Git's history), `index.py`, `structural.py`, `evidence.py` |
| 7 | One question for the statement and all its scenarios ([D7](design/architecture.md#d7)), about the code regions that the test run gives ([D17](design/architecture.md#d17)) | `src/earnest/judge/`, `tests/features/judge_check.feature` |
| 8 | `earnest lint` in the Makefile, the pre-commit hook and CI ([D3](design/architecture.md#d3)). earnest's own tests carry the IDs of its specs, and its code carries none ([D17](design/architecture.md#d17)). `README.md`, `CLAUDE.md` and the `verify-earnest` skill describe OpenSpec alone. | `Makefile`, `.pre-commit-config.yaml` and `.github/workflows/ci.yml` at the top level, `openspec/specs/` |
| 9 | No tag in code ([D17](design/architecture.md#d17)). `earnest check` runs the tests once in the temporary copy with per-test coverage, turns the coverage into each requirement's code regions, and gives them to the judge and to mutmut. `earnest lint` checks that a requirement has the tests it needs, and `earnest check` reports a requirement whose tests run no code. The `impl` tag type, its `Needs:` entry and its hint are gone. Every `[impl->...]` leaves the code, tests, fixtures, `README.md` and `CLAUDE.md`, and the `verify-earnest` skill's `features/judge.md` gives the new run order. The main specs that name tagged code (`spec-lint`, `judge-check`, `evidence-check`) are reworded, each `Override:` line gets its new fingerprint, and the saved verdicts are judged again | `src/earnest/evidence.py`, `index.py`, `structural.py`, `specs.py`, `judge/__init__.py`, `judge/change.py`, `cli.py`, `tests/features/evidence_check.feature`; `src/earnest/impact.py` at commit `59fe03a` (in Git's history: `take_map`, `read_map`); decisions 2 and 8, Task 12 and the known costs in `/docs/superpowers/plans/2026-11-27-openspec-package.md` |

Of the 21 BDD scenarios in the three feature files that stay, change 1 deletes two: the judge without a calibration, and
the plan after an evidence run. Change 3 replaces one, the requirement that is not an EARS sentence. A change that
alters what one of the others expects also writes its spec scenario, and change 8 writes the ones still missing.
