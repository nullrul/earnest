# Tasks

Paths are below `packages/earnest/` unless they start at the repository root. [design.md](design.md) says what each file
gets and loses. Run each `uv run` command from `packages/earnest`.

Order: group 1 runs first and alone, and stops after 1.1 for the owner. In group 1, tasks 1.4 to 1.7 run in parallel
after 1.3, because each owns one feature file and its step file. Groups 2 and 3 then run in parallel: they share no
file. The scenario check of 3.3 runs when 2.1 is green, because the scenarios read `index.py` and `specs.py`. Group 4
starts when groups 2 and 3 are done. Groups 5 and 6 run last.

## 1. IDs without the revision, and the scenarios

The ID grammar comes first: `tests/conftest.py` takes a tag as an ID only in its present form, so the new scenario tags
need the new grammar.

- [x] 1.1 Unit, bulk edit step (a): in `tests/unit/test_index.py`, write the grammar without the revision
  ([C1](design.md#c1)): `shop-req-12` and `[impl->shop-req-12]` are well formed, and an ID or tag with a leftover `~1`
  is a near-miss whose message shows the form. Remove each `~N` in that file and the tests of the `outdated` and
  `predated` statuses. See the new tests fail, then change the grammar: `_ID`, `_MARKS`, `_FORM`, the near-miss advice
  and `Id` in `src/earnest/index.py`, with the resolution by revision and the `outdated` and `predated` statuses, and
  `_ID_TAG` in `tests/conftest.py`. Remove each `~N` in one fixture spec, `tests/fixtures/seeded-change/openspec/specs/lockout/spec.md`.
  Check with `uv run pytest tests/unit/test_index.py`. Then stop, show the owner the diff of these four files, and wait.
  The rest of the suite stays red until 1.2 is done
- [x] 1.2 Bulk edit step (b) (needs user approval): remove `~N` from the other 38 files below `tests/` that hold it
  (fixtures with their overrides and saved verdicts, feature files, step files, integration and unit tests), from the
  overrides in `src/earnest/specs.py`, from `/README.md`, `/CLAUDE.md` and `/.claude/skills/verify-earnest/`, and from the
  ID rule in `/openspec/config.yaml`, the one rule there that changes. Remove what exists for the revision alone: the
  `outdated` and `predated` findings in `structural.py`, `expired` in `judge/__init__.py`,
  the rules `outdated`, `predated` and `override-expired` in `reporter.py`, their unit tests, and the scenarios of
  [earnest-scn-16](/openspec/changes/archive/2026-12-04-openspec-only-3-main-specs/specs/spec-lint/spec.md#scenario-code-and-a-test-at-an-older-revision-are-findings)
  and
  [earnest-scn-5](/openspec/changes/archive/2026-12-03-openspec-only-1-remove-ai-dlc/specs/judge-check/spec.md#scenario-after-the-change-commit-an-override-at-the-old-revision-expires)
  with their steps. Check that
  `rtk proxy grep -rnE '(req|scn)-[0-9]+~[0-9]+' --exclude-dir=__pycache__ packages/earnest README.md CLAUDE.md .claude/skills/verify-earnest openspec/config.yaml`
  from the repository root finds only the unit tests in `tests/unit/` that give a leftover `~N` as a near-miss, and that
  `make lint` and `make test` pass
- [x] 1.3 Unit: in `tests/unit/test_conftest.py`, `commit_all` (new) puts a fixture copy in a new Git repository with
  one commit, a fixed author, no global Git configuration and a clean work tree ([C10](design.md#c10)). See it fail, then
  write `commit_all` and the step that runs `earnest lint` (new) in `tests/conftest.py`. Check with
  `uv run pytest tests/unit/test_conftest.py`
- [x] 1.4 Behaviour: in `tests/features/spec_lint.feature` and `tests/steps/test_spec_lint.py`,
  [earnest-scn-12](specs/spec-lint/spec.md#scenario-a-project-whose-specs-code-and-tests-agree-has-no-findings),
  [earnest-scn-13](specs/spec-lint/spec.md#scenario-every-broken-id-and-every-gap-in-the-main-specs-is-a-finding-at-its-file-and-line),
  [earnest-scn-14](specs/spec-lint/spec.md#scenario-the-finding-for-a-missing-id-gives-the-id-to-write),
  [earnest-scn-15](specs/spec-lint/spec.md#scenario-a-needs-line-sets-what-a-requirement-needs),
  [earnest-scn-17](specs/spec-lint/spec.md#scenario-a-requirement-without-a-statement-or-a-scenario-is-a-finding),
  [earnest-scn-18](specs/spec-lint/spec.md#scenario-a-folder-without-specs-or-changes-cannot-be-checked) and
  [earnest-scn-19](specs/spec-lint/spec.md#scenario-one-open-change-is-enough-for-the-check-to-run) run `earnest lint`,
  and the new
  [earnest-scn-32](specs/spec-lint/spec.md#scenario-earnest-lint-runs-without-a-model-and-leaves-the-record-as-it-was)
  is written. Each untagged scenario that reads the files alone runs `earnest lint`. Run
  `uv run pytest tests/steps/test_spec_lint.py` and see each fail because earnest has no `lint` command
- [x] 1.5 Behaviour: in `tests/features/trace_check.feature` and `tests/steps/test_trace_check.py`,
  [earnest-scn-1](specs/trace-check/spec.md#scenario-every-seeded-broken-link-is-a-finding-at-its-file-and-line),
  [earnest-scn-2](specs/trace-check/spec.md#scenario-an-error-level-finding-fails-the-check),
  [earnest-scn-11](specs/trace-check/spec.md#scenario-generated-folders-and-nested-projects-add-no-findings),
  [earnest-scn-20](specs/trace-check/spec.md#scenario-every-finding-names-the-change-that-fixes-it) and each untagged
  scenario run `earnest lint`. Run `uv run pytest tests/steps/test_trace_check.py` and see each fail because earnest has
  no `lint` command
- [x] 1.6 Behaviour: in `tests/features/evidence_check.feature` and `tests/steps/test_evidence_check.py`,
  [earnest-scn-6](specs/evidence-check/spec.md#scenario-against-the-stub-model-the-evidence-check-reports-a-surviving-mutant-in-a-tagged-region)
  and the untagged scenarios run `earnest check`, and the second run of
  [earnest-scn-7](specs/evidence-check/spec.md#scenario-an-edit-under-an-evidenced-requirement-drops-it-below-evidenced-until-the-evidence-check-reruns)
  runs `earnest lint`. The scenario "Without --evidence the check runs no test and no mutant" and the `--evidence` step
  go. Run `uv run pytest tests/steps/test_evidence_check.py` and see the scenarios fail because `earnest check` runs no
  evidence yet and earnest has no `lint` command
- [x] 1.7 Behaviour: in `tests/features/judge_check.feature` and `tests/steps/test_judge_check.py`, the `--judge` steps
  go;
  [earnest-scn-3](specs/judge-check/spec.md#scenario-against-the-stub-model-the-judge-check-reports-its-findings),
  [earnest-scn-8](specs/judge-check/spec.md#scenario-an-override-whose-code-has-changed-is-reported-and-both-verdicts-show),
  [earnest-scn-9](specs/judge-check/spec.md#scenario-an-override-holds-when-its-code-only-moves-within-the-file),
  [earnest-scn-10](specs/judge-check/spec.md#scenario-an-override-with-the-printed-fingerprint-settles-the-finding),
  [earnest-scn-21](specs/judge-check/spec.md#scenario-the-judge-is-asked-about-the-whole-statement),
  [earnest-scn-22](specs/judge-check/spec.md#scenario-a-requirement-without-a-shall-statement-is-reported-and-never-judged)
  and the untagged judge scenarios run `earnest check`, and
  [earnest-scn-4](specs/judge-check/spec.md#scenario-without---judge-the-check-asks-no-model) runs `earnest lint` with
  its title kept. The scenario "The judge cache answers a second run with the same log" goes, because
  [earnest-scn-37](specs/judge-check/spec.md#scenario-an-unchanged-requirement-keeps-its-saved-verdicts) replaces it.
  Write the new
  [earnest-scn-35](specs/judge-check/spec.md#scenario-earnest-check-reports-the-findings-of-the-lint-step-the-judge-and-the-evidence),
  [earnest-scn-36](specs/judge-check/spec.md#scenario-earnest-check-without-a-model-says-what-to-set),
  [earnest-scn-37](specs/judge-check/spec.md#scenario-an-unchanged-requirement-keeps-its-saved-verdicts),
  [earnest-scn-38](specs/judge-check/spec.md#scenario-a-requirement-whose-test-changed-is-judged-again),
  [earnest-scn-39](specs/judge-check/spec.md#scenario-a-reworded-requirement-keeps-its-verdict-and-a-requirement-whose-demand-changed-is-judged-again),
  [earnest-scn-40](specs/judge-check/spec.md#scenario-a-requirement-whose-old-text-git-cannot-give-is-judged-in-full),
  [earnest-scn-41](specs/judge-check/spec.md#scenario-a-requirement-whose-scenario-changed-gets-the-change-question-first),
  [earnest-scn-42](specs/judge-check/spec.md#scenario-a-requirement-whose-code-changed-is-judged-again-from-the-diff)
  and
  [earnest-scn-43](specs/judge-check/spec.md#scenario-a-requirement-whose-demand-changed-is-judged-against-its-new-statement-with-its-full-code-and-tests).
  The model that records each question runs `cli.main(["check"])` with a fake `anthropic` client that answers each
  request by its requirement ID and its kind: "yes" or "no" for a change question, a verdict for the others
  ([C10](design.md#c10)). The change scenarios copy "seeded-change" through `commit_all`. The step of
  [earnest-scn-41](specs/judge-check/spec.md#scenario-a-requirement-whose-scenario-changed-gets-the-change-question-first)
  adds a second scenario under the third requirement before the first run and removes it later. The step of
  [earnest-scn-40](specs/judge-check/spec.md#scenario-a-requirement-whose-old-text-git-cannot-give-is-judged-in-full)
  sets the first entry's commit to null and the second to a commit that the repository does not hold. Run
  `uv run pytest tests/steps/test_judge_check.py` and see each fail for its reason: earnest has no `lint` command,
  `earnest check` asks no model and runs no evidence yet, the judge asks no change question, and a second run asks again

## 2. Spec reader

Runs in parallel with group 3. Owns `src/earnest/index.py`, `src/earnest/specs.py`, `tests/unit/test_index.py` and
`tests/unit/test_specs.py`.

- [x] 2.1 Unit: in `tests/unit/test_index.py` and `tests/unit/test_specs.py`, each requirement's `Item` holds the steps
  of its scenarios: the lines of a scenario's body after its ID line, blank lines left out ([C4](design.md#c4)). See them
  fail, then add the steps to `Item` in `index.py` and fill them in `specs.py`. Check with
  `uv run pytest tests/unit/test_index.py tests/unit/test_specs.py`
- [x] 2.2 Unit: in `tests/unit/test_specs.py`, against Git repositories in `tmp_path`: `head` (new) gives the commit id
  of `HEAD`, and none outside Git; `items_at` (new) gives the items of each pair of commit and spec path through one
  `git cat-file --batch` process, in the order of the pairs. It gives none for a `missing` answer, a commit that is not
  40 or 64 hex digits, a path with a line break, a folder without Git, a failed command and a timeout, and starts no
  process for an empty list of pairs ([C6](design.md#c6)). See them fail, then write `head` and `items_at` in `specs.py`.
  Check with `uv run pytest tests/unit/test_specs.py`
- [x] 2.3 Calibrate the timeout of the two Git processes: time `head` and `items_at` on this repository for every main
  spec at `HEAD` and at the first commit that holds `openspec/specs/`, and set the timeout well above the slowest time.
  Write the measured time and the margin in a comment beside the constant. Check with the timing command and its output

## 3. Commands

Runs in parallel with group 2. Owns `src/earnest/cli.py`, `src/earnest/evidence.py`, `tests/unit/test_cli.py`,
`tests/integration/`, `/README.md`, `/CLAUDE.md` and `/.claude/skills/verify-earnest/`. It edits `src/earnest/reporter.py`
only if the lint report needs it.

- [x] 3.1 Unit: in `tests/unit/test_cli.py`, `earnest lint` reports the trace layer with the evidence levels from the
  record, needs no `EARNEST_JUDGE` and writes no file; `earnest check` loads the model before it reads a file, and
  exits with code 2 and a message that names `EARNEST_JUDGE` when it has none; both exit with code 1 on an error finding
  and 2 in a folder without OpenSpec ([C2](design.md#c2)). See them fail
- [x] 3.2 Integration: `tests/integration/test_check.py`, `test_evidence_check.py` and `test_judge_check.py` run
  `earnest check` or `earnest lint` in place of `--judge` and `--evidence`. See them fail
- [x] 3.3 Write `_read` (new), `_lint` (new) and `_check` in `cli.py` as [C2](design.md#c2) and the diagrams
  [earnest lint](design.md#earnest-lint), [The run cannot start](design.md#the-run-cannot-start) and
  [earnest check](design.md#earnest-check) say, and remove the two options. The docstrings of `evidence.py` name
  `earnest check`. Check with `uv run pytest tests/unit/test_cli.py tests/integration` and `uv run pytest tests/steps`:
  every scenario passes except the ones that 4.5 lists
- [x] 3.4 Docs: `/README.md`, the Architecture section of `/CLAUDE.md` and `/.claude/skills/verify-earnest/` (`SKILL.md`,
  `features/README.md`, `features/check.md`, `features/judge.md`) show `earnest lint` beside `earnest check`, without the
  two options, and say that `earnest check` needs `EARNEST_JUDGE` and runs the evidence each time. Check that each command
  they name runs as written, and run `LINT_FILE=<path> make lint-file` on each changed file

## 4. Judge and record

Starts when groups 2 and 3 are done. Owns `src/earnest/judge/`, `src/earnest/reporter.py` and their unit tests, and edits
`_check` in `cli.py` to pass the judge's entries to the record.

- [x] 4.1 Unit: in `tests/unit/test_reporter.py`, the record version 3 with one entry per requirement under
  `judge.requirements`, as the schema in [Structure](design.md#structure) shows; a version-2 record is read without its
  `judge` and `evidence` slots ([C3](design.md#c3)); `write_record` leaves `.earnest/` with the record alone and keeps an
  existing `.gitignore` as it is ([C11](design.md#c11)). The tests of the `.gitignore` that `write_record` wrote go. See
  them fail, then change `reporter.py`. Check with `uv run pytest tests/unit/test_reporter.py`
- [x] 4.2 Unit: in `tests/unit/test_change.py` (new), the judged text and its digest ([C4](design.md#c4)); the
  comparison with an entry: text same, text changed, only scenarios removed, and no usable entry for a missing digest,
  another model or another prompt; region pairs by artifact type, path and place, the same wherever the lines move, and
  new, changed or removed ([C7](design.md#c7)); the diff, with as many context lines as the longer text, and a removed
  region as a diff that removes each line ([C8](design.md#c8)). See them fail, then write `judge/change.py` (new). Check
  with `uv run pytest tests/unit/test_change.py`
- [x] 4.3 Unit: in `tests/unit/test_judge.py`, one test for each row of the table in [Runtime](design.md#runtime) and
  each rule below it: a question with no saved verdict and a region with no old text are asked in full, a saved
  verdict's line moves with its region, and the new entry's commit follows [C5](design.md#c5). A check calls `head` once
  and `items_at` at most once. `Stub` answers the change question from the `change` key and raises `JudgeError` without
  it ([C9](design.md#c9)). The tests of the digest-keyed `Cache` and `region_hash` go. In
  `tests/unit/test_judge_anthropic.py`, with a fake client, `Claude` sends `judge/change.txt` with the old and the new text
  as untrusted blocks and reads `{"answer", "reasoning"}` through structured outputs ([C9](design.md#c9)). See them fail
- [x] 4.4 Write the judge: per-requirement entries in place of the `Cache` in `judge/__init__.py`, the change question on
  `Model`, `Stub` and `Claude`, questions that carry diffs, `judge/change.txt` (new), and a `judge/prompt.txt` that
  explains a diff block; `_check` passes the entries to `write_record`. Follow the diagram
  [One requirement since its record entry](design.md#one-requirement-since-its-record-entry). Check with
  `uv run pytest tests/unit/test_judge.py tests/unit/test_judge_anthropic.py tests/unit/test_change.py`
- [x] 4.5 Behaviour: run
  [earnest-scn-37](specs/judge-check/spec.md#scenario-an-unchanged-requirement-keeps-its-saved-verdicts),
  [earnest-scn-38](specs/judge-check/spec.md#scenario-a-requirement-whose-test-changed-is-judged-again),
  [earnest-scn-39](specs/judge-check/spec.md#scenario-a-reworded-requirement-keeps-its-verdict-and-a-requirement-whose-demand-changed-is-judged-again),
  [earnest-scn-40](specs/judge-check/spec.md#scenario-a-requirement-whose-old-text-git-cannot-give-is-judged-in-full),
  [earnest-scn-41](specs/judge-check/spec.md#scenario-a-requirement-whose-scenario-changed-gets-the-change-question-first),
  [earnest-scn-42](specs/judge-check/spec.md#scenario-a-requirement-whose-code-changed-is-judged-again-from-the-diff)
  and
  [earnest-scn-43](specs/judge-check/spec.md#scenario-a-requirement-whose-demand-changed-is-judged-against-its-new-statement-with-its-full-code-and-tests)
  with the rest of the judge feature, and see them pass. Check with `uv run pytest tests/steps/test_judge_check.py`
- [x] 4.6 Docs: `/README.md` says that the record is committed, that a `.earnest/.gitignore` from an earlier release is
  deleted by hand ([C11](design.md#c11)), that the judge asks only about what changed, with the change question first,
  and, under "Upgrading", that IDs, tags and overrides lose `~N`, each override needs a new fingerprint, and the first
  `earnest check` after the upgrade asks every question again. `/.claude/skills/verify-earnest/features/judge.md` shows the
  stub's `change` key. Check that each command they name runs as written, and run `LINT_FILE=<path> make lint-file` on
  each changed file

## 5. Integration

- [x] 5.1 Report each deleted test and the behaviour it covered. Have the review break the code that stays, one
  behaviour at a time, and restore a test for each behaviour whose deleted test would have failed while every remaining
  test passes. Check that `make lint` and `make test` pass
- [x] 5.2 Remove each `~N` from the IDs in `/openspec/specs/*/spec.md` (owner decision, 2026-12-06: the main specs of
  this repository still hold the revision, and the new grammar reads no requirement from them). Change nothing else
  in those files. Check from the repository root that
  `rtk proxy grep -rnE '(req|scn)-[0-9]+~[0-9]+' openspec/specs` finds nothing, and that
  `uv run --project packages/earnest earnest lint` gives `requirements: <n>` on stderr, with `<n>` the number of
  `### Requirement:` headings below `openspec/specs/`, and no `earnest/near-miss` finding in its SARIF log

## 6. Definition of done

- [x] 6.1 All BDD scenarios of this change have been run and are green, the exit scenario
  [earnest-scn-39](specs/judge-check/spec.md#scenario-a-reworded-requirement-keeps-its-verdict-and-a-requirement-whose-demand-changed-is-judged-again)
  included with `uv run pytest tests/steps/test_judge_check.py -k a_reworded_requirement_keeps_its_verdict`, with the
  command, output and exit code shown
- [x] 6.2 All tests, lint and type checks pass
- [x] 6.3 Every spec scenario has a passing test
- [x] 6.4 The diff has been reviewed for defects and simplified, and every finding is fixed
- [x] 6.5 The `openspec-verify-change` skill has been run on the final diff, its report shown, and every critical issue
  and warning fixed; the checks it lists as not verified are done by hand. The implementation matches
  [architecture.md](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md) and
  [structure.md](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/structure.md), and the call paths match
  [Runtime](design.md#runtime), with no gap and no added pass-through layer
- [x] 6.6 Learnings are recorded

## Workflow follow-up

- After the archive, edit the title of
  [earnest-scn-4](specs/judge-check/spec.md#scenario-without---judge-the-check-asks-no-model) in
  `/openspec/specs/judge-check/spec.md` by hand, as
  [Choice: the scenario without --judge runs earnest lint](proposal.md#choice-the-scenario-without---judge-runs-earnest-lint)
  says.
- Archive by the archive guidance in `/openspec/config.yaml`: tick change 4 in the design change's `tasks.md` and name
  the changes that are then ready to propose.

## Scope paths

```json
[
  "packages/earnest/src/",
  "packages/earnest/tests/",
  "README.md",
  "CLAUDE.md",
  ".claude/skills/verify-earnest/",
  "openspec/config.yaml",
  "openspec/changes/",
  "openspec/specs/"
]
```
