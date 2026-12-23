# Mark equivalent mutants

## Structure

| Operation | Home | Input | Output | Reads or writes |
| --- | --- | --- | --- | --- |
| Read a mark | `specs._mark` (new) | An `**Equivalent**:` or `Equivalent:` line | `index.Mark` (new), or a near-miss | None |
| Keep both versions of a mutant | `evidence._mutants`, `jest_runner.campaign` | The campaign's copy | `evidence.Change` (new) on each `Mutant` | Reads the copy |
| Name a mutant | `evidence.Mutant.fingerprint` (new) | Path, function, line in it, both versions | 32 hex digits | None |
| Settle the marks | `judge.equivalent.settle` (new) | Index, survivors, saved answers, judge | Confirmed mutants, doubts, notes, answers | Reads the marked files |
| Take the confirmed mutants out | `evidence.settled` (new) | Evidence, settled marks | Evidence | None |
| Ask Claude Code | `ClaudeCode.equivalent` (new) | The rendered question | The raw answer | One request |
| Ask the stub | `Stub.equivalent` (new) | Requirement, fingerprint | The raw canned answer | None |
| Bind a result to its marks | `evidence.entries`, `evidence.keys` | Confirmed marks | The `equivalents` field of an evidence key | Reads the marked files |
| Keep rejections | `judge.equivalent.rejections` (new) | Index, saved answers | Rejected answers | None |
| Undo an edited assessment | `supervisor._protect_assessment` (new) | The version and bytes at launch | A stop | Restores the assessment |
| Show marks in lint | `judge.equivalent.recorded` (new) | Index, levels, record | Notes | None |

The mark, in the requirement's text above its first scenario:

```text
**Equivalent**: shop-req-1 at 3f9a1c07be4258d6019ce7a4b2f80d35, at exactly 10 both branches return 10
```

The stub's answer, beside `implemented` and `tested`:

```json
{"shop-req-1": {"equivalent": {"3f9a1c07be4258d6019ce7a4b2f80d35": {"result": "equivalent", "reasoning": "Both return 10 at 10."}}}}
```

The assessment keeps each answer in its scope under `judge.equivalents.<requirement>.<fingerprint>`: `model`,
`prompt` (a digest of the prompt and the answer's schema), `question` (a digest of the text sent and that schema), `result`, `reasoning`, `path`, `line`, `before` and
`after`. The evidence key of a result that rests on a mark gains `equivalents`, a list of `mark`, `path` and the file's
`digest`. Both are absent without marks. The record stays at version 4.

A supervised attempt keeps the text of each confirmed note in its receipt, under `check.equivalents`. A marked survivor
stays undecided there until its answer is known.

New rules: `earnest/equivalent` (note) and `earnest/equivalent-drift` (warning).

## Runtime

### Settle a mark

[earnest-scn-173](specs/judge-check/spec.md#scenario-a-confirmed-mark-stops-one-equivalent-mutant-from-counting),
[earnest-scn-174](specs/judge-check/spec.md#scenario-a-mark-that-the-judge-does-not-confirm-leaves-the-mutant-counting),
[earnest-scn-175](specs/judge-check/spec.md#scenario-an-edit-to-the-marked-function-voids-the-mark) and
[earnest-scn-176](specs/judge-check/spec.md#scenario-an-answer-serves-only-the-judge-that-gave-it-and-the-file-that-it-saw).

```mermaid
sequenceDiagram
    participant C as "cli._check"
    participant E as "evidence"
    participant Q as "equivalent.settle"
    participant J as "Stub or ClaudeCode"
    C->>E: gather
    E-->>C: mutants with both versions
    C->>E: counted(index, mutants)
    E-->>C: survivors in measured code
    C->>Q: settle(root, index, survivors, judge, saved answers)
    loop Each marked survivor
        alt A different change has its fingerprint
            Q->>Q: confirm none
        else A saved answer has the same judge and question
            Q->>Q: reuse it
        else
            Q->>J: equivalent
            J-->>Q: an answer, or an error
        end
    end
    Q-->>C: the confirmed mutants, the doubts, notes and answers
    C->>E: settled, evidence_failed, entries, keys, evidenced
    Note over C,E: a doubtful mark leaves the error, with its reason
```

### Read a mark without a judge

[earnest-scn-177](specs/judge-check/spec.md#scenario-a-line-that-marks-no-single-mutant-or-gives-no-reason-is-an-error) and
[earnest-scn-178](specs/judge-check/spec.md#scenario-lint-shows-a-confirmed-mark-and-withdraws-the-credit-with-it).

```mermaid
sequenceDiagram
    participant C as "cli._lint"
    participant S as "specs.read"
    participant E as "evidence.keys"
    participant Q as "equivalent.recorded"
    C->>S: read
    S-->>C: marks, or a near-miss (exit 1)
    C->>E: keys(recorded)
    Note over E: a row counts only with its mark, the same file and a saved answer of today's prompt and the verdicts' judge
    E-->>C: current keys
    C->>Q: recorded(index, levels, record)
    Q-->>C: a note for each mark behind an evidenced level
```

## Layer review

Approved (Claude under owner delegation, 2026-12-22)

| Layer crossed | What it adds |
| --- | --- |
| `_check` to `equivalent.settle` | The one decision whether a mark counts |
| `settle` to the judge | The process boundary, and the refusal of a wrong answer |
| `_check` to `evidence.settled` | The confirmed mutants leave the evidence, so findings, levels and entries need no second rule |

## Decisions

- **A key of its own.** An `Override:` line settles a question without the judge. This mark asks one, so the same word
  would mislead.
- **Fingerprint the mutated function, not the line number.** It covers the path, the function's name, the line inside it and
  both versions of the function. Lines added above do not void the mark, as with an override. TypeScript has no function
  extent at hand, so there the whole file counts and any edit to it voids the mark.
- **Bind the answer to the whole file.** The judge sees the file, since a helper or constant can decide the question. An
  edit elsewhere keeps the mark and asks again.
- **Keep the maintainer's reason from the judge,** as with an override. It could talk the judge into agreeing.
- **Let the mutant count when the question fails.** Other judge failures stop the check with exit 2. Here the safe result
  is known without an answer: the mutant survived. The check does not retry, and after a failed request it sends no
  further equivalence question in that run.
- **Use 32 hex digits.** A search can find two survivors that share 12, and one mark would then take out both while
  the judge sees one. A mark that different
  changes answer to confirms none of them. Survivors with the identical change share its one answer.
- **Keep a rejection without its mark.** Otherwise removing and restoring the mark would ask until the judge agrees. It
  serves the same judge and question only, and leaves with its requirement.
- **Bind lint to the question's rules.** Lint has no mutant to render the question from, so each answer also saves a digest
  of the prompt and schema. Its judge must be the one of the requirement's verdicts, and its path that of the evidence.
- **Stop when a supervised worker changes the assessment.** The input version leaves that file out, so an edited answer
  could pass as the judge's. The supervisor compares it after the worker and after output validation, also when either is
  interrupted. It puts the bytes of the launch back, since the next attempt would trust the edit. After a SIGKILL of the
  supervisor itself nothing can.
- **Count a default that only ran at import.** An earlier version left it out when mutmut saw no call of the function. A test
  can still use it: in a subprocess, through `inspect.signature` or in a coroutine that is never awaited. A person can mark
  it instead.
- **Ignore marks and overrides in HTML comments,** which a reader of the rendered spec would not see. A code span that
  shows `<!--` opens no comment.
- **Reject marks and overrides that anything else could hide.** Finding every such place takes a complete Markdown parser.
  A stricter rule for the text above the line needs none: no `<` that could open HTML outside a code span or whole comment
  on one line, and no `[` since the last blank line.
- **Show comments to the judge.** Stripping them needs a TypeScript parser too, and docstrings would remain. The prompt
  tells the judge to ignore what they claim.
- **Ask one question per request.** A batch would save requests, but one wrong answer would then void the others.
- **Still require a kill.** Evidenced needs one detected mutation. Marks alone cannot supply it.
- **Warn about an unused mark.** It is stale, or a test now kills the mutant. A silent one could seem to count.
- **Store the answers beside the verdicts,** each with its own judge and question. The prompt hash and schema of the
  existing verdicts stay as they are, so no saved verdict is lost.

## Risks

- The judge can be wrong. It can miss an input that tells the versions apart, trust a misleading comment, or misjudge
  code outside the file. The prompt asks it to search for a counterexample first and to reject when unsure or when the
  answer depends on code that it cannot see. The note keeps every accepted mark open to review.
- Earnest cannot tell who wrote a mark. A coding agent can write one, so review `**Equivalent**:` lines like any spec change.
- Another mutmut version can write a mutant differently. The mark is then stale and the mutant counts.
- A process that a supervised worker leaves behind can edit the assessment after the comparison.
- Lint trusts the assessment otherwise. Someone who can edit it can forge a whole consistent result.
- There are no open questions.
