# judge

`earnest check --judge` asks the judge whether each requirement is implemented and tested. The only model is the stub, `EARNEST_JUDGE=stub:<verdicts.json>`, which answers from a canned file. Answers are cached in the record.

## Sub-features

- `judge-verdicts` turns canned answers into `earnest/judge-not-satisfied` findings.
- `judge-cache` stores answers in `.earnest/assessment.json` and reuses them on a rerun.
- `judge-no-model` exits 2 when `EARNEST_JUDGE` is unset.
- `judge-missing-answer` exits 2 when the canned file lacks an answer.

## How to get to it (user POV)

- Run `EARNEST_JUDGE=stub:<verdicts.json> earnest check --judge` inside the project's top folder.

## Driving it with run-earnest.sh

Preconditions: `build-fixture.sh override` folder; `V=packages/earnest/tests/fixtures/seeded-change/judge-verdicts.json` as an absolute path; `export EARNEST_JUDGE=stub:$V`.

- **Run.** `run-earnest.sh "$REPO" "$EV" judge1 check --judge`. Exit `1`.
- **Findings.** `judge1.stdout` results are, in order: `earnest/no-statement` (error, `openspec/specs/lockout/spec.md:43`, `checkout-req-3~1` has no SHALL or MUST, the reason for exit 1) and `earnest/judge-not-satisfied` (warning, `tests/test_auth.py:6`, `checkout-req-1~1` tested, naming the fingerprint `4ffff4ef8350`). `judge1.stderr` starts `traced 100%, judged 33%, evidenced 0%` and ends `findings: 2, errors: 1`.
- **Cache.** `judge1.record.json` has `judge.cache` with two sha256 keys. A second run (`judge2`) exits `1` with a byte-identical `.stdout` (`rtk proxy diff` exit `0`).
- **Override.** In `$REPO/openspec/specs/lockout/spec.md`, add below the `checkout-req-1~1` implemented override a blank line and the line `Override: checkout-req-1~1 tested at 4ffff4ef8350, the gateway test covers the lockout.` Run `judge3`. Exit `1`, stderr starts `traced 100%, judged 66%, evidenced 0%`, ends `findings: 1, errors: 1`, and `judge3.stdout` has no `earnest/judge-not-satisfied`.
- **No model.** `unset EARNEST_JUDGE`, then `run-earnest.sh "$REPO" "$EV" nojudge check --judge`. Exit `2`, empty stdout, stderr `earnest: earnest needs a model: set EARNEST_JUDGE to anthropic:<model> or stub:<path of a canned-verdict file>`.

## Gotchas

- The canned `judge-verdicts.json` is keyed to the `override` overlay, whose `Override:` lines it honours. On a bare build the run exits 2 with `earnest: the stub model's file holds no answer to `checkout-req-1~1` implemented`; that is a failed precondition, not a feature bug.
- Use only `stub:`; never an `anthropic:` model.
- An override names the 12 hex digits that the finding prints. After any edit to the code or tests, take them from the new finding.
- The judge cache key includes the code and test regions, so editing either re-asks.
