# Checked capacity proof tasks

## 1. Behaviour first

- [ ] 1.1 Behaviour — Copy all ten [scenarios](specs/capacity-proof/spec.md) to the feature with
  direct matching tags and titles. Check both directions against the selected change.
- [ ] 1.2 Behaviour — Exercise the new example command in disposable projects from the step
  definitions. Isolate the protocol fixture and require the real compiler for the
  [exit command](proposal.md#exit-scenario). Confirm all ten fail for the absent entry point.

## 2. Validation, checked proof and actual execution

- [ ] 2.1 Unit — Exercise compiler selection, the target theorem, diagnostic handling,
  proof and build identities and changes to compiled files. Confirm the new checks fail first.
- [ ] 2.2 Unit — Match test passes and calls separately, including partial, duplicate, stale,
  missing and unrelated rows, incorrect arguments, wrong answers, tool errors and a failed
  test alongside a gap. Check individual version changes. Confirm failure before implementation.
- [ ] 2.3 Integration — Exercise plan creation before launch, exclusive records, interruption,
  the shared deadline, changed inputs and receipt sections using the actual command. Confirm red.
- [ ] 2.4 Share fresh validation with the generator. Resolve one Lean build for both children.
  Supply the hand-written natural counter and check the existing contract verification and pin.
- [ ] 2.5 Generate and check the exact theorem, its type and assumptions with isolated modules.
  Use the same module in the driver. Run the compiler and identity unit controls.
- [ ] 2.6 Match independent observations to the plan in the output validator. Compare earlier
  and current versions without granting credit from a receipt. Run the result unit controls.
- [ ] 2.7 Reserve an attempt, publish the plan and bound both children in the supervisor.
  Retain observations across the validator boundary. Check the existing local decision tests.
- [ ] 2.8 Bind the four [original scenarios](/examples/capacity-counter/openspec/specs/remaining-capacity/spec.md#requirement-return-the-number-of-unoccupied-slots)
  and the additional unit case in the example. Check the example’s test links with file-only lint.
- [ ] 2.9 Connect the example command, candidate generation, independent check and observed
  pytest calls. Run the integration controls and all ten behavior scenarios. Check reasons and exits.
- [ ] 2.10 Run with pinned Lean against the current source and built package. Require validation,
  a checked theorem and five actual calls. Withhold the over-capacity BDD test while preserving
  the plan. Check the proof still passes and the missing test prevents a verified run.
- [ ] 2.11 Check submitted proofs and stale evidence in separate copies. Challenge the theorem
  with real Lean, including a failed term, an admission and a valid unrelated theorem.
  Change each bound version independently. Compare the original reviewed files before and after.
- [ ] 2.12 Document the example and its limits, then exercise the documented commands in new
  directories. Verify the three evidence sections and unchanged ordinary project behavior.

## 3. Definition of done

- [ ] 3.1 Run all ten delta scenarios and the [real exit command](proposal.md#exit-scenario)
  on the final change. Record commands, output, exit codes and distinct evidence.
- [ ] 3.2 Confirm the full suite, Python and documentation lint, type checks and build in
  [normal CI](/.github/workflows/ci.yml) at the verified candidate. Use focused local checks.
- [ ] 3.3 Match each effective scenario by ID and title to one passing BDD case and check
  every requirement and implementation location.
- [ ] 3.4 Review independently for defects and simplification. Add a task for each finding,
  fix it and repeat all five verification checks on the corrected diff.
- [ ] 3.5 Run `openspec-verify-change` on the final diff and show the report. Resolve critical
  issues and warnings and check unverified items by hand. Compare linked designs, call paths and layers.
- [ ] 3.6 Record recurring lessons and their controls or record none. Verify all tasks are checked.

## Verification record

Record protocol controls and real Lean results separately. The example grants no ordinary
project completion, remote cancellation or publication credit.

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
