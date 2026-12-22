# Judge a requirement through installed Claude Code

## 1. Behaviour tests first

Work under `packages/earnest/`. Write each scenario in `tests/features/judge_check.feature` with its exact title
and ID and bind it in `tests/steps/test_judge_check.py`. Exercise `earnest check` through `cli.main` in disposable
projects. Use only synthetic inputs and offline fixtures, including during expected failures.

- [ ] 1.1 Behaviour — Add `fake_claude` (new) in `tests/judge_support.py`. Before the first expected
  failure, install an in-process SDK guard that fails on any use. Launch the fake executable on a closed
  `PATH` with only the required tools and a synthetic `HOME`. Verify no inherited CLI or real credentials
  reach the fixture. After migration, assert zero attempted SDK calls, even for retired selectors.
- [ ] 1.2 Behaviour — [earnest-scn-68](specs/judge-check/spec.md#scenario-one-valid-cli-response-supplies-both-verdicts-and-an-unchanged-repeat-makes-no-call) and [earnest-scn-69](specs/judge-check/spec.md#scenario-a-different-reported-model-id-preserves-a-valid-negative-verdict).
  Count one status process, one model request and two observations without reported identity. Check the
  full requested model, statement, scenarios, code and tests. Verify fresh measurements and zero new
  processes on a repeat, and a negative warning at its source despite a different reported model ID.
- [ ] 1.3 Behaviour — [earnest-scn-70](specs/judge-check/spec.md#scenario-a-change-of-judge-selector-requires-a-fresh-claude-code-pair) and [earnest-scn-71](specs/judge-check/spec.md#scenario-a-separate-change-request-leaves-a-matching-override-in-force).
  Start from stub and retired SDK entries. Require a full pair for each new selector and none on a repeat.
  Check a separate comparison of just the two texts followed by only the unresolved test question when
  the implementation override matches.
- [ ] 1.4 Behaviour — [earnest-scn-72](specs/judge-check/spec.md#scenario-an-invalid-or-retired-selector-starts-no-judge-process), [earnest-scn-73](specs/judge-check/spec.md#scenario-an-unconfirmed-subscription-login-stops-before-a-model-request) and [earnest-scn-74](specs/judge-check/spec.md#scenario-a-failed-required-case-prevents-even-a-claude-code-status-check).
  Check exit 2 and zero model requests for retired or empty selectors and an unconfirmed login. Count
  one status process only for the login failure. Require failed mandatory evidence to stop before status,
  model, reuse or mutation even with saved verdicts.
- [ ] 1.5 Behaviour — [earnest-scn-75](specs/judge-check/spec.md#scenario-a-failed-claude-code-request-stops-after-one-attempt) and [earnest-scn-76](specs/judge-check/spec.md#scenario-a-verdict-citing-the-wrong-current-region-invalidates-the-pair).
  Inject a short request timeout only for that case. Check refusal, process failure, malformed and partial
  responses and a wrong-kind citation. Require one attempt, exit 2, private diagnostics, no fallback or
  mutation and a byte-identical prior assessment.
- [ ] 1.6 Behaviour — Before editing production code, run the [exit command](proposal.md#exit-scenario)
  and all nine cases offline. Record the commands, output and exit codes. Confirm failures expose the
  missing CLI behaviour and that no failure comes from the fixture, missing steps or a live dependency.

## 2. Unit and integration tests before implementation

Use the [planned modules](design.md#structure) and check each change against the [layer review](design.md#layer-review).
Keep the existing prompt templates, stub protocol, evidence order and record format. Add no dependencies.

- [ ] 2.1 Unit — Move the applicable assertions from `tests/unit/test_judge_anthropic.py` to
  `tests/unit/test_judge_claude_code.py` (new). Compare the old and new controls for prompt bytes, fences,
  ordered steps, citations, full regions, diffs, deletions, comparisons and stub answers. Account for each
  SDK-specific assertion against the [new request contract](design.md#authenticate-request-and-validate-as-one-operation).
- [ ] 2.2 Behaviour — Migrate change 7's `RecordingModel` to the offline protocol. Rerun its original
  scenarios and check the rendered inputs, question-specific reasons, override drift, warning locations,
  verdict reuse and call counts against the existing expectations.
- [ ] 2.3 Integration — Replace the SDK mock in `tests/unit/test_cli.py` with the process fixture.
  Verify the actual project code reaches print stdin, selector errors name both supported choices, and
  `earnest lint` neither loads a judge nor starts a process.
- [ ] 2.4 Unit — In `tests/unit/test_change.py` and `tests/unit/test_judge_entries.py`, check selector,
  prompt, schema, scope and ID compatibility. Verify version 3 stub migration, version 4 CLI history in
  read-only lint and rejection of SDK, stub, legacy and mismatched entries for a CLI request.
- [ ] 2.5 Unit — Test settlement per verdict in `tests/unit/test_judge_entries.py`. Check original and
  translated citations, a moved negative verdict and a full question beside a diff. For blank reasoning or
  an extra field in one saved verdict, require only that kind to be asked again in full. Two matching
  overrides suppress both verdict questions. With compatible history, require a separate comparison for
  a verified statement or step edit even when both overrides match. With incompatible history and both
  overrides matching, verify zero calls and no inherited extensions. Save only judge answers as verdicts.
- [ ] 2.6 Integration — In the new request tests, check status and print use the same absolute executable,
  empty working directory and minimal environment. Verify an absolute synthetic `CLAUDE_CONFIG_DIR` or
  its absence survives both calls. Empty and relative values must fail privately before either process.
- [ ] 2.7 Integration — Exercise unavailable, failed, malformed and unauthenticated status responses.
  Verify print follows only successful `loggedIn: true` and `authMethod: "claude.ai"` status. Check separate
  finite timeouts, stdin-only prompts, exact arguments and schema, disabled tools and session persistence,
  and absence of provider or credential overrides.
- [ ] 2.8 Unit — Test the success envelope and exact comparison and pending verdict keys. Reject duplicate
  fields, truncation, text-only answers, invalid results, blank reasons and citations with wrong, missing,
  removed, Boolean or nonpositive lines. Verify a bad answer invalidates the whole request.
- [ ] 2.9 Implement the isolated process boundary in `src/earnest/judge/claude_code.py` (new). Check the
  launcher and login controls, sanitized errors and one bounded print attempt with the process fixture.
- [ ] 2.10 Move the two answer schemas into the adapter and validate comparisons and verdicts against
  the requested kinds and current spans. Confirm the request tests accept both single and paired answers
  and reject malformed responses without importing the parent judge module.
- [ ] 2.11 Replace SDK selection in `src/earnest/judge/__init__.py` with the explicit CLI selector.
  Preserve stub loading and hashes. Bind CLI entries to the requested selector and a distinct schema hash
  covering the batch instructions, comparison prompt and schemas. Recheck selector and history tests.
- [ ] 2.12 Plan overrides, comparisons, full questions, diffs and reuse per kind before batching unresolved
  questions for one requirement. Map adapter errors to `JudgeError`. Run the saved-entry and CLI controls
  and confirm fresh evidence precedes reuse and an invalid answer cannot reach mutation or persistence.
- [ ] 2.13 Retire the SDK dependency in `pyproject.toml` and align `uv.lock`. Check the package and
  lockfile agree, the built distribution contains the adapter and templates, and no SDK import or new
  dependency remains.
- [ ] 2.14 Update the root README, agent guidance and the three verification skill documents in scope.
  Match selector migration and missing-model guidance to actual diagnostics. Check verification stays
  offline and run `make lint-file` for each edited document.
- [ ] 2.15 Integration — Rerun the migrated request, CLI, comparison, saved-entry and judge controls
  and the complete judge step module offline. Compare their assertions with the pre-migration controls
  and check all four [runtime paths](design.md#runtime) against the reviewed layer responsibilities.

## 3. Definition of done

- [ ] 3.1 Run all nine behaviour scenarios and the [exit command](proposal.md#exit-scenario) on the final
  change. Show the commands, passing output and exit codes, including the cold and repeat process counts.
- [ ] 3.2 Confirm the full test suite, lint, type checks and package build pass in normal CI on the exact candidate.
- [ ] 3.3 Match every [spec scenario](specs/judge-check/spec.md#added-requirements) by ID and title to a passing test.
- [ ] 3.4 Obtain independent defect and simplification reviews. In disposable copies, break each retained
  behaviour covered by migrated tests in turn. Require a failing check, restore any lost assertion, fix
  every finding and recheck the final diff.
- [ ] 3.5 Run `openspec-verify-change` on the final diff and show the report. Resolve every critical issue
  and warning and verify remaining unchecked items by hand. Compare the implementation with the
  [linked designs](design.md#maps-to), [runtime paths](design.md#runtime) and [layer review](design.md#layer-review).
  Confirm no gaps or added pass-through layers remain.
- [ ] 3.6 Record recurring lessons or explicitly record none under the [project rules](/openspec/config.yaml).

## Scope paths

```json
[
  "openspec/changes/openspec-only-13-subscription-judge/.openspec.yaml",
  "openspec/changes/openspec-only-13-subscription-judge/proposal.md",
  "openspec/changes/openspec-only-13-subscription-judge/design.md",
  "openspec/changes/openspec-only-13-subscription-judge/tasks.md",
  "openspec/changes/openspec-only-13-subscription-judge/specs/judge-check/spec.md",
  "packages/earnest/tests/features/judge_check.feature",
  "packages/earnest/tests/steps/test_judge_check.py",
  "packages/earnest/tests/judge_support.py",
  "packages/earnest/tests/unit/test_judge_anthropic.py",
  "packages/earnest/tests/unit/test_judge_claude_code.py",
  "packages/earnest/tests/unit/test_cli.py",
  "packages/earnest/tests/unit/test_change.py",
  "packages/earnest/tests/unit/test_judge_entries.py",
  "packages/earnest/src/earnest/judge/claude_code.py",
  "packages/earnest/src/earnest/judge/__init__.py",
  "packages/earnest/pyproject.toml",
  "packages/earnest/uv.lock",
  "README.md",
  "CLAUDE.md",
  ".claude/skills/verify-earnest/SKILL.md",
  ".claude/skills/verify-earnest/features/README.md",
  ".claude/skills/verify-earnest/features/judge.md"
]
```
