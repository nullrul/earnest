# Design

## Maps to

This builds [change 9](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design.md#change-sequence) against the
[coverage decision](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d17) and
[module boundaries](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/structure.md#module-boundaries).
The merged coverage path stays in place. The outstanding work exercises both consumers and corrects the
meaning of a passed mutation result. Read the [proposal](proposal.md) and both of its deltas first.

## Structure

All package paths are relative to `packages/earnest/`.

| Operation | Home | Input | Output | Reads or writes |
| --- | --- | --- | --- | --- |
| Measure current lines | `src/earnest/coverage.py` | Project root and indexed links | Measured index and failing test IDs | Execute a copy |
| Attribute gaps | `src/earnest/structural.py` | Measured index | Untraced requirements with locations | Memory only |
| Judge the regions | `src/earnest/judge/__init__.py` | Linked tests and their measured lines | Verdicts and judged regions | Read source, use the offline fixture in tests |
| Limit mutation work and classify results | `src/earnest/evidence.py` (edit) | Measured index, mutation reports | Findings, eligible evidence or an incomplete-run error | Execute one worker in a copy |
| Recheck a saved pass | `src/earnest/evidence.py` (edit) | Current lines, tests, tool and rule | Comparable key | Read only |
| Publish results locally | `src/earnest/cli.py`, `reporter.py` | Completed check or failure | SARIF and assessment, or diagnostic and exit 2 | Check alone writes the assessment |

Edit `tests/features/evidence_check.feature`, `tests/features/spec_lint.feature` and their bindings in
`tests/steps/test_evidence_check.py` and `tests/steps/test_spec_lint.py`. Add decision tests to
`tests/unit/test_evidence.py` and `tests/unit/test_cli.py`. Check `tests/features/judge_check.feature`
against the same survivor list. Link the three affected requirements to their own unit tests for
shared-line misses, saved evidence and missing test kinds. Add an independent observation of the real questions in
`tests/integration/test_evidence_check.py`. Keep the existing fixture and its source unchanged.

## Runtime

### A covered mutation or an incomplete run

The [existing survivor](/openspec/specs/evidence-check/spec.md#scenario-against-the-stub-model-the-evidence-check-reports-a-surviving-mutant-in-code-its-tagged-test-executes),
the named exit [earnest-scn-44](specs/evidence-check/spec.md#scenario-the-code-that-a-requirements-tests-run-is-judged-and-broken) and the incomplete run [earnest-scn-45](specs/evidence-check/spec.md#scenario-an-inconclusive-mutation-run-cannot-establish-test-detection) share the following path.
The [shared line](specs/evidence-check/spec.md#scenario-one-requirement-cannot-borrow-another-tests-mutation-detection) follows it with two requirements.

```mermaid
sequenceDiagram
  participant C as cli
  participant J as judge
  participant M as coverage
  participant S as structural
  participant E as evidence
  participant R as reporter
  C->>C: main → _main → _check
  C->>J: load_model
  C->>C: _read
  C->>M: discover
  M-->>C: measured index and failing test IDs
  C->>S: measured
  C->>J: judge
  J->>J: questions → _plan → _settle
  C->>E: gather
  opt Real runner (the timeout fixture supplies the gather result)
    E->>E: _tool → _process (isolated version) → mutation_files
    E->>E: _mutated → key for the original code and tests
    loop Each eligible requirement
      E->>E: _copy → _verified_key (new) → tagged_tests
      break inputs differ in the copy
        E-->>C: EvidenceError
        C->>C: _main → _say
        Note over C,R: Exit 2 before assessment writes
      end
      E->>E: _campaign (new) → _configure → _targets (new) → _process
      break generator failed or gave no clear answer
        E-->>C: EvidenceError
        C->>C: _main → _say
        Note over C,R: Exit 2 before assessment writes
      end
      alt No mutation on the measured lines
        Note over E: No job and no detection for this requirement
      else A mutation is possible
        E->>E: _run
        break mutation process failed
          E-->>C: EvidenceError before reading results
          C->>C: _main → _say
          Note over C,R: Exit 2 before assessment writes
        end
        E->>E: _mutants → _check_campaign (new) → _surviving → compare file inventories
        break empty job, missing or mismatched variant, unconfirmed scope or incomplete status
          E-->>C: EvidenceError
          C->>C: _main → _say
          Note over C,R: Exit 2 before another campaign or assessment write
        end
      end
    end
  end
  C->>E: evidence_failed
  E->>E: _surviving
  alt incomplete tool result supplied at the gather boundary
    E-->>C: EvidenceError
    C->>C: _main → _say
    Note over C,R: Exit 2 before assessment writes
  else completed run
    E->>E: _mutant_findings → _test_findings
    C->>E: entries
    E->>E: _verified_key → key for current code and tests
    break inputs changed during a campaign
      E-->>C: EvidenceError
      C->>C: _main → _say
      Note over C,R: Exit 2 before assessment writes
    end
    opt Judged with no surviving mutation
      E->>E: _killed
    end
    C->>E: merged → keys → evidenced
    C->>R: write_record → sarif → summary
    Note over C,R: Covered survivors give exit 1
  end
```

The named exit runs the installed CLI. The timeout check injects a tool result at `gather` in a separate
in-process CLI test. It does not provoke a timeout or call a live judge.

### A linked test reaches no production code

For [earnest-scn-46](specs/spec-lint/spec.md#scenario-a-tagged-test-with-no-production-hits-leaves-a-gap-at-the-requirement), file-only lint accepts the link. Check identifies the uncovered requirement.

```mermaid
sequenceDiagram
  participant C as cli
  participant S as structural
  participant M as coverage
  participant J as judge
  participant E as evidence
  participant R as reporter
  C->>C: main → _main → _lint → _read
  C->>S: traced → check
  C->>E: keys → evidenced
  C->>R: sarif → summary
  C->>C: main → _main → _check
  C->>J: load_model
  C->>C: _read
  C->>M: discover
  C->>S: measured
  S-->>C: gap at the requirement and untraced level
  C->>J: judge
  C->>E: gather → evidence_failed → entries → merged → keys → evidenced
  C->>R: write_record → sarif → summary
  Note over C,R: No question for the gap and no mutmut when no file qualifies
```

### Lint and previous evidence

The [existing test edit](/openspec/specs/evidence-check/spec.md#scenario-an-edit-under-an-evidenced-requirement-drops-it-below-evidenced-until-the-evidence-check-reruns)
and [earnest-scn-47](specs/evidence-check/spec.md#scenario-results-that-lack-proof-of-test-detection-cannot-raise-the-evidence-level) start with a disposable check using the completed path above.

```mermaid
sequenceDiagram
  participant C as cli
  participant E as evidence
  participant R as reporter
  C->>C: main → _main → _lint → _read
  C->>R: read_record
  C->>E: keys
  E->>E: _recorded_code → key
  C->>E: evidenced
  E-->>C: traced for a legacy rule or changed inputs
  C->>R: sarif → summary
  Note over C,R: No test run and no write
```

### Missing test links

The existing [test-kind scenario](/openspec/specs/spec-lint/spec.md#scenario-a-needs-line-sets-what-a-requirement-needs)
does not require measurement.

```mermaid
sequenceDiagram
  participant C as cli
  participant S as structural
  participant E as evidence
  participant R as reporter
  C->>C: main → _main → _lint → _read
  C->>S: traced → check
  S-->>C: gap and unwanted tag with locations
  C->>E: keys → evidenced
  C->>R: sarif → summary
```

## Layer review

Approved (Astra under owner delegation, 2026-12-21 UTC)

An independent path review corrected the measurement result, mutation branch and location ownership.
The existing layers suffice. A shared line needs separate detection results within evidence.

| Path | Boundary and decision |
| --- | --- |
| Covered code | CLI coordinates. Coverage attributes lines. Judge records two observations. Evidence maps tool results to the same regions. Reporter writes completed results. |
| Incomplete run | Evidence identifies a diagnostic tool status. CLI turns the error into exit 2 before any write. |
| Zero hits | Structural checks locate the requirement and mark it untraced. The reporter serializes the finding. |
| Lint history | Evidence rechecks the current key. The CLI reports compatible levels without rewriting the record. |
| Missing links | Structural checks flag wrong or missing test types at their sources. No runner is involved. |

## Decisions

- After the original tests pass, run mutations for each eligible requirement in a fresh copy. Supply
  its existing linked pytest node IDs to mutmut. Carry the requirement ID with each result. Whole-project
  kills lose the identity of the detecting tests. Accept the extra time to avoid sharing credit or old results.
  Compare the mutation runner's recorded test set with the intended links. A mismatch or nonzero tool
  exit makes the run incomplete even if the process left readable files.
  Use isolated Python for the version check, generator and job, including the default interpreter.
  Before starting a job, obtain the full expected set of variant names for each configured file.
  Compare this inventory with the generated source and results by file, module and variant name.
  A file may lack variants only if the generator independently predicted none for that file.
- Ask the installed mutmut generator about this requirement's measured lines inside the configured copy.
  A file may also contain mutable lines that only another test covers. When no measured line can change,
  skip this job and drop any previous pass for the requirement. An unclear answer stops the check.
  This decision precedes the job. A failed job always leaves the assessment unchanged.
- The installed mutation tool distinguishes failed executable tests from timeouts, internal errors and type checks.
  Only an actual test failure can support a pass. A skipped mutant supplies no detection. Preserve the existing
  no-test survivor rule. Abort on an inconclusive outcome even if other mutations completed. Counting the tool's
  aggregate kills would incorrectly promote untested code.
- The evidence key uses `linked-test-failure-v3`. At the start of mutation testing, after coverage and
  judgement, capture the contents of the measured lines and their linked tests. Check them against
  each working copy and again when building the record. [Change 10](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design.md#change-sequence)
  owns continuity with the earlier phases.
  Reject a mismatch before writing. Earlier passes could miss a whole file or attach results to edited
  contents. Invalidate those passes while retaining unrelated verdicts.
- Use a single mutation worker to bound memory on development machines. Accept lower throughput in this path.
  Stop after the first inconclusive campaign. The process timeout bounds each invocation. The supervisor
  will enforce an overall deadline separately.
- Exercise the real installed command for the named exit and intercept the mutation result only in the error
  fixture. A canned judgment by itself cannot establish which code ran or which mutations survived.

## Risks

The generator, variant naming and status conventions can change. Keep an explicit table and a real mutation
control. Unknown and incomplete results must never count. Bounded checks give local evidence only.
All seven repository completion conditions still apply.
