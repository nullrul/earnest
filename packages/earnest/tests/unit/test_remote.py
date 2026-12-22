"""Decide remote endings against an in-memory controller."""

import json
import time
from dataclasses import replace
from types import SimpleNamespace

import pytest

from earnest import remote
from earnest.remote import ControllerError, RemoteAttempt, Seen


class Fake:
    """Answer each status read from a script and keep the last answer."""

    identity = "fake"

    def __init__(self, *answers, lost=False):
        """Lose the start request on demand."""
        self.answers, self.calls, self.lost = list(answers), [], lost

    def start(self, correlation):
        self.calls.append("start")
        self.correlation = correlation
        if self.lost:
            message = "No answer from gh"
            raise ControllerError(message)

    def find(self, correlation):
        self.calls.append("find")
        return "7" if self.answers else None

    def status(self, run):
        self.calls.append("status")
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(answer, Exception):
            raise answer
        return replace(answer, correlation=answer.correlation or self.correlation)

    def cancel(self, run):
        self.calls.append(f"cancel {run}")


RUNNING = Seen("", "7", 1, "runner-3")
QUEUED = replace(RUNNING, worker=None)


def ended(conclusion="cancelled", at=None, **changes):
    return replace(RUNNING, conclusion=conclusion, ended=time.time() if at is None else at, **changes)


@pytest.fixture
def run(tmp_path):
    folder = tmp_path / "review/first"

    def start(*answers, seconds=0.05, resume=None, lost=False):
        if resume:
            resume.answers = list(answers)
            done = remote.resume_remote(folder, resume, confirm=0.05, poll=0.001)
            controller = resume
        else:
            controller = Fake(*answers, lost=lost)
            attempt = RemoteAttempt("review", "first", time.time() + seconds)
            done = remote.supervise_remote(attempt, controller, tmp_path, confirm=0.05, poll=0.001)
        return SimpleNamespace(done=done, controller=controller, folder=folder)

    return start


def _read(folder, name):
    return json.loads((folder / f"{name}.json").read_bytes())


# [utest->earnest-req-55]
def test_a_lost_start_request_is_searched_for_and_never_repeated(run):
    first = run(lost=True)
    assert first.done.status == "Incomplete"
    assert first.done.reasons == ("No remote run carries this correlation",)
    again = run(ended("success"), resume=first.controller)
    assert again.done.status == "Finished"
    assert first.controller.calls.count("start") == 1


# [utest->earnest-req-55]
@pytest.mark.parametrize(
    ("name", "deadline"),
    [("../x", 1e12), ("", 1e12), ("ok", 0), ("ok", float("inf")), ("ok", float("nan")), ("ok", "9")],
)
def test_an_unsafe_identity_or_unusable_deadline_leaves_no_record(tmp_path, name, deadline):
    controller = Fake(RUNNING)
    with pytest.raises(ValueError, match="Expected a"):
        remote.supervise_remote(RemoteAttempt("review", name, deadline), controller, tmp_path)
    assert not controller.calls
    assert not list(tmp_path.iterdir())


# [utest->earnest-req-55]
def test_a_folder_without_a_plan_cannot_be_resumed(tmp_path):
    with pytest.raises(ValueError, match="recorded attempt"):
        remote.resume_remote(tmp_path, Fake(RUNNING))


# [utest->earnest-req-56]
def test_the_intent_is_saved_before_the_cancel_request(run, monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(Fake, "cancel", lambda *_: seen.append(_read(tmp_path / "review/first", "cancel")))
    done = run(RUNNING)
    assert done.done.status == "Incomplete"
    assert seen == [_read(done.folder, "cancel")]
    assert seen[0]["reason"] == "deadline"
    assert seen[0]["at"] >= _read(done.folder, "plan")["deadline"]


# [utest->earnest-req-56]
def test_a_clock_set_back_cannot_extend_the_deadline(run, monkeypatch):
    now, start = time.time, time.monotonic()
    monkeypatch.setattr(remote.time, "time", lambda: now() - (3600 if time.monotonic() > start + 0.02 else 0))
    done = run(RUNNING, seconds=0.1)
    assert done.controller.calls.count("cancel 7") == 1


# [utest->earnest-req-56]
def test_a_failed_cancel_request_is_repeated_with_the_same_intent(run, monkeypatch):
    refusals = [ControllerError("GitHub refused a request: HTTP 500")]
    cancel = Fake.cancel

    def flaky(self, name):
        cancel(self, name)
        if refusals:
            raise refusals.pop()

    monkeypatch.setattr(Fake, "cancel", flaky)
    assert run(RUNNING).controller.calls.count("cancel 7") == 2


# [utest->earnest-req-56]
def test_asking_again_while_unconfirmed_keeps_the_first_intent(run):
    first = run(RUNNING)
    intent = _read(first.folder, "cancel")
    again = remote.resume_remote(first.folder, first.controller, cancel=True, confirm=0, poll=0.001)
    assert again.status == "Incomplete"
    assert _read(first.folder, "cancel") == intent


# [utest->earnest-req-57]
def test_a_worker_that_ends_on_time_is_finished_without_a_cancellation(run):
    done = run(QUEUED, RUNNING, ended("failure"), seconds=60)
    assert (done.done.status, done.done.reasons) == ("Finished", ())
    receipt = _read(done.folder, "termination")
    assert receipt["conclusion"] == "failure"
    assert receipt["cancel"] is None
    assert receipt["remote"] == {"run": "7", "attempt": 1, "worker": "runner-3"}
    assert not any(call.startswith("cancel") for call in done.controller.calls)


# [utest->earnest-req-57]
def test_a_cancellation_by_someone_else_is_reported_as_such(run):
    done = run(RUNNING, ended(), seconds=60)
    assert done.done.status == "Cancelled"
    assert done.done.reasons == ("Cancelled without a request from this supervisor",)


# [utest->earnest-req-57]
@pytest.mark.parametrize(
    "answer",
    [ended(run="8"), ended(attempt=2), ended(worker="runner-4"), ended(worker=None), ended(correlation="other")],
)
def test_a_terminal_answer_for_other_work_is_never_a_receipt(run, answer):
    done = run(RUNNING, answer)
    assert done.done.status == "Incomplete"
    assert done.done.receipt is None
    assert not (done.folder / "termination.json").exists()
    assert _read(done.folder, "run") == {"run": "7", "attempt": 1, "worker": "runner-3"}


# [utest->earnest-req-57]
def test_a_worker_is_bound_when_it_first_appears(run):
    done = run(QUEUED, RUNNING, ended(worker="runner-4"))
    assert done.done.reasons == ("The answer names another run, attempt or worker",)


# [utest->earnest-req-57]
def test_an_ending_that_never_named_a_worker_is_no_receipt(run):
    assert run(QUEUED, ended(worker=None)).done.reasons == ("The ended run names no worker",)


# [utest->earnest-req-57]
def test_an_ending_in_the_second_of_the_deadline_counts_as_late(run, monkeypatch):
    monkeypatch.setattr(time, "time", lambda: 1000.5)
    done = run(RUNNING, ended("success", at=1060), seconds=60)
    assert done.done.reasons == ("The worker ended after the deadline",)


# [utest->earnest-req-57]
def test_an_unreadable_status_leaves_the_attempt_open(run):
    first = run(ControllerError("GitHub refused a status read: HTTP 401"))
    assert first.done == remote.Termination("Incomplete", ("GitHub refused a status read: HTTP 401",), None)
    assert run(RUNNING, ended(), resume=first.controller).done.status == "Cancelled"
