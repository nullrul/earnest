# Check one open change

## Maps to

The [spec reader and resolver](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#components)
apply [one selected change](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d16).
The [existing modules](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/structure.md#module-boundaries)
use the resulting index for [lint](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#data-flow-one-lint-run)
and [check](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#data-flow-one-check-run).
The [proposal](proposal.md#scope) keeps BDD matching, lost coverage and completion in later changes.
The selected report and assessment below extend the existing formats within those boundaries.

## Structure

From the folder containing `openspec/`, run `earnest lint` or `earnest check` for main.
Use `earnest lint --change first` or `earnest check --change first` (new) for one preview.
Keep the [judge selector](/openspec/specs/judge-check/spec.md#requirement-live-requests-require-the-existing-claude-code-subscription-login).
Use an offline stub for verification. Module paths start at `packages/earnest/src/earnest/`.

| Operation | Home | Input | Output | Reads or writes |
| --- | --- | --- | --- | --- |
| `_main`, `_read`, `_lint`, `_check` | `cli.py` | Arguments and working directory | Scope, report and exit code | Coordinate reads, check only writes an assessment |
| `read`, `_read_file`, `change_paths` (new), `_delta` (new), `items_at` | `specs.py` | Root and optional change name, or commit and trusted spec paths | Selected paths, located `Specs` or prior items | Read specs and selected tasks, Git only for prior text |
| `resolve` (new) | `changes.py` (new) | One capability's ordered main bundles and edits | `Resolved` (new) with effective bundles, affected and removed IDs and problems | Memory only |
| `build_index` | `index.py` | Effective items, problems, scope and scanned sources | `Index` with tag resolutions and scope | Memory only |
| `check`, `_links`, `_gaps`, `traced`, `measured` | `structural.py` | Index and any empty measurements | Findings and trace levels | Memory only |
| `input_version`, `verify_inputs`, `_project_paths`, `_copy` | `evidence.py` | Root, scope and expected input version when verifying | Current inventory digest, checked copy or error | Read originals or disposable files, write only the copy |
| `attempt_binding`, `discover` | `coverage.py` | Fresh attempt, root, scoped index and input version | Bound measurement | Verify the disposable inputs around the existing run |
| `validate`, `key`, `keys`, `merged` | `evidence.py` | Required cases, measurements, scoped index and history | Eligibility and compatible mutation keys | Read current files and observations |
| `judge`, `_plan`, `compatible`, `_old_texts` | `judge/__init__.py` | Measured index, model and scope's record | Verdicts, observations and entries | Read regions and prior text, ask only unresolved questions |
| `read_record`, `write_record`, `sarif`, `summary` | `reporter.py` | Scope and assessment or completed results | Active `Record` view or report | Read or atomically replace `.earnest/assessment.json`, render output |

Under `packages/earnest/tests/` add `features/open_changes.feature`, `steps/test_open_changes.py` and
`open_changes_support.py` (new) for disposable projects. Add `unit/test_changes.py`, `unit/test_open_specs.py`
and `unit/test_change_scope.py` (new) for resolution, parsing and history. Extend the rule table check in
`unit/test_reporter.py` and archive checks in `integration/test_openspec_cli.py`. Exercise command boundaries in
`integration/test_open_changes.py` (new). Keep existing `features/spec_lint.feature` scenarios. Update `/README.md` and
`/CLAUDE.md` with both command examples, pending behavior, diagnostics and scoped history.

## Runtime

### Select the input

- [earnest-scn-18](specs/spec-lint/spec.md#scenario-a-folder-without-specs-or-changes-cannot-be-checked) A folder without specs or changes cannot be checked.
- [earnest-scn-79](specs/open-changes/spec.md#scenario-a-bad-selector-cannot-fall-back-to-main) A bad selector cannot fall back to main.
- [earnest-scn-80](specs/open-changes/spec.md#scenario-an-explicit-selection-needs-a-readable-delta) An explicit selection needs a readable delta.

```mermaid
sequenceDiagram
  participant C as cli
  participant S as specs
  C->>C: main → _main parses at most one --change
  alt check
    C->>C: _check → judge.load_model → evidence.input_version for the requested scope
    C->>S: evidence._project_paths → change_paths for a selection
  else lint
    C->>C: _lint
  end
  C->>S: _read → read with optional name
  S->>S: main_paths, _walk and change_paths for a selection
  break No project, invalid name, no operations or unreadable input
    S-->>C: SpecsError or OSError
    C->>C: _say with offending input, exit 2
  end
  S-->>C: Specs for main or the resolved change
```

Reject repeated options at argument parsing. Match one exact visible directory name under `openspec/changes/`.
Reject blank names, paths, `archive`, unknown names and links escaping the selection. Require at least one
selected `specs/<capability>/spec.md` and at least one real operation in **each** such file. A fenced example
alone supplies none, even beside a valid delta. A malformed operation with a source line follows the error
path below. Never substitute main for a bad selection.

### Apply located edits

- [earnest-scn-81](specs/open-changes/spec.md#scenario-a-nested-capability-receives-all-four-operations) A nested capability receives all four operations.
- [earnest-scn-83](specs/open-changes/spec.md#scenario-a-missing-target-never-matches-a-similar-heading) A missing target never matches a similar heading.
- [earnest-scn-84](specs/open-changes/spec.md#scenario-conflicting-edits-and-incomplete-renames-are-errors) Conflicting edits and incomplete renames are errors.
- [earnest-scn-85](specs/open-changes/spec.md#scenario-an-unfinished-edit-cannot-lose-an-id-or-hide-a-malformed-scenario) An unfinished edit cannot lose an ID or hide a malformed scenario.
- [earnest-scn-91](specs/open-changes/spec.md#scenario-preview-distinguishes-a-new-scenario-title-from-a-removed-scenario) Preview distinguishes a new scenario title from a removed scenario.

```mermaid
sequenceDiagram
  participant S as specs
  participant D as changes
  S->>S: _tokens → _next_free, _project
  S->>S: _read_file for main, _delta for the selected files
  loop Each selected capability path
    S->>D: resolve with main bundles or an empty sequence and located edits
    D->>D: Check duplicates and conflicts, then rename → remove → modify → add
    D-->>S: Resolved with original locations and any problems
  end
  S->>S: Check ID ownership against main and across all resolved capabilities
  S->>S: Keep unaffected capabilities and flatten surviving bundles into Specs
```

- Match the whole relative capability path, including nested directories. Keep main parsing intact.
  Other proposals and archived deltas contribute only to [allocation](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d11).
  Prefer the main project name, then the selected IDs when starting from an addition.
- Ignore fenced examples and front matter without renumbering lines. Combine repeated level-two sections
  case-insensitively in file order within each operation. Trim headings and strip closing hashes.
  Pair uppercase `FROM:` then `TO:` in one section, each naming a `### Requirement:` heading with optional
  bullet and backticks. Remove by heading or by a `-`, `+` or `*` list item containing that heading, optionally backticked.
- Each `Edit` (new) carries operation, exact heading, path, one-based line and any destination with its line
  or replacement `Bundle` (new). A bundle holds the `Block`, requirement and scenario `Item` values, original
  text and local diagnostics together. Keep statement, ordered steps, IDs, needs and overrides from one body.
- Match names exactly. Fold case and collapse spaces only to diagnose near misses or block a destination
  colliding with a sibling. Allow a case-only rename of the source itself. Rename in place, keeping the main
  body location. Remove whole bundles. Modify in place by the new name. Append additions in order.
  Reject duplicate operations, conflicting targets, unpaired directives, missing targets and ambiguous matches.
  A missing rename source fails at `FROM:` even when the destination exists. An identical addition or
  modification keeps the existing bundle, location and link severity. Neither makes a gap pending.
- Preserve the original requirement ID and retained scenario IDs. Match surviving titles to detect lost or
  swapped IDs and recognize retitled scenarios by stable ID. A removed scenario leaves no steps behind.
  For a lost ID, identify the original to restore at the offending line. Flag malformed scenario headings
  directly. Carry invalid scope separately from ordinary lint errors.
- After resolution, `specs.read` compares all effective IDs with main and with each other by kind and number.
  Preserve the original capability and requirement identity through a rename. A scenario also retains its
  parent requirement ID. An edit that duplicates or reassigns an ID, including an addition that reuses a
  requirement or scenario ID retired by this selection, invalidates the scope at the offending delta line.
  Check before crediting history or running tests. Leave unrelated pre-existing lint errors on their usual path.

### Link and report

- [earnest-scn-12](specs/spec-lint/spec.md#scenario-a-project-whose-specs-code-and-tests-agree-has-no-findings) A project whose specs, code and tests agree has no findings.
- [earnest-scn-13](specs/spec-lint/spec.md#scenario-every-broken-id-and-every-gap-in-the-main-specs-is-a-finding-at-its-file-and-line) Every broken ID and every gap in the main specs is a finding at its file and line.
- [earnest-scn-14](specs/spec-lint/spec.md#scenario-the-finding-for-a-missing-id-gives-the-id-to-write) The finding for a missing ID gives the ID to write.
- [earnest-scn-15](specs/spec-lint/spec.md#scenario-a-needs-line-sets-what-a-requirement-needs) A Needs line sets what a requirement needs.
- [earnest-scn-17](specs/spec-lint/spec.md#scenario-a-requirement-without-a-statement-or-a-scenario-is-a-finding) A requirement without a statement or a scenario is a finding.
- [earnest-scn-19](specs/spec-lint/spec.md#scenario-one-open-change-is-enough-for-the-check-to-run) One open change is enough for the check to run.
- [earnest-scn-87](specs/open-changes/spec.md#scenario-the-final-tick-restores-ordinary-link-errors) The final tick restores ordinary link errors.

```mermaid
sequenceDiagram
  participant C as cli
  participant I as index
  participant T as structural
  participant R as reporter
  C->>C: _read → adapters.scan
  C->>I: build_index
  C->>R: read_record for this scope
  C->>T: traced and check → _links and _gaps
  alt Invalid scope or zero requirements
    C->>R: sarif and summary without history credit
  else Valid lint
    C->>C: evidence.keys → evidence.evidenced
    C->>R: sarif and summary
  else Valid nonempty check
    C->>C: Continue _check with the same index
  end
```

Carry `scope` (`main` or `change:<name>`), affected and removed IDs, unfinished and invalid flags from
`Specs` into `Index`. A malformed or conflicting edit invalidates the scope and produces `earnest/delta` (new) with subject, location and fix.
Keep existing ID rules where applicable. Invalid scope returns 1 before measurement, reuse, mutation or
write. An ordinary lint error still allows [other eligible findings](/openspec/specs/judge-check/spec.md#requirement-earnest-check-runs-the-lint-step-the-judge-and-the-evidence).
For a proposal-only default or a valid final removal, report zero requirements. With no errors lint exits 0
and check explains the empty scope and exits 2. A missing project exits 2 without SARIF.

Only a real unchecked task item outside fences in the selected `tasks.md` permits `earnest/pending` (new),
a note for a missing required link on an addition or modification or a tag naming an exact removed requirement.
A pure rename leaves prior gaps unchanged. Missing, boxless and completed lists remain strict.
When nonzero, give the pending count as an integer in `runs[0].properties.pending` and separately as
`pending: N` on stderr. Keep ordinary main output unchanged.
Both selected commands add `scope` and ordered `requirements` to `runs[0].properties`, including an empty
array after the final removal. Each entry has `id`, `heading`, ordered `scenarioIds` and resolved `tests`
with `kind`, tag `path` and one-based `line`. Broken links remain located results.

### Require fresh evidence

- [earnest-scn-46](specs/spec-lint/spec.md#scenario-a-tagged-test-with-no-production-hits-leaves-a-gap-at-the-requirement) A tagged test with no production hits leaves a gap at the requirement.
- [earnest-scn-62](specs/spec-lint/spec.md#scenario-a-passing-sibling-cannot-hide-an-empty-production-measurement) A passing sibling cannot hide an empty production measurement.
- [earnest-scn-77](specs/open-changes/spec.md#scenario-only-the-named-change-joins-the-main-specs) Only the named change joins the main specs.
- [earnest-scn-86](specs/open-changes/spec.md#scenario-pending-notes-leave-unrelated-gaps-visible) Pending notes leave unrelated gaps visible.
- [earnest-scn-88](specs/open-changes/spec.md#scenario-a-pending-required-link-blocks-fresh-and-saved-verdicts) A pending required link blocks fresh and saved verdicts.

```mermaid
sequenceDiagram
  participant C as cli
  participant E as evidence
  participant V as coverage
  C->>E: required_cases for the effective index
  C->>V: attempt_binding with scope
  C->>V: discover with the scoped index and original version
  V->>E: _copy and verify_inputs for the selected scope
  V->>V: Existing measurement
  V->>E: verify_inputs in the copy again
  C->>E: validate → verify_inputs in the original with the same scope
  C->>C: structural.measured for empty cases
  break Missing required link or invalid mandatory evidence
    C->>C: reporter.sarif and reporter.summary, exit 1
  end
  C->>C: Continue _check with the measured index
```

Pass one canonical `scope` string, default `main`, from the command through `input_version`,
`validate` and every `verify_inputs` call. Require `Index.scope` to match and use it in the disposable
run. Keep the digest separate from the scope in `attempt_binding`. For both inventory and copying,
`_project_paths` unions the existing paths with `specs.change_paths` for the validated selection only.
Re-enumerate the relative paths of every selected delta and the optional `tasks.md` on **each** snapshot.
Hash sorted paths and contents, including these exact inputs under `build/` or `reports/`. Keep the
general exclusions and link safeguards intact. Reject an unsafe or unreadable input. Adding, deleting
or editing a selected input in either tree must stop the check without replacing the assessment.

Preserve the [mandatory evidence rule](/openspec/specs/evidence-check/spec.md#requirement-every-required-case-passes-with-current-evidence)
independently of finding severity. A missing mandatory link blocks all verdicts, including saved ones.
Report its structural finding once. A leftover tag cannot credit a removed requirement or block a surviving
one merely because the tag is pending. No change to pytest discovery or case selection.

### Judge and save the active scope

- [earnest-scn-78](specs/open-changes/spec.md#scenario-a-first-addition-works-without-main-specs) A first addition works without main specs.
- [earnest-scn-89](specs/open-changes/spec.md#scenario-only-the-unchanged-repeat-reuses-the-selected-verdicts) Only the unchanged repeat reuses the selected verdicts.
- [earnest-scn-90](specs/open-changes/spec.md#scenario-a-tag-left-by-a-removal-gives-the-removed-requirement-no-credit) A tag left by a removal gives the removed requirement no credit.

```mermaid
sequenceDiagram
  participant C as cli
  participant J as judge
  participant S as specs
  participant E as evidence
  C->>J: judge → questions → _plan → compatible and compare
  J->>S: head and items_at for _old_texts as needed
  J->>J: _in_full → _verdicts → _settle per required question
  J-->>C: Judgement with current observations and scoped entries
  C->>E: verify_inputs for scope → gather → evidence_failed → entries
  C->>E: merged → keys → evidenced → verify_inputs for scope
  C->>C: reporter.write_record → reporter.sarif and reporter.summary
```

- For edited text, use one Git batch on trusted paths derived from the current capability and selection.
  Read prior main bodies or selected `ADDED` and `MODIFIED` bodies through the same parser. Verify a unique
  ID, scenario IDs and digest before [comparison](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d14).
  Unavailable or ambiguous prior text needed for comparison requires full judgement. Never take a spec path from the record.
- Keep the [version 4 record](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#assessment-record)
  with top-level `judge` and `evidence` for main. Add `changeScopes` (new) only for selected runs, keyed by
  `change:<name>`, each value holding its own `judge` and `evidence` maps. Validate the map, names, slots and
  entry shapes before selecting a view. A missing view starts empty. Preserve siblings and compatible extensions.
- On a selected-first version 3 migration, preserve main history with `mainVersion: 3` (new) until the next
  successful main check rewrites it. Reject incompatible version markers. Legacy implicit and raw keys apply
  only to main. Require matching scope on each version 4 judge entry and each selected evidence key, including
  lint. Keep main evidence keys unchanged. Only a completed check replaces the record atomically.

### Compare with archive

- [earnest-scn-82](specs/open-changes/spec.md#scenario-archiving-a-finished-change-leaves-the-findings-the-same) Archiving a finished change leaves the findings the same.

```mermaid
sequenceDiagram
  participant F as Disposable fixture
  participant C as cli
  participant O as test_openspec_cli
  F->>C: main for lint and check with --change
  F->>O: ask → binary for strict validation and archive --yes --json
  O-->>F: Dated archive, four operation counts and no warnings
  F->>C: main for lint and check against archived main specs
  F->>F: Compare findings, counts, identities, locations and exits
```

Run the [exit scenario](proposal.md#exit-scenario) without prior history. Retain one tested sibling, rename
and modify another with its scenario title intact, remove a whole requirement and add one missing its test.
For each command require one identical rule, level, observation subject and message, matching counts and
exit 1. Check the exact moved path and line, surviving links and active IDs against the reader on main.

## Layer review

Approved (Astra under owner delegation, 2026-12-22)

| Runtime path | Layers and their work |
| --- | --- |
| Selection | Command validates arguments and orders work. Reader bounds paths and explains unavailable inputs. |
| Edits | Reader preserves syntax and origins. Pure resolver handles one capability. Reader checks identity across the whole selection. |
| Reporting | Scanner supplies tags. Index resolves links. Structural checks set severity. Reporter renders results. Command chooses the exit. |
| Measurement | Command binds scope. Coverage observes execution. Evidence verifies both inventories and decides eligibility. Structural checks locate empty measurements. |
| Judgement | Reader supplies prior text. Judge verifies it, decides reuse and validates answers. Evidence checks mutations. Reporter isolates history and commits a whole assessment. |
| Archive | The fixture alone calls pinned OpenSpec. It compares real CLI outputs across the move. |

## Decisions

- Resolve bundles in memory. Rendering a temporary merged spec would lose source lines and make lint write files.
- Keep one active view per scope. One shared slot would evict main on a preview and let identical edits borrow verdicts.
- Keep pending as a separate rule. Lowering all gap or orphan levels would hide unrelated errors.

## Risks

- OpenSpec 2.2.0 can warn on an absent removal or tolerate an already-applied rename. Earnest rejects
  both missing targets because the source identity cannot be verified. A scenario deletion or title edit
  can be previewed even when OpenSpec refuses archive. Preserve strict archive checks.
- Prove scope isolation with identical changes A, B and repeat B. Count three fresh measurements, two full
  question pairs and zero repeat questions. Check main and A remain reusable. Exercise wrong-scope keys,
  interrupted migration and unchanged assessment bytes on mandatory failure. A clean preview cannot certify completion.
