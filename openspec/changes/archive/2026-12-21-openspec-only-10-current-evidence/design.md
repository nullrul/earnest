# Current test evidence

## Maps to

Change 10 follows the [check flow](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#data-flow-one-check-run)
and [assessment rules](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#assessment-record).
The [command, runner, coverage, evidence, judge and reporter](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#components)
keep their [module boundaries](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/structure.md#module-boundaries).
This slice uses main specs, existing named pytest links and an offline judge. The
[sequence](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design.md#change-sequence) assigns selected scope to change 5,
BDD links to 6, scenario judgement to 7 and Claude Code to 13. No new dependency or layer is needed.

## Structure

Run `earnest lint` or `earnest check` at the project root. For the [exit scenario](proposal.md#exit-scenario)
set `EARNEST_JUDGE` to `stub:<path>` in the disposable project. Module paths below start at
`packages/earnest/src/earnest/`.

| Operation | Home | Inputs | Output | Reads or writes |
| --- | --- | --- | --- | --- |
| `_lint`, `_check`, `_read` | `cli.py` (edit) | Root and command | SARIF, summary and status or diagnostic | Read project and history, coordinate check writes |
| `main_paths` (new), `_requirement`, `Item` | `specs.py` and `index.py` (edit) | Root or parsed spec blocks | Main spec paths, ordered `scenario_ids` (new) aligned with `steps` | Read main or historical specs |
| `_project_paths`, `_input`, `_verify_link`, `input_version`, `verify_inputs` (new) | `evidence.py` (edit) | Root or copy, expected version for comparison | Input inventory and digest or `EvidenceError` | Read paths and file contents |
| `required_cases` (new) | `evidence.py` (edit) | Root, index, `structural.needs` and `_test_tags` | Required kinds, links and named cases | Read tagged tests |
| `attempt_binding` (new), `discover` | `coverage.py` (edit) | Root, input version, index and required cases | Attempt digest, then `Measurement` (new) with index, phases, hits and original failures | Make and verify a disposable copy |
| `run`, `pytest_runtest_logreport`, `read_outcomes`, `read_contexts` (new) | `pytest_runner.py` (new) | Copy, pytest options and attempt binding | `RunnerResult` (new) with phases, file coverage, failures and test paths | Run pytest once, write and read private temporary files |
| `_collected_files`, `_expected_cases` (new) | `pytest_runner.py` (new) | Private JUnit report and bound phases | Test paths after checking totals and case signatures, or `EvidenceError` | Read one xunit1 suite via `evidence.junit_suite` (new) |
| `_read_regions`, `_hits`, `_logical_ends`, `_statement_line`, `_import_statements` (new), `_import_lines`, `_regions` | `coverage.py` (edit) | Runner result and links by node | Individual production hits and merged requirement regions | Read source in the copy |
| `validate`, `_unmet`, `test_name` (new), `measured` | `evidence.py` and `structural.py` (edit) | Expected cases, measurements, version and levels | Global stop flag, findings and untraced gaps | Recheck project inputs, update levels in memory |
| `judge`, `compatible` (new), `_plan`, `_old_texts`, `_item_at`, `_in_full`, `_settle` | `judge/__init__.py` (edit) | Measured index, levels, configured judge and record | Observations, levels, findings and updated entries | Read regions and prior text, ask stub on demand |
| `compare`, `matches_scenario_ids` (new), `scenarios_reassigned` (new), `scenarios_removed` | `judge/change.py` (edit) | Entry, current inputs and verified prior items | Region pairs, text and scenario comparison | Memory only |
| `gather`, `evidence_failed`, `entries`, `merged` | `evidence.py` (edit) | Measured index, levels, original failures and history | Mutation findings and merged evidence | Execute mutations in copies, verify keys |
| `keys`, `_recorded_code`, `evidenced` | `evidence.py` (edit) | Recorded or measured regions, current files and evidence | Current keys and eligible evidence levels | Read current files and tool version |
| `read_record`, `_record`, `_object` (new), `write_record` | `reporter.py` (edit) | Root and assessment | Validated history or record error, completed record | Read on both commands, atomically replace on check only |

- **Expected evidence** binds each requirement ID and required kind to its tag location and named pytest nodes.
  Keep unmet kinds and links with no bound case visible even when the expected node list is empty.
- **Attempt** uses `coverage.attempt_binding` to digest a fresh UUID, resolved project root, `main` scope
  and input version in canonical order.
- **Inputs** bind sorted relative paths and content digests in both the project and its copy.
  `_project_paths` uses `_input` with `fixtures=True` to include ordinary first-party data beside a test,
  at the root or in a project-specific folder, alongside source, tests and runner configuration.
  Exclude build outputs, caches, the assessment and `.env*`. The data filter skips `reports`, `coverage`,
  `htmlcov` and `secrets` folders, known report and credential names, logs, bytecode and key files.
  It skips hidden files and allows hidden data folders only inside `fixtures`. Adding data to the
  inventory gives it no production coverage.
  `specs.main_paths` supplies logical spec paths even under a capability named `build`. A `spec.md` link
  can target a differently named `.md` file inside the project. Reject external Markdown targets and
  those with a hidden path component.
- **Observations** bind each full node ID, reported source file, phase and outcome to this attempt. The private `--cov-config`
  sets the same static context alongside `--cov-context=test`. In `binding|nodeid|run`, `run` denotes
  the call phase. Preserve delimiters inside the node ID. Setup and teardown retain their names.
  `FileCoverage` (new) holds all statement starts, the executed subset and contexts by physical line.
  A static context alone can identify an import and gives no case credit. Keep the attempt binding out of
  SARIF and the assessment.
- **JUnit** cross-checks the bound phases. Accept one `testsuite`, alone or under `testsuites`. Check
  `failures`, `errors` and `skipped` against their elements. The `tests` total counts each `testcase`
  plus one event per skipped teardown. A failed call and failed teardown produce two cases for one node.
  Compare the counts of each signature, including source file, class, parameterized name and ordered
  outcome tags. Ignore properties and captured output. Use the phase location when present and the node
  path otherwise. All phases for a node must agree on the source. For generated BDD cases, exclude both
  the reported wrapper and the node's step file from production hits.
- **Assessment** versions 3 and 4 require JSON objects for `judge` and `evidence`. When present,
  `judge.requirements` must also be an object. Reject arrays in those slots or in place of individual
  requirement entries in either map.
- **Version 4** retains `judge.requirements` by requirement ID with `text`, `commit`, `model`, `prompt`,
  `regions` and `verdicts`. Each entry adds `scope` (`main`), `schema` (the canonical digest of the
  judge's question kinds and answer schemas) and ordered `scenario_ids` (all new). Keep `evidence` by ID
  with `key` and `result`. The key binds regions, tests, tool and detection rule. Preserve extensions
  at the top level and on the judge slot. For a requirement entry, `keep_extensions` requires compatible
  history and the same set of scenario IDs. Wording alone and reordering intact ID and step pairs can
  retain extensions. A full judgement or a changed ID set drops them, even if removing a scenario alone
  leaves both verdicts reusable.

Test paths under `packages/earnest/tests/` follow the [exit scenario](proposal.md#exit-scenario).

- Add `features/current_evidence.feature` and `steps/test_current_evidence.py` (new). Keep the existing
  scenario bindings in `steps/test_evidence_check.py`, `steps/test_judge_check.py` and `steps/test_spec_lint.py`.
- Add `unit/test_current_evidence.py` and `unit/test_pytest_runner.py` (new) for eligibility and provenance.
  Check data edits in both copies, JUnit totals, case signatures, phase failures and generated wrappers.
  Extend `integration/test_coverage_regions.py` and `integration/test_evidence_check.py` for lazy imports,
  separate module loads taking different branches and rejection of an earlier run's coverage for the same node.
- Update `unit/test_cli.py` so a failed mandatory test preserves prior bytes and blocks judgement, reuse,
  overrides and mutations. In `unit/test_reporter.py` and `unit/test_judge_entries.py` cover genuine
  version 3 migration with and without verified IDs, changed scenario ID, scope, model, schema and prompt
  misses, unchanged version 4 without Git, wording edits, reassignment, removal and older format controls.

## Runtime

### Read the project and check prerequisites

```mermaid
sequenceDiagram
  participant C as cli
  participant J as judge
  participant E as evidence
  participant F as specs
  participant R as reporter
  participant S as structural
  C->>C: main → _main
  alt check
    C->>C: _check
    C->>J: load_model
    break No configured judge
      C->>C: _say names EARNEST_JUDGE, exit 2 without SARIF
    end
    C->>E: input_version → _project_paths
    E->>E: _verify_link checks the spec directories
    E->>F: main_paths for the input digest
    E->>E: _input with fixtures=True filters the walk, then add main paths
    E->>E: _verify_link checks linked inputs before hashing paths and contents
  else lint
    C->>C: _lint
  end
  C->>C: _read
  C->>F: read → main_paths and _read_file → _requirement
  F-->>C: Items with ordered scenario IDs and steps
  C->>C: adapters.scan
  C->>R: read_record → _record
  opt Record version 3 or 4
    R->>R: _object checks slots and their requirement entries
  end
  break Unsupported newer version or invalid record
    C->>C: _say reports RecordError, exit 2 without a write
  end
  C->>C: build_index
  C->>S: traced and check
  opt lint only
    C->>E: keys with record version and judge slot
    opt Held evidence and available tool
      E->>E: _recorded_code
      E->>J: compatible and change.matches_scenario_ids
      E->>E: key for valid recorded regions and current tests
    end
    C->>E: evidenced from traced levels and matching passed entries
    C->>R: sarif and summary
    Note over C,R: Stale evidence leaves the requirement traced. Lint executes no tests and writes no files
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
  C->>E: required_cases
  E->>S: needs
  E->>E: _test_tags
  C->>M: attempt_binding for the root and input version
  C->>M: discover with required cases, binding and version
  M->>E: _copy → _project_paths
  M->>E: verify_inputs → input_version on the copy
  break Copy differs
    C->>C: _say reports EvidenceError, exit 2
  end
  M->>M: _project_options
  M->>P: run with private coverage configuration and output paths
  P->>E: _process
  E->>T: pytest with observer, pytest-cov and private xunit1 output with an empty class prefix
  loop Each reported phase
    T->>P: pytest_runtest_logreport records binding, node, source location, phase and outcome
  end
  alt Pytest reports no tests
    P-->>M: Empty RunnerResult
  else Completed pytest run
    P->>P: read_outcomes → _phase checks the binding
    P->>P: _collected_files
    P->>E: junit_suite reads one suite with or without a wrapper
    P->>P: Check file paths and event totals, including teardown skips
    P->>P: _expected_cases checks source locations and builds outcome tags from bound phases
    P->>P: mangle_test_address and bin_xml_escape give xunit1 class and case names
    P->>P: Compare signature counts, then retain both reported and node paths
    break Invalid suite, totals, source location or case signature
      C->>C: _say reports EvidenceError, exit 2 before coverage export
    end
    P->>E: test_name for each failed phase
    break Failed phases disagree with the pytest exit status
      C->>C: _say reports EvidenceError, exit 2 before coverage export
    end
    P->>E: _run exports coverage JSON with contexts
    P->>P: read_contexts → _contexts → _context checks the binding
    P-->>M: RunnerResult with phases, file coverage, original failures and test paths
  end
  break Runner failure or unusable phase or coverage report
    C->>C: _say reports EvidenceError, exit 2
  end
  M->>E: verify_inputs on the copy after pytest
  break Copy changed during measurement
    C->>C: _say identifies changed inputs, exit 2 without a write
  end
  M->>M: _read_regions → _hits by full node ID before exclusions
  M->>E: _input with fixtures=False checks the resolved project-relative path
  loop Eligible files excluding reported test sources, node paths and test helpers
    M->>M: _logical_ends checks reported statements against the source
    break Reported statement beyond the last source statement
      C->>C: _say reports EvidenceError, exit 2 without a write
    end
    M->>M: _statement_line maps physical hits to executed statements
    M->>E: test_name for grouping only, keep hits per full node
    opt Linked cases hit executed statements in this file
      M->>M: _import_statements → _import_lines finds module and class statements
      M->>M: Intersect executed statements across observed load contexts
      M->>M: _regions adds shared statements to each linked group and merges consecutive statements
    end
  end
  M-->>C: Measurement with measured index, phases, hits and failures
  C->>E: validate → verify_inputs on the project
  break Project changed
    C->>C: _say identifies changed inputs, exit 2 without a write
  end
  E->>E: test_name groups observed nodes, _unmet checks each full node
  E-->>C: Validation with blocked, findings and empty
  C->>S: measured locates validation.empty and marks affected requirements untraced
  break validation.blocked
    C->>R: sarif and summary with lint and located measurement findings
    Note over C,R: Exit 1 with trace levels only, no verdicts, mutation claim or write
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
  participant D as judge.change
  participant S as specs
  participant E as evidence
  participant R as reporter
  C->>J: judge
  J->>S: head
  J->>J: questions for traced requirements with a statement
  loop Each question pair
    J->>J: _plan → _parts and compatible
    J->>D: compare judge ID, prompt, text, scenario IDs and regions
  end
  J->>J: _old_texts for edits, legacy scenarios and possible HEAD matches
  opt Spec paths needed
    J->>S: items_at in one batch
    S-->>J: Items with ordered scenario IDs or unavailable
  end
  J->>J: overrides
  loop Each eligible requirement
    opt _Plan.needs_history
      J->>J: _item_at for the saved commit and path
    end
    J->>J: _in_full with the prior item or None
    opt _Plan.needs_history
      J->>D: text_digest and matches_scenario_ids if the prior item is identified
      alt Unverified history or changed legacy IDs on unchanged text
        Note over J,D: Require full judgement
      else Verified edited text
        J->>D: scenarios_reassigned
        alt Replaced IDs or intact steps moved between surviving IDs
          Note over J,D: Use full judgement and skip the wording question
        else Other edit
          J->>D: scenarios_removed
          opt More than removal or reordering of intact scenarios
            J->>J: Stub.change decides whether the obligation changed
          end
        end
      end
    end
    Note over J,D: keep_extensions requires no full judgement and no change to the scenario ID set
    loop Each question
      J->>J: fingerprint
      opt No standing override or fingerprint drift
        alt Full judgement or no saved verdict for this question
          J->>J: _settle → Stub.ask in full
        else Unchanged regions
          J->>J: _settle → _moved
        else Changed regions
          J->>J: _settle → _diffs and Stub.ask
        end
      end
      J->>J: observation for the judge or maintainer
    end
    J->>J: _commit and _saved, copy prior fields only when keep_extensions is true
  end
  break Judge cannot answer
    C->>C: _say reports JudgeError, exit 2 without a write
  end
  J-->>C: Findings, observations, levels and updated requirements
  C->>E: verify_inputs on the project
  break Late edit during judgement
    C->>C: _say identifies changed inputs, exit 2 without a write
  end
  C->>E: gather with original failures
  opt Passing original with eligible regions
    E->>E: _copy, _verified_key and _campaign per requirement
  end
  break Incomplete mutation campaign
    C->>C: _say reports EvidenceError, exit 2 without a write
  end
  C->>E: evidence_failed, entries, merged, keys and evidenced
  C->>C: Update judge and evidence slots in memory
  C->>E: verify_inputs on the project
  break Inputs differ after mutation checks
    C->>C: _say identifies changed inputs, exit 2 before writing
  end
  C->>R: write_record → canonical and Path.replace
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
| Prerequisites and lint | Command checks configuration and sets the exit status. The spec reader supplies the same main path rules to parsing and input binding. The scanner and index bind IDs. Structural checks locate missing kinds and unwanted links. Reporter validates the record version and object shapes. Evidence uses the judge's pure compatibility rules and rehashes recorded locations without asking a judge. |
| Current passes | Command orders one measurement. Coverage binds the attempt and attributes executed lines. Runner checks JUnit and exit status against bound phases and decodes coverage. Evidence owns the shared process and XML readers, checks inputs and sets `validation.blocked` for the whole run. Structural checks locate empty cases. Reporter retains unrelated diagnostics on a stop. |
| Eligible check | The spec reader retrieves prior items. The judge compares obligations and regions, applies overrides and records observations. Evidence checks linked mutation detection and input stability. Command distinguishes a completed negative result from an abort. Reporter owns replacement and the combined log. |

## Decisions

- Bind named cases from existing links before pytest. Observe phase outcomes via `pytest_runtest_logreport`.
  Leave discovery, collection and selection unchanged. Require one passing setup, call and teardown per
  required case. A missing, skipped, deselected or failed required case blocks the check. Optional skips
  are harmless. A green suite exit or matching event totals alone cannot prove an individual pass.
  Clear the private JUnit prefix so project reporting options cannot change the expected class names.
  Keep both failures when a call and its teardown fail. Derive failing test names from the bound phases.
- Check phase records and coverage contexts against the attempt. A fresh filename alone would admit stale
  data for the same node. Reject overlapping executed and missing lines. Record observed nodes before
  excluding tests, helpers and paths that fail `evidence._input`. Generated files under `build` or `dist`
  can exist in the copy but supply no production credit. Credit only hits on executed statements. Preserve
  full node IDs for these hits and combine statement lines by requirement only afterwards. Pooling first
  would hide an empty sibling.
- Share module and class statements only across requirements that exercised the file. A single lazy
  import can supply an executed constant or method declaration to both callers. If separate loads take
  different branches, share only statements common to every observed load context. Keep branch-specific
  hits and called function bodies with the cases that ran them. Sharing never creates a case hit.
- Stop the entire check on a mandatory failure. A blanket stop on every lint error would hide eligible
  findings. Missing links stay at the requirement, unmet cases at their tag and measured zeroes at the
  requirement with the test named. A mandatory stop gives zero judged and evidenced credit. A warm check
  still runs pytest and mutation checks. Count questions separately from observations.
- Both commands use `judge.compatible` for protocol checks. Version 4 requires explicit main scope, schema,
  prompt and a scenario ID list. Lint matches ordered IDs and rehashes safe recorded locations. Check also
  compares the configured judge, text and regions. Different ordered IDs on identical text require full
  judgement. Compatible unchanged version 4 entries can be reused without Git.
- For version 3, allow implicit main scope and its fixed historical schema only while that schema matches.
  Lint can show compatible history without reading Git. Before reusing a verdict with scenarios, check the
  requirement ID, path, text digest and scenario identities at the saved commit. Inferring IDs from today's
  text would hide renumbering. Unverified identity or a missing current key forces fresh judgement.
- Preserve [the existing text comparison](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d14).
  Replacing IDs or moving an intact body between surviving IDs whose steps changed requires full judgement,
  even when an unchanged scenario shares those steps or another edit changes the wording. Reordering or
  removing intact ID and step pairs alone preserves the obligation. Other edits keep the change question.
  Changed regions still require judgement.
- Retain the source version on read. Discard the incompatible judge and evidence slots of versions 1 and 2.
  Write version 4 by same-directory atomic replacement after the final input check. Rewriting on read would
  alter history during lint or an aborted check. Preserve evidence extensions only for the same valid key
  and result when replacing an entry. Use the same detection rule when writing and comparing the key.
  A surviving mutation remains a finding even when the completed check exits 1.

## Risks

A mismatched phase or coverage report, a timeout or an inconclusive mutation campaign leaves the prior assessment intact.
Keep private measurement reports outside the copied source and check both the copy and the project against the
original inputs. A changed input invalidates the run even when the verdicts agree. For the
[exit scenario](proposal.md#exit-scenario), compare assessment bytes and count pytest runs, offline
questions and mutation launches independently on cold, interrupted and repeated checks.
