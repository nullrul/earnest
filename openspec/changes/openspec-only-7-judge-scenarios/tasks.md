# Judge each requirement with its scenarios

## 1. Behaviour tests first

Use `tests/features/judge_check.feature` and `tests/steps/test_judge_check.py` under `packages/earnest/`.
Exercise `earnest check` in disposable projects with the offline judge. Match each spec title and ID.

- [ ] 1.1 Behaviour — [earnest-scn-21](specs/judge-check/spec.md#scenario-the-judge-is-asked-about-the-whole-statement) and [earnest-scn-22](specs/judge-check/spec.md#scenario-a-requirement-without-a-shall-statement-is-reported-and-never-judged).
  Check both questions for both sentences and every ordered step in one untrusted block without metadata.
  Verify that a missing SHALL or MUST in the statement produces an error and no verdict for that item.
- [ ] 1.2 Behaviour — [earnest-scn-66](specs/judge-check/spec.md#scenario-code-that-meets-the-shall-statement-and-breaks-a-scenario-is-reported).
  Make the responder compare the second scenario with the return value in the rendered code. Check the
  warning's requirement, line and reason. Correct only the code and check that the implementation warning
  clears. On an unchanged repeat count fresh test execution, two observations and zero new questions.
- [ ] 1.3 Behaviour — [earnest-scn-39](specs/judge-check/spec.md#scenario-a-reworded-requirement-keeps-its-verdict-and-a-requirement-whose-demand-changed-is-judged-again) and [earnest-scn-41](specs/judge-check/spec.md#scenario-a-requirement-whose-scenario-changed-gets-the-change-question-first).
  Use committed specs to check the old and new texts alone in each comparison. Verify reuse after
  rewording, full questions after a new demand and both saved verdicts, including a negative one,
  without a question after removal alone.
- [ ] 1.4 Behaviour — [earnest-scn-43](specs/judge-check/spec.md#scenario-a-requirement-whose-demand-changed-is-judged-against-its-new-statement-with-its-full-code-and-tests) and [earnest-scn-42](specs/judge-check/spec.md#scenario-a-requirement-whose-code-changed-is-judged-again-from-the-diff).
  Assert that both verdict questions include all current steps. Verify full current regions for a changed
  demand, a two-line diff for a code edit alone and the current region text in the assessment.
- [ ] 1.5 Behaviour — [earnest-scn-67](specs/judge-check/spec.md#scenario-removing-a-scenario-and-its-linked-test-changes-the-judgement-inputs).
  Remove a scenario and its linked test from a committed fixture. Confirm the remaining test still passes,
  both questions show only the remaining steps and the deleted test's diff, and no change question is asked.
- [ ] 1.6 Behaviour — [earnest-scn-8](specs/judge-check/spec.md#scenario-an-override-whose-code-has-changed-is-reported-and-both-verdicts-show) and [earnest-scn-9](specs/judge-check/spec.md#scenario-an-override-holds-when-its-code-only-moves-within-the-file).
  Check both observations at the stale override, a separate warning at the offending source line and a
  traced result. Verify that moving unchanged code keeps the override with no question for it.
- [ ] 1.7 Behaviour — Before editing production code, run the [exit command](proposal.md#exit-scenario)
  and the focused judge steps offline. Record failures for absent scenario text and incorrect credit after
  override drift. Confirm the existing eligibility and movement controls still pass.

## 2. Unit tests and implementation

Use the [planned modules](design.md#structure) and the existing mock. Keep the provider, transport,
test collection and evidence flow unchanged.

- [ ] 2.1 Unit — In `tests/unit/test_judge_anthropic.py` check the exact rendered requests for both
  verdicts. Verify one untrusted block with the statement and ordered steps beside full and diff regions.
- [ ] 2.2 Unit — In `tests/unit/test_judge_entries.py` exercise the previous statement-only prompt hash
  on version 3 and 4 entries. Require full questions once, then zero on an unchanged repeat. Verify full
  judgement for incompatible keys or unverifiable prior text. Check that full and diff requests retain current steps
  and that unchanged inputs and verified removal alone reuse saved negative verdicts.
- [ ] 2.3 Unit — In `tests/unit/test_judge.py` verify exclusion of `Needs:` and `Override:` metadata.
  Exercise both implementation and test overrides. Check the effective author and level, both warning
  locations for a negative drift verdict and no extra question for a matching fingerprint.
- [ ] 2.4 Update `judge/prompt.txt` and `question_text` in `judge/__init__.py` to wrap `judged_text` in
  `_block` for both verdicts. Verify the prompt hash changes and the rendering, saved-entry and exit tests pass.
- [ ] 2.5 In `judge/__init__.py` use the current judge observation after drift and keep both observations
  on the drift warning. Emit `not_satisfied` separately for a negative verdict. Run the three judge unit
  modules and the judge steps offline and check that both override kinds and the unchanged repeat pass.

## 3. Definition of done

- [ ] 3.1 Run all ten behavior scenarios and the [exit command](proposal.md#exit-scenario) on the final
  change. Show the commands, passing output and exit codes.
- [ ] 3.2 Confirm all tests, lint and type checks pass through normal CI on the exact candidate.
- [ ] 3.3 Match every [spec scenario](specs/judge-check/spec.md#modified-requirements) by ID and title
  to a passing test.
- [ ] 3.4 Get an independent review of the diff, simplify it, fix every finding and recheck the revised diff.
- [ ] 3.5 Run `openspec-verify-change` on the final diff and show the report. Resolve every critical issue
  and warning, check unverified items by hand and compare the linked [design files](design.md#maps-to)
  and [runtime paths](design.md#runtime) with the implementation. Confirm no gaps or pass-through layers remain.
- [ ] 3.6 Record recurring lessons or explicitly record none under the [project rules](/openspec/config.yaml).

## Scope paths

```json
[
  "openspec/changes/openspec-only-7-judge-scenarios/.openspec.yaml",
  "openspec/changes/openspec-only-7-judge-scenarios/proposal.md",
  "openspec/changes/openspec-only-7-judge-scenarios/design.md",
  "openspec/changes/openspec-only-7-judge-scenarios/tasks.md",
  "openspec/changes/openspec-only-7-judge-scenarios/specs/judge-check/spec.md",
  "packages/earnest/tests/features/judge_check.feature",
  "packages/earnest/tests/steps/test_judge_check.py",
  "packages/earnest/tests/unit/test_judge.py",
  "packages/earnest/tests/unit/test_judge_anthropic.py",
  "packages/earnest/tests/unit/test_judge_entries.py",
  "packages/earnest/src/earnest/judge/prompt.txt",
  "packages/earnest/src/earnest/judge/__init__.py"
]
```
