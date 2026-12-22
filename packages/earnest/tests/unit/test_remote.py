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

    def __init__(self, *answers, lost=None):
        """Lose or refuse the start request on demand."""
        self.answers, self.calls, self.lost = list(answers), [], lost

    def start(self, correlation):
        self.calls.append("start")
        self.correlation = correlation
        if self.lost:
            raise self.lost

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

    def start(*answers, seconds=0.05, resume=None, lost=None):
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
    first = run(lost=ControllerError("No answer from gh"))
    assert first.done.status == "Incomplete"
    assert first.done.reasons == ("No remote run carries this correlation", "No answer from gh")
    again = run(ended("success"), resume=first.controller)
    assert again.done.status == "Finished"
    assert first.controller.calls.count("start") == 1


# [utest->earnest-req-55]
def test_a_lost_start_request_that_arrived_leaves_no_trace_in_the_reasons(run):
    done = run(RUNNING, lost=ControllerError("No answer from gh"))
    assert done.done.reasons == ("Cancellation is not confirmed",)


# [utest->earnest-req-55]
def test_a_refused_start_request_ends_the_wait_at_once(run):
    done = run(lost=remote.RefusedError("GitHub refused a request: HTTP 422"), seconds=2)
    assert done.done == remote.Termination("Incomplete", ("GitHub refused a request: HTTP 422",), None)
    assert done.controller.calls == ["start"]


# [utest->earnest-req-55]
@pytest.mark.parametrize(
    "limits",
    [{"confirm": value} for value in (-1, None, float("nan"), float("inf"), True, 10**400)]
    + [{"poll": value} for value in (0, -1, None, float("nan"), float("inf"), "1")],
)
def test_unusable_limits_are_refused_before_anything_is_recorded_or_asked(tmp_path, run, limits):
    controller = Fake(RUNNING)
    records = tmp_path / "records"
    records.mkdir()
    with pytest.raises(ValueError, match="finite confirm"):
        remote.supervise_remote(RemoteAttempt("review", "first", time.time() + 60), controller, records, **limits)
    assert not list(records.iterdir())
    first = run(RUNNING)
    before = sorted(path.name for path in first.folder.iterdir()), list(first.controller.calls)
    with pytest.raises(ValueError, match="finite confirm"):
        remote.resume_remote(first.folder, first.controller, cancel=True, **limits)
    assert (sorted(path.name for path in first.folder.iterdir()), first.controller.calls) == before
    assert not controller.calls


# [utest->earnest-req-55]
@pytest.mark.parametrize(
    ("name", "deadline"),
    [("../x", 1e12), ("", 1e12), ("ok", 0), ("ok", float("inf")), ("ok", float("nan")), ("ok", "9"), ("ok", 10**400)],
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


# [utest->earnest-req-56]
@pytest.mark.parametrize("answer", [replace(RUNNING, worker="runner-4"), QUEUED, replace(QUEUED, doubt="HTTP 502")])
def test_unusable_worker_evidence_cannot_stop_the_cancellation(run, answer):
    done = run(RUNNING, answer)
    assert done.controller.calls.count("cancel 7") == 1
    reason = answer.doubt or "The answer names another run, attempt or worker"
    assert done.done == remote.Termination("Incomplete", (reason,), None)
    assert _read(done.folder, "run")["worker"] == "runner-3"
    assert run(ended(), resume=done.controller).done.status == "Cancelled"


# [utest->earnest-req-56]
@pytest.mark.parametrize("answer", [replace(RUNNING, attempt=2), replace(RUNNING, run="8")])
def test_another_run_or_attempt_is_never_cancelled(run, answer):
    done = run(RUNNING, answer, seconds=0.1)
    assert "cancel 7" not in done.controller.calls
    assert done.done.reasons == ("The answer names another run, attempt or worker",)


# [utest->earnest-req-56]
def test_a_status_read_that_outlasts_the_deadline_is_followed_by_the_cancellation(run, monkeypatch, tmp_path):
    status = Fake.status

    def slow(self, name):
        time.sleep(0.1)
        return status(self, name)

    monkeypatch.setattr(Fake, "status", slow)
    controller, start = Fake(RUNNING), time.monotonic()
    done = remote.supervise_remote(
        RemoteAttempt("review", "first", time.time() + 0.05), controller, tmp_path, confirm=0.2, poll=30
    )
    assert controller.calls[:4] == ["start", "find", "status", "cancel 7"]
    assert done.status == "Incomplete"
    assert time.monotonic() - start < 10


@pytest.fixture
def full(monkeypatch):
    """Refuse to save one record as often as asked."""
    save, left = remote._save, {}

    def saving(path, data):
        if left.get(path.stem, 0) > 0:
            left[path.stem] -= 1
            raise OSError(28, "No space left on device")
        save(path, data)

    monkeypatch.setattr(remote, "_save", saving)
    return left


# [utest->earnest-req-56]
@pytest.mark.parametrize("requested", [False, True])
def test_an_intent_that_cannot_be_saved_is_tried_again_and_nothing_is_sent_before(run, full, requested):
    full["cancel"] = 10**9
    first = run(RUNNING)
    assert first.done.status == "Incomplete"
    assert "No space left" in first.done.reasons[0]
    again = remote.resume_remote(first.folder, first.controller, cancel=requested, confirm=0.05, poll=0.001)
    assert "No space left" in again.reasons[0]
    assert "cancel 7" not in first.controller.calls
    full["cancel"] = 3
    remote.resume_remote(first.folder, first.controller, cancel=requested, confirm=0.05, poll=0.001)
    assert first.controller.calls.count("cancel 7") == 1
    assert _read(first.folder, "cancel")["reason"] == ("requested" if requested else "deadline")


# [utest->earnest-req-57]
def test_a_receipt_that_cannot_be_saved_is_tried_again(run, full):
    full["termination"] = 3
    done = run(RUNNING, ended("success"), seconds=60)
    assert done.done.status == "Finished"
    assert _read(done.folder, "termination")["conclusion"] == "success"


# [utest->earnest-req-57]
def test_an_ending_before_the_request_is_reported_as_such(run):
    first = run(RUNNING, seconds=0.05)
    (first.folder / "cancel.json").unlink()
    first.controller.answers = [ended(at=time.time() - 1000)]
    done = remote.resume_remote(first.folder, first.controller, cancel=True, confirm=0.05, poll=0.001)
    assert done.status == "Cancelled"
    assert done.reasons == ("The worker ended before the cancellation was requested",)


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
