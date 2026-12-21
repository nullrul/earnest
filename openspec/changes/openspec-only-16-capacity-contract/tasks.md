# Tasks

## 1. Behavior at the example boundary

- [ ] 1.1 Behavior. Preserve the independent cases as test inputs. Check their source against the unchanged [counter specification](/examples/capacity-counter/openspec/specs/remaining-capacity/spec.md), including positive and negative witnesses for all four scenarios.
- [ ] 1.2 Behavior. Write the [five scenarios](specs/capacity-contract/spec.md) and their steps with identical IDs and titles. Run the new step module and confirm each scenario fails because the validator is absent.

## 2. Validation and review

- [ ] 2.1 Unit. Test complete, failed, malformed and incomplete Lean output and the two required counterexamples. Run the new unit module before implementation.
- [ ] 2.2 Unit. Exercise exact version binding, including a changed decision, stale review, edited contract and missing evidence. Confirm the new tests need the verification code.
- [ ] 2.3 Integration. Exercise the example command on disposable files. Check ambiguous input, failed validation, changed inputs, refusal without a matching review and read-only verification. Confirm the command is still missing.
- [ ] 2.4 Implement the Lean boundary and evidence comparisons in `lean.py` (new). Run the unit module and confirm both requirements reach these operations.
- [ ] 2.5 Implement translation and validation in `validate.py` (new). Run `prepare` with real Lean. Confirm both required witnesses, agreement for the corrected translation and no frozen files. Check that the independent expectations never enter the candidate or program.
- [ ] 2.6 Obtain an independent technical review of the exact source, challenges, contract and fresh observations. Resolve disagreements and record the reviewed fingerprint. Stop on any unresolved requirement.
- [ ] 2.7 Pin only that reviewed version. Exercise exclusive freeze, verify and all refusal paths first in disposable copies. Run the new behavior and integration modules.
- [ ] 2.8 Create the reviewed version once in the example. Rerun verification with real Lean. Compare bytes before and after the repeat, and reject each changed input independently in copies.

## 3. Definition of done

- [ ] 3.1 Run all five scenarios and the [compound exit command](proposal.md#exit-scenario). Record commands, output, Lean build and exit statuses.
- [ ] 3.2 Confirm the full test suite, lint, type checks and build on the candidate. Keep the real Lean check separate from package CI.
- [ ] 3.3 Match each spec scenario to a passing test by ID and title. Confirm the required unit-test links exercise the implementation.
- [ ] 3.4 Review and simplify the diff independently, fix defects and repeat the affected checks.
- [ ] 3.5 Run `openspec-verify-change` on the final diff. Resolve every critical issue and warning and check omissions, the [runtime paths](design.md#runtime), layers and linked designs by hand.
- [ ] 3.6 Record recurring lessons in a test or guidance, or record none.

## Scope paths

```json
[
  "openspec/changes/openspec-only-16-capacity-contract/.openspec.yaml",
  "openspec/changes/openspec-only-16-capacity-contract/proposal.md",
  "openspec/changes/openspec-only-16-capacity-contract/design.md",
  "openspec/changes/openspec-only-16-capacity-contract/tasks.md",
  "openspec/changes/openspec-only-16-capacity-contract/specs/capacity-contract/spec.md",
  "packages/earnest/tests/features/capacity_contract.feature",
  "packages/earnest/tests/steps/test_capacity_contract.py",
  "packages/earnest/tests/unit/test_capacity_contract.py",
  "packages/earnest/tests/integration/test_capacity_contract.py",
  "packages/earnest/src/earnest/lean.py",
  "examples/capacity-counter/IndependentCases.json",
  "examples/capacity-counter/validate.py",
  "examples/capacity-counter/frozen-v1/Contract.lean",
  "examples/capacity-counter/frozen-v1/validation.json"
]
```
