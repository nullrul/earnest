# Live cancellation exercise (draft)

Status: not authorized and never run. The offline tests use a stand-in for `gh`, so only this exercise can show how
GitHub and a real runner behave. Nothing here triggers by itself: the [workflow](throwaway-worker.yml) is outside
`.github/workflows/` and has only a manual trigger.

## What the owner approves

- One throwaway repository. It needs no secrets, and nothing else should run in it.
- [`throwaway-worker.yml`](throwaway-worker.yml), copied to `.github/workflows/` on its default branch.
- Two dispatches of at most 10 minutes each on a GitHub-hosted runner, and their cancellation.
- A `gh` login that may write Actions in that repository.

## Steps

Run these from the Earnest repository root. Replace `OWNER/THROWAWAY`.

```bash
RECORDS=$(mktemp -d)
LIVE="uv run --project packages/earnest python openspec/changes/openspec-only-15-production-cancellation/live-exercise/exercise.py"

# 1. Restart before the deadline. Kill the supervisor once run.json names a worker, then resume.
$LIVE start --owner-approved --repo OWNER/THROWAWAY --records "$RECORDS" --attempt restart &
until grep -qs '"worker": "' "$RECORDS/live/restart/run.json"; do sleep 1; done
pkill -KILL -f "attempt restart"
$LIVE resume --owner-approved --repo OWNER/THROWAWAY --records "$RECORDS" --attempt restart; echo "exit $?"

# 2. Repeat. Expect the same receipt and no new request.
$LIVE resume --owner-approved --repo OWNER/THROWAWAY --records "$RECORDS" --attempt restart --cancel; echo "exit $?"

# 3. The deadline passes while the supervisor is down.
$LIVE start --owner-approved --repo OWNER/THROWAWAY --records "$RECORDS" --attempt down --seconds 120 &
until grep -qs '"worker": "' "$RECORDS/live/down/run.json"; do sleep 1; done
pkill -KILL -f "attempt down"
sleep 150
$LIVE resume --owner-approved --repo OWNER/THROWAWAY --records "$RECORDS" --attempt down; echo "exit $?"
```

`pkill -f` matches by command line. Run the exercise where no other process carries those words.

## Evidence to keep

For each attempt keep `plan.json`, `run.json`, `cancel.json` and `termination.json`, the exit codes and the job log
from `gh run view RUN_ID --repo OWNER/THROWAWAY --log`. The exercise passes when all of these hold:

- Each resume exits 0 with Cancelled, and the repository shows exactly two runs, each at attempt 1.
- The receipt's run, attempt and worker match `run_id`, `run_attempt` and `runner_id` in GitHub's job record.
- The last heartbeat in the log is no later than the receipt's `ended`, and no heartbeat follows it.
- The receipt's `deadline` equals the one in `plan.json`, and `cancel.at` is not before it.

If any point fails, stop and keep the records. After a failure, check in the repository that no run is still active.

## Clean up

The owner deletes the workflow file or the throwaway repository.
