# Proposal

Part of [openspec-only-0-design](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design.md), as change 4 of its
[Change sequence](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design.md#change-sequence).

Depends on: openspec-only-3-main-specs

## Why

Today one command does two jobs. `earnest check` alone is the linter, and `--judge` and `--evidence` add the slow parts. A
person who wants the judgement has to remember the options. The judge also asks the model again after each change to a
statement, also after a typo fix. And each change to a statement makes the author raise a revision and edit every tag that
names it. After this change `earnest lint` reads the files only and fits a pre-commit hook. `earnest check` gives the full
answer, and it asks the model only about what changed.

## What Changes

- **BREAKING**: IDs lose the revision. `earnest-req-12~1` becomes `earnest-req-12`, in ID lines, tags and overrides. Each
  requirement and scenario keeps its number
  ([D5](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d5),
  [D11](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d11)).
- **BREAKING**: the two requirements that exist only for the revision are removed, with their scenarios:
  [earnest-req-12](specs/spec-lint/spec.md#requirement-tags-name-the-current-revision) and
  [earnest-req-3](specs/judge-check/spec.md#requirement-an-override-holds-for-one-revision). Their numbers stay retired.
- `earnest lint` is new. It runs the checks that need the files only: the IDs, the form of each requirement, and the tags
  in code and tests. It needs no model and no test run, and it writes no file
  ([D3](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d3)).
- **BREAKING**: `earnest check` runs the lint step, then the judge, then the evidence, each time. The `--judge` and
  `--evidence` options are removed. `earnest check` needs the model that `EARNEST_JUDGE` names, and exits with code 2 and
  says what to set when it has none. Exit codes stay: 1 for an error finding, 2 when the command cannot run.
- `earnest check` keeps the saved verdicts of a requirement whose text, code and tests are the ones it last judged, and
  asks the model nothing about it. The text of a requirement is its SHALL statement and the steps of its scenarios.
  Changed code or tests are judged again ([D13](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d13)),
  and that question sends the current statement and the diff of each changed region since the last verdict.
- When the text of a requirement changed, `earnest check` first asks the model one small question with only the old and
  the new statement and scenario steps: does the change alter what the requirement demands? No: the verdicts stay.
  Yes: the judge judges the requirement again in full. It asks whether the code does,
  and whether the tests check, what the new statement demands, with the full code and test regions
  ([D14](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d14)).
- The old statement and scenario steps come from Git. Per requirement, the assessment record keeps a commit whose spec
  holds the text it last judged, and the digest of that text, and no spec text. earnest reads the old text with
  `git show <commit>:<spec path>` ([D9](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d9), [D15](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d15)). When the record has no commit for a requirement, as
  in a record from an earlier release, or Git cannot give the file at that commit, the requirement is judged in full.
- **BREAKING**: the assessment record keeps the text of each code and test region that it judged, and earnest makes the
  diff from that text. earnest reads no code or test from Git. For a region with no text in the record, the question
  sends the full current region, as today.

## Who it is for

The repo maintainer, the coding agent and the CI pipeline, as the
[design change](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#who-it-is-for) defines them.

## Success criteria

This change serves these criteria of the design change:

- [SC10](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#sc10), for the command: `earnest lint` runs the ID checks of
  the main specs without a model or a test run, and fails when it finds a problem.
- [SC11](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#sc11), for statements edited in a main spec.

## Scope

- The ID grammar without the revision, in specs, tags and overrides, and in every ID of this repository's specs, code,
  tests, fixtures and guidance.
- The ID rule in `openspec/config.yaml`, which drops `~N`. No other rule in that file changes.
- The `earnest lint` and `earnest check` commands and their exit codes.
- Change detection for the SHALL statement and the scenario steps of a requirement in the main specs, with the old text
  from Git.
- The record entry that keeps, per requirement, the commit and the digest of the judged text, and the judged code and
  test regions.
- The diff of changed code and tests in the judge's questions.

## Future directions

Change 5 reads the deltas of open changes. For a requirement in an open change it takes the old text from the main
spec, as [D14](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d14) says. Change 7 gives the scenarios to
the judge's own questions. Change 8 runs `earnest lint` in this repository's Makefile, pre-commit
hook and CI.

## Decisions for review

The design does not settle these choices. The owner has decided these: the text that change detection compares, what the
change question sends, a reworded statement with changed code, spec text from Git, the judged regions in the record, a
revision in an ID, and the scenario without --judge. The owner has accepted the other five.

### Choice: the text that change detection compares

Decided by the owner, 2026-12-05. Change detection compares the SHALL statement and the steps of the scenarios of each
requirement. A changed statement, a changed step or an added scenario makes a changed requirement, and it gets the change
question first
([earnest-req-27](specs/judge-check/spec.md#requirement-a-changed-requirement-first-gets-the-change-question)). A removed
scenario only makes the requirement ask for less: earnest asks no model and keeps the verdicts.
The judge's own questions read the statement only, until change 7 gives them the scenarios.

Decided by the owner, 2026-12-05: a removed scenario asks no model; line coverage, a later change, finds the code left
behind.

### Choice: what the change question sends

Decided by the owner, 2026-12-05. The change question sends only the old and the new statement and the old and the new
scenario steps of the one requirement. When the model answers that the demand changed, earnest judges the requirement
again in full
([earnest-req-29](specs/judge-check/spec.md#requirement-a-requirement-whose-demand-changed-is-judged-again-in-full)): it
asks whether the code does what the new statement says, and whether the tests check that new demand, with the full code
and test regions. The judge's questions about the code and tests still send the statement only, as
[earnest-req-16](specs/judge-check/spec.md#requirement-the-judge-reads-the-shall-statement) says. The scenarios
[earnest-scn-39](specs/judge-check/spec.md#scenario-a-reworded-requirement-keeps-its-verdict-and-a-requirement-whose-demand-changed-is-judged-again),
[earnest-scn-41](specs/judge-check/spec.md#scenario-a-requirement-whose-scenario-changed-gets-the-change-question-first)
and
[earnest-scn-43](specs/judge-check/spec.md#scenario-a-requirement-whose-demand-changed-is-judged-against-its-new-statement-with-its-full-code-and-tests)
show this.

### Choice: a reworded statement with changed code

Decided by the owner, 2026-12-05. When the code or tests of a requirement changed since its last verdict, the judge asks
about them again, also when the change question answers "no". That question sends the current statement and the diff of
each changed region since the last verdict
([earnest-req-28](specs/judge-check/spec.md#requirement-changed-code-or-tests-are-judged-again-from-their-diff)). The
saved verdicts stay only when code and tests are unchanged. The design's flow chart does not show this case.

### Choice: spec text comes from Git

Decided by the owner, 2026-12-05: spec text comes from Git. The specs are versioned in Git. earnest reads the old
statement and scenario steps of a requirement from Git, and the record keeps no spec text ([D9](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d9),
[D15](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d15), [earnest-req-30](specs/judge-check/spec.md#requirement-the-old-text-of-a-requirement-comes-from-git)).

Inferred, for review: the mechanism and the fallback.

- Per requirement, the record keeps a commit whose spec holds the text it last judged, and the digest of that text. A
  commit id and a digest are not spec text. The judge's cache entries already keep the digest of the statement; it
  grows to cover the scenario steps.
- earnest finds an unchanged requirement by its digest alone, with no call to Git.
- For a changed requirement, earnest reads the old text with `git show <commit>:<spec path>`, where the spec path is the
  main spec that holds the requirement now, and finds the requirement by its ID. It uses that text only when its digest
  is the recorded one.
- Each run moves the commit to the current commit when that commit's spec holds the judged text. A run that judges an
  uncommitted spec keeps the earlier commit only while it holds the judged text, else none. So an edit, a check, a
  commit and a second edit still get the change question.
- When the record has no commit, or there is no Git repository, the commit is gone (shallow clone, rewritten history),
  the file is missing at that commit or the digest differs, earnest judges the requirement in full, as for a record
  from an earlier release
  ([earnest-scn-40](specs/judge-check/spec.md#scenario-a-requirement-whose-old-text-git-cannot-give-is-judged-in-full)). This also holds for a
  requirement whose only change is a removed scenario.

### Choice: the record keeps the judged regions

Decided by the owner, 2026-12-05. To make the diff, earnest needs the old code. The assessment record keeps the text of
each code and test region that it judged
([earnest-req-28](specs/judge-check/spec.md#requirement-changed-code-or-tests-are-judged-again-from-their-diff)). earnest uses Git for specs
only, and never diffs code or tests through Git. The record grows by that text. For a region with no text in the
record, as in a record from an earlier release, the question sends the full current region.

### Choice: two requirements are removed

[earnest-req-12](specs/spec-lint/spec.md#requirement-tags-name-the-current-revision), with its scenario
[earnest-scn-16](/openspec/changes/archive/2026-12-04-openspec-only-3-main-specs/specs/spec-lint/spec.md#scenario-code-and-a-test-at-an-older-revision-are-findings),
and [earnest-req-3](specs/judge-check/spec.md#requirement-an-override-holds-for-one-revision), with its scenario
[earnest-scn-5](/openspec/changes/archive/2026-12-03-openspec-only-1-remove-ai-dlc/specs/judge-check/spec.md#scenario-after-the-change-commit-an-override-at-the-old-revision-expires),
check only the revision. Accepted by the owner, 2026-12-05. They go under REMOVED, and their numbers stay retired. Every other
requirement and scenario keeps its number.

### Choice: which commands the file-only scenarios run

Accepted by the owner, 2026-12-05. `earnest check` now needs a model and runs the tests. Every existing scenario that expects the findings of the files alone,
in `trace-check`, `spec-lint` and the scenario
[earnest-scn-7](specs/evidence-check/spec.md#scenario-an-edit-under-an-evidenced-requirement-drops-it-below-evidenced-until-the-evidence-check-reruns),
runs `earnest lint`. The statements of the requirements name `earnest lint`, or both commands where both do the same.

### Choice: a revision in an ID gets its own finding

Decided by the owner, 2026-12-05: dropped; no migration finding for a leftover `~N`.

### Choice: where the new requirements live

Accepted by the owner, 2026-12-05. `earnest lint` lives in `spec-lint`. The order of `earnest check`, the change
detection and the old text from Git live in `judge-check`. No new capability is added.

### Choice: the scenario without --judge runs earnest lint

The scenario [earnest-scn-4](specs/judge-check/spec.md#scenario-without---judge-the-check-asks-no-model), "Without
--judge the check asks no model", stays under
[earnest-req-2](specs/judge-check/spec.md#requirement-unsatisfied-verdicts-are-findings) and runs `earnest lint`: the
check without the judge. It keeps its title, because OpenSpec 2.2.0 matches scenarios by title and refuses a MODIFIED
block that drops or renames one. Decided by the owner, 2026-12-05: accepted. A hand edit of the main spec after the archive
fixes the title. The new scenario
[earnest-scn-32](specs/spec-lint/spec.md#scenario-earnest-lint-runs-without-a-model-and-leaves-the-record-as-it-was)
shows that `earnest lint` runs with no model set and writes no record.

### Choice: the judge scenario counts the findings of the lint step and the judge

Accepted by the owner, 2026-12-05. `earnest check` also runs the evidence now. The scenario
[earnest-scn-3](specs/judge-check/spec.md#scenario-against-the-stub-model-the-judge-check-reports-its-findings) counts
the findings of the lint step and the judge, so the evidence on its repository leaves it true.

### Choice: the number 34 is not used

Accepted by the owner, 2026-12-05. `earnest-scn-34` is the example in the ID rule of `openspec/config.yaml` and in the design. The new scenarios skip it so
that a search for it finds no real scenario.

## Exit scenario

Specs approved (user, 2026-12-05)

"A reworded requirement keeps its verdict, and a requirement whose demand changed is judged again", in the capability
`judge-check`, ID
[earnest-scn-39](specs/judge-check/spec.md#scenario-a-reworded-requirement-keeps-its-verdict-and-a-requirement-whose-demand-changed-is-judged-again).
From `packages/earnest`:

```bash
uv run pytest tests/steps/test_judge_check.py -k a_reworded_requirement_keeps_its_verdict
```

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `spec-lint`: the ID checks run as `earnest lint`, IDs have no revision
- `trace-check`: the link checks run as `earnest lint`
- `judge-check`: `earnest check` runs the lint step, the judge and the evidence; the judge asks only about what changed,
  and asks first whether a changed statement or scenario alters what the requirement demands, with the old text from
  Git; overrides hold by fingerprint alone
- `evidence-check`: the evidence runs in each `earnest check`

## Impact

- **Code**: in `packages/earnest/src/earnest/`, `index.py` and `specs.py` read IDs without the revision. `cli.py` gets the
  `lint` command and loses the two options. `judge/` gets the change question, reads the old spec text with `git show`, sends
  the diff of changed regions, and keeps the judged regions and, per requirement, the commit and the digest of the
  judged text. `reporter.py` writes them into the record, and the record version rises.
- **Tests**: every feature file, step file, test and fixture that writes `~N`. The BDD scenarios that run
  `earnest check --judge` or `--evidence` run `earnest check`, and the file-only ones run `earnest lint`. `conftest.py`
  copies a fixture without Git, so the scenarios that read old spec text from Git need a fixture with a Git repository
  and a commit.
- **Specs and rules**: every ID in `openspec/specs/` loses `~N` through this change's deltas. The build edits the ID rule
  in `openspec/config.yaml` to drop the revision, and no other rule. Until then, `openspec instructions specs` still gives
  the old form; this change's deltas follow the new one.
- **Guidance**: `README.md`, `CLAUDE.md` and the `verify-earnest` skill show IDs without `~N`, and `earnest lint` beside
  `earnest check`.
- **Users**: each ID, tag and override in a project loses its `~N`. Tags are part of the fingerprinted text, so each
  override needs a new fingerprint. Saved answers belong to the old IDs and the old prompt, so the first `earnest check`
  after the upgrade asks every question again, which costs money with a real model. A CI job that ran `earnest check` as
  the linter runs `earnest lint`.
- **This repository**: its own code and tests get their tags in change 8. No hook or CI step runs `earnest lint` before
  that.
