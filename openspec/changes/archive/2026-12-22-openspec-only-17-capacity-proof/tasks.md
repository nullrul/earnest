# Checked capacity proof tasks

## 1. Behaviour first

- [x] 1.1 Behaviour — Copy all ten [scenarios](specs/capacity-proof/spec.md) to the feature with
  direct matching tags and titles. Check both directions against the selected change.
- [x] 1.2 Behaviour — Exercise the new example command in disposable projects from the step
  definitions. Isolate the protocol fixture and require the real compiler for the
  [exit command](proposal.md#exit-scenario). Confirm all ten fail for the absent entry point.

## 2. Validation, checked proof and actual execution

- [x] 2.1 Unit — Exercise compiler selection, the target theorem, diagnostic handling,
  proof and build identities and changes to compiled files. Confirm the new checks fail first.
- [x] 2.2 Unit — Match test passes and calls separately, including partial, duplicate, stale,
  missing and unrelated rows, incorrect arguments, wrong answers, tool errors and a failed
  test alongside a gap. Check individual version changes. Confirm failure before implementation.
- [x] 2.3 Integration — Exercise plan creation before launch, exclusive records, interruption,
  the shared deadline, changed inputs and receipt sections using the actual command. Confirm red.
- [x] 2.4 Share fresh validation with the generator. Resolve one Lean build for both children.
  Supply the hand-written natural counter and check the existing contract verification and pin.
- [x] 2.5 Generate and check the exact theorem, its type and assumptions with isolated modules.
  Use the same module in the driver. Run the compiler and identity unit controls.
- [x] 2.6 Match independent observations to the plan in the output validator. Compare earlier
  and current versions without granting credit from a receipt. Run the result unit controls.
- [x] 2.7 Reserve an attempt, publish the plan and bound both children in the supervisor.
  Retain observations across the validator boundary. Check the existing local decision tests.
- [x] 2.8 Bind the four [original scenarios](/examples/capacity-counter/openspec/specs/remaining-capacity/spec.md#requirement-return-the-number-of-unoccupied-slots)
  and the additional unit case in the example. Check the example’s test links with file-only lint.
- [x] 2.9 Connect the example command, candidate generation, independent check and observed
  pytest calls. Run the integration controls and all ten behavior scenarios. Check reasons and exits.
- [x] 2.10 Run with pinned Lean against the current source and built package. Require validation,
  a checked theorem and five actual calls. Withhold the over-capacity BDD test while preserving
  the plan. Check the proof still passes and the missing test prevents a verified run.
- [x] 2.11 Check submitted proofs and stale evidence in separate copies. Challenge the theorem
  with real Lean, including a failed term, an admission and a valid unrelated theorem.
  Change each bound version independently. Compare the original reviewed files before and after.
- [x] 2.12 Document the example and its limits, then exercise the documented commands in new
  directories. Verify the three evidence sections and unchanged ordinary project behavior.

- [x] 2.13 Unit — Distinguish an unavailable proof checker or missing module from rejection. Confirm both cases fail first.
- [x] 2.14 Unit — Preserve a nonzero driver exit even with unreadable stdout. Check that the case fails.
- [x] 2.15 Integration — Check a fresh build under an aliased temporary parent. Resolve the private path once and preserve artifact checks.
- [x] 2.16 Integration — Report a failing BDD setup as a failure even before steps run. Keep the full scenario identity and call mandatory for a pass.
- [x] 2.17 Check the compiler result from the first real exit attempt. Repair the generated theorem or witness as needed and repeat real verification.
- [x] 2.18 Unit — Check that an observation for another toolchain cannot stand for this planned compiler, even with well-formed version fields.
- [x] 2.19 Use one rejection exception name in the checker, example and unit tests. Verify the adjusted callers.

- [x] 2.20 Integration — Interrupt the example’s test run after a recorded failure. Require Incomplete and retain partial observations.
- [x] 2.21 Integration — Keep an unrelated optional skip from defeating the five complete planned cases. Reject extra or mismatched counter calls.
- [x] 2.22 Integration — Resubmit a current proof through an aliased parent. Keep a redirected leaf ineligible.

- [x] 2.23 Integration — Let one valid scenario tag coexist with a non-ID tag. Keep duplicate and mismatched IDs ineligible.

- [x] 2.24 Integration — Distinguish an optional teardown skip from an absent required pass. Continue to require every planned call.
- [x] 2.25 Unit — Compare receipts missing the same version key. Report the absent field and check the input subset separately during execution.
- [x] 2.26 Keep a single immutable table of expected cases for the test modules, independent of production. Confirm all five bindings again.
- [x] 2.27 Recompute the plan and executable identities independently from the observed inputs in the source and wheel exercises.

- [x] 2.28 Integration — Keep the full integration controls while removing the 15 unwanted links to requirements that specify unit evidence. Repeat file-only lint and all behavior checks.

## 3. Definition of done

- [x] 3.1 Run all ten delta scenarios and the [real exit command](proposal.md#exit-scenario)
  on the final change. Record commands, output, exit codes and distinct evidence.
- [x] 3.2 Confirm the full suite, Python and documentation lint, type checks and build in
  [normal CI](/.github/workflows/ci.yml) at the verified candidate. Use focused local checks.
- [x] 3.3 Match each effective scenario by ID and title to one passing BDD case and check
  every requirement and implementation location.
- [x] 3.4 Review independently for defects and simplification. Add a task for each finding,
  fix it and repeat all five verification checks on the corrected diff.
- [x] 3.5 Run `openspec-verify-change` on the final diff and show the report. Resolve critical
  issues and warnings and check unverified items by hand. Compare linked designs, call paths and layers.
- [x] 3.6 Record recurring lessons and their controls or record none. Verify all tasks are checked.

## Verification record

Record protocol controls and real Lean results separately. The example grants no ordinary
project completion, remote cancellation or publication credit.

### Behavior before implementation

Each of the ten new scenario IDs and titles in the [spec](specs/capacity-proof/spec.md) matches one
[feature case](/packages/earnest/tests/features/capacity_proof.feature). Before `prove.py` existed,
`uv run --project packages/earnest pytest packages/earnest/tests/steps/test_capacity_proof.py -q --tb=short -vv`
returned 1 with `10 failed`. Each case reached `RuntimeError: missing counter command`.
File-only lint in the example also returned 1 for the missing unit link and four scenario links.

### Focused controls before implementation

The unit module returned 1 with `66 failed` on the missing executable argument, proof,
execution matching, version comparison and supervision APIs. The integration module
returned 1 with `10 errors`. Every setup reached the missing command in the example.
These checks use the offline protocol fixture. The exit and compiler controls require real Lean.

### Contract and example links

The extra integration control submitted a proof with a current header and extra declarations.
It first reached the same missing command as the ten earlier integration controls.

With pinned Lean 4.19.0, `uv run --project packages/earnest python examples/capacity-counter/validate.py verify`
returned 0. The evidence matched all 26 independent cases and the reviewed fingerprint.
The weak, overstrict and corrected relations disagreed with 10, 5 and 0 cases respectively.
The original spec, challenge file, contract and validation record remained byte-for-byte unchanged.
The three existing contract modules passed 35 unit, 12 integration and 5 behavior checks.

From `examples/capacity-counter`, `earnest lint` returned 0 with one traced requirement.
The CLI index matched the unit tag in `tests/test_counter.py` and all four original scenario
IDs in `tests/remaining.feature`. This file-only check supplies no execution credit.

### Review corrections

The first exit with Lean 4.19.0 returned 1 even though Lean accepted the proof. Running
`#print axioms` on the theorem and both natural subtraction lemmas showed the single
[standard assumption](https://lean-lang.org/doc/reference/latest/Axioms) `propext`.
The checker now accepts exactly that report or an empty assumption set. It still rejects
admissions and any additional assumption. The reviewed contract and generated proof term stayed fixed.
The same exit command then passed, including the withheld case.

Targeted review checks exposed five unit failures and four passing controls. Interrupted compiler
output and missing imports had looked like invalid proofs. An unreadable output had hidden a driver's
nonzero exit. The supervisor had accepted a different compiler version. The last failing control
covered the standard assumption above. The corrected unit module passed all 75 cases, including
mismatched and incomplete reports.

Two more failing examples passed after resolving the fresh build's temporary parent and retaining
the exact planned node on setup failure. A failed setup still grants no successful execution.
The original local supervisor and output checks passed 45 and 32 cases, with five integration cases.

### Complete and interrupted test runs

Nine further controls first returned five failures and four passes. Interruption after a
failed assertion had looked like a completed failure. A non-ID tag and an optional skip
had blocked correct executions. A repeated ID had passed after tag normalization. A proof
at a regular file below an aliased parent had been reported missing.

The corrected integration module passed 22 cases, including all nine controls. The supervisor
keeps earlier observations on interruption. It checks every invocation, even if an extra
one came from a skipped test. It resolves the submission parent while retaining the check
on the file itself. Pairing now checks direct tags before pytest-bdd normalizes them.
The proof module's 75 unit cases, ten behavior cases and pinned Lean exit all passed.

### Final review controls

An optional teardown skip first blocked an otherwise complete run. The corrected validator
accepts the unrelated skip and still refuses a sixth counter call. Two version tests first
failed because comparing the union of keys missed a version absent from both receipts.
The comparison now checks all 19 fields and checks just the 11 inputs during execution.
All six targeted checks passed. The three modules now share one immutable table of expected
cases, independent of production. The 76 unit, 24 integration and ten behavior cases passed
after consolidation.

The [documented commands](/README.md#verify-the-capacity-counter-with-lean) produced two
fresh Verified receipts with the same checked build and five calls each. The documented exit
test also passed with the real compiler. The original example files and assessment stayed intact.

### Independent Lean and wheel checks

The first wheel harness left out a bundled text file required on import. Including both
text files in its package comparison fixed the harness. The actual wheel already contained both.

On both the checkout and the wheel, the offline controls checked 12 distinct attempts with
Lean 4.19.0 at commit `6caaee842e94`. Each set rebuilt the executable identity from the
compiler, compiled module and driver, recomputed the plan binding and checked seven comparisons
per version field. No attempt reused a result. Both sets produced the same proof source
`sha256:ad5375c32c898bcc947e811d4f9ab9ebadacb27fc93b24fcf76ef463f38028d5`.

| Input or control | Result on each package |
| --- | --- |
| New proof, unchanged resubmission, restored inputs | Verified three times with five actual calls each |
| Over-capacity binding withheld, spec and plan retained | Checked proof, four calls, Incomplete |
| Missing proof | Verified contract, missing proof, Incomplete |
| Invalid reasoning, admission or proof of a separate counter | Three rejections without execution |
| Edited requirement or frozen contract | Validation failed twice before proof or execution |
| Equivalent implementation edit or changed test source | Two stale proofs, Incomplete |

The separate compiler exercise accepted the theorem and its exact witness. It rejected a
bad term and an admission with warnings as errors. A permissive control exposed `sorryAx`.
Lean accepted an unrelated theorem in isolation, then rejected it at the required witness.
The checker independently rejected all three bad proofs. Repeating the five calls through
the checked driver produced 1, 3, 0, 0 and 0 in the planned order.

### Verification commands

Run from the repository root with the pinned compiler on PATH. The nine focused modules returned 244 passes.
The protocol fixture checks response handling. Only the explicit exit invokes Lean.

```bash
uv run --project packages/earnest pytest packages/earnest/tests/unit/test_capacity_proof.py -q --tb=short
uv run --project packages/earnest pytest packages/earnest/tests/integration/test_capacity_proof.py -q --tb=short
uv run --project packages/earnest pytest packages/earnest/tests/unit/test_capacity_contract.py -q --tb=short
uv run --project packages/earnest pytest packages/earnest/tests/integration/test_capacity_contract.py -q --tb=short
uv run --project packages/earnest pytest packages/earnest/tests/steps/test_capacity_contract.py -q --tb=short -vv
uv run --project packages/earnest pytest packages/earnest/tests/unit/test_outputs.py -q --tb=short
uv run --project packages/earnest pytest packages/earnest/tests/unit/test_supervisor.py -q --tb=short
uv run --project packages/earnest pytest packages/earnest/tests/integration/test_local_completion.py -q --tb=short
uv run --project packages/earnest pytest packages/earnest/tests/steps/test_capacity_proof.py -q --tb=short -vv -k 'test_an_unverified_contract_stops_generation or test_only_a_complete_valid_proof_earns_credit or test_a_theorem_about_a_separate_counter_gives_no_credit or test_an_unavailable_checker_leaves_the_proof_unverified or test_a_change_to_any_proof_input_invalidates_the_earlier_evidence or test_lean_verifies_the_actual_executable_counter_while_missing_behavior_evidence_still_blocks_completion or test_only_current_calls_to_the_planned_executable_count or test_a_wrong_result_or_a_failed_required_test_rejects_the_run or test_a_stopped_attempt_cannot_supply_executable_evidence or test_every_invocation_still_needs_a_matching_test_pass'
EARNEST_TEST_REAL_LEAN=1 uv run --project packages/earnest pytest packages/earnest/tests/steps/test_capacity_proof.py -k lean_verifies_the_actual_executable_counter_while_missing_behavior_evidence_still_blocks_completion
make lint
```

| Check | Pytest summary | Exit |
| --- | --- | --- |
| `compiler` | 76 passed in 2.48s | 0 |
| `attempt` | 24 passed in 26.04s | 0 |
| `contract` | 35 passed in 0.17s | 0 |
| `frozen` | 12 passed in 0.61s | 0 |
| `counterBDD` | 5 passed in 0.19s | 0 |
| `outputs` | 32 passed in 0.12s | 0 |
| `decision` | 45 passed in 0.52s | 0 |
| `local` | 5 passed in 7.18s | 0 |
| `proofBDD` | 10 passed in 18.92s | 0 |
| `Exit` | 1 passed, 9 deselected in 4.09s | 0 |

The exit scenario is a separate rerun of one behavior test. `make lint` completed with exit 0.
Strict OpenSpec validation passed for the open changes, main specs and all archives.

### Final checks on the selected requirements

The first selected lint reported 15 unwanted integration tags. The requirements need unit
evidence. Removing only those comments retained every integration assertion and all 24 cases.
Lint then traced all 41 requirements through 165 test links and 118 one-to-one BDD links
with zero findings. These numbers include the selected change.

Independent reviewers checked the four [runtime paths](design.md#runtime), actual entry points,
checked build, three evidence sections, readable controls and matching scope. They found no
pass-through layer. The review tasks above record the findings and corrections. A separate
readback confirmed the final commands, corrected controls, preserved integration tests and
all ten scenario links. The counter uses the existing local supervisor boundaries. It
provides no remote cancellation evidence.

### Lessons

A compiler fixture cannot establish which assumptions the actual theorem uses. Keep the
real compiler exit and direct witness checks separate from the protocol tests. Preserve
each execution phase, the build and the independent plan even on a partial run. The new
regression controls cover these cases. No further shared process change was identified.

### Candidate checks

- [Branch CI](https://github.com/nullrul/earnest/actions/runs/51019197675) and [PR CI](https://github.com/nullrul/earnest/actions/runs/51019214289) at [`7578a22`](https://github.com/nullrul/earnest/commit/7578a22a45e2cc3016ce54832e0c5084664f43f3) each passed 1729 tests with 95% reported coverage, Python and documentation lint, and the package build.

All 118 main and proposed scenarios match BDD cases by ID and title. Both CI logs confirm
that all 118 BDD tests passed.

The wheel and source distribution matched all 22 tracked package files. The unpacked wheel
and checkout agreed on exit codes, findings, levels and assessment digests for 9 independent
offline CLI checks. The checkout and wheel also produced the same results on the following independent
Lean 4.19.0 checks. Each column covers twelve attempts on a new set of scratch paths.

| Input or operation | Checkout | Wheel |
| --- | --- | --- |
| First generation, resubmission, restoration | Verified, five calls each | Verified, five calls each |
| Over-capacity test withheld | Incomplete, proof checked, four calls | Incomplete, proof checked, four calls |
| No proof | Incomplete | Incomplete |
| Invalid proof, admission, theorem for another function | Failed, zero calls | Failed, zero calls |
| Changed wording or altered frozen contract | Failed validation | Failed validation |
| Stale candidate or changed implementation | Incomplete | Incomplete |

The same executable ran the required examples in each successful attempt. For the
[verified candidate](https://github.com/nullrul/earnest/commit/7578a22a45e2cc3016ce54832e0c5084664f43f3):

- Proof digest `sha256:ad5375c32c898bcc947e811d4f9ab9ebadacb27fc93b24fcf76ef463f38028d5`
- Executable digest `sha256:088c1e7c0f520df50d561c7feb46f36b36977b10c3d4aa52abcd1fde50f92418`
- Wheel digest `sha256:8692c4d43ae6c1bd15e7993812d3674c1f620a2c401ce2b6624309f183b6ff8d`

The separate negative control compiled a theorem for another function and then asked
Lean to use it for the actual counter. The required consumer rejected the theorem.

### OpenSpec verification

| Dimension | Evidence |
| --- | --- |
| Completeness | 4 added requirements, all 36 tasks checked at close |
| Correctness | 4 of 4 requirements mapped, 10 of 10 new scenarios passing |
| Coherence | All four runtime paths match the structure and layer review |

The first check left the CI run, scenario inventory and verification report open. The next
check left only this report. The final check covers the same changes and tested inputs.

| Requirement | Implementation | Passing scenarios |
| --- | --- | --- |
| [`earnest-req-47`](specs/capacity-proof/spec.md#requirement-check-the-theorem-on-the-actual-counter) | [`verified_inputs`](https://github.com/nullrul/earnest/blob/7578a22a45e2cc3016ce54832e0c5084664f43f3/examples/capacity-counter/validate.py#L189-L201), [`generate`](https://github.com/nullrul/earnest/blob/7578a22a45e2cc3016ce54832e0c5084664f43f3/examples/capacity-counter/prove.py#L123-L159), [`_source`](https://github.com/nullrul/earnest/blob/7578a22a45e2cc3016ce54832e0c5084664f43f3/examples/capacity-counter/prove.py#L96-L100), [`_submission_issue`](https://github.com/nullrul/earnest/blob/7578a22a45e2cc3016ce54832e0c5084664f43f3/examples/capacity-counter/prove.py#L103-L120), [`check_proof`](https://github.com/nullrul/earnest/blob/7578a22a45e2cc3016ce54832e0c5084664f43f3/packages/earnest/src/earnest/lean.py#L271-L303), [`_check_lean`](https://github.com/nullrul/earnest/blob/7578a22a45e2cc3016ce54832e0c5084664f43f3/packages/earnest/src/earnest/lean.py#L218-L235) | 4 |
| [`earnest-req-48`](specs/capacity-proof/spec.md#requirement-bind-proof-evidence-to-exact-versions) | [`run`](https://github.com/nullrul/earnest/blob/7578a22a45e2cc3016ce54832e0c5084664f43f3/examples/capacity-counter/prove.py#L48-L93), [`_build`](https://github.com/nullrul/earnest/blob/7578a22a45e2cc3016ce54832e0c5084664f43f3/packages/earnest/src/earnest/lean.py#L246-L247), [`_require_current`](https://github.com/nullrul/earnest/blob/7578a22a45e2cc3016ce54832e0c5084664f43f3/packages/earnest/src/earnest/lean.py#L250-L268), [`stale_fields`](https://github.com/nullrul/earnest/blob/7578a22a45e2cc3016ce54832e0c5084664f43f3/packages/earnest/src/earnest/outputs.py#L147-L152) | 1 |
| [`earnest-req-49`](specs/capacity-proof/spec.md#requirement-verify-every-planned-execution-independently) | [`supervise_counter`](https://github.com/nullrul/earnest/blob/7578a22a45e2cc3016ce54832e0c5084664f43f3/packages/earnest/src/earnest/supervisor.py#L603-L658), [`observe`](https://github.com/nullrul/earnest/blob/7578a22a45e2cc3016ce54832e0c5084664f43f3/examples/capacity-counter/prove.py#L253-L285), [`_Observer`](https://github.com/nullrul/earnest/blob/7578a22a45e2cc3016ce54832e0c5084664f43f3/examples/capacity-counter/prove.py#L162-L250), [`invoke_counter`](https://github.com/nullrul/earnest/blob/7578a22a45e2cc3016ce54832e0c5084664f43f3/packages/earnest/src/earnest/lean.py#L306-L325), [`assess_counter`](https://github.com/nullrul/earnest/blob/7578a22a45e2cc3016ce54832e0c5084664f43f3/packages/earnest/src/earnest/outputs.py#L196-L236) | 2 |
| [`earnest-req-50`](specs/capacity-proof/spec.md#requirement-decide-the-counter-run-from-three-independent-results) | [`_CounterAttempt`](https://github.com/nullrul/earnest/blob/7578a22a45e2cc3016ce54832e0c5084664f43f3/packages/earnest/src/earnest/supervisor.py#L457-L600), [`_run`](https://github.com/nullrul/earnest/blob/7578a22a45e2cc3016ce54832e0c5084664f43f3/packages/earnest/src/earnest/supervisor.py#L172-L199), [`_interrupts`](https://github.com/nullrul/earnest/blob/7578a22a45e2cc3016ce54832e0c5084664f43f3/packages/earnest/src/earnest/supervisor.py#L406-L417), [`verify`](https://github.com/nullrul/earnest/blob/7578a22a45e2cc3016ce54832e0c5084664f43f3/packages/earnest/src/earnest/outputs.py#L107-L125), [`_publish`](https://github.com/nullrul/earnest/blob/7578a22a45e2cc3016ce54832e0c5084664f43f3/packages/earnest/src/earnest/supervisor.py#L116-L120) | 3 |

The [runtime review](design.md#runtime) matched 49 implementation references and 61 call
sites. The example verifies the frozen inputs, supplies the proof for the actual counter
and asks Lean to check it. The supervisor binds the expected executions before launching
them. The verifier checks the observed inputs, actual outputs and evidence versions.
The result keeps contract validation, checked proof and test outcomes separate.

File-only lint on a pre-archive copy found 34 references to the new requirements and
scenarios. Every one matched the selected change. Applying its delta in the copy brought
the main specs to 41 traced requirements, 118 matching scenarios and zero findings.

No critical issues, warnings, suggestions or unverified checks remain for this change.
It is ready to archive. This evidence covers the example and local supervision only.

## Scope paths

```json
[
  "openspec/changes/openspec-only-17-capacity-proof/.openspec.yaml",
  "openspec/changes/openspec-only-17-capacity-proof/proposal.md",
  "openspec/changes/openspec-only-17-capacity-proof/design.md",
  "openspec/changes/openspec-only-17-capacity-proof/tasks.md",
  "openspec/changes/openspec-only-17-capacity-proof/specs/capacity-proof/spec.md",
  "README.md",
  "examples/capacity-counter/Counter.lean",
  "examples/capacity-counter/validate.py",
  "examples/capacity-counter/prove.py",
  "examples/capacity-counter/tests/remaining.feature",
  "examples/capacity-counter/tests/test_counter.py",
  "packages/earnest/src/earnest/lean.py",
  "packages/earnest/src/earnest/outputs.py",
  "packages/earnest/src/earnest/supervisor.py",
  "packages/earnest/tests/features/capacity_proof.feature",
  "packages/earnest/tests/steps/test_capacity_proof.py",
  "packages/earnest/tests/unit/test_capacity_proof.py",
  "packages/earnest/tests/integration/test_capacity_proof.py",
  "packages/earnest/tests/fixtures/capacity-checker/lean.py",
  "packages/earnest/tests/capacity_proof_support.py"
]
```
