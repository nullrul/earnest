"""Start one remote supervision as its own process, which dies by SIGKILL at the chosen point or from outside."""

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
attempt = remote.RemoteAttempt("review", "first", request["deadline"])
remote.supervise_remote(attempt, controller, Path(request["records"]), confirm=20, poll=0.05)
