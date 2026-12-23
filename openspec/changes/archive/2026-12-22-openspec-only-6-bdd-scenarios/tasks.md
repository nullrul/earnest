# Match each scenario to its executed case

## 1. Behaviour

Run from the root with disposable projects under `packages/earnest/tests/`. Call both commands through
`cli.main`. Use offline judges only. Count calls separately from observations and verify every exit.

- [x] 1.1 Behaviour — Add the four [link cases](specs/spec-lint/spec.md#added-requirements)
  to `spec_lint.feature` and its steps. Exercise an untagged file, missing, conflicting, malformed and
  misnamed claims and equal titles in separate capabilities. Check paths, lines, remedies and levels.
- [x] 1.2 Behaviour — Extend `open_changes.feature` and its steps for [pending and removed links](specs/open-changes/spec.md#requirement-pending-links-are-limited-to-unfinished-work).
  Check both exits, original and revised counts, surviving evidence and the last tick.
- [x] 1.3 Behaviour — Add `bdd_evidence.feature` and its steps. Run linked BDD cases with and without saved
  verdicts. Check missing, skipped, deselected, failing and empty measurements prevent judgement, reuse,
  mutation and writes. Keep unit and integration links mandatory.
- [x] 1.4 Behaviour — In that feature check two [outline rows](specs/evidence-check/spec.md#scenario-each-scenario-outline-example-requires-its-own-passing-measurement)
  with separate branches. Check each positive and negative result against the individual runner measurements.
- [x] 1.5 Behaviour — Add `bdd_mutations.feature` and its steps. Verify a branch exercised only by its BDD case
  reaches judgement and its owner detects a real mutation. Verify a second owner cannot borrow a kill.
- [x] 1.6 Behaviour — Pair the six existing untagged cases in `trace_check`, `judge_check` and `evidence_check`
  with their new spec IDs. Keep assertions on deterministic output, exact levels, warnings, overrides and
  call counts. Verify no remaining untagged cases in the repository's own suite.
- [x] 1.7 Behaviour — Supply explicit titles, IDs and executable assertions in disposable projects and
  `bdd_support.py`. Check repeated runs, same-title cases, renamed and removed scenarios, exact counts
  and archive parity with `open_changes_support.py`. Keep unpaired cases explicit.
- [x] 1.8 Behaviour — Extend the seeded fixture with three bindings. Pair the valid `broken-links` scenarios.
  Update the trace tables for the real conflict. Verify original cited lines, overrides and weak controls.
- [x] 1.9 Behaviour — Update `judge_check`, `current_evidence`, `evidence_check` and their steps to verify
  the paired cases without losing the tagged test controls. Check the different questions after removing
  a scenario alone and after removing its linked unit test too.
- [x] 1.10 Behaviour — Run the [exit example](proposal.md#exit-scenario) and each new behaviour before
  implementation. Check the failure reason and identify any passing controls. Match all 49 delta scenarios
  to unique titles and IDs. Keep the existing behaviour tests.

## 2. Build and verify

- [x] 2.1 Unit — Exercise marked and unmarked files, direct and repeated tags, examples, backgrounds,
  doc strings, tables and excluded paths in adapter and BDD link tests. Verify the old scanner misses cases.
- [x] 2.2 Unit — Check both directions of the join, ambiguity, same titles, helpful locations, trace levels,
  unaffected errors and removed-only pending notes. Tag a genuine pairing test to the new requirement.
- [x] 2.3 Integration — Check selected test inventories, tag lines and scenario IDs. Verify the default,
  first addition, pending cases and unchanged findings across a real archive. Preserve existing ID failures.
- [x] 2.4 Add the Gherkin reader to the existing walk. Retain every direct claim and expected row.
  Run adapter tests and verify untagged files have headings and line numbers.
- [x] 2.5 Join occurrences in the index before deduplication. Keep pairs separate from test regions.
  Run the valid and ambiguous link unit controls.
- [x] 2.6 Implement the structural findings, pending rules and trace levels. Extend CLI preview links.
  Run the lint controls, [exit example](proposal.md#exit-scenario) and check exact summaries.
- [x] 2.7 Unit — Check the runner's bound BDD events. Include incomplete steps, repeated or mismatched
  identities and stale records. Require a clear failure if hooks are unavailable.
- [x] 2.8 Unit — Test predeclared obligations and validation with incomplete phases, empty hits and
  indistinguishable examples. Preserve the existing optional skip and separate mandatory-kind controls.
- [x] 2.9 Integration — Run an executable outline through real pytest-bdd. Compare exact example nodes,
  shared and exclusive hits, missing or skipped examples, step helpers and an unrelated successful test.
- [x] 2.10 Record public scenario and step callbacks in the current attempt. Verify the private result
  binding, lifecycle and relative paths in the runner tests.
- [x] 2.11 Bind BDD obligations before seeing outcomes. Join only unique full-node executions, preserve
  example ownership and exclude step files. Verify per-example hits on both branches.
- [x] 2.12 Require all cases to pass with individual production hits. Verify a missing retained pair stops
  the run even when pending. Recheck that a removed-only note gives no credit and permits valid survivors.
- [x] 2.13 Unit — Exercise exact campaign ownership, matching example suffixes, legacy evidence, edits to
  features, bindings and steps, absent provenance and invalid saved paths. Verify lint reads only the project.
- [x] 2.14 Integration — Pin all three seeded pairs, expected nodes, line-specific survivors and rate-limit
  kills. Confirm the judge sees the tagged test bodies and measured code, excluding feature prose.
  Remove a paired scenario that alone reached a branch. Keep tagged tests unchanged. Expect no change
  question and both fresh verdict questions to show the code diff. Compare the unchanged-region control.
- [x] 2.15 Extend per-requirement mutation campaigns to include verified BDD nodes. Confirm the exact BDD
  test selection before accepting a result. Run both mutation scenarios and the seeded checks.
- [x] 2.16 Bind detection keys to current BDD inputs and withhold stale credit. Check file-only lint, edits,
  unchanged repeats, independent scopes and compatible extensions. Preserve the existing judge fingerprints.
- [x] 2.17 Check the project migration. Compare all main and selected IDs, existing overrides and saved
  verdict compatibility in disposable copies. Verify the selected and projected inventories each give
  34 requirements and 95 matched scenarios. Keep real assessments unchanged.
- [x] 2.18 Update the root guidance, verification recipes and exact fixture inventory. Verify the examples
  offline, including the pytest-bdd prerequisite, missing hooks and an unchanged repeat with zero new calls.
- [x] 2.19 Exercise the CLI and an isolated wheel with real passing tests, a broken case and a warm repeat.
  Compare reports, exits, assessment writes and offline judge calls. Run strict active and archived OpenSpec checks.

- [x] 2.20 Runner review — Require the complete sequence of attempted and successful steps for credit. Test partial event streams and remove the unused callback argument flagged by Vulture. Repeat runner, CLI and Python checks.

- [x] 2.21 Link review — An invalid tag must not make an unrelated addition with the same title lose its pending note. Test ambiguous suggestions and correct only the affected classification.
- [x] 2.22 Execution review — A decorated BDD helper can appear as production. Prove an empty step cannot earn hits and keep the binding, wrapper and original step sources in detection evidence.

- [x] 2.23 Runner diagnostics — Report the actual skipped or failed phase for a uniquely identified incomplete step. Keep that execution ineligible for coverage attribution and credit.
- [x] 2.24 Scanner review — Recognize a doc string only as a step argument. Test a quoted feature description immediately followed by an untagged case.
- [x] 2.25 Link review — A duplicate number under another project name cannot trace an owner or appear as a paired preview. Check both definition orders and both kinds of ID.

- [x] 2.26 Campaign review — Confirm exact plain BDD node IDs. Reject substitutions and extra rows while preserving grouping for ordinary parameterized tags.
- [x] 2.27 History review — Check saved implementation and BDD source paths against the current project inventory before reading them. Reject generated, hidden, nested project, non-source, linked and outside paths without losing valid sibling credit.

- [x] 2.28 Binding review — Keep a step captured by a plain Python decorator out of production coverage even without `functools.wraps`. Compare a real production call to a helper-only assertion and verify recorded sources.

- [x] 2.29 Repair guidance — Never suggest reusing an already claimed ID on an untagged, malformed or foreign BDD case with the same title. Preserve the existing valid pair and still suggest unique unclaimed matches.

- [x] 2.30 Binding review — Exclude a separately defined scenario callback from production hits. Keep the actual local callback alongside its registration for history, and test direct and imported bindings with and without production calls.

- [x] 2.31 Mutation controls — Preserve the original tagged-unit distinction on a shared line. Make both BDD cases accept any positive result so only the second owner's tagged unit test can detect the change from 1 to 2. Retain the opposite BDD-only control.

- [x] 2.32 Removal control — Inspect saved detection rows after removing a scenario. The surviving owner must retain only its current scenario, feature and bound node even while the removed tag remains pending.

- [x] 2.33 Diagram review — Show the complete and incomplete matches returned by `_bdd_nodes`, the fourth argument to `_read_regions` and the separate selection of exact BDD nodes. Compare the updated runtime paths to the implementation.

## 3. Definition of done

- [x] 3.1 Run all 49 delta scenarios and the [exit command](proposal.md#exit-scenario) on the final diff.
  Show commands, output and exits. Both commands must locate all three gaps and exit 1 in the exit fixture.
- [x] 3.2 Confirm the full suite, Python and documentation lint, type checks and build in
  [ordinary CI](/.github/workflows/ci.yml) at the verified candidate. Use only focused local checks.
- [x] 3.3 Map every effective spec scenario by ID and title to one passing behaviour test. Verify current
  unit and integration links separately and compare each claimed location to its source.
- [x] 3.4 Review the diff independently for defects and simplification. Add a task for each finding,
  fix it and repeat all five verification points on the corrected diff, including normal CI.
- [x] 3.5 Run `openspec-verify-change` on the final diff and show the report. Resolve critical issues and
  warnings and check unverified items by hand. Compare all linked designs, call paths and layers.
- [x] 3.6 Record recurring lessons and where the controls live, or record none. Verify all tasks are ticked.

## Behaviour before implementation

Start from [the reviewed plan](https://github.com/nullrul/earnest/commit/5cda4e7a5f99a099cf5ad4bf7dcd590f1afba77b) with only behaviour tests
and isolated fixtures added. All eleven new tests failed on the missing behaviour. The [exit command](proposal.md#exit-scenario)
gave `1 failed, 12 deselected`, exit 1. The old lint returned no findings where three were expected.
In `tests/steps/`, the four new `test_spec_lint.py` cases and the two new `test_open_changes.py` cases
showed absent link diagnostics and missing BDD entries in previews. A valid equal-title setup already
passed lint. Only checking the owner and tag locations exposed that neither link was reported.

All three `test_bdd_evidence.py` cases and both `test_bdd_mutations.py` cases failed with exit 1.
A missing binding could receive evidence. Two individually measured outline branches were absent from
the parent's code. The judge missed the BDD-only line. A mutation survived for both owners when only
one should have missed it. The selected five judge, three mutation and two evidence controls passed.
The 49 delta scenarios each have one matching ID and title. The projected inventory contains 34 requirements
and 95 distinct scenario pairs. These checks precede the implementation and its final verification.

## File checks

The old scanner failed eight adapter cases. Seven pairing tests exposed wrong trace levels or missing
diagnostics and the invalid spec ID control passed. With the new scan and join, all 36 adapter, eight pairing
and 38 structural cases passed. The six trace cases retained their exact expected locations and levels.
The project preview, run with `earnest lint --change openspec-only-6-bdd-scenarios`, exited 0 with
34 traced requirements. All 95 BDD matches and 104 unit or integration links matched independently read
tags, IDs, files and line numbers. These checks cover files only.

## Executable cases

The [exit command](proposal.md#exit-scenario) passed. Both commands located the missing, orphaned
and untagged cases and returned 1. The check made one measurement and stopped without judgement,
mutation or a record write. The missing link also blocked a saved answer and remained an error
across a real archive. The 13 spec lint behaviours and 44 current evidence unit tests passed.

The first run omitted both outline obligations. The seven new integration cases now pass with real
pytest-bdd, including distinct branches, a skipped step in a separate helper file, a passing test with an
identical name but no BDD execution and ambiguous rows. The runner originally accepted a stream with
all step starts missing. It now requires an attempt and success for each step in order. All 28 callback
controls, all seven integration cases, the exit case and `make lint` passed again after that correction.

## Findings from review

The first campaign check accepted both a substituted example and an extra example for a plain BDD
node. With the correction, the same two reports were rejected. Eight campaign checks passed, including
ordinary parameter groups and a path with brackets. Both mutation behaviours passed. The two owners
could no longer share detection credit. The real campaign confirmed both exact outline nodes. Removing
a paired branch asked both verdict questions with the code diff. Retaining its measured lines reused
both verdicts. Neither case asked the change question.

Saved history checks initially opened excluded files. The corrected file inventory passed all 11 targeted
checks, including separate guards on implementation, binding and step paths. The unaffected owner kept
its credit. The seven related checks for separate scopes, compatible history, remeasurement and extensions
passed. No test run or judgement was needed to rehash the saved evidence during lint.

All eight new static regression cases failed on the first implementation. The 38 adapter, ten pairing,
38 structural and 11 preview checks then passed. A quoted description cannot swallow a heading, a
foreign duplicate cannot claim an owner and an unrelated same-title addition keeps its pending note.
The four local pytest-bdd fixture cases for a transparent decorator and incomplete steps also failed
initially. They passed after the runner recorded the helper chain and kept diagnostic-only attempt
details. The offending node and its failed or skipped call phase appeared in each report, with no
credit for the interrupted branch. The 28 event checks and 44 mandatory-evidence checks passed again.

## Callback and repair controls

Two plain closure cases and two imported callback cases initially counted helper code as production.
Both patterns now keep their sources in the detection key. With a meter call, only the expected branch
lines were measured for each row. With a helper assertion alone, both rows had zero production hits and
the check stopped. All six decorator and imported callback cases passed. Automatic `scenarios()`
registration passed separately and removing its registration invalidated both saved rows. Missing,
external and cyclic callbacks supplied no credit. All 32 event tests and `make lint` passed.

The first repair message suggested an already claimed ID in three cases. After using the complete
set of claims, all 16 link tests, 38 structural tests and 11 preview cases passed. An unclaimed unique
target still receives a concrete suggestion. Independent reviewers confirmed the corrections.

## Verification record

Run each command below from the repository root. The 23 selections produced 281 passes.
All 49 scenarios for these 11 requirements passed, including the six previously untagged cases.
The last pytest command repeats the exit scenario. Both lint and check found all three broken links
and returned 1 inside the fixture. The scenario itself passed.

```bash
uv run --project packages/earnest pytest packages/earnest/tests/steps/test_trace_check.py -q --tb=short -vv -k 'test_every_seeded_broken_link_is_a_finding_at_its_file_and_line or test_an_errorlevel_finding_fails_the_check or test_two_checks_of_an_unchanged_repository_write_the_same_sarif_log or test_each_requirement_lands_at_exactly_one_trace_level'
uv run --project packages/earnest pytest packages/earnest/tests/steps/test_judge_check.py -q --tb=short -vv -k 'test_against_the_stub_model_the_judge_check_reports_its_findings or test_earnest_lint_asks_no_model_even_when_a_judge_is_set or test_a_notsatisfied_verdict_is_a_warning_with_the_judges_reasoning_and_location or test_an_override_whose_code_has_changed_is_reported_and_both_verdicts_show or test_an_override_holds_when_its_code_only_moves_within_the_file or test_the_judged_percentage_counts_the_requirements_whose_every_question_is_satisfied_or_overridden or test_an_override_is_the_observation_of_record_and_the_judge_is_not_asked_its_question or test_a_reworded_requirement_keeps_its_verdict_and_a_requirement_whose_demand_changed_is_judged_again or test_a_requirement_whose_scenario_changed_gets_the_change_question_first or test_removing_a_scenario_and_its_linked_test_changes_the_judgement_inputs'
uv run --project packages/earnest pytest packages/earnest/tests/steps/test_evidence_check.py -q --tb=short -vv -k 'test_against_the_stub_model_the_evidence_check_reports_a_surviving_mutant_in_code_its_tagged_test_executes or test_the_code_that_a_requirements_tests_run_is_judged_and_broken or test_an_inconclusive_mutation_run_cannot_establish_test_detection or test_one_requirement_cannot_borrow_another_tests_mutation_detection or test_an_edit_under_an_evidenced_requirement_drops_it_below_evidenced_until_the_evidence_check_reruns or test_results_that_lack_proof_of_test_detection_cannot_raise_the_evidence_level or test_each_requirement_lands_at_exactly_one_trace_level_with_three_percentages'
uv run --project packages/earnest pytest packages/earnest/tests/steps/test_bdd_mutations.py -q --tb=short -vv -k 'test_a_linked_bdd_case_detects_a_mutation_on_its_own_branch or test_an_unrelated_bdd_case_cannot_supply_mutation_detection'
uv run --project packages/earnest pytest packages/earnest/tests/steps/test_current_evidence.py -q --tb=short -vv -k 'test_missing_mandatory_evidence_blocks_both_fresh_and_cached_judgement or test_a_passing_unit_test_cannot_excuse_a_missing_integration_pass or test_a_passing_result_requires_matching_measurements or test_an_edit_during_measurement_invalidates_the_run or test_two_pytest_cases_share_a_line_and_take_separate_branches or test_an_absent_required_link_blocks_the_entire_check or test_a_late_edit_prevents_assessment_replacement'
uv run --project packages/earnest pytest packages/earnest/tests/steps/test_bdd_evidence.py -q --tb=short -vv -k 'test_fresh_bdd_evidence_precedes_both_judgement_and_verdict_reuse or test_bdd_coverage_cannot_replace_required_tests_or_excuse_an_empty_measurement or test_each_scenario_outline_example_requires_its_own_passing_measurement'
uv run --project packages/earnest pytest packages/earnest/tests/steps/test_open_changes.py -q --tb=short -vv -k 'test_only_the_named_change_joins_the_main_specs or test_a_first_addition_works_without_main_specs or test_a_bad_selector_cannot_fall_back_to_main or test_an_explicit_selection_needs_a_readable_delta or test_pending_notes_leave_unrelated_gaps_visible or test_the_final_tick_restores_ordinary_link_errors or test_an_unfinished_addition_needs_its_missing_bdd_link_before_judgement or test_a_removed_scenario_leaves_a_pending_tag_without_excusing_unrelated_errors or test_a_pending_required_link_blocks_fresh_and_saved_verdicts or test_only_the_unchanged_repeat_reuses_the_selected_verdicts or test_a_tag_left_by_a_removal_gives_the_removed_requirement_no_credit or test_preview_distinguishes_a_new_scenario_title_from_a_removed_scenario'
uv run --project packages/earnest pytest packages/earnest/tests/steps/test_spec_lint.py -q --tb=short -vv -k 'test_every_spec_scenario_and_bdd_scenario_without_its_match_is_a_finding or test_duplicate_and_ambiguous_scenario_claims_cannot_establish_a_match or test_a_malformed_tag_or_a_mismatched_title_or_project_breaks_the_link or test_equal_titles_in_different_capabilities_match_by_id'
uv run --project packages/earnest pytest packages/earnest/tests/unit/test_adapters.py -q --tb=short
uv run --project packages/earnest pytest packages/earnest/tests/unit/test_bdd_links.py -q --tb=short
uv run --project packages/earnest pytest packages/earnest/tests/unit/test_structural.py -q --tb=short
uv run --project packages/earnest pytest packages/earnest/tests/integration/test_check.py -q --tb=short
uv run --project packages/earnest pytest packages/earnest/tests/unit/test_bdd_runner.py -q --tb=short
uv run --project packages/earnest pytest packages/earnest/tests/integration/test_bdd_evidence.py -q --tb=short
uv run --project packages/earnest pytest packages/earnest/tests/integration/test_openspec_cli.py -q --tb=short  -k 'missing_bdd_link_stays_a_blocking_error_after_archive'
uv run --project packages/earnest pytest packages/earnest/tests/unit/test_current_evidence.py -q --tb=short
uv run --project packages/earnest pytest packages/earnest/tests/unit/test_evidence.py -q --tb=short  -k 'test_each_mutation_campaign_selects_only or test_mutation_confirmation_requires_exact or test_detection_key_binds_each or test_file_only_rehash_invalidates_only or test_lint_rejects_legacy_incomplete or test_lint_never_opens_saved_paths or test_mutation_confirmation_requires_the_exact_plain_bdd_node or test_a_mutation_campaign_keeps_literal or test_a_mutation_result_requires_the_linked_campaign'
uv run --project packages/earnest pytest packages/earnest/tests/unit/test_change_scope.py -q --tb=short  -k 'lint_requires_the_active_scope_on_both_history_slots'
uv run --project packages/earnest pytest packages/earnest/tests/unit/test_judge_entries.py -q --tb=short  -k 'read_only_lint_credits_version_four_cli_history'
uv run --project packages/earnest pytest packages/earnest/tests/unit/test_cli.py -q --tb=short  -k 'test_check_writes_each_evidence_entry or test_lint_requires_the_feature_and_step_sources'
uv run --project packages/earnest pytest packages/earnest/tests/integration/test_open_changes.py -q --tb=short  -k 'test_a_first_addition_lists or test_the_console_lists or test_identical_changes_measure_again or test_a_pending_tag'
uv run --project packages/earnest pytest packages/earnest/tests/integration/test_seeded_change.py -q --tb=short
uv run --project packages/earnest pytest packages/earnest/tests/integration/test_evidence_check.py -q --tb=short  -k 'test_only_requirements_with_mutable_lines_run_a_campaign or test_pin_the_run_kills or test_notice_questions_use_the_measured_production_and_linked_test_bodies'
uv run --project packages/earnest pytest packages/earnest/tests/steps/test_spec_lint.py -k every_spec_scenario_and_bdd_scenario_without_its_match_is_a_finding
make lint
```

| Check | Pytest summary | Exit |
| --- | --- | --- |
| `steps/test_trace_check.py` | 4 passed, 2 deselected in 0.88s | 0 |
| `steps/test_judge_check.py` | 10 passed, 20 deselected in 26.74s | 0 |
| `steps/test_evidence_check.py` | 7 passed in 24.43s | 0 |
| `steps/test_bdd_mutations.py` | 2 passed in 4.58s | 0 |
| `steps/test_current_evidence.py` | 7 passed, 5 deselected in 16.93s | 0 |
| `steps/test_bdd_evidence.py` | 3 passed in 13.86s | 0 |
| `steps/test_open_changes.py` | 12 passed, 5 deselected in 22.99s | 0 |
| `steps/test_spec_lint.py` | 4 passed, 9 deselected in 0.71s | 0 |
| `unit/test_adapters.py` | 38 passed in 0.13s | 0 |
| `unit/test_bdd_links.py` | 16 passed in 0.15s | 0 |
| `unit/test_structural.py` | 38 passed in 0.14s | 0 |
| `integration/test_check.py` | 11 passed in 0.15s | 0 |
| `unit/test_bdd_runner.py` | 32 passed in 0.19s | 0 |
| `integration/test_bdd_evidence.py` | 19 passed in 15.72s | 0 |
| `integration/test_openspec_cli.py` | 1 passed, 10 deselected in 1.48s | 0 |
| `unit/test_current_evidence.py` | 44 passed in 0.33s | 0 |
| `unit/test_evidence.py` | 15 passed, 110 deselected in 1.25s | 0 |
| `unit/test_change_scope.py` | 1 passed, 27 deselected in 0.64s | 0 |
| `unit/test_judge_entries.py` | 1 passed, 131 deselected in 0.64s | 0 |
| `unit/test_cli.py` | 2 passed, 71 deselected in 1.79s | 0 |
| `integration/test_open_changes.py` | 4 passed, 22 deselected in 14.97s | 0 |
| `integration/test_seeded_change.py` | 7 passed in 0.12s | 0 |
| `integration/test_evidence_check.py` | 3 passed, 2 deselected in 11.13s | 0 |
| `Exit scenario` | 1 passed, 12 deselected in 0.58s | 0 |

The exit scenario is a separate rerun of one behavior test. `make lint` completed with exit 0.
Strict OpenSpec validation passed for the open changes, main specs and all archives.

Active validation covered eight items and archival validation covered ten. In the selected project,
`earnest lint --change openspec-only-6-bdd-scenarios` returned 0. Its 34 requirements, 95 BDD
links and 112 unit or integration links matched an independent count of IDs, files and tag lines.
All 95 BDD titles and IDs matched the projected main specs one to one.

### Review and lessons

Review exposed two assertions that could let a regression pass. In the shared-line control only
the second tagged unit test now rejects a change from 1 to 2. In the companion control only the
second BDD case rejects it. For a removed scenario, the selected result must contain exactly the
retained scenario's feature, node and source paths in addition to the correct measured lines.
The revised tests passed. Reviewers checked both changes independently.

Keep the direct link, execution and saved evidence checks separate. Passing a related test cannot
replace a missing execution. The focused runner and integration cases protect individual branches,
helper sources, incomplete results and reuse. The project guidance explains the tag, pytest-bdd
environment and unsupported indirection.

### Guide checks

The README registration, tag and feature ran in a disposable project. The intact check passed.
Absent and broken bindings both exited 1 without changing the saved assessment. Restoring the binding
passed again. The selected `first` example ran twice through the console entry point with stub answers.
Both lint and check returned 0 each time. The repeat kept the same saved bytes and two observations.

The [verification driver](/.claude/skills/verify-earnest/scripts/run-earnest.sh) ran the eleven documented
commands in six isolated fixture copies, each with the expected six files. All expected exits, summaries,
override fingerprints and mutations matched. Removing the feature produced gaps at spec lines 16, 31 and
45. Removing only its binding kept lint green and blocked check at feature lines 4, 10 and 16 without
writing an assessment. These checks used pytest-bdd 8.1.0. The copies were staged from the file inventory.
The separate fixture builder was unverified because `rsync` was unavailable.

### Migration and installed commands

At [the implementation revision](https://github.com/nullrul/earnest/commit/ad58abe7275bcf37a563cb3945a44e61d35739e3), a disposable
copy of the main specs still showed exactly 18 orphaned IDs before sync. These were the new
`earnest-req-43` and `earnest-scn-92` through `earnest-scn-108`. Projecting the five deltas into that
copy gave 34 traced requirements and zero findings. The selected preview had the same requirements
and all 95 pairs. Existing overrides and compatible saved answers were checked on isolated fixtures.

Both installations ran the same twelve console checks on two first additions with no main spec.
The judge executable was an isolated recording double. The counts below are per installation.
Each fresh call answered two questions. Observations from a prior verdict are not new calls.

| Check | Exit | Unit runs | BDD runs | New requests | Observations | Saved bytes unchanged |
| --- | --- | --- | --- | --- | --- | --- |
| `lint-A` | 0 | 0 | 0 | 0 | 0 | yes |
| `A` | 0 | 1 | 1 | 1 | 2 | no |
| `lint-B` | 0 | 0 | 0 | 0 | 0 | yes |
| `B` | 0 | 1 | 1 | 1 | 2 | no |
| `warm-B` | 0 | 1 | 1 | 0 | 2 | yes |
| `lint-warm-B` | 0 | 0 | 0 | 0 | 0 | yes |
| `broken-B` | 1 | 1 | 1 | 0 | 0 | yes |
| `broken-bdd-B` | 1 | 1 | 1 | 0 | 0 | yes |
| `missing-bdd-B` | 1 | 1 | 0 | 0 | 0 | yes |
| `restored-A` | 0 | 1 | 1 | 0 | 2 | yes |
| `invalid-lint` | 2 | 0 | 0 | 0 | 0 | yes |
| `invalid-check` | 2 | 0 | 0 | 0 | 0 | yes |

The wrong implementation, wrong BDD assertion and absent binding each blocked both reuse and new
judgement. The restored selection measured both tests and reused the saved answers. The checkout and
wheel produced identical assessment hashes after each operation. No live model was used.

### Runtime check

The implementation passes complete BDD matches as a fourth input to `_read_regions`. The updated
[diagram](design.md#require-fresh-executable-evidence) shows that call and the separate diagnostic
path for interrupted steps. It also distinguishes exact BDD selections from ordinary parameter
groups. Independent review confirmed the five paths against the implementation and linked design.
A source comparison matched 50 calls and the implementation references for all 11 requirements.

After this documentation correction, the eight behaviour commands above again passed 49 cases
in total. The exit command gave `1 passed, 12 deselected` with exit 0. Python lint, type checks and strict
OpenSpec checks passed again. Production and test inputs were byte-identical to the checked revision.

### Candidate checks

- [Branch CI](https://github.com/nullrul/earnest/actions/runs/50984497218) and [PR CI](https://github.com/nullrul/earnest/actions/runs/50984504554) at [`ad58abe`](https://github.com/nullrul/earnest/commit/ad58abe7275bcf37a563cb3945a44e61d35739e3) each passed 1507 tests with 96% reported coverage, Python and documentation lint, and the package build.

All 95 main and proposed scenarios match BDD cases by ID and title. Both CI logs confirm
that all 95 BDD tests passed.

The wheel and source distribution matched all 20 tracked package files. The unpacked wheel
and checkout agreed on exit codes, findings, levels and assessment digests for 9 independent
offline CLI checks. The additional twelve checks per installation and exact request counts are listed in
[Migration and installed commands](#migration-and-installed-commands).

### OpenSpec verification

**Completeness.** All 11 requirements have implementation evidence. All 49 delta scenarios passed
and had one matching ID and title. The first verification report left only this verification task
open. The final task count includes the review corrections.

**Correctness.** These locations are pinned to the tested revision. The scenario counts refer to
the [focused runs](#verification-record), including distinct detections on one shared line,
a case reaching no production code, a broken outline row and a retired link that supplied no credit.

| Requirement | Implementation | Passing scenarios |
| --- | --- | --- |
| `earnest-req-1` | [`traced`](https://github.com/nullrul/earnest/blob/ad58abe7275bcf37a563cb3945a44e61d35739e3/packages/earnest/src/earnest/structural.py#L55-L66), [`_bdd_links`](https://github.com/nullrul/earnest/blob/ad58abe7275bcf37a563cb3945a44e61d35739e3/packages/earnest/src/earnest/structural.py#L191-L207) | 4 |
| `earnest-req-2` | [`questions`](https://github.com/nullrul/earnest/blob/ad58abe7275bcf37a563cb3945a44e61d35739e3/packages/earnest/src/earnest/judge/__init__.py#L299-L306), [`not_satisfied`](https://github.com/nullrul/earnest/blob/ad58abe7275bcf37a563cb3945a44e61d35739e3/packages/earnest/src/earnest/judge/__init__.py#L703-L711) | 3 |
| `earnest-req-4` | [`_campaign_nodes`](https://github.com/nullrul/earnest/blob/ad58abe7275bcf37a563cb3945a44e61d35739e3/packages/earnest/src/earnest/evidence.py#L487-L493), [`_check_campaign`](https://github.com/nullrul/earnest/blob/ad58abe7275bcf37a563cb3945a44e61d35739e3/packages/earnest/src/earnest/evidence.py#L550-L563) | 6 |
| `earnest-req-5` | [`_bindings`](https://github.com/nullrul/earnest/blob/ad58abe7275bcf37a563cb3945a44e61d35739e3/packages/earnest/src/earnest/evidence.py#L969-L997), [`keys`](https://github.com/nullrul/earnest/blob/ad58abe7275bcf37a563cb3945a44e61d35739e3/packages/earnest/src/earnest/evidence.py#L1084-L1111) | 3 |
| `earnest-req-6` | [`_holds`](https://github.com/nullrul/earnest/blob/ad58abe7275bcf37a563cb3945a44e61d35739e3/packages/earnest/src/earnest/judge/__init__.py#L719-L720), [`overrides`](https://github.com/nullrul/earnest/blob/ad58abe7275bcf37a563cb3945a44e61d35739e3/packages/earnest/src/earnest/judge/__init__.py#L672-L687) | 4 |
| `earnest-req-27` | [`_plan`](https://github.com/nullrul/earnest/blob/ad58abe7275bcf37a563cb3945a44e61d35739e3/packages/earnest/src/earnest/judge/__init__.py#L471-L481), [`_diffs`](https://github.com/nullrul/earnest/blob/ad58abe7275bcf37a563cb3945a44e61d35739e3/packages/earnest/src/earnest/judge/__init__.py#L620-L629) | 3 |
| `earnest-req-33` | [`_execution`](https://github.com/nullrul/earnest/blob/ad58abe7275bcf37a563cb3945a44e61d35739e3/packages/earnest/src/earnest/pytest_runner.py#L248-L272), [`validate`](https://github.com/nullrul/earnest/blob/ad58abe7275bcf37a563cb3945a44e61d35739e3/packages/earnest/src/earnest/evidence.py#L341-L378) | 10 |
| `earnest-req-38` | [`_main`](https://github.com/nullrul/earnest/blob/ad58abe7275bcf37a563cb3945a44e61d35739e3/packages/earnest/src/earnest/cli.py#L72-L112), [`_requirements`](https://github.com/nullrul/earnest/blob/ad58abe7275bcf37a563cb3945a44e61d35739e3/packages/earnest/src/earnest/cli.py#L124-L139) | 4 |
| `earnest-req-41` | [`_bdd_links`](https://github.com/nullrul/earnest/blob/ad58abe7275bcf37a563cb3945a44e61d35739e3/packages/earnest/src/earnest/structural.py#L191-L207), [`_bdd_cases`](https://github.com/nullrul/earnest/blob/ad58abe7275bcf37a563cb3945a44e61d35739e3/packages/earnest/src/earnest/evidence.py#L263-L273) | 4 |
| `earnest-req-42` | [`_check`](https://github.com/nullrul/earnest/blob/ad58abe7275bcf37a563cb3945a44e61d35739e3/packages/earnest/src/earnest/cli.py#L175-L208), [`verify_inputs`](https://github.com/nullrul/earnest/blob/ad58abe7275bcf37a563cb3945a44e61d35739e3/packages/earnest/src/earnest/evidence.py#L673-L682) | 4 |
| `earnest-req-43` | [`scan`](https://github.com/nullrul/earnest/blob/ad58abe7275bcf37a563cb3945a44e61d35739e3/packages/earnest/src/earnest/adapters/gherkin.py#L144-L163), [`Index`](https://github.com/nullrul/earnest/blob/ad58abe7275bcf37a563cb3945a44e61d35739e3/packages/earnest/src/earnest/index.py#L246-L351) | 4 |

**Coherence.** The five [runtime paths](design.md#runtime) match the linked architecture and
structure. The index owns pairing. Pytest supplies attempt-bound facts. Coverage assigns complete
nodes to the parent requirement. Validation blocks missing evidence before the judge, including
before reuse. Detection checks the selected tests and saves current source fingerprints. Lint
rehashes the eligible files without running tests. No extra forwarding layer was needed.

Manual checks compared the CLI and wheel, exact callback and source locations, all 95 BDD mappings,
the selected and projected inventories and both CI logs. The separate fixture builder limitation
is recorded in [guide checks](#guide-checks). The final report has no unresolved critical issue or
warning for this change.

## Scope paths

```json
[
  "openspec/changes/openspec-only-6-bdd-scenarios/.openspec.yaml",
  "openspec/changes/openspec-only-6-bdd-scenarios/proposal.md",
  "openspec/changes/openspec-only-6-bdd-scenarios/design.md",
  "openspec/changes/openspec-only-6-bdd-scenarios/tasks.md",
  "openspec/changes/openspec-only-6-bdd-scenarios/specs/trace-check/spec.md",
  "openspec/changes/openspec-only-6-bdd-scenarios/specs/judge-check/spec.md",
  "openspec/changes/openspec-only-6-bdd-scenarios/specs/evidence-check/spec.md",
  "openspec/changes/openspec-only-6-bdd-scenarios/specs/open-changes/spec.md",
  "openspec/changes/openspec-only-6-bdd-scenarios/specs/spec-lint/spec.md",
  "packages/earnest/tests/features/spec_lint.feature",
  "packages/earnest/tests/steps/test_spec_lint.py",
  "packages/earnest/tests/features/open_changes.feature",
  "packages/earnest/tests/steps/test_open_changes.py",
  "packages/earnest/tests/features/trace_check.feature",
  "packages/earnest/tests/steps/test_trace_check.py",
  "packages/earnest/tests/features/judge_check.feature",
  "packages/earnest/tests/steps/test_judge_check.py",
  "packages/earnest/tests/features/evidence_check.feature",
  "packages/earnest/tests/steps/test_evidence_check.py",
  "packages/earnest/tests/features/current_evidence.feature",
  "packages/earnest/tests/steps/test_current_evidence.py",
  "packages/earnest/tests/features/bdd_evidence.feature",
  "packages/earnest/tests/steps/test_bdd_evidence.py",
  "packages/earnest/tests/features/bdd_mutations.feature",
  "packages/earnest/tests/steps/test_bdd_mutations.py",
  "packages/earnest/tests/bdd_support.py",
  "packages/earnest/tests/open_changes_support.py",
  "packages/earnest/tests/fixtures/seeded-change/tests/lockout.feature",
  "packages/earnest/tests/fixtures/seeded-change/tests/test_lockout_bdd.py",
  "packages/earnest/tests/fixtures/broken-links/tests/sign_in.feature",
  "packages/earnest/tests/fixtures/broken-links/tests/sessions.feature",
  "packages/earnest/tests/unit/test_bdd_links.py",
  "packages/earnest/tests/unit/test_bdd_runner.py",
  "packages/earnest/tests/unit/test_adapters.py",
  "packages/earnest/tests/unit/test_structural.py",
  "packages/earnest/tests/unit/test_open_specs.py",
  "packages/earnest/tests/unit/test_change_scope.py",
  "packages/earnest/tests/unit/test_cli.py",
  "packages/earnest/tests/unit/test_current_evidence.py",
  "packages/earnest/tests/unit/test_judge_entries.py",
  "packages/earnest/tests/unit/test_evidence.py",
  "packages/earnest/tests/integration/test_bdd_evidence.py",
  "packages/earnest/tests/integration/test_check.py",
  "packages/earnest/tests/integration/test_open_changes.py",
  "packages/earnest/tests/integration/test_openspec_cli.py",
  "packages/earnest/tests/integration/test_evidence_check.py",
  "packages/earnest/tests/integration/test_seeded_change.py",
  "packages/earnest/src/earnest/adapters/__init__.py",
  "packages/earnest/src/earnest/adapters/gherkin.py",
  "packages/earnest/src/earnest/index.py",
  "packages/earnest/src/earnest/structural.py",
  "packages/earnest/src/earnest/cli.py",
  "packages/earnest/src/earnest/pytest_runner.py",
  "packages/earnest/src/earnest/coverage.py",
  "packages/earnest/src/earnest/evidence.py",
  "README.md",
  "CLAUDE.md",
  ".claude/skills/verify-earnest/SKILL.md",
  ".claude/skills/verify-earnest/features/check.md",
  ".claude/skills/verify-earnest/features/judge.md"
]
```
