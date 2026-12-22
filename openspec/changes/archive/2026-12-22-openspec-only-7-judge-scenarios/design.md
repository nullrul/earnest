# Judge each requirement with its scenarios

## Maps to

The [judge and command surface](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#components)
keep their [module boundaries](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/structure.md#module-boundaries).
Each verdict question covers the [whole requirement](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d7).
Keep [fingerprint overrides](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d10),
[compatible history](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d13) and
[obligation comparison](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d14).
The [check flow](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#data-flow-one-check-run) stays the same.
Change 7 adds no provider, transport or evidence stage.

## Structure

Run `earnest check` at the project root. The [exit command](proposal.md#exit-scenario) exercises that entry
point offline. `earnest lint` stays read-only. Paths below start at `packages/earnest/`.

| Operation | Home | Input | Output | Reads or writes |
| --- | --- | --- | --- | --- |
| `judged_text`, `compare`, `scenarios_removed` | `src/earnest/judge/change.py` (reuse) | Parsed items, saved entry and measured parts | Ordered text, region pairs and removal decision | Memory only |
| `question_text`, `_block` | `src/earnest/judge/__init__.py` and `src/earnest/judge/prompt.txt` (edit) | Question kind, item, measured code and linked tests | One untrusted requirement block and full or diff region blocks | Read prompt and current regions |
| `judge`, `_settle`, `observation`, `drift`, `not_satisfied` | `src/earnest/judge/__init__.py` (edit) | Plan, overrides, current fingerprints and verdicts | Effective observations, levels, findings and assessment entries | Read regions and prior text, ask the configured judge only as needed |

Keep `judge.requirements` keyed by requirement ID. Each entry holds `scope`, `scenario_ids` in order,
`text` (digest), `commit` for verified prior text, `model`, `prompt`, `schema`, `regions` and `verdicts`.
Update `PROMPT_HASH` through the changed prompt bytes. The answer schema and record version stay unchanged.

Edit `tests/features/judge_check.feature` and `tests/steps/test_judge_check.py` for the behavior and
recorded questions. Edit `tests/unit/test_judge.py` for effective verdicts and locations,
`tests/unit/test_judge_anthropic.py` for the exact rendered request through its existing mock, and
`tests/unit/test_judge_entries.py` for saved keys, diff, removal and reuse controls.

## Runtime

### Check eligibility and select questions

- [earnest-scn-22](specs/judge-check/spec.md#scenario-a-requirement-without-a-shall-statement-is-reported-and-never-judged) A requirement without a SHALL statement is reported and never judged.

```mermaid
sequenceDiagram
  participant C as cli
  participant S as specs
  participant E as evidence
  participant J as judge
  C->>C: main → _main → _check
  C->>J: load_model
  C->>E: input_version
  C->>C: _read
  C->>S: read → _requirement → _keys and _scenario
  S-->>C: Statement, shall flag, ordered steps and IDs
  C->>C: build_index, structural.traced and structural.check
  C->>E: required_cases
  C->>C: coverage.attempt_binding and coverage.discover
  C->>E: validate
  C->>C: structural.measured
  break Mandatory evidence blocked
    C->>C: reporter.sarif and reporter.summary, exit 1
  end
  C->>J: judge
  J->>S: head
  J->>J: questions
  J->>J: Select only traced items with SHALL or MUST in the statement
  Note over C,J: Keep the missing-statement error without an observation for that item
```

### Compare obligations before settling either verdict

- [earnest-scn-39](specs/judge-check/spec.md#scenario-a-reworded-requirement-keeps-its-verdict-and-a-requirement-whose-demand-changed-is-judged-again) A reworded requirement keeps its verdict, and a requirement whose demand changed is judged again.
- [earnest-scn-41](specs/judge-check/spec.md#scenario-a-requirement-whose-scenario-changed-gets-the-change-question-first) A requirement whose scenario changed gets the change question first.
- [earnest-scn-43](specs/judge-check/spec.md#scenario-a-requirement-whose-demand-changed-is-judged-against-its-new-statement-with-its-full-code-and-tests) A requirement whose demand changed is judged against its new statement with its full code and tests.

```mermaid
sequenceDiagram
  participant J as judge
  participant S as specs
  participant D as judge.change
  participant M as Model
  J->>J: _plan → _parts and compatible
  J->>D: compare → text_digest and pair
  J->>J: _old_texts
  opt Prior text or current commit verification needed
    J->>S: items_at in one batch
  end
  J->>J: overrides
  loop Each plan
    J->>J: _item_at when needed, then _in_full
    alt Incompatible entry or unverified required history
      J->>J: Require full judgement
    else Verified text edit
      J->>D: scenarios_reassigned and scenarios_removed
      alt Identities reassigned
        J->>J: Require full judgement
      else Only removals or intact reordering
        J->>J: Compare regions without a change question
      else Statement edit, step edit or addition
        J->>M: change with old and current items
        M-->>J: Yes requires full judgement, no permits region comparison
      end
    else Same text and IDs
      J->>J: Compare regions
    end
  end
```

`change_text` sends only the old and new `judged_text` blocks. Verify the prior digest and IDs at the
recorded commit before comparing. A changed demand takes precedence over any available region diff.

### Settle full, changed and unchanged inputs

- [earnest-scn-21](specs/judge-check/spec.md#scenario-the-judge-is-asked-about-the-whole-statement) The judge is asked about the whole statement.
- [earnest-scn-66](specs/judge-check/spec.md#scenario-code-that-meets-the-shall-statement-and-breaks-a-scenario-is-reported) Code that meets the SHALL statement and breaks a scenario is reported.
- [earnest-scn-42](specs/judge-check/spec.md#scenario-a-requirement-whose-code-changed-is-judged-again-from-the-diff) A requirement whose code changed is judged again from the diff.
- [earnest-scn-67](specs/judge-check/spec.md#scenario-removing-a-scenario-and-its-linked-test-changes-the-judgement-inputs) Removing a scenario and its linked test changes the judgement inputs.

```mermaid
sequenceDiagram
  participant C as cli
  participant J as judge
  participant D as judge.change
  participant M as Model
  J->>J: _settle for each verdict without a matching override
  opt Compatible obligation
    J->>J: _kept validates the saved verdict
  end
  alt Valid saved verdict and unchanged regions
    J->>J: _moved adjusts its location without a call
  else A verdict is needed
    opt Valid saved verdict and changed regions
      J->>J: _diffs for edits and removals
      J->>D: diff against saved region text
    end
    J->>M: ask with full regions or diff annotations
    opt Rendering judge
      M->>J: question_text
      J->>D: judged_text in spec order
      J->>J: _block around the requirement, then _block per region
      J-->>M: Rendered text for implemented or tested
    end
    break JudgeError
      J-->>C: _main calls _say and exits 2 without a write
    end
    M-->>J: Verdict
  end
```

The spec reader removes `Needs:` and `Override:` metadata from the statement. Show that statement and
every current scenario's steps together. Send new regions in full and removed ones as deletion diffs.
Removing only a scenario can retain either verdict. Removing a linked test changes the region pairs.
When a question needs judgement but lacks a compatible saved verdict (for example, after a previous
override), send its regions in full even if the other question can use a diff.

For the exit, `check_here` calls `cli.main` on a disposable project. A test-only responder (new) reads
the rendered requirement and measured regions. It checks both scenarios in order and compares the second
scenario's expected result with the actual return value shown in the code. On a diff it uses context and
added lines. Change only the implementation and require the implementation warning to clear. Count fresh
test runs, questions and SARIF observations separately on the unchanged repeat.

### Apply overrides and report the effective result

- [earnest-scn-8](specs/judge-check/spec.md#scenario-an-override-whose-code-has-changed-is-reported-and-both-verdicts-show) An override whose code has changed is reported, and both verdicts show.
- [earnest-scn-9](specs/judge-check/spec.md#scenario-an-override-holds-when-its-code-only-moves-within-the-file) An override holds when its code only moves within the file.

```mermaid
sequenceDiagram
  participant C as cli
  participant J as judge
  participant E as evidence
  participant R as reporter
  loop Each question in the plan
    J->>J: fingerprint of that question's regions
    alt Matching override
      J->>J: observation for the maintainer, skip _settle
    else No matching override
      J->>J: _settle → located → observation for the judge
      opt Stale override
        J->>J: drift with maintainer and judge observations
      end
      opt Negative judge verdict
        J->>J: not_satisfied at cited region or requirement heading
      end
    end
    J->>J: Count only the effective observation toward the level
  end
  J->>J: _commit and _saved for the current entry
  J-->>C: Judgement with current regions and saved judge verdicts
  C->>E: verify_inputs, gather, evidence_failed, entries and merged
  C->>E: keys and evidenced
  C->>E: verify_inputs
  C->>R: write_record, sarif and summary
```

A negative judge verdict leaves the requirement traced. The drift warning stays at the override line
with both observations. The separate negative warning identifies the cited evidence and reason.

## Layer review

Approved (Astra under owner delegation, 2026-12-21)

| Runtime path | Layers and their work |
| --- | --- |
| Eligibility | Command orders reads and measurement. Reader separates statement metadata from steps. Structural checks locate errors. Evidence blocks ineligible runs. Judge selects traced statements. |
| Comparison | Judge checks compatibility and chooses full judgement or region comparison. Spec reader verifies prior text availability. The model decides whether an edit changes the demand. |
| Settlement | Judge selects reuse or renders full and changed regions. The model boundary supplies verdicts. The offline responder exercises the same rendered input. |
| Overrides and reporting | Judge resolves fingerprints, warnings and levels. Evidence checks mutations and credit. Command orders input checks. Reporter persists the assessment and emits SARIF. |

All four paths reuse existing layers. No forwarding layer is needed.

## Decisions

- Share `judged_text` with the comparison and digest. A separate formatter could omit a scenario or reorder its steps.
- Keep one requirement block per verdict. Per-scenario calls would repeat the same code and tests.
- Use the judge's current answer after drift. Counting both observations would let a stale override grant credit.

## Risks

- The old statement-only prompt causes a full cache miss on the next eligible check. Verify that a subsequent
  unchanged run remeasures tests and asks zero questions.
- A canned negative could hide an omitted scenario. Require the offline responder to reject missing steps and
  distinguish the original code from the correction without changing its answers by run number.
- Warnings alone can leave the CLI exit at zero. Assert findings, observation authors and levels independently.
