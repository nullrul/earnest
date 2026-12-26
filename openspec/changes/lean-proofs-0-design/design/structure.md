# Structure

The [architecture](architecture.md) defines behavior and permissions. This is the target layout after the build changes.
Paths start at the repository root.

## File tree

```text
.
├─ .github/workflows/ci.yml           (edit)   Add the new Lean release, later drop 4.19.0.
├─ README.md                          (edit)   Explain the feature, its limits and the example.
├─ CLAUDE.md                          (edit)   Add the proof rules. Drop the capacity proof.
├─ openspec/specs/
│  ├─ model-proof/                    (new)    Hold the requirements of this feature.
│  ├─ judge-check/                    (edit)   Cover the question about a model, then the new warning.
│  ├─ spec-lint/                      (edit)   Allow for the new warning.
│  ├─ trace-check/                    (edit)   Allow for the new warning.
│  ├─ open-changes/                   (edit)   Allow for the new warning.
│  ├─ capacity-contract/              (delete) Retired in change 4.
│  └─ capacity-proof/                 (delete) Retired in change 4.
├─ packages/earnest/
│  ├─ src/earnest/
│  │  ├─ proof.py                     (new)    Check models, proofs and answers.
│  │  ├─ rule.lean                    (new)    Build the rule and compute the answers in Lean's kernel.
│  │  ├─ specs.py                     (edit)   Give the IDs of main and all open changes.
│  │  ├─ judge/
│  │  │  ├─ model.txt                 (new)    Ask whether a model states its requirement.
│  │  │  ├─ equivalent.py             (edit)   Confirm models beside the marks.
│  │  │  ├─ claude_code.py            (edit)   Share that request.
│  │  │  └─ __init__.py               (edit)   Answer it from the stub's file.
│  │  ├─ cli.py                       (edit)   Call the steps in order.
│  │  ├─ reporter.py                  (edit)   Name one note and one warning.
│  │  ├─ evidence.py                  (edit)   Bind saved results to the answers file.
│  │  ├─ pytest_observer.py           (edit)   Say whether a test's own assertion failed.
│  │  ├─ pytest_runner.py             (edit)   Read that fact.
│  │  ├─ jest_runner.py               (edit)   Accept an edit of the private copy.
│  │  ├─ lean.py                      (delete) Capacity only.
│  │  ├─ outputs.py                   (edit)   Drop the counter part.
│  │  └─ supervisor.py                (edit)   Drop the counter part.
│  └─ tests/
│     ├─ features/model_proof.feature (new)    Specify the behavior at the command line.
│     ├─ steps/test_model_proof.py    (new)    Bind it, offline and with the real Lean.
│     ├─ unit/test_proof.py           (new)    Test each refusal without Lean.
│     ├─ proof_support.py             (new)    What both share.
│     ├─ fixtures/proved-counter/     (new)    One small project in Python and TypeScript.
│     └─ fixtures/lean-stand-in/      (new)    Answer like the Lean tools, for offline tests.
└─ examples/capacity-counter/         (edit)   Become an ordinary project.
   ├─ counter.py                      (new)    The Python function under test.
   ├─ proofs/capacity-req-1/
   │  ├─ Model.lean                   (new)    Summary, model, rule and examples.
   │  ├─ Proof.lean                   (new)    The proof.
   │  └─ answers.json                 (new)    Written by `earnest check`.
   ├─ tests/                          (edit)   Compare `counter.py` with the answers.
   └─ Counter.lean, prove.py, validate.py, IndependentCases.json, frozen-v1/ (delete)
```

A user's project gains only the folder `proofs/<requirement ID>/` with its three files, for each requirement with a model.

## Module boundaries

| Path | Responsible for | Component |
| --- | --- | --- |
| `src/earnest/proof.py` (new) | The proof folders, the warnings, the Lean runs, the configuration and wrapper of the sandbox, the reading of the report, the answers file, the swapped answers and both notes | Proof gate, answer check |
| `src/earnest/rule.lean` (new) | Inside Lean: the permitted types, the literal examples, rejects and inputs, the kernel's answers, and the rule as a compiled module for the export | Proof gate |
| `src/earnest/specs.py` | The requirement IDs that a proof folder may name | Spec reader |
| `src/earnest/judge/` | The question about a model, its saved confirmations and its refusals | Judge |
| `src/earnest/cli.py` | The place of each step in lint and check | Command surface |
| `src/earnest/evidence.py` | The digest of the answers file in the evidence key, for a check and for lint | Evidence |
| `src/earnest/pytest_observer.py`, `pytest_runner.py` | How a pytest case failed | Runners |
| `src/earnest/jest_runner.py` | A run of selected cases in a copy that the caller edited | Runners |
| `src/earnest/reporter.py` | The rules `earnest/proof` (new) at the level note and `earnest/unproved` (new) at the level warning, and its count | Reporter |

## What each change reuses

| Need | Existing code |
| --- | --- |
| Text of the requirement in the question about the model | `_shown_statement` and `_shown_steps` in `judge/change.py`, with each scenario's entry of `Item.scenario_ids`. `judged_text` leaves the IDs out and stays unchanged, because saved verdicts rest on it. |
| Mark the model file as untrusted data | `_block` in `judge/__init__.py`, and the last paragraph of `judge/unmutable.txt` |
| Know the IDs of main and all open changes | The tokens that `read` in `specs.py` already collects for the next free ID, without the archive |
| Ask once, reuse a confirmation and never repeat a refused question | `_answer`, `saved`, `_refuse`, `_refusal` and `rejections` in `judge/equivalent.py` |
| Send the question and check that the answer cites a line of the model file | `ClaudeCode.unmutable` in `judge/claude_code.py`, which does both for any text and regions |
| Build the rule and compute the answers | The trial's program, `trial/lean/Earnest.lean` at commit `0067c34`, without the parts that `rule.lean` [leaves out](#l2) |
| Run Lean with a time limit and end all its processes | `_process` and `PrivateFolder` in `evidence.py` |
| Reject a bad proof, stop early and choose the exit code | `_failed` and `EvidenceError` in `evidence.py`, and `_report` with `blocked` in `cli.py` |
| Write the answers file in one step | `replace_file` in `reporter.py` |
| Find a requirement's own cases | `_campaign_nodes` and `_owned_jest_nodes` in `evidence.py` |
| Run them in a private copy with pytest | `_copy` in `evidence.py`, `_project_options` in `coverage.py`, and `run` in `pytest_runner.py` with the cases added to its options |
| Run them in a private copy with Jest | `in_copy` in `jest_runner.py`, with results matched by file and position, and the field `assertion` of each `Case` |
| Notice an edit during the check | `input_version` and `verify_inputs` in `evidence.py`, which already cover every file in `proofs/` |

## Line budget

Lines of production code, Lean included, counted with blank lines and comments. The
[trial](architecture.md#facts-and-their-sources) showed that the Lean part is a program and not a few short texts, so the
budget of the first change grew from 265 to 470. A build change that needs more than its budget stops and says why before it
goes on. Change 1 [took more than its budget](/openspec/changes/lean-proofs-1-checked-model/design.md#lines-as-built), in
production lines and tests, so the totals below, which come from the budgets, are too low.

| Change | New or changed lines, at most | Where |
| --- | --- | --- |
| `lean-proofs-1-checked-model` | 470 | `rule.lean` 190, `proof.py` 170, `judge/equivalent.py` 50, `judge/claude_code.py` and `judge/__init__.py` 25, `specs.py` 10, `cli.py` and `reporter.py` 25 |
| `lean-proofs-2-python-answers` | 125 | `proof.py` 80, `evidence.py` 10, `pytest_observer.py` and `pytest_runner.py` 25, `cli.py` 10 |
| `lean-proofs-3-typescript-answers` | 40 | `proof.py` 20, `jest_runner.py` 15, `reporter.py` 5 |
| `lean-proofs-4-capacity-example` | 40, and about 1,269 removed | The example's function and Lean files |

The feature ends at most at 675 new lines and about 590 fewer in total. The prompt `model.txt` adds
about 25 lines of text. The tests may grow by 350, 300, 250 and 60 lines
in the four changes, while change 4 removes about 4,290 lines of capacity tests, features and fixtures.

Of the 250 lines of change 3, 100 are for existing tests that name every finding. The new warning gives each of their
requirements one more. The shared step "the SARIF log holds exactly these findings:" in `tests/conftest.py` leaves
`earnest/unproved` out, and only `model_proof.feature` asserts it. The promise itself changes in the four edited specs, among
others in
[`earnest-scn-12`](/openspec/specs/spec-lint/spec.md#scenario-a-project-whose-specs-code-and-tests-agree-has-no-findings),
[`earnest-scn-90`](/openspec/specs/open-changes/spec.md#scenario-a-tag-left-by-a-removal-gives-the-removed-requirement-no-credit),
[`earnest-scn-1`](/openspec/specs/trace-check/spec.md#scenario-every-seeded-broken-link-is-a-finding-at-its-file-and-line)
and [`earnest-scn-4`](/openspec/specs/judge-check/spec.md#scenario-earnest-lint-asks-no-model-even-when-a-judge-is-set).

## What the capacity code becomes

| Today | Lines | After change 4 |
| --- | --- | --- |
| `packages/earnest/src/earnest/lean.py` | 344 | Deleted. `proof.py` starts afresh, because the comparator replaces its axiom check, its error patterns and its module digests. |
| `examples/capacity-counter/prove.py` | 351 | Deleted. `earnest check` does its work. |
| `examples/capacity-counter/validate.py` | 238 | Deleted. The examples in the model file and the judge's confirmation replace it. |
| `outputs.py` from `COUNTER_INPUTS` to `assess_counter` | about 106 | Deleted. The general output checks stay. |
| `supervisor.py` from `_versioned` to `supervise_counter` | about 230 | Deleted. The general `supervise` stays, and sees a failed proof as a check with a nonzero exit. |

| Requirement | Successor in `model-proof` (new) | What changes |
| --- | --- | --- |
| [earnest-req-31](/openspec/specs/capacity-contract/spec.md#requirement-challenge-the-translation-with-independent-cases) | Examples tied to scenarios, rejects, and the judge's confirmation | The scenarios and a judge that is not shown the code are the independent challenge. The 26 cases, and the rule that a checker records them before it sees the contract, go. |
| [earnest-req-32](/openspec/specs/capacity-contract/spec.md#requirement-freeze-and-verify-a-reviewed-contract) | The judge's confirmation, bound to the exact text | A saved answer replaces the frozen folder. No person has to review the model. |
| [earnest-req-47](/openspec/specs/capacity-proof/spec.md#requirement-check-the-theorem-on-the-actual-counter) | The judged proof | The theorem is about the model. The code under test is Python and is tested, never proved. |
| [earnest-req-48](/openspec/specs/capacity-proof/spec.md#requirement-bind-proof-evidence-to-exact-versions) | A fresh proof in every check, and the text that a confirmation is bound to | Its nine equivalence marks go with `lean.py`. |
| [earnest-req-49](/openspec/specs/capacity-proof/spec.md#requirement-verify-every-planned-execution-independently) | The swapped answers, with the existing rules for linked tests | Ordinary measured test runs replace the planned driver calls. |
| [earnest-req-50](/openspec/specs/capacity-proof/spec.md#requirement-decide-the-counter-run-from-three-independent-results) | The two notes and the exit code | The separate receipt goes. The proof still never completes a requirement alone. |

The delta of change 4 removes all six, which needs the [owner's approval](architecture.md#open-approvals). Their numbers
are never used again. None of them is on the guarded list in `.github/guarded-requirements.txt`. The guard itself runs
no Lean, so a guarded requirement with a model would keep only its test evidence there.

## Layout decisions

### L1

One new module, `proof.py`, holds the feature except for the judge's question, which stays with the marks whose saved answers
it shares. The package keeps its layout.

Alternatives it beat: a `lean/` package with a file for each step, too much for one Python module and one Lean file.
Growing `lean.py`, whose functions all name the counter and are deleted in the end.

### L2

The Lean program is one file in the package, `rule.lean`, which `lean --run` starts from there. The build already packs every
file below `src/earnest`, as it does for `judge/prompt.txt`, so it needs no packaging rule. It takes the names of the five
definitions as fixed and prints one JSON object: the scenario ID of each example with the answers, or the reason for a
refusal.

It stays as small as it can be. The trial's version had 263 lines. `rule.lean` leaves out what only the trial needed: the
compiled run of the model, the comparison with a text statement, the mode for many models in one file, the timings and the
second depth limit. That leaves about 190.

The Lake configuration, its manifest, the comparator's configuration and the wrapper around `bwrap` are a few lines each.
They stay in `proof.py` and exist only in private folders, so that no copy in the project can differ from them.

Alternatives it beat: the program as a string in `proof.py`, as the driver is in `lean.py` today, where no editor or compiler
checks 190 lines. Generated statement text, which a hostile model file [can bend](architecture.md#d4). Reading Lean's exported
file in Python, which would need a second implementation of Lean's evaluation.

### L3

Offline tests replace the Lean tools with a small program that answers like them, as the fixture `capacity-checker` does
today. The exit scenario of each change also runs with the real release under `EARNEST_TEST_REAL_LEAN=1`, in the CI job
that already does so. Only that run is evidence that a proof was checked, and only it runs `rule.lean`. So each refusal of
`rule.lean` that a requirement names also has a scenario that runs there.

Alternatives it beat: requiring Lean for the whole suite, which would make every developer download it.
