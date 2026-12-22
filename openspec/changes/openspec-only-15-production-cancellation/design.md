# Confirm a remote cancellation

## Maps to

This change implements the authorized controller and the production part of
[independent completion](/openspec/changes/openspec-only-0-design/design/architecture.md#independent-completion).
It differs from the [module boundaries](/openspec/changes/openspec-only-0-design/design/structure.md#module-boundaries)
in one point: remote supervision gets its own `remote.py` and `github_actions.py`, and `supervisor.py` stays local.
The structure file names both.

## Structure

Paths are relative to `packages/earnest/src/earnest/`.

| Operation | Home | Input | Output | Reads or writes |
| --- | --- | --- | --- | --- |
| `supervise_remote` | `remote.py` (new) | `RemoteAttempt`, controller, records folder | `Termination` | Writes `plan.json`, then sends one start and watches |
| `resume_remote` | `remote.py` | Attempt folder, controller, optional `cancel` | `Termination` | Reads the plan, never starts, watches |
| `start`, `find`, `status`, `cancel` | `Controller` in `remote.py` | Correlation or run | Nothing, a run, or `Seen` | The control plane only |
| `GitHubActions` | `github_actions.py` (new) | Repository, workflow, ref, `gh` path | The four controller operations | Calls `gh api` on github.com |

`<records>/<run>/<attempt>/` holds one file per fact. Each is replaced atomically and synced to disk before the next step.

| File | Holds | Written |
| --- | --- | --- |
| `plan.json` | Run, attempt, deadline, controller and correlation | Once, before the start request |
| `run.json` | Remote run, attempt and worker | When a valid status first shows them |
| `cancel.json` | Reason, `deadline` or `requested`, and time | Once, before the first cancel request |
| `termination.json` | The plan, the remote identity, conclusion, end time, intent and reasons | Once, after a matching terminal status |
| `lock` | Nothing | Locked by the running supervisor, and released by the kernel when it dies |

`Termination.status` is `Cancelled` or `Finished` with a receipt, or `Incomplete` without one.

`Seen.doubt` says why the evidence about the worker is unusable while the run itself is identified. Such a read allows a
cancel request and never an ending. `RefusedError` is a `ControllerError` that says that the request was not carried out.

## Runtime

A launch covers [a crash around the launch](specs/remote-cancellation/spec.md#scenario-a-crash-around-the-launch-never-starts-a-second-worker)
and [refused reuse](specs/remote-cancellation/spec.md#scenario-a-recorded-attempt-cannot-be-launched-again-or-moved-to-another-controller).
A resume joins at `_watch`.

```mermaid
sequenceDiagram
  participant A as Caller
  participant R as remote
  participant C as GitHubActions
  participant G as gh
  alt first call
    A->>R: supervise_remote(attempt, controller, records)
    R->>R: mkdir refuses a reused identity
    R->>R: _locked, then _save(plan.json)
    R->>C: start(correlation)
    C->>G: POST dispatches
  else restart
    A->>R: resume_remote(folder, controller, cancel)
    R->>R: _load(plan.json), compare the controller, _locked
    opt termination.json exists
      R-->>A: the recorded ending, no request
    end
  end
  R->>R: _watch
```

Every other scenario runs through the watch loop: the
[exit scenario](specs/remote-cancellation/spec.md#scenario-a-restarted-supervisor-enforces-the-original-deadline-and-confirms-one-cancellation),
[a deadline passed while down](specs/remote-cancellation/spec.md#scenario-a-deadline-that-passed-while-the-supervisor-was-down-is-enforced-on-restart),
[a crash around the cancellation](specs/remote-cancellation/spec.md#scenario-a-crash-around-the-cancellation-still-ends-in-one-confirmed-cancellation),
[a repeated request](specs/remote-cancellation/spec.md#scenario-repeating-a-requested-cancellation-changes-nothing),
[no ending](specs/remote-cancellation/spec.md#scenario-an-accepted-cancellation-that-never-ends-stays-incomplete),
[a worker that finished first](specs/remote-cancellation/spec.md#scenario-a-worker-that-finished-just-before-the-cancellation-keeps-its-true-result),
[unrelated responses](specs/remote-cancellation/spec.md#scenario-responses-about-other-work-or-without-authority-decide-nothing),
[both cancel answers](specs/remote-cancellation/spec.md#scenario-either-answer-to-a-cancel-request-leads-to-a-status-read),
[a second attempt](specs/remote-cancellation/spec.md#scenario-a-run-that-was-started-again-is-refused)
and [unusable job evidence](specs/remote-cancellation/spec.md#scenario-unusable-job-evidence-does-not-stop-the-cancellation).

```mermaid
sequenceDiagram
  participant R as remote
  participant C as GitHubActions
  participant G as gh
  loop until an ending or the confirmation limit
    opt cancel asked and no intent yet
      R->>R: _save(cancel.json)
    end
    R->>R: _look reads run.json
    opt no run bound
      R->>C: find(correlation)
      C->>G: GET workflow runs
    end
    R->>C: status(run)
    C->>G: GET run, GET jobs of attempt 1
    C-->>R: Seen or ControllerError
    R->>R: _look compares and binds run, attempt and worker
    alt matching terminal status
      R->>R: _confirm saves termination.json and returns
    else ControllerError or a failed save
      R->>R: keep the reason, decide nothing
    end
    R->>R: compute the time left and whether cancellation is due
    opt due, run identified and running, no request accepted yet
      R->>R: _save(cancel.json) unless it exists
      R->>C: cancel(run)
      C->>G: POST cancel, 202 accepts it
    end
  end
```

## Layer review

Approved (Claude under owner delegation, 2026-12-22)

- `remote` owns the decision: at most one launch, the deadline, the intent, identity checks and the receipt.
- `GitHubActions` is the boundary. It turns HTTP answers into `Seen` or an error and never decides an ending alone.
- `gh` owns the credentials and TLS. Earnest never reads a token.
- The `Controller` protocol keeps GitHub's words out of the decision and lets unit tests supply answers directly.

## Decisions

- **The saved plan is the launch intent.** GitHub offers no idempotency key for a dispatch, so a restart cannot tell a
  lost request from a late one. A resume only searches. A lost launch ends as Incomplete, and a new attempt is the
  way forward. Sending again could start two workers.
- **A wake carries no facts.** A restart takes a folder and a controller. Webhooks or worker reports as input would need
  their own authentication and replay checks. Every fact comes from a fresh authenticated status read.
- **Use `gh` rather than an HTTP client with a token.** Its login stays outside Earnest, as with the judge's CLI.
- **Find the run by its title.** `run-name: earnest <correlation>` works after any crash. A run ID returned by the
  dispatch request would be lost in a crash before it is saved.
- **Only the first attempt counts.** GitHub reuses the run ID for a rerun, so a cancel request could stop work that this
  attempt never started.
- **The run alone allows a cancellation.** The deadline matters most when something is wrong, so two jobs, an unreadable
  job list or a changed runner cannot hold it back. The run's ID, title and attempt 1 are enough to stop it. The
  receipt still needs one job on the first runner.
- **Only 202 ends the asking.** After 409 the loop reads the status and asks again while the worker is running.
- **A definite refusal of the start ends the call.** An HTTP 4xx answer other than 408 started nothing, so waiting for the
  deadline is useless. Any other failure may have arrived. The search goes on, and its error stays in the reasons.
- **A failed save is tried again.** An error such as a full disk must not end the supervision. No request is sent before
  its intent is saved, so a disk that stays full leaves the worker running and the result Incomplete with that reason.
- **The job tells how the worker ended.** The run can be cancelled just after its job succeeded. A cancellation needs both.
- **`Cancelled` and `Finished` are separate from the local Complete, Failed and Incomplete.** They say how the worker
  ended. The late ending is a reason in the receipt.
- **Wait 10 minutes for confirmation by default.** GitHub forces a cancelled job to stop
  [after 5 minutes](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-cancellation).

## Risks

- When a runner does not answer, GitHub itself ends the job after its timeout. The receipt then proves GitHub's record,
  and a process on a self-hosted machine could survive. The [live exercise](live-exercise/README.md) compares the
  heartbeat in the log. Use GitHub-hosted runners.
- A job cancelled before a runner took it names no worker, so it stays Incomplete.
- Something outside must restart a dead supervisor. While it is down, only the workflow's own `timeout-minutes` limits
  the worker.
- A cancel request follows a valid read of the run. While that is unreadable, no request is sent.
- One process sends one accepted cancel request. If GitHub drops it, the next resume sends it again.
- A job with a job-level `if: always()` ignores a normal cancellation and runs until its own timeout.
- A crash between creating the folder and saving `plan.json` leaves a folder that can be neither launched nor resumed.
  Nothing was started, so use a new attempt name.
- Each `gh` call may take 60 seconds. A slow answer delays the cancel request and the end of the wait by that much.
- Late and early endings compare GitHub's clock with the local one, so a wrong local clock gives a wrong reason.
- After a restart the deadline depends on the wall clock of that machine.
- The search covers the newest 100 dispatches of the workflow. An older run is not found and stays Incomplete.
