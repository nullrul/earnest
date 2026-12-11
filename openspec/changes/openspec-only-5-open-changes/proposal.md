# Proposal

Part of [openspec-only-0-design](/openspec/changes/openspec-only-0-design/design.md), as change 5 of its
[Change sequence](/openspec/changes/openspec-only-0-design/design.md#change-sequence).

Depends on: openspec-only-4-lint-and-check

## Why

earnest reads only the main specs. A requirement that an open change adds or modifies goes unchecked until the change is
archived, and then its gaps all surface at once. A delta can also lose a requirement's ID or name a requirement that does
not exist, and OpenSpec archives some of these without a warning. After this change `earnest lint` and `earnest check`
read the specs as they will be once every open change is archived, and report these problems while the change is still
open.

## What Changes

- **BREAKING**: earnest lays the delta specs of every open change over the main specs, as OpenSpec's archive does, and runs
  every check on the result. A project with open changes can get new findings.
- Work that an unfinished change has yet to do is pending, not an error: a requirement it adds or modifies that lacks code
  or a test, and a tag that names a requirement it removes. A pending item is a finding of level `note`, rule
  `earnest/pending`, and the summary line counts pending items apart. Once every task is ticked, they are errors
  ([D4](/openspec/changes/openspec-only-0-design/design/architecture.md#d4)).
- A delta that names a requirement the main spec does not hold, adds one it already holds, or drops or changes the number
  of the ID it modifies is an error of `earnest lint`, because it needs the files only.
- IDs in delta specs get the checks that IDs in the main specs get.
- **BREAKING**: a main spec with no Requirements section, or an empty one, is an error.

## Who it is for

The repo maintainer, the coding agent and the CI pipeline, as the
[design change](/openspec/changes/openspec-only-0-design/proposal.md#who-it-is-for) defines them.

## Success criteria

This change serves these criteria of the design change, for open changes:
[SC2](/openspec/changes/openspec-only-0-design/proposal.md#sc2) and
[SC5](/openspec/changes/openspec-only-0-design/proposal.md#sc5).

## Scope

- The delta specs of every open change: added, modified, renamed and removed requirements, in the forms OpenSpec 2.2.0
  reads.
- The task list of every open change, read only to tell a finished change from an unfinished one.
- The Requirements section of every main spec.
- Pending as a finding level (`note`), in the SARIF log and in the summary. A pending item never fails the run.

## Future directions

Change 6 reads the tags in `.feature` files; a spec scenario with no BDD scenario becomes pending while its change is
unfinished, as this change does for code and tests. Change 7 gives the scenarios to the judge.

## Decisions for review

### Assumption: when a change is finished

A change is finished when its `tasks.md` holds at least one task box and every box is ticked. A change with no `tasks.md`,
or one with no task box, is unfinished, because it cannot show that its work is done.

### Where the rules live

The new rules live in a new capability, `open-changes`, which matches the feature file `open_changes` that the design
change names. The rule for the Requirements section joins the other rules about the form of a spec in `spec-lint`.

### Pending as an exception

[Open work of an unfinished change is pending](specs/open-changes/spec.md#requirement-open-work-of-an-unfinished-change-is-pending)
gives a pending note in place of the error that
[A requirement needs code and a unit test](/openspec/specs/spec-lint/spec.md#requirement-a-requirement-needs-code-and-a-unit-test)
and [Broken links are findings](/openspec/specs/trace-check/spec.md#requirement-broken-links-are-findings) would give.
Those keep their text, so this change does not modify them. ID errors and delta errors stay errors in an unfinished change.
[Requirements come from the main specs](/openspec/specs/spec-lint/spec.md#requirement-requirements-come-from-the-main-specs)
keeps its text as well: earnest still reads every main spec, and the new capability says how open changes are laid over
them.

### Order and forms

Each open change's deltas apply to the main specs in OpenSpec 2.2.0's order: renames, then removals, modifications and
additions. Open changes apply in order of their folder names. Two changes that name one requirement give no finding: how
changes depend on each other is planning work ([D16](/openspec/changes/openspec-only-0-design/design/architecture.md#d16)). A rename is written as a `FROM:`
line and a `TO:` line; a removal as a heading or a bullet with the heading. A heading matches when it is the same after
trimming, as in OpenSpec.

An open change is a folder directly under `openspec/changes/`, other than `archive` and folders whose name starts with a
dot.

### Deltas that archive would refuse or ignore

A modified or renamed requirement that the main spec does not hold, an added one that it already holds, and a modified or
renamed one in a capability with no main spec are errors. `openspec validate --strict` passes these, but `openspec archive`
refuses them. A removed requirement that the main spec does not hold is an error too, as the design change's
[findings table](/openspec/changes/openspec-only-0-design/design/architecture.md#findings-of-the-lint-step) says, although OpenSpec only warns and archives it:
the requirement the author meant to remove stays in place. These are findings of `earnest lint`, as the design change
([D3](/openspec/changes/openspec-only-0-design/design/architecture.md#d3)) says it reads files only.

### Findings that move on archive

The exit scenario compares findings by rule, level, ID and message. The file and line of a finding at a requirement move
from the delta to the main spec when the change is archived. Errors about a delta's own form cannot remain after
archiving, so the exit scenario uses a change that has none.

## Exit scenario

"Archiving a finished change leaves the findings the same", in the capability `open-changes`. From `packages/earnest`:

```bash
uv run pytest tests/steps/test_open_changes.py -k archiving_a_finished_change
```

## Capabilities

### New Capabilities

- `open-changes`: the deltas of open changes laid over the main specs, pending notes for unfinished work, and the errors
  for a delta that misses its requirement

### Modified Capabilities

- `spec-lint`: ID and statement checks cover the delta specs, and a main spec needs a Requirements section

## Impact

- **Code**: in `packages/earnest/src/earnest/`, `specs.py` reads delta specs and task lists, `structural.py` adds the delta
  checks, `reporter.py` adds the pending level and its summary count, and `cli.py` keeps failing the run only on errors.
- **Tests**: `open_changes.feature` (new) and `test_open_changes.py` (new), with fixtures that hold open changes, and new
  scenarios in `spec_lint.feature`.
- **Users**: open changes add findings, as pending items while they are unfinished. A main spec without requirements fails
  the run.
- **This repository**: the design change has no delta specs, so it adds no finding. The main specs of this repository each
  hold requirements.
