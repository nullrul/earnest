# Proposal

Depends on: openspec-only-2-no-git, openspec-only-6-bdd-scenarios, openspec-only-9-code-from-coverage

## Why

This repository describes itself in OpenSpec, but nothing runs `earnest lint` on it. A broken ID or a deleted test
stays unnoticed until someone runs the command by hand.

## What Changes

- `make lint-specs` (new) runs `earnest lint` on this repository. `make lint` includes it.
- A pre-commit hook runs it on every commit, also on one that only deletes files.
- A CI job runs it on every push and pull request.
- While a change is open, the target lints the main specs with that change applied. The tests of a change name IDs that
  reach the main specs only on archive, so linting main alone would fail every build change until then.
- The README, the agent guidance and the `verify-earnest` skill describe the command.

## Who it is for

The [repo maintainer, coding agent and CI pipeline](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#who-it-is-for)
in `openspec-only-0-design`.

## Success criteria

[SC10](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#sc10) asks for the command in Make, pre-commit and CI, a
passing repository and a failing broken copy. The copies break what
[SC5](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#sc5),
[SC8](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#sc8) and
[SC9](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#sc9) report.

## Scope

- The existing `earnest lint`, on this repository. The Python package stays as it is.
- Files only: no test run, judge or Git history.

## Future directions

- Run `openspec validate --all --strict` in CI. It checks the form of the specs, such as the length of a requirement,
  which `earnest lint` leaves out.
- Run the lint from the editor hook.

## Exit scenario

Specs approved (Claude under owner delegation, 2026-12-22)

[`earnest lint` passes on this repository and fails on a copy with a broken ID](specs/self-lint/spec.md#scenario-earnest-lint-passes-on-this-repository-and-fails-on-a-copy-with-a-broken-id)
in `self-lint`. From the repository root, run the scenario in `test_self_lint.py` (new):

```bash
uv run --project packages/earnest pytest packages/earnest/tests/steps/test_self_lint.py -k passes_on_this_repository_and_fails_on_a_copy_with_a_broken_id
```

Expect pytest exit 0 and one passing scenario.

## Capabilities

### New Capabilities

- `self-lint` keeps this repository's own specs and tests linked.

## Impact

`make lint`, each commit and the CI job `lint-python` take about a second longer and fail on a broken link. No
dependency is added.
