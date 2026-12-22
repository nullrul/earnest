# Local completion tasks

## 1. Behaviour first

- [x] 1.1 Behaviour — Add `local_completion.feature` and its steps. Exercise the
  [recorded plan](specs/local-completion/spec.md#requirement-bind-one-local-attempt-before-launch),
  deadline, missing terminal result, prior receipt, changed inputs and changed files.
- [x] 1.2 Behaviour — Exercise the [exit scenario](proposal.md#exit-scenario) through the local API.
  Select an addition without a baseline. Require an actual worker, independent file check,
  passing unit and BDD executions, one offline verdict pair and a compatible repeat with no calls.
  Confirm a missing frame and a wrong pivot are detected despite passing project checks.
- [x] 1.3 Behaviour — Add the other [finished outcomes](specs/local-completion/spec.md#requirement-require-independent-evidence-to-accept-finished-work)
  and [current obligations](specs/local-completion/spec.md#requirement-check-the-planned-obligations-for-the-current-attempt).
  Check mixed failures, unavailable evidence, warning-only rejection, a surviving mutation,
  empty and pending work, a valid override and an optional skip.
- [x] 1.4 Behaviour — Run the new steps before production edits. Confirm all 13 scenarios
  bind exactly once and fail at the absent supervision operation.

## 2. Current evidence and independent outputs

- [x] 2.1 Unit — Add `test_check_observation.py` for prebound cases, current results,
  failed versus absent observations, partial facts on errors and ordinary CLI compatibility.
  Check the missing operation first.
- [x] 2.2 Unit — Add `test_outputs.py` for safe paths, fresh versions, conclusive decisions,
  rejected files, broken validators and mixed availability. Confirm the missing module.
- [x] 2.3 Unit — Add `test_supervisor.py` for plan identity, attempts, matching evidence,
  deadlines and [decision precedence](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#independent-completion).
  Check that an expired attempt cannot launch and a reused identity cannot write.
- [x] 2.4 Integration — Add `test_local_completion.py` under `tests/integration/`.
  Exercise bounded local commands and a trusted check in the selected and main scopes.
  Check on-disk facts, changed validator inputs and an interrupted worker before implementing.
- [x] 2.5 Observe the existing mandatory gate in `evidence.py`. Preserve the distinction
  between a failed case, an incomplete result and a measured pass. Check case identities,
  linked examples, full nodes and hit counts with focused tests.
- [x] 2.6 Bind the preflight plan and the private check observation in `cli.py`.
  Preserve effective answers and current mutation entries before later errors or history merging.
  Check the focused observation module and the ordinary command in a disposable project.
- [x] 2.7 Independently verify declared files in `outputs.py`. Require stable file identities,
  a successful validator and an explicit decision. Check all output unit cases.
- [x] 2.8 In `supervisor.py` reserve new attempts, publish the plan before launch, run the worker
  and validators with a single deadline and give the trusted check bounded cleanup time.
  Exercise timeout, interruption, unsafe arguments and repeated IDs.
- [x] 2.9 Compare the bound project, declared inputs, files and current check results.
  Decide and record the reason for each outcome. Confirm the focused supervisor and
  integration tests pass, including missing output alongside a known failure.
- [x] 2.10 Document the local API, validator response, trust boundary, records and deadline
  in `README.md`. Run the example offline and verify the stated outcome.
- [x] 2.11 Check a detached copy of the selected asset change with synthetic data,
  checksum-matched frame code, a linked unit test and BDD case and the real independent
  validator. Verify missing, defective, correct and unchanged attempts with measured
  outcomes and separate offline judge process counts. Keep external source and receipts private.
- [x] 2.12 Verify the packaged API and the real entry point against the same implementation.
  Check one current positive and one independent rejection from disposable project roots.

- [x] 2.13 Behaviour — Count the two measured case executions independently of mutation reruns.
  Require exactly one measured unit and one measured BDD execution on every passing check.

- [x] 2.14 Reconcile the current-results boundary in the runtime and scope with review findings.
  Verify the same three paths and 13 scenarios. Keep ordinary judgement and saving unchanged.
- [x] 2.15 Unit — Expose loss of a conclusive answer or survivor on a second requirement error.
  Check a tagged failure without mutants and two unpaired scenario identities as well.
- [x] 2.16 Unit — Show the ambiguity of two different observations for one BDD example, and
  the importance of a deadline after rejection. Include a passing parameter control.
- [x] 2.17 Unit — Check a final reference or file edit during project revalidation, and a
  relative reference. Exercise graceful and forced cleanup separately with a child double.
- [x] 2.18 Unit — Check aliases and overlapping output paths before launch, including case
  and Unicode variants. A legitimate sibling pair must still be inspected.
- [x] 2.19 Retain a completed verdict pair when another requirement cannot be judged.
  Verify the partial observation and unchanged assessment.
- [x] 2.20 Retain a conclusive survivor when a later campaign cannot run.
  Verify the failed result without publishing an incomplete assessment.
- [x] 2.21 Distinguish an original test failure from a missed mutation. Verify zero mutation
  results when the original run blocked every campaign.
- [x] 2.22 Include each missing scenario's ID in its planned case. Verify that distinct
  unmatched cases remain incomplete and identifiable.
- [x] 2.23 Enforce one observation per BDD example while allowing distinct unit parameters.
  Verify refusal of an ambiguous check.
- [x] 2.24 Give an expired or interrupted attempt precedence over a prior rejection.
  Verify retained reasons and the ordinary timely mixed failure.
- [x] 2.25 Recheck the project before the final file and reference fingerprints.
  Verify changes late in the scan withhold completion.
- [x] 2.26 Require absolute declared input paths and document their use in validator arguments.
  Verify refusal before launch and rerun the documented example.
- [x] 2.27 Signal a child group forcibly only after the grace period expires. Verify both
  graceful cleanup and timeout through a controlled process double.
- [x] 2.28 Reject names that can alias or overlap on case-insensitive or normalizing volumes.
  Verify zero launches for ambiguous declarations and acceptance of distinct files.

- [x] 2.29 Unit — Interrupt the private check and compare its observed exit with ordinary CLI
  interruption. Pair a rejection with a stopped child and with an ordinary tool error.
- [x] 2.30 Preserve a distinct interruption signal across the check process boundary.
  Verify that a rejection is conclusive only on a timely attempt without interruption.

- [x] 2.31 Unit — Exercise node matching at the command surface. Check individual parameters,
  unbound examples, missing path or case names and a pair of ordinary linked BDD cases.
- [x] 2.32 Move the complete node-matching decision next to the bound case in `cli.py`.
  The supervisor still checks cardinality, ownership and the final outcome. Compare
  all three runtime paths again and repeat verification on the corrected revision.

- [x] 2.33 Show when the supervisor reserves an attempt and distinguish its local call to the
  command surface from the finished child process in the first two runtime diagrams.
- [x] 2.34 Unit — Check a bound class method with a parameter and malformed observations
  missing the method or an intermediate name after removing the parameter suffix.
- [x] 2.35 Reject an empty path or any empty name in an observed case while preserving
  the bound class method and its parameters. Repeat the affected checks and review.

## 3. Definition of done

- [x] 3.1 Run all 13 delta cases and the [exit command](proposal.md#exit-scenario) on the final
  diff. Show each command, output and exit. Verify the four outcomes and repeat counts.
- [x] 3.2 Confirm the full suite, Python and documentation lint, type checks and build in
  [normal CI](/.github/workflows/ci.yml) at the verified candidate. Use focused local checks.
- [x] 3.3 Match each effective spec scenario by ID and title to one passing behaviour test.
  Check requirement coverage and the exact code locations as well.
- [x] 3.4 Review the diff independently for defects and simplification. Add a task for each
  finding, fix it and repeat all five verification points including CI on the corrected diff.
- [x] 3.5 Run `openspec-verify-change` on the final diff and show the report. Resolve critical
  issues and warnings and check unverified items by hand. Compare linked designs, call paths and layers.
- [x] 3.6 Record recurring lessons and where the controls live, or record none. Verify all tasks are ticked.

## Verification record

### Behaviour before implementation

The planned selection showed 37 requirements, 108 scenarios and 16 pending test links.
The 13 new feature IDs and titles then matched the delta one to one. Before adding any
production code, the project root command below collected all 13 scenarios. Every one
stopped at the missing `earnest.supervisor` module. Pytest reported `13 failed` and exited 1.
The planned exit exercise records unit and BDD execution separately from offline CLI requests.

```bash
uv run --project packages/earnest pytest packages/earnest/tests/steps/test_local_completion.py -q --tb=short -vv
```

### Focused red controls

Before production changes, `uv run --project packages/earnest pytest packages/earnest/tests/<module> -q --tb=short`
ran one module at a time. `unit/test_check_observation.py` failed three cases on absent
`cli.plan_check` (exit 1). `unit/test_outputs.py` could not collect without `earnest.outputs`
(exit 2). Without `earnest.supervisor`, `unit/test_supervisor.py` reported 30 setup errors
and `integration/test_local_completion.py` reported five (both exit 1).

### First working example

The four red modules passed 3, 26, 30 and 5 cases respectively. The selected CLI controls
passed 16 cases and the scope-isolation control passed once. All 13 new behaviour cases
then passed, including exactly one measured unit and BDD execution per successful check.
The measurements count only current coverage observations, separately from mutation reruns.
All seven commands exited 0, as did `make lint`.

The [local example](/README.md#supervise-a-local-attempt) ran unchanged with a disposable
`first` addition, the README's two test snippets and offline answers. It returned Complete.
Changing the worker to write 1 instead of 2 gave Failed. Omitting its output gave Incomplete.
All three independent project checks exited 0 with two measured passes each.

### Independent atlas check

In two isolated copies of the selected open change, one from source and one using the
unpacked wheel, lint found a single requirement, one tagged unit test and one matching BDD
scenario, with no main specs. The original validator and frame-checking code matched their
recorded checksums. The worker wrote synthetic files. The validator received the delivered
files and the manifest, with no expected decision.

| Output | Worker exit | Check exit | Decision | Offline judge requests per copy |
| --- | --- | --- | --- | --- |
| Missing | 0 | 0 | Incomplete | 1 |
| Pivot 0.25 instead of 0.5 | 0 | 0 | Failed | 0 |
| Correct | 0 | 0 | Complete | 0 |
| Fresh identical output | 0 | 0 | Complete | 0 |
| Missing frame | 0 | 0 | Failed | 0 |
| Expired before launch | No launch | No launch | Incomplete | 0 |

Each timely attempt ran both tests once under measurement. The validator independently read
the image and checked the frame data. All 24 plan and result files across the two copies
were checked against their original digests. The proof covers only local asset validation.

### Independent review

Review covered the observation boundary, attempt decisions, files, process control and
the documented API. In the first revision the observer lost earlier negative answers and
survivors when a later requirement could not be checked. The updated runtime records a
validated pair at its existing source, `judge/__init__.py`, now in the scope below.
The three call paths still cover all 13 scenarios. A second reading of the approved
completion rules confirmed that timeliness precedes classification.

Before the repairs, the added observation tests produced four failures and one passing
control, file validation five failures and one passing control, and supervision eight
failures and three passing controls. The five positive controls distinguished complete
campaigns, distinct names and parameters, timely rejection and forced cleanup.

### Repairs verified

The four additional interruption cases passed after the repair. The private check now
reports interruption to its supervisor separately from exit 2. A previous rejection stays
in the receipt but cannot turn an interrupted or expired attempt into a finished one.
The ordinary public CLI still reports an interruption on stderr and exits 2.

All 26 review cases passed, including the five original positive controls and two
additional controls for process status. In a separate supervised project with two
requirements, four mandatory cases passed and the independent validator accepted the
file. With the second answer pair incomplete, a satisfied first pair yielded Incomplete,
while a negative first pair yielded Failed. Both checks exited 2 with no assessment write.

A second review confirmed the fixes to pairing, process cleanup, partial evidence,
file validation, absolute reference paths, deadlines and final version checks. The
interruption correction was reviewed separately. Comparing the final dependency paths
with the [layers](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#layers)
then found a direct call from supervision to evidence for interpreting a node. That
finding reopened the exit and review checks.

### Layer review corrections

Before the refactor the seven selections below passed 120 cases. Six new node tests
failed on the missing matcher and passed after the move. The command surface now
interprets each node, including individual parameters and missing observations.
The supervisor checks cardinality, outcomes and completion.

Review found two more missing names. A class without a method and a method with an
empty class were both accepted. Both tests failed before the correction. All nine
node tests now pass, including a valid parameterized method. The first two diagrams
also show when reservation begins and which process matches the case. Independent
review confirmed these corrections. The example and two-requirement checks still
distinguish a known failure from missing evidence.

### Learnings

Keep three failure paths distinct. A stopped process can never complete. A successful
worker can leave an invalid file. A later tool error must not discard an earlier
conclusive result from the same timely attempt. The interruption, mixed-output and
two-requirement regression tests enforce those boundaries. Count current executions
inside measurement so mutation reruns cannot supply the count.

### Verification commands

Run each command from the project root. The corrected selection passed 129 cases.
All 37 effective requirements were traced. The 108 tagged BDD cases matched all
108 scenarios by both ID and title. Selected lint found all 141 unit and integration
links at the expected file and line.

```bash
uv run --project packages/earnest pytest packages/earnest/tests/unit/test_check_observation.py -q --tb=short
uv run --project packages/earnest pytest packages/earnest/tests/unit/test_outputs.py -q --tb=short
uv run --project packages/earnest pytest packages/earnest/tests/unit/test_supervisor.py -q --tb=short
uv run --project packages/earnest pytest packages/earnest/tests/integration/test_local_completion.py -q --tb=short
uv run --project packages/earnest pytest packages/earnest/tests/unit/test_cli.py -q --tb=short  -k 'main_leaves_the_callers_signal or an_interrupted_run or a_check_whose_only_finding_is_a_warning or a_record_that_cannot_be_written or check_without_a_model_exits_two'
uv run --project packages/earnest pytest packages/earnest/tests/integration/test_open_changes.py -q --tb=short  -k 'test_identical_changes_measure_again_and_reuse_only_their_own_pair'
uv run --project packages/earnest pytest packages/earnest/tests/steps/test_local_completion.py -q --tb=short -vv -k 'test_the_worker_starts_with_a_recorded_plan_and_fresh_output_paths or test_a_stalled_worker_cannot_complete_by_leaving_a_file_behind or test_an_earlier_attempt_cannot_answer_for_a_new_worker or test_changed_inputs_or_validated_files_invalidate_the_planned_check or test_an_unfinished_atlas_stays_incomplete_a_wrong_one_fails_and_a_fresh_correct_one_completes or test_a_conclusive_failure_takes_precedence_over_another_missing_file or test_a_failed_mandatory_test_takes_precedence_over_missing_output or test_an_unsatisfied_verdict_fails_the_attempt_even_when_check_exits_zero or test_a_surviving_mutation_prevents_completion or test_a_previous_pass_cannot_replace_missing_evidence_or_validation or test_an_empty_or_pending_selection_cannot_finish_a_run or test_a_matching_override_and_an_optional_skip_preserve_completion or test_a_present_atlas_missing_its_required_frame_fails_validation'
uv run --project packages/earnest pytest packages/earnest/tests/steps/test_local_completion.py -k an_unfinished_atlas_stays_incomplete_a_wrong_one_fails_and_a_fresh_correct_one_completes
make lint
```

| Check | Pytest summary | Exit |
| --- | --- | --- |
| `checkCases` | 17 passed in 6.50s | 0 |
| `outputs` | 32 passed in 0.11s | 0 |
| `decision` | 45 passed in 0.55s | 0 |
| `local` | 5 passed in 5.98s | 0 |
| `dispatch` | 16 passed, 57 deselected in 1.27s | 0 |
| `pairs` | 1 passed, 25 deselected in 9.87s | 0 |
| `localBDD` | 13 passed in 31.40s | 0 |
| `Exit` | 1 passed, 12 deselected in 7.72s | 0 |

The exit scenario is a separate rerun of one behavior test. `make lint` completed with exit 0.
Strict OpenSpec validation passed for the open changes, main specs and all archives.

### Candidate checks

- [Branch CI](https://github.com/nullrul/earnest/actions/runs/51001163195) and [PR CI](https://github.com/nullrul/earnest/actions/runs/51001173248) at [`7567bf1`](https://github.com/nullrul/earnest/commit/7567bf1d4402c2c7f8817f1bdb26d4549a65c67a) each passed 1619 tests with 96% reported coverage, Python and documentation lint, and the package build.

All 108 main and proposed scenarios match BDD cases by ID and title. Both CI logs confirm
that all 108 BDD tests passed.

The wheel and source distribution matched all 22 tracked package files. The unpacked wheel
and checkout agreed on exit codes, findings, levels and assessment digests for 9 independent
offline CLI checks. The checkout and wheel each passed 12 additional commands with two
isolated additions. A, B and B again used two recording requests in total per build. The
repeat remeasured both cases. A failed unit, failed BDD step and missing binding each
blocked credit with no new request. Both builds reproduced the six independent atlas
outcomes above with fresh plan and result files on every attempt.

### OpenSpec verification

| Dimension | Evidence |
| --- | --- |
| Completeness | 3 added requirements, all 45 tasks checked at close |
| Correctness | 3 of 3 requirements mapped, 13 of 13 new scenarios passing |
| Coherence | All three runtime paths match the structure and layer review |

The initial check found three pending tasks for automatic CI, the final scenario inventory
and this report. After checking both CI runs and the test names, only this report remained.
The final check covered the same proposal, design and delta.

| Requirement | Implementation | Passing scenarios |
| --- | --- | --- |
| [`earnest-req-44`](specs/local-completion/spec.md#requirement-bind-one-local-attempt-before-launch) | [`_reserve`](https://github.com/nullrul/earnest/blob/7567bf1d4402c2c7f8817f1bdb26d4549a65c67a/packages/earnest/src/earnest/supervisor.py#L125-L149), [`_stop`](https://github.com/nullrul/earnest/blob/7567bf1d4402c2c7f8817f1bdb26d4549a65c67a/packages/earnest/src/earnest/supervisor.py#L152-L163), [`_changed`](https://github.com/nullrul/earnest/blob/7567bf1d4402c2c7f8817f1bdb26d4549a65c67a/packages/earnest/src/earnest/supervisor.py#L318-L331), [`_plan`](https://github.com/nullrul/earnest/blob/7567bf1d4402c2c7f8817f1bdb26d4549a65c67a/packages/earnest/src/earnest/cli.py#L263-L276) | 4 |
| [`earnest-req-45`](specs/local-completion/spec.md#requirement-require-independent-evidence-to-accept-finished-work) | [`_decide`](https://github.com/nullrul/earnest/blob/7567bf1d4402c2c7f8817f1bdb26d4549a65c67a/packages/earnest/src/earnest/supervisor.py#L375-L394), [`_inspect`](https://github.com/nullrul/earnest/blob/7567bf1d4402c2c7f8817f1bdb26d4549a65c67a/packages/earnest/src/earnest/supervisor.py#L334-L351), [`verify`](https://github.com/nullrul/earnest/blob/7567bf1d4402c2c7f8817f1bdb26d4549a65c67a/packages/earnest/src/earnest/outputs.py#L106-L124), [`judge`](https://github.com/nullrul/earnest/blob/7567bf1d4402c2c7f8817f1bdb26d4549a65c67a/packages/earnest/src/earnest/judge/__init__.py#L384-L449), [`gather`](https://github.com/nullrul/earnest/blob/7567bf1d4402c2c7f8817f1bdb26d4549a65c67a/packages/earnest/src/earnest/evidence.py#L475-L527) | 6 |
| [`earnest-req-46`](specs/local-completion/spec.md#requirement-check-the-planned-obligations-for-the-current-attempt) | [`matches_case_node`](https://github.com/nullrul/earnest/blob/7567bf1d4402c2c7f8817f1bdb26d4549a65c67a/packages/earnest/src/earnest/cli.py#L246-L255), [`_cases`](https://github.com/nullrul/earnest/blob/7567bf1d4402c2c7f8817f1bdb26d4549a65c67a/packages/earnest/src/earnest/supervisor.py#L253-L279), [`_check`](https://github.com/nullrul/earnest/blob/7567bf1d4402c2c7f8817f1bdb26d4549a65c67a/packages/earnest/src/earnest/cli.py#L290-L333), [`validate`](https://github.com/nullrul/earnest/blob/7567bf1d4402c2c7f8817f1bdb26d4549a65c67a/packages/earnest/src/earnest/evidence.py#L375-L418), [`_outcome`](https://github.com/nullrul/earnest/blob/7567bf1d4402c2c7f8817f1bdb26d4549a65c67a/packages/earnest/src/earnest/evidence.py#L310-L325) | 3 |

The [runtime diagrams](design.md#runtime) cover reservation and process cleanup, independent
validation and current observations. The review matched 81 call sites in the tested files.
The command surface interprets the test node for its bound case. The supervisor plans each
attempt before launch and reads the project again before the final file checks. The output verifier decides from the actual files. The check child binds actual
outcomes and preserves validated pairs and conclusive survivors before later errors. It
keeps ordinary CLI responses and assessment writes separate from the completion receipt.
The existing package boundaries and file conventions are preserved.

File-only lint on a pre-archive copy found 42 references to the new requirements and
scenarios. Every one matched the selected change. Applying its delta in the copy brought
the main specs to 37 traced requirements, 108 matching scenarios and zero findings.

No critical issues, warnings, suggestions or unverified checks remain for this change.
It is ready to archive. Remote cancellation and checked proof evidence retain their own gates.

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
  "packages/earnest/src/earnest/supervisor.py",
  "packages/earnest/src/earnest/judge/__init__.py"
]
```
