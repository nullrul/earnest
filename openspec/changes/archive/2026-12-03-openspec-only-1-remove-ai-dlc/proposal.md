# Proposal

Part of [openspec-only-0-design](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design.md), as change 1 of its
[Change sequence](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design.md#change-sequence).

Depends on: none

## Why

earnest is moving to OpenSpec as its only method. Most of its code serves AI-DLC: stages, approvals, units and a plan
report. Removing that first leaves the next changes a small tool to work on.

## What Changes

- **BREAKING**: `earnest plan`, `earnest calibrate` and the options `--stage`, `--intent` and `--task` are removed.
  `earnest check`, with `--judge` and `--evidence`, is the whole tool.
- **BREAKING**: a finding has the level of its rule alone. It no longer carries a stage or a position, and its message no
  longer opens with one.
- **BREAKING**: the report and the assessment record lose their stage, intent, unit, approval, coverage-map and
  calibration parts. An older record is read without them.
- **BREAKING**: the rules that exist only for AI-DLC or calibration are removed: `unplanned`, `route-mismatch`,
  `out-of-task`, `impact-degraded`, `unbumped-change` and `judge-uncalibrated`.
- The scenarios, tests, fixtures, demo and skill pages of the removed parts are deleted.
- New specs and BDD scenarios carry IDs such as `earnest-req-1~1` from this change on.

## Who it is for

The repo maintainer, the coding agent and the CI pipeline, as the
[design change](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#who-it-is-for) defines them.

## Success criteria

This change is a removal and serves none of the design change's criteria by itself. It is done when the checks that stay
still give their results.

## Scope

- The removals above, with the code, tests and guidance that exist only for them.
- The `seeded-change` fixture, with its requirements in an ordinary `docs/` folder.
- The ID rule for specs in `openspec/config.yaml`, and the pytest hook that accepts ID tags on BDD scenarios.

## Future directions

The later changes of the sequence remove Git, read OpenSpec specs and check the new IDs. Until then earnest still reads
its requirements from any Markdown file, in the present form.

## Exit scenario

"Every seeded broken link is a finding at its file and line", in the capability `trace-check`. From `packages/earnest`:

```bash
uv run pytest tests/steps/test_trace_check.py -k every_seeded_broken_link
```

Specs approved (user, 2026-12-02)

## Capabilities

### New Capabilities

- `trace-check`: the findings of `earnest check` on the links between requirements, code and tests
- `judge-check`: the findings that `--judge` adds, and how overrides affect them
- `evidence-check`: the findings that `--evidence` adds, and how long evidence holds

### Modified Capabilities

None. `openspec/specs/` holds no capability yet.

## Impact

- **Code**: in `packages/earnest/src/earnest/`, `plan.py` is deleted, `impact.py` becomes `evidence.py` without its impact
  half, and `cli.py`, `reporter.py`, `structural.py`, `judge/` and `adapters/` lose the parts that served the plan and
  calibration.
- **Tests**: `stage_status`, `unit_status`, `task_change` and `calibration_gate` are deleted with their steps and fixtures.
- **Guidance**: `README.md`, `CLAUDE.md` and the `verify-earnest` skill drop the removed commands. The calibrate demo is deleted.
- **Users**: a script that calls a removed command or option, or reads a removed report field, has to change.
