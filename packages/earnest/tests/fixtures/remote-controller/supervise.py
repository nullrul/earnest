"""Run one remote supervision as its own process and die by SIGKILL at the chosen point."""

import json
import os
import signal
import sys
from pathlib import Path

from earnest import remote
from earnest.github_actions import GitHubActions


request = json.loads(sys.argv[1])
crash = request.get("crash")
save = remote._save


def die(point):
    if point == crash:
        os.kill(os.getpid(), signal.SIGKILL)


def saving(path, data):
    die(f"before-{path.stem}")
    save(path, data)
    die(f"after-{path.stem}")


class Crashing(GitHubActions):
    def start(self, correlation):
        die("before-start")
        super().start(correlation)
        die("after-start")

    def cancel(self, run):
        super().cancel(run)
        die("after-request")


remote._save = saving
controller = Crashing(**request["controller"])
limits = {"confirm": request["confirm"], "poll": 0.05}
records = Path(request["records"])
if request["resume"]:
    done = remote.resume_remote(records / "review/first", controller, cancel=request.get("cancel", False), **limits)
else:
    attempt = remote.RemoteAttempt("review", "first", request["deadline"])
    done = remote.supervise_remote(attempt, controller, records, **limits)
print(json.dumps({"status": done.status, "reasons": done.reasons, "receipt": str(done.receipt or "")}))
