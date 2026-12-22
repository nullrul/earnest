"""Control one freshly dispatched GitHub Actions run through the installed `gh` and its existing login."""

import json
import os
import re
import subprocess
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from earnest.remote import ControllerError, RefusedError, Seen


_TITLE = "earnest "
_TIMEOUT = 60
_OK, _ACCEPTED, _EMPTY = 200, 202, 204
_REQUEST_TIMEOUT = 408
_OTHER = "GitHub answered for another run"
_FIRST = "Only the first attempt of a run counts"


def _get(data: object, name: str, kind: type) -> Any:  # noqa: ANN401
    value = data.get(name) if isinstance(data, dict) else None
    if type(value) is not kind:
        message = f"Malformed answer from GitHub: {name}"
        raise ControllerError(message)
    return value


def _ending(run: object, job: object) -> tuple[str | None, float | None]:
    """Return the job's conclusion once both the run and the job are completed."""
    if {_get(run, "status", str), _get(job, "status", str)} != {"completed"}:
        return None, None
    whole, own = _get(run, "conclusion", str), _get(job, "conclusion", str)
    # The job tells how the worker ended, as it can finish just before its run is cancelled. A cancellation needs both.
    if not own or (own == "cancelled" and whole != own):
        message = "The run and its job disagree about the ending"
        raise ControllerError(message)
    try:
        ended = datetime.fromisoformat(_get(job, "completed_at", str))
    except ValueError:
        ended = None
    if ended is None or ended.tzinfo is None:
        message = "Malformed answer from GitHub: completed_at"
        raise ControllerError(message)
    return own, ended.timestamp()


@dataclass(frozen=True)
class GitHubActions:
    """A workflow on github.com with one job, one `correlation` input and the run name `earnest <correlation>`."""

    repo: str
    workflow: str
    ref: str
    gh: str

    def __post_init__(self) -> None:
        """Refuse values that could change the request path."""
        name = r"[A-Za-z0-9_][A-Za-z0-9._-]*"
        if (
            not re.fullmatch(f"{name}/{name}", self.repo)
            or not re.fullmatch(rf"{name}\.ya?ml", self.workflow)
            or not self.ref
            or not Path(self.gh).is_absolute()
        ):
            message = "Expected owner/repo, a workflow file name, a ref and an absolute gh path"
            raise ValueError(message)

    @property
    def identity(self) -> str:
        """Name the workflow and the ref it runs from."""
        return f"github-actions:{self.repo}/{self.workflow}@{self.ref}"

    def _call(self, method: str, path: str, body: dict[str, Any] | None = None) -> tuple[int, bytes]:
        argv = [self.gh, "api", "--hostname", "github.com", "--include", "--method", method]
        argv += ["--header", "X-GitHub-Api-Version: 2022-11-28", *(["--input", "-"] if body else [])]
        # These two make gh color the answer even without a terminal.
        env = {key: value for key, value in os.environ.items() if key not in ("GH_FORCE_TTY", "CLICOLOR_FORCE")}
        try:
            done = subprocess.run(  # noqa: S603
                [*argv, f"/repos/{self.repo}/actions/{path}"],
                input=json.dumps(body).encode() if body else b"",
                capture_output=True,
                timeout=_TIMEOUT,
                env=env | {"NO_COLOR": "1"},
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            message = "No answer from gh"
            raise ControllerError(message) from None
        head, _, content = done.stdout.partition(b"\r\n\r\n")
        status = re.match(rb"HTTP/[0-9.]+ (\d{3})\b", head)
        if status is None:
            message = "No answer from GitHub"
            raise ControllerError(message)
        return int(status[1]), content

    def _read(self, path: str) -> dict[str, Any]:
        code, content = self._call("GET", path)
        if code != _OK:
            message = f"GitHub refused a status read: HTTP {code}"
            raise ControllerError(message)
        try:
            data: object = json.loads(content)
        except (ValueError, RecursionError):
            data = None
        if not isinstance(data, dict):
            message = "Malformed answer from GitHub"
            raise ControllerError(message)
        return data

    def _send(self, path: str, accepted: tuple[int, ...], body: dict[str, Any] | None = None) -> None:
        code, _ = self._call("POST", path, body)
        if code not in accepted:
            message = f"GitHub refused a request: HTTP {code}"
            # A request that timed out or met a server error may still have been carried out.
            definite = 400 <= code < 500 and code != _REQUEST_TIMEOUT  # noqa: PLR2004
            raise (RefusedError if definite else ControllerError)(message)

    def start(self, correlation: str) -> None:
        """Dispatch the workflow once."""
        body = {"ref": self.ref, "inputs": {"correlation": correlation}}
        self._send(f"workflows/{self.workflow}/dispatches", (_OK, _EMPTY), body)

    def find(self, correlation: str) -> str | None:
        """Find the dispatched run by its exact title among the newest hundred."""
        data = self._read(f"workflows/{self.workflow}/runs?event=workflow_dispatch&per_page=100")
        title = _TITLE + correlation
        found = [
            run
            for run in _get(data, "workflow_runs", list)
            if isinstance(run, dict) and run.get("display_title") == title
        ]
        if len(found) > 1:
            message = "Several runs carry this correlation"
            raise ControllerError(message)
        return str(_get(found[0], "id", int)) if found else None

    def _job(self, run: str, state: dict[str, Any]) -> tuple[str | None, str | None, float | None]:
        """Read the worker and the ending from the only job of the first attempt."""
        jobs = self._read(f"runs/{run}/attempts/1/jobs?per_page=100")
        rows = _get(jobs, "jobs", list)
        if any(_get(job, "run_attempt", int) != 1 for job in rows):
            raise ControllerError(_FIRST)
        if any(str(_get(job, "run_id", int)) != run for job in rows):
            raise ControllerError(_OTHER)
        if not rows and _get(state, "status", str) != "completed":
            return None, None, None
        if len(rows) != 1 or _get(jobs, "total_count", int) != 1:
            message = "Expected a run with one job"
            raise ControllerError(message)
        # GitHub reports no runner, or runner 0, until one has taken the job.
        worker = str(_get(rows[0], "runner_id", int)) if rows[0].get("runner_id") else None
        return worker, *_ending(state, rows[0])

    def status(self, run: str) -> Seen:
        """Read the run and its only job, both from the first attempt."""
        state = self._read(f"runs/{run}")
        if str(_get(state, "id", int)) != run:
            raise ControllerError(_OTHER)
        if _get(state, "run_attempt", int) != 1:
            raise ControllerError(_FIRST)
        correlation = _get(state, "display_title", str).removeprefix(_TITLE)
        try:
            return Seen(correlation, run, 1, *self._job(run, state))
        except ControllerError as error:
            # The run alone is enough to cancel it. A completed run has nothing left to cancel.
            if state.get("status") == "completed":
                raise
            return Seen(correlation, run, 1, None, doubt=str(error))

    def cancel(self, run: str) -> None:
        """Ask for cancellation. Only 202 accepts it. After 409 the caller reads the status and asks again."""
        self._send(f"runs/{run}/cancel", (_ACCEPTED,))
