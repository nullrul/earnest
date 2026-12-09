# judge

`earnest check` runs lint and measures which source lines each tagged test executes, then asks the judge whether each requirement is implemented and tested, then runs mutation checks against covered code and writes the record. The judge asks only about what changed since the requirement's entry in the record. When the text of a requirement changed, the change question comes first. The only model is the stub, `EARNEST_JUDGE=stub:<verdicts.json>`, which answers from a canned file. The record keeps the answers.

## Sub-features

- `judge-verdicts` turns canned answers into `earnest/judge-not-satisfied` findings.
- `judge-record` keeps one entry per requirement under `judge.requirements` in `.earnest/assessment.json` and reuses its verdicts on a rerun.
- `judge-change` asks the change question when the text of a requirement changed and Git gives its old text. The stub answers it from the `change` key.
- `judge-no-model` exits 2 when `EARNEST_JUDGE` is unset, before it reads a file.
- `judge-missing-answer` exits 2 when the canned file lacks an answer, also the `change` answer when the question is asked.

## The canned file

One JSON object. Each key is a requirement ID, and its value has up to three keys:

- `implemented` and `tested`: a verdict with `location`, `reasoning` and `result` (`satisfied` or `not-satisfied`).
- `change`: the answer to the change question, the string `"yes"` or `"no"`. Any other value exits 2. earnest reads the key only when it asks the question, so a file without it works until the text of a requirement changes.

```json
"checkout-req-2": {
  "tested": {"location": {"file": "tests/test_auth.py", "line": 11}, "reasoning": "...", "result": "satisfied"},
  "change": "no"
}
```

## How to get to it (user POV)

- Run `EARNEST_JUDGE=stub:<verdicts.json> earnest check` inside the project's top folder.

## Driving it with run-earnest.sh

Preconditions: `build-fixture.sh override` folder; `V=packages/earnest/tests/fixtures/seeded-change/judge-verdicts.json` as an absolute path; `export EARNEST_JUDGE=stub:$V`.

- **Run.** `run-earnest.sh "$REPO" "$EV" judge1 check`. Exit `1`.
- **Findings.** `judge1.stdout` results are, in order: `earnest/no-statement` (error, `openspec/specs/lockout/spec.md:43`, `checkout-req-3` has no SHALL or MUST, the reason for exit 1) and `earnest/judge-not-satisfied` (warning, `tests/test_auth.py:6`, `checkout-req-1` tested, naming the tested fingerprint). `judge1.stderr` starts `traced 100%, judged 33%, evidenced 33%` and ends `findings: 2, errors: 1`. `judge1.stdout` lists the layers `trace`, `judge` and `evidence`.
- **Record.** `judge1.record.json` has `version` `3`, `judge.requirements` with an entry for `checkout-req-1` and one for `checkout-req-2`, and `evidence` with an entry for `checkout-req-2`. Each judge entry has `commit`, `model`, `prompt`, `regions`, `text` and `verdicts`. Its `commit` is `null`, because the fixture folder is not a Git repository. A second run (`judge2`) exits `1` with a byte-identical `.stdout` (`rtk proxy diff` exit `0`).
- **Override.** In `$REPO/openspec/specs/lockout/spec.md`, add below the `checkout-req-1` implemented override a blank line and the override shown in the tested finding, followed by a reason Run `judge3`. Exit `1`, stderr starts `traced 100%, judged 66%, evidenced 33%`, ends `findings: 1, errors: 1`, and `judge3.stdout` has no `earnest/judge-not-satisfied`.
- **No model.** `unset EARNEST_JUDGE`, then `run-earnest.sh "$REPO" "$EV" nojudge check`. Exit `2`, empty stdout, stderr `earnest: earnest needs a model: set EARNEST_JUDGE to anthropic:<model> or stub:<path of a canned-verdict file>`.
- **Change key, answered.** The change question needs a Git folder. Build a new `override` folder `$G`. In `$G`, run `git init`, `git add -A` and `git -c user.name=x -c user.email=x@x.invalid commit -m init`, with `GIT_CONFIG_GLOBAL=/dev/null`, so that the folder has one commit of its files. Copy `judge-verdicts.json` to `$EV/change.json` and add `"change": "no"` to `checkout-req-2`. Set `EARNEST_JUDGE=stub:$EV/change.json`. Run `run-earnest.sh "$G" "$EV" change1 check`: exit `1`, and in `change1.record.json` the two entries of `judge.requirements` have a `commit` of 40 hex digits, the commit that you made. In `$G/openspec/specs/lockout/spec.md`, change the statement of `checkout-req-2` only, not that of `checkout-req-1`: write `SHALL, within one second,` for `SHALL`. Run `change2` with the same stub file. Exit `1`, stderr starts `traced 100%, judged 33%, evidenced 33%`, and the entry of `checkout-req-2` has a new `text` and a `commit` of `null`, because the edit is not committed.
- **Change key, missing.** Repeat the last bullet in a new Git folder with `$EV/no-change.json`, a plain copy of `judge-verdicts.json`, in both runs. `change1` exits `1`. `change2` exits `2`, with empty stdout and stderr ``earnest: the stub model's file holds no answer to `checkout-req-2` change``.

## Gotchas

- The canned `judge-verdicts.json` is keyed to the `override` overlay, whose `Override:` lines it honours. On a bare build the run exits 2 with ``earnest: the stub model's file holds no answer to `checkout-req-1` implemented``; that is a failed precondition, not a feature bug.
- Use only `stub:`; never an `anthropic:` model.
- Each `earnest check` runs the fixture's tests and mutmut in a temporary copy, so it takes seconds more than `earnest lint`.
- An override names the 12 hex digits that the finding prints. After any edit to the code or tests, take them from the new finding.
- An edit to the code or a test of a requirement asks its `implemented` and `tested` questions again, with each changed region as a diff.
- The change question comes only when the text of a requirement changed and Git gives its old text. A folder that is not a Git repository, as every `build-fixture.sh` folder is, judges a changed requirement in full and reads no `change` key.
- The record keeps the model as `stub:` and a digest of the canned file. Edit that file between two runs, and the next run asks every question again with no change question, so the stub file must keep its bytes across the runs of one recipe.
