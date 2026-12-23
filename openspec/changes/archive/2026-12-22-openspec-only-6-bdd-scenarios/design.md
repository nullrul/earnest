# Match each scenario to its executed case

## Maps to

Use the [scanner, index and ID checks](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#components)
for [one-to-one links](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#invariants).
The [existing modules](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/structure.md#module-boundaries)
retain the [runner and evidence boundary](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/structure.md#l5).
Only [the selected unfinished work](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d4)
can have pending links. This change adds the Python execution of BDD scenarios within the approved layout.

## Structure

Run `earnest lint` or `earnest check` at the project root. Add `--change NAME` to preview one change.
Use an offline judge for verification. Paths in the table start at `packages/earnest/src/earnest/`.

| Operation | Home | Input | Output | Boundary |
| --- | --- | --- | --- | --- |
| `scan` | `adapters/__init__.py`, `adapters/gherkin.py` (new) | Project files, including untagged features | Located headings, raw tags and expected examples on `Source` | Read files within the existing walk |
| `build_index`, `Index.pairing` (new) | `index.py` | Effective items, scope and scanned sources | Unique pairs and unresolved claims with locations | Memory |
| `check`, `_bdd_links` (new), `traced`, `measured` | `structural.py` | Index and any empty measurements | Repairs, levels and pending notes | Memory |
| `_read`, `_requirements`, `_lint`, `_check` | `cli.py` | Selected scope, links, history and outcomes | Eligibility, preview and exit | Order existing commands and report only valid links |
| `required_cases`, `validate` | `evidence.py` | Required kinds, static pairings, run and input version | Obligations before a run, then eligibility or failures | Read the current inventory |
| `run`, `pytest_bdd_before_scenario`, `pytest_bdd_before_step`, `pytest_bdd_after_step`, `pytest_bdd_after_scenario` (hooks new) | `pytest_runner.py` | Disposable project and fresh binding | Existing phase and context results plus bound BDD executions | Run pytest once, write and validate private results |
| `discover`, `_bdd_nodes`, `_read_regions` | `coverage.py` | Obligations, executions and exact node contexts | Per-case `Measurement`, implementation regions and ownership | Original lines from the checked copy |
| `gather`, `_campaign`, `_check_campaign`, `key`, `keys` | `evidence.py` | Verified nodes, regions and saved inputs | Per-owner mutation results and compatible evidence keys | Separate temporary copy per campaign, file-only lint comparison |

Under `packages/earnest/tests/` edit the matching `features/*.feature` and `steps/test_*.py` pairs for
`spec_lint`, `open_changes`, `trace_check`, `evidence_check`, `judge_check` and `current_evidence`.
Add `bdd_evidence` and `bdd_mutations` feature and step pairs, `bdd_support.py` for explicit project bindings,
`unit/test_bdd_links.py`, `unit/test_bdd_runner.py` and `integration/test_bdd_evidence.py`.
Extend `open_changes_support.py`, the `broken-links` and `seeded-change` fixtures, adapter, link, preview,
judge, CLI and evidence controls. Preserve original source lines, overrides and negative controls.
Add `fixtures/seeded-change/tests/test_lockout_bdd.py` and `fixtures/broken-links/tests/sessions.feature`.
Update `README.md`, `CLAUDE.md` and `.claude/skills/verify-earnest/{SKILL,features/check,features/judge}.md`
with the actual binding inventory and offline examples.
Keep the [existing scope and record format](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#assessment-record).

## Runtime

### Resolve and locate links

[earnest-scn-1](specs/trace-check/spec.md#scenario-every-seeded-broken-link-is-a-finding-at-its-file-and-line),
[earnest-scn-2](specs/trace-check/spec.md#scenario-an-error-level-finding-fails-the-check),
[earnest-scn-92](specs/trace-check/spec.md#scenario-two-checks-of-an-unchanged-repository-write-the-same-sarif-log),
[earnest-scn-93](specs/trace-check/spec.md#scenario-each-requirement-lands-at-exactly-one-trace-level),
[earnest-scn-4](specs/judge-check/spec.md#scenario-earnest-lint-asks-no-model-even-when-a-judge-is-set),
[earnest-scn-77](specs/open-changes/spec.md#scenario-only-the-named-change-joins-the-main-specs),
[earnest-scn-79](specs/open-changes/spec.md#scenario-a-bad-selector-cannot-fall-back-to-main),
[earnest-scn-80](specs/open-changes/spec.md#scenario-an-explicit-selection-needs-a-readable-delta),
[earnest-scn-86](specs/open-changes/spec.md#scenario-pending-notes-leave-unrelated-gaps-visible),
[earnest-scn-87](specs/open-changes/spec.md#scenario-the-final-tick-restores-ordinary-link-errors),
[earnest-scn-103](specs/open-changes/spec.md#scenario-an-unfinished-addition-needs-its-missing-bdd-link-before-judgement),
[earnest-scn-105](specs/spec-lint/spec.md#scenario-every-spec-scenario-and-bdd-scenario-without-its-match-is-a-finding),
[earnest-scn-106](specs/spec-lint/spec.md#scenario-duplicate-and-ambiguous-scenario-claims-cannot-establish-a-match),
[earnest-scn-107](specs/spec-lint/spec.md#scenario-a-malformed-tag-or-a-mismatched-title-or-project-breaks-the-link),
[earnest-scn-108](specs/spec-lint/spec.md#scenario-equal-titles-in-different-capabilities-match-by-id).

A selection that cannot be read fails before the scan. Both commands keep the same run scope.

```mermaid
sequenceDiagram
  participant C as cli
  participant R as specs
  participant A as adapters
  participant I as index
  participant S as structural
  participant O as reporter
  C->>C: _main parses selector once, rejects invalid flags
  alt lint
    C->>C: _lint(root, change)
  else check
    C->>C: _check(root, change) loads judge.load_model or exits 2
    C->>C: evidence.input_version(root, scope)
  end
  C->>C: _read(root, change)
  C->>R: read(root, change) or stop for invalid selection
  C->>A: scan(root)
  A->>A: gherkin.scan(path, text)
  C->>I: build_index(specs, sources)
  C->>O: read_record for the same scope
  C->>S: traced(index), check(index)
  S->>I: Index.pairing
  S->>S: _bdd_links(index)
  alt lint
    C->>C: _lint reads compatible evidence only
  else invalid or empty selection
    C->>C: _check stops before measurement
  else check with requirements
    C->>C: _check requires current evidence
  end
  C->>C: _report, _requirements for a preview
  C->>O: sarif, summary
```

### Require fresh executable evidence

[earnest-scn-54](specs/evidence-check/spec.md#scenario-missing-mandatory-evidence-blocks-both-fresh-and-cached-judgement),
[earnest-scn-55](specs/evidence-check/spec.md#scenario-a-passing-unit-test-cannot-excuse-a-missing-integration-pass),
[earnest-scn-56](specs/evidence-check/spec.md#scenario-a-passing-result-requires-matching-measurements),
[earnest-scn-57](specs/evidence-check/spec.md#scenario-an-edit-during-measurement-invalidates-the-run),
[earnest-scn-58](specs/evidence-check/spec.md#scenario-two-pytest-cases-share-a-line-and-take-separate-branches),
[earnest-scn-63](specs/evidence-check/spec.md#scenario-an-absent-required-link-blocks-the-entire-check),
[earnest-scn-100](specs/evidence-check/spec.md#scenario-fresh-bdd-evidence-precedes-both-judgement-and-verdict-reuse),
[earnest-scn-101](specs/evidence-check/spec.md#scenario-bdd-coverage-cannot-replace-required-tests-or-excuse-an-empty-measurement),
[earnest-scn-102](specs/evidence-check/spec.md#scenario-each-scenario-outline-example-requires-its-own-passing-measurement),
[earnest-scn-88](specs/open-changes/spec.md#scenario-a-pending-required-link-blocks-fresh-and-saved-verdicts),
[earnest-scn-103](specs/open-changes/spec.md#scenario-an-unfinished-addition-needs-its-missing-bdd-link-before-judgement),
[earnest-scn-105](specs/spec-lint/spec.md#scenario-every-spec-scenario-and-bdd-scenario-without-its-match-is-a-finding).

Read each result against the expected example row. An input or report error aborts the run.

```mermaid
sequenceDiagram
  participant C as cli
  participant E as evidence
  participant V as coverage
  participant R as pytest_runner
  participant P as pytest
  C->>E: required_cases(root, index)
  C->>V: attempt_binding(root, version, scope)
  C->>V: discover(root, index, required, binding=binding, version=version)
  V->>E: verify_inputs(copy, version, index.scope)
  V->>R: run(copy, options, binding)
  R->>P: pytest on original code in copy
  loop each BDD execution
    P->>R: pytest_bdd_before_scenario
    P->>R: pytest_bdd_before_step records the source even on a skip
    P->>R: pytest_bdd_after_step for each success
    P->>R: pytest_bdd_after_scenario
  end
  P->>R: pytest_runtest_logreport per phase
  R-->>V: RunnerResult including bound executions
  V->>E: verify_inputs(copy, version, index.scope)
  V->>V: _bdd_nodes(required, result) splits complete bindings from unfinished attempts
  V->>V: _read_regions(copy, result, nodes, bdd_nodes)
  V-->>C: Measurement with hits, complete BDD nodes on measured.index and separate diagnostics
  C->>E: validate(root, version, required, measured, scope)
  C->>C: structural.measured(index, levels, empty)
  alt mandatory evidence unavailable
    C->>C: _report(blocked=True)
  else every required case passes with production hits
    C->>C: continue to judgement
  end
```

### Choose questions and apply overrides

[earnest-scn-3](specs/judge-check/spec.md#scenario-against-the-stub-model-the-judge-check-reports-its-findings),
[earnest-scn-94](specs/judge-check/spec.md#scenario-a-not-satisfied-verdict-is-a-warning-with-the-judges-reasoning-and-location),
[earnest-scn-8](specs/judge-check/spec.md#scenario-an-override-whose-code-has-changed-is-reported-and-both-verdicts-show),
[earnest-scn-9](specs/judge-check/spec.md#scenario-an-override-holds-when-its-code-only-moves-within-the-file),
[earnest-scn-95](specs/judge-check/spec.md#scenario-the-judged-percentage-counts-the-requirements-whose-every-question-is-satisfied-or-overridden),
[earnest-scn-96](specs/judge-check/spec.md#scenario-an-override-is-the-observation-of-record-and-the-judge-is-not-asked-its-question),
[earnest-scn-39](specs/judge-check/spec.md#scenario-a-reworded-requirement-keeps-its-verdict-and-a-requirement-whose-demand-changed-is-judged-again),
[earnest-scn-41](specs/judge-check/spec.md#scenario-a-requirement-whose-scenario-changed-gets-the-change-question-first),
[earnest-scn-67](specs/judge-check/spec.md#scenario-removing-a-scenario-and-its-linked-test-changes-the-judgement-inputs),
[earnest-scn-78](specs/open-changes/spec.md#scenario-a-first-addition-works-without-main-specs),
[earnest-scn-89](specs/open-changes/spec.md#scenario-only-the-unchanged-repeat-reuses-the-selected-verdicts),
[earnest-scn-90](specs/open-changes/spec.md#scenario-a-tag-left-by-a-removal-gives-the-removed-requirement-no-credit),
[earnest-scn-91](specs/open-changes/spec.md#scenario-preview-distinguishes-a-new-scenario-title-from-a-removed-scenario),
[earnest-scn-100](specs/evidence-check/spec.md#scenario-fresh-bdd-evidence-precedes-both-judgement-and-verdict-reuse),
[earnest-scn-104](specs/open-changes/spec.md#scenario-a-removed-scenario-leaves-a-pending-tag-without-excusing-unrelated-errors).

```mermaid
sequenceDiagram
  participant C as cli
  participant J as judge
  participant M as model
  C->>J: judge(measured index, levels, model, root, record)
  J->>J: _plan, _old_texts, overrides, _in_full
  alt verified removal alone
    J->>J: scenarios_removed skips change question
  else verified text needs comparison
    J->>M: change on old and current obligations
  end
  J->>J: exclude matching overrides from needed
  J->>J: _verdicts calls _settle only on needed questions
  alt compatible unchanged regions
    J->>J: retain valid saved verdicts without asking
  else measured branch lost, tagged test removed or other unresolved questions
    J->>M: ask (stub) or verdicts (installed CLI)
    M-->>J: answers with current citations
  end
  J-->>C: observations, findings and levels
  C->>C: evidence.verify_inputs(root, version, scope) or abort with exit 2
```

### Check detection and save evidence

[earnest-scn-6](specs/evidence-check/spec.md#scenario-against-the-stub-model-the-evidence-check-reports-a-surviving-mutant-in-code-its-tagged-test-executes),
[earnest-scn-44](specs/evidence-check/spec.md#scenario-the-code-that-a-requirements-tests-run-is-judged-and-broken),
[earnest-scn-45](specs/evidence-check/spec.md#scenario-an-inconclusive-mutation-run-cannot-establish-test-detection),
[earnest-scn-48](specs/evidence-check/spec.md#scenario-one-requirement-cannot-borrow-another-tests-mutation-detection),
[earnest-scn-64](specs/evidence-check/spec.md#scenario-a-late-edit-prevents-assessment-replacement),
[earnest-scn-97](specs/evidence-check/spec.md#scenario-a-linked-bdd-case-detects-a-mutation-on-its-own-branch),
[earnest-scn-98](specs/evidence-check/spec.md#scenario-an-unrelated-bdd-case-cannot-supply-mutation-detection),
[earnest-scn-99](specs/evidence-check/spec.md#scenario-each-requirement-lands-at-exactly-one-trace-level-with-three-percentages),
[earnest-scn-104](specs/open-changes/spec.md#scenario-a-removed-scenario-leaves-a-pending-tag-without-excusing-unrelated-errors).

```mermaid
sequenceDiagram
  participant C as cli
  participant E as evidence
  participant O as reporter
  C->>E: gather(root, index, judged.levels, failing=measured.failing)
  loop each eligible requirement
    E->>E: key with feature and binding inputs
    E->>E: _campaign_nodes selects ordinary groups and exact BDD nodes
    E->>E: _campaign with this owner's selection
    E->>E: _check_campaign confirms exact BDD nodes before grouping ordinary results
  end
  alt incomplete results or changed inputs
    E-->>C: EvidenceError, preserve assessment
  else complete results
    C->>E: evidence_failed, entries, merged, keys, evidenced
    C->>E: verify_inputs(root, version, scope) or abort with exit 2
    C->>O: write_record only after verification
    C->>C: _report with one level per requirement
  end
```

### Read previous evidence without running tests

[earnest-scn-7](specs/evidence-check/spec.md#scenario-an-edit-under-an-evidenced-requirement-drops-it-below-evidenced-until-the-evidence-check-reruns),
[earnest-scn-47](specs/evidence-check/spec.md#scenario-results-that-lack-proof-of-test-detection-cannot-raise-the-evidence-level),
[earnest-scn-4](specs/judge-check/spec.md#scenario-earnest-lint-asks-no-model-even-when-a-judge-is-set),
[earnest-scn-92](specs/trace-check/spec.md#scenario-two-checks-of-an-unchanged-repository-write-the-same-sarif-log).

```mermaid
sequenceDiagram
  participant C as cli
  participant E as evidence
  C->>E: keys(root, index, record.evidence, recorded=record.judge, version=record.version)
  E->>E: key using recorded locations and current files
  C->>E: evidenced(levels, held, current, judged=False)
  C->>C: _report on the matching history only
```

## Layer review

Approved (Astra under owner delegation, 2026-12-22)

| Path | Layers and responsibility |
| --- | --- |
| Resolve links | Readers preserve occurrences. Index checks multiplicity and title. Structural checks choose repairs, levels and pending status. CLI attaches preview links and reporter sorts findings. |
| Require fresh evidence | Evidence expands obligations before results. Runner binds public hook events to the checked copy. Coverage assigns individual hits. Evidence rejects missing, unsuccessful or empty measurements. CLI stops the whole run on a mandatory gap. |
| Choose questions | Judge compares inputs, applies overrides and validates answers. CLI guards the next operation against concurrent edits. |
| Check detection | Evidence isolates each owner's tests and rejects incomplete results. Reporter replaces only the selected scope after the final check. |
| Read history | Evidence recomputes file fingerprints and levels. CLI emits a read-only report. |

## Decisions

- Scan English Scenario, Example, Outline and Template headings before the source mark filter.
  Keep repeated direct tags and their line numbers. Ignore unrelated tags, comments, doc strings,
  table contents and tags on other constructs as sources of scenario claims. Use the existing ID grammar.
  Count raw spec and feature occurrences before choosing a match. Equal titles alone prove nothing.
- Require the same trimmed title and one unique scenario ID. Locate missing links on spec headings,
  bad claims at their tags and title mismatches or absent tags at feature headings.
  Keep ID errors on malformed spec blocks. A malformed or conflicting claim cannot become pending.
  Show a valid BDD tag under its parent in preview with `kind: bdd`, `scenarioId`, path and line.
  A removed-only pending tag has no current obligation.
- Use [public pytest-bdd hooks](https://pytest-bdd.readthedocs.io/en/8.1.0/#hooks) when the project
  runs its bindings in Earnest's pytest environment. The dev group supplies pytest-bdd 8.1.0 here.
  A target project needs that plugin in the same environment. Without it, check must fail before judgement.
  Add no dependency. Keep the existing test selection.
  Match each expected row by project-relative feature path, heading line, ID and rendered title and steps.
  Require one completed execution with all steps successful and its own full node ID, passed phases and
  [individual production hits](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d17).
  Keep feature row locations and per-node hits available for verification. Record the step's source before
  it runs so that a skipped or failing helper also stays out of production coverage. Only completed steps count.
  Include the file registering the scenario and its underlying callback, including an imported binding.
  Follow explicit `__wrapped__` metadata or one captured callable in a Python closure. Reject ambiguous
  chains, cycles and sources outside the project. Exclude the framework's own generated wrapper and
  no-op from the recorded project files. Use the same rule for registration via `scenarios()`.
  A failed input check before or after execution exits 2 and preserves history.
- Keep static pairs out of judged test regions. On the measured `Index` retain the owner, expected scenario
  and example, full pytest node, feature, binding and step paths for each matched execution. `validate`
  checks this join before `gather` selects nodes by owner. Keep the executable source paths and their
  fingerprints in the owner's detection key. Lint requires the same pairings and recomputes fingerprints
  within the current project inventory. Absent or incompatible binding evidence earns no saved credit.
- Give the [judge](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d8) measured code and
  tagged test regions. Keep [reused verdicts](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d14)
  separate from mutation history. Include the owner's exact executed BDD nodes in its mutation campaign,
  preserve example suffixes and confirm actual selection. Bind detection credit to linked features,
  executable bindings and step sources as well as existing code and tagged regions. Never read arbitrary
  paths from saved results.

## Risks

- An outline has one static match and one obligation per row. Indistinguishable renderings, missing examples,
  unavailable hooks or an ambiguous execution cannot supply evidence. Never guess from run order.
- A step can fail before an event exists. Report the unmet expected case in that situation. Treat
  inconsistent private reports as runner errors. Neither case permits judgement or an assessment write.
- Changes to shared binding files can invalidate several owners' detection history. Prefer a fresh
  measurement over stale credit. Check unchanged repeats, edited steps and removed scenarios separately.
