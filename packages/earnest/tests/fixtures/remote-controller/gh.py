"""Answer `gh api` for one workflow from durable state, in the shapes that GitHub's REST API documents."""

import datetime
import fcntl
import json
import os
import re
import sys
import time


STATE = os.environ["FAKE_GH_STATE"]
RUNNER = 1000004073


def stamp(seconds):
    return datetime.datetime.fromtimestamp(int(seconds), datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def reply(code, body=None):
    text = json.dumps(body) if body is not None else ""
    if body == "malformed":
        text = '{"id": '
    print(f"HTTP/2.0 {code} Status\nContent-Type: application/json; charset=utf-8\r\n\r")
    print(text, end="", flush=True)
    return 0 if code < 400 else 1


def view(run, mode):
    ended = run["ended"]
    done = ended is not None
    title, number, runner = run["title"], mode.get("attempt", 1), RUNNER
    name = run["id"]
    if done:
        alter = mode.get("alter")
        name += alter == "run"
        number += alter == "attempt"
        runner += alter == "worker"
        title = "earnest " + "0" * 32 if alter == "correlation" else title
    shared = {"status": "completed" if done else "in_progress", "conclusion": run["conclusion"], "run_attempt": number}
    seen = {"id": name, "display_title": title, "event": "workflow_dispatch", **shared}
    job = {"id": 9, "run_id": name, "runner_id": runner, "runner_name": f"GitHub Actions {runner}", "name": "worker"}
    jobs = [{**job, **shared, "completed_at": stamp(ended) if done else None}] * mode.get("jobs", 1)
    return seen, {"total_count": len(jobs), "jobs": jobs}


def cancel(run, mode):
    if run["ended"] is not None:
        return 409
    if mode.get("cancel") == "finished":  # the worker ends by itself before the request takes effect
        run.update(ended=time.time(), conclusion="success")
        return 409
    if run["asked"] is None:
        run["asked"] = 0
        run["cancelled"] += 1
    return mode.get("code", 202)


def progress(run, mode):
    if run["asked"] is None or run["ended"] is not None or mode.get("cancel") == "never":
        return
    run["asked"] += 1
    if run["asked"] > mode.get("settle", 1):
        run.update(ended=time.time(), conclusion="cancelled")


def answer(state, method, path, body):
    mode, runs = state["mode"], state["runs"]
    if method == "POST" and path.endswith("/dispatches"):
        title = f"earnest {body['inputs']['correlation']}"
        fresh = {"asked": None, "cancelled": 0, "ended": None, "conclusion": None}
        runs.append({"id": 51095271525 + len(runs), "title": title, **fresh})
        return 204, None
    if "/workflows/" in path:
        return 200, {"total_count": len(runs), "workflow_runs": [view(run, mode)[0] for run in runs]}
    (run,) = [run for run in runs if str(run["id"]) == re.search(r"/runs/(\d+)", path)[1]]
    if method == "POST":
        return cancel(run, mode), {}
    if path.endswith(f"/runs/{run['id']}"):
        progress(run, mode)
    if run["ended"] is not None and mode.get("alter") == "malformed":
        return 200, "malformed"
    if "/jobs" in path and mode.get("unreadable"):
        return 502, {}
    found = view(run, mode)["/jobs" in path]
    return (401 if run["ended"] is not None and mode.get("alter") == "unauthenticated" else 200), found


def main():
    args = sys.argv[1:]
    assert args[:4] == ["api", "--hostname", "github.com", "--include"], args
    method, path = args[args.index("--method") + 1], args[-1]
    body = json.load(sys.stdin) if "--input" in args else None
    with open(STATE, "r+") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        state = json.load(stream)
        code, found = answer(state, method, path, body)
        state["log"].append({"at": time.time(), "method": method, "path": path, "code": code})
        stream.seek(0)
        stream.truncate()
        json.dump(state, stream)
        stream.flush()
    return reply(code, found)


sys.exit(main())
