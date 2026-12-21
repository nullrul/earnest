# Current test evidence

## Maps to

Change 10 follows the [check flow](/openspec/changes/openspec-only-0-design/design/architecture.md#data-flow-one-check-run)
and [assessment rules](/openspec/changes/openspec-only-0-design/design/architecture.md#assessment-record).
The [command, runner, coverage, evidence, judge and reporter](/openspec/changes/openspec-only-0-design/design/architecture.md#components)
keep their [module boundaries](/openspec/changes/openspec-only-0-design/design/structure.md#module-boundaries).
This slice uses main specs, existing named pytest links and an offline judge. The
[sequence](/openspec/changes/openspec-only-0-design/design.md#change-sequence) assigns selected scope to change 5,
BDD links to 6, scenario judgement to 7 and Claude Code to 13. No new dependency or layer is needed.

## Structure

Run `earnest lint` or `earnest check` at the project root. For the [exit scenario](proposal.md#exit-scenario)
set `EARNEST_JUDGE` to `stub:<path>` in the disposable project. Module paths below start at
`packages/earnest/src/earnest/`.

| Operation | Home | Inputs | Output | Reads or writes |
| --- | --- | --- | --- | --- |
| `_lint`, `_check`, `_read` | `cli.py` (edit) | Root and command | SARIF, summary and status or diagnostic | Read project and history, coordinate check writes |
| `_requirement`, `Item` | `specs.py` and `index.py` (edit) | Parsed scenario blocks | Ordered `scenario_ids` (new) aligned with `steps` | Read main or historical specs |
| `required_cases`, `input_version` (new) | `evidence.py` (edit) | Root, index, `structural.needs` and `_test_tags` | Required links and named cases, input digest | Read inputs |
| `run`, `pytest_runtest_logreport`, `read_outcomes`, `read_contexts` (new) | `pytest_runner.py` (new) | Attempt binding, copy and pytest options | Phase outcomes and decoded line contexts by full node ID | Run pytest once, write and read private temporary files |
| `discover`, `_read_regions`, `_hits` | `coverage.py` (edit) | Expected cases and runner observations | Per-case production hits, measured index and original failures | Read the disposable copy |
| `validate` (new), `gather`, `entries`, `evidenced` | `evidence.py` (edit) | Requirements, observations, regions and levels | Stop findings or eligible cases, then mutation evidence | Read inputs, execute mutations in copies |
| `measured` | `structural.py` (edit) | Per-case gaps and levels | Located gaps and untraced levels | Memory only |
| `judge`, `_plan`, `_old_texts`, `_in_full`, `_settle` | `judge/__init__.py` (edit) | Eligible regions, configured judge, current and stored identities | Compatible verdicts or fresh answers and updated entries | Read regions and prior text, ask stub on demand |
| `compare`, `scenarios_removed` | `judge/change.py` (edit) | Current and verified prior inputs | Region pairs, text and scenario comparison | Memory only |
| `read_record`, `_record`, `write_record` | `reporter.py` (edit) | Root and assessment | Compatible history or version error, completed record | Read on both commands, atomically replace on check only |

- **Expected evidence** binds each requirement ID and required kind to its tag location and named pytest nodes.
  Keep unmet kinds and links with no bound case visible even when the expected node list is empty.
- **Attempt** uses `index.digest` over a canonical tuple of fresh attempt ID, resolved project root,
  `main` scope and input version. Both root and copy use the same normalized inventory for that version,
  ordered by relative path with a content digest per source, test, spec and runner configuration file.
  Exclude generated outputs, caches and the assessment. Keep attempt data out of SARIF and history.
- **Observations** pair the binding, full node ID, phase and outcome with verified contexts for that
  binding and node. In its private temporary directory `pytest_runner.py` sets `[run]` `context` to
  the binding via `--cov-config` and keeps `--cov-context=test`. Decode `binding|nodeid|run` as the
  call phase, preserving the whole node ID between delimiters. Setup and teardown retain their names.
  The static binding alone denotes a possible import line and gives no case credit.
- **Version 4** retains `judge.requirements` by requirement ID with `text`, `commit`, `model`, `prompt`,
  `regions` and `verdicts`. Each entry adds `scope` (`main`), `schema` (the canonical digest of the
  judge's question kinds and answer schemas) and ordered `scenario_ids` (all new). Keep `evidence` by ID
  with `key` and `result`, compatible history and unknown extensions including `Record.extra`.

Test paths under `packages/earnest/tests/` follow the [exit scenario](proposal.md#exit-scenario).

- Add `features/current_evidence.feature` and `steps/test_current_evidence.py` (new). Keep the existing
  scenario bindings in `steps/test_evidence_check.py`, `steps/test_judge_check.py` and `steps/test_spec_lint.py`.
- Add `unit/test_current_evidence.py` and `unit/test_pytest_runner.py` (new) for eligibility and provenance.
  Extend `integration/test_coverage_regions.py` and `integration/test_evidence_check.py` for real contexts,
  attribution and rejection of an earlier run's coverage for the same node.
- Update `unit/test_cli.py` so a failed mandatory test preserves prior bytes and blocks judgement, reuse,
  overrides and mutations. In `unit/test_reporter.py` and `unit/test_judge_entries.py` cover genuine
  version 3 migration with and without verified IDs, changed scenario ID, scope, model, schema and prompt
  misses, unchanged version 4 without Git, wording edits, removal and the older format controls.

## Runtime

### Read the project and check prerequisites

```mermaid
sequenceDiagram
  participant C as cli
  participant J as judge
  participant R as reporter
  participant S as structural
  participant E as evidence
  C->>C: main → _main
  alt check
    C->>C: _check
    C->>J: load_model
    break No configured judge
      C->>C: _say names EARNEST_JUDGE, exit 2 without SARIF
    end
    C->>E: input_version before reading links
  else lint
    C->>C: _lint
  end
  C->>C: _read → specs.read → _requirement builds Item with IDs and steps
  C->>C: adapters.scan
  C->>R: read_record → _record
  break Unsupported newer version
    C->>C: _say names the version, exit 2 without a write
  end
  C->>C: build_index
  C->>S: traced and check
  opt lint only
    C->>E: keys → evidenced
    C->>R: sarif and summary
    Note over C,R: Changed inputs or stale detection leave the requirement traced
  end
```

- [earnest-scn-36](specs/judge-check/spec.md#scenario-earnest-check-without-a-model-says-what-to-set) earnest check without a model says what to set
- [earnest-scn-61](specs/evidence-check/spec.md#scenario-a-newer-assessment-requires-a-compatible-reader) A newer assessment requires a compatible reader
- [earnest-scn-15](specs/spec-lint/spec.md#scenario-a-needs-line-sets-what-a-requirement-needs) A Needs line sets what a requirement needs
- [earnest-scn-7](specs/evidence-check/spec.md#scenario-an-edit-under-an-evidenced-requirement-drops-it-below-evidenced-until-the-evidence-check-reruns) An edit under an evidenced requirement drops it below evidenced until the evidence check reruns
- [earnest-scn-47](specs/evidence-check/spec.md#scenario-results-that-lack-proof-of-test-detection-cannot-raise-the-evidence-level) Results that lack proof of test detection cannot raise the evidence level

### Require current passes before any verdict

```mermaid
sequenceDiagram
  participant C as cli
  participant E as evidence
  participant M as coverage
  participant T as pytest
  participant P as pytest_runner
  participant S as structural
  participant R as reporter
  C->>E: required_cases → structural.needs and _test_tags
  C->>C: index.digest binds this attempt, project, scope and input version
  C->>M: discover with expected cases and attempt binding
  M->>E: _copy and input_version on the copy
  break Copy differs
    E-->>C: EvidenceError, exit 2
  end
  M->>P: run with private coverage configuration and output paths
  P->>E: _process
  E->>T: Existing pytest run with observer and pytest-cov
  loop Each reported phase
    T->>P: pytest_runtest_logreport stamps the attempt binding
  end
  P->>P: read_outcomes and read_contexts verify both bindings
  P-->>M: Full node IDs, outcomes, test contexts and source lines
  M->>E: input_version on the copy after pytest
  M->>M: _read_regions → _regions → _hits for each case
  M-->>C: Outcomes and individual hits alongside the measured index
  C->>E: validate → input_version on the project
  break Changed inputs or runner cannot execute
    E-->>C: EvidenceError, exit 2 with the reason
  end
  E-->>C: Missing links, unmet cases, stale or absent measurements and empty hits
  C->>S: measured
  break Any mandatory gap or unmet case
    C->>R: sarif and summary with lint and located measurement findings
    Note over C,R: Exit 1 with trace levels only, no judge model, verdicts, mutation claim or write
  end
```

- [earnest-scn-54](specs/evidence-check/spec.md#scenario-missing-mandatory-evidence-blocks-both-fresh-and-cached-judgement) Missing mandatory evidence blocks both fresh and cached judgement
- [earnest-scn-55](specs/evidence-check/spec.md#scenario-a-passing-unit-test-cannot-excuse-a-missing-integration-pass) A passing unit test cannot excuse a missing integration pass
- [earnest-scn-56](specs/evidence-check/spec.md#scenario-a-passing-result-requires-matching-measurements) A passing result requires matching measurements
- [earnest-scn-57](specs/evidence-check/spec.md#scenario-an-edit-during-measurement-invalidates-the-run) An edit during measurement invalidates the run
- [earnest-scn-58](specs/evidence-check/spec.md#scenario-two-pytest-cases-share-a-line-and-take-separate-branches) Two pytest cases share a line and take separate branches
- [earnest-scn-63](specs/evidence-check/spec.md#scenario-an-absent-required-link-blocks-the-entire-check) An absent required link blocks the entire check
- [earnest-scn-46](specs/spec-lint/spec.md#scenario-a-tagged-test-with-no-production-hits-leaves-a-gap-at-the-requirement) A tagged test with no production hits leaves a gap at the requirement
- [earnest-scn-62](specs/spec-lint/spec.md#scenario-a-passing-sibling-cannot-hide-an-empty-production-measurement) A passing sibling cannot hide an empty production measurement

### Judge eligible requirements and save completed results

```mermaid
sequenceDiagram
  participant C as cli
  participant J as judge
  participant E as evidence
  participant R as reporter
  participant S as specs
  C->>J: judge → questions → _plan → compare
  J->>J: _old_texts includes saved commits for missing version 3 IDs
  opt Prior specs needed
    J->>S: items_at in one batch
    S-->>J: Items with ordered scenario IDs or unavailable
  end
  J->>J: overrides
  loop Each eligible requirement
    J->>J: _in_full checks protocol, identities and text
    opt Verified prior text and a compatible edit
      J->>J: scenarios_removed or Stub.change
    end
    J->>J: fingerprint
    opt Verdict needed after override checks
      alt Compatible entry and unchanged regions
        J->>J: _settle → _moved
      else Changed regions with unchanged obligation
        J->>J: _settle → _diffs → Stub.ask
      else Missing prompt, different judge or incompatible inputs
        J->>J: _settle → Stub.ask in full
      end
    end
  end
  J-->>C: Version 4 entries with scope, schema and ordered IDs
  C->>E: input_version
  break Late edit during judgement
    C->>C: _say identifies changed inputs, exit 2 without a write
  end
  C->>E: gather with original failures → _campaign on eligible regions
  C->>E: evidence_failed and entries → merged → keys → evidenced
  C->>E: input_version
  break Inputs differ after mutation checks
    C->>C: _say identifies changed inputs, exit 2 before writing
  end
  C->>R: write_record → canonical → replace
  break Write interrupted or replacement failed
    C->>C: _say reports the failure, exit 2 with prior bytes intact
  end
  C->>R: sarif and summary
  Note over C,R: Completed findings persist, exit 1 for errors and 0 otherwise
```

- [earnest-scn-35](specs/judge-check/spec.md#scenario-earnest-check-reports-the-findings-of-the-lint-step-the-judge-and-the-evidence) earnest check reports the findings of the lint step, the judge and the evidence
- [earnest-scn-37](specs/judge-check/spec.md#scenario-an-unchanged-requirement-keeps-its-saved-verdicts) An unchanged requirement keeps its saved verdicts
- [earnest-scn-38](specs/judge-check/spec.md#scenario-a-requirement-whose-test-changed-is-judged-again) A requirement whose test changed is judged again
- [earnest-scn-65](specs/judge-check/spec.md#scenario-another-configured-judge-cannot-reuse-a-saved-verdict) Another configured judge cannot reuse a saved verdict
- [earnest-scn-59](specs/evidence-check/spec.md#scenario-migration-keeps-compatible-entries-and-refreshes-a-missing-key) Migration keeps compatible entries and refreshes a missing key
- [earnest-scn-60](specs/evidence-check/spec.md#scenario-interrupted-migration-leaves-the-original-assessment-intact) Interrupted migration leaves the original assessment intact
- [earnest-scn-64](specs/evidence-check/spec.md#scenario-a-late-edit-prevents-assessment-replacement) A late edit prevents assessment replacement

## Layer review

Approved (Astra under owner delegation, 2026-12-21)

| Path | Contribution of each layer |
| --- | --- |
| Prerequisites and lint | Command checks configuration. Readers and index bind IDs. Structural checks locate missing kinds and unwanted links. Evidence compares historical keys. Reporter validates the format and displays levels without writing. |
| Current passes | Command orders one measurement. Runner decodes both formats and validates provenance. Coverage attributes lines. Evidence decides eligibility globally. Structural checks locate empty cases. Reporter retains unrelated diagnostics on a stop. |
| Eligible check | Reader retrieves prior specs. Judge verifies compatibility, overrides and answers. Evidence checks linked mutation detection and input stability. Command distinguishes a completed negative result from an abort. Reporter owns replacement and the combined log. |

## Decisions

- Bind named cases from existing links before pytest. Observe only `pytest_runtest_logreport`, leaving
  discovery, collection and selection unchanged. Require passing setup, call and teardown for each required
  case. An absent, deselected, skipped or failed required case stops the check. Optional skips are harmless.
  Console text and a green suite exit cannot prove an individual pass.
- Check each phase record and the static prefix in the actual coverage contexts before attributing
  hits. A fresh filename alone would admit stale data for the same node. Reject mismatches and record
  test-side contexts before excluding test and helper lines. Missing measurement gives no credit.
  A measured pass with zero production lines names the test at the requirement and leaves it untraced.
  Pooling first would hide an empty sibling. Shared lines belong to both cases and each branch to its caller.
- Stop the entire check on a mandatory failure. A blanket stop on every lint error would hide eligible
  findings. Preserve the existing missing-link finding at the requirement. Reuse requires current passes
  and compatible judge, prompt, schema and inputs. Count questions separately from reported observations.
  A mandatory stop reports reasons at their sources with zero judged and evidenced credit. A warm
  check still runs pytest and mutation checks.
- For version 3, infer only `main` and its fixed historical schema. Require that protocol to match the
  current one. Recover missing scenario IDs only from `specs.items_at` at the saved commit
  and path, matching the requirement ID and `text_digest`. Guessing from today's file would hide a
  renumbered scenario. Unverified identity, incompatible scope or schema, or a missing key such as
  `prompt` makes that entry a miss. Version 4 reuses unchanged entries without Git.
- Preserve [the existing text comparison](/openspec/changes/openspec-only-0-design/design/architecture.md#d14).
  Verify removal by matching each surviving ID and its steps. Wording edits and additions keep the change
  question. A replaced ID requires full judgement even with identical text. A text-only key would miss it.
- Migrate in memory and use the existing same-directory atomic replacement after the final input check.
  Rewriting on read would alter history during lint or an aborted check. A completed survivor remains a
  finding even when the command exits 1. Incompatible older slots stay invalid.

## Risks

A partial report, a timeout or an inconclusive mutation campaign leaves the prior assessment intact.
Keep all attempt files outside the copied source and check both the copy and the project against the
original inputs. A changed input invalidates the run even when the verdicts agree. For the
[exit scenario](proposal.md#exit-scenario), compare assessment bytes and count pytest runs, offline
questions and mutation launches independently on cold, interrupted and repeated checks.
