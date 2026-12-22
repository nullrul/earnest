# Check one open change

## 1. Behaviour

Work under `packages/earnest/`. Use disposable projects, both commands through `cli.main` and a recording
offline judge for check. Keep all [nine main scenarios](specs/spec-lint/spec.md#modified-requirements)
and add the [fifteen preview scenarios](specs/open-changes/spec.md#added-requirements).

- [ ] 1.1 Behaviour — Match the main scenarios by title and ID to eight cases in `tests/features/spec_lint.feature`
  and the passing sibling case in `tests/features/current_evidence.feature`. Run these controls and record their results.
- [ ] 1.2 Behaviour — Write `tests/features/open_changes.feature` (new). Compare all fifteen titles, tags and
  expected outcomes with the delta. Check that each scenario ID occurs once.
- [ ] 1.3 Behaviour — Build `tests/open_changes_support.py` (new) with isolated inputs and counters for
  measurements, judge calls, observations and mutations. Verify a passing main run and read-only lint.
- [ ] 1.4 Behaviour — Bind [selection](specs/open-changes/spec.md#requirement-both-commands-select-one-open-change-by-name)
  in `tests/steps/test_open_changes.py` (new). Check main alone, one addition without main, invalid selectors,
  unreadable deltas and a valid final removal against both reports and exits.
- [ ] 1.5 Behaviour — Bind the [four operations and archive](specs/open-changes/spec.md#requirement-the-preview-applies-edits-in-openspec-order).
  Check nested paths, original and revised judge inputs, surviving links and exact locations before and after archive.
- [ ] 1.6 Behaviour — Bind [invalid edits](specs/open-changes/spec.md#requirement-invalid-edits-fail-at-their-source).
  Check the offending line, original ID to restore and nonzero exit. Accept a case-only rename of the source.
- [ ] 1.7 Behaviour — Bind [pending links](specs/open-changes/spec.md#requirement-pending-links-are-limited-to-unfinished-work).
  Check two notes beside two ordinary errors and the return to strict links on the final tick.
- [ ] 1.8 Behaviour — Bind [selected evidence](specs/open-changes/spec.md#requirement-judgement-requires-current-evidence-for-the-selected-scope).
  Check mandatory stops with and without history, reuse counts, surviving credit after removal and the exact
  IDs and steps sent after a scenario title edit or removal.
- [ ] 1.9 Behaviour — Before production edits run the [exit command](proposal.md#exit-scenario) and all fifteen
  new cases. Record commands, output and exits. Confirm the expected failures expose missing preview behaviour
  and resolve any fixture, step or tool errors first.

## 2. Implementation

Write the focused tests below before editing production files. Use the [planned modules](design.md#structure).
Keep dependencies, test discovery and case selection unchanged.

- [ ] 2.1 Unit — In `tests/unit/test_open_specs.py` (new), check exact visible names, bounded paths, a real
  operation in each delta and only unfenced unchecked tasks in the selected list. Reject escaping links.
- [ ] 2.2 Unit — In the same file check repeated sections, front matter, fences, closing hashes, paired
  directives and heading or list removals. Assert source lines and next IDs across main, proposals and archive.
- [ ] 2.3 Unit — In `tests/unit/test_changes.py` (new), check rename, remove, modify by new heading and add
  in that order. Assert positions, body origins and unaffected IDs for identical edits and pure renames.
- [ ] 2.4 Unit — Check missing or ambiguous targets, split renames, duplicates, incompatible edits and
  sibling collisions in the resolver. Require a located problem even when the rename destination exists.
- [ ] 2.5 Unit — Test retained, lost and swapped IDs, malformed scenarios and retitled or removed scenarios.
  Reject reassignment across capabilities or parents and reuse of IDs retired by this selection at the delta line.
- [ ] 2.6 Unit — In `tests/unit/test_change_scope.py` (new), check index scope, affected and removed IDs,
  pending eligibility and trace levels. Pure renames, identical edits and unrelated gaps keep their severity.
- [ ] 2.7 Unit — Extend `tests/unit/test_reporter.py` for `earnest/delta` and `earnest/pending` (new).
  Check their rule definitions, levels and separate pending count against [the report](design.md#link-and-report).
- [ ] 2.8 Unit — Test the [record schema](design.md#judge-and-save-the-active-scope) in the scope tests.
  Reject malformed names, slots, entries and version markers. Check empty views, preserved siblings and
  extensions, and no credit for wrong-scope verdicts or mutation keys even during lint.
- [ ] 2.9 Unit — Start with version 3 and write a selected scope first. Check that main retains its legacy
  history until a successful main check. Interrupt replacement and verify the original bytes survive.
- [ ] 2.10 Unit — Check prior main, added and modified text through one Git batch on trusted paths. Require
  unique matching IDs, scenario IDs and digest for comparison. Missing or ambiguous history requires full judgement.
- [ ] 2.11 Unit — Check [attempt binding](design.md#require-fresh-evidence) with matching inputs and a different
  scope. Reject a mismatched index or measurement even when the digest matches.
- [ ] 2.12 Integration — In `tests/integration/test_open_changes.py` (new), exercise both commands without Git.
  Check exit 2 for unavailable inputs, exit 1 for invalid edits, and lint 0 versus check 2 for a valid empty
  scope without errors. Verify no measurement, history credit or write on invalid or empty scope.
  On an unfinished addition, omit the requirement ID and duplicate a main scenario ID. Require both
  located errors, the next free ID in the fix and nonzero exits. For a separate finished addition
  without SHALL or MUST, require the statement error at the added heading and nonzero exits.
- [ ] 2.13 Integration — Check selected SARIF for `scope`, ordered `requirements`, `id`, `heading`,
  `scenarioIds` and resolved `tests` with kind, tag path and one-based line. Compare pending counts with stderr. Verify main output stays compatible and lint leaves files and counters untouched.
- [ ] 2.14 Integration — Add, edit or omit selected deltas and task files in disposable originals and copies,
  including under `build/` and `reports/`. Require a freshness failure and unchanged assessment on each mismatch.
- [ ] 2.15 Integration — Check a missing required link, a failed case and a passing case with no production
  hits against fresh and saved verdicts. Require exit 1, one finding per gap and no judgement, reuse, mutation
  or write. Check that a pending tag for a removed requirement still permits a valid sibling.
- [ ] 2.16 Integration — Check identical changes A, B and repeat B. Require three measurements, two full
  question pairs and both saved observations with zero new calls on repeat. Use the existing offline
  Claude Code process fixture through `cli.main` with a distinct configured ID. Count status checks
  and requests separately. Expect one of each on A and B, none on repeat, and two observations on
  every run. Verify main and A remain reusable.
- [ ] 2.17 Integration — Extend `tests/integration/test_openspec_cli.py` with [the pinned archive comparison](design.md#compare-with-archive).
  Strictly validate the disposable project and check the dated archive, four operation counts and no warnings.
  Keep a scenario removal preview separate from the archive accepted by OpenSpec.
- [ ] 2.18 Parse [selected inputs](design.md#select-the-input) and located edits in `src/earnest/specs.py`.
  Run the reader cases and verify main remains the default and other changes contribute only to ID allocation.
- [ ] 2.19 Implement pure per-capability resolution in `src/earnest/changes.py` (new). Run the ordering,
  origin and conflict cases and check that inputs remain unchanged.
- [ ] 2.20 Assemble effective specs in `specs.py`. Recheck ID ownership, restored IDs and surviving steps
  across nested capabilities against the [edit rules](design.md#apply-located-edits).
- [ ] 2.21 Carry scope and edit state through `index.py` to `structural.py`. Check that only eligible missing
  links become notes and that a pending link confers no trace credit.
- [ ] 2.22 Render selected requirements, resolved links, errors and pending counts in `reporter.py`.
  Check the rule table and compare selected and main reports.
- [ ] 2.23 Isolate version 4 `changeScopes` (new) in `reporter.py`. Preserve main's top-level maps and
  `mainVersion: 3` (new) during selected-first migration. Recheck invalid records and atomic replacement.
- [ ] 2.24 Bind `coverage.py` measurements and `evidence.py` inventory checks to the same scope. Enumerate
  selected inputs afresh at every snapshot. Run the copy, freshness and wrong-scope controls.
- [ ] 2.25 Restrict mutation keys in `evidence.py` to the active scope. Check selected keys cannot supply
  main or sibling evidence and main keys remain compatible.
- [ ] 2.26 Read trusted prior text in `specs.py` and restrict `judge/__init__.py` to compatible scoped history.
  Verify comparison, full judgement and unchanged reuse with the offline recorder.
- [ ] 2.27 Wire `--change <name>` (new) into both commands in `cli.py`. Recheck selector errors, empty scope,
  read-only lint and valid first additions against the command tests.
- [ ] 2.28 Enforce mandatory evidence independently of severity before any verdict or mutation in `cli.py`.
  Rerun the stop and reuse cases and verify only a completed check replaces the active assessment.
- [ ] 2.29 Update [README.md](/README.md) and [CLAUDE.md](/CLAUDE.md) with root commands, diagnostics,
  pending limits and scoped history. Check examples against offline results and run `make lint-file` per document.
  Keep BDD matching, coverage loss and completion in their [scheduled changes](proposal.md#future-directions).

## 3. Definition of done

- [ ] 3.1 Run all 24 behaviour scenarios and the [exit command](proposal.md#exit-scenario) on the final diff.
  Show commands, output and exits. Compare rule, level, ID, message, counts, links and the moved file and line.
  Require both commands to exit 1 before and after archive and the exit scenario to pass with pytest exit 0.
- [ ] 3.2 Confirm the full suite, Python and documentation lint, type checks and package build pass in
  [normal CI](/.github/workflows/ci.yml) on the exact candidate. Run only focused checks locally.
- [ ] 3.3 Match each [main](specs/spec-lint/spec.md#modified-requirements) and
  [preview](specs/open-changes/spec.md#added-requirements) scenario by ID and title to a passing test.
  Verify a requirement-specific tagged unit test exercises each of the five new requirements.
- [ ] 3.4 Obtain independent defect and simplification reviews. Fix every finding and rerun the affected
  checks and final review on the corrected diff.
- [ ] 3.5 Run `openspec-verify-change` on the final diff and show the report. Resolve every critical issue
  and warning and verify unchecked items by hand. Compare implementation with the [linked designs](design.md#maps-to),
  [runtime paths](design.md#runtime) and [layer review](design.md#layer-review). Confirm no gaps or added
  pass-through layers remain.
- [ ] 3.6 Record recurring lessons or explicitly record none under the [project rules](/openspec/config.yaml).

## Scope paths

```json
[
  "openspec/changes/openspec-only-5-open-changes/.openspec.yaml",
  "openspec/changes/openspec-only-5-open-changes/proposal.md",
  "openspec/changes/openspec-only-5-open-changes/design.md",
  "openspec/changes/openspec-only-5-open-changes/tasks.md",
  "openspec/changes/openspec-only-5-open-changes/specs/open-changes/spec.md",
  "openspec/changes/openspec-only-5-open-changes/specs/spec-lint/spec.md",
  "packages/earnest/tests/features/open_changes.feature",
  "packages/earnest/tests/steps/test_open_changes.py",
  "packages/earnest/tests/open_changes_support.py",
  "packages/earnest/tests/unit/test_changes.py",
  "packages/earnest/tests/unit/test_open_specs.py",
  "packages/earnest/tests/unit/test_change_scope.py",
  "packages/earnest/tests/unit/test_reporter.py",
  "packages/earnest/tests/integration/test_openspec_cli.py",
  "packages/earnest/tests/integration/test_open_changes.py",
  "packages/earnest/src/earnest/cli.py",
  "packages/earnest/src/earnest/specs.py",
  "packages/earnest/src/earnest/changes.py",
  "packages/earnest/src/earnest/index.py",
  "packages/earnest/src/earnest/structural.py",
  "packages/earnest/src/earnest/evidence.py",
  "packages/earnest/src/earnest/coverage.py",
  "packages/earnest/src/earnest/judge/__init__.py",
  "packages/earnest/src/earnest/reporter.py",
  "README.md",
  "CLAUDE.md"
]
```
