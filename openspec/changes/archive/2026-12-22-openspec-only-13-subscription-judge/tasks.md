# Judge a requirement through installed Claude Code

## 1. Behaviour tests first

Work under `packages/earnest/`. Write each scenario in `tests/features/judge_check.feature` with its exact title
and ID and bind it in `tests/steps/test_judge_check.py`. Exercise `earnest check` through `cli.main` in disposable
projects. Use only synthetic inputs and offline fixtures, including during expected failures.

- [x] 1.1 Behaviour — Add `fake_claude` (new) in `tests/judge_support.py`. Before the first expected
  failure, install an in-process SDK guard that fails on any use. Launch the fake executable on a closed
  `PATH` with only the required tools and a synthetic `HOME`. Verify no inherited CLI or real credentials
  reach the fixture. After migration, assert zero attempted SDK calls, even for retired selectors.
- [x] 1.2 Behaviour — [earnest-scn-68](specs/judge-check/spec.md#scenario-one-valid-cli-response-supplies-both-verdicts-and-an-unchanged-repeat-makes-no-call) and [earnest-scn-69](specs/judge-check/spec.md#scenario-a-different-reported-model-id-preserves-a-valid-negative-verdict).
  Count one status process, one model request and two observations without reported identity. Check the
  full requested model, statement, scenarios, code and tests. Verify fresh measurements and zero new
  processes on a repeat, and a negative warning at its source despite a different reported model ID.
- [x] 1.3 Behaviour — [earnest-scn-70](specs/judge-check/spec.md#scenario-a-change-of-judge-selector-requires-a-fresh-claude-code-pair) and [earnest-scn-71](specs/judge-check/spec.md#scenario-a-separate-change-request-leaves-a-matching-override-in-force).
  Start from stub and retired SDK entries. Require a full pair for each new selector and none on a repeat.
  Check a separate comparison of just the two texts followed by only the unresolved test question when
  the implementation override matches.
- [x] 1.4 Behaviour — [earnest-scn-72](specs/judge-check/spec.md#scenario-an-invalid-or-retired-selector-starts-no-judge-process), [earnest-scn-73](specs/judge-check/spec.md#scenario-an-unconfirmed-subscription-login-stops-before-a-model-request) and [earnest-scn-74](specs/judge-check/spec.md#scenario-a-failed-required-case-prevents-even-a-claude-code-status-check).
  Check exit 2 and zero model requests for retired or empty selectors and an unconfirmed login. Count
  one status process only for the login failure. Require failed mandatory evidence to stop before status,
  model, reuse or mutation even with saved verdicts.
- [x] 1.5 Behaviour — [earnest-scn-75](specs/judge-check/spec.md#scenario-a-failed-claude-code-request-stops-after-one-attempt) and [earnest-scn-76](specs/judge-check/spec.md#scenario-a-verdict-citing-the-wrong-current-region-invalidates-the-pair).
  Inject a short request timeout only for that case. Check refusal, process failure, malformed and partial
  responses and a wrong-kind citation. Require one attempt, exit 2, private diagnostics, no fallback or
  mutation and a byte-identical prior assessment.
- [x] 1.6 Behaviour — Before editing production code, run the [exit command](proposal.md#exit-scenario)
  and all nine cases offline. Record the commands, output and exit codes. Confirm failures expose the
  missing CLI behaviour and that no failure comes from the fixture, missing steps or a live dependency.

## 2. Unit and integration tests before implementation

Use the [planned modules](design.md#structure) and check each change against the [layer review](design.md#layer-review).
Keep the existing prompt templates, stub protocol, evidence order and record format. Add no dependencies.

- [x] 2.1 Unit — Move the applicable assertions from `tests/unit/test_judge_anthropic.py` to
  `tests/unit/test_judge_claude_code.py` (new). Compare the old and new controls for prompt bytes, fences,
  ordered steps, citations, full regions, diffs, deletions, comparisons and stub answers. Account for each
  SDK-specific assertion against the [new request contract](design.md#authenticate-request-and-validate-as-one-operation).
- [x] 2.2 Behaviour — Migrate change 7's `RecordingModel` to the offline protocol. Rerun its original
  scenarios and check the rendered inputs, question-specific reasons, override drift, warning locations,
  verdict reuse and call counts against the existing expectations.
- [x] 2.3 Integration — Replace the SDK mock in `tests/unit/test_cli.py` with the process fixture.
  Verify the actual project code reaches print stdin, selector errors name both supported choices, and
  `earnest lint` neither loads a judge nor starts a process.
- [x] 2.4 Unit — In `tests/unit/test_change.py` and `tests/unit/test_judge_entries.py`, check selector,
  prompt, schema, scope and ID compatibility. Verify version 3 stub migration, version 4 CLI history in
  read-only lint and rejection of SDK, stub, legacy and mismatched entries for a CLI request.
- [x] 2.5 Unit — Test settlement per verdict in `tests/unit/test_judge_entries.py`. Check original and
  translated citations, a moved negative verdict and a full question beside a diff. For blank reasoning or
  an extra field in one saved verdict, require only that kind to be asked again in full. Two matching
  overrides suppress both verdict questions. With compatible history, require a separate comparison for
  a verified statement or step edit even when both overrides match. With incompatible history and both
  overrides matching, verify zero calls and no inherited extensions. Save only judge answers as verdicts.
- [x] 2.6 Integration — In the new request tests, check status and print use the same absolute executable,
  empty working directory and minimal environment. Verify an absolute synthetic `CLAUDE_CONFIG_DIR` or
  its absence survives both calls. Empty and relative values must fail privately before either process.
- [x] 2.7 Integration — Exercise unavailable, failed, malformed and unauthenticated status responses.
  Verify print follows only successful `loggedIn: true` and `authMethod: "claude.ai"` status. Check separate
  finite timeouts, stdin-only prompts, exact arguments and schema, disabled tools and session persistence,
  and absence of provider or credential overrides.
- [x] 2.8 Unit — Test the success envelope and exact comparison and pending verdict keys. Reject duplicate
  fields, truncation, text-only answers, invalid results, blank reasons and citations with wrong, missing,
  removed, Boolean or nonpositive lines. Verify a bad answer invalidates the whole request.
- [x] 2.9 Implement the isolated process boundary in `src/earnest/judge/claude_code.py` (new). Check the
  launcher and login controls, sanitized errors and one bounded print attempt with the process fixture.
- [x] 2.10 Move the two answer schemas into the adapter and validate comparisons and verdicts against
  the requested kinds and current spans. Confirm the request tests accept both single and paired answers
  and reject malformed responses without importing the parent judge module.
- [x] 2.11 Replace SDK selection in `src/earnest/judge/__init__.py` with the explicit CLI selector.
  Preserve stub loading and hashes. Bind CLI entries to the requested selector and a distinct schema hash
  covering the batch instructions, comparison prompt and schemas. Recheck selector and history tests.
- [x] 2.12 Plan overrides, comparisons, full questions, diffs and reuse per kind before batching unresolved
  questions for one requirement. Map adapter errors to `JudgeError`. Run the saved-entry and CLI controls
  and confirm fresh evidence precedes reuse and an invalid answer cannot reach mutation or persistence.
- [x] 2.13 Retire the SDK dependency in `pyproject.toml` and align `uv.lock`. Check the package and
  lockfile agree, the built distribution contains the adapter and templates, and no SDK import or new
  dependency remains.
- [x] 2.14 Update the root README, agent guidance and the three verification skill documents in scope.
  Match selector migration and missing-model guidance to actual diagnostics. Check verification stays
  offline and run `make lint-file` for each edited document.
- [x] 2.15 Integration — Rerun the migrated request, CLI, comparison, saved-entry and judge controls
  and the complete judge step module offline. Compare their assertions with the pre-migration controls
  and check all four [runtime paths](design.md#runtime) against the reviewed layer responsibilities.

- [x] 2.16 Unit — Assert the instruction to judge all steps in both full and changed requests. Changing that instruction while leaving another mention of a scenario must break the prompt checks for both kinds.

- [x] 2.17 Unit — Restore the explicit opener check in the single-question prompt matrix. A changed opening must fail even when the expected text comes from the same template.
- [x] 2.18 Unit — Give the fake launcher an empty or relative `HOME` and check for a private configuration error before either process. Cover the same cases for the profile directory and preserve an absolute home unchanged.
- [x] 2.19 Preserve the selected login across a change of working directory. Reject an empty or relative home before lookup. Rerun the process and subscription tests.

- [x] 2.20 Unit — Compare the entire request on stdin with the expected batch instructions, separators and rendered questions on both paired and single requests.
- [x] 2.21 Integration — Verify empty and relative profile and home directories through `cli.main`. Require exit 2 with no leaked location, no judge process, no mutation and no assessment write.

- [x] 2.22 Unit — Alter only one saved region’s bounds to a zero, Boolean or inconsistent line count. Require a full question for the affected kind, no spurious move and continued reuse of the valid sibling.
- [x] 2.23 Check positive integer bounds and exact saved span length before accepting a CLI citation from history. Verify a real move still reuses both verdicts.
- [x] 2.24 Integration — Put duplicate keys in a saved verdict of a valid synthetic assessment. Check that lint and check both exit 2 without using or replacing it, showing its contents or starting a process.
- [x] 2.25 Reject duplicate JSON keys at the assessment reader, before the decoder can discard them. Verify the duplicate and normal record controls.
- [x] 2.26 Unit — Independently reconstruct the CLI schema marker from the paired and individual schemas, batch instruction, comparison schema and comparison prompt. Pin the separate offline marker.
- [x] 2.27 Expose the CLI protocol description through the adapter. Keep the legacy stub marker independent and verify that both markers retain their values.

- [x] 2.28 Unit — Change the current implementation when its saved region has bad bounds or invalid text. Verify that neither question uses a malformed diff, including for a removed region. Preserve the controls for valid diffs and unchanged sibling verdicts.
- [x] 2.29 Validate historical parts before constructing a CLI diff from either question. If a changed or removed part is unusable, request full current context. Rerun the saved-entry and request checks.

- [x] 2.30 Document the absolute path requirement for both `HOME` and `CLAUDE_CONFIG_DIR` when set. Check the README against the configuration and login tests.

- [x] 2.31 Unit — Give a saved CLI verdict map an unexpected key. Check that the entire map loses reuse while omitted kinds remain valid for overrides. Add malformed historical deletion cases with invalid project paths and unsupported region types.
- [x] 2.32 Restrict saved CLI verdict keys to the supported questions. Use full context for a malformed map or an impossible old edit or deletion without reading the historical path. Confirm legal removed regions and valid single-kind history still work.

## 3. Definition of done

- [x] 3.1 Run all nine behaviour scenarios and the [exit command](proposal.md#exit-scenario) on the final
  change. Show the commands, passing output and exit codes, including the cold and repeat process counts.
- [x] 3.2 Confirm the full test suite, lint, type checks and package build pass in normal CI on the exact candidate.
- [x] 3.3 Match every [spec scenario](specs/judge-check/spec.md#added-requirements) by ID and title to a passing test.
- [x] 3.4 Obtain independent defect and simplification reviews. In disposable copies, break each retained
  behaviour covered by migrated tests in turn. Require a failing check, restore any lost assertion, fix
  every finding and recheck the final diff.
- [x] 3.5 Run `openspec-verify-change` on the final diff and show the report. Resolve every critical issue
  and warning and verify remaining unchecked items by hand. Compare the implementation with the
  [linked designs](design.md#maps-to), [runtime paths](design.md#runtime) and [layer review](design.md#layer-review).
  Confirm no gaps or added pass-through layers remain.
- [x] 3.6 Record recurring lessons or explicitly record none under the [project rules](/openspec/config.yaml).

## Verification record

### Before implementation

Run at the repository root with the pre-migration judge. Both commands exited 1.

```bash
uv run --project packages/earnest pytest packages/earnest/tests/steps/test_judge_check.py -k one_valid_cli_response_supplies_both_verdicts_and_an_unchanged_repeat_makes_no_call
uv run --project packages/earnest pytest packages/earnest/tests/steps/test_judge_check.py -q --tb=short -vv -k 'test_one_valid_cli_response_supplies_both_verdicts_and_an_unchanged_repeat_makes_no_call or test_a_different_reported_model_id_preserves_a_valid_negative_verdict or test_a_change_of_judge_selector_requires_a_fresh_claude_code_pair or test_a_separate_change_request_leaves_a_matching_override_in_force or test_an_invalid_or_retired_selector_starts_no_judge_process or test_an_unconfirmed_subscription_login_stops_before_a_model_request or test_a_failed_required_case_prevents_even_a_claude_code_status_check or test_a_failed_claude_code_request_stops_after_one_attempt or test_a_verdict_citing_the_wrong_current_region_invalidates_the_pair'
```

```text
======================= 1 failed, 29 deselected in 1.37s =======================
======================= 9 failed, 21 deselected in 3.24s =======================
```

Eight scenarios reached the unsupported `claude-code:` selector. The retired selector reached the
in-process guard exactly once. The guard stopped the attempt before SDK construction. No real CLI
or SDK request ran. All nine cases have matching spec IDs and titles. The same guard requires zero
attempts after migration.

### Offline recorder

After the recorder migration, the 21 earlier cases passed with the previous production judge.
The nine new cases were excluded from this control. Check the combined run below for both sets.

```bash
uv run --project packages/earnest pytest packages/earnest/tests/steps/test_judge_check.py -q --tb=short -vv -k 'not (test_one_valid_cli_response_supplies_both_verdicts_and_an_unchanged_repeat_makes_no_call or test_a_different_reported_model_id_preserves_a_valid_negative_verdict or test_a_change_of_judge_selector_requires_a_fresh_claude_code_pair or test_a_separate_change_request_leaves_a_matching_override_in_force or test_an_invalid_or_retired_selector_starts_no_judge_process or test_an_unconfirmed_subscription_login_stops_before_a_model_request or test_a_failed_required_case_prevents_even_a_claude_code_status_check or test_a_failed_claude_code_request_stops_after_one_attempt or test_a_verdict_citing_the_wrong_current_region_invalidates_the_pair)'
```

```text
================= 21 passed, 9 deselected in 69.52s (0:01:09) ==================
Exit 0
```

### Migration and review

The old SDK module contained 34 test functions and 45 cases. The new request module checks the
rendered prompt, fences, file and line labels, scenario order, full and changed regions, deletions,
comparison inputs, stubs, request failures and resulting observations. SDK envelopes and client options
have no CLI equivalent. The new tests inspect the exact process arguments, schema and stdin instead.
A missing or different reported model ID now preserves an otherwise valid result. A zero citation is
rejected.

Before the adapter existed, 85 new request cases and 13 CLI cases failed. A further 32 history cases
could not enter their fixtures with the old selector. In review, four cases showed lint and check
accepting duplicate JSON keys. Seven cases
sent a malformed diff or hit an encoding error when an old span was damaged and the code changed.
The reader now rejects duplicate keys before either command proceeds. An unexpected verdict key
invalidates the saved map.
Four invalid deletion cases and two invalid map cases failed before the final correction.
Malformed historical paths, types or line ranges cannot supply a diff to either question. With unchanged
inputs a valid sibling verdict is still reusable.

The existing marker for a stub remains unchanged. The CLI marker now describes both request shapes and
the comparison protocol. Empty or relative home and profile paths stop before launcher lookup. The
login tests use a synthetic home. No real account state, provider or billing was checked.

A graph comparison with the pre-migration package found 16 packages unique to the SDK route. The
remaining 48 packages retained their versions, hashes and metadata apart from Earnest’s removed SDK
requirement. The offline lock check passed. The verification driver matched the guide on eleven offline
runs, including the missing-selector and missing-comparison errors. Each copy had exactly five fixture
files. The separate fixture builder needs `rsync` and was not exercised here.

### Verification commands

Run one module at a time from the repository root. The CLI coverage below uses an isolated executable
that records status and print calls. The other controls use offline doubles and stubs. No command here
contacts Claude Code or relies on a previous subscription result.

```bash
uv run --project packages/earnest pytest packages/earnest/tests/unit/test_judge_claude_code.py -q --tb=short
uv run --project packages/earnest pytest packages/earnest/tests/unit/test_judge_entries.py -q --tb=short
uv run --project packages/earnest pytest packages/earnest/tests/unit/test_judge.py -q --tb=short
uv run --project packages/earnest pytest packages/earnest/tests/unit/test_change.py -q --tb=short
uv run --project packages/earnest pytest packages/earnest/tests/unit/test_cli.py -q --tb=short -k 'test_check_shows_claude_the_project_s_code or test_check_reports_unavailable_claude_code_after_measurement or test_check_without_a_model or test_lint_needs_no_model or test_lint_does_not_load_the_model or test_check_names_its_layers_model_and_prompt_in_the_invocation or test_check_rejects_nonabsolute_profile_paths_before_login or test_duplicate_assessment_keys_stop_lint_and_check_before_execution or test_corrupt_record_exits_two_with_empty_stdout'
uv run --project packages/earnest pytest packages/earnest/tests/unit/test_reporter.py -q --tb=short
uv run --project packages/earnest pytest packages/earnest/tests/steps/test_judge_check.py -q --tb=short -vv
uv run --project packages/earnest pytest packages/earnest/tests/steps/test_judge_check.py -k one_valid_cli_response_supplies_both_verdicts_and_an_unchanged_repeat_makes_no_call
make lint
```

| Check | Pytest summary | Exit |
| --- | --- | --- |
| `Claude Code protocol` | 108 passed in 2.33s | 0 |
| `Saved entries` | 132 passed in 3.41s | 0 |
| `Judge` | 74 passed in 0.25s | 0 |
| `Obligation comparison` | 63 passed in 0.13s | 0 |
| `CLI` | 31 passed, 41 deselected in 5.82s | 0 |
| `Reporter` | 73 passed in 0.14s | 0 |
| `BDD scenarios` | 30 passed in 93.37s (0:01:33) | 0 |
| `Exit scenario` | 1 passed, 29 deselected in 3.12s | 0 |

The exit scenario is a separate rerun of one behavior test. `make lint` completed with exit 0.
Strict OpenSpec validation passed for the open changes, main specs and all archives.

### Independent checks and learnings

The exit case measured the tests twice. The first run used one fake status check and one fake model
request for two observations. The repeat reused both observations without another process.

For the checkout and the unpacked wheel, the installed `earnest` entry point produced identical
assessment digests for a one-requirement project. A and B select different full model IDs. The first
response omitted the reported ID. The second reported the other ID. Both cited current measured lines.
Counters below are cumulative except for observations and exit codes.

| Run | Measurements | Status checks | Model requests | Observations | Exit |
| --- | --- | --- | --- | --- | --- |
| A | 1 | 1 | 1 | 2 | 0 |
| B | 2 | 2 | 2 | 2 | 0 |
| Unchanged B | 3 | 2 | 2 | 2 | 0 |
| Broken code | 4 | 2 | 2 | 0 | 1 |

The unchanged and broken runs preserved B’s assessment bytes. The last run failed its real test.
No live judge ran. Both clean controls passed all 108 request cases. For each of 49 independent changes
in disposable copies, the expected migrated test failed without a setup error or skip. The probes covered
prompt layout and field order, full and changed regions, fences, citations, schema and arguments,
comparisons, stub lookup and error categories.

Independent defect and simplification reviews verified the corrections. The recurring lessons are
executable checks. Validate the original region before translating a citation. Check both kinds before
sharing a historical diff. Compare actual request bytes with expectations independent of the template.
The tests record those rules. No additional shared guidance change is needed.

### Candidate checks

- [Branch CI](https://github.com/nullrul/earnest/actions/runs/50947003307) and [PR CI](https://github.com/nullrul/earnest/actions/runs/50947011170) at [`ccf6f1f`](https://github.com/nullrul/earnest/commit/ccf6f1f44b9248395c28432805d35b395efc9e54) each passed 1151 tests with 98% reported coverage, Python and documentation lint, and the package build.

All 63 main and proposed scenarios match BDD cases by ID and title. Both CI logs confirm
that all 69 BDD tests passed. Change 6 tracks the 6 additional cases that need stable IDs.

The wheel and source distribution matched all 18 tracked package files. The unpacked wheel
and checkout agreed on exit codes, findings, levels and assessment digests for seven independent
offline CLI checks. The repeated offline adapter proof on the same wheel reproduced the A, B,
unchanged B and broken results above. File-only lint before sync reported 25 orphaned links, all
to the three new requirements. A disposable copy with the reviewed delta applied traced all 28
requirements with no findings. The live Mac smoke preceded this revision. It supplies no live
verification for the new build.

### OpenSpec verification

The [selection path](design.md#select-and-measure-before-consulting-the-judge) checks the selector and
reads the record before measurement. A failed mandatory case stops before any judge process.
The [comparison](design.md#compare-an-edited-obligation-separately) checks prior text and IDs, then
compares changed obligations separately. The judge resolves overrides, full context, diffs and reuse
per kind. The adapter checks the selected login only for pending work, bounds both processes and checks
the entire response before the reporter can replace the record.

The three proposed requirements have nine matching scenarios. The four runtime diagrams cover all nine.
The [module boundaries](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/structure.md#module-boundaries)
and [runtime permissions](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#runtime-and-permissions)
match the implementation. Independent defect and simplification reviews closed the recorded findings.
No critical issue, warning, unverified scenario or pass-through layer remains in this change.
The separate verification fixture builder and a new live request were outside the exit checks.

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
  "packages/earnest/src/earnest/reporter.py",
  "packages/earnest/pyproject.toml",
  "packages/earnest/uv.lock",
  "README.md",
  "CLAUDE.md",
  ".claude/skills/verify-earnest/SKILL.md",
  ".claude/skills/verify-earnest/features/README.md",
  ".claude/skills/verify-earnest/features/judge.md"
]
```
