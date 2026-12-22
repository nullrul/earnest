# Measure TypeScript with Jest

## Maps to

Use the [runner boundary](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/structure.md#l5),
[shared evidence rule](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#components)
and [original source regions](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d17).
Keep the existing [layers](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#layers).
The Node files below are private parts of the planned Jest runner. The TypeScript reader
still scans comments from files. It also locates ordinary test declarations for preflight.
Evidence and the Jest runner call each other: evidence starts runs and campaigns, and the
runner uses evidence's tag regions, bounded process, disposable copy and input check.

## Structure

Production paths start at `packages/earnest/src/earnest/`.

| Operation | Home | Input and decision | Output and effect |
| --- | --- | --- | --- |
| `scan` and the new `declarations` | `adapters/typescript.py` | Read comments and case positions outside literal text | Locations in original files |
| `_source`, `build_index` | `adapters/__init__.py`, `index.py` | Attach parsed positions to each tagged source | Static case inventory for preflight |
| `_test_tags`, `required_cases` | `evidence.py` | Join tags to declarations and each paired example | Independent obligations including absent cases |
| `discover`, `_bdd_nodes`, `_jest_regions` (new) | `coverage.py` | Match observations across runners and group by owner | Measured index, hits and incomplete cases |
| `run`, `campaign`, `identity` (new) | `jest_runner.py` (new) | Check package metadata, bind attempts, validate original and mutant runs | Case records, typed failures and per-owner results |
| `execute` (new) | `jest_bridge.cjs` (new) | Run serial Jest with an explicit project root and transform | Reconcile individual events and Jest results |
| `handleTestEvent`, `earnestScenario` (new) | `jest_environment.cjs` (new) | Observe test bodies and completed feature steps | Invocation and counter deltas per file in scratch space |
| `attribute` (new) | `jest_source.cjs` (new) | Check original locations, executed arms and operators | Individual hits, supporting context and mutation sites |
| `validate`, `gather`, `entries`, `keys` | `evidence.py` | Enforce mandatory passes and complete owner campaigns | Findings, evidence and compatible history |
| `_check`, `_lint` | `cli.py` | Order the gates and report the decision | SARIF and exit code, atomic history on a completed check |

Under `packages/earnest/tests/`, add `features/jest_coverage.feature`, `steps/test_jest_coverage.py`,
`jest_support.py`, `fixtures/jest-runtime/node.py`, `integration/test_jest_coverage.py`,
`unit/test_jest_runner.py` and `unit/test_jest_evidence.py` (all new).
Extend `unit/adapters/test_typescript.py`. Document the supported test forms and controls in
`README.md`. The [project toolchain](proposal.md#exit-scenario) stays outside the package.

### Runner exchange

Launch `node ABSOLUTE_BRIDGE REQUEST_JSON` (new) with the disposable tree as its working
directory. Supply the original project’s absolute `node_modules` to resolve the
[listed packages](proposal.md#exit-scenario). Verify the resolved versions against those
same project manifests, including before judgement and before saving. Copies exclude
installed dependencies. Lint reads the manifests without invoking Node.

| Record | Fields |
| --- | --- |
| Request | Fresh binding, project root, modules directory, supported packages, operator changes, tests, production paths, test files with their own `fit`, expected feature rows, exact selected nodes and optional mutation |
| Feature row | Relative path, scenario heading line, ID, example line, rendered title and ordered steps |
| Result | Matching binding and mutation, package versions, files that did not run, case records and original inventory |
| Case | Node name, original file, line, column, each line of its file that the registration went through, full title, result, phase, assertion status and message, hits, context and excluded arms per source, executed operator sites, loaded files, optional feature and completed steps |
| Mutation | Original path, line, column, old operator and replacement |

Write the result exclusively beside the request. Reject foreign keys, paths or cases.
Match declared registrations to parsed call locations and actual outcomes. Use one-based
lines and UTF-16 columns after removing an initial BOM and normalizing CRLF. Preserve
original positions through multiline calls and same-line declarations. Track definition
spans separately from a helper’s internal call site. Plain TypeScript in `.ts`, `.tsx`,
`.mts` and `.cts` keeps static support. Require an unambiguous supported transform to
execute any of them. Unsupported syntax or conflicting registrations produce exit 2.

## Runtime

### Read compatible history

[earnest-scn-7](specs/evidence-check/spec.md#scenario-an-edit-under-an-evidenced-requirement-drops-it-below-evidenced-until-the-evidence-check-reruns),
[earnest-scn-47](specs/evidence-check/spec.md#scenario-results-that-lack-proof-of-test-detection-cannot-raise-the-evidence-level),
[earnest-scn-135](specs/evidence-check/spec.md#scenario-a-changed-jest-binding-invalidates-its-saved-detection-evidence),
[earnest-scn-136](specs/evidence-check/spec.md#scenario-file-only-lint-recognizes-an-incompatible-jest-toolchain),
[earnest-scn-142](specs/evidence-check/spec.md#scenario-unavailable-jest-tooling-is-a-visible-failure).

Missing or incompatible sources leave the affected owner below evidenced. Lint launches no child.

```mermaid
sequenceDiagram
    participant C as cli
    participant A as adapters.typescript
    participant E as evidence
    participant J as jest_runner
    C->>C: _lint → _read
    C->>A: scan via adapters.scan
    C->>E: keys for the active history
    E->>E: _KeyInputs.key
    E->>J: identity from package files for affected owners
    C->>E: evidenced
    C->>C: _report
```

### Require current executions

[earnest-scn-54](specs/evidence-check/spec.md#scenario-missing-mandatory-evidence-blocks-both-fresh-and-cached-judgement),
[earnest-scn-55](specs/evidence-check/spec.md#scenario-a-passing-unit-test-cannot-excuse-a-missing-integration-pass),
[earnest-scn-56](specs/evidence-check/spec.md#scenario-a-passing-result-requires-matching-measurements),
[earnest-scn-57](specs/evidence-check/spec.md#scenario-an-edit-during-measurement-invalidates-the-run),
[earnest-scn-58](specs/evidence-check/spec.md#scenario-two-pytest-cases-share-a-line-and-take-separate-branches),
[earnest-scn-63](specs/evidence-check/spec.md#scenario-an-absent-required-link-blocks-the-entire-check),
[earnest-scn-100](specs/evidence-check/spec.md#scenario-fresh-bdd-evidence-precedes-both-judgement-and-verdict-reuse),
[earnest-scn-101](specs/evidence-check/spec.md#scenario-bdd-coverage-cannot-replace-required-tests-or-excuse-an-empty-measurement),
[earnest-scn-102](specs/evidence-check/spec.md#scenario-each-scenario-outline-example-requires-its-own-passing-measurement),
[earnest-scn-137](specs/evidence-check/spec.md#scenario-two-jest-cases-share-one-original-typescript-line-and-each-owns-only-its-branch),
[earnest-scn-138](specs/evidence-check/spec.md#scenario-a-wrong-typescript-result-stops-the-entire-check),
[earnest-scn-139](specs/evidence-check/spec.md#scenario-a-skipped-or-missing-jest-obligation-stays-mandatory),
[earnest-scn-140](specs/evidence-check/spec.md#scenario-every-jest-feature-example-needs-a-matching-execution),
[earnest-scn-141](specs/evidence-check/spec.md#scenario-an-aggregate-cannot-replace-an-individual-jest-measurement),
[earnest-scn-142](specs/evidence-check/spec.md#scenario-unavailable-jest-tooling-is-a-visible-failure),
[earnest-scn-143](specs/evidence-check/spec.md#scenario-unresolvable-jest-locations-cannot-supply-credit).

The supervisor’s existing plan uses the same obligations before launch. The run binds originals once per applicable runner. Recheck the versions before consuming their results.

```mermaid
sequenceDiagram
    participant C as cli
    participant E as evidence
    participant A as adapters.typescript
    participant M as coverage
    participant P as pytest_runner
    participant J as jest_runner
    participant B as Node bridge
    C->>C: _check → _read
    C->>A: declarations via adapters.scan
    C->>C: build_index and _expected
    C->>E: required_cases → _test_tags using indexed declarations
    C->>M: discover on bound inputs
    opt Python tests
        M->>P: run
    end
    opt Jest tests
        M->>J: run
        J->>B: execute in disposable copy
        B->>B: earnestScenario and handleTestEvent
        B->>B: attribute using original source
        B-->>J: registrations, results and measured locations
    end
    alt Tool, attribution or input error
        M-->>C: EvidenceError, exit 2
    else Current observations
        M->>M: _bdd_nodes, _read_regions and _jest_regions
        C->>E: validate
        alt Unmet case or empty measurement
            C->>C: _report with exit 1
        else All mandatory cases pass
            C->>C: continue to judgement
        end
    end
```

### Judge and challenge each owner

[earnest-scn-6](specs/evidence-check/spec.md#scenario-against-the-stub-model-the-evidence-check-reports-a-surviving-mutant-in-code-its-tagged-test-executes),
[earnest-scn-44](specs/evidence-check/spec.md#scenario-the-code-that-a-requirements-tests-run-is-judged-and-broken),
[earnest-scn-45](specs/evidence-check/spec.md#scenario-an-inconclusive-mutation-run-cannot-establish-test-detection),
[earnest-scn-48](specs/evidence-check/spec.md#scenario-one-requirement-cannot-borrow-another-tests-mutation-detection),
[earnest-scn-64](specs/evidence-check/spec.md#scenario-a-late-edit-prevents-assessment-replacement),
[earnest-scn-97](specs/evidence-check/spec.md#scenario-a-linked-bdd-case-detects-a-mutation-on-its-own-branch),
[earnest-scn-98](specs/evidence-check/spec.md#scenario-an-unrelated-bdd-case-cannot-supply-mutation-detection),
[earnest-scn-99](specs/evidence-check/spec.md#scenario-each-requirement-lands-at-exactly-one-trace-level-with-three-percentages),
[earnest-scn-132](specs/evidence-check/spec.md#scenario-only-the-owning-jest-cases-can-detect-a-typescript-mutation),
[earnest-scn-133](specs/evidence-check/spec.md#scenario-an-incomplete-typescript-campaign-cannot-establish-detection),
[earnest-scn-134](specs/evidence-check/spec.md#scenario-a-mixed-requirement-needs-every-relevant-campaign),
[earnest-scn-137](specs/evidence-check/spec.md#scenario-two-jest-cases-share-one-original-typescript-line-and-each-owns-only-its-branch).

A survivor produces a completed assessment and exit 1. An incomplete result takes precedence over any detection or miss and leaves the prior assessment intact.

```mermaid
sequenceDiagram
    participant C as cli
    participant M as judge
    participant E as evidence
    participant J as jest_runner
    participant B as Node bridge
    participant R as reporter
    C->>M: judge or reuse compatible verdicts
    C->>E: verify_inputs then gather
    loop Each owner with measured code
        opt Python targets
            E->>E: _campaign on the owner's Python nodes
        end
        opt TypeScript targets
            E->>J: campaign on eligible owner sites
            J->>B: run the owner's cases unchanged in a fresh copy
            B-->>J: every case passes alone
            J->>B: execute exact Jest cases on each changed copy
            B-->>J: assertion, hits and process outcome
        end
    end
    alt Incomplete campaign or changed inputs
        E-->>C: EvidenceError, exit 2
    else Complete
        C->>E: evidence_failed, entries, merged, keys and evidenced
        C->>E: verify_inputs
        C->>R: write_record
        C->>C: _report including misses
    end
```

## Layer review

Approved (Astra under owner delegation, 2026-12-22)

| Path | Layer crossings and purpose |
| --- | --- |
| History | Command selects the scope. Readers find real comments. Evidence checks current sources and installed manifests. Reporter shows only compatible levels. |
| Execution | Index determines owners. Evidence binds obligations. Each runner reconciles actual tool events. Coverage joins rendered examples and maps lines. Evidence decides which cases count. The command stops unmet work. |
| Detection | The judge compares the measured regions and tests. Evidence selects owners and combines complete campaigns. The Jest runner controls the copied process and checks each result. The reporter preserves history atomically. |

The Node process needs access to Jest’s actual lifecycle and Babel’s original coordinates.
Its environment observes calls, the source module reconciles locations, and the bridge
combines those observations with the final runner outcome. One gate decides mandatory evidence.

## Decisions

### Names and executions

- Preserve comment locations through nested templates, regular expressions, JSX and mixed
  line endings. Bind each direct `test` or `it` call in a tagged region to the original
  file, line and column. Keep these coordinates in a Jest-specific node name. Distinguish
  same titles in separate files. Reject ambiguous identities and unsupported dynamic test
  tables. A skipped, filtered or absent declaration supplies no pass. A test registered
  below a tag through another name or a helper has no declaration and stops the check. So
  does a test whose own place is in no tagged region but whose registration went through a
  tagged line. A `fit` that its file declares, or imports from anything but
  `@jest/globals`, is the code's own function and declares no test.
- A feature binding calls the supplied `earnestScenario` with its project-relative feature,
  stable scenario ID, example line and ordered pairs of rendered step text and inline
  callbacks. Match the independently rendered row including background steps. Register
  an ordinary serial test at the binding site. Await each callback and record completed steps
  separately from registration. Match ID, title and row, never registration order. An omitted
  step remains incomplete even if Jest accepts the wrapper. Keep tag obligations separate.
  Combine both runners' observations before resolving a unique example. A second claim,
  even an incomplete one, prevents a match. Keep the existing rejection of indistinguishable rows.
- Run the applicable originals once in the disposable tree. Resolve installed packages
  from the project. Exclude project Jest, Babel and Stryker settings from these controlled
  runs. Use fresh scratch reports, no transform cache, a bounded process group and no
  inherited judge variables. Bind each observation to the run, source and case. Reject
  duplicate, stale and inconsistent results. Preserve Python-only behavior.

### Locations and stimuli

- The [original-line exercise](proposal.md#exit-scenario) demonstrated serial body deltas.
  Read counters at body entry and exit, including assertion failures before teardown.
  Reconcile them with the final Jest outcome and distinguish hook failures.
  Reject retries, overlap, counter resets and missing measurements. Suite totals cannot
  establish a test hit. Exclude imports, setup, teardown, generated files and test helpers
  from individual hits. A measured empty body remains observable.
- Check original TypeScript paths and spans against the parsed source. Keep complete
  executed statements and supporting declarations for judgement. Mask untaken conditional
  arms even when both compile onto one JavaScript line. Keep context separate from actual
  hits and eligible sites. Preserve half-open token spans while resolving nested bodies and
  conditional or short-circuit arms. If a whole original line would expose both an executed
  and an excluded arm, stop with exit 2 before judgement, history or mutation.
- Inventory executed binary operations before testing results. Change `+` to `-` and
  vice versa, invert strict comparisons, tighten inclusive comparisons and swap equality
  with inequality. Bind each change to its original token and exact offset. This finite
  inventory lets the runner verify each expected result without an additional mutation
  engine or a suite-wide detection score. The sign test inverts `<` to
  `>=`. The shipping test tightens `>=` to `>`.
- Run only the owner’s linked cases for that language. Run them once without a change
  before the first one. A case that fails there depends on other tests, which leaves the
  campaign incomplete. Select cases by test file,
  line and column, then verify the observed identities. A failure counts only with a
  linked assertion on an exercised change. An assertion error counts only when its
  innermost project frame is a test file of the run or under a `test`, `tests`,
  `__tests__` or `__mocks__` folder. With no project frame, only a matcher error or a
  `rejects` or `doesNotReject` check counts. Every other one is a runtime error. A completed run that misses the change or no
  longer reaches it is a miss. A missing result or process error is inconclusive.
  Derive expected campaigns per owner and language from measured regions. Require
  exactly one result per expected site. Clear old credit for every reassessed owner.
  An independently empty inventory gives no detection by itself. Require all campaigns
  to complete, at least one linked detection overall and no surviving change.
- Recheck tool versions and input bytes before replacement. Extend the detection key
  only for a Jest owner with the relevant runners, installed package versions, rule
  revision, test locations and binding sources. Missing metadata invalidates only the
  affected owners. Lint reads the same metadata from files. Keep Python-only keys,
  assessment version 4, scope separation and judge reuse intact.

## Risks

The first supported path uses the Node environment and Babel TypeScript transform.
Unsupported forms must produce a diagnostic. Check multiline expressions, source offsets,
reversed order, shared operators, tool errors and mixed projects against real tools.
Bound the process during startup as well as execution. Keep protocol fixtures separate
from the actual integration run. No project settings or new Python or npm dependencies
are added to Earnest. Verify the three packaged Node files and the real Jest exit
separately from ordinary CI. There are no unresolved design choices.
