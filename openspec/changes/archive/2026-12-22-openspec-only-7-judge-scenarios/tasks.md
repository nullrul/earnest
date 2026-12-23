# Judge each requirement with its scenarios

## 1. Behaviour tests first

Use `tests/features/judge_check.feature` and `tests/steps/test_judge_check.py` under `packages/earnest/`.
Exercise `earnest check` in disposable projects with the offline judge. Match each spec title and ID.

- [x] 1.1 Behaviour — [earnest-scn-21](specs/judge-check/spec.md#scenario-the-judge-is-asked-about-the-whole-statement) and [earnest-scn-22](specs/judge-check/spec.md#scenario-a-requirement-without-a-shall-statement-is-reported-and-never-judged).
  Check both questions for both sentences and every ordered step in one untrusted block without metadata.
  Verify that a missing SHALL or MUST in the statement produces an error and no verdict for that item.
- [x] 1.2 Behaviour — [earnest-scn-66](specs/judge-check/spec.md#scenario-code-that-meets-the-shall-statement-and-breaks-a-scenario-is-reported).
  Make the responder compare the second scenario with the return value in the rendered code. Check the
  warning's requirement, line and reason. Correct only the code and check that the implementation warning
  clears. On an unchanged repeat count fresh test execution, two observations and zero new questions.
- [x] 1.3 Behaviour — [earnest-scn-39](specs/judge-check/spec.md#scenario-a-reworded-requirement-keeps-its-verdict-and-a-requirement-whose-demand-changed-is-judged-again) and [earnest-scn-41](specs/judge-check/spec.md#scenario-a-requirement-whose-scenario-changed-gets-the-change-question-first).
  Use committed specs to check the old and new texts alone in each comparison. Verify reuse after
  rewording, full questions after a new demand and both saved verdicts, including a negative one,
  without a question after removal alone.
- [x] 1.4 Behaviour — [earnest-scn-43](specs/judge-check/spec.md#scenario-a-requirement-whose-demand-changed-is-judged-against-its-new-statement-with-its-full-code-and-tests) and [earnest-scn-42](specs/judge-check/spec.md#scenario-a-requirement-whose-code-changed-is-judged-again-from-the-diff).
  Assert that both verdict questions include all current steps. Verify full current regions for a changed
  demand, a two-line diff for a code edit alone and the current region text in the assessment.
- [x] 1.5 Behaviour — [earnest-scn-67](specs/judge-check/spec.md#scenario-removing-a-scenario-and-its-linked-test-changes-the-judgement-inputs).
  Remove a scenario and its linked test from a committed fixture. Confirm the remaining test still passes,
  both questions show only the remaining steps and the deleted test's diff, and no change question is asked.
- [x] 1.6 Behaviour — [earnest-scn-8](specs/judge-check/spec.md#scenario-an-override-whose-code-has-changed-is-reported-and-both-verdicts-show) and [earnest-scn-9](specs/judge-check/spec.md#scenario-an-override-holds-when-its-code-only-moves-within-the-file).
  Check both observations at the stale override, a separate warning at the offending source line and a
  traced result. Verify that moving unchanged code keeps the override with no question for it.
- [x] 1.7 Behaviour — Before editing production code, run the [exit command](proposal.md#exit-scenario)
  and the focused judge steps offline. Record failures for absent scenario text and incorrect credit after
  override drift. Confirm the existing eligibility and movement controls still pass.

## 2. Unit tests and implementation

Use the [planned modules](design.md#structure) and the existing mock. Keep the provider, transport,
test collection and evidence flow unchanged.

- [x] 2.1 Unit — In `tests/unit/test_judge_anthropic.py` check the exact rendered requests for both
  verdicts. Verify one untrusted block with the statement and ordered steps beside full and diff regions.
- [x] 2.2 Unit — In `tests/unit/test_judge_entries.py` exercise the previous statement-only prompt hash
  on version 3 and 4 entries. Require full questions once, then zero on an unchanged repeat. Verify full
  judgement for incompatible keys or unverifiable prior text. Check that full and diff requests retain current steps
  and that unchanged inputs and verified removal alone reuse saved negative verdicts.
- [x] 2.3 Unit — In `tests/unit/test_judge.py` verify exclusion of `Needs:` and `Override:` metadata.
  Exercise both implementation and test overrides. Check the effective author and level, both warning
  locations for a negative drift verdict and no extra question for a matching fingerprint.
- [x] 2.4 Update `judge/prompt.txt` and `question_text` in `judge/__init__.py` to wrap `judged_text` in
  `_block` for both verdicts. Verify the prompt hash changes and the rendering, saved-entry and exit tests pass.
- [x] 2.5 In `judge/__init__.py` use the current judge observation after drift and keep both observations
  on the drift warning. Emit `not_satisfied` separately for a negative verdict. Run the three judge unit
  modules and the judge steps offline and check that both override kinds and the unchanged repeat pass.

- [x] 2.6 Unit — Isolate the existing missing-login control from host proxy dependencies with a fail-on-send in-memory transport. Verify that the real client rejects the missing authentication before any transport request and that the entire offline request module passes.

- [x] 2.7 Behaviour — Give recorded answers independent, question-specific reasons. Verify the wording and removal cases retain each original answer, including a negative one.
- [x] 2.8 Behaviour — Check full questions against expected fixture spans independent of the current assessment. Verify a combined statement and code edit asks about the changed obligation first.
- [x] 2.9 Behaviour — Require exactly one effective implementation observation from the judge for the incorrect table. Check that the warning contains that same negative verdict.
- [x] 2.10 Unit — Verify that both questions request citations in the region being judged. Check a saved answer for one question and a previously overridden sibling that lacks a saved verdict.
- [x] 2.11 Clarify the prompt's expected citation locations and document compatibility per verdict in the layer design. Check rendering and full-versus-diff behavior in the request and saved-entry modules.

## 3. Definition of done

- [x] 3.1 Run all ten behavior scenarios and the [exit command](proposal.md#exit-scenario) on the final
  change. Show the commands, passing output and exit codes.
- [x] 3.2 Confirm all tests, lint and type checks pass through normal CI on the exact candidate.
- [x] 3.3 Match every [spec scenario](specs/judge-check/spec.md#modified-requirements) by ID and title
  to a passing test.
- [x] 3.4 Get an independent review of the diff, simplify it, fix every finding and recheck the revised diff.
- [x] 3.5 Run `openspec-verify-change` on the final diff and show the report. Resolve every critical issue
  and warning, check unverified items by hand and compare the linked [design files](design.md#maps-to)
  and [runtime paths](design.md#runtime) with the implementation. Confirm no gaps or pass-through layers remain.
- [x] 3.6 Record recurring lessons or explicitly record none under the [project rules](/openspec/config.yaml).

## Verification record

### Behaviour before the fix

The [exit command](proposal.md#exit-scenario) failed as expected before the production edits. Pytest
reported one failure and 20 deselections with exit 1. The rendered question lacked a requirement
block containing the table scenarios. The implementation returned four seats where the scenario
required six. The linked test allowed both values.

The ten selected cases in `tests/steps/test_judge_check.py` gave eight failures and two passes,
with eleven deselections and exit 1. Seven failed on the missing requirement block. The override
case also lacked the negative warning at the changed source. The missing-statement and
unchanged-fingerprint controls passed. All ten titles and IDs matched the delta exactly.

### Unit controls before the fix

The previous prompt digest was `sha256:f4c650a3cecf976ad0e78dc9f873b9ed6b33b653e8199a6639cf9315208c6d10`.
Before the change, neither a version 3 entry nor a version 4 entry carrying that digest requested
fresh questions. The saved-entry module failed 20 cases and the judge module failed six. The mock
request tests also exposed the old statement-only payload.

A separate missing-login test failed during client construction because the environment lacked
an optional proxy dependency. The test now injects an in-memory transport that fails on any send.
With that transport the real client's authentication check rejected the request before sending it.
The isolated control passed with exit 0.

### Verification commands

Run these checks individually from the repository root with the development dependencies installed.
The request module exercises only offline controls. The step module contains the ten selected cases
and eleven controls, including tests for wording, region diffs and override drift.

```bash
uv run --project packages/earnest pytest packages/earnest/tests/unit/test_judge_anthropic.py -q --tb=short
uv run --project packages/earnest pytest packages/earnest/tests/unit/test_judge_entries.py -q --tb=short
uv run --project packages/earnest pytest packages/earnest/tests/unit/test_judge.py -q --tb=short
uv run --project packages/earnest pytest packages/earnest/tests/steps/test_judge_check.py -q --tb=short -vv
uv run --project packages/earnest pytest packages/earnest/tests/steps/test_judge_check.py -k code_that_meets_the_shall_statement_and_breaks_a_scenario_is_reported
make lint
```

| Check | Pytest summary | Exit |
| --- | --- | --- |
| `wire` | 45 passed in 0.87s | 0 |
| `entries` | 76 passed in 0.25s | 0 |
| `judge` | 74 passed in 0.28s | 0 |
| `steps` | 21 passed in 79.52s (0:01:19) | 0 |
| `Exit` | 1 passed, 20 deselected in 6.18s | 0 |

The first three rows cover the request format, saved entries and effective verdicts in command order.
The exit scenario is a separate rerun of one of the step tests. `make lint` completed with exit 0.
Strict OpenSpec validation passed for the open change, main capabilities and all archives.

### Review and learnings

Independent review found three ways a test could give false confidence. The recording judge now
gives each answer its own reason. Full requests are checked against known fixture spans separately
from the saved assessment, and an obligation edit must be compared before either question.
The table case checks that the effective negative observation and warning agree exactly.

The implementation review clarified two points. Compatibility is checked per verdict. When an
override previously answered a question, there is no saved judge answer for it. Its next question
uses full regions even if the other can use a diff. The prompt now asks for an implementation
citation in code and a test citation in tests. All four request cases failed before that wording
change and passed afterward.

The reusable lesson is captured in the tests. Change just the implementation under a deliberately
weak test. Verify the repaired implementation, the remaining test warning and the unchanged repeat
separately. A saved answer or a missing measurement cannot masquerade as a fresh model question.

### Candidate checks

- [Branch CI](https://github.com/nullrul/earnest/actions/runs/50931659507) and [PR CI](https://github.com/nullrul/earnest/actions/runs/50931669116) at [`526c938`](https://github.com/nullrul/earnest/commit/526c938cac03fe9ee63defbd629cc2588c73a379) each passed 1001 tests with 98% reported coverage, Python and documentation lint, and the package build.

All 54 main and proposed scenarios match BDD cases by ID and title. Both CI logs confirm
that all 60 BDD tests passed. Change 6 tracks the 6 additional cases that need stable IDs.

The wheel and source distribution matched all 17 tracked package files. The unpacked wheel
and checkout agreed on exit codes, findings, levels and assessment digests for seven independent
offline CLI checks. The same offline stub kept an unchanged assessment. Changing the stub produced a fresh result.

### OpenSpec verification

| Dimension | Evidence |
| --- | --- |
| Completeness | All five modified requirements retain their IDs and all eight original scenario links. Two new cases exercise a scenario-only violation and removal with a test. All ten scenarios passed. |
| Correctness | The requirement block now contains all ordered steps, excludes statement metadata and accompanies full and diff requests. A stale override exposes both decisions and only the effective verdict determines credit. |
| Coherence | Compared the four [runtime paths](design.md#runtime) with the [architecture](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#data-flow-one-check-run) and [module boundaries](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/structure.md#module-boundaries). No added forwarding layer. |

Under `packages/earnest/src/earnest/`, `cli._check` requires fresh measurement before invoking the judge.
In `judge/__init__.py`, `questions` filters statements. `_plan`, `compatible`, `_old_texts` and `_in_full`
compare the saved inputs. `_settle` and `_diffs` choose full regions, diffs or reuse. `question_text`
frames `judge.change.judged_text` with `_block`. `judge` applies fingerprints, `drift` and `not_satisfied`
to current observations and levels. The reporter writes the assessment after input verification.

The final pass found no open critical issues, warnings or unverified items in this change. The
verification checkbox itself was the last open task at the first final review. The live transport,
whole-project completion and release reviews remain separate.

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
