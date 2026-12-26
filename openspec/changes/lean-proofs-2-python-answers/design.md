# Compare Python code with the model's answers

## Maps to

Components of the [architecture](/openspec/changes/lean-proofs-0-design/design/architecture.md#components): proof gate, answer
check (new), runners, evidence key and command surface. The decision that this change builds is [the design's
decision about changed answers](/openspec/changes/lean-proofs-0-design/design/architecture.md#d8), with its [answers
file](/openspec/changes/lean-proofs-0-design/design/architecture.md#answers-file).

The design was compared with the code on main at commit `5ed1532` on 2026-12-26. A throwaway prototype of this change, not
committed, tried by hand what the scenarios of the delta describe. Not tried were a project with Jest tests, lint with a second
requirement and the refused `Option`. It used the stand-in for Lean, so it shows nothing about Lean. These points differ from the design
or are missing in it:

- **The order of the changes.** Change 1 is not archived, so main has no capability `model-proof`. The delta of this change
  cannot pass this repository's lint before that. See [D7](#d7).
- **No exception reaches the observer.** It records phases in `pytest_runtest_logreport`, which gets a report without the
  exception. The fact about the assertion needs one more hook. See [D2](#d2).
- **`pytest_runner.py` needs no edit.** The fact travels as a fifth value of the row that `read_outcomes` already turns into
  a `Phase`.
- **What a test file is.** The design names a linked test file or a file in a test folder. `coverage._is_production` is the
  rule that already decides this for Python. It also calls `conftest.py` and each file that pytest collected a test file.
- **Case names.** The design never picks a case by its name. `evidence._campaign_nodes` gives tagged tests by function, and
  each example of a scenario by its full node ID. That ID comes from the feature file and not from the answers, so it is safe.
- **Equal inputs.** Two examples can state the same input, which the design does not mention. A test that builds a dictionary
  from the file would then miss a change of the first one. See [D5](#d5).
- **A model with one output** is refused with the other faults of a model, before any test, and not by the answer check.
- **A requirement with both pytest and Jest cases** gets no comparison in this change. See [D4](#d4).
- **An unusable `earnest.toml`** hides where the answers file is, while lint goes on. See [D6](#d6).
- **Tests of change 1.** Its fixture `proved-counter` compares nothing with a saved answer. Its scenarios that expect one
  note, or change what the model answers, need the edits in [the tasks](tasks.md#2-build).
- **Nothing in the design measured the time.** In the prototype each added pytest run of the tiny fixture took about 1 second
  in a cloud container. Four answers cost six runs.

The judge confirms `tested` from the text of the test, as before. A test that only reads the answers file shows it no
expected value. That is no error of the design, but a [risk](#risks).

## Structure

Paths start at `packages/earnest/`, unless they name a file at the root.

| File | Change | Lines, at most |
| --- | --- | --- |
| `src/earnest/proof.py` | The answers file, the refused answers, the changed-answer runs, the second note, the error for Jest cases | 120 |
| `src/earnest/pytest_observer.py` | The file in which an assertion of a test's own call failed | 20 |
| `src/earnest/evidence.py` | The new field of `Phase`, and the digest in the key | 8 |
| `src/earnest/cli.py` | The place of the comparison, and its stop | 9 |
| `src/earnest/rule.lean` | The refusal of an `Option` directly inside an `Option` | 3 |
| `tests/features/model_proof.feature`, `tests/steps/test_model_proof.py`, `tests/unit/test_proof.py`, `tests/unit/` for the observer and the key, `tests/proof_support.py` | Behaviour and unit tests | 500 with the fixture |
| `tests/fixtures/proved-counter/` | `proofs/shop-req-12/answers.json` (new), and a linked test that compares with it | in the 500 |
| `/README.md`, `/CLAUDE.md` | How to write the test, the two notes, the time and the limits; the rules for builders | none |

That is **160 lines** of production code. The design's [budget](/openspec/changes/lean-proofs-0-design/design/structure.md#line-budget)
says 125. The reason for the difference is a measurement and not an estimate: the working prototype has 127 new lines after
`ruff format`, without the few that `ruff check` still asks for, and the reviews of change 1 added about 15 percent to its
code. The tests get 500 lines instead of 250 to 300, because change 1 needed about 35 lines for each scenario with its steps
and this change has eleven. A build that needs more stops and says why.

| Operation | Home | Input | Output | Reads or writes |
| --- | --- | --- | --- | --- |
| Refuse answers that no test can compare | `proof._answers`, with `proof._whole` (new) for each number | What `rule.lean` printed | The answers, each input once, or a reason | None |
| Keep the answers file exact | `proof._stale` (new), called by `proof.prove` | Path, answers | Nothing, or the finding that stops the check | Writes `answers.json` with `reporter.replace_file` when it differs |
| Render the answers | `proof._rendered` (new) | Answers | The bytes of the file | None |
| Compare each answer | `proof.compare` (new) | Root, measured index, accepted models, binding | An error for each answer that nothing compared, or one note for each requirement | Runs pytest in private copies |
| Run a requirement's own cases once | `proof._ran` (new) | The bytes of one answers file, the cases | `pytest_runner.RunnerResult` | Writes only into a private copy |
| Note where an assertion failed | `pytest_runtest_makereport` (new) in `pytest_observer.py` | pytest's report and exception | The fifth value of the row in `outcomes.jsonl` | Private folder of the run |
| Refuse TypeScript | `proof.uncompared` | Measured index, accepted models | The error of a requirement with a linked Jest case | None |
| Bind saved evidence | `evidence._KeyInputs.key` | The answers file | The entry `answers` with its digest, only when the file exists | Reads it |

`_ran` reuses `evidence._copy`, `coverage._project_options`, `evidence.within` and `pytest_runner.run`. The cases go to pytest
behind the project's own options. `compare` picks them with `evidence._campaign_nodes` and `evidence._owned_jest_nodes`.
None of these functions changes, and neither does what `scripts/guard.py` calls.

The answers file holds one answer on each line, in ASCII, so that an error can name the line:

```json
{
  "answers": [
    {"input": [5, 2], "output": 3},
    {"input": [5, 5], "output": 0},
    {"input": [5, 6], "output": 0},
    {"input": [0, 0], "output": 0}
  ]
}
```

A linked test compares the code with it. It finds the file from its own place, because a mutation run moves both:

```python
ANSWERS = Path(__file__).parents[1] / "proofs/shop-req-12/answers.json"


# [utest->shop-req-12]
def test_free():
    for answer in json.loads(ANSWERS.read_text())["answers"]:
        assert free(*answer["input"]) == answer["output"]
```

## Runtime

### Save the answers

[earnest-scn-544](specs/model-proof/delta.md#scenario-a-missing-outdated-or-edited-answers-file-is-written-and-fails-the-check),
[earnest-scn-545](specs/model-proof/delta.md#scenario-values-that-json-cannot-keep-apart-are-refused) and
[earnest-scn-546](specs/model-proof/delta.md#scenario-a-model-that-always-gives-the-same-answer-is-refused).

```mermaid
sequenceDiagram
    participant C as "cli._check"
    participant P as "proof.prove"
    participant L as "rule.lean"
    participant F as "answers.json"
    C->>P: prove(root, index)
    loop Each complete folder in scope
        P->>L: _answers
        alt An Option directly inside an Option
            L-->>P: the reason, an error at the model file
        else
            L-->>P: scenarios and answers
            P->>P: _whole for each number, each input once
            Note over P: a number out of range, or one output for all, is an error at the model file
            P->>P: _compare: the comparator judges the proof
            opt Accepted
                P->>F: _stale compares every byte with _rendered
                opt Different or missing
                    P->>F: reporter.replace_file
                    Note over P: an error at the answers file
                end
            end
        end
    end
    P-->>C: Proved, stopped after any error
    opt Stopped
        C->>C: notes, _report(blocked), exit 1
    end
```

### Change one answer at a time

[earnest-scn-547](specs/model-proof/delta.md#scenario-a-planted-bug-fails-the-python-comparison-while-the-rule-stays-proved),
[earnest-scn-548](specs/model-proof/delta.md#scenario-an-answer-that-no-test-compares-is-named),
[earnest-scn-549](specs/model-proof/delta.md#scenario-a-crash-or-an-assertion-of-the-code-is-no-comparison),
[earnest-scn-550](specs/model-proof/delta.md#scenario-a-test-that-needs-other-tests-supports-no-comparison),
[earnest-scn-551](specs/model-proof/delta.md#scenario-each-usual-form-of-a-pytest-case-can-compare-the-answers),
[earnest-scn-552](specs/model-proof/delta.md#scenario-a-compared-model-gives-two-separate-notes) and
[earnest-scn-533](specs/model-proof/delta.md#scenario-a-confirmed-model-without-a-comparison-still-fails).

```mermaid
sequenceDiagram
    participant C as "cli._check"
    participant V as "evidence.validate"
    participant P as "proof.compare"
    participant R as "pytest_runner.run"
    participant O as "pytest_observer"
    participant A as "cli._ask_models"
    C->>V: the original run of all tests
    opt A linked test fails, as after a planted bug
        C->>C: notes, _report(blocked), exit 1
    end
    C->>P: compare(root, index, models, binding)
    loop Each accepted model without a linked Jest case
        loop Saved answers, each changed answer, saved answers
            P->>P: _ran: a fresh private copy with its own answers.json
            P->>R: only the requirement's own cases
            R->>O: pytest_runtest_makereport, pytest_runtest_logreport
            O-->>R: phases, each with the file of a failed assertion
            R-->>P: RunnerResult, or EvidenceError, exit 2
            alt Saved answers, and a case fails or none ran
                Note over P: one error, and no further run for this requirement
            else Changed answer, and no assertion in a test file failed
                Note over P: an error at the line of the answer, which names a crashed test
            end
        end
        Note over P: without an error, the second note
    end
    P-->>C: findings
    opt An error among them
        C->>C: notes, _report(blocked), exit 1
    end
    C->>C: judge.judge
    C->>A: _ask_models(index, models, model, record)
    A->>A: notes, and uncompared for each linked Jest case
    C->>C: mutation checks, write_record, _report
```

### Bind the saved evidence

[earnest-scn-553](specs/model-proof/delta.md#scenario-an-edited-answers-file-ends-the-saved-evidence).

```mermaid
sequenceDiagram
    participant C as "cli._lint"
    participant E as "evidence.keys"
    participant K as "_KeyInputs.key"
    C->>E: the saved evidence
    E->>K: each requirement with an entry
    alt The answers file exists
        K->>K: add its digest as answers
    else No file, or an unusable earnest.toml
        K->>K: the key as before this change
    end
    K-->>E: key
    C->>C: evidence.evidenced compares it with the saved key
```

## Layer review

Accepted by Claude to proceed on 2026-12-26, under the owner's standing instruction of 2026-12-23 ("You shouldn't wait on
me to review. Just land MRs and we'll review."). The owner has not reviewed it.

| Path | Layer crossed | What it adds |
| --- | --- | --- |
| Save | `prove` to `_stale` | The decision whether the file is exact, the write and its error |
| Save | `_stale` to `replace_file` | A reader sees the old or the new file whole |
| Compare | `_check` to `compare` | The decision for each answer, and the stop before the judge |
| Compare | `compare` to `_ran` | A fresh copy for each run, so that no run sees what another one left |
| Compare | `_ran` to `pytest_runner.run` | The process, its limits, the refused hooks and the reading of the results |
| Compare | `run` to the observer | The exception, which only the pytest process has |
| Evidence | `keys` to `key` | The one place that says what saved evidence depends on, for check and lint |

No layer only passes a call along. There is no new module, class, option or setting.

## Decisions

### D1

Compare the bytes of the answers file, not its values. In Python `True == 1`, so an edited answer could pass a comparison of
values, and two keys with one name hide each other. A formatter that rewrites the file then causes an error in each check, and
the README says to leave the file out. Comparing values with their types lost, because it needs code of its own.

### D2

Take the exception in a wrapper around `pytest_runtest_makereport`. pytest's support for `unittest` puts the exception into the
call only inside this hook, so a hook that runs before it sees none. Only a failed report of the call phase counts, so an
expected failure does not. The innermost frame inside the project decides, as the
[design](/openspec/changes/lean-proofs-0-design/design/architecture.md#d8) says. Reading the file from the text of the report
lost, because the project's options change that text. The project's own hooks cannot interfere, since `_refuse_hooks` refuses
them.

### D3

Use `pytest_runner.run` as it is, with its coverage, for each run. A lighter command would save a part of the second that a run
takes, and would need its own reading of results, limits and refusal of hooks. Running the saved answers first and last stays as
the design has it: it is one loop, and it costs two runs and no code.

There is no limit on the number of answers and no parallel run. The author chooses the inputs, and the README gives the
cost. A limit lost, because it would leave answers without a check.

### D4

A requirement with a linked Jest case keeps the temporary error, and its pytest cases are not tried with changed answers. It
cannot pass before change 3 whatever they show, so the runs would only cost time. The error keeps its place after the question
about the model and stops nothing, so that the model can be judged already. The errors of the comparison do stop the check, as
[mandatory evidence](/openspec/changes/lean-proofs-0-design/design/architecture.md#d9) does.

### D5

Keep each input once, in the order of its first appearance. The model is a function, so equal inputs have equal answers and
nothing is lost. The judge then sees each once as well.

### D6

The key of the saved evidence gets the entry `answers` only when the file exists. So no other key changes, and no saved
result of another project ends. With an unusable `earnest.toml` lint cannot find the file and leaves the entry out: a
requirement with a model then counts as traced, and every other one keeps its level. Raising the error there lost, because it
would take the level of every requirement. A new version of the detection rule lost, because it would end all saved evidence.

### D7

Keep the delta in `specs/model-proof/delta.md` until change 1 is archived, and then rename it to `spec.md`. This
repository's lint applies [each open change to main alone](/openspec/specs/self-lint/spec.md#requirement-the-repositorys-lint-applies-each-open-change).
Main does not hold the requirements of change 1 yet. Tried as `spec.md`, the delta gave 82 errors: the modified requirement was
not found, and every test and scenario of change 1 named an unknown ID. They would fail CI on main. In a copy with change 1
archived into main, the same text gave no error and 15 pending notes, one for each new requirement and scenario.

The same holds the other way round. Tests of this change would name IDs that change 1 does not have, so the lint of change 1
would fail as soon as the first of them is written. That is why building waits for the archive, as `openspec/config.yaml`
asks anyway.

Alternatives it beat: repeating all requirements of change 1 in this delta, which are 437 lines that must stay equal. Copying
the requirements of change 1 into main without its archive, which would say that its open task does not matter. Adding this
change's requirements to change 1, which would make one change of two.

## Risks

- **This change cannot be built yet.** The archive of change 1 waits for the owner's live trial. Nothing here removes that.
- **The judge may refuse the test.** Its question about `tested` holds the test and not the answers file. A test that only
  reads the file states no expected value there. The scenario tests beside it do. The live trial should include such a project.
  If the judge refuses, showing it the answers is a change of its own, because it changes the prompt of every project.
- **A loose comparison passes.** The note says so. The [design](/openspec/changes/lean-proofs-0-design/design/architecture.md#what-can-still-pass-falsely)
  lists this and the other gaps, such as a test that compares the answers with a copy of them.
- **A swapped answer can stop pytest itself.** A test module that asserts something about the answers while it is imported
  fails before any case runs. pytest then ends with an error, and the check exits 2 and not 1. It is no pass.
- **Time.** N + 2 more runs for each requirement with a model, in every check. A slow fixture of the project makes each slow.
- **The refusal of the nested `Option` runs only in Lean.** The stand-in repeats its words. Only
  [earnest-scn-545](specs/model-proof/delta.md#scenario-values-that-json-cannot-keep-apart-are-refused) with the real Lean is
  evidence for it.
- **A read-only checkout.** The answers file cannot be written there, and the check exits 2 with the system's message. A
  committed exact file is never written.
- **A supervised attempt that writes the file stays incomplete,** because the project's inputs changed. The next attempt can
  complete.
