# judge

`earnest check` measures the current tests before judging, reusing verdicts or checking mutations. Missing or
failing mandatory evidence blocks all three. Use the explicit offline stub for every manual judgement.
The separate pytest example uses a fake Claude Code process. Neither exercise uses a live model.

## Sub-features

- `judge-verdicts` turns canned answers into `earnest/judge-not-satisfied` findings.
- `judge-record` stores each judged requirement under `judge.requirements` and reuses valid verdicts on unchanged inputs.
- `judge-change` compares edited statements or steps with verified prior text. The stub supplies the `change` answer.
- `judge-no-model` exits 2 when `EARNEST_JUDGE` is unset, before reading project files.
- `judge-missing-answer` exits 2 if the stub lacks a requested verdict or comparison.

### The canned file

Use one JSON object keyed by requirement ID. Each entry takes up to three fields.

- `implemented` and `tested` each hold a verdict with `location`, `reasoning` and `result` (`satisfied` or `not-satisfied`).
- `change` takes the string `"yes"` or `"no"`. Omit it only if no comparison is needed.

```json
{
  "checkout-req-2": {
    "tested": {"location": {"file": "tests/test_auth.py", "line": 11}, "reasoning": "Checks the notice.", "result": "satisfied"},
    "change": "no"
  }
}
```

## How to get to it (user POV)

Run `EARNEST_JUDGE="stub:$V" earnest check` from the fixture's top folder with the absolute path to the
canned file in `V`. Use the helper below to capture evidence.

## Driving it with run-earnest.sh

Follow [Launch](../SKILL.md#launch) with the `override` overlay and create [the evidence directory](../SKILL.md#drive).
Run from the repository root. The fixture deliberately produces exit `1`.

```bash
V="$PWD/packages/earnest/tests/fixtures/seeded-change/judge-verdicts.json"
export EARNEST_JUDGE="stub:$V"
"$SK/scripts/run-earnest.sh" "$REPO" "$EV" judge1 check
```

- **Findings.** Expect `earnest/no-statement` at `openspec/specs/lockout/spec.md:43` (error, `checkout-req-3`
  lacks SHALL or MUST), then `earnest/judge-not-satisfied` at `tests/test_auth.py:6` (warning, `checkout-req-1`,
  with the tested fingerprint). Check `judge1.stdout` for the `trace`, `judge` and `evidence` layers. Expect
  `judge1.stderr` to start with `traced 100%, judged 33%, evidenced 33%` and end with `findings: 2, errors: 1`.
- **Record.** Expect version `4` in `judge1.record.json`, with entries for `checkout-req-1` and `checkout-req-2` under
  `judge.requirements` and evidence for `checkout-req-2`. Each entry has `scope`, `schema`, `scenario_ids`, `commit`,
  `model`, `prompt`, `regions`, `text` and `verdicts`. Here `commit` is `null`. Only the `tested` verdicts are saved.
  Matching implementation overrides supply the two other observations.
- **Repeat.** Run the same command with label `judge2`. Expect exit `1` and byte-identical stdout. Use the process
  example below to verify request counts independently of the displayed observations.
- **Override.** In `$REPO/openspec/specs/lockout/spec.md`, insert
  `Override: checkout-req-1 tested at <fingerprint>, <reason>` immediately under the first override, using the
  fingerprint from the warning and a reason. Run with label `judge3`. Expect exit `1`, summary starting
  `traced 100%, judged 66%, evidenced 33%`, ending `findings: 1, errors: 1` and no `earnest/judge-not-satisfied`.
- **No model.** Run `unset EARNEST_JUDGE`, then `"$SK/scripts/run-earnest.sh" "$REPO" "$EV" nojudge check`.
  Expect exit `2`, empty stdout and stderr `earnest: set EARNEST_JUDGE to claude-code:<full-id> or stub:<path>`.
  A copied record from an earlier run supplies no evidence of a new write.
- **Change key, answered.** Build a new `override` fixture `$G`. In that scratch folder only, set
  `GIT_CONFIG_GLOBAL=/dev/null` for `git init`, `git add -A` and `git -c user.name=x -c user.email=x@x.invalid commit -m init`.
  Copy `$V` to `$EV/change.json` and add `"change": "no"` to `checkout-req-2`. Run
  `export EARNEST_JUDGE="stub:$EV/change.json"`, then `"$SK/scripts/run-earnest.sh" "$G" "$EV" change1 check`.
  Expect exit `1` and both entries to name that commit. In `$G/openspec/specs/lockout/spec.md`, reword
  `tell the member` to `inform the member` in the second statement. Run again with label `change2`.
  Expect exit `1`, unchanged verdicts and a new `text` digest with `commit` set to `null` for `checkout-req-2`.
- **Change key, missing.** Repeat in a new Git fixture using `export EARNEST_JUDGE="stub:$EV/no-change.json"`
  with an unmodified copy of `$V` for both runs. Use fresh labels. Expect exit `1` then `2`, empty stdout on the
  second run and stderr ``earnest: the stub model's file holds no answer to `checkout-req-2` change``.

### Offline process example

From the repository root, use this focused scenario to exercise the adapter. The test puts a fake executable
on an isolated path with a synthetic home. Never invoke the installed Claude Code executable from this recipe.

```bash
unset EARNEST_JUDGE
uv run --project packages/earnest pytest packages/earnest/tests/steps/test_judge_check.py -k one_valid_cli_response_supplies_both_verdicts_and_an_unchanged_repeat_makes_no_call
```

Expect one passing scenario and exit `0`. One fake status process confirms a subscription login, then one
bounded print request sends the statement, scenarios, measured code and linked tests with tools and session
persistence disabled. A valid pair without reported model identity gives two observations. The repeat
remeasures the tests and keeps both observations with no additional status or print process. This tests the
protocol offline. It cannot verify an installed login.

## Gotchas

- The canned `judge-verdicts.json` assumes the `override` overlay. A bare fixture exits 2 with
  ``earnest: the stub model's file holds no answer to `checkout-req-1` implemented``. Check the overlay first.
- Each configured check runs tests in a temporary copy. A matching override suppresses its verdict question.
  If code or tests change, review the new fingerprint before updating an override.
- An unchanged obligation permits diffs for changed code and tests. A new demand or missing prior text needed
  for comparison requires full judgement. The scratch fixture starts outside Git, so a statement edit there
  requires full judgement without a `change` answer.
- The stub's `model` value includes a digest of its file. Changing the bytes invalidates reuse. Keep the same
  file contents for both runs of a comparison. Stub verdicts cannot satisfy Claude Code requests.
- A failed login check, timeout, refusal or malformed answer must stop the adapter without retry, fallback
  or replacement of the prior record. Never use a live request to investigate a failing fixture.
