# Proposal

Depends on: openspec-only-14-local-completion

Part of [`openspec-only-0-design`](/openspec/changes/openspec-only-0-design/design.md#change-sequence).

## Why

A supervisor that dies leaves its remote worker running. After a restart it must not start a second worker, extend
the deadline or trust an accepted cancel request as proof that the worker stopped.

## What Changes

- Record a remote attempt before launch and send at most one start. After a restart, find the worker again.
- Keep the original deadline. Record the intent to cancel before sending it, and make repeats harmless.
- Confirm the ending with a status read from the control plane and keep it in a separate termination receipt.
- Add a controller for GitHub Actions runs that uses the installed `gh` login.
- Add a [draft of a live exercise](live-exercise/README.md) that the owner can approve later.

## Who it is for

The [repo maintainer, coding agent and CI pipeline](/openspec/changes/openspec-only-0-design/proposal.md#who-it-is-for)
in `openspec-only-0-design`.

## Success criteria

[SC14](/openspec/changes/openspec-only-0-design/proposal.md#sc14) keeps an unfinished run incomplete, and the
[production scope](/openspec/changes/openspec-only-0-design/proposal.md#scope) asks for separate verification of
remote supervision and cancellation.

## Scope

A Python API supervises one remote attempt: launch, find, deadline, cancellation and the confirmed ending. The
GitHub Actions controller covers a freshly dispatched run with one job. All proof in this change is offline, against
a stand-in for `gh` that runs as a separate process and keeps its state on disk.

[Local supervision](/openspec/specs/local-completion/spec.md) and the milestone workflow stay as they are.
A remote worker that finished earns no completion credit, because its outputs are not checked here.

## Future directions

- The [live exercise](live-exercise/README.md) on an authorized worker. This change is archived after it passes.
- Independent checks of a remote worker's outputs, so that a remote attempt can become Complete.

## Exit scenario

Specs approved (Claude under owner delegation, 2026-12-22)

[A restarted supervisor enforces the original deadline and confirms one cancellation](specs/remote-cancellation/spec.md#scenario-a-restarted-supervisor-enforces-the-original-deadline-and-confirms-one-cancellation)
in `remote-cancellation`. Run from the repository root.

```bash
uv run --project packages/earnest pytest packages/earnest/tests/steps/test_remote_cancellation.py -k a_restarted_supervisor_enforces_the_original_deadline_and_confirms_one_cancellation
```

Expect one passing scenario and pytest exit 0. This is the offline exit. The live exit is the exercise above.

## Capabilities

### New Capabilities

- `remote-cancellation` (new) enforces one deadline on a remote worker and confirms how it ended.

## Impact

Add `remote.py` and `github_actions.py` to the Python package, with tests, a `gh` stand-in and a README section.
No dependency, command, report or assessment format changes. Nothing is dispatched or cancelled on GitHub.
