# Report coverage gaps and losses

## Maps to

The [coverage module](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/structure.md#l5) takes on the comparison that
[the measured-lines decision](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d17) plans, and the
[layers](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#layers) stay as they are. This plan settles two
points there: the levels of the three findings, and a baseline kept per requirement, not per scenario. The
[architecture](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#findings-of-the-lint-step) states both.

## Structure

Production paths start at `packages/earnest/src/earnest/`.

| Operation | Home | Input and decision | Output and effect |
| --- | --- | --- | --- |
| `survey` (new) | `jest_source.cjs` | Production files of the request. Transform each unloaded one, never run it | Executable lines, load state, mixed lines or a reason per file |
| `main` | `jest_bridge.cjs` | Original run only, after Jest ends and the hit inventory is taken | Adds `sources` (new) to the result |
| `run`, `_Reader` | `jest_runner.py` | Check `sources` against the requested files and their line counts | `Result.sources` (new) |
| `_python_sources` (new) | `coverage.py` | pytest's file report, and coverage.py's public `analysis2` for files outside it | The same record for each Python file |
| `discover` | `coverage.py` | Both runners' files. A TypeScript file is unmeasured when Jest does not apply | `Measurement.sources` (new) |
| `gaps` (new) | `coverage.py` | Sources and the hits of every case | Uncovered lines and unmeasured files |
| `compare` (new) | `coverage.py` | Gaps, the main record and whether the check is blocked | Findings and the comparison state |
| `keep_unjudged` (new) | `coverage.py` | Main record after judgement | Regions of measured requirements without a verdict |
| `_check` | `cli.py` | Read the main record, and report on blocked and completed checks alike | Findings in the report |
| `RULES`, `Run`, `sarif`, `summary` | `reporter.py` | Three rules and the comparison state | SARIF and summary, no record change |

Tests, all under `packages/earnest/tests/`: `features/coverage_gaps.feature`, `steps/test_coverage_gaps.py`,
`unit/test_coverage_gaps.py`, `integration/test_coverage_gaps.py` and `coverage_gaps_support.py` (all new). Edit `features/evidence_check.feature`,
the scripted Node runtime and existing tests whose exact finding lists gain a note.

### Data

| Record | Fields |
| --- | --- |
| Source, in `Measurement.sources` by path | `lines`: executable lines. `ran`: those that ran on load, or that a case ran on a continuation line. `mixed`: those that also hold a declaration. `reason`: why the file is unmeasured, else empty |
| Bridge `sources`, by path | `loaded` (the lines that ran on load, or null without a load), `lines` (also those that a load did not reach) and `mixed`, or `error` |
| `earnest/uncovered` (new, note) | First line of a region. The message gives its last line, and the reason if its comparison is unavailable |
| `earnest/newly-uncovered` (new, warning) | The same, with the requirements whose saved code held it |
| `earnest/unmeasured` (new, note) | Line 1 of the file, with the reason |
| `coverageComparison` (new) in the SARIF run properties | `status`: `available`, `partial` or `unavailable`, and `reasons`. Present when there is an uncovered region, or a saved file without a measurement now |
| `judge.requirements` entry in main | A measured requirement that the check left unjudged keeps `regions` and empty `verdicts`, so the baseline is whole. It answers no question |

The subject of each finding is the file's path. A region is a run of uncovered executable lines with no covered
executable line between them and one comparison result. The summary gains a line when the status is not `available`.

## Runtime

### Report gaps and compare them

[earnest-scn-6](specs/evidence-check/spec.md#scenario-against-the-stub-model-the-evidence-check-reports-a-surviving-mutant-in-code-its-tagged-test-executes),
[earnest-scn-44](specs/evidence-check/spec.md#scenario-the-code-that-a-requirements-tests-run-is-judged-and-broken),
[earnest-scn-144](specs/evidence-check/spec.md#scenario-uncovered-code-in-both-languages-is-reported-at-its-file-and-line),
[earnest-scn-145](specs/evidence-check/spec.md#scenario-a-file-that-no-test-loads-is-reported-without-running-it),
[earnest-scn-146](specs/evidence-check/spec.md#scenario-a-missing-measurement-is-not-reported-as-zero-coverage),
[earnest-scn-147](specs/evidence-check/spec.md#scenario-removing-a-scenario-exposes-only-the-lines-that-lost-their-final-test),
[earnest-scn-148](specs/evidence-check/spec.md#scenario-a-removed-jest-scenario-exposes-its-original-typescript-line),
[earnest-scn-149](specs/evidence-check/spec.md#scenario-a-loss-follows-moved-code-and-stays-unknown-for-edited-code),
[earnest-scn-150](specs/evidence-check/spec.md#scenario-gaps-are-reported-when-no-comparison-is-possible),
[earnest-scn-151](specs/evidence-check/spec.md#scenario-a-loss-stays-new-until-the-main-specs-are-assessed-without-the-scenario).

```mermaid
sequenceDiagram
    participant C as cli
    participant M as coverage
    participant P as pytest_runner
    participant J as jest_runner
    participant B as Node bridge
    participant E as evidence
    participant R as reporter
    C->>R: read_record for the scope, and for main
    C->>M: discover
    opt Python files
        M->>P: run
        M->>M: _python_sources
    end
    opt Jest applies
        M->>J: run
        J->>B: execute, then survey unloaded files
        B-->>J: cases, inventory and sources
    end
    M-->>C: Measurement with hits and sources
    C->>E: validate
    C->>M: gaps, then compare with the main record
    M-->>C: findings and comparison state
    alt Mandatory evidence is unmet
        C->>R: sarif and summary, comparison unavailable, exit 1
    else Evidence passes
        C->>C: judge, mutate and write_record as before
        C->>R: sarif and summary with the same gaps
    end
```

### Keep the other mutation scenarios

[earnest-scn-45](specs/evidence-check/spec.md#scenario-an-inconclusive-mutation-run-cannot-establish-test-detection),
[earnest-scn-48](specs/evidence-check/spec.md#scenario-one-requirement-cannot-borrow-another-tests-mutation-detection),
[earnest-scn-97](specs/evidence-check/spec.md#scenario-a-linked-bdd-case-detects-a-mutation-on-its-own-branch),
[earnest-scn-98](specs/evidence-check/spec.md#scenario-an-unrelated-bdd-case-cannot-supply-mutation-detection),
[earnest-scn-132](specs/evidence-check/spec.md#scenario-only-the-owning-jest-cases-can-detect-a-typescript-mutation),
[earnest-scn-133](specs/evidence-check/spec.md#scenario-an-incomplete-typescript-campaign-cannot-establish-detection).

The path after the gate is unchanged. An error with exit 2 still prints no report, so it shows no gaps.

```mermaid
sequenceDiagram
    participant C as cli
    participant E as evidence
    participant R as reporter
    C->>E: gather, evidence_failed and entries
    alt Campaign incomplete
        E-->>C: EvidenceError, exit 2, record kept
    else Complete
        C->>R: write_record
        C->>R: sarif and summary
    end
```

## Layer review

Approved (Claude under owner delegation, 2026-12-22)

| Layer crossed | What it adds |
| --- | --- |
| Command to reporter for the main record | The boundary to the saved file, with its format checks |
| Coverage to the runners | Two tools' reports become one source record per file |
| Jest runner to the bridge | Only Babel can tell executable TypeScript from types. The runner rejects foreign paths and lines |
| Command to coverage for `gaps` and `compare` | `gaps` decides what no test ran. `compare` decides whether that is new, old or unknown |
| Command to reporter for the output | Levels and serialization |

No layer only passes a call along. `compare` receives the record as data, so coverage reads no saved file.

## Decisions

### What counts as executable

- **Python.** Use the statement lines of coverage.py, which already decide the measured regions. For a file outside
  the pytest report, `Coverage(data_file=None, config_file=False).analysis2` parses without importing. It was run on a
  file that exits when imported, and on one in a folder without `__init__.py`. Its default exclusions, such as
  `# pragma: no cover`, apply to both kinds of file. This beat widening the pytest run with
  `include_namespace_packages`: a single file that does not parse would then stop the whole check.
- **TypeScript.** Use the units that the change 11 instrumenter marks as code. An unloaded file adds the statements,
  initializers and static blocks that would run on load. A module-level statement and a static block report each nested
  statement and arm as a function does, so a branch that no load took is a gap. An initializer stays whole. Types, enums, imports and re-exports are declarations and
  never a gap. This beat a line scan in Python, which cannot tell a type from code.
- **Which files.** Those of `adapters.source_paths`, without tests, helpers and typings. For Python also leave out
  `conftest.py`, files that pytest collected or that hold steps, and anything below a `test` or `tests` folder. A
  `test_*.py` or `*_test.py` file counts only if a case ran code of it, because such code is already evidence.

### What counts as run

A line counts when a pytest or Jest case is credited with it, linked or not, whatever its outcome. The same credit
decides evidence. Module and class statements that ran on load also count, and so does a Python definition whose body a
case ran, even if pytest loaded it before the measurement began. A function body that ran only on load, or
only in a Jest hook, has no credit and is a gap. This beat coverage's own total, which
[SC12](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#sc12) rules out as proof that a test ran a line.

### Unmeasured is its own rule

A TypeScript file is unmeasured when no tag or binding makes Jest run. So is an unloaded file that does not parse or
that the transform refuses, such as one with JSX, or one too large to parse. So is a saved file that is now left out. If the
main assessment holds code of the file, the note names its requirements and the comparison is `partial`. The check reports it and goes on, and a Python-only project still
needs no Node. A loaded file that cannot be read stops the check as today, and so does a broken Python file inside a
package, which coverage.py refuses.

### Levels

An uncovered region and an unmeasured file are notes, and a loss is a warning. None of them fails the run, because
[SC13](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#sc13) asks for a report to review. An error would fail
every project with untested code on upgrade. A note for both would hide the loss among old gaps.

### The baseline is the main record

- The saved `impl` regions of each requirement already hold every line its tests ran, with text. If one is uncovered now,
  its last test is gone, whichever scenario that was. This beat saving hits per scenario, which needs a new record format.
- A selected change also compares with main. The loss then stays visible on every run of the change, and archiving
  leaves the findings the same. The change's own history would lose the warning on its second run.
- A completed main check replaces the baseline, so a loss is new in one main report and an ordinary gap after it. A line
  that only the open change ever covered is an ordinary gap too.
- The regions are read before the judge updates the record. The judge model and prompt do not matter here.

### What is comparable

A saved region is comparable when its text stands at its saved lines, or stands exactly once elsewhere in the same file.
Its lines move with it. The other place can be an untested twin of code that was edited. So a moved region must keep its
order among the saved regions of the file without a new overlap, and the nearest less indented code above it must be
saved as well. In TypeScript it can also have run on load, because a `let` initializer or a top-level statement is never
saved. A Python `def` that ran on load does not count, or a new untested twin would read as a loss. The second rule finds a TypeScript twin below the edited function, which the order alone accepts. Decide each uncovered line in this order:

1. The whole comparison is unavailable without a main record, with one older than version 4, with a malformed entry,
   or when mandatory evidence is unmet, because a line may be uncovered only through the failed case.
2. In a comparable region the line is newly uncovered. If the line is mixed, it is unknown, because the saved region
   does not tell its declaration from its code.
3. The line is unknown if its file has a saved region that is not comparable. It is also unknown if the file has no
   saved region and some saved file no longer exists, which may be a rename.
4. Any other line is an ordinary gap.

An unknown line is an `earnest/uncovered` note with its reason, and the status becomes `partial`. This beat mapping
edited regions with a diff, which would guess which statement is the old one.

## Risks

- A region that was moved to exactly the lines of an identical one is matched to the wrong copy. The line is a
  true gap all the same, and only its label is wrong.
- Functions that trade places leave the order, so their gaps are unknown and not a loss.
- Only a definition with a tested body is recognized in a Python file that was loaded before the measurement began, such
  as by `pytest -p`. Its other module and class statements show as gaps.
- A top-level TypeScript statement counts as run even if an earlier one made the load fail.
- A main assessment from before this change can lack a requirement that it left unjudged. The next main check adds it.
- Code that a test runs in another process is not measured and shows as a gap, as it already gives no evidence.
- `survey` parses every unloaded TypeScript file on the original run. Mutation runs skip it.
- Existing tests that compare whole finding lists can gain notes. Update an expectation only where the code in the fixture
  is truly untested.
- One unrelated identical twin can downgrade other moved regions that it crosses. Their gaps are unknown and not a loss,
  and the comparison is `partial`, which is the safe side.
- A class inside an untaken top-level TypeScript branch still counts its header, static fields and `static {` line as
  run.
- There are no open questions.
