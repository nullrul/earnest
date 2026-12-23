# Proposal

Depends on: openspec-only-7-judge-scenarios

## Why

The current live judge sends the implementation and test questions to the Anthropic SDK separately.
A maintainer signed in to Claude Code needs Earnest to use that existing subscription and get both
verdicts in one request. A repeat check should measure the tests again without asking the same questions.

## What Changes

- **BREAKING** Replace `EARNEST_JUDGE=anthropic:<model>` with `EARNEST_JUDGE=claude-code:<full-id>` (new).
  Pass the requested model unchanged to the installed Claude Code CLI. Claude Code manages login, policy
  and plan selection. Earnest never uses an API key, changes accounts or falls back to another provider,
  the SDK or the offline stub. Keep `stub:<path>` as an explicit offline choice.
- [Require current passing evidence](/openspec/specs/judge-check/spec.md#requirement-earnest-check-runs-the-lint-step-the-judge-and-the-evidence)
  before any question, reuse, override or mutation. For each requirement needing both verdicts, send
  the statement, all current scenarios, measured code and linked tests together in one time-limited,
  noninteractive request with tools and session persistence disabled.
- Only when a fresh Claude Code request is needed, run the read-only `claude auth status` check with
  the same launcher as the request. Require its default JSON response to confirm the existing Claude
  subscription login before sending anything to the model. Earnest never examines billing or reports
  account data.
- Validate the structured response before recording either verdict. Each of `implemented` and `tested`
  needs a result, reasoning and a source location. Keep the two observations distinct. A missing or
  different reported model ID is diagnostic only. The requested judge configuration governs reuse.
- Keep the [change question](/openspec/specs/judge-check/spec.md#requirement-a-changed-requirement-first-gets-the-change-question)
  separate. When needed, ask once using only the verified prior and current statements and scenario steps.
  A wording edit alone preserves compatible verdicts. A changed demand requires a full judgement.
  Keep [region diffs](/openspec/specs/judge-check/spec.md#requirement-changed-code-or-tests-are-judged-again-from-their-diff)
  and honor matching overrides without asking their questions.
- An invalid judge selection, unavailable CLI or login, refusal, timeout, process failure or malformed
  answer stops the check with exit 2 and a concise diagnostic. Never retry automatically, accept a partial
  answer or replace the last valid assessment on failure. A valid negative verdict still produces a finding.

## Who it is for

See the [actors](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#who-it-is-for) in `openspec-only-0-design`.

## Success criteria

This change serves [SC3](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#sc3) for scenario-aware judgement,
[SC11](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#sc11) for changed obligations and
[SC14](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#sc14) for fresh evidence and zero new calls on a compatible repeat.

## Scope

Exercise the [judge boundary](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#runtime-and-permissions)
through `earnest check` with an offline CLI process fixture (new). Count status processes, model requests and
recorded observations separately. Keep `earnest lint` read-only and independent of the judge.

## Future directions

The [build sequence](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design.md#change-sequence) assigns independent
checks of completion and output correctness to change 14 and production cancellation to change 15.

## Exit scenario

Specs approved (Astra under owner delegation, 2026-12-22)

[One valid CLI response supplies both verdicts and an unchanged repeat makes no call](specs/judge-check/spec.md#scenario-one-valid-cli-response-supplies-both-verdicts-and-an-unchanged-repeat-makes-no-call) in `judge-check`.
Run from the repository root.

```bash
uv run --project packages/earnest pytest packages/earnest/tests/steps/test_judge_check.py -k one_valid_cli_response_supplies_both_verdicts_and_an_unchanged_repeat_makes_no_call
```

Expect one passing scenario and pytest exit 0. In a disposable project with one requirement and no saved
verdicts, the first check measures the required tests. The offline fixture records one status process
and one model request. Earnest records both verdicts from the response without reported model identity.
The unchanged repeat measures the tests again and reports the same two observations. It starts neither
a status process nor a model request. Both cumulative counts stay at one.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `judge-check` obtains both verdicts through installed Claude Code and reuses only compatible answers.

## Impact

Remove the Anthropic SDK dependency from `packages/earnest/pyproject.toml` and update `packages/earnest/uv.lock`.
Reject the retired selector with migration guidance. An SDK entry, stub answer or different requested model
cannot satisfy a Claude Code request. Align `README.md`, `CLAUDE.md` and the `verify-earnest` skill with the
new selectors and keep verification offline.
