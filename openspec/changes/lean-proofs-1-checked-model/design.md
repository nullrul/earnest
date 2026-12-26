# Check a model and its proof

## Maps to

Components of the [architecture](/openspec/changes/lean-proofs-0-design/design/architecture.md#components): command
surface, spec reader, proof gate (new), judge and reporter. Modules and their budget are in the design's
[structure](/openspec/changes/lean-proofs-0-design/design/structure.md#line-budget). The answer check, the answers file and
the evidence key belong to the next change.

The code on main was compared with the design on 2026-12-25, at commit `c57ef5b`. Every helper that the design names still
exists. These points are new or differ from it:

- The design passes a failed request on to `settle`. That function takes no failure today, only `settle_unmutable` does.
  `settle` and `cli._settled` gain one, with an empty default, because `scripts/guard.py` calls `cli._settled` too.
- The spec tokens that `specs.read` collects for the next free ID include the archive. The known requirement IDs leave it out.
- A finding of `evidence._failed` starts with "is not evidenced". A requirement whose model is refused or not yet compared can
  be evidenced, so these errors [use their own words](#d5).
- A wrong `earnest.toml` stops `earnest check`, and lint goes on. This [stays so](#d6).
- The design recommends saving a refusal at once. This change [does not](#d7).
- A supervised attempt in which only the model is refused ends Incomplete, not Failed, because the supervisor reads the exit
  code and no fact about models. It never ends Complete.
- `proof.py` also takes `escaped` from the judge and `test_folder` from evidence, which the design's
  [layers](/openspec/changes/lean-proofs-0-design/design/architecture.md#layers) do not name for the proof gate.

### Results of the trial

The real Lean 4.37.0 ran in CI on 2026-12-25. The design [lists the
runs](/openspec/changes/lean-proofs-0-design/design/architecture.md#facts-and-their-sources), and the files are in the
history at commit `0067c34`, below `trial/lean/`.

| Question | Result | Run |
| --- | --- | --- |
| Does the kernel give the answers for each permitted type? | Yes, for every type. Some library functions [get stuck](/openspec/changes/lean-proofs-0-design/design/architecture.md#d7), and such a model is refused | [51816623935](https://github.com/nullrul/earnest/actions/runs/51816623935) |
| Can a hostile model file bend the rule? | It bends generated text, in six of the files tried. It does not bend the [exported term](/openspec/changes/lean-proofs-0-design/design/architecture.md#d4) | [51816210382](https://github.com/nullrul/earnest/actions/runs/51816210382) |
| What does the report say, and with which exit code? | As the design expected. [`skipped`](/openspec/changes/lean-proofs-0-design/design/architecture.md#d6) is right for the two challenge steps. A build that never ends gives no report | [51814829555](https://github.com/nullrul/earnest/actions/runs/51814829555), [51816210382](https://github.com/nullrul/earnest/actions/runs/51816210382) |
| Which manifest and configuration does the comparator accept? | A hand-written manifest of version 1.1.0, in `trial/lean/project/` | [51814829555](https://github.com/nullrul/earnest/actions/runs/51814829555) |
| What does the sandbox need? | Nothing on `ubuntu-latest`, today 26.04. On Ubuntu 24.04 `bubblewrap` and [a profile](#d10) | [51814829555](https://github.com/nullrul/earnest/actions/runs/51814829555), [51815423715](https://github.com/nullrul/earnest/actions/runs/51815423715) |
| What can a proof file read or send? | Every file outside some fixed folders, and a Unix socket there. No network. Earnest [covers more](#d9) | [51815812968](https://github.com/nullrul/earnest/actions/runs/51815812968), [51816623935](https://github.com/nullrul/earnest/actions/runs/51816623935) |
| Can Earnest as root start the comparator as another user? | Yes, with `setpriv` or `runuser`. Root stays [refused](#d3) for now | [51815423715](https://github.com/nullrul/earnest/actions/runs/51815423715) |
| Which release file? | The one in [the CI download](#d8), with its sha256 | [51814463428](https://github.com/nullrul/earnest/actions/runs/51814463428) |
| How long does it take? | 5 to 7 seconds for each tiny model on four cores, with a peak of 2.4 GB of memory | [51815423715](https://github.com/nullrul/earnest/actions/runs/51815423715) |

The condition for stopping, a kernel that cannot confirm the answers of ordinary models, was judged not met by Claude. The
[design](/openspec/changes/lean-proofs-0-design/design/architecture.md#open-questions) gives the reason. Not tried: `elan`,
and the sandbox in a container.

### Times of the built commands

The commands that `earnest check` starts for one tiny model took these times in
[CI run 51823637359](https://github.com/nullrul/earnest/actions/runs/51823637359), with a user without administrator
rights. That run belongs to a temporary commit that left out the wrapper on purpose, so it failed, and only its timings are
used. The three commands that read the model ran without [their sandbox](#d11) then, and the trial run of Lean in it did not
exist. The first two run once in each check, the others once for each model, which makes 5.2 seconds for a model.

| Command | Seconds |
| --- | --- |
| `lean --version` | 0.04 |
| `lean --print-prefix` | 0.04 |
| `lean -o Model.olean` | 0.15 |
| `lean --run rule.lean` | 1.22 |
| `leanexport` | 0.43 |
| `lake comparator` | 3.42 |

## Structure

Paths start at `packages/earnest/`, unless they name a file at the root.

| File | Change | Lines, at most |
| --- | --- | --- |
| `src/earnest/rule.lean` (new) | The Lean program: the rule as a term, the kernel's answers, the compiled statement | 190 |
| `src/earnest/proof.py` (new) | Proof folders, the Lean runs, the sandbox's wrapper, the report, the note and the error of a missing comparison | 170 |
| `src/earnest/judge/equivalent.py` | The question about a model, its saved answers and refusals | 50 |
| `src/earnest/judge/claude_code.py`, `src/earnest/judge/__init__.py` | The request, the stub's answer under the key `model` | 25 |
| `src/earnest/judge/model.txt` (new) | The prompt | about 25 lines of text |
| `src/earnest/specs.py` | The IDs of all requirements in main and the open changes | 10 |
| `src/earnest/cli.py`, `src/earnest/reporter.py` | The order of the steps, `earnest/proof` and `earnest/unproved` | 25 |
| `tests/features/model_proof.feature`, `tests/steps/test_model_proof.py`, `tests/unit/test_proof.py`, `tests/proof_support.py` (all new) | Behaviour and unit tests, and what both share | 350 with the fixtures |
| `tests/fixtures/proved-counter/`, `tests/fixtures/lean-stand-in/` (both new) | One Python project with a model, and programs that answer like `lean`, `lake` and `bwrap` | in the 350 |
| `tests/unit/test_judge_answers.py`, `tests/unit/test_reporter.py` | The stub's key `model` and the two rules | in the 350 |
| `/.github/workflows/ci.yml` | Lean 4.37.0 and one more test step in `test-real-tools` | none |
| `/README.md`, `/CLAUDE.md` | What a model gives today, its limits, and the rules for builders | none |

That is 470 lines of production code, 190 of them Lean, which is the design's [revised
budget](/openspec/changes/lean-proofs-0-design/design/structure.md#line-budget). A build that needs more stops and says why.

### Lines as built

The build has 659 new or changed production lines, 189 more than the budget, without the 24 lines of `model.txt`. The tests
have 2,470 with the fixtures, where the budget says 350.

| File | Lines | Budget |
| --- | --- | --- |
| `rule.lean` | 185 | 190 |
| `proof.py` | 345 | 170 |
| `judge/equivalent.py` | 80 | 50 |
| `judge/claude_code.py` and `judge/__init__.py` | 11 | 25 |
| `specs.py` | 10 | 10 |
| `cli.py` and `reporter.py` | 28 | 25 |
| Tests with the fixtures | 2,470 | 350 |

The excess is kept for these reasons:

- `proof.py`: the estimate of 170 left too little room for what the operations need. About 30 lines are the exact names,
  files and steps that Lean 4.37.0 takes. About 30 read the comparator's report, which counts only as a whole, so that no
  other answer passes for a rejection or a pass. The rest is one function for each operation of the table below, the
  two covers, the closed environment of each process and a message for each failure that says what to change. Its
  comments and docstrings were cut to those that the code cannot show. Cutting further would drop a check or pack lines.
  The reviews then added 83 lines: the [sandbox of the model](#d11) with its trial run, the refusals of a cover over the
  system or inside the folder of Lean, the size limit with its own message, and the marks on Lean's quoted output.
- The tests: 34 scenarios with their steps need about 1,200 lines, and the unit tests about 790, because each kind of bad
  report, tool, folder and answer is one case. About 190 are the stand-in for Lean and `bwrap`. The estimate counted none of
  these one by one.
- `judge/equivalent.py`: it also renders the question and words each way in which a model stays unconfirmed, which the
  report has to tell apart.

| Operation | Home | Input | Output | Reads or writes |
| --- | --- | --- | --- | --- |
| Give the known requirement IDs | `specs.read` | Spec tokens of main and the open changes | `Specs.declared` (new) | Reads specs, as today |
| Check the proof folders | `proof.folder_findings` (new) | Root, specs, index | `gap` and `orphaned` findings, or `OSError` for a link | Reads `proofs/` |
| Check every model in scope | `proof.prove` (new) | Root, index | `proof.Proved` (new): accepted models with their outputs, errors and warnings | Runs the steps below |
| Find and pin Lean | `proof._lean` (new) | `PATH`, user ID, project root, `HOME` | Absolute paths and the covers, or `EvidenceError` | Starts `lean` in an empty private folder, and once with `_boxed` |
| Run a program that reads the model | `proof._boxed` (new) | Command, its input file | Its result, and one regular file for the library | Starts `bwrap` with a throwaway folder |
| Compute the answers | `proof._answers` (new) | Bytes of the model file | Outputs and the exported rule, or a reason | Runs `lean` twice and `leanexport`, each in `_boxed` |
| Build the rule | `main` in `rule.lean` (new) | Compiled model | One JSON object with the outputs or a reason, and the module `Challenge.olean` | Started by `proof._answers` |
| Cover the project | `proof._wrapper` (new) | The covers, path of `bwrap` | The text of a `bwrap` for `COMPARATOR_BWRAP` | None: `_compare` writes it, executable, into the second private folder |
| Judge the proof | `proof._compare` (new) | Bytes of both files, the exported rule | Accepted, a reason, or `EvidenceError` | Runs `lake comparator` in a second private folder |
| Render the question | `equivalent.model_text` (new) | An accepted model: item, file, outputs | Text for the judge | None |
| Settle the models | `equivalent.settle_models` (new) | Accepted models, judge, saved answers | `equivalent.Settled` | At most one request for each model |
| Ask the judge | `confirm` (new) on `judge.Model`, `judge.Stub` and `claude_code.ClaudeCode` | Requirement, text, a `Region` over the model file | A verdict that cites a line of it | One request |
| Say what was proved | `proof.notes` (new) | Accepted models, what the judge said of each | `earnest/proof` notes | None |
| Say what is missing | `proof.uncompared` (new) | Accepted models | One error for each | None |
| Put the models into the check | `cli._ask_models` (new) | Accepted models, judge, record | Notes and errors, and the failed request | Changes the scope's `judge` slot in memory |

`ClaudeCode.confirm` is the request of `ClaudeCode.unmutable` under a second name, since that already validates a verdict
against any regions. `settle_models` reuses `_answer`, `saved`, `_refuse`, `_refusal` and `rejections`. `prove` reuses
`_process`, `PrivateFolder`, `_failed` and `test_folder` of `evidence.py`.

The command lines of one model, each started through `evidence._process` with only `PATH`, `HOME`, the locale and the
variables shown. `$L` is the folder of the installed Lean, `$A` the library that Earnest alone writes and `$B` the private
Lean project. Each `$box` stands for `bwrap` with [these arguments](#d11) and a throwaway folder of its own, `$T`:

```bash
# each in $T, with PATH=$L/bin and LEAN_PATH=$A
$box $L/bin/lean -o Model.olean Model.lean     # then Earnest copies Model.olean to $A
$box $L/bin/lean --run rule.lean               # then Earnest copies Challenge.olean to $A
$box $L/bin/leanexport Challenge -- <the fixed list of names>   # stdout goes to $A/challenge.ndjson
# in $B, with the model file, the proof file, lakefile.toml, lake-manifest.json and comparator.json
COMPARATOR_BWRAP=$B/bwrap $L/bin/lake comparator --paranoid --json --challenge-from-export=$A/challenge.ndjson
```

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

A refusal has the shape of a refused `**Unmutable**` mark and goes into the existing `rejections` part, which only grows. Its
`question` is a digest without the outputs. A model file can compute other outputs in each run, for example from the clock,
and would otherwise be a new question each time. A confirmation keeps the outputs in its digest, because the judge saw them. The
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
[earnest-scn-516](specs/model-proof/spec.md#scenario-a-compiled-replacement-changes-no-answer-of-the-model),
[earnest-scn-536](specs/model-proof/spec.md#scenario-a-model-that-leans-kernel-cannot-evaluate-is-refused),
[earnest-scn-542](specs/model-proof/spec.md#scenario-a-model-of-a-wrong-shape-is-refused),
[earnest-scn-543](specs/model-proof/spec.md#scenario-a-wrong-element-in-a-list-of-the-model-is-refused),
[earnest-scn-517](specs/model-proof/spec.md#scenario-a-scenario-that-no-example-names-is-listed),
[earnest-scn-518](specs/model-proof/spec.md#scenario-a-sound-proof-is-accepted-and-a-skipped-one-is-rejected),
[earnest-scn-519](specs/model-proof/spec.md#scenario-a-proof-that-adds-an-assumption-or-proves-another-rule-is-rejected),
[earnest-scn-535](specs/model-proof/spec.md#scenario-a-model-file-cannot-bend-the-rule-that-is-proved),
[earnest-scn-520](specs/model-proof/spec.md#scenario-one-report-names-every-failed-model),
[earnest-scn-521](specs/model-proof/spec.md#scenario-a-missing-tool-or-another-lean-version-stops-the-check),
[earnest-scn-522](specs/model-proof/spec.md#scenario-a-sandbox-that-does-not-start-is-no-verdict-on-the-proof),
[earnest-scn-523](specs/model-proof/spec.md#scenario-root-cannot-check-a-proof),
[earnest-scn-534](specs/model-proof/spec.md#scenario-a-proof-file-cannot-read-the-project-or-the-home-folder),
[earnest-scn-537](specs/model-proof/spec.md#scenario-a-model-file-that-rewrites-itself-changes-nothing-that-is-shown),
[earnest-scn-538](specs/model-proof/spec.md#scenario-a-model-file-leaves-no-library-and-no-process-behind),
[earnest-scn-539](specs/model-proof/spec.md#scenario-a-model-file-cannot-read-the-project-or-the-home-folder),
[earnest-scn-540](specs/model-proof/spec.md#scenario-a-model-that-no-sandbox-can-hold-is-not-compiled),
[earnest-scn-541](specs/model-proof/spec.md#scenario-leans-output-cannot-pass-for-earnests-own-words),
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
    alt No complete proof folder in scope
        P-->>C: no models, without a look at Lean, stopped for an incomplete folder
    else
        P->>P: read both files of each complete folder
        P->>P: _lean refuses root, and a cover over the system
        P->>E: _process: lean version and location
        E->>L: in an empty private folder
        P->>P: _lean refuses a cover inside the folder of Lean
        P->>E: _boxed, _process: lean version once in the sandbox
        E->>L: bwrap, lean --version
        Note over P: a missing tool, another version or no Lean in the sandbox is EvidenceError, exit 2
        loop Each complete folder in scope
            P->>P: _answers, _boxed for each command
            P->>E: PrivateFolder, _process
            E->>L: bwrap, lean -o Model.olean
            E->>L: bwrap, lean --run rule.lean, whose kernel computes each output
            Note over P: a sandbox that does not start is EvidenceError, exit 2
            alt No compiled model, a stuck output, or an example or reject that does not hold
                P->>E: _failed
            else
                P->>E: _process
                E->>L: bwrap, leanexport of the rule
                Note over P: a rule that is not exported is EvidenceError, exit 2
                P->>P: _compare, _wrapper
                P->>E: PrivateFolder, _process
                E->>L: lake comparator with the exported rule and the wrapper
                alt Every step succeeded, two are skipped
                    Note over P: accepted, and its build output is dropped
                else First failed step is build_solution or later
                    P->>E: _failed with the comparator's reason
                else The sandbox did not start, no report, or the time limit
                    P-->>C: EvidenceError, exit 2
                end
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
[earnest-scn-533](specs/model-proof/spec.md#scenario-a-confirmed-model-without-a-comparison-still-fails). The two scenarios
of the changed `judge-check` requirements that reach this path are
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
    C->>C: _ask_models(accepted, model, record)
    C->>Q: settle_models(accepted, model, record.judge)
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
    C->>C: _ask_models puts the models and rejections parts into record.judge
    C->>C: _ask_models adds proof.notes and proof.uncompared
    C->>E: gather, the mutation checks
    C->>C: _settled(failure), which hands it to settle and settle_unmutable
    C->>C: reporter.write_record, _report, exit 1
```

## Layer review

Accepted by Claude to proceed on 2026-12-25, under the owner's standing instruction of 2026-12-23 ("You shouldn't wait on
me to review. Just land MRs and we'll review."). The owner has not reviewed it. The rows about `rule.lean` and
the wrapper were added after the trial on the same day.

| Path | Layer crossed | What it adds |
| --- | --- | --- |
| Folders | `_read` to `folder_findings` | The one decision which folders count, for lint and check alike, and the refusal of a link |
| Models | `_check` to `prove` | The one decision whether the check may go on, over all models of the scope |
| Models | `prove` to `_answers` and `_compare` | Two untrusted files with different sandboxes: Earnest's own for the model file, the comparator's for the proof file |
| Models | `_answers` to `_boxed` | The sandbox of each program that reads the model, and the one file that may leave it |
| Models | `_answers` to `rule.lean` | The rule and the answers come from Lean's own terms and kernel, which Python cannot reach |
| Models | `_compare` to the wrapper | The two covers that the comparator has no option for |
| Models | `_answers` and `_compare` to `evidence._process` | The process boundary, the time limit and the end of all child processes |
| Question | `_check` to `_ask_models` | The answers go into the record, and the notes, errors and missing comparisons into the findings |
| Question | `_ask_models` to `settle_models` | Reuse, refusals and the failure that ends later questions |
| Question | `settle_models` to `confirm` | The boundary to the judge, and the refusal of an answer that cites nothing |

No layer only passes a call along. `confirm` on `ClaudeCode` adds no function body of its own.

## Decisions

### D1

Check every model before the check stops, so that one report names every failed one. Stopping at the first error saves
time and sends the coding agent through one failure after another.

### D2

A model that Lean cannot finish within the 900 seconds of `evidence._process` fails its requirement, because its author can
simplify it. A comparator run that reaches the limit gives no report, so it ends with exit 2. Neither is a pass. Reading a
timeout as a rejected proof lost, because a slow machine would then call a sound proof wrong. A Lean process that runs out of
memory while it computes the answers fails the requirement too. The error says that Lean gave no answer, not that the answer
is wrong.

### D3

`earnest check` refuses root before it starts Lean, also when the tests use the stand-in. An exception for tests would be a
way around the refusal in the product. The scenarios that reach Lean therefore skip as root and say so. A unit test calls the
functions behind the refusal and runs everywhere. The trial showed that root can start the comparator as an unprivileged
user. That stays a [future direction](/openspec/changes/lean-proofs-0-design/proposal.md#future-directions), because the
private folder and the Lean installation must then belong to or be open to that user.

### D4

`rule.lean` refuses a type outside the [permitted
ones](/openspec/changes/lean-proofs-0-design/design/architecture.md#answers-file), such as `Float`, because it reads each
value out of the kernel's term. The limits on large whole numbers and on nested optional values belong to the answers file of
the next change, whose readers need them. Until then no model can support a pass. Refusing those now lost, because no
scenario of this change could show why.

### D5

The errors about a refused, unanswered or uncompared model do not use `evidence_message`, whose text says that the
requirement is not evidenced. Its level speaks of tests and code only and can be evidenced beside such an error. Lowering the
level lost against the
[design](/openspec/changes/lean-proofs-0-design/design/architecture.md#exit-codes-levels-and-the-record).

### D6

`earnest lint` leaves out the findings about proof folders when `earnest.toml` is wrong, and stays as it is today otherwise.
`earnest check` refuses the file with exit 2, now before Lean instead of before the tests. Exit 2 from lint lost, because
the exit codes of existing projects stay.

### D7

Save a refusal with the rest of the assessment, at the end of a completed check, as for marks. Saving it at once lost for
now, though the design recommends it. It would write the assessment in a check that later fails, against
[earnest-req-37](/openspec/specs/judge-check/spec.md#requirement-claude-code-failures-leave-the-previous-assessment-intact)
and the stated limit of
[earnest-req-179](/openspec/specs/judge-check/spec.md#requirement-a-rejected-question-wins-no-second-answer). It would change
marks as well as models, so it needs a change of its own.

### D8

Keep Lean 4.19.0 for the capacity counter and add 4.37.0 beside it. Only the new CI step has 4.37.0 first on its `PATH`.
One release for both lost, because it changes the reviewed proof of the counter, which `lean-proofs-4-capacity-example`
retires anyway.

The job `test-real-tools` downloads this file, and `sha256sum --check` passes before it is unpacked:

| Property | Value |
| --- | --- |
| URL | `https://github.com/leanprover/lean4/releases/download/v4.37.0/lean-4.37.0-linux.tar.zst` |
| sha256 | `7b808df6098591a7f3ce1d473e7a6d55043683fc9fb35242db744ce871f25a43` |
| Size | 661,249,391 bytes, 3.3 GB unpacked |

The digest was computed from what GitHub served and matched in every later run. It was not compared with a value that the
Lean project publishes. The runner needs no sandbox step: `ubuntu-latest` brings `bwrap` and its profile.

### D9

Cover the project root and `HOME` with a wrapper around `bwrap`, as the
[design](/openspec/changes/lean-proofs-0-design/design/architecture.md#d12) decides. The comparator starts it in place of
`bwrap`, so the sandbox starts with this command line:

```text
<path of bwrap> --ro-bind / / --tmpfs <project root> --tmpfs <HOME> <the comparator's other arguments>
```

- The comparator's arguments always start with `--ro-bind / /`. The covers go right behind these three. Put before them, the
  whole system would be mounted over the covers. Put last, they would hide a toolchain below `HOME`. The wrapper ends with an
  error if the first three arguments differ.
- The later arguments of the comparator bind the private Lean project and the folder of the Lean installation back, by their
  full paths.
- Both folders are given with links resolved and quoted for the shell. A `HOME` that does not exist gets no cover, because
  `bwrap` cannot make a folder on the read-only system.
- The comparator starts the wrapper with an empty environment. It therefore names `/bin/sh` and the full path of `bwrap`.
- A project root or `HOME` that holds `/usr`, such as `HOME=/`, is refused with exit 2 and its own message before Lean
  starts, because its cover would hide the system.

An accepted proof leaves only its judgement: `_compare` drops all output of its report. A setting for further folders lost,
because evidence rules have no settings.

### D10

On Ubuntu 24.04 the sandbox needs `bubblewrap` and this AppArmor profile in `/etc/apparmor.d/bwrap`, loaded once by root with
`apparmor_parser -r /etc/apparmor.d/bwrap`. The trial ran with exactly this text:

```text
abi <abi/4.0>,
include <tunables/global>
profile bwrap /usr/bin/bwrap flags=(unconfined) {
  userns,
}
```

The README holds the profile. When `resolve_dependencies` fails, the exit-2 message repeats the text of `bwrap`, says that
Ubuntu 24.04 needs the profile and points to the README. Asking for `kernel.apparmor_restrict_unprivileged_userns=0` lost,
because it lifts the restriction for every program on the machine.

### D11

Compile the model file in a sandbox, and run `rule.lean` and `leanexport` in one each. A model file runs commands while it
compiles. In a folder that later steps use it could replace the text that the judge is shown, put its own `Lean.olean`
before Lean's, or leave a process that rewrites later results. `bwrap` is needed for the proof anyway. Its arguments, in
this order, which matters as in [D9](#d9):

```text
--unshare-all --die-with-parent --new-session
--ro-bind / / --dev /dev --proc /proc
--tmpfs </home, /root, /run, /tmp and /var, where they exist> --tmpfs <project root> --tmpfs <HOME>
--ro-bind <Lean installation> <same> --ro-bind <library> <same> --bind <throwaway folder> <same> --chdir <throwaway folder>
```

- Earnest takes the bytes of both files of each complete proof folder before any Lean process. The compile, the judge, the
  note and the comparator all get these bytes.
- The five system folders are the ones that the comparator hides. `/run` and `/tmp` hold sockets, such as that of the user's
  session, through which a program could start another one outside.
- Only `Model.olean`, and later `Challenge.olean`, is copied from the throwaway folder to the library, and only if it is a
  regular file of at most 256 MiB and no link. Anything else in its place counts as missing. The library is read-only inside each sandbox.
- `Model.olean` stays untrusted, because the model file can write any bytes into it, and Lean maps such a file into memory
  without checking it. So `rule.lean` and `leanexport` get the same sandbox. It costs one more start of `bwrap` each and no
  code, since all three share `_boxed`. The comparator still compiles the model file itself and refuses
  a rule about another `model` or `holds`. It does not refuse another `rule`: see the [risks](#risks).
- `PATH` names only the folder of the installed Lean, because `rule.lean` may ask `lean` for its location, and the `lean` of
  `elan` lies below the covered `HOME`. `ELAN_HOME` reaches only the first two calls, which find that installation.
- Before any model, `lean --version` runs once in the sandbox. If it fails or says something else, no model can be judged,
  and the check ends with exit 2 and the advice of [D10](#d10). So does a message of `bwrap` itself on stderr beside a
  failed exit, or a signal that ends `bwrap`, in a later step. A model file can print the same words and so stop its own
  check, which is no pass.
- The folder of the installed Lean is shown on top of the covers, here and by the comparator. A project root or `HOME` inside
  it would be shown too, such as a project in `/usr/src` with Lean in `/usr`, so that is refused with exit 2.
- A model file with Lean's `module` header compiles to more than one file. The others are not copied. This was not tried.

Compiling in a fresh folder without a sandbox lost, because a process that stays behind can still find the next folder.

## Risks

- **The stand-in proves nothing about Lean.** It shows only how Earnest handles an answer. Its report has to copy one that
  the trial recorded, or the tests agree with an invention. It also never runs `rule.lean`. Each refusal of this file that a
  model file can reach has a scenario with the real Lean, [a wrong
  shape](specs/model-proof/spec.md#scenario-a-model-of-a-wrong-shape-is-refused) and [a wrong list
  element](specs/model-proof/spec.md#scenario-a-wrong-element-in-a-list-of-the-model-is-refused) among them. Four of its
  `throw` and `panic!` lines have none, because no model file can reach them: a value of another type in `quote`, `examples`
  with no triples, `rejects` with no pairs and a name that is no list. `valOf` always returns the shape that it is asked for.
- **Some refusals of `rule.lean` advise badly.** A model that declares `earnest.check`, the name under which Earnest has the
  kernel accept each answer, is told to work on `s.toList`. A list that holds something else is told only the type at which
  Lean got stuck, not which list. Neither passes a model.
- **Skipped tests as root.** `earnest check` on this repository counts a skipped linked scenario as missing evidence. As root it
  therefore stops before the judge once this change is merged, so the check of this repository needs another user.
- **Both files can still read much.** Their sandboxes hide the project and `HOME`, and leave [other
  files](/openspec/changes/lean-proofs-0-design/design/architecture.md#d12) readable, such as below `/etc`, `/opt`, `/srv` and
  `/mnt`. An accepted model can put what it read while it compiled into its outputs. These go to the live judge, whose answer
  the assessment saves. If the judge refuses the model, the `earnest/evidence-failed` error also prints the judge's reasoning,
  so that reasoning is in the SARIF report and a CI log.
- **A crafted `Model.olean` could take over `rule.lean`.** Lean does not check the file that it maps. A model that ran its own
  code there could export another `rule`, invent answers or drop an example. The comparator would then accept a proof of that
  other rule, as long as `model` and `holds` match. No such exploit is known. The sandbox limits what the code reaches, and
  not what it reports.
- **A rejected model or proof can print what it read.** Its error quotes the compiler's output, also in a CI log.
- **A private folder on a disk that forbids programs.** The wrapper cannot start there, and the check ends with exit 2.
- **The judge can confirm a wrong model.** Task 4.8 tries planted ones with live requests, which a person has to start.
- **A temporary error.** Between this change and the next, a project gains by a model only the note and the judge's answer.
- **Time and size.** Four Lean commands for each model in every check, 5 to 7 seconds for a tiny one, and a [large
  download](#d8) in CI.
