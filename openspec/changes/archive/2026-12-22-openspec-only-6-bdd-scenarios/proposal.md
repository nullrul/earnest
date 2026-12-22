# Proposal

Depends on: openspec-only-5-open-changes

## Why

A project can have green unit tests while a scenario in its OpenSpec specification has no
executable example. An example can also point to a retired scenario. The maintainer needs
to find both mistakes before trusting a test result.

## What Changes

- `earnest lint` and `earnest check` pair every effective spec scenario with one BDD scenario
  in a project `.feature` file. Require one matching stable scenario ID and the same title.
  Report each missing, ambiguous or incorrect link with its file, line and repair.
- Keep the [authoring exception](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d4) specific to unfinished work
  in the selected change. A pending link cannot supply evidence.
- Keep lint read-only. Check requires a fresh passing execution of each paired case, including
  each example in an outline. Credit the lines the case executes to the parent requirement.
  Unit and integration obligations still apply independently.
- Include the paired cases when checking mutations in their requirement's code. Keep the
  [judge's test evidence](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d8) tied to the tagged unit and
  integration tests. A feature file on its own cannot establish behavior.

## Who it is for

The [repo maintainer, coding agent and CI pipeline](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#who-it-is-for)
in `openspec-only-0-design`.

## Success criteria

This change serves [SC8](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#sc8) for unknown IDs, [SC9](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#sc9) for links in both directions,
[SC12](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#sc12) for per-test attribution in Python and [SC14](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#sc14) for mandatory evidence.

## Scope

Use the project root and the same main or selected scope as both commands. Check BDD links
even in a file with no tags. Bind pytest-bdd execution to the exact scenario, and require
current individual measurements before judgement, reuse or mutation. Retain the six existing
behavior cases that lack IDs and give each its own spec counterpart.

## Future directions

The [build sequence](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design.md#change-sequence) assigns Jest coverage to change 11,
lost coverage to change 12, completion to change 14 and repository-wide lint hooks to change 8.

## Exit scenario

Specs approved (Astra under owner delegation, 2026-12-22)

[Every spec scenario and BDD scenario without its match is a finding](specs/spec-lint/spec.md#scenario-every-spec-scenario-and-bdd-scenario-without-its-match-is-a-finding) in `spec-lint`.
Run from the repository root.

```bash
uv run --project packages/earnest pytest packages/earnest/tests/steps/test_spec_lint.py -k every_spec_scenario_and_bdd_scenario_without_its_match_is_a_finding
```

Expect one passing scenario and pytest exit 0. Both commands return 1 in the disposable project. Each report locates the unpaired spec scenario, an orphan BDD tag and a scenario
in a completely untagged file. Lint leaves the project unchanged and runs no tests or judge. The missing link blocks judgement.

## Capabilities

### Modified Capabilities

- `spec-lint` matches scenario IDs and titles in both directions.
- `trace-check` reports broken links and deterministic trace levels.
- `open-changes` limits pending scenario links to the affected work.
- `evidence-check` requires measured BDD passes and includes their lines and mutation results.
- `judge-check` distinguishes changes to spec scenarios from edits to judged tests.

## Impact

Projects need matching BDD scenarios and executable bindings. Existing tests keep their
unit and integration roles. Verification uses isolated Python fixtures and offline judges.
The project guidance and the fixtures that demonstrate the commands change with them.
