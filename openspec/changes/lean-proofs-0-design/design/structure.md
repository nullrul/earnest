# Structure

The [architecture](architecture.md) defines behavior and permissions. This is the target layout after the build changes.
Paths start at the repository root.

## File tree

```text
.
├─ .github/workflows/ci.yml           (edit)   Add the new Lean release, later drop 4.19.0.
├─ README.md                          (edit)   Explain the feature, its limits and the example.
├─ CLAUDE.md                          (edit)   Add the approval rule. Drop the capacity proof.
├─ openspec/specs/
│  ├─ model-proof/                    (new)    Hold the requirements of this feature.
│  ├─ spec-lint/                      (edit)   Cover the new word and the approval line.
│  ├─ capacity-contract/              (delete) Retired in change 4.
│  └─ capacity-proof/                 (delete) Retired in change 4.
├─ packages/earnest/
│  ├─ src/earnest/
│  │  ├─ proof.py                     (new)    Check approvals, proofs and answers.
│  │  ├─ specs.py                     (edit)   Read `proof` and the approval line.
│  │  ├─ index.py                     (edit)   Carry both on the requirement.
│  │  ├─ cli.py                       (edit)   Call the two steps in order.
│  │  ├─ reporter.py                  (edit)   Name one more note.
│  │  ├─ evidence.py                  (edit)   Bind saved results to the proof files.
│  │  ├─ pytest_observer.py           (edit)   Say whether a test's own assertion failed.
│  │  ├─ pytest_runner.py             (edit)   Read that fact.
│  │  ├─ jest_runner.py               (edit)   Accept an edit of the private copy.
│  │  ├─ lean.py                      (delete) Capacity only.
│  │  ├─ outputs.py                   (edit)   Drop the counter part.
│  │  └─ supervisor.py                (edit)   Drop the counter part.
│  └─ tests/
│     ├─ features/model_proof.feature (new)    Specify the behavior at the command line.
│     ├─ steps/test_model_proof.py    (new)    Bind it, offline and with the real Lean.
│     ├─ fixtures/proved-counter/     (new)    One small project in Python and TypeScript.
│     └─ fixtures/lean-stand-in/      (new)    Answer like the Lean tools, for offline tests.
└─ examples/capacity-counter/         (edit)   Become an ordinary project.
   ├─ openspec/specs/remaining-capacity/spec.md (edit) Ask for the proof and hold the approval.
   ├─ counter.py                      (new)    The Python function under test.
   ├─ proofs/capacity-req-1/
   │  ├─ Model.lean                   (new)    Model, rule, examples and inputs.
   │  ├─ Proof.lean                   (new)    The proof.
   │  └─ answers.json                 (new)    Written by `earnest check`.
   ├─ tests/                          (edit)   Compare `counter.py` with the answers.
   └─ Counter.lean, prove.py, validate.py, IndependentCases.json, frozen-v1/ (delete)
```

A user's project gains only the folder `proofs/<requirement ID>/` with its three files.

## Module boundaries

| Path | Responsible for | Component |
| --- | --- | --- |
| `src/earnest/proof.py` (new) | The fingerprint, the gap of a missing approval, the two Lean runs, the answers file, the swapped answers and both notes | Proof gate, answer check |
| `src/earnest/specs.py`, `index.py` | The word `proof`, the approval line and its near-misses, both kept apart from test kinds and marks | Spec reader |
| `src/earnest/cli.py` | The place of each step in lint and check | Command surface |
| `src/earnest/evidence.py` | The `proof` part of the evidence key, for a check and for lint | Evidence |
| `src/earnest/pytest_observer.py`, `pytest_runner.py` | How a pytest case failed | Runners |
| `src/earnest/jest_runner.py` | A run of selected cases in a copy that the caller edited | Runners |
| `src/earnest/reporter.py` | The rule `earnest/proof` (new) at the level note | Reporter |

## What each change reuses

| Need | Existing code |
| --- | --- |
| Read, place and validate the approval line | `_key`, `_claim`, `_MARK` and `_obscured` in `specs.py`, and the type `Mark` in `index.py` |
| Text of the requirement and its scenarios in the fingerprint | `judged_text` in `judge/change.py`, and `canonical` in `reporter.py` |
| Allow a missing approval in an unfinished change | `_gap_rule` in `structural.py` |
| Run Lean with a time limit and end all its processes | `_process` and `PrivateFolder` in `evidence.py` |
| Reject a bad proof, stop early and choose the exit code | `_failed` and `EvidenceError` in `evidence.py`, and `_report` with `blocked` in `cli.py` |
| Write the answers file in one step | `replace_file` in `reporter.py` |
| Find a requirement's own cases | `_campaign_nodes` and `_owned_jest_nodes` in `evidence.py` |
| Run them in a private copy with pytest | `_copy` in `evidence.py`, `_project_options` in `coverage.py`, and `run` in `pytest_runner.py` with the cases added to its options |
| Run them in a private copy with Jest | `in_copy` in `jest_runner.py`, with results matched by file and position, and the field `assertion` of each `Case` |
| Notice an edit during the check | `input_version` and `verify_inputs` in `evidence.py`, which already cover every file in `proofs/` |

## Line budget

Lines of production code, counted with blank lines and comments. A build change that needs more than its budget stops
and says why before it goes on.

| Change | New or changed lines, at most | Where |
| --- | --- | --- |
| `lean-proofs-1-approved-proof` | 215 | `proof.py` 160, `specs.py` and `index.py` 35, `cli.py` and `reporter.py` 20 |
| `lean-proofs-2-python-answers` | 130 | `proof.py` 80, `evidence.py` 15, `pytest_observer.py` and `pytest_runner.py` 25, `cli.py` 10 |
| `lean-proofs-3-typescript-answers` | 30 | `proof.py` 15, `jest_runner.py` 15 |
| `lean-proofs-4-capacity-example` | 40, and about 1,269 removed | The example's function and Lean files |

The feature ends at most at 415 new lines and about 850 fewer in total. The tests may grow by 350, 300, 150 and 60 lines
in the four changes, while change 4 removes about 4,290 lines of capacity tests, features and fixtures.

## What the capacity code becomes

| Today | Lines | After change 4 |
| --- | --- | --- |
| `packages/earnest/src/earnest/lean.py` | 344 | Deleted. `proof.py` starts afresh, because the comparator replaces its axiom check, its error patterns and its module digests. |
| `examples/capacity-counter/prove.py` | 351 | Deleted. `earnest check` does its work. |
| `examples/capacity-counter/validate.py` | 238 | Deleted. The examples in the model file and the approval line replace it. |
| `outputs.py` from `COUNTER_INPUTS` to `assess_counter` | about 106 | Deleted. The general output checks stay. |
| `supervisor.py` from `_versioned` to `supervise_counter` | about 230 | Deleted. The general `supervise` stays, and sees a failed proof as a check with a nonzero exit. |

| Requirement | Successor in `model-proof` (new) | What changes |
| --- | --- | --- |
| [earnest-req-31](/openspec/specs/capacity-contract/spec.md#requirement-challenge-the-translation-with-independent-cases) | Examples that the rule must accept and reject | The examples stand in the approved file. The 26 cases, and the rule that a checker records them before it sees the contract, go. |
| [earnest-req-32](/openspec/specs/capacity-contract/spec.md#requirement-freeze-and-verify-a-reviewed-contract) | The approval and its fingerprint | A line in the spec replaces the frozen folder. |
| [earnest-req-47](/openspec/specs/capacity-proof/spec.md#requirement-check-the-theorem-on-the-actual-counter) | The judged proof | The theorem is about the model. The code under test is Python and is tested, never proved. |
| [earnest-req-48](/openspec/specs/capacity-proof/spec.md#requirement-bind-proof-evidence-to-exact-versions) | The fingerprint and the evidence key | Its nine equivalence marks go with `lean.py`. |
| [earnest-req-49](/openspec/specs/capacity-proof/spec.md#requirement-verify-every-planned-execution-independently) | The swapped answers, with the existing rules for linked tests | Ordinary measured test runs replace the planned driver calls. |
| [earnest-req-50](/openspec/specs/capacity-proof/spec.md#requirement-decide-the-counter-run-from-three-independent-results) | The two notes and the exit code | The separate receipt goes. The proof still never completes a requirement alone. |

The delta of change 4 removes all six, which needs the [owner's approval](architecture.md#open-approvals). Their numbers
are never used again. None of them is on the guarded list in `.github/guarded-requirements.txt`. The guard itself runs
no Lean, so a guarded requirement that asks for a proof would keep only its test evidence there.

## Layout decisions

### L1

One new module, `proof.py`, holds the whole feature. The package keeps its flat layout with one module for each component.

Alternatives it beat: a `lean/` package with a file for each step, too much for about 255 lines. Growing `lean.py`, whose
functions all name the counter and are deleted in the end.

### L2

The generated Lean files are short texts in `proof.py`, as the driver is in `lean.py` today. They exist only in private
folders, so that no copy in the project can differ from them.

Alternatives it beat: template files in the package, which need packaging rules for a few lines each.

### L3

Offline tests replace the Lean tools with a small program that answers like them, as the fixture `capacity-checker` does
today. The exit scenario of each change also runs with the real release under `EARNEST_TEST_REAL_LEAN=1`, in the CI job
that already does so. Only that run is evidence that a proof was checked.

Alternatives it beat: requiring Lean for the whole suite, which would make every developer download it.
