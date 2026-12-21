# Tasks

Test paths start at `packages/earnest/tests/` and module paths at `packages/earnest/src/earnest/`.
Use disposable projects and the offline stub throughout.

## 1. Behaviour at the command boundary

- [ ] 1.1 Behaviour. Add the 12 new scenarios to `features/current_evidence.feature` (new). Match each tag and title to the [evidence](specs/evidence-check/spec.md), [judge](specs/judge-check/spec.md) and [lint](specs/spec-lint/spec.md) deltas. Keep the eight inherited bindings intact. Check that each of the 20 [scenario IDs and titles](design.md#runtime) occurs exactly once in the features.
- [ ] 1.2 Behaviour. Bind the new steps in `steps/test_current_evidence.py` (new). Run the scenarios before implementation. Record each failing assertion against its expected behaviour and identify controls already passing. Resolve any missing steps or fixture errors first.

## 2. Current evidence and compatible history

- [ ] 2.1 Unit. In `unit/test_pytest_runner.py` (new), check setup, call and teardown reports against real coverage context formats. Require full node IDs, including embedded delimiters, and matching attempt bindings. Reject mismatches and give no case credit for a static context alone.
- [ ] 2.2 Unit. In `unit/test_current_evidence.py` (new), require every named case of every required kind independently of results. Check absent links, empty bindings, missing phases, skips, deselections, failures and mismatched or absent measurements. Confirm an optional skip permits progress.
- [ ] 2.3 Integration. In `integration/test_coverage_regions.py` and `integration/test_evidence_check.py`, measure two real pytest cases. Check the shared line and each distinct branch, a passing sibling with zero production hits and rejection of the same node's coverage from a prior run.
- [ ] 2.4 Unit. In `unit/test_reporter.py`, read a genuine version 3 record without rewriting it. Check preservation of compatible entries and extensions in version 4, invalid older entries, unsupported newer formats and byte-for-byte preservation on failed replacement.
- [ ] 2.5 Unit. In `unit/test_judge_entries.py`, compare verified and unverifiable version 3 scenario IDs with unchanged version 4 reuse without Git. Check full, diff and reused answers for changed IDs, scope, judge, schema, prompt, missing keys, wording edits, scenario removal and changed regions.
- [ ] 2.6 Unit. In `unit/test_cli.py`, check that failed mandatory evidence blocks questions, reuse, overrides, mutations and writes. Verify exit codes, unrelated lint diagnostics and prior bytes on early and late edits. Confirm a completed run with a surviving mutation saves findings and exits 1.
- [ ] 2.7 Add `pytest_runner.py` (new). Observe phase outcomes via `pytest_runtest_logreport` and read actual per-test coverage from the same run. Bind both outputs to one fresh attempt, project, scope and input version. Leave discovery, collection and selection unchanged. Run the runner controls from 2.1.
- [ ] 2.8 In `evidence.py`, compute a repeatable input version for the project and copy. In `coverage.py`, check the copy before and after pytest and attribute lines by case before combining regions. Run 2.3 and distinguish absent measurement from measured zero after excluding tests and helpers.
- [ ] 2.9 In `evidence.py`, derive expectations from existing links and require all three phases to pass with matching measurements. In `structural.py`, locate unmet kinds and identify each empty case at the untraced requirement. Run 2.2 and check that another test cannot hide a gap.
- [ ] 2.10 In `reporter.py`, migrate version 3 in memory and atomically replace the assessment only after a completed check. Preserve compatible history and extensions. Run 2.4 and verify that lint and aborted checks leave the original bytes intact.
- [ ] 2.11 Carry ordered scenario IDs alongside steps in `specs.py` and `index.py`. In `judge/__init__.py` and `judge/change.py`, verify legacy IDs against saved spec text and match scope, judge, prompt and schema before comparing obligations and regions. Run 2.5 and confirm unverified identity forces full judgement.
- [ ] 2.12 In `cli.py`, check judge configuration first, then lint and measure. Validate current passes before any verdict, reuse or override. Recheck inputs after measurement, after judgement and before saving mutation results. Run 2.6 and verify a mandatory stop gives zero judged or evidenced credit.
- [ ] 2.13 Behaviour. Run the real local CLI with a recording stub through the [exit scenario](proposal.md#exit-scenario). Check missing evidence before and after a good run, then repeat with passing tests unchanged. Compare exits and assessment bytes. Count pytest runs, stub questions, reported observations and mutation launches separately. Require fresh measurement and mutation checks with zero new questions on the passing repeat.

## 3. Definition of done

- [ ] 3.1 Run all 20 change scenarios to green, including the exact [exit command](proposal.md#exit-scenario). Show commands, output and exit codes.
- [ ] 3.2 Verify passing results for the full suite, lint and type checks on the final revision. Confirm strict OpenSpec validation and per-file lint for the changed paths.
- [ ] 3.3 Match every effective spec scenario to a passing behaviour test by ID and title. Check for missing or duplicate matches.
- [ ] 3.4 Independently review and simplify the diff. Fix every finding and check each correction against its regression test.
- [ ] 3.5 Run `openspec-verify-change` on the final diff and show the report. Resolve every critical issue and warning and verify omissions manually. Compare the implementation with the [linked designs](design.md#maps-to), [runtime paths](design.md#runtime) and [layer review](design.md#layer-review). Check for gaps and unnecessary forwarding layers. Repeat 3.1 through 3.5 after any fix.
- [ ] 3.6 Record recurring lessons or explicitly record none. Check the record against the failures and fixes from this change.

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
