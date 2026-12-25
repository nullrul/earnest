# judge

`earnest check` measures the current tests before judging, reusing verdicts or checking mutations. Missing or
failing mandatory evidence blocks all three. Use the explicit offline stub for every manual judgement.
The [offline process example](#offline-process-example) uses a fake Claude Code process.

The seeded project requires `pytest-bdd` in Earnest's environment. Every linked scenario, required
unit test and required integration test must pass with its own production hits. A Scenario Outline has
one static link and one execution per example row. Rows can share a title if their rendered steps
distinguish them. Each needs its own full pytest node ID and all steps must succeed in order,
including the Background. Missing, skipped, deselected, failing or empty cases block the check,
even with saved verdicts. If no execution matches, check the plugin version with
[Doctor](../SKILL.md#doctor) and the binding in the fixture. A missing plugin can also prevent
pytest from loading the bindings.

The judge receives the OpenSpec statement and scenario steps, the production code reached by those tests
and BDD cases, and the tagged test bodies. Each mutation run uses only that requirement's linked tests
and BDD nodes. A kill by an unrelated case earns no credit. After an edit to a linked feature,
binding or step file, lint must withhold the old mutation evidence for the affected requirement.
An unchanged judge verdict alone cannot restore that evidence.

## Sub-features

- `judge-verdicts` turns canned answers into `earnest/judge-not-satisfied` findings.
- `judge-record` stores each judged requirement under `judge.requirements` and reuses valid verdicts on unchanged inputs.
- `judge-change` compares edited statements or steps with verified prior text. The stub supplies the `change` answer.
- `judge-no-model` exits 2 when `EARNEST_JUDGE` is unset, before reading project files.
- `judge-missing-answer` exits 2 if the stub lacks a requested verdict or comparison.

### The canned file

Use one JSON object keyed by requirement ID. Each entry takes up to five fields.

- `implemented` and `tested` each hold a verdict with `location`, `reasoning` and `result` (`satisfied` or `not-satisfied`).
  A verdict with a blank `reasoning` or any other key is refused, exit 2.
- `change` takes the string `"yes"` or `"no"`. Omit it only if no comparison is needed.
- `equivalent` maps the fingerprint of a [marked mutant](../../../../README.md#mark-an-equivalent-mutant) to an object with
  `result` (`equivalent` or `not-equivalent`) and `reasoning`. Put it under the requirement whose text holds the mark, the
  first one if several do. Without a usable answer the mutant still counts, exit 1.
- `unmutable` holds the verdict on [marked unmutable code](../../../../README.md#mark-code-that-nothing-can-mutate), with a
  `location` in the tagged tests. Without a usable answer the error stays, exit 1.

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

Use the variables from [Launch](../SKILL.md#launch) and create [the evidence directory](../SKILL.md#drive).
For this recipe, use `REPO=$("$SK/scripts/build-fixture.sh" override)` in place of the bare build.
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
- **Repeat.** Run `"$SK/scripts/run-earnest.sh" "$REPO" "$EV" judge2 check` without any edits.
  Expect exit `1` again. Check for identical SARIF with `cmp "$EV/judge1.stdout" "$EV/judge2.stdout"`.
  Use the [recording controls](#measurements-and-reuse) to count calls independently of displayed observations.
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

## Missing binding

From the repository root, leave the three feature tags intact and put only the binding file aside
in a fresh copy. Use the [evidence directory](../SKILL.md#drive) for both commands.

```bash
unset EARNEST_JUDGE
UNBOUND=$("$SK/scripts/build-fixture.sh" evidence)
mv "$UNBOUND/tests/test_lockout_bdd.py" "$UNBOUND/tests/test_lockout_bdd.py.saved"
"$SK/scripts/run-earnest.sh" "$UNBOUND" "$EV" linked lint
EARNEST_JUDGE="stub:$PKG/tests/fixtures/seeded-change/evidence-verdicts.json" \
  "$SK/scripts/run-earnest.sh" "$UNBOUND" "$EV" unbound check
```

Expect lint to exit `0` because all three IDs and titles match. Expect check to exit `1` and name
each missing execution at `tests/lockout.feature` lines 4, 10 and 16. Look for only the `trace` layer
in `unbound.stdout`, zero judged and evidenced credit, and no `.earnest/assessment.json` in `$UNBOUND`.
The only other finding is the `earnest/uncovered` note at `src/checkout/auth.py:28`. Its comparison is unavailable
because mandatory evidence is unmet.
Follow [Cleanup](../SKILL.md#cleanup) for `$UNBOUND`.

## Measurements and reuse

From the repository root, run these offline behavior tests to distinguish recorded questions from
observations carried forward in the report.

```bash
unset EARNEST_JUDGE
uv run --project packages/earnest pytest packages/earnest/tests/steps/test_bdd_evidence.py
uv run --project packages/earnest pytest packages/earnest/tests/steps/test_bdd_mutations.py
```

Expect three passing scenarios in the first module, seven in the second and exit `0` for each. The unchanged pair measures all three required cases
twice. The stub receives two questions on the first run and zero on the repeat. Both reports show
the same two observations. The other controls check each outline row's own branch and verify that
only linked tests and BDD cases can detect mutations, and each requirement needs one detection by its own.

## Offline process example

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
