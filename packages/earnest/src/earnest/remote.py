"""Launch one remote worker, enforce its original deadline and confirm from the control plane how it ended."""

from __future__ import annotations

import fcntl
import json
import math
import os
import re
import time
from contextlib import contextmanager
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any, Literal, Protocol
from uuid import uuid4


if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path


# Look at least once an hour. The system refuses a sleep of centuries.
_NAP = 3600


class ControllerError(Exception):
    """The control plane gave no usable answer, so nothing is decided from it."""


class RefusedError(ControllerError):
    """The control plane answered that it did not carry out the request."""


@dataclass(frozen=True)
class Seen:
    """One status read. A conclusion is present only when the control plane says that the worker ended.

    A doubt says why the evidence about the worker is unusable. Such a read identifies a run to cancel, never an ending.
    """

    correlation: str
    run: str
    attempt: int
    worker: str | None
    conclusion: str | None = None
    ended: float | None = None
    doubt: str | None = None


class Controller(Protocol):
    """An authenticated control plane. Every operation raises ControllerError when it has no usable answer."""

    @property
    def identity(self) -> str:
        """Name the control plane and the worker definition, without credentials."""

    def start(self, correlation: str) -> None:
        """Ask for one new worker that carries the correlation. RefusedError means that none was started."""

    def find(self, correlation: str) -> str | None:
        """Return the run that carries the correlation, or None while there is none."""

    def status(self, run: str) -> Seen:
        """Read the current state of the run."""

    def cancel(self, run: str) -> None:
        """Ask for cancellation. An error means that it was not accepted. Repeating is safe and proves no ending."""


@dataclass(frozen=True)
class RemoteAttempt:
    """The identity of one remote attempt and its absolute Unix deadline."""

    run: str
    attempt: str
    deadline: float


@dataclass(frozen=True)
class Termination:
    """How the worker ended, if the control plane confirmed it. Finished says nothing about its outputs."""

    status: Literal["Incomplete", "Cancelled", "Finished"]
    reasons: tuple[str, ...]
    receipt: Path | None


def _sync(folder: Path) -> None:
    handle = os.open(folder, os.O_RDONLY)
    try:
        os.fsync(handle)
    finally:
        os.close(handle)


def _save(path: Path, data: dict[str, Any]) -> None:
    # Reach the disk before the caller acts on the record. The supervisor lock makes the pending name unique.
    pending = path.with_suffix(".pending")
    with pending.open("w", encoding="utf-8") as stream:
        json.dump(data, stream, sort_keys=True, indent=2, allow_nan=False)
        stream.flush()
        os.fsync(stream.fileno())
    pending.replace(path)
    _sync(path.parent)


def _load(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


@contextmanager
def _locked(folder: Path) -> Iterator[None]:
    # The kernel releases the lock when its owner dies, so a restart needs no cleanup.
    with (folder / "lock").open("w") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def _look(folder: Path, plan: dict[str, Any], controller: Controller) -> Seen | None:
    """Read the status and bind the remote identity the first time it is seen."""
    bound = _load(folder / "run.json")
    run = bound["run"] if bound else controller.find(plan["correlation"])
    if run is None:
        return None
    seen = controller.status(run)
    known = bound or {"run": run, "attempt": seen.attempt, "worker": None}
    message = "The answer names another run, attempt or worker"
    if (seen.correlation, seen.run, seen.attempt) != (plan["correlation"], known["run"], known["attempt"]):
        raise ControllerError(message)
    moved = known["worker"] not in (None, seen.worker)
    if seen.conclusion and moved:
        raise ControllerError(message)
    if seen.conclusion and seen.worker is None:
        message = "The ended run names no worker"
        raise ControllerError(message)
    if moved:
        # The run is still the recorded one, so it can be cancelled. Its first worker stays bound for the receipt.
        seen = replace(seen, worker=known["worker"], doubt=seen.doubt or message)
    now = {**known, "worker": seen.worker}
    if now != bound:
        _save(folder / "run.json", now)
    return seen


def _confirm(folder: Path, plan: dict[str, Any], seen: Seen) -> Termination:
    intent = _load(folder / "cancel.json")
    status: Literal["Cancelled", "Finished"] = "Cancelled" if seen.conclusion == "cancelled" else "Finished"
    reasons = []
    # A control plane may cut the time to whole seconds, so an ending in the deadline's own second counts as late.
    if seen.ended is None or seen.ended >= math.floor(plan["deadline"]):
        reasons.append("The worker ended after the deadline")
    if status == "Cancelled" and intent is None:
        reasons.append("Cancelled without a request from this supervisor")
    if intent and seen.ended is not None and seen.ended < math.floor(intent["at"]):
        reasons.append("The worker ended before the cancellation was requested")
    receipt = {
        **plan,
        "remote": {"run": seen.run, "attempt": seen.attempt, "worker": seen.worker},
        "status": status,
        "conclusion": seen.conclusion,
        "ended": seen.ended,
        "cancel": intent,
        "reasons": reasons,
    }
    _save(folder / "termination.json", receipt)
    return Termination(status, tuple(reasons), folder / "termination.json")


def _intend(folder: Path, reason: str) -> None:
    if not (folder / "cancel.json").exists():
        _save(folder / "cancel.json", {"reason": reason, "at": time.time()})


def _watch(
    folder: Path, plan: dict[str, Any], controller: Controller, limits: tuple[float, float], *, cancel: bool = False
) -> Termination:
    confirm, poll = limits
    # Within one process a clock that is set back cannot extend the deadline.
    end = time.monotonic() + (plan["deadline"] - time.time())
    limit: float | None = None
    sent = False
    while True:
        seen = None
        # A full disk must not end the supervision either, so a failed save is a reason to try again.
        try:
            if cancel:
                _intend(folder, "requested")
            seen = _look(folder, plan, controller)
            if seen and seen.conclusion:
                return _confirm(folder, plan, seen)
            reason = "Cancellation is not confirmed" if seen else "No remote run carries this correlation"
            reason = seen.doubt if seen and seen.doubt else reason
        except (ControllerError, OSError) as error:
            reason = str(error)
        # Decide after the read, which can outlast the deadline.
        left = min(plan["deadline"] - time.time(), end - time.monotonic())
        if limit is None and (left <= 0 or cancel or (folder / "cancel.json").exists()):
            limit = time.monotonic() + confirm
        if limit is not None:
            if seen and not sent:
                try:
                    _intend(folder, "deadline")
                    controller.cancel(seen.run)
                    sent = True
                except (ControllerError, OSError) as error:
                    reason = str(error)
            left = limit - time.monotonic()
            if left <= 0:
                return Termination("Incomplete", (reason,), None)
        time.sleep(min(poll, left, _NAP))


def _finite(value: object) -> bool:
    try:
        return type(value) in (int, float) and math.isfinite(value)  # type: ignore[arg-type]
    except OverflowError:
        return False


def _limits(confirm: float, poll: float) -> tuple[float, float]:
    if not _finite(confirm) or confirm < 0 or not _finite(poll) or poll <= 0:
        message = "Expected a finite confirm of at least 0 and a finite poll above 0"
        raise ValueError(message)
    return confirm, poll


def supervise_remote(
    attempt: RemoteAttempt, controller: Controller, records: Path, *, confirm: float = 600, poll: float = 15
) -> Termination:
    """Launch one remote worker and watch it until its ending is confirmed.

    Use a trusted existing records directory. The call cancels the worker at the deadline and then waits at most
    `confirm` seconds for proof, plus the requests under way. Reusing an attempt in the same run raises
    FileExistsError. After a crash or an Incomplete result call resume_remote, which never launches.
    """
    for name in (attempt.run, attempt.attempt):
        if not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]*", name):
            message = "Expected a safe run and attempt identity"
            raise ValueError(message)
    if not _finite(attempt.deadline) or attempt.deadline <= time.time():
        message = "Expected a finite absolute deadline in the future"
        raise ValueError(message)
    limits = _limits(confirm, poll)
    records = records.resolve(strict=True)
    folder = records / attempt.run / attempt.attempt
    folder.parent.mkdir(exist_ok=True)
    folder.mkdir()
    _sync(folder.parent)
    _sync(records)
    correlation = uuid4().hex
    plan = {
        "run": attempt.run,
        "attempt": attempt.attempt,
        "deadline": float(attempt.deadline),
        "controller": controller.identity,
        "correlation": correlation,
    }
    with _locked(folder):
        _save(folder / "plan.json", plan)
        failure = None
        try:
            controller.start(correlation)
        except RefusedError as error:
            return Termination("Incomplete", (str(error),), None)
        except ControllerError as error:
            # The request may still have arrived, so only the search for the correlation can tell.
            failure = str(error)
        done = _watch(folder, plan, controller, limits)
        if failure and not (folder / "run.json").exists():
            return replace(done, reasons=(*done.reasons, failure))
        return done


def resume_remote(
    folder: Path, controller: Controller, *, cancel: bool = False, confirm: float = 600, poll: float = 15
) -> Termination:
    """Take over a recorded attempt with its original deadline, and cancel it now if asked.

    A confirmed ending is returned from its receipt. A second supervisor on the same folder raises BlockingIOError.
    """
    limits = _limits(confirm, poll)
    plan = _load(folder / "plan.json")
    if plan is None or plan["controller"] != controller.identity:
        message = "Expected a recorded attempt and its original controller"
        raise ValueError(message)
    with _locked(folder):
        ending = _load(folder / "termination.json")
        if ending is not None:
            return Termination(ending["status"], tuple(ending["reasons"]), folder / "termination.json")
        return _watch(folder, plan, controller, limits, cancel=cancel)
