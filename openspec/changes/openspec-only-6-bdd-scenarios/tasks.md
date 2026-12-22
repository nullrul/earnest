# Match each scenario to its executed case

## 1. Behaviour

Run from the root with disposable projects under `packages/earnest/tests/`. Call both commands through
`cli.main`. Use offline judges only. Count calls separately from observations and verify every exit.

- [ ] 1.1 Behaviour — Add the four [link cases](specs/spec-lint/spec.md#added-requirements)
  to `spec_lint.feature` and its steps. Exercise an untagged file, missing, conflicting, malformed and
  misnamed claims and equal titles in separate capabilities. Check paths, lines, remedies and levels.
- [ ] 1.2 Behaviour — Extend `open_changes.feature` and its steps for [pending and removed links](specs/open-changes/spec.md#requirement-pending-links-are-limited-to-unfinished-work).
  Check both exits, original and revised counts, surviving evidence and the last tick.
- [ ] 1.3 Behaviour — Add `bdd_evidence.feature` and its steps. Run linked BDD cases with and without saved
  verdicts. Check missing, skipped, deselected, failing and empty measurements prevent judgement, reuse,
  mutation and writes. Keep unit and integration links mandatory.
- [ ] 1.4 Behaviour — In that feature check two [outline rows](specs/evidence-check/spec.md#scenario-each-scenario-outline-example-requires-its-own-passing-measurement)
  with separate branches. Check each positive and negative result against the individual runner measurements.
- [ ] 1.5 Behaviour — Add `bdd_mutations.feature` and its steps. Verify a branch exercised only by its BDD case
  reaches judgement and its owner detects a real mutation. Verify a second owner cannot borrow a kill.
- [ ] 1.6 Behaviour — Pair the six existing untagged cases in `trace_check`, `judge_check` and `evidence_check`
  with their new spec IDs. Keep assertions on deterministic output, exact levels, warnings, overrides and
  call counts. Verify no remaining untagged cases in the repository's own suite.
- [ ] 1.7 Behaviour — Supply explicit titles, IDs and executable assertions in disposable projects and
  `bdd_support.py`. Check repeated runs, same-title cases, renamed and removed scenarios, exact counts
  and archive parity with `open_changes_support.py`. Keep unpaired cases explicit.
- [ ] 1.8 Behaviour — Extend the seeded fixture with three bindings. Pair the valid `broken-links` scenarios.
  Update the trace tables for the real conflict. Verify original cited lines, overrides and weak controls.
- [ ] 1.9 Behaviour — Update `judge_check`, `current_evidence`, `evidence_check` and their steps to verify
  the paired cases without losing the tagged test controls. Check the different questions after removing
  a scenario alone and after removing its linked unit test too.
- [ ] 1.10 Behaviour — Run the [exit example](proposal.md#exit-scenario) and each new behaviour before
  implementation. Check the failure reason and identify any passing controls. Match all 49 delta scenarios
  to unique titles and IDs. Keep the existing behaviour tests.

## 2. Build and verify

- [ ] 2.1 Unit — Exercise marked and unmarked files, direct and repeated tags, examples, backgrounds,
  doc strings, tables and excluded paths in adapter and BDD link tests. Verify the old scanner misses cases.
- [ ] 2.2 Unit — Check both directions of the join, ambiguity, same titles, helpful locations, trace levels,
  unaffected errors and removed-only pending notes. Tag a genuine pairing test to the new requirement.
- [ ] 2.3 Integration — Check selected test inventories, tag lines and scenario IDs. Verify the default,
  first addition, pending cases and unchanged findings across a real archive. Preserve existing ID failures.
- [ ] 2.4 Add the Gherkin reader to the existing walk. Retain every direct claim and expected row.
  Run adapter tests and verify untagged files have headings and line numbers.
- [ ] 2.5 Join occurrences in the index before deduplication. Keep pairs separate from test regions.
  Run the valid and ambiguous link unit controls.
- [ ] 2.6 Implement the structural findings, pending rules and trace levels. Extend CLI preview links.
  Run the lint controls, [exit example](proposal.md#exit-scenario) and check exact summaries.
- [ ] 2.7 Unit — Check the runner's bound BDD events. Include incomplete steps, repeated or mismatched
  identities and stale records. Require a clear failure if hooks are unavailable.
- [ ] 2.8 Unit — Test predeclared obligations and validation with incomplete phases, empty hits and
  indistinguishable examples. Preserve the existing optional skip and separate mandatory-kind controls.
- [ ] 2.9 Integration — Run an executable outline through real pytest-bdd. Compare exact example nodes,
  shared and exclusive hits, missing or skipped examples, step helpers and an unrelated successful test.
- [ ] 2.10 Record public scenario and step callbacks in the current attempt. Verify the private result
  binding, lifecycle and relative paths in the runner tests.
- [ ] 2.11 Bind BDD obligations before seeing outcomes. Join only unique full-node executions, preserve
  example ownership and exclude step files. Verify per-example hits on both branches.
- [ ] 2.12 Require all cases to pass with individual production hits. Verify a missing retained pair stops
  the run even when pending. Recheck that a removed-only note gives no credit and permits valid survivors.
- [ ] 2.13 Unit — Exercise exact campaign ownership, matching example suffixes, legacy evidence, edits to
  features, bindings and steps, absent provenance and invalid saved paths. Verify lint reads only the project.
- [ ] 2.14 Integration — Pin all three seeded pairs, expected nodes, line-specific survivors and rate-limit
  kills. Confirm the judge sees the tagged test bodies and measured code, excluding feature prose.
  Remove a paired scenario that alone reached a branch. Keep tagged tests unchanged. Expect no change
  question and both fresh verdict questions to show the code diff. Compare the unchanged-region control.
- [ ] 2.15 Extend per-requirement mutation campaigns to include verified BDD nodes. Confirm the exact BDD
  test selection before accepting a result. Run both mutation scenarios and the seeded checks.
- [ ] 2.16 Bind detection keys to current BDD inputs and withhold stale credit. Check file-only lint, edits,
  unchanged repeats, independent scopes and compatible extensions. Preserve the existing judge fingerprints.
- [ ] 2.17 Check the project migration. Compare all main and selected IDs, existing overrides and saved
  verdict compatibility in disposable copies. Verify the selected and projected inventories each give
  34 requirements and 95 matched scenarios. Keep real assessments unchanged.
- [ ] 2.18 Update the root guidance, verification recipes and exact fixture inventory. Verify the examples
  offline, including the pytest-bdd prerequisite, missing hooks and an unchanged repeat with zero new calls.
- [ ] 2.19 Exercise the CLI and an isolated wheel with real passing tests, a broken case and a warm repeat.
  Compare reports, exits, assessment writes and offline judge calls. Run strict active and archived OpenSpec checks.

## 3. Definition of done

- [ ] 3.1 Run all 49 delta scenarios and the [exit command](proposal.md#exit-scenario) on the final diff.
  Show commands, output and exits. Both commands must locate all three gaps and exit 1 in the exit fixture.
- [ ] 3.2 Confirm the full suite, Python and documentation lint, type checks and build in
  [ordinary CI](/.github/workflows/ci.yml) at the verified candidate. Use only focused local checks.
- [ ] 3.3 Map every effective spec scenario by ID and title to one passing behaviour test. Verify current
  unit and integration links separately and compare each claimed location to its source.
- [ ] 3.4 Review the diff independently for defects and simplification. Add a task for each finding,
  fix it and repeat all five verification points on the corrected diff, including normal CI.
- [ ] 3.5 Run `openspec-verify-change` on the final diff and show the report. Resolve critical issues and
  warnings and check unverified items by hand. Compare all linked designs, call paths and layers.
- [ ] 3.6 Record recurring lessons and where the controls live, or record none. Verify all tasks are ticked.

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
