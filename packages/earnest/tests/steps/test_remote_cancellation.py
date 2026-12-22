"""Kill real supervisor processes and take over in this process, against a `gh` stand-in with durable state.

Only a supervisor that has to die runs as a child. Every other call runs here, so that a scenario measures the
production code that it verifies.
"""

import json
import signal
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path

import pytest
from pytest_bdd import given, scenarios, then, when

from earnest.github_actions import GitHubActions
from earnest.remote import RemoteAttempt, resume_remote, supervise_remote


scenarios("remote_cancellation.feature")

FIXTURE = Path(__file__).parents[1] / "fixtures/remote-controller"
WORKER = "1000004073"


def together(calls):
    """Run each named call at the same time in its own thread of this process."""
    with ThreadPoolExecutor(len(calls)) as pool:
        waiting = {name: pool.submit(call) for name, call in calls.items()}
        return {name: future.result() for name, future in waiting.items()}


class Remote:
    """One supervised attempt, its fake control plane and the processes that supervise it."""

    def __init__(self, root, **mode):
        """Write the stand-in and its empty state into a new folder."""
        root.mkdir()
        self.root, self.records, self.state = root, root / "records", root / "github.json"
        self.folder = self.records / "review/first"
        self.records.mkdir()
        self.state.write_text(json.dumps({"mode": mode, "runs": [], "log": []}))
        gh = root / "gh"
        source = (FIXTURE / "gh.py").read_text().replace('os.environ["FAKE_GH_STATE"]', repr(str(self.state)))
        gh.write_text(f"#!{sys.executable}\n{source}")
        gh.chmod(0o755)
        self.controller = {"repo": "example/throwaway", "workflow": "worker.yml", "ref": "main", "gh": str(gh)}
        self.deadline = 0.0

    def start(self, seconds, crash=None):
        """Supervise in a child process that dies at the crash point or is killed by the caller."""
        self.deadline = time.time() + seconds
        request = {"controller": self.controller, "records": str(self.records), "deadline": self.deadline}
        argv = [sys.executable, str(FIXTURE / "supervise.py"), json.dumps(request | {"crash": crash})]
        return subprocess.Popen(argv, stdout=subprocess.PIPE, text=True)

    def supervise(self, seconds, confirm=20):
        """Supervise in this process until the answer."""
        self.deadline = time.time() + seconds
        attempt = RemoteAttempt("review", "first", self.deadline)
        controller = GitHubActions(**self.controller)
        return self.answer(supervise_remote(attempt, controller, self.records, confirm=confirm, poll=0.05))

    def resume(self, confirm=20, *, cancel=False):
        """Take over in this process from the files that the dead supervisor left."""
        controller = GitHubActions(**self.controller)
        return self.answer(resume_remote(self.folder, controller, cancel=cancel, confirm=confirm, poll=0.05))

    def answer(self, done):
        return {"status": done.status, "reasons": list(done.reasons), "receipt": str(done.receipt or "")}

    def killed(self, process):
        process.communicate(timeout=60)
        assert process.returncode == -signal.SIGKILL

    def saved(self, name):
        path = self.folder / f"{name}.json"
        return json.loads(path.read_text()) if path.exists() else None

    def github(self):
        return json.loads(self.state.read_text())

    def requests(self, suffix):
        return [row for row in self.github()["log"] if row["path"].endswith(suffix)]

    def wait_bound(self, process):
        while self.saved("run") is None:
            assert process.poll() is None, process.communicate()
            time.sleep(0.02)

    def confirmed(self, done, status="Cancelled"):
        assert done["status"] == status, done
        receipt = self.saved("termination")
        assert done["receipt"] == str(self.folder / "termination.json")
        plan, (run,) = self.saved("plan"), self.github()["runs"]
        assert plan["deadline"] == receipt["deadline"] == self.deadline
        assert (receipt["run"], receipt["attempt"]) == ("review", "first")
        assert receipt["correlation"] == plan["correlation"]
        assert run["title"] == f"earnest {plan['correlation']}"
        assert receipt["remote"] == {"run": str(run["id"]), "attempt": 1, "worker": WORKER}
        assert receipt["cancel"] == self.saved("cancel")
        assert len(self.requests("/dispatches")) == 1
        return receipt


@pytest.fixture
def remote(tmp_path):
    return lambda name="one", **mode: Remote(tmp_path / name, **mode)


@given("the coding agent supervises a remote worker", target_fixture="points")
def supervised(remote):
    return {point: remote(point) for point in ("before-start", "after-start", "after-run")}


@when("the supervisor is killed just before the start request, just after it, or just after it first sees the worker")
def crash_launch(points):
    for point, attempt in points.items():
        attempt.killed(attempt.start(3, crash=point))
        assert time.time() < attempt.deadline


@then("a restarted supervisor sends no further start request", target_fixture="endings")
def one_start(points):
    endings = together({point: partial(attempt.resume, confirm=5) for point, attempt in points.items()})
    assert [len(a.requests("/dispatches")) for a in points.values()] == [0, 1, 1]
    return endings


@then("it cancels the worker that did start at the original deadline")
def launched_workers(points, endings):
    for point in ("after-start", "after-run"):
        points[point].confirmed(endings[point])
        assert all(row["at"] >= points[point].deadline for row in points[point].requests("/cancel"))


@then("where no worker started it reports Incomplete")
def absent(points, endings):
    assert endings["before-start"]["status"] == "Incomplete"
    assert "No remote run" in endings["before-start"]["reasons"][0]
    assert points["before-start"].saved("termination") is None


@given("the coding agent has a recorded remote attempt with a running supervisor", target_fixture="running")
def running(remote):
    attempt = remote()
    process = attempt.start(600)
    attempt.wait_bound(process)
    yield attempt
    process.kill()
    process.communicate()


@when(
    "it reuses the identity, resumes through another controller or resumes beside the running supervisor",
    target_fixture="untouched",
)
def refused(running, remote):
    other = remote("other")  # the same controller identity with its own request log
    same = GitHubActions(**other.controller)
    moved = GitHubActions(**{**other.controller, "ref": "elsewhere"})
    before = {path.name: path.read_bytes() for path in running.folder.iterdir()}
    with pytest.raises(FileExistsError):
        supervise_remote(RemoteAttempt("review", "first", time.time() + 60), same, running.records)
    with pytest.raises(ValueError, match="controller"):
        resume_remote(running.folder, moved, cancel=True)
    with pytest.raises(BlockingIOError):
        resume_remote(running.folder, same, cancel=True)
    return before, other


@then("each request is refused, the record is unchanged and the controller receives no request")
def unchanged(running, untouched):
    before, other = untouched
    assert {path.name: path.read_bytes() for path in running.folder.iterdir()} == before
    assert other.github()["log"] == []


@given("the repo maintainer supervises a remote worker that outlasts its deadline", target_fixture="attempt")
@given(
    "the repo maintainer has a remote worker whose supervisor was killed before the deadline", target_fixture="attempt"
)
def outlasting(remote):
    attempt = remote()
    process = attempt.start(4)
    attempt.wait_bound(process)
    process.kill()
    attempt.killed(process)
    assert time.time() < attempt.deadline
    assert not attempt.requests("/cancel")
    return attempt


@when("the supervisor is killed with SIGKILL and restarted before the deadline", target_fixture="done")
def restart(attempt):
    assert time.time() < attempt.deadline
    return attempt.resume()


@then("the restarted supervisor sends no cancel request before the original deadline")
def not_early(attempt):
    assert all(row["at"] >= attempt.deadline for row in attempt.requests("/cancel"))
    assert attempt.saved("cancel")["at"] >= attempt.deadline


@then("it sends one afterwards and reports Cancelled")
def one_cancel(attempt, done):
    assert len(attempt.requests("/cancel")) == 1
    assert done["status"] == "Cancelled"


@then("a separate termination receipt names the same run, attempt and worker")
def receipt(attempt, done):
    found = attempt.confirmed(done)
    assert found["conclusion"] == "cancelled"
    assert found["cancel"]["reason"] == "deadline"


@when("the supervisor restarts after the deadline", target_fixture="done")
def restart_late(attempt):
    time.sleep(max(0, attempt.deadline - time.time()) + 0.1)
    return attempt.resume()


@then("it cancels the worker at once and confirms the termination against the original deadline")
def enforced(attempt, done):
    attempt.confirmed(done)
    assert len(attempt.requests("/cancel")) == 1


@given("the repo maintainer has remote workers that outlast their deadline", target_fixture="points")
@given("the CI pipeline has GitHub Actions runs that outlast their deadline", target_fixture="points")
def several():
    return {}


@when("each supervisor is killed at another point around the intent, the cancel request or the receipt")
def crash_cancel(points, remote):
    names = ("before-cancel", "after-cancel", "after-request", "before-termination", "after-termination")
    points.update({name: remote(name) for name in names})
    for point, attempt in points.items():
        attempt.killed(attempt.start(1, crash=point))
    kept = [attempt.saved("cancel") is not None for attempt in points.values()]
    assert kept == [False, True, True, True, True]
    assert [a.saved("termination") is not None for a in points.values()] == [False] * 4 + [True]


@then("each restarted supervisor reports Cancelled with one intent and one receipt")
def recovered(points):
    for attempt in points.values():
        intent, ending = attempt.saved("cancel"), attempt.saved("termination")
        receipt = attempt.confirmed(attempt.resume())
        assert intent in (None, receipt["cancel"])
        assert ending in (None, receipt)


@then("each worker was cancelled once")
def cancelled_once(points):
    assert [attempt.github()["runs"][0]["cancelled"] for attempt in points.values()] == [1] * 5


@given("the coding agent has a running remote worker well before its deadline", target_fixture="attempt")
def early(remote):
    attempt = remote()
    attempt.killed(attempt.start(600, crash="after-run"))
    return attempt


@when("it asks for cancellation and then asks again", target_fixture="answers")
def ask_twice(attempt):
    first = attempt.resume(cancel=True)
    before = attempt.github()["log"], attempt.saved("termination")
    return first, attempt.resume(cancel=True), before


@then("the first request is confirmed as Cancelled")
def requested(attempt, answers):
    receipt = attempt.confirmed(answers[0])
    assert receipt["cancel"]["reason"] == "requested"
    assert receipt["cancel"]["at"] < attempt.deadline


@then("the repeat returns the same receipt without asking the controller")
def repeated(attempt, answers):
    first, again, before = answers
    assert first == again
    assert (attempt.github()["log"], attempt.saved("termination")) == before


@given("the repo maintainer has a remote worker that ignores cancellation", target_fixture="attempt")
def stubborn(remote):
    return remote(cancel="never")


@when("the controller accepts the cancel request and the worker keeps running", target_fixture="done")
@when("GitHub reports a second attempt of that run", target_fixture="done")
def unconfirmed(attempt):
    return attempt.supervise(1, confirm=1)


@then("the supervisor reports Incomplete without a termination receipt")
def open_attempt(attempt, done):
    assert done == {"status": "Incomplete", "reasons": ["Cancellation is not confirmed"], "receipt": ""}
    assert attempt.saved("termination") is None
    assert [row["code"] for row in attempt.requests("/cancel")] == [202]


@then("a later resume confirms the cancellation once the worker has ended")
def later(attempt):
    state, intent = attempt.github(), attempt.saved("cancel")
    state["mode"] = {}
    attempt.state.write_text(json.dumps(state))
    assert attempt.confirmed(attempt.resume())["cancel"] == intent


@given("the coding agent has a remote worker that ends as its deadline passes", target_fixture="attempt")
def ending(remote):
    return remote(cancel="finished")


@when("the worker succeeds before the cancel request takes effect", target_fixture="done")
def success(attempt):
    return attempt.supervise(1)


@then("the supervisor reports Finished with the worker's own conclusion")
def finished(attempt, done):
    assert attempt.confirmed(done, "Finished")["conclusion"] == "success"


@then("the receipt keeps the cancellation intent and says that the worker ended late")
def late(attempt):
    receipt = attempt.saved("termination")
    assert receipt["cancel"]["reason"] == "deadline"
    assert receipt["reasons"] == ["The worker ended after the deadline"]


@when("a terminal response is about other work, malformed or unauthenticated", target_fixture="reasons")
def unrelated(points, remote):
    names = ("run", "attempt", "worker", "correlation", "malformed", "unauthenticated")
    points.update({name: remote(name, alter=name) for name in names})
    return together({name: partial(attempt.supervise, 1, confirm=2) for name, attempt in points.items()})


@then("each supervisor reports Incomplete with the reason and writes no termination receipt")
def nothing(points, reasons):
    expected = {
        "run": "another run",
        "attempt": "first attempt",
        "worker": "another run, attempt or worker",
        "correlation": "another run, attempt or worker",
        "malformed": "Malformed",
        "unauthenticated": "HTTP 401",
    }
    for name, attempt in points.items():
        assert attempt.github()["runs"][0]["conclusion"] == "cancelled"
        assert reasons[name]["status"] == "Incomplete"
        assert expected[name] in reasons[name]["reasons"][0]
        assert attempt.saved("termination") is None


@when("GitHub answers the cancel request with 202 or with 409")
def either(points, remote):
    points.update({code: remote(str(code), code=code, settle=2) for code in (202, 409)})
    for attempt in points.values():
        attempt.confirmed(attempt.supervise(1))


@then("each supervisor decides only after a later status read shows the run and its job completed")
def read_later(points):
    for code, attempt in points.items():
        log = attempt.github()["log"]
        sent = next(i for i, row in enumerate(log) if row["path"].endswith("/cancel"))
        assert {row["code"] for row in attempt.requests("/cancel")} == {code}
        after = [row["path"].rsplit("/", 1)[-1].split("?")[0] for row in log[sent + 1 :]]
        read = [str(attempt.github()["runs"][0]["id"]), "jobs"]
        # 409 did not accept the request, so it is sent again after each read that still shows a running worker.
        again = ["cancel"] if code == 409 else []
        assert after == (read + again) * 2 + read
        assert attempt.github()["runs"][0]["cancelled"] == 1


@given("the CI pipeline has a GitHub Actions run past its deadline", target_fixture="attempt")
def rerun(remote):
    return remote(attempt=2)


@then("the supervisor reports Incomplete and sends no cancel request to the second attempt")
def second_attempt(attempt, done):
    assert done["status"] == "Incomplete"
    assert "first attempt" in done["reasons"][0]
    assert attempt.saved("termination") is None
    assert not attempt.requests("/cancel")


@when("the job list is unreadable or names two jobs", target_fixture="reasons")
def without_job(points, remote):
    points.update({"HTTP 502": remote("unreadable", unreadable=True), "one job": remote("two", jobs=2)})
    return together({name: partial(attempt.supervise, 1, confirm=1) for name, attempt in points.items()})


@then("each run is cancelled after its deadline and stays Incomplete with the reason")
def cancelled_without_job(points, reasons):
    for name, attempt in points.items():
        (sent,) = attempt.requests("/cancel")
        assert (sent["code"], sent["at"] >= attempt.deadline) == (202, True)
        assert reasons[name]["status"] == "Incomplete"
        assert name in reasons[name]["reasons"][0]
        assert attempt.saved("termination") is None


@then("a later resume confirms each cancellation once its one job is readable")
def readable(points):
    for attempt in points.values():
        state = attempt.github()
        state["mode"] = {}
        attempt.state.write_text(json.dumps(state))
        attempt.confirmed(attempt.resume())
        assert len(attempt.requests("/cancel")) == 1
