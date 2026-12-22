# Tasks

## 1. Behavior at the command boundary

- [x] 1.1 Behavior. Extend the existing outside-region control into [earnest-scn-44](specs/evidence-check/spec.md#scenario-the-code-that-a-requirements-tests-run-is-judged-and-broken). Run the named exit and check its real offline observations and mutations.
- [x] 1.2 Behavior. Bind [earnest-scn-45](specs/evidence-check/spec.md#scenario-an-inconclusive-mutation-run-cannot-establish-test-detection). Confirm the old behavior accepts an inconclusive result, then require exit 2 and byte-for-byte preservation.
- [x] 1.3 Behavior. Bind [earnest-scn-46](specs/spec-lint/spec.md#scenario-a-tagged-test-with-no-production-hits-leaves-a-gap-at-the-requirement). Compare the lint and check exits, location and level in a disposable project.
- [x] 1.4 Behavior. Bind [earnest-scn-47](specs/evidence-check/spec.md#scenario-results-that-lack-proof-of-test-detection-cannot-raise-the-evidence-level). Check a compatible pass, then verify that a legacy key leaves the level traced without rewriting history.
- [x] 1.5 Behavior. Exercise [earnest-scn-48](specs/evidence-check/spec.md#scenario-one-requirement-cannot-borrow-another-tests-mutation-detection) with two genuinely passing tests on the same line. Confirm that the project-wide result hides one survivor.

## 2. Focused controls and implementation

- [x] 2.1 Unit. Verify the subprocess command requests one mutation worker. Confirm the old invocation fails this assertion.
- [x] 2.2 Limit mutation workers launched by `gather`. Verify the command and the real fixture with one worker.
- [x] 2.3 Integration. Observe the implementation and test questions actually sent to the stub and compare their bodies against the tagged test. Run the focused integration test.
- [x] 2.4 Unit. Pin real detection, survival, no tests, skipped, unknown, interrupted, internal error, timeout and type-check outcomes. Check a mixed result and confirm the old false pass.
- [x] 2.5 Unit. Verify stale key rejection with compatible code, tests and tool. Confirm legacy passes fail the new control.
- [x] 2.6 Separate executable failures from incomplete outcomes and version their evidence key. Run the decision tests and the CLI controls again.
- [x] 2.7 Unit. Simulate unsuccessful tool exits with readable results. Verify they cannot establish detection. Check the mutation tool's recorded test scope, caller, worker limit and saved key.
- [x] 2.8 Bind mutation findings and passes to the linked tests of the affected requirement. Reject a failed process before reading its results. Run the shared-line scenario and existing controls.
- [x] 2.9 Integration. Compare the five rate-limit detections with the audit test on the same line. Check that both existing report scenarios name the extra survivor.
- [x] 2.10 Unit. Check literal paths in mutation statistics and settings. Verify the first incomplete result stops later mutation jobs. Confirm both failures before correcting them.
- [x] 2.11 Preserve literal paths and stop on incomplete mutation results. Check both controls and the real fixture. Compare the runtime diagram with the functions.
- [x] 2.12 Unit. When a requirement needs both test kinds, verify that one alone leaves an error at the heading and the other link clears it. Check both directions in lint.
- [x] 2.13 Link just these three requirements to focused unit tests. Check the linked regions and compare the file-only lint findings before and after. Leave unrelated gaps visible.
- [x] 2.14 Validate the deltas strictly and check changed files through the repository lint targets. Review the final scope and diff.
- [x] 2.15 Integration. Reproduce the failed check on the unchanged fixture. Observe which linked tests run mutations when only one requirement has a mutable line.
- [x] 2.16 Unit. Distinguish no target from a failed, timed-out or unreadable target check. Verify that neither a skipped job nor a sibling's result gives credit.
- [x] 2.17 Check the measured lines with the installed generator before starting a mutation job. Preserve all failures after the job starts. Verify the record and lint behavior through the CLI.
- [x] 2.18 Review. Confirm that the generator and job use the same installed tool. Require a failed job after a positive target check to leave the assessment unchanged.
- [x] 2.19 Review. Check that a mutation result missing a generated variant cannot give credit. Invalidate older passes that lacked the check.
- [x] 2.20 Review. Verify the module that owns each variant. Reject a positive target check followed by a job with no variants, while allowing a file with none beside a file with targets.
- [x] 2.21 Recheck the changed paths, runtime diagram, scenarios and reviews. Record the remaining project gates.
- [x] 2.22 Unit. Reproduce a live source edit during a later campaign with the CLI stub. Require exit 2, the affected requirement and an unchanged assessment.
- [x] 2.23 Unit. Remove one file’s variants from both outputs of a completed two-file fixture. Show that a real kill in the other file cannot establish detection.
- [x] 2.24 Unit. Test a mismatched isolated tool version under the default interpreter. Include earlier keys in the stale controls.
- [x] 2.25 Bind each campaign to its original inputs. Check the isolated version and independent per-file inventory. Verify all three regressions and update the runtime diagram.
- [x] 2.26 Review. Match the proposal’s description of a gap to the [required links](specs/spec-lint/spec.md#requirement-a-requirement-needs-a-tagged-test). Check the scope against the CLI scenario and the later [per-case checks](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design.md#change-sequence).

## 3. Definition of done

- [x] 3.1 Run all change scenarios including the named exit. Save commands, outputs and exit codes.
- [x] 3.2 Pass the full suite, lint and type checks.
- [x] 3.3 Confirm every spec scenario has a passing test.
- [x] 3.4 Independently review and simplify the diff and fix every defect.
- [x] 3.5 Run `openspec-verify-change` on the final diff. Resolve warnings, check omissions manually and verify the linked designs, layer review and runtime paths.
- [x] 3.6 Record recurring lessons or explicitly record none.

## Verification notes

On 2026-12-21 the bounded module runs passed 212 distinct cases. The original 182 cases all passed
after the repair. Twelve new controls and 18 additional judge scenarios also passed. All eight scenarios
in the two deltas passed. The exit command selected one test and returned 0. Its inner check returned 1
for the deliberate survivor.

A source comparison matched all 35 scenarios in the main specs with these modified blocks applied to
unique passing BDD tests by ID and title. Six additional BDD cases passed without scenario IDs. They
still need reconciliation in the BDD change. This comparison does not establish CLI support for selecting
an open change.

The local wheel ran the packaged fixture with a stub. Its repeat asked no new questions. Lint left
the assessment untouched. Weak tests produced findings at lines 5, 10, 15 and 19. Five incomplete
mutation cases returned 2 and preserved the previous assessment byte for byte.

[CI on the first draft](https://github.com/nullrul/earnest/actions/runs/50856038536) passed all 773 Python
tests, both lint jobs and the build at `adce506`. Three follow-up controls then exposed an edit during a
later job, a missing file’s variants and a mismatched isolated version. Each failed on that draft and
passed individually after correction. Both [branch CI](https://github.com/nullrul/earnest/actions/runs/50858670819)
and [pull request CI](https://github.com/nullrul/earnest/actions/runs/50858945332) passed 776 tests, the
two lint jobs and the build at `1b7d07a`. Independent review confirmed all three corrections. These
checks cover changes during the mutation phase. The initial file-only lint also identified 18 missing
unit-test links outside these three requirements. Separate commits repaired them.

At [`dc2baa3`](https://github.com/nullrul/earnest/commit/dc2baa366e62ea02550724ab6cb2b0c8a2e0a783),
[branch CI](https://github.com/nullrul/earnest/actions/runs/50862789552) and
[PR CI](https://github.com/nullrul/earnest/actions/runs/50862803635) each passed 792 tests, both lint jobs
and the build. The [exit command](proposal.md#exit-scenario) selected one scenario and returned 0.
The other five evidence scenarios and two spec lint scenarios in the deltas passed separately. The
five-file fixture reported missed mutations at lines 5, 10, 15 and 19 on both runs. The unchanged
repeat preserved the report and assessment. File-only lint left the assessment unchanged.

Root lint returned 0 for 21 requirements. Disconnecting each requirement’s unit-test links separately
in a disposable copy returned 1 and located the gap at the expected file and line. Restoring the links
returned 0. Independent review confirmed the mutation checks and identified a wording issue. The
[proposal](proposal.md#what-changes) now describes the gap when none of a requirement’s linked tests
reaches production code. Checking each required case separately belongs to change 10.

On 2026-12-21, OpenSpec 2.2.0 loaded all four artifacts and both modified specs at
[`660a7ec`](https://github.com/nullrul/earnest/commit/660a7ec184451fe786b3ad8b07ded530061da458).
Strict validation passed six active items and four archives. The only task left was recording this
review. All three requirements mapped to their implementation and all eight scenarios passed.
The comparison with the [runtime paths](design.md#runtime), linked designs and [layer review](design.md#layer-review)
found no remaining mismatch. The timeout case supplies an inconclusive result at the mutation boundary.
[Branch CI](https://github.com/nullrul/earnest/actions/runs/50865356715) and
[PR CI](https://github.com/nullrul/earnest/actions/runs/50865367450) each passed 792 tests, both lint jobs
and the build.

## Lessons

Keep the shared-line regression in the behavior suite. A second, stronger test exposes credit given to
the wrong requirement. The unit controls distinguish a completed run with survivors from an incomplete
run with readable results, and check that older evidence cannot earn credit under a different rule.
Keep one fixture with a targetless function and a mutable sibling. Check target availability before
launching a job and compare generated names against the report afterward. These controls distinguish
a job that was unnecessary from one that returned incomplete evidence. Compare both job outputs with
an independent inventory so a missing file cannot disappear from both sides of the comparison.

## Scope paths

```json
[
  "openspec/changes/openspec-only-9-code-from-coverage/.openspec.yaml",
  "openspec/changes/openspec-only-9-code-from-coverage/proposal.md",
  "openspec/changes/openspec-only-9-code-from-coverage/design.md",
  "openspec/changes/openspec-only-9-code-from-coverage/tasks.md",
  "openspec/changes/openspec-only-9-code-from-coverage/specs/evidence-check/spec.md",
  "openspec/changes/openspec-only-9-code-from-coverage/specs/spec-lint/spec.md",
  "packages/earnest/tests/features/evidence_check.feature",
  "packages/earnest/tests/steps/test_evidence_check.py",
  "packages/earnest/tests/features/spec_lint.feature",
  "packages/earnest/tests/steps/test_spec_lint.py",
  "packages/earnest/tests/unit/test_evidence.py",
  "packages/earnest/tests/integration/test_evidence_check.py",
  "packages/earnest/src/earnest/evidence.py",
  "packages/earnest/tests/unit/test_cli.py",
  "packages/earnest/tests/features/judge_check.feature"
]
```
