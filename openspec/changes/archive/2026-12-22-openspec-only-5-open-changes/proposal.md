# Proposal

Depends on: openspec-only-9-code-from-coverage, openspec-only-10-current-evidence

## Why

A maintainer needs to see which requirements and tests a proposed change affects before archiving it.
Checking only the main specs misses new obligations. Combining unrelated proposals can hide a missing
target or credit the wrong tests.

## What Changes

- From the project root, use `earnest lint --change <name>` (new) or `earnest check --change <name>` (new)
  to apply one open change to the main specs in memory. Both commands default to the main specs alone.
  A selected addition works before the first main spec exists. Other open changes and archived deltas
  contribute only to [ID allocation](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d11).
- Match the capability path and exact trimmed heading. Apply paired `FROM:` and `TO:` renames, removals
  by heading or list item, modifications and additions in that order. Modify a renamed requirement by
  its new heading. Preserve stable IDs and unaffected blocks. Removed requirements leave the selection.
- Reject repeated or invalid selections with a diagnostic and a nonzero exit. Locate missing targets,
  conflicting edits, lost or invalid IDs and malformed scenarios at their file and line.
- Only an explicit unticked task in the selected change's `tasks.md` permits
  [pending links](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d4) on affected work.
  Count these SARIF notes separately. ID and delta errors remain errors. A missing task list, a list
  without checkboxes or a fully ticked list gets the usual checks.
- Keep lint read-only. Pending notes supply no evidence. Missing or failing
  [mandatory evidence](/openspec/specs/evidence-check/spec.md#requirement-every-required-case-passes-with-current-evidence)
  stops check with a nonzero exit before judgement, verdict reuse or mutation. A compatible unchanged
  repeat measures the tests again and reuses valid verdicts without a judge call.

## Who it is for

The [repo maintainer, coding agent and CI pipeline](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#who-it-is-for)
defined in `openspec-only-0-design`.

## Success criteria

This change serves [SC2](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#sc2) for selection and archive parity,
[SC5](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#sc5) for ID diagnostics,
[SC6](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#sc6) for missing inputs and
[SC14](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#sc14) for current evidence and verdict reuse.

## Scope

With neither main specs nor an open change, both commands explain what is missing and exit 2.
In a proposal-only project, lint can report zero requirements. An invalid selection always fails.
An empty scope cannot certify completion. Previewing a scenario removal leaves OpenSpec's archive
checks in force.

## Future directions

The [build sequence](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design.md#change-sequence) assigns BDD links
to change 6, lost coverage to change 12 and independent completion checks to change 14.

## Exit scenario

Specs approved (Astra under owner delegation, 2026-12-22)

[Archiving a finished change leaves the findings the same](specs/open-changes/spec.md#scenario-archiving-a-finished-change-leaves-the-findings-the-same) in `open-changes`.
Run from the repository root.

```bash
uv run --project packages/earnest pytest packages/earnest/tests/steps/test_open_changes.py -k archiving_a_finished_change_leaves_the_findings_the_same
```

Expect one passing scenario and pytest exit 0. In a disposable project, run both commands with the
finished change selected. Archive it with the pinned OpenSpec CLI, keep code and tests unchanged and
repeat against main. For each command, compare every finding's rule, level, ID and message, the summary
counts and the exit code. They stay the same. Locations for changed blocks move into the main specs.

## Capabilities

### New Capabilities

- `open-changes` resolves one selected change, reports conflicts and limits pending notes to affected links.

### Modified Capabilities

- `spec-lint` checks IDs, statements, scenarios and required links across the effective specs.

## Impact

Both commands use the same requirements and report findings at the original main or delta locations.
The preview leaves spec files untouched. Verification uses disposable projects and an offline judge.
