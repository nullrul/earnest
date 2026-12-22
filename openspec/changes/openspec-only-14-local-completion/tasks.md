# Local completion tasks

## 1. Behaviour first

- [ ] 1.1 Behaviour — Add `local_completion.feature` and its steps. Exercise the
  [recorded plan](specs/local-completion/spec.md#requirement-bind-one-local-attempt-before-launch),
  deadline, missing terminal result, prior receipt, changed inputs and changed files.
- [ ] 1.2 Behaviour — Exercise the [exit scenario](proposal.md#exit-scenario) through the local API.
  Select an addition without a baseline. Require an actual worker, independent file check,
  passing unit and BDD executions, one offline verdict pair and a compatible repeat with no calls.
  Confirm a missing frame and a wrong pivot are detected despite passing project checks.
- [ ] 1.3 Behaviour — Add the other [finished outcomes](specs/local-completion/spec.md#requirement-require-independent-evidence-to-accept-finished-work)
  and [current obligations](specs/local-completion/spec.md#requirement-check-the-planned-obligations-for-the-current-attempt).
  Check mixed failures, unavailable evidence, warning-only rejection, a surviving mutation,
  empty and pending work, a valid override and an optional skip.
- [ ] 1.4 Behaviour — Run the new steps before production edits. Confirm all 13 scenarios
  bind exactly once and fail at the absent supervision operation.

## 2. Current evidence and independent outputs

- [ ] 2.1 Unit — Add `test_check_observation.py` for prebound cases, current results,
  failed versus absent observations, partial facts on errors and ordinary CLI compatibility.
  Check the missing operation first.
- [ ] 2.2 Unit — Add `test_outputs.py` for safe paths, fresh versions, conclusive decisions,
  rejected files, broken validators and mixed availability. Confirm the missing module.
- [ ] 2.3 Unit — Add `test_supervisor.py` for plan identity, attempts, matching evidence,
  deadlines and [decision precedence](/openspec/changes/openspec-only-0-design/design/architecture.md#independent-completion).
  Check that an expired attempt cannot launch and a reused identity cannot write.
- [ ] 2.4 Integration — Add `test_local_completion.py` under `tests/integration/`.
  Exercise bounded local commands and a trusted check in the selected and main scopes.
  Check on-disk facts, changed validator inputs and an interrupted worker before implementing.
- [ ] 2.5 Observe the existing mandatory gate in `evidence.py`. Preserve the distinction
  between a failed case, an incomplete result and a measured pass. Check case identities,
  linked examples, full nodes and hit counts with focused tests.
- [ ] 2.6 Bind the preflight plan and the private check observation in `cli.py`.
  Preserve effective answers and current mutation entries before later errors or history merging.
  Check the focused observation module and the ordinary command in a disposable project.
- [ ] 2.7 Independently verify declared files in `outputs.py`. Require stable file identities,
  a successful validator and an explicit decision. Check all output unit cases.
- [ ] 2.8 In `supervisor.py` reserve new attempts, publish the plan before launch, run the worker
  and validators with a single deadline and give the trusted check bounded cleanup time.
  Exercise timeout, interruption, unsafe arguments and repeated IDs.
- [ ] 2.9 Compare the bound project, declared inputs, files and current check results.
  Decide and record the reason for each outcome. Confirm the focused supervisor and
  integration tests pass, including missing output alongside a known failure.
- [ ] 2.10 Document the local API, validator response, trust boundary, records and deadline
  in `README.md`. Run the example offline and verify the stated outcome.
- [ ] 2.11 Check a detached copy of the selected asset change with synthetic data,
  checksum-matched frame code, a linked unit test and BDD case and the real independent
  validator. Verify missing, defective, correct and unchanged attempts with measured
  outcomes and separate offline judge process counts. Keep external source and receipts private.
- [ ] 2.12 Verify the packaged API and the real entry point against the same implementation.
  Check one current positive and one independent rejection from disposable project roots.

## 3. Definition of done

- [ ] 3.1 Run all 13 delta cases and the [exit command](proposal.md#exit-scenario) on the final
  diff. Show each command, output and exit. Verify the four outcomes and repeat counts.
- [ ] 3.2 Confirm the full suite, Python and documentation lint, type checks and build in
  [normal CI](/.github/workflows/ci.yml) at the verified candidate. Use focused local checks.
- [ ] 3.3 Match each effective spec scenario by ID and title to one passing behaviour test.
  Check requirement coverage and the exact code locations as well.
- [ ] 3.4 Review the diff independently for defects and simplification. Add a task for each
  finding, fix it and repeat all five verification points including CI on the corrected diff.
- [ ] 3.5 Run `openspec-verify-change` on the final diff and show the report. Resolve critical
  issues and warnings and check unverified items by hand. Compare linked designs, call paths and layers.
- [ ] 3.6 Record recurring lessons and where the controls live, or record none. Verify all tasks are ticked.

## Scope paths

```json
[
  "openspec/changes/openspec-only-14-local-completion/.openspec.yaml",
  "openspec/changes/openspec-only-14-local-completion/proposal.md",
  "openspec/changes/openspec-only-14-local-completion/design.md",
  "openspec/changes/openspec-only-14-local-completion/tasks.md",
  "openspec/changes/openspec-only-14-local-completion/specs/local-completion/spec.md",
  "README.md",
  "packages/earnest/tests/features/local_completion.feature",
  "packages/earnest/tests/steps/test_local_completion.py",
  "packages/earnest/tests/integration/test_local_completion.py",
  "packages/earnest/tests/unit/test_supervisor.py",
  "packages/earnest/tests/unit/test_outputs.py",
  "packages/earnest/tests/unit/test_check_observation.py",
  "packages/earnest/src/earnest/cli.py",
  "packages/earnest/src/earnest/evidence.py",
  "packages/earnest/src/earnest/outputs.py",
  "packages/earnest/src/earnest/supervisor.py"
]
```
