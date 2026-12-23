# Tasks

## 1. Behavior at the example boundary

- [x] 1.1 Behavior. Preserve the independent cases as test inputs. Check their source against the unchanged [counter specification](/examples/capacity-counter/openspec/specs/remaining-capacity/spec.md), including positive and negative witnesses for all four scenarios.
- [x] 1.2 Behavior. Write the [five scenarios](specs/capacity-contract/spec.md) and their steps with identical IDs and titles. Run the new step module and confirm each scenario fails because the validator is absent.

## 2. Validation and review

- [x] 2.1 Unit. Test complete, failed, malformed and incomplete Lean output and the two required counterexamples. Run the new unit module before implementation.
- [x] 2.2 Unit. Exercise exact version binding, including a changed decision, stale review, edited contract and missing evidence. Confirm the new tests need the verification code.
- [x] 2.3 Integration. Exercise the example command on disposable files. Check ambiguous input, failed validation, changed inputs, refusal without a matching review and read-only verification. Confirm the command is still missing.
- [x] 2.4 Implement the Lean boundary and evidence comparisons in `lean.py` (new). Run the unit module and confirm both requirements reach these operations.
- [x] 2.5 Implement translation and validation in `validate.py` (new). Run `prepare` with real Lean. Confirm both required witnesses, agreement for the corrected translation and no frozen files. Check that the independent expectations never enter the candidate or program.
- [x] 2.6 Integration. Keep all 26 case IDs but remove the permitted or forbidden witness for a specified scenario in a copy. Demonstrate the missing coverage goes unnoticed.
- [x] 2.7 Unit. Supply a wrong candidate decision alongside both faulty translations. Show that a failed comparison omits the other disagreements.
- [x] 2.8 Require the specified permitted result and a forbidden alternative for each scenario. Run the new integration cases and confirm the missing scenario is identified before Lean.
- [x] 2.9 Report every disagreement by translation on a failed comparison. Run the focused unit cases and verify that no failure can supply accepted evidence.
- [x] 2.10 Obtain an independent technical review of the exact source, challenges, contract and fresh observations. Resolve disagreements and record the reviewed fingerprint. Stop on any unresolved requirement.
- [x] 2.11 Pin only that reviewed version. Exercise exclusive freeze, verify and all refusal paths first in disposable copies. Run the new behavior and integration modules.
- [x] 2.12 Create the reviewed version once in the example. Rerun verification with real Lean. Compare bytes before and after the repeat, and reject each changed input independently in copies.

- [x] 2.13 Align the [operation table](design.md#structure) and runtime diagrams with case validation, input rechecks and review before writing. Compare the call order with both modules and rerun the exit and behavior checks.

## 3. Definition of done

- [x] 3.1 Run all five scenarios and the [compound exit command](proposal.md#exit-scenario). Record commands, output, Lean build and exit statuses.
- [x] 3.2 Confirm the full test suite, lint, type checks and build on the candidate. Keep the real Lean check separate from package CI.
- [x] 3.3 Match each spec scenario to a passing test by ID and title. Confirm the required unit-test links exercise the implementation.
- [x] 3.4 Review and simplify the diff independently, fix defects and repeat the affected checks.
- [x] 3.5 Run `openspec-verify-change` on the final diff. Resolve every critical issue and warning and check omissions, the [runtime paths](design.md#runtime), layers and linked designs by hand.
- [x] 3.6 Record recurring lessons in a test or guidance, or record none.

## Verification notes

An independent technical review compared the requirement, all four scenario texts, 26 independent cases
and the generated contract. The reviewer recomputed all 78 decisions and the evidence fingerprint.
Lean 4.19.0 build `6caaee842e94` found 10 disagreements in the permissive translation, 5 in the
overstrict one and none in the corrected relation. Both the original and the corrected validator
produced the same successful evidence. The review found no unresolved rule.

Reviewed version 1 fingerprint `sha256:e5c4557b70a3c808c2ea0f3d43b6c256ce40068a3850c4cf75131eb983271a77`.
This review covers the contract and its evidence. A proof of the executable and its behavior tests
remain separate work.

### Reproduce the checks

At the repository root with the reviewed Lean build on PATH, run the [exit command](proposal.md#exit-scenario).
The validator exited 0 with the reviewed fingerprint and the disagreement counts above. The selected
behavior test printed `1 passed, 4 deselected` and exited 0. Two more fresh verifications left the
inputs and both frozen files byte-for-byte unchanged, including their modification times.

Run the package checks individually. These tests replace the Lean process, so the real run above is required.

```bash
uv run --project packages/earnest pytest packages/earnest/tests/steps/test_capacity_contract.py
uv run --project packages/earnest pytest packages/earnest/tests/integration/test_capacity_contract.py
uv run --project packages/earnest pytest packages/earnest/tests/unit/test_capacity_contract.py --cov=earnest.lean --cov-context=test --cov-branch
```

All three exited 0 with 5, 12 and 35 passing cases respectively. All five scenario IDs and titles match
the passing behavior tests. Coverage measured all 86 statements and 22 branches in `lean.py`.
All ten cases of the five tagged unit tests reached the relevant Lean invocation, comparison or review checks.

### Lessons

Independent review found that 26 case IDs could conceal a lost example and an error could hide
other disagreements. The integration tests now remove each zero-capacity witness in turn and check
the exact 78 ordered questions after an answer edit. The unit tests require the error to list all
three translations' disagreements. In disposable copies, real verification refused altered inputs,
a changed record, an incomplete version and attempted overwrites.

A final independent comparison found that the diagrams omitted the case checks and the fresh
review check before writing. The corrected [runtime](design.md#runtime) matches both modules.
The exit command and all five behavior tests passed again after the correction.

### Candidate checks

- [Branch CI](https://github.com/nullrul/earnest/actions/runs/50893205336) and [PR CI](https://github.com/nullrul/earnest/actions/runs/50893222191) at [`a80ab69`](https://github.com/nullrul/earnest/commit/a80ab699e07847c12bf6eacd18eb58242676afbc) each passed 844 tests with 97% reported coverage, Python and documentation lint, and the package build.
- The source distribution and wheel matched all 16 package sources and prompts. Running the example against the wheel with real Lean reproduced the reviewed fingerprint and left both frozen files unchanged.
- Before sync, root lint found only the five new test tags pointing to requirements in the open delta. In a disposable copy with the two new requirements applied, the same lint command traced all 23 requirements with zero findings.

### OpenSpec verification

| Dimension | Verified result |
| --- | --- |
| Completeness | Both added requirements have implementations. All 14 changed paths match the declared scope. |
| Correctness | All five scenarios passed with exact ID and title matches. Fresh Lean decisions matched the reviewed record. |
| Coherence | The call order, package boundaries and file layout match the [runtime diagrams](design.md#runtime) and [linked designs](design.md#maps-to). |

For [translation and challenge](specs/capacity-contract/spec.md#requirement-challenge-the-translation-with-independent-cases),
`validate.py` lines 27–157 and 185–195 prepare the challenge and recheck the inputs.
`lean.py` lines 33–118 validate all three decision rows.
For [freeze and verification](specs/capacity-contract/spec.md#requirement-freeze-and-verify-a-reviewed-contract),
`validate.py` lines 159–170 and 196–205 own the files. `lean.py` lines 121–148 check the fingerprint and bytes.

The initial review tracked CI and verification as open completion tasks. The final review found no
unresolved defects, warnings, extra layers or skipped checks for this change.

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
