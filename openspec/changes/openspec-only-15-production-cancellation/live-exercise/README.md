# Live cancellation exercise (draft)

Status: not authorized and never run. The offline tests use a stand-in for `gh`, so only this exercise can show how
GitHub and a real runner behave. Nothing here triggers by itself: the [workflow](throwaway-worker.yml) is outside
`.github/workflows/` and has only a manual trigger.

## What the owner approves

- One throwaway repository. It needs no secrets, and nothing else should run in it.
- [`throwaway-worker.yml`](throwaway-worker.yml), copied to `.github/workflows/` on its default branch.
- Two dispatches of at most 10 minutes each on a GitHub-hosted runner, and their cancellation. The job stops by itself
  after 9 minutes, and GitHub stops it after 10.
- A `gh` login that may write Actions in that repository.

## Steps

Run these in one bash session from the Earnest repository root. They use arrays, `$!` and `SECONDS`, so `sh` is not
enough. Replace `OWNER/THROWAWAY`.

```bash
RECORDS=$(mktemp -d)
uv sync --project packages/earnest
# Call Python directly. Killing `uv run` would leave its child supervising.
LIVE=("$PWD/packages/earnest/.venv/bin/python"
  openspec/changes/openspec-only-15-production-cancellation/live-exercise/exercise.py)
WHERE=(--owner-approved --repo OWNER/THROWAWAY --records "$RECORDS")

# Start a supervisor, wait at most 120 seconds until run.json names a worker, then kill exactly that process.
start_and_kill() {
  "${LIVE[@]}" start "${WHERE[@]}" --attempt "$1" --seconds 180 &
  local pid=$! until=$((SECONDS + 120)) bound=no
  echo "$pid" > "$RECORDS/$1.pid"
  while [ "$bound" = no ] && [ "$SECONDS" -lt "$until" ] && kill -0 "$pid" 2>/dev/null; do
    if grep -qs '"worker": "' "$RECORDS/live/$1/run.json"; then bound=yes; else sleep 1; fi
  done
  kill -KILL "$pid"
  wait "$pid"
  echo "supervisor $pid exit $?, worker seen: $bound"
  [ "$bound" = yes ]
}

# 1. Restart before the deadline.
start_and_kill restart
"${LIVE[@]}" resume "${WHERE[@]}" --attempt restart; echo "exit $?"

# 2. Repeat. Expect the same receipt and no new request.
"${LIVE[@]}" resume "${WHERE[@]}" --attempt restart --cancel; echo "exit $?"

# 3. The deadline passes while the supervisor is down.
start_and_kill down
sleep 190
"${LIVE[@]}" resume "${WHERE[@]}" --attempt down; echo "exit $?"
```

Expect `exit 137, worker seen: yes` from each start. If a worker was not seen, the exercise has failed: run only the
resume of that attempt, which cancels a run that did start, and stop.

| Limit | Seconds | Why |
| --- | --- | --- |
| Wait for a worker | 120 | Leaves 60 seconds to restart before the deadline |
| Deadline | 180 | Counted from the start, in both attempts |
| Pause in step 3 | 190 | Longer than the deadline, whenever the worker appeared |
| Heartbeat | 540 | Outlasts the latest resume, 310 seconds after the start |
| Job timeout | 600 | GitHub's own limit if everything else fails |
| Confirmation | 600 | The default of `resume_remote`, longer than the job can still run |

The job must have no job-level `if: always()`. GitHub keeps such a job running after a cancellation.

## Evidence to keep

For each attempt keep `plan.json`, `run.json`, `cancel.json` and `termination.json`, the exit codes and the job log
from `gh run view RUN_ID --repo OWNER/THROWAWAY --log`. The exercise passes when all of these hold:

- Each killed supervisor exits 137 after its worker was seen.
- Each resume exits 0 with Cancelled, and the repository shows exactly two runs, each at attempt 1.
- The receipt's run, attempt and worker match `run_id`, `run_attempt` and `runner_id` in GitHub's job record.
- The last heartbeat in the log is no later than the receipt's `ended`, and no heartbeat follows it.
- The receipt's `deadline` equals the one in `plan.json`, and `cancel.at` is not before it.

If any point fails, stop and keep the records. After a failure, check in the repository that no run is still active.

## Clean up

The owner deletes the workflow file or the throwaway repository.
