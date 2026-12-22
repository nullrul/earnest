# Check one open change

## 1. Behaviour

Work under `packages/earnest/`. Use disposable projects, both commands through `cli.main` and a recording
offline judge for check. Keep all [nine main scenarios](specs/spec-lint/spec.md#modified-requirements)
and add the [fifteen preview scenarios](specs/open-changes/spec.md#added-requirements).

- [x] 1.1 Behaviour — Match the main scenarios by title and ID to eight cases in `tests/features/spec_lint.feature`
  and the passing sibling case in `tests/features/current_evidence.feature`. Run these controls and record their results.
- [x] 1.2 Behaviour — Write `tests/features/open_changes.feature` (new). Compare all fifteen titles, tags and
  expected outcomes with the delta. Check that each scenario ID occurs once.
- [x] 1.3 Behaviour — Build `tests/open_changes_support.py` (new) with isolated inputs and counters for
  measurements, judge calls, observations and mutations. Verify a passing main run and read-only lint.
- [x] 1.4 Behaviour — Bind [selection](specs/open-changes/spec.md#requirement-both-commands-select-one-open-change-by-name)
  in `tests/steps/test_open_changes.py` (new). Check main alone, one addition without main, invalid selectors,
  unreadable deltas and a valid final removal against both reports and exits.
- [x] 1.5 Behaviour — Bind the [four operations and archive](specs/open-changes/spec.md#requirement-the-preview-applies-edits-in-openspec-order).
  Check nested paths, original and revised judge inputs, surviving links and exact locations before and after archive.
- [x] 1.6 Behaviour — Bind [invalid edits](specs/open-changes/spec.md#requirement-invalid-edits-fail-at-their-source).
  Check the offending line, original ID to restore and nonzero exit. Accept a case-only rename of the source.
- [x] 1.7 Behaviour — Bind [pending links](specs/open-changes/spec.md#requirement-pending-links-are-limited-to-unfinished-work).
  Check two notes beside two ordinary errors and the return to strict links on the final tick.
- [x] 1.8 Behaviour — Bind [selected evidence](specs/open-changes/spec.md#requirement-judgement-requires-current-evidence-for-the-selected-scope).
  Check mandatory stops with and without history, reuse counts, surviving credit after removal and the exact
  IDs and steps sent after a scenario title edit or removal.
- [x] 1.9 Behaviour — Before production edits run the [exit command](proposal.md#exit-scenario) and all fifteen
  new cases. Record commands, output and exits. Confirm the expected failures expose missing preview behaviour
  and resolve any fixture, step or tool errors first.

## 2. Implementation

Write the focused tests below before editing production files. Use the [planned modules](design.md#structure).
Keep dependencies, test discovery and case selection unchanged.

- [x] 2.1 Unit — In `tests/unit/test_open_specs.py` (new), check exact visible names, bounded paths, a real
  operation in each delta and only unfenced unchecked tasks in the selected list. Reject escaping links.
- [x] 2.2 Unit — In the same file check repeated sections, front matter, fences, closing hashes, paired
  directives and heading or list removals. Assert source lines and next IDs across main, proposals and archive.
- [x] 2.3 Unit — In `tests/unit/test_changes.py` (new), check rename, remove, modify by new heading and add
  in that order. Assert positions, body origins and unaffected IDs for identical edits and pure renames.
- [x] 2.4 Unit — Check missing or ambiguous targets, split renames, duplicates, incompatible edits and
  sibling collisions in the resolver. Require a located problem even when the rename destination exists.
- [x] 2.5 Unit — Test retained, lost and swapped IDs, malformed scenarios and retitled or removed scenarios.
  Reject reassignment across capabilities or parents and reuse of IDs retired by this selection at the delta line.
- [x] 2.6 Unit — In `tests/unit/test_change_scope.py` (new), check index scope, affected and removed IDs,
  pending eligibility and trace levels. Pure renames, identical edits and unrelated gaps keep their severity.
- [x] 2.7 Unit — Extend `tests/unit/test_reporter.py` for `earnest/delta` and `earnest/pending` (new).
  Check their rule definitions, levels and separate pending count against [the report](design.md#link-and-report).
- [x] 2.8 Unit — Test the [record schema](design.md#judge-and-save-the-active-scope) in the scope tests.
  Reject malformed names, slots, entries and version markers. Check empty views, preserved siblings and
  extensions, and no credit for wrong-scope verdicts or mutation keys even during lint.
- [x] 2.9 Unit — Start with version 3 and write a selected scope first. Check that main retains its legacy
  history until a successful main check. Interrupt replacement and verify the original bytes survive.
- [x] 2.10 Unit — Check prior main, added and modified text through one Git batch on trusted paths. Require
  unique matching IDs, scenario IDs and digest for comparison. Missing or ambiguous history requires full judgement.
- [x] 2.11 Unit — Check [attempt binding](design.md#require-fresh-evidence) with matching inputs and a different
  scope. Reject a mismatched index or measurement even when the digest matches.
- [x] 2.12 Integration — In `tests/integration/test_open_changes.py` (new), exercise both commands without Git.
  Check exit 2 for unavailable inputs, exit 1 for invalid edits, and lint 0 versus check 2 for a valid empty
  scope without errors. Verify no measurement, history credit or write on invalid or empty scope.
  On an unfinished addition, omit the requirement ID and duplicate a main scenario ID. Require both
  located errors, the next free ID in the fix and nonzero exits. For a separate finished addition
  without SHALL or MUST, require the statement error at the added heading and nonzero exits.
- [x] 2.13 Integration — Check selected SARIF for `scope`, ordered `requirements`, `id`, `heading`,
  `scenarioIds` and resolved `tests` with kind, tag path and one-based line. Compare pending counts with stderr. Verify main output stays compatible and lint leaves files and counters untouched.
- [x] 2.14 Integration — Add, edit or omit selected deltas and task files in disposable originals and copies,
  including under `build/` and `reports/`. Require a freshness failure and unchanged assessment on each mismatch.
- [x] 2.15 Integration — Check a missing required link, a failed case and a passing case with no production
  hits against fresh and saved verdicts. Require exit 1, one finding per gap and no judgement, reuse, mutation
  or write. Check that a pending tag for a removed requirement still permits a valid sibling.
- [x] 2.16 Integration — Check identical changes A, B and repeat B. Require three measurements, two full
  question pairs and both saved observations with zero new calls on repeat. Use the existing offline
  Claude Code process fixture through `cli.main` with a distinct configured ID. Count status checks
  and requests separately. Expect one of each on A and B, none on repeat, and two observations on
  every run. Verify main and A remain reusable.
- [x] 2.17 Integration — Extend `tests/integration/test_openspec_cli.py` with [the pinned archive comparison](design.md#compare-with-archive).
  Strictly validate the disposable project and check the dated archive, four operation counts and no warnings.
  Keep a scenario removal preview separate from the archive accepted by OpenSpec.
- [x] 2.18 Parse [selected inputs](design.md#select-the-input) and located edits in `src/earnest/specs.py`.
  Run the reader cases and verify main remains the default and other changes contribute only to ID allocation.
- [x] 2.19 Implement pure per-capability resolution in `src/earnest/changes.py` (new). Run the ordering,
  origin and conflict cases and check that inputs remain unchanged.
- [x] 2.20 Assemble effective specs in `specs.py`. Recheck ID ownership, restored IDs and surviving steps
  across nested capabilities against the [edit rules](design.md#apply-located-edits).
- [x] 2.21 Carry scope and edit state through `index.py` to `structural.py`. Check that only eligible missing
  links become notes and that a pending link confers no trace credit.
- [x] 2.22 Render selected requirements, resolved links, errors and pending counts in `reporter.py`.
  Check the rule table and compare selected and main reports.
- [x] 2.23 Isolate version 4 `changeScopes` (new) in `reporter.py`. Preserve main's top-level maps and
  `mainVersion: 3` (new) during selected-first migration. Recheck invalid records and atomic replacement.
- [x] 2.24 Bind `coverage.py` measurements and `evidence.py` inventory checks to the same scope. Enumerate
  selected inputs afresh at every snapshot. Run the copy, freshness and wrong-scope controls.
- [x] 2.25 Restrict mutation keys in `evidence.py` to the active scope. Check selected keys cannot supply
  main or sibling evidence and main keys remain compatible.
- [x] 2.26 Read trusted prior text in `specs.py` and restrict `judge/__init__.py` to compatible scoped history.
  Verify comparison, full judgement and unchanged reuse with the offline recorder.
- [x] 2.27 Wire `--change <name>` (new) into both commands in `cli.py`. Recheck selector errors, empty scope,
  read-only lint and valid first additions against the command tests.
- [x] 2.28 Enforce mandatory evidence independently of severity before any verdict or mutation in `cli.py`.
  Rerun the stop and reuse cases and verify only a completed check replaces the active assessment.
- [x] 2.29 Update [README.md](/README.md) and [CLAUDE.md](/CLAUDE.md) with root commands, diagnostics,
  pending limits and scoped history. Check examples against offline results and run `make lint-file` per document.
  Keep BDD matching, coverage loss and completion in their [scheduled changes](proposal.md#future-directions).

- [x] 2.30 Unit — In `tests/unit/test_open_specs.py`, check a new requirement or scenario ID that duplicates an existing main ID when the new capability sorts before or after its owner. Require the error on the delta in both orders and no credit for the conflict.

- [x] 2.31 Unit — In `tests/unit/test_changes.py` check that a modification that drops or replaces an existing ID cannot retire its owner or make a valid main test tag pending. Keep the error and original ID visible.
- [x] 2.32 Reject the identity conflict in `changes.py` without retiring its main owner. Preserve the delta diagnostics and rerun the focused resolver and pending checks.

- [x] 2.33 In `cli.py`, limit the preview's test list to resolved test tags. The first successful four-operation check reported a measured source line as a test. Compare the exact test list for lint and check across the real archive in `tests/integration/test_openspec_cli.py`.

- [x] 2.34 Unit — Check that an unfenced `####Scenario:` line missing its space and a scenario with only an ID fail at that line in an edited block with valid siblings in `tests/unit/test_open_specs.py`. A fenced example must stay inert.
- [x] 2.35 In `specs.py` report the malformed scenarios on the delta heading. Preserve reader behavior on main and compare the selected preview with the pinned archive controls.

- [x] 2.36 Unit — In `tests/unit/test_open_specs.py` compare actual metadata with operations between thematic breaks. Add a misspelled delta section beside a valid addition and keep fenced and commented examples inert. Check both outcomes against the pinned OpenSpec parser.
- [x] 2.37 Unit — In the same file exercise a duplicate requirement or scenario next to a legitimate modification of its original owner. Cover both capability orders and assert the owner and test locations.
- [x] 2.38 Unit — Check that an HTML comment or standalone indented code cannot make a gap pending. Preserve nested task lists, even at four spaces, and check a true task after an example.
- [x] 2.39 In `specs.py` distinguish front matter, thematic breaks, unknown operation sections and real tasks. Preserve line numbers and refuse omissions that would make a preview misleading.
- [x] 2.40 Keep the original capability and parent when resolving a duplicate in `specs.py` and `index.py`, including when the original was modified. Locate the error at the later claim on that ID even if its path sorts first. Check links and the selected report.

- [x] 2.41 Unit — Add `## Scenario:` beside a valid scenario and a root `specs/spec.md` beside a valid capability to `tests/unit/test_open_specs.py`. Check located errors and retain support for a real capability directory named `spec.md`.
- [x] 2.42 Reject a misplaced scenario heading or a selected delta without a capability in `specs.py`. Recheck a valid sibling cannot conceal either problem.
- [x] 2.43 Integration — In `tests/integration/test_openspec_cli.py`, preview and archive a pure rename on a requirement with a missing Earnest ID. Compare the subject, message and repair suggestion on both sides.
- [x] 2.44 In `changes.py` carry renamed headings into existing requirement diagnostics while preserving scenario diagnostics and body locations. Recheck against the real archive.
- [x] 2.45 Unit — In `tests/unit/test_reporter.py` let a second scope try to save while a first write is awaiting replacement. Require both successful updates to survive or a clear refusal of the competing write. A subsequent save must preserve both slots.
- [x] 2.46 In `reporter.py` protect the short read, merge and replace operation from overlapping writers without creating a persistent lock file. Preserve interrupted writes, previous history and read-only lint.

- [x] 2.47 Unit — In `tests/unit/test_open_specs.py` keep a scenario's rightful owner during a requirement ID repair. An ID that needs restoration or a retired block must not consume the next fresh number. Check a malformed `###Requirement:` body heading and a scenario with only an ID and a fenced example.
- [x] 2.48 Carry original ownership through repairs in `changes.py` and `specs.py`. Allocate consecutive suggestions only to effective missing IDs. Keep malformed headers and examples out of credited scenarios. Run the reader, resolver and main controls.
- [x] 2.49 Use one trusted spec path recognizer for prior text in `specs.py` and `judge/__init__.py`. Keep the assessment independent of project modules. Recheck the Git batch and scope controls.
- [x] 2.50 Move the repeated spec snapshot and rename helpers into `tests/open_changes_support.py`. Run the affected behavior, unit and archive checks.

- [x] 2.51 Unit — In `tests/unit/test_changes.py` check that a plain Markdown heading visible in main cannot silently become the target of an OpenSpec edit. Exercise renaming, removal and modification without changing the existing main reader.
- [x] 2.52 In `changes.py` reject edits on a heading the pinned archive cannot address and name the affected directive. Keep plain main headings readable. Verify the controls and actual archive parity.

- [x] 2.53 Integration — Compare a removal inside an HTML comment in a recognized operation and the next ordinary removal with the real OpenSpec archive. Check the surviving IDs. Reproduce reordered missing ID advice across two capabilities, then compare the messages and exits across archive.
- [x] 2.54 Unit — In the selected reader tests cover active operations in comments, masked orphan examples and legitimate fences. Assert that an inserted scenario ahead of or behind the original cannot take its ID or displace its diagnostic. Check ID suggestions in effective order across main and delta.
- [x] 2.55 Match the pinned parser’s handling of comments for recognized edits in `specs.py`. Keep comments inert for orphan warnings and pending tasks. Preserve same-parent ownership for duplicate claims when the original title survives. Allocate missing IDs in effective block order. Rerun the affected unit, integration, behavior and archive controls.

- [x] 2.56 Unit — Reproduce a normal removal or replacement that also drops the plain heading immediately after it in the pinned archive. Check untouched plain headings, an identical modification and a rename retain their former behavior.
- [x] 2.57 In `changes.py` report the destructive edit at the offending source line when the pinned archive would discard a sibling. Name the plain heading and explain its repair. Recheck the resolver and real archive controls.

- [x] 2.58 Correct the untyped list of orphan diagnostics in `specs.py` found by mypy. Preserve authored source lines. Run `make lint` on the corrected candidate.

- [x] 2.59 Unit — Compare a repeated addition of a canonical prefix before a plain sibling with a truly identical canonical addition and a fresh addition. Verify conflict location and the two safe outcomes.
- [x] 2.60 Reject a conflicting addition in `changes.py` when the archive treats the following plain sibling as part of the existing block. Recheck all three additions against OpenSpec and run the review checks again.

- [x] 2.61 Unit — Place prose after a commented checkbox and a commented orphan heading. Verify only visible text counts. Compare closing hashes after a space, tab and nonbreaking space. Exercise a document title and a fenced example alongside a top-level heading embedded between two additions.
- [x] 2.62 In `specs.py` preserve source positions when filtering comment text for tasks and unknown operations. Parse closing hashes only after ASCII space or tab. Prevent an embedded top-level heading from silently dropping a requirement on archive. Compare the preview with the pinned CLI in disposable projects and repeat the reader, archive and behavior checks.

- [x] 2.63 Unit — Reproduce a new addition hidden by a level-one heading or open fence in main, and a replacement ending in a fence that hides a surviving sibling. Include safe edits, a different capability, a closed fence, a final block and an ordinary section break.
- [x] 2.64 In `specs.py` check that each effective requirement stays visible after assembly. Locate the boundary that would hide a later requirement. Preserve default main handling, unaffected capabilities and safe operations. Verify the negative and positive controls against the pinned archive and reader. Repeat the focused acceptance and review checks.

- [x] 2.65 Unit — With a main level-one heading between two requirements, show how removing or replacing the first could expose an unexamined second requirement. Verify retained headings, fences, default main and ordinary section controls.
- [x] 2.66 In `specs.py` locate the section boundary when archive would expose a previously hidden requirement. Compare both directions of visibility against the real archive. Repeat the corrected acceptance and review checks.

- [x] 2.67 Reproduce the main-command dispatch failure in the two interruption cases and the two output-error cases. Check the cached-bytecode case independently and compare the warnings in both CI logs.
- [x] 2.68 In `cli.py` keep the default command call compatible with the original one-argument interface. Forward the name only for a selection. Confirm the original interruption, process cleanup, closed stream, write failure and bytecode controls all pass without changing those tests.
- [x] 2.69 Review the dispatch fix independently. Repeat the exit scenario, focused checks, package and selection controls. Require fresh CI on the corrected revision.

## 3. Definition of done

- [x] 3.1 Run all 24 behaviour scenarios and the [exit command](proposal.md#exit-scenario) on the final diff.
  Show commands, output and exits. Compare rule, level, ID, message, counts, links and the moved file and line.
  Require both commands to exit 1 before and after archive and the exit scenario to pass with pytest exit 0.
- [x] 3.2 Confirm the full suite, Python and documentation lint, type checks and package build pass in
  [normal CI](/.github/workflows/ci.yml) on the exact candidate. Run only focused checks locally.
- [x] 3.3 Match each [main](specs/spec-lint/spec.md#modified-requirements) and
  [preview](specs/open-changes/spec.md#added-requirements) scenario by ID and title to a passing test.
  Verify a requirement-specific tagged unit test exercises each of the five new requirements.
- [x] 3.4 Obtain independent defect and simplification reviews. Fix every finding and rerun the affected
  checks and final review on the corrected diff.
- [x] 3.5 Run `openspec-verify-change` on the final diff and show the report. Resolve every critical issue
  and warning and verify unchecked items by hand. Compare implementation with the [linked designs](design.md#maps-to),
  [runtime paths](design.md#runtime) and [layer review](design.md#layer-review). Confirm no gaps or added
  pass-through layers remain.
- [x] 3.6 Record recurring lessons or explicitly record none under the [project rules](/openspec/config.yaml).

### Before implementation

The nine existing scenarios passed on the [planning commit](https://github.com/nullrul/earnest/commit/146a2ec2b67b1b56e9a03fa76ab1614ce6cbc81b).
The offline recorder confirmed a main check with one measurement, two answers and a mutation run.
Lint ran no tests or judge and preserved the assessment. OpenSpec 2.2.0 strictly validated the fixture and
archived one rename, one removal, one modification and one addition without warnings.

```bash
uv run --project packages/earnest pytest packages/earnest/tests/steps/test_open_changes.py -k archiving_a_finished_change_leaves_the_findings_the_same
uv run --project packages/earnest pytest packages/earnest/tests/steps/test_open_changes.py -q --tb=short -vv
```

The first command reported `1 failed, 14 deselected` and exited 1. The module reported `15 failed` and
exited 1. All fifteen cases reached the command line and reported `unrecognized arguments: --change`.
The archive case also reached the pinned CLI and compared against the main specs it produced.

Before production edits, each focused unit command exited 1. From the project root, run
`uv run --project packages/earnest pytest packages/earnest/tests/unit/<file> -q --tb=short`.

| File | Result | Missing behaviour |
| --- | --- | --- |
| `test_changes.py` | 33 failed | Selected reader and resolver |
| `test_open_specs.py` | 46 failed | Selected reader |
| `test_change_scope.py` | 28 failed | Selected reader, scoped record and input version |
| `test_reporter.py` | 2 failed, 73 passed | Delta and pending rules |

Both integration checks exited 1 before implementation. The installed command rejected `--change`.
The first module reported six failures and 19 setup errors because the shared fixture could not
establish a selected assessment. The second stopped at preview lint after strict validation
of the disposable change and main spec.

```bash
uv run --project packages/earnest pytest packages/earnest/tests/integration/test_open_changes.py -q --tb=short
uv run --project packages/earnest pytest packages/earnest/tests/integration/test_openspec_cli.py -q --tb=short -k archiving_a_fully_tested_change_preserves_the_judged_requirements_and_evidence
```

### First implementation and review

The first archive check found that a measured code location appeared in the list of tests.
Restricting that list to resolved test tags fixed the archive and console comparisons. A conflicting
modification also retired the original ID. Four focused cases exposed that error. After the fix,
all 37 resolver cases passed. The first combined run passed all 24 behavior scenarios and the
separate exit command. The new README commands worked with a disposable first addition and no main specs.

Independent review found cases beyond that run. Before correction, the relevant cases reproduced
silent omissions, a false pending note, wrong ownership, stale diagnostic text after rename,
a skipped number in an ID suggestion and a lost assessment write. The pinned OpenSpec parser
distinguished real operations between thematic breaks from front matter and rejected a requirement
under a misspelled operation. The data in the front matter test now uses actual keys.
An interleaved save lost the second scope before the fix. With a nonblocking lock around the
short read, merge and replace step, all 78 reporter cases passed. A competing writer gets
a busy error and can try again after the first save. Lint takes no lock.

### Verification record

The following focused checks passed on the corrected sources. Run from the project root.
The twelve selections cover 465 passing cases. All 24 behavior scenarios passed, including
the nine existing controls. The final review fixes include the cases that originally failed
for misplaced operations, comment handling, duplicate ownership, ID order and plain siblings.

```bash
uv run --project packages/earnest pytest packages/earnest/tests/steps/test_open_changes.py -q --tb=short -vv
uv run --project packages/earnest pytest packages/earnest/tests/steps/test_current_evidence.py -q --tb=short -vv -k 'test_a_passing_sibling_cannot_hide_an_empty_production_measurement'
uv run --project packages/earnest pytest packages/earnest/tests/steps/test_spec_lint.py -q --tb=short -vv -k 'test_a_project_whose_specs_code_and_tests_agree_has_no_findings or test_every_broken_id_and_every_gap_in_the_main_specs_is_a_finding_at_its_file_and_line or test_the_finding_for_a_missing_id_gives_the_id_to_write or test_a_needs_line_sets_what_a_requirement_needs or test_a_requirement_without_a_statement_or_a_scenario_is_a_finding or test_a_folder_without_specs_or_changes_cannot_be_checked or test_one_open_change_is_enough_for_the_check_to_run or test_a_tagged_test_with_no_production_hits_leaves_a_gap_at_the_requirement'
uv run --project packages/earnest pytest packages/earnest/tests/unit/test_changes.py -q --tb=short
uv run --project packages/earnest pytest packages/earnest/tests/unit/test_open_specs.py -q --tb=short
uv run --project packages/earnest pytest packages/earnest/tests/unit/test_change_scope.py -q --tb=short
uv run --project packages/earnest pytest packages/earnest/tests/unit/test_reporter.py -q --tb=short
uv run --project packages/earnest pytest packages/earnest/tests/integration/test_open_changes.py -q --tb=short
uv run --project packages/earnest pytest packages/earnest/tests/integration/test_openspec_cli.py -q --tb=short  -k 'archiving_a_fully_tested_change or a_pure_rename_preserves_the_missing_id_finding_across_archive or fences_and_a_plain_heading or removals_inside_and_after_a_comment or missing_id_repairs_follow_effective'
uv run --project packages/earnest pytest packages/earnest/tests/unit/test_specs_git.py -q --tb=short
uv run --project packages/earnest pytest packages/earnest/tests/unit/test_specs.py -q --tb=short
uv run --project packages/earnest pytest packages/earnest/tests/unit/test_judge_entries.py -q --tb=short  -k 'old_steps or removed_with_the_same or changed_statement or removing_a_scenario or scenario_edit_first or verified_scenario_removal or scenario_removal_keeps or same_text_and_the_same_regions'
uv run --project packages/earnest pytest packages/earnest/tests/steps/test_open_changes.py -k archiving_a_finished_change_leaves_the_findings_the_same
make lint
```

| Check | Pytest summary | Exit |
| --- | --- | --- |
| `Open` | 15 passed in 25.41s | 0 |
| `Sibling` | 1 passed, 11 deselected in 0.52s | 0 |
| `SpecLint` | 8 passed, 1 deselected in 1.48s | 0 |
| `Resolver` | 50 passed in 0.18s | 0 |
| `Read` | 106 passed in 0.26s | 0 |
| `History` | 28 passed in 0.27s | 0 |
| `Report` | 78 passed in 0.13s | 0 |
| `OpenCLI` | 25 passed in 23.02s | 0 |
| `Parity` | 5 passed, 5 deselected in 12.59s | 0 |
| `ExistingGit` | 36 passed in 0.83s | 0 |
| `ExistingRead` | 95 passed in 0.18s | 0 |
| `Prior` | 18 passed, 114 deselected in 0.18s | 0 |
| `Exit` | 1 passed, 14 deselected in 2.24s | 0 |

The exit scenario is a separate rerun of one behavior test. `make lint` completed with exit 0.
Strict OpenSpec validation passed for the open changes, main specs and all archives.

The installed console also ran the exit fixture directly. Both `lint` and `check` exited 1
with exactly one `earnest/gap` error, for the missing unit test on `shop-req-4` (Receipt).
The location moved from `openspec/changes/revise-orders/specs/orders/spec.md:28` to
`openspec/specs/orders/spec.md:37`. The ID, message, error count, trace levels, linked
tests and 66% traced figure agreed. The check stopped before judgement. No assessment
appeared. The pinned archiver applied one rename, one removal, one modification and one
addition. Both strict validations passed.

On this checkout, `uv run --project packages/earnest earnest lint --change openspec-only-5-open-changes`
exited 0 with zero findings. Its 33 requirements and 78 scenario IDs matched the expected
projection. The 103 linked test locations matched the test files and lines. The two
[offline example commands](/README.md#preview-one-open-change) passed twice on a first
addition without main specs. Repeated lint and the second check left assessment bytes unchanged.

### Archive and ownership checks

A second review found four more differences. Two offline comparisons with the pinned OpenSpec 2.2.0
archiver initially failed in temporary projects. It removed two requirements, including a heading
inside an HTML comment. The preview left one of them active. In the other project, a billing
addition and an existing orders requirement received opposite ID suggestions before and after archive.
Three reader cases also failed, including one where a new scenario took the earlier scenario's ID.

The reader now follows the pinned parser for recognized edits, including those inside HTML comments.
It still ignores comments when finding pending tasks and orphan warnings. A surviving title retains its
scenario ID. New numbers follow the effective capability and block order. The per-kind counters skip
IDs being restored or moved.

Four resolver cases showed how replacing or removing a requirement could discard a neighboring
plain heading. All three safe controls passed from the start. In a separate temporary project,
OpenSpec dropped the sibling on removal. When the sibling had no scenario, even resubmitting
the preceding requirement unchanged lost the sibling. With its scenario present, OpenSpec refused
that replacement. A pure rename kept both requirements. Earnest now locates the unsafe directive
and names the heading to correct before archiving.

The archive also rejected a repeated addition of just the first part of such a block.
The corrected preview rejects that addition and accepts both a repeated complete block
and a fresh addition. The real archiver and Earnest agreed on all three.
A level-one heading inside an addition caused a later requirement to disappear from
OpenSpec’s own listing after archive. The preview points to that heading. A document title
and a fenced example keep their existing behavior.

A checkbox or orphan heading inside an HTML comment no longer counts when prose follows
the closing delimiter. Only a space or tab separates closing hashes from a heading.
A nonbreaking space keeps those hashes in the target name.

The same visibility rule applies when an existing main section ends with a level-one heading
or an unclosed code fence, or a replacement opens a fence across the following requirement.
OpenSpec can report an update while its own reader no longer lists that requirement. The preview
checks the surviving bodies. An unrelated change, a closed example, an ordinary section break,
a rename or an open fence in the last block does not by itself hide another requirement.

The reverse can happen too. Removing the heading along with the first requirement can
expose a later requirement the main reader could not see. Preview then reports the source
of the ambiguity. Replacing an ordinary tail and retaining a heading on rename are safe.
The final visibility comparison used OpenSpec’s own listing and Earnest’s main reader
after archive, in addition to the selected preview.

The final independent reviews checked the selection rules, archive behavior, diagnostics and
layer boundaries. The corrections passed the reader, resolver and archive checks above.
The separate comparison with the installed archive and both readers covered 17 cases.
The preview flagged the six cases in which the sets of requirements differed. In the other
eleven, the archive and preview kept the same requirements.

### What to keep

A preview has to agree with the installed archive command and with the main-spec reader.
Compare the surviving IDs, order, suggested repairs and per-test locations in both phases.
Fixtures now also distinguish an authored operation from an example in a task list.
Repeat those comparisons when upgrading OpenSpec. Keep paired checks for each shared write.
A separate process observed the busy error during a contested save. The assessment bytes stayed
unchanged and a subsequent save preserved main and both named scopes.

The repository guide now gives the project-root commands, scope and pending rules, assessment
layout and exit behavior. The reader and resolver regressions guard the cases found during review.

### Main command compatibility

[Branch CI](https://github.com/nullrul/earnest/actions/runs/50965759264) and
[PR CI](https://github.com/nullrul/earnest/actions/runs/50965761595) at
[the first implementation](https://github.com/nullrul/earnest/commit/cfbc92f5d5d3d3a06d8c55137121e56cd8ce1a75)
each reported eight failures and 1,376 passes. Two interruption checks and two output controls
reproduced the extra argument locally. The command passed an unnecessary second argument
on main. Three subprocess checks stopped before writing their child IDs. The later bytecode
check reported three unclosed streams and passed in isolation.

Dispatch now passes the second argument only for an explicit selection. The two interruption
checks and all six affected evidence checks passed without changes to the tests. The twelve
selections above also passed again, giving 473 passing cases. The archive comparison passed
separately. Independent review rechecked both branches of the command.

```bash
uv run --project packages/earnest pytest packages/earnest/tests/unit/test_cli.py -q --tb=short -k 'test_an_interrupted_run_exits_2_with_one_line_on_stderr'
uv run --project packages/earnest pytest packages/earnest/tests/unit/test_evidence.py -q --tb=short -k 'test_a_terminated_earnest_kills_the_processes_its_command_started or test_a_terminated_earnest_exits_2_when_the_reader_of_stderr_is_gone or test_a_failed_write_of_the_log_exits_2_and_says_why or test_a_gone_reader_of_the_log_exits_2_and_stays_silent or test_a_terminated_earnest_exits_2_when_the_reader_of_stdout_is_gone_with_bytes_unflushed or test_a_failing_tagged_test_is_found_after_a_hand_run_left_its_bytecode'
```

### Candidate checks

- [Branch CI](https://github.com/nullrul/earnest/actions/runs/50967927957) and [PR CI](https://github.com/nullrul/earnest/actions/runs/50967933062) at [`c7ab5fd`](https://github.com/nullrul/earnest/commit/c7ab5fd6998154aee2c0ae72802cb8e71ae532f0) each passed 1384 tests with 97% reported coverage, Python and documentation lint, and the package build.

All 78 main and proposed scenarios match BDD cases by ID and title. Both CI logs confirm
that all 84 BDD tests passed. Change 6 tracks the 6 additional cases that need stable IDs.

The wheel and source distribution matched all 19 tracked package files. The unpacked wheel
and checkout agreed on exit codes, findings, levels and assessment digests for seven independent
offline CLI checks. In a project with no main specs, ten more invocations of each entry point exercised two
selected changes. A and B each made one request to the isolated fake CLI. Repeating B measured
the test again with zero new requests. Each successful check reported two observations.
A deliberately broken B returned 1, with no request, no observations and no assessment change.
Restoring A reused its own verdicts. Invalid selections returned 2. Lint never measured or judged.
All five new requirements have passing, requirement-specific unit tests across eleven tagged cases.

Run `uv run --project packages/earnest earnest lint --change openspec-only-5-open-changes`
from this revision before archive. The selected scope returned 0 with 33 requirements,
78 scenarios, 103 test tag locations and no findings.

### OpenSpec verification

All ten requirements map to code and all 24 scenarios have passing behavior tests. The
[archive scenario](proposal.md#exit-scenario) passed separately. The review matched each
[operation](design.md#structure) and the [six runtime paths](design.md#runtime) to the final diff.
The reader limits the selected inputs, the resolver orders edits, and the index retains origins.
Structural checks decide pending links. Measurement validates the same scope before judgement.
The judge and reporter isolate the saved results. The disposable archive test compares the
original and moved findings. No extra forwarding layer or change to the linked architecture was needed.

The only open item in the first report was this verification step. Manual checks covered the
runtime and layer comparison, actual ID and title bindings, required unit tests, the installed
commands, the wheel, and both CI test logs. The final review found no outstanding critical
issues, warnings or unchecked paths for this change.

## Scope paths

```json
[
  "openspec/changes/openspec-only-5-open-changes/.openspec.yaml",
  "openspec/changes/openspec-only-5-open-changes/proposal.md",
  "openspec/changes/openspec-only-5-open-changes/design.md",
  "openspec/changes/openspec-only-5-open-changes/tasks.md",
  "openspec/changes/openspec-only-5-open-changes/specs/open-changes/spec.md",
  "openspec/changes/openspec-only-5-open-changes/specs/spec-lint/spec.md",
  "packages/earnest/tests/features/open_changes.feature",
  "packages/earnest/tests/steps/test_open_changes.py",
  "packages/earnest/tests/open_changes_support.py",
  "packages/earnest/tests/unit/test_changes.py",
  "packages/earnest/tests/unit/test_open_specs.py",
  "packages/earnest/tests/unit/test_change_scope.py",
  "packages/earnest/tests/unit/test_reporter.py",
  "packages/earnest/tests/integration/test_openspec_cli.py",
  "packages/earnest/tests/integration/test_open_changes.py",
  "packages/earnest/src/earnest/cli.py",
  "packages/earnest/src/earnest/specs.py",
  "packages/earnest/src/earnest/changes.py",
  "packages/earnest/src/earnest/index.py",
  "packages/earnest/src/earnest/structural.py",
  "packages/earnest/src/earnest/evidence.py",
  "packages/earnest/src/earnest/coverage.py",
  "packages/earnest/src/earnest/judge/__init__.py",
  "packages/earnest/src/earnest/reporter.py",
  "README.md",
  "CLAUDE.md"
]
```
