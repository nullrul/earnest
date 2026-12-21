# Tasks

Test paths start at `packages/earnest/tests/` and module paths at `packages/earnest/src/earnest/`.
Use disposable projects and the offline stub throughout.

## 1. Behaviour at the command boundary

- [x] 1.1 Behaviour. Add the 12 new scenarios to `features/current_evidence.feature` (new). Match each tag and title to the [evidence](specs/evidence-check/spec.md), [judge](specs/judge-check/spec.md) and [lint](specs/spec-lint/spec.md) deltas. Keep the eight inherited bindings intact. Check that each of the 20 [scenario IDs and titles](design.md#runtime) occurs exactly once in the features.
- [x] 1.2 Behaviour. Bind the new steps in `steps/test_current_evidence.py` (new). Run the scenarios before implementation. Record each failing assertion against its expected behaviour and identify controls already passing. Resolve any missing steps or fixture errors first.

## 2. Current evidence and compatible history

- [x] 2.1 Unit. In `unit/test_pytest_runner.py` (new), check setup, call and teardown reports against real coverage context formats. Require full node IDs, including embedded delimiters, and matching attempt bindings. Reject mismatches and give no case credit for a static context alone.
- [x] 2.2 Unit. In `unit/test_current_evidence.py` (new), require every named case of every required kind independently of results. Check absent links, empty bindings, missing phases, skips, deselections, failures and mismatched or absent measurements. Confirm an optional skip permits progress.
- [x] 2.3 Integration. In `integration/test_coverage_regions.py` and `integration/test_evidence_check.py`, measure two real pytest cases. Check the shared line and each distinct branch, a passing sibling with zero production hits and rejection of the same node's coverage from a prior run.
- [x] 2.4 Unit. In `unit/test_reporter.py`, read a genuine version 3 record without rewriting it. Check preservation of compatible entries and extensions in version 4, invalid older entries, unsupported newer formats and byte-for-byte preservation on failed replacement.
- [x] 2.5 Unit. In `unit/test_judge_entries.py`, compare verified and unverifiable version 3 scenario IDs with unchanged version 4 reuse without Git. Check full, diff and reused answers for changed IDs, scope, judge, schema, prompt, missing keys, wording edits, scenario removal and changed regions.
- [x] 2.6 Unit. In `unit/test_cli.py`, check that failed mandatory evidence blocks questions, reuse, overrides, mutations and writes. Verify exit codes, unrelated lint diagnostics and prior bytes on early and late edits. Confirm a completed run with a surviving mutation saves findings and exits 1.
- [x] 2.7 Add `pytest_runner.py` (new). Observe phase outcomes via `pytest_runtest_logreport` and read actual per-test coverage from the same run. Bind both outputs to one fresh attempt, project, scope and input version. Leave discovery, collection and selection unchanged. Run the runner controls from 2.1.
- [x] 2.8 In `evidence.py`, compute a repeatable input version for the project and copy. In `coverage.py`, check the copy before and after pytest and attribute lines by case before combining regions. Run 2.3 and distinguish absent measurement from measured zero after excluding tests and helpers.
- [x] 2.9 In `evidence.py`, derive expectations from existing links and require all three phases to pass with matching measurements. In `structural.py`, locate unmet kinds and identify each empty case at the untraced requirement. Run 2.2 and check that another test cannot hide a gap.
- [x] 2.10 In `reporter.py`, migrate version 3 in memory and atomically replace the assessment only after a completed check. Preserve compatible history and extensions. Run 2.4 and verify that lint and aborted checks leave the original bytes intact.
- [x] 2.11 Carry ordered scenario IDs alongside steps in `specs.py` and `index.py`. In `judge/__init__.py` and `judge/change.py`, verify legacy IDs against saved spec text and match scope, judge, prompt and schema before comparing obligations and regions. Run 2.5 and confirm unverified identity forces full judgement.
- [x] 2.12 In `cli.py`, check judge configuration first, then lint and measure. Validate current passes before any verdict, reuse or override. Recheck inputs after measurement, after judgement and before saving mutation results. Run 2.6 and verify a mandatory stop gives zero judged or evidenced credit.
- [x] 2.13 Behaviour. Run the real local CLI with a recording stub through the [exit scenario](proposal.md#exit-scenario). Check missing evidence before and after a good run, then repeat with passing tests unchanged. Compare exits and assessment bytes. Count pytest runs, stub questions, reported observations and mutation launches separately. Require fresh measurement and mutation checks with zero new questions on the passing repeat.

- [x] 2.14 Unit. In `unit/test_current_evidence.py`, check that merging fresh evidence keeps extension fields only on an unchanged key and result. Show the previous merge loses those fields.
- [x] 2.15 Preserve compatible extension fields in `evidence.merged`. Run the new unit checks and the migration scenario. Verify that a different key or result cannot inherit old details.

- [x] 2.16 Unit. Demonstrate that editing a main spec under a capability named `build` invalidates the run. Check a linked specs directory cannot leave run inputs unbound.
- [x] 2.17 Bind all applicable main spec inputs in `evidence.py` using the spec reader's paths. Verify 2.16 against the original project and its isolated copy.
- [x] 2.18 Integration. Demonstrate that an unmapped context, a line listed as missing and a file with no statements give no production credit. Keep multiline and shared-line controls.
- [x] 2.19 Preserve execution data in `pytest_runner.py` and normalize production hits in `coverage.py` before attribution and import expansion. Reject inconsistent reports or withhold credit. Verify 2.18 and the real attribution controls.

- [x] 2.20 Unit. Exercise incomplete or unreadable JUnit, a test file missing from the report and a nonzero pytest result with no failed case. Check that the test's own lines cannot count as production.
- [ ] 2.21 Validate the JUnit summary against bound results in the pytest adapter. Check the malformed report cases and real-run controls without changing collection or selection.
- [x] 2.22 Unit. Exercise lint on version 4 records with missing or incompatible scope, schema and scenario IDs. Verify unchanged assessment bytes. Cover exchanged scenario identities with an independent wording edit.
- [x] 2.23 Share compatibility checks for version 4 history between lint and check. Preserve documented version 3 behavior. Reassess unambiguous scenario identity changes before any wording decision. Verify the controls from 2.22.

- [x] 2.24 Behaviour. Exercise extension preservation at the judge slot, compatible requirement and compatible evidence entry through the real migration scenario. Verify the complete write against the old bytes field by field.
- [x] 2.25 Keep the mutation detection version in one place for the key writer and compatible extension check. Run the merge and migration controls.

- [x] 2.26 Match the runtime diagrams and structure table to the implemented input binding, per-case attribution and compatibility checks. Review the paths against the linked architecture and all twenty scenario links.

- [x] 2.27 Integration. Give a one-line source file a bound line beyond its end. Check that the measurement rejects it and yields no region.
- [x] 2.28 Check statement bounds against actual source lines before crediting production execution. Verify 2.27 alongside the multiline controls.
- [x] 2.29 Unit. Exchange two intact scenario bodies and independently edit a third. Require a full judgement while preserving reordering, additions, removals and wording alone.
- [x] 2.30 Match unchanged scenario bodies to their surviving IDs independently of unrelated edits. Run 2.29 with the identity controls.
- [x] 2.31 Unit. Exercise a main `spec.md` linked to another ordinary in-project spec file. Check original and copy binding and the existing outside-root refusal with synthetic files.
- [x] 2.32 Align supported in-project spec file links with the main reader in the inventory. Keep out-of-project links ineligible. Verify 2.31.

- [x] 2.33 Unit. Exchange two intact bodies while other unchanged scenarios duplicate those steps. Require new questions and retain the pure reordering control. Check compatible and incompatible entry extensions.
- [x] 2.34 Detect body exchanges among changed surviving scenarios regardless of unaffected duplicates. Retain requirement extensions only for compatible identities. Check 2.33 and the full migration scenario.
- [x] 2.35 Unit. Supply arrays in place of assessment objects. Require a clear read error for version 3 and version 4, with no change to the original bytes.
- [x] 2.36 Validate object shapes before reading assessment slots. Run 2.35, malformed record CLI cases and the version 3 migration controls.
- [x] 2.37 Integration. Exercise code excluded by the input inventory beside real production code. Verify it supplies no execution credit on its own or alongside measured lines. Keep spec names independent of source exclusions.
- [x] 2.38 Require an input covered by the same inventory for every production hit. Run 2.37, ordinary coverage, input continuity and the change exit.

- [x] 2.39 Unit. Link a logical main spec to an ordinary Markdown file with a different name inside the project. Verify that edits invalidate both the original and the measured copy.
- [x] 2.40 Bind visible in-project Markdown targets at their logical spec path. Keep the existing restrictions on hidden and external inputs. Verify 2.39 and the outside-project refusal control.
- [x] 2.41 Use the existing validation decision for the CLI stopping condition. Keep located, untraced findings for empty cases. Run the existing passing-sibling and zero-hit scenarios.

- [x] 2.42 Check the final review corrections against the runtime diagrams. Document current source eligibility, object validation and extension lifetime. Recount diagram coverage and recheck all scenario links.

- [x] 2.43 Unit. Remove one of two scenarios in confirmed version 3 and version 4 histories. Check the original verdicts remain reusable and an extension tied to the removed ID does not move to the remaining scenario.
- [x] 2.44 Keep verdict reuse separate from the lifetime of requirement-specific extensions. Verify removal, unchanged migration, wording, complete pair reordering and incompatible replacement.

## 3. Definition of done

- [ ] 3.1 Run all 20 change scenarios to green, including the exact [exit command](proposal.md#exit-scenario). Show commands, output and exit codes.
- [ ] 3.2 Verify passing results for the full suite, lint and type checks on the final revision. Confirm strict OpenSpec validation and per-file lint for the changed paths.
- [ ] 3.3 Match every effective spec scenario to a passing behaviour test by ID and title. Check for missing or duplicate matches.
- [ ] 3.4 Independently review and simplify the diff. Fix every finding and check each correction against its regression test.
- [ ] 3.5 Run `openspec-verify-change` on the final diff and show the report. Resolve every critical issue and warning and verify omissions manually. Compare the implementation with the [linked designs](design.md#maps-to), [runtime paths](design.md#runtime) and [layer review](design.md#layer-review). Check for gaps and unnecessary forwarding layers. Repeat 3.1 through 3.5 after any fix.
- [x] 3.6 Record recurring lessons or explicitly record none. Check the record against the failures and fixes from this change.

## Verification notes

Before implementation, `uv run --project packages/earnest pytest packages/earnest/tests/steps/test_current_evidence.py -vv --tb=short`
exited 1 on two runs. Both recorded eight failures and four passing controls. The check reached the judge
without a required result or link, accepted a skipped integration case and stale coverage, overlooked
an empty sibling, wrote after early and late edits and retained the old record version. Shared lines
and branch attribution, interrupted replacement, a newer version and changing offline judge all had
working controls. The two judges received 2, 2 and 0 new questions over three checks, with two verdict
observations each time.

### Review findings and regression checks

The [exit scenario](proposal.md#exit-scenario) passed after the corrections. The selection in
`test_current_evidence.py` passed all 12 scenarios and the affected evidence, judge and lint
features passed 2, 4 and 2 respectively. Each command exited 0. These are scenario results only.
The definition of done also requires the independent report controls and full suite.

- The reader and the input inventory must use the same logical paths. A capability named
  `build` and an in-project link both reproduced missed edits. The regression checks compare
  the original and the copy separately.
- A bound coverage context alone did not establish execution. The tests now distinguish a
  continuation line from a missing line, an empty file and a statement beyond the source.
- An unrelated wording edit could hide two exchanged scenario identities. The controls retain
  ordinary reordering, reject the exchange and check that lint cannot credit mismatched history.
- After a unit test exposed lost evidence extensions, the migration scenario now compares the
  complete saved object, including compatible entries inside each slot.
- Generated directories are excluded by the source inventory. A test that imports generated code
  receives credit only for the eligible production lines it also runs.
- A saved verdict may remain valid when a scenario disappears. Its extra metadata can still refer to
  the removed ID. The version 3 and 4 controls keep the answers and drop stale requirement fields.
- An empty array converted to a dictionary hid malformed input. Twenty cases now check object fields.
  Sixteen originally passed through the reader and four reported a conversion error without a field name.

## Scope paths

```json
[
  "openspec/changes/openspec-only-10-current-evidence/.openspec.yaml",
  "openspec/changes/openspec-only-10-current-evidence/proposal.md",
  "openspec/changes/openspec-only-10-current-evidence/design.md",
  "openspec/changes/openspec-only-10-current-evidence/tasks.md",
  "openspec/changes/openspec-only-10-current-evidence/specs/evidence-check/spec.md",
  "openspec/changes/openspec-only-10-current-evidence/specs/judge-check/spec.md",
  "openspec/changes/openspec-only-10-current-evidence/specs/spec-lint/spec.md",
  "packages/earnest/tests/features/current_evidence.feature",
  "packages/earnest/tests/steps/test_current_evidence.py",
  "packages/earnest/tests/unit/test_pytest_runner.py",
  "packages/earnest/tests/unit/test_current_evidence.py",
  "packages/earnest/tests/integration/test_coverage_regions.py",
  "packages/earnest/tests/integration/test_evidence_check.py",
  "packages/earnest/tests/unit/test_reporter.py",
  "packages/earnest/tests/unit/test_judge_entries.py",
  "packages/earnest/tests/unit/test_cli.py",
  "packages/earnest/src/earnest/pytest_runner.py",
  "packages/earnest/src/earnest/coverage.py",
  "packages/earnest/src/earnest/evidence.py",
  "packages/earnest/src/earnest/structural.py",
  "packages/earnest/src/earnest/reporter.py",
  "packages/earnest/src/earnest/specs.py",
  "packages/earnest/src/earnest/index.py",
  "packages/earnest/src/earnest/judge/__init__.py",
  "packages/earnest/src/earnest/judge/change.py",
  "packages/earnest/src/earnest/cli.py"
]
```
