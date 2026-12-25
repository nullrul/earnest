"""Processes of the tests: whether one has ended, and children of Earnest that never outlive their test."""

import os
import signal
import subprocess
import sys
import time
from contextlib import contextmanager

from tests.sarif import child_env


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def assert_ended(pid):
    number = int(pid.read_text(encoding="utf-8"))
    deadline = time.monotonic() + 5
    while alive(number) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not alive(number)


def grandchild(pid):
    return ["/bin/sh", "-c", f"sleep 60 & echo $! > {pid}; wait"]


@contextmanager
def running(script, *args, **options):
    child = subprocess.Popen([sys.executable, "-c", script, *args], env=child_env(), **options)
    try:
        yield child
    finally:
        child.kill()
        child.wait()


@contextmanager
def checking(folder, first="", **options):
    """Yield an `earnest check` child that only runs a `grandchild`, once that has written its number to folder / "pid".

    first is source that the check runs before it starts the command. A grandchild left behind is killed on the way out.
    """
    pid = folder / "pid"
    script = (
        "import sys\n"
        "from earnest import cli, evidence\n"
        f"cli._check = lambda *_, **_options: ({first}evidence._process({grandchild(pid)!r}, None, {{}}))\n"
        "raise SystemExit(cli.main(['check']))\n"
    )
    number = None
    with running(script, **options) as child:
        try:
            deadline = time.monotonic() + 30
            while not (pid.exists() and pid.read_text(encoding="utf-8").strip()) and time.monotonic() < deadline:
                time.sleep(0.05)
            number = int(pid.read_text(encoding="utf-8"))
            yield child
        finally:
            if number is not None and alive(number):
                os.kill(number, signal.SIGKILL)
