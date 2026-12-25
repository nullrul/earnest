"""Bind a single local attempt to a deadline, independently checked files and a current Earnest check."""

from __future__ import annotations

import json
import math
import os
import re
import signal
import stat
import subprocess
import sys
import time
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import current_thread, main_thread
from typing import TYPE_CHECKING, Any, Literal
from uuid import uuid4

import pytest

from earnest import cli, evidence, lean, outputs, reporter, specs
from earnest.index import digest, encode


if TYPE_CHECKING:
    from collections.abc import Callable


_Status = Literal["Incomplete", "Failed", "Complete"]
_Argv = tuple[str, ...]
_Check = dict[str, Any]
_ASSESSMENT_CHANGED = "Saved assessment changed or unreadable"
_NOT_RESTORED = "Saved assessment not restored, restore it before another attempt"
_OBSERVE = """
import json, sys
sys.path.insert(0, sys.argv[1])
from earnest.cli import observe_check
raise SystemExit(observe_check(sys.argv[2], json.loads(sys.argv[3])))
"""


@dataclass(frozen=True)
class Attempt:
    """One local worker, its absolute Unix deadline and the files required for validation."""

    run: str
    attempt: str
    worker: str
    deadline: float
    command: _Argv
    inputs: tuple[Path, ...]
    outputs: tuple[outputs.Output, ...]


@dataclass(frozen=True)
class Completion:
    """The decision for this attempt and the path of its independent receipt."""

    status: _Status
    reasons: tuple[str, ...]
    receipt: Path


@dataclass(frozen=True)
class _Plan:
    job: Attempt
    project: Path
    change: str | None
    folder: Path
    end: float
    expected: cli.CheckPlan
    inputs: dict[str, str | None]
    assessment: str | None
    saved: bytes | None
    correlation: str = field(default_factory=lambda: uuid4().hex)

    def remaining(self) -> float:
        return min(self.job.deadline - time.time(), self.end - time.monotonic())

    def identity(self) -> dict[str, str]:
        job = self.job
        return {"run": job.run, "attempt": job.attempt, "worker": job.worker, "correlation": self.correlation}


@dataclass
class _Observed:
    worker_exit: int | None = None
    files: dict[str, dict[str, str | None]] = field(default_factory=dict)
    check: _Check | None = None
    stops: list[str] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)
    gaps: list[str] = field(default_factory=list)


def _validate(job: Attempt) -> None:
    for name in (job.run, job.attempt, job.worker):
        if not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]*", name):
            message = "Expected a safe run, attempt and worker identity"
            raise ValueError(message)
    if not isinstance(job.command, tuple) or not job.command:
        message = "Expected worker arguments"
        raise ValueError(message)
    _validate_launch(job)
    outputs.validate_outputs(job.outputs)


def _validate_launch(job: Attempt) -> None:
    """Check what a caller supplies to every kind of attempt. The command is already a tuple with an executable."""
    if type(job.deadline) not in (int, float) or not math.isfinite(job.deadline):
        message = "Expected a finite absolute deadline"
        raise ValueError(message)
    argv = job.command
    if any(not isinstance(a, str) or "\0" in a for a in argv):
        message = "Expected worker arguments"
        raise ValueError(message)
    if not Path(argv[0]).is_absolute():
        message = "Expected an absolute worker executable"
        raise ValueError(message)
    if not isinstance(job.inputs, tuple) or not all(
        isinstance(path, Path) and path.is_absolute() for path in job.inputs
    ):
        message = "Expected absolute declared input paths"
        raise ValueError(message)


def _replace(path: Path, data: bytes) -> None:
    with TemporaryDirectory(dir=path.parent) as stage:
        pending = Path(stage) / path.name
        pending.write_bytes(data)
        pending.replace(path)


def _publish(path: Path, data: dict[str, object]) -> None:
    _replace(path, encode(data))


def _command(argv: _Argv) -> str:
    return digest(json.dumps(argv).encode())


def _inputs(job: Attempt) -> dict[str, str | None]:
    return {str(path): outputs.fingerprint(path) for path in job.inputs}


def _assessment(project: Path) -> str | None:
    """Return the version of the saved assessment: None without one, and an empty text if it cannot be read safely."""
    path = project / reporter.RECORD
    if version := outputs.fingerprint(path):
        return version
    try:
        path.lstat()
    except (FileNotFoundError, NotADirectoryError):
        return None
    except OSError:  # it may be there
        return ""
    return ""


def _launch_assessment(project: Path) -> tuple[str | None, bytes | None]:
    """Return the version at launch with the bytes that it names, which a tampering worker's edit is replaced with."""
    version = _assessment(project)
    if not version:
        return version, None
    saved = (project / reporter.RECORD).read_bytes()
    return (version, saved) if digest(saved) == version else ("", None)


def _protect_assessment(plan: _Plan, observed: _Observed) -> None:
    """Stop an attempt that changed the saved assessment and put the old one back, since a later check would trust it."""
    observed.stops.append(_NOT_RESTORED)  # an interrupt from here on leaves this warning
    if _assessment(plan.project) != plan.assessment:
        observed.stops.insert(-1, _ASSESSMENT_CHANGED)
        try:
            _restore_assessment(plan)
        except OSError as error:
            observed.stops[-1] = f"{_NOT_RESTORED}: {error}"
            return
    observed.stops.remove(_NOT_RESTORED)


def _restore_assessment(plan: _Plan) -> None:
    path = plan.project / reporter.RECORD
    folder = path.parent
    if folder.is_symlink() or not folder.is_dir():
        folder.unlink(missing_ok=True)
    if plan.saved is not None:
        folder.mkdir(exist_ok=True)
    if folder.exists():
        folder.chmod(folder.stat().st_mode | stat.S_IRWXU)  # the worker may have locked the folder
    if plan.saved is None:
        path.unlink(missing_ok=True)
    else:
        _replace(path, plan.saved)


def _reserve(project: Path, job: Attempt, records: Path, change: str | None) -> _Plan:
    _validate(job)
    end = time.monotonic() + (job.deadline - time.time())
    run = records / job.run
    if not records.is_dir() or run.is_relative_to(project) or run.is_symlink():
        message = "Expected an independent records directory outside the project"
        raise ValueError(message)
    expected = cli.plan_check(project, change)
    folder = run / job.attempt
    run.mkdir(exist_ok=True)
    folder.mkdir()
    (folder / "out").mkdir()
    plan = _Plan(job, project, change, folder, end, expected, _inputs(job), *_launch_assessment(project))
    _publish(
        folder / "plan.json",
        {
            **plan.identity(),
            "deadline": job.deadline,
            "command": _command(job.command),
            "inputs": plan.inputs,
            "assessment": plan.assessment,
            "outputs": {item.path: _command(item.validator) for item in job.outputs},
            "plan": expected,
        },
    )
    return plan


def _stop(child: subprocess.Popen[bytes]) -> None:
    # Every member gets the grace, not the leader alone: a check behind a shell must still end its runner, which has a
    # session of its own that the kill below cannot reach. The group's ID stays taken while it has a member, so signal 0
    # finds the ones that a reaped leader left. A zombie that nobody reaps counts too, for no longer than the grace.
    # macOS refuses with EPERM when only zombies are left.
    refused = (ProcessLookupError, PermissionError)
    end = time.monotonic() + 2
    try:
        with suppress(*refused):
            os.killpg(child.pid, signal.SIGTERM)
            with suppress(subprocess.TimeoutExpired):
                child.communicate(timeout=2)
            while time.monotonic() < end:
                os.killpg(child.pid, 0)
                time.sleep(0.02)
    finally:  # also after a second interrupt: a member that ignores SIGTERM can outlive the leader
        with suppress(*refused):
            os.killpg(child.pid, signal.SIGKILL)
    child.wait()


def _run(
    argv: _Argv,
    plan: _Plan | _CounterAttempt,
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    stdout: int = subprocess.PIPE,
) -> tuple[int | None, bytes]:
    """Run argv until the deadline, by default in the output folder and with nothing of the caller's environment."""
    if plan.remaining() <= 0:
        return None, b""
    try:
        process = subprocess.Popen(  # noqa: S603
            argv,
            cwd=cwd or plan.folder / "out",
            env={"PATH": os.defpath, "PYTHONDONTWRITEBYTECODE": "1"} if env is None else env,
            stdin=subprocess.DEVNULL,
            stdout=stdout,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError:
        return None, b""
    with process:
        try:
            data, _ = process.communicate(timeout=max(0, plan.remaining()))
        except BaseException as error:
            _stop(process)
            if isinstance(error, subprocess.TimeoutExpired):
                return None, b""
            raise
        if plan.remaining() <= 0:
            return None, b""
        return process.returncode, data or b""


def _shape(value: object, schema: dict[str, type]) -> bool:
    return (
        isinstance(value, dict)
        and value.keys() == schema.keys()
        and all(type(value[key]) is kind for key, kind in schema.items())
    )


def _matches(check: _Check, plan: _Plan, code: int) -> bool:
    # Require the child's exact wire format before keeping any facts in the receipt.
    schema: dict[str, type] = {
        "correlation": str,
        "plan": dict,
        "exit": int,
        "binding": str,
        "pending": bool,
        "outcomes": list,
        "verdicts": list,
        "mutations": dict,
        "equivalents": list,
        "unchecked": list,
    }
    outcome: dict[str, type] = {"case": int, "node": str, "status": str, "hits": int}
    verdict: dict[str, type] = {"subject": str, "question": str, "result": str, "author": str}
    return (
        _shape(check, schema)
        and check["correlation"] == plan.correlation
        and json.dumps(check["plan"], sort_keys=True) == json.dumps(plan.expected, sort_keys=True)
        and check["exit"] == code
        and all(_shape(row, outcome) for row in check["outcomes"])
        and all(_shape(row, verdict) for row in check["verdicts"])
        and all(value in ("passed", "failed", "cleared") for value in check["mutations"].values())
        and all(type(note) is str for note in [*check["equivalents"], *check["unchecked"]])
    )


def _observe(plan: _Plan, observed: _Observed) -> _Check | None:
    package = str(Path(__file__).resolve().parents[1])
    argv = (sys.executable, "-I", "-c", _OBSERVE, package, plan.correlation, json.dumps(plan.change))
    code, data = _run(argv, plan, cwd=plan.project, env=dict(os.environ))
    if code is None:
        return None
    if code < 0:
        observed.stops.append(f"Check interrupted by signal {-code}")
        return None
    if code == cli.OBSERVED_INTERRUPT:
        observed.stops.append("Check interrupted")
    try:
        check: _Check = json.loads(data, object_pairs_hook=reporter.unique)
    except (ValueError, RecursionError):
        return None
    return check if _matches(check, plan, code) else None


def _cases(expected: cli.CheckPlan, rows: list[_Check], observed: _Observed) -> None:
    cases = expected["cases"]
    seen: set[tuple[int, str]] = set()
    examples: set[int] = set()
    bdd_nodes: set[str] = set()
    passed: set[int] = set()
    for row in rows:
        number, node = row["case"], row["node"]
        if not 0 <= number < len(cases) or not cli.matches_case_node(cases[number], node):
            observed.gaps.append("Missing or unrelated mandatory test result")
            continue
        if cases[number]["kind"] == "bdd":
            if number in examples or node in bdd_nodes:
                observed.gaps.append("Ambiguous BDD execution")
            examples.add(number)
            bdd_nodes.add(node)
        if (number, node) in seen:
            observed.gaps.append("Duplicate mandatory test result")
        seen.add((number, node))
        if row["status"] == "failed":
            observed.failures.append(f"Mandatory test failed: {node}")
        elif row["status"] == "passed" and row["hits"] > 0:
            passed.add(number)
        else:
            observed.gaps.append(f"No measured pass for {node}")
    if not cases or len(passed) != len(cases):
        observed.gaps.append("Mandatory test evidence incomplete")


def _judgements(requirements: list[str], rows: list[_Check], observed: _Observed) -> None:
    needed = {(subject, question) for subject in requirements for question in ("implemented", "tested")}
    for row in rows:
        pair = row["subject"], row["question"]
        if pair not in needed or row["author"] not in ("judge", "maintainer"):
            observed.gaps.append("Unmatched or duplicate verdict")
            continue
        needed.remove(pair)
        if row["result"] == "not-satisfied":
            observed.failures.append(f"{pair[0]} {pair[1]} not satisfied")
        elif row["result"] != "satisfied":
            observed.gaps.append("Unrecognized verdict")
    if needed:
        observed.gaps.append("Missing required verdicts")


def _evaluate(expected: cli.CheckPlan, observed: _Observed) -> None:
    check = observed.check
    if check is None or not re.fullmatch(r"sha256:[0-9a-f]{64}", check["binding"]):
        observed.gaps.append("No matching current check")
        return
    requirements = expected["requirements"]
    if not requirements or check["pending"]:
        observed.gaps.append("Empty or pending obligations")
    if check["exit"] != 0:
        observed.gaps.append(f"Earnest check exited {check['exit']}")
    _cases(expected, check["outcomes"], observed)
    _judgements(requirements, check["verdicts"], observed)
    observed.failures.extend(check["unchecked"])
    mutations = check["mutations"]
    if mutations.keys() != set(requirements):
        observed.gaps.append("Missing or unrelated mutation evidence")
    for subject in requirements:
        if mutations.get(subject) == "failed":
            observed.failures.append(f"Mutation check failed for {subject}")


def _changed(plan: _Plan, observed: _Observed) -> bool:
    try:
        current = cli.plan_check(plan.project, plan.change)
    except (OSError, specs.SpecsError, reporter.RecordError, evidence.EvidenceError):
        current = None
    if current != plan.expected:
        observed.stops.append("Project inputs or obligations changed")
    # The scan itself can outlast the versions that the validators inspected.
    if _inputs(plan.job) != plan.inputs:
        observed.stops.append("Declared validator inputs changed")
    for name, result in observed.files.items():
        if result["version"] != outputs.fingerprint(plan.folder / "out" / name):
            observed.stops.append(f"Output changed: {name}")
    return bool(observed.stops)


def _inspect(plan: _Plan, observed: _Observed) -> None:
    def validate(argv: _Argv) -> tuple[int | None, bytes]:
        if _inputs(plan.job) != plan.inputs:
            return None, b""
        return _run(argv, plan)

    try:
        observed.files = outputs.verify(plan.folder / "out", plan.job.outputs, validate)
    finally:
        # The check trusts the saved answers, and the input version leaves them out. Later the check itself replaces them.
        _protect_assessment(plan, observed)
    if observed.stops:
        return
    if _changed(plan, observed):
        return
    for name, result in observed.files.items():
        if result["status"] == "rejected":
            observed.failures.append(f"Rejected output: {name}")
        elif result["status"] != "accepted" or not result["version"]:
            observed.gaps.append(f"Output {name}: {result['status']}")
    if plan.remaining() > 0:
        observed.check = _observe(plan, observed)
    if not _changed(plan, observed):
        _evaluate(plan.expected, observed)


def _execute(plan: _Plan, observed: _Observed) -> None:
    if plan.remaining() <= 0:
        observed.stops.append("Attempt deadline expired")
        return
    if None in plan.inputs.values():
        observed.gaps.append("Declared validator input unavailable")
        return
    if plan.assessment == "":  # without a version and a copy, nothing would show or undo an edit
        observed.stops.append(_ASSESSMENT_CHANGED)
        return
    try:
        code, _ = _run(plan.job.command, plan, stdout=subprocess.DEVNULL)
    finally:
        _protect_assessment(plan, observed)
    observed.worker_exit = code
    if code is None:
        observed.gaps.append("No worker terminal result")
    elif code < 0:
        observed.stops.append(f"Worker interrupted by signal {-code}")
    elif code:
        observed.failures.append(f"Worker exited {code}")
    elif plan.remaining() <= 0:
        observed.stops.append("Attempt deadline expired")
    else:
        _inspect(plan, observed)


def _decide(plan: _Plan, observed: _Observed) -> Completion:
    if plan.remaining() <= 0:
        observed.stops.append("Attempt deadline expired")
    reasons = tuple(dict.fromkeys([*observed.stops, *observed.failures, *observed.gaps]))
    status: _Status = "Incomplete" if reasons else "Complete"
    if observed.failures and not observed.stops:
        status = "Failed"
    receipt = plan.folder / "result.json"
    _publish(
        receipt,
        {
            **plan.identity(),
            "status": status,
            "reasons": reasons,
            "worker_exit": observed.worker_exit,
            "outputs": observed.files,
            "check": observed.check,
        },
    )
    return Completion(status, reasons, receipt)


def _interruptible(work: Callable[[], None], stops: list[str]) -> None:
    """Run work, and note a stop when an interrupt or a signal ends it. No decorator: mutmut would skip this function."""
    signals = (signal.SIGTERM, signal.SIGHUP) if current_thread() is main_thread() else ()
    changed = [sig for sig in signals if signal.getsignal(sig) is signal.SIG_DFL]
    for sig in changed:
        signal.signal(sig, signal.default_int_handler)
    try:
        work()
    except KeyboardInterrupt:
        stops.append("Attempt interrupted")
    finally:
        for sig in changed:
            signal.signal(sig, signal.SIG_DFL)


def supervise(project: Path, attempt: Attempt, records: Path, change: str | None = None) -> Completion:
    """Supervise one new local worker and independently check its artifacts and project.

    Use a trusted existing records directory outside the project. Supply absolute executable paths.
    Only the private Earnest check inherits the caller's environment and configured judge selector.
    Invalid plans raise ValueError. Reusing an attempt in the same run raises FileExistsError.
    """
    plan = _reserve(project.resolve(), attempt, records.resolve(), change)
    observed = _Observed()
    _interruptible(lambda: _execute(plan, observed), observed.stops)
    return _decide(plan, observed)


def _versioned(section: _Check, fields: set[str] | frozenset[str]) -> bool:
    return section.keys() == fields | {"status"} and all(
        isinstance(section[key], str) and re.fullmatch(r"sha256:[0-9a-f]{64}", section[key]) for key in fields
    )


def _counter_reply(data: bytes, binding: str, section: str) -> _Check | None:
    schema: dict[str, type] = {"binding": str, "proof": dict, section: dict, "reasons": list}
    try:
        reply: _Check = json.loads(data, object_pairs_hook=reporter.unique)
        encode(reply)  # a receipt repeats the reply, and Python parses deeper nesting than it can write
    except (ValueError, RecursionError):
        return None
    if (
        not _shape(reply, schema)
        or reply["binding"] != binding
        or not all(isinstance(s, str) for s in reply["reasons"])
    ):
        return None
    return reply


@dataclass
class _CounterAttempt:
    """Keep the plan and the independent checker observations outside the generator's output directory."""

    folder: Path
    job: Attempt
    end: float
    plan: _Check
    plan_version: str | None
    approved: str | None  # the only validation that the frozen review allows for the planned contract
    validation: _Check = field(default_factory=lambda: {"status": "unavailable"})
    proof: _Check = field(default_factory=lambda: {"status": "unavailable"})
    behavior: _Check = field(default_factory=lambda: {"status": "incomplete", "tests": [], "calls": [], "exit": None})
    reasons: list[str] = field(default_factory=list)
    stops: list[str] = field(default_factory=list)

    def remaining(self) -> float:
        return min(self.job.deadline - time.time(), self.end - time.monotonic())

    def current(self) -> bool:
        inputs = {key: outputs.fingerprint(Path(path)) for key, path in self.plan["inputs"].items()}
        changed = outputs.stale_fields(self.plan["versions"], inputs, required=outputs.COUNTER_INPUTS)
        if not self.plan_version or outputs.fingerprint(self.folder / "plan.json") != self.plan_version:
            changed.append("plan.json")
        candidate = self.plan["candidate"]
        if candidate is not None and outputs.fingerprint(Path(candidate)) != self.plan["candidateDigest"]:
            changed.append("submitted proof")
        if (
            "source" in self.proof
            and outputs.fingerprint(self.folder / "out" / self.plan["output"]) != self.proof["source"]
        ):
            changed.append(self.plan["output"])
        if changed:
            self.stops.append(f"Changed or unavailable versions: {', '.join(changed)}")
        if self.remaining() <= 0:
            self.stops.append("Attempt deadline expired")
        return not self.stops

    def request(self, argv: _Argv, section: str) -> _Check | None:
        if not self.current():
            return None
        code, data = _run(argv, self)
        reply = _counter_reply(data, self.plan["binding"], section) if code == 0 else None
        if reply is None:
            self.reasons.append(f"Missing or invalid {section} response")
        else:
            self.reasons.extend(reply["reasons"])
        return reply

    def generate(self) -> bool:
        reply = self.request(self.job.command, "validation")
        if reply is None:
            return False
        validation, proof = reply["validation"], reply["proof"]
        if validation in ({"status": "failed"}, {"status": "unavailable"}) and proof == {"status": "unavailable"}:
            self.validation = validation
            return False
        if validation.get("status") != "verified" or not _versioned(validation, {"fingerprint"}):
            self.reasons.append("Invalid contract validation metadata")
            return False
        if validation["fingerprint"] != self.approved:
            self.reasons.append("The contract has no matching validation and review")
            return False
        self.validation = validation
        if proof.keys() == {"status"} and proof["status"] in ("missing", "stale", "rejected", "unavailable"):
            self.proof = proof
        elif proof.get("status") != "generated" or not _versioned(proof, {"source"}):
            self.reasons.append("Invalid generated proof metadata")
        elif self.plan["candidate"] is not None and self.plan["candidateDigest"] != proof["source"]:
            self.reasons.append("Generated proof differs from submission")
        else:
            self.proof["source"] = proof["source"]
            return True
        return False

    def decision(self) -> str:
        if self.proof["status"] == "rejected" or self.behavior["status"] == "failed":
            return "rejected"
        return "accepted" if self.behavior["status"] == "passed" else "unavailable"

    def check(self, argv: _Argv) -> None:
        reply = self.request(argv, "behavior")
        if reply is None:
            return
        proof, behavior = reply["proof"], reply["behavior"]
        source = self.proof["source"]
        if (
            proof.get("status") in ("rejected", "stale", "unavailable")
            and proof.keys() <= {"status", "source"}
            and proof.get("source", source) == source
        ):
            self.proof.update(proof)
        elif proof.get("status") == "checked" and _versioned(proof, outputs.PROOF_FIELDS) and proof["source"] == source:
            if proof["toolchain"] != self.plan["versions"]["lean"]:
                self.reasons.append("Checked proof toolchain differs from the planned Lean executable")
                return
            self.proof = proof
            failures, gaps = outputs.assess_counter(self.plan, proof, behavior)
            if behavior.keys() - {"tests", "calls", "exit"}:
                gaps.append("Unexpected behavior metadata")
            self.reasons.extend([*failures, *gaps])
            self.behavior = {**behavior, "status": "failed" if failures else "incomplete" if gaps else "passed"}
            if type(behavior.get("exit")) is int and behavior["exit"] == pytest.ExitCode.INTERRUPTED:
                self.reasons.append("pytest interrupted after proof checking")
                self.behavior["status"] = "incomplete"
        else:
            self.reasons.append("Invalid or mismatched checked proof metadata")

    def execute(self) -> None:
        if not self.generate():
            return
        artifact = self.folder / "out" / self.plan["output"]
        before, version = outputs.current(artifact), outputs.fingerprint(artifact)
        if version is not None:
            self.check((*self.job.outputs[0].validator, str(artifact)))
        replaced = outputs.current(artifact) != before
        # A decision on the checked file says nothing about another one in its place, even with the same text.
        if version != self.proof["source"] or (replaced and self.decision() != "unavailable"):
            self.stops.append("Changed or unavailable proof artifact")

    def finish(self) -> _Check:
        status = "Incomplete"
        if not self.current():
            if self.proof["status"] == "checked":
                self.proof["status"] = "stale"
            self.behavior["status"] = "incomplete"
        elif self.validation["status"] == "failed" or self.decision() == "rejected":
            status = "Failed"
        elif self.decision() == "accepted" and not self.reasons:
            status = "Verified"
        if status != "Verified" and not self.reasons:
            self.reasons.append(
                f"Validation {self.validation['status']}, proof {self.proof['status']}, behavior {self.behavior['status']}"
            )
        result = {
            "attempt": self.job.attempt,
            "worker": self.job.worker,
            "binding": self.plan["binding"],
            "status": status,
            "reasons": list(dict.fromkeys([*self.stops, *self.reasons])),
            "versions": {
                **self.plan["versions"],
                "validation": self.validation.get("fingerprint"),
                **{key: self.proof.get(key) for key in outputs.PROOF_FIELDS},
            },
            "validation": self.validation,
            "proof": self.proof,
            "behavior": self.behavior,
        }
        _publish(self.folder / "result.json", result)
        return result


def supervise_counter(  # noqa: PLR0913
    project: Path,
    folder: Path,
    *,
    command: _Argv,
    inputs: dict[str, Path],
    cases: list[_Check],
    deadline: float,
    candidate: Path | None = None,
) -> _Check:
    """Check one counter proof and its declared executions in a fresh external attempt directory."""
    project = project.resolve()
    if folder.is_symlink() or folder.resolve().is_relative_to(project):
        message = "Expected a new independent directory outside the counter project"
        raise ValueError(message)
    folder = folder.resolve()
    if inputs.keys() != outputs.COUNTER_INPUTS or not command:
        message = "Expected the counter inputs and trusted command"
        raise ValueError(message)
    plan_path = folder / "plan.json"
    proof = outputs.Output("Proof.lean", (*command, "check", str(plan_path)))
    paths = tuple(inputs.values())
    job = Attempt(
        "capacity-counter",
        uuid4().hex,
        "proof-generator",
        deadline,
        (*command, "generate", str(plan_path)),
        paths if candidate is None else (*paths, candidate),
        (proof,),
    )
    # The names and the one output are fixed above, and only the command can spoil its checker's arguments.
    _validate_launch(job)
    end = time.monotonic() + (deadline - time.time())
    folder.mkdir()
    (folder / "out").mkdir()
    plan: _Check = {
        "run": job.run,
        "attempt": job.attempt,
        "worker": job.worker,
        "deadline": deadline,
        "project": str(project),
        "command": _command(job.command),
        "validator": _command(proof.validator),
        "inputs": {name: str(path) for name, path in inputs.items()},
        "versions": {name: outputs.fingerprint(path) for name, path in inputs.items()},
        "cases": cases,
        "output": proof.path,
        "candidate": str(candidate) if candidate is not None else None,
        "candidateDigest": outputs.fingerprint(candidate) if candidate is not None else None,
    }
    plan["binding"] = digest(json.dumps(plan, sort_keys=True).encode())
    approved = lean.approved(inputs["review"], plan["versions"])  # before the generator can reach the record
    _publish(plan_path, plan)
    attempt = _CounterAttempt(folder, job, end, plan, outputs.fingerprint(plan_path), approved)
    _interruptible(attempt.execute, attempt.stops)
    return attempt.finish()
