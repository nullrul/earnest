# Check a model and its proof

## Maps to

Components of the [architecture](/openspec/changes/lean-proofs-0-design/design/architecture.md#components): command
surface, spec reader, proof gate (new), judge and reporter. Modules and their budget are in the design's
[structure](/openspec/changes/lean-proofs-0-design/design/structure.md#line-budget). The answer check, the answers file and
the evidence key belong to the next change.

The code on main was compared with the design on 2026-12-25, at commit `c57ef5b`. Every helper that the design names still exists. These
points are new or differ from it:

- The design passes a failed request on to `settle`. That function takes no failure today, only `settle_unmutable` does.
  `settle` and `cli._settled` gain one, with an empty default, because `scripts/guard.py` calls `cli._settled` too.
- The spec tokens that `specs.read` collects for the next free ID include the archive. The known requirement IDs leave it out.
- A finding of `evidence._failed` starts with "is not evidenced". A requirement whose model is refused or not yet compared can
  be evidenced, so these errors [use their own words](#d5).
- A wrong `earnest.toml` stops `earnest check`, and lint goes on. This [stays so](#d6).
- The design recommends saving a refusal at once. This change [does not](#d7).
- A supervised attempt in which only the model is refused ends Incomplete, not Failed, because the supervisor reads the exit
  code and no fact about models. It never ends Complete.

### Open until the trial

The first task tries the real Lean 4.37.0 in CI. It started on 2026-12-25 beside this design, and its result is not in yet.
Nothing below states these points as facts:

| Open point | What depends on it | If it fails |
| --- | --- | --- |
| The generated Lean text for the theorem, the run of the model and the kernel checks, for each permitted type | `proof._answers` (new), `proof._compare` (new) | Stop. [Without a kernel check](/openspec/changes/lean-proofs-0-design/design/architecture.md#d7) the design goes back to the owner |
| Whether a hostile model file can bend that text | Terms or parsed text, as the [design](/openspec/changes/lean-proofs-0-design/design/architecture.md#d4) says | Stop and report |
| The names of the report's steps, its fields and the exit codes | How a rejected proof is told from a check that could not run | Exit 2 for every unknown step |
| The Lake manifest and configuration that the comparator accepts | `proof._compare` | Stop and report |
| What the sandbox needs on the CI runner | The install step in `ci.yml` | Stop and report |
| What a proof file can read or send from the sandbox, and whether `elan` can fetch a toolchain | The limits in the README, and which `lean` Earnest calls | Name the limit, and ask the owner if a proof can reach the network |
| Whether Earnest as root can start the comparator as another user | Nothing here: root is refused | Refusal stays |
| The sha256 of the release file | The install step in `ci.yml` | No download without it |

## Structure

Paths start at `packages/earnest/`, unless they name a file at the root.

| File | Change | Lines, at most |
| --- | --- | --- |
| `src/earnest/proof.py` (new) | Proof folders, both Lean runs, the note and the error of a missing comparison | 155 |
| `src/earnest/judge/equivalent.py` | The question about a model, its saved answers and refusals | 50 |
| `src/earnest/judge/claude_code.py`, `src/earnest/judge/__init__.py` | The request, the stub's answer under the key `model` | 25 |
| `src/earnest/judge/model.txt` (new) | The prompt | about 25 lines of text |
| `src/earnest/specs.py` | The IDs of all requirements in main and the open changes | 10 |
| `src/earnest/cli.py`, `src/earnest/reporter.py` | The order of the steps, `earnest/proof` and `earnest/unproved` | 25 |
| `tests/features/model_proof.feature`, `tests/steps/test_model_proof.py`, `tests/unit/test_proof.py` (all new) | Behaviour and unit tests | 350 with the fixtures |
| `tests/fixtures/proved-counter/`, `tests/fixtures/lean-stand-in/` (both new) | One Python project with a model, and programs that answer like `lean`, `lake` and `bwrap` | in the 350 |
| `/.github/workflows/ci.yml` | Lean 4.37.0, `bubblewrap` and one more test step in `test-real-tools` | none |
| `/README.md`, `/CLAUDE.md` | What a model gives today, its limits, and the rules for builders | none |

That is 265 lines of production code, the design's budget. A build that needs more stops and says why.

| Operation | Home | Input | Output | Reads or writes |
| --- | --- | --- | --- | --- |
| Give the known requirement IDs | `specs.read` | Spec tokens of main and the open changes | `Specs.declared` (new) | Reads specs, as today |
| Check the proof folders | `proof.folder_findings` (new) | Root, specs, index | `gap` and `orphaned` findings, or `OSError` for a link | Reads `proofs/` |
| Check every model in scope | `proof.prove` (new) | Root, index | `proof.Proved` (new): accepted models with their outputs, errors and warnings | Runs the two steps below |
| Find and pin Lean | `proof._tools` (new) | `PATH`, user ID | Absolute paths, or `EvidenceError` | Starts `lean` in an empty private folder |
| Run the model | `proof._answers` (new) | Model file | Confirmed outputs, or a reason | Runs Lean in a private folder |
| Judge the proof | `proof._compare` (new) | Both files | Accepted, a reason, or `EvidenceError` | Runs `lake comparator` in a second private folder |
| Render the question | `equivalent.model_text` (new) | Item, model file, outputs | Text for the judge | None |
| Settle the models | `equivalent.settle_models` (new) | Index, accepted models, judge, saved answers | `equivalent.Settled` | At most one request for each model |
| Ask the judge | `confirm` (new) on `judge.Model`, `judge.Stub` and `claude_code.ClaudeCode` | Requirement, text, a `Region` over the model file | A verdict that cites a line of it | One request |
| Say what was proved | `proof.notes` (new) | Accepted models, settled answers | `earnest/proof` notes | None |
| Say what is missing | `proof.uncompared` (new) | Accepted models | One error for each | None |

`ClaudeCode.confirm` is the request of `ClaudeCode.unmutable` under a second name, since that already validates a verdict against
any regions. `settle_models` reuses `_answer`, `saved`, `_refuse`, `_refusal` and `rejections`. `prove` reuses `_process`,
`PrivateFolder`, `_failed` and `test_folder` of `evidence.py`.

The assessment gains one part in the `judge` slot of the scope, only when a model was confirmed:

```json
{
  "models": {
    "shop-req-12": {
      "sha256:<question>": {
        "model": "claude-code:<full-id>",
        "question": "sha256:<question>",
        "result": "satisfied",
        "reasoning": "Both scenarios and the rule for a full counter follow from the model.",
        "path": "proofs/shop-req-12/Model.lean",
        "line": 6
      }
    }
  }
}
```

A refusal has the shape of a refused `**Unmutable**` mark and goes into the existing `rejections` part, which only grows. The
stub reads its answer from its file:

```json
{
  "shop-req-12": {
    "model": {
      "result": "satisfied",
      "reasoning": "The rule states both scenarios.",
      "location": { "file": "proofs/shop-req-12/Model.lean", "line": 6 }
    }
  }
}
```

## Runtime

### Find the proof folders

[earnest-scn-510](specs/model-proof/spec.md#scenario-a-proof-folder-without-its-model-proof-or-summary-is-an-error),
[earnest-scn-511](specs/model-proof/spec.md#scenario-a-linked-proof-folder-is-refused),
[earnest-scn-512](specs/model-proof/spec.md#scenario-a-proof-folder-under-an-unknown-id-is-an-error) and
[earnest-scn-513](specs/model-proof/spec.md#scenario-a-proof-folder-of-an-open-change-waits-for-that-change).

```mermaid
sequenceDiagram
    participant C as "cli._lint or cli._check"
    participant R as "cli._read"
    participant S as "specs.read"
    participant P as "proof.folder_findings"
    C->>R: _read(root, change)
    R->>S: read(root, change)
    S-->>R: Specs, with the declared requirement IDs
    R->>R: build_index, structural.check
    R->>P: folder_findings(root, specs, index)
    alt A link in the way
        P-->>C: OSError, exit 2
    else
        P-->>R: gap and orphaned findings
        R-->>C: index, levels, findings, record
    end
    Note over C: lint reports. Check goes on to proof.prove, which stops it for a gap
```

### Check the models before the tests

[earnest-scn-514](specs/model-proof/spec.md#scenario-a-model-that-contradicts-a-scenario-example-fails-its-requirement),
[earnest-scn-515](specs/model-proof/spec.md#scenario-examples-and-rejects-that-test-nothing-fail-the-requirement),
[earnest-scn-516](specs/model-proof/spec.md#scenario-a-replaced-lean-function-cannot-change-an-answer-unseen),
[earnest-scn-517](specs/model-proof/spec.md#scenario-a-scenario-that-no-example-names-is-listed),
[earnest-scn-518](specs/model-proof/spec.md#scenario-a-sound-proof-is-accepted-and-a-skipped-one-is-rejected),
[earnest-scn-519](specs/model-proof/spec.md#scenario-a-proof-that-adds-an-assumption-or-proves-another-rule-is-rejected),
[earnest-scn-520](specs/model-proof/spec.md#scenario-one-report-names-every-failed-model),
[earnest-scn-521](specs/model-proof/spec.md#scenario-a-missing-tool-or-another-lean-version-stops-the-check),
[earnest-scn-522](specs/model-proof/spec.md#scenario-a-sandbox-that-does-not-start-is-no-verdict-on-the-proof),
[earnest-scn-523](specs/model-proof/spec.md#scenario-root-cannot-check-a-proof),
[earnest-scn-524](specs/model-proof/spec.md#scenario-a-project-without-a-model-needs-no-lean) and
[earnest-scn-525](specs/model-proof/spec.md#scenario-a-failed-test-leaves-the-proof-in-the-report).

```mermaid
sequenceDiagram
    participant C as "cli._check"
    participant P as "proof.prove"
    participant E as "evidence"
    participant L as "Lean 4.37.0"
    C->>E: input_version(root, scope)
    C->>C: _read, _expected
    C->>P: prove(root, index)
    P->>E: test_folder(root), exit 2 for a wrong setting
    alt No proof folder in scope
        P-->>C: nothing, without a look at Lean
    else
        P->>P: _tools refuses root
        P->>E: _process: lean version and location
        E->>L: in an empty private folder
        Note over P: a missing tool or another version is EvidenceError, exit 2
        loop Each complete folder in scope
            P->>P: _answers
            P->>E: PrivateFolder, _process
            E->>L: run the model, then confirm its outputs in the kernel
            alt An example, a reject or an output does not hold
                P->>E: _failed
            else
                P->>P: _compare
                P->>E: PrivateFolder, _process
                E->>L: lake comparator --paranoid --json
                Note over P: accepted, a reason for _failed, or EvidenceError
            end
        end
        P-->>C: Proved
    end
    opt An error or an incomplete folder
        C->>C: proof.notes, then _report(blocked), exit 1
    end
    C->>C: coverage.discover, evidence.validate
    opt Mandatory evidence is unmet
        C->>C: proof.notes, then _report(blocked), exit 1
    end
```

### Ask about each model after the verdicts

[earnest-scn-526](specs/model-proof/spec.md#scenario-a-summary-cannot-pass-for-earnests-own-words),
[earnest-scn-527](specs/model-proof/spec.md#scenario-a-model-that-the-judge-refuses-fails-only-its-own-requirement),
[earnest-scn-528](specs/model-proof/spec.md#scenario-the-judge-sees-the-model-and-never-the-code),
[earnest-scn-529](specs/model-proof/spec.md#scenario-an-unusable-answer-about-a-model-stops-nothing),
[earnest-scn-530](specs/model-proof/spec.md#scenario-only-a-changed-question-asks-about-a-model-again),
[earnest-scn-531](specs/model-proof/spec.md#scenario-a-refused-model-wins-no-second-answer),
[earnest-scn-532](specs/model-proof/spec.md#scenario-a-failed-request-ends-the-questions-about-models-and-marks) and
[earnest-scn-533](specs/model-proof/spec.md#scenario-a-confirmed-model-without-a-comparison-still-fails). The two scenarios of the
changed `judge-check` requirements that reach this path are
[earnest-scn-35](specs/judge-check/spec.md#scenario-earnest-check-reports-the-findings-of-the-lint-step-the-judge-and-the-evidence)
and [earnest-scn-370](specs/judge-check/spec.md#scenario-a-file-that-holds-no-answer-to-a-question-stops-the-check).
[earnest-scn-36](specs/judge-check/spec.md#scenario-earnest-check-without-a-model-says-what-to-set) ends in
`judge.load_model`, before any file is read.

```mermaid
sequenceDiagram
    participant C as "cli._check"
    participant J as "judge.judge"
    participant Q as "equivalent.settle_models"
    participant M as "Stub or ClaudeCode"
    participant E as "evidence"
    C->>J: judge(index, levels, model, root, record)
    J-->>C: verdicts, or JudgeError, exit 2
    C->>E: verify_inputs, verify_tools
    C->>Q: settle_models(index, accepted, model, record.judge)
    loop Each accepted model
        Q->>Q: model_text, _refusal, saved
        alt A refusal or confirmation of the same question by the same judge
            Q->>Q: reuse it
        else An earlier request failed
            Q->>Q: say that it was not asked
        else
            Q->>M: confirm
            M-->>Q: a verdict that cites the model file, or an error
        end
    end
    Q-->>C: Settled: confirmations, refusals, errors, failure
    C->>C: put the models and rejections parts into record.judge
    C->>E: gather, the mutation checks
    C->>C: _settled(failure), which hands it to settle and settle_unmutable
    C->>C: proof.notes, proof.uncompared
    C->>C: reporter.write_record, _report, exit 1
```

## Layer review

Accepted by Claude to proceed on 2026-12-25, under the owner's standing instruction of 2026-12-23 ("You shouldn't wait on
me to review. Just land MRs and we'll review."). The owner has not reviewed it.

| Path | Layer crossed | What it adds |
| --- | --- | --- |
| Folders | `_read` to `folder_findings` | The one decision which folders count, for lint and check alike, and the refusal of a link |
| Models | `_check` to `prove` | The one decision whether the check may go on, over all models of the scope |
| Models | `prove` to `_answers` and `_compare` | Two untrusted files with different rights: the model runs with the user's rights, the proof only in the sandbox |
| Models | `_answers` and `_compare` to `evidence._process` | The process boundary, the time limit and the end of all child processes |
| Question | `_check` to `settle_models` | Reuse, refusals and the failure that ends later questions |
| Question | `settle_models` to `confirm` | The boundary to the judge, and the refusal of an answer that cites nothing |

No layer only passes a call along. `confirm` on `ClaudeCode` adds no function body of its own.

## Decisions

### D1

Check every model before the check stops, so that one report names every failed one. Stopping at the first error saves
time and sends the coding agent through one failure after another.

### D2

A model that Lean cannot finish within the 900 seconds of `evidence._process` fails its requirement, because its author can
simplify it. A comparator run that reaches the limit gives no report, so it ends with exit 2. Neither is a pass. Reading a
timeout as a rejected proof lost, because a slow machine would then call a sound proof wrong.

### D3

`earnest check` refuses root before it starts Lean, also when the tests use the stand-in. An exception for tests would be a
way around the refusal in the product. The scenarios that reach Lean therefore skip as root and say so. A unit test calls the
functions behind the refusal and runs everywhere.

### D4

Accept every output that Lean gives as JSON. The limits on numbers and types belong to the answers file of the next change,
whose readers need them. Until then no model can support a pass. Refusing them now lost, because no scenario of this
change could show why.

### D5

The errors about a refused, unanswered or uncompared model do not use `evidence_message`, whose text says that the
requirement is not evidenced. Its level speaks of tests and code only and can be evidenced beside such an error.
Lowering the level lost against the [design](/openspec/changes/lean-proofs-0-design/design/architecture.md#exit-codes-levels-and-the-record).

### D6

`earnest lint` leaves out the findings about proof folders when `earnest.toml` is wrong, and stays as it is today otherwise.
`earnest check` refuses the file with exit 2, now before Lean instead of before the tests. Exit 2 from lint lost, because
the exit codes of existing projects stay.

### D7

Save a refusal with the rest of the assessment, at the end of a completed check, as for marks. Saving it at once lost for
now, though the design recommends it. It would write the assessment in a check that later fails, against
[earnest-req-37](/openspec/specs/judge-check/spec.md#requirement-claude-code-failures-leave-the-previous-assessment-intact) and the
stated limit of
[earnest-req-179](/openspec/specs/judge-check/spec.md#requirement-a-rejected-question-wins-no-second-answer). It would
change marks as well as models, so it needs a change of its own.

### D8

Keep Lean 4.19.0 for the capacity counter and add 4.37.0 beside it. Only the new CI step has 4.37.0 first on its `PATH`.
One release for both lost, because it changes the reviewed proof of the counter, which `lean-proofs-4-capacity-example`
retires anyway.

## Risks

- **The stand-in proves nothing about Lean.** It shows only how Earnest handles an answer. Its report has to copy one that the
  trial recorded, or the tests agree with an invention.
- **Skipped tests as root.** `earnest check` on this repository counts a skipped linked scenario as missing evidence. As root it
  therefore stops before the judge once this change is merged, so the check of this repository needs another user.
- **A model runs with the user's rights,** as the project's tests do. Only the proof file stays in the sandbox.
- **The judge can confirm a wrong model.** Task 4.8 tries planted ones with live requests, which a person has to start.
- **A temporary error.** Between this change and the next, a project gains by a model only the note and the judge's answer.
- **Time and size.** Two Lean runs for each model in every check, and a large download in CI. The real run measures both.
