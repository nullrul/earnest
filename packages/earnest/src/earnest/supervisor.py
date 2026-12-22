"""Bind a single local attempt to a deadline, independently checked files and a current Earnest check."""

from __future__ import annotations

import json
import math
import os
import re
import signal
import subprocess
import sys
import time
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import current_thread, main_thread
from typing import Any, Literal
from uuid import uuid4

from earnest import cli, evidence, outputs, reporter, specs
from earnest.index import digest


_Status = Literal["Incomplete", "Failed", "Complete"]
_Argv = tuple[str, ...]
_Check = dict[str, Any]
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
    if type(job.deadline) not in (int, float) or not math.isfinite(job.deadline):
        message = "Expected a finite absolute deadline"
        raise ValueError(message)
    argv = job.command
    if not isinstance(argv, tuple) or not argv or any(not isinstance(a, str) or "\0" in a for a in argv):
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
    outputs.validate_outputs(job.outputs)


def _publish(path: Path, data: dict[str, object]) -> None:
    with TemporaryDirectory(dir=path.parent) as stage:
        pending = Path(stage) / path.name
        pending.write_text(json.dumps(data, sort_keys=True, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        pending.replace(path)


def _command(argv: _Argv) -> str:
    return digest(json.dumps(argv).encode("ascii"))


def _inputs(job: Attempt) -> dict[str, str | None]:
    return {str(path): outputs.fingerprint(path) for path in job.inputs}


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
    plan = _Plan(job, project, change, folder, end, expected, _inputs(job))
    _publish(
        folder / "plan.json",
        {
            **plan.identity(),
            "deadline": job.deadline,
            "command": _command(job.command),
            "inputs": plan.inputs,
            "outputs": {item.path: _command(item.validator) for item in job.outputs},
            "plan": expected,
        },
    )
    return plan


def _stop(child: subprocess.Popen[bytes]) -> None:
    # Let the check unwind its separate runner session before enforcing the local group limit.
    if child.returncode is not None:
        return
    with suppress(ProcessLookupError):
        os.killpg(child.pid, signal.SIGTERM)
        try:
            child.communicate(timeout=2)
        except subprocess.TimeoutExpired:
            if child.returncode is None:
                os.killpg(child.pid, signal.SIGKILL)
    child.wait()


def _run(argv: _Argv, plan: _Plan, *, check: bool = False, capture: bool = True) -> tuple[int | None, bytes]:
    if plan.remaining() <= 0:
        return None, b""
    try:
        process = subprocess.Popen(  # noqa: S603
            argv,
            cwd=plan.project if check else plan.folder / "out",
            env=dict(os.environ) if check else {"PATH": os.defpath, "PYTHONDONTWRITEBYTECODE": "1"},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE if capture else subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError:
        return None, b""
    with process:
        try:
            stdout, _ = process.communicate(timeout=max(0, plan.remaining()))
        except BaseException as error:
            _stop(process)
            if isinstance(error, subprocess.TimeoutExpired):
                return None, b""
            raise
        if plan.remaining() <= 0:
            return None, b""
        return process.returncode, stdout or b""


def _unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        message = "Duplicate check fact"
        raise ValueError(message)
    return result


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
        and all(value in ("passed", "failed") for value in check["mutations"].values())
    )


def _observe(plan: _Plan, observed: _Observed) -> _Check | None:
    package = str(Path(__file__).resolve().parents[1])
    argv = (sys.executable, "-I", "-c", _OBSERVE, package, plan.correlation, json.dumps(plan.change))
    code, data = _run(argv, plan, check=True)
    if code is None:
        return None
    if code < 0:
        observed.stops.append(f"Check interrupted by signal {-code}")
        return None
    if code == cli.OBSERVED_INTERRUPT:
        observed.stops.append("Check interrupted")
    try:
        check: _Check = json.loads(data, object_pairs_hook=_unique)
    except (ValueError, RecursionError):
        return None
    return check if _matches(check, plan, code) else None


def _matches_node(case: cli.CasePlan, node: str) -> bool:
    if case["kind"] == "bdd":
        # The observed child binds the executable to a specific feature, scenario and example.
        return bool(case["scenario"] and case["example"] and "::" in node)
    return bool(node and evidence.test_name(node) == case["node"])


def _cases(expected: cli.CheckPlan, rows: list[_Check], observed: _Observed) -> None:
    cases = expected["cases"]
    seen: set[tuple[int, str]] = set()
    examples: set[int] = set()
    bdd_nodes: set[str] = set()
    passed: set[int] = set()
    for row in rows:
        number, node = row["case"], row["node"]
        if not 0 <= number < len(cases) or not _matches_node(cases[number], node):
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
    mutations = check["mutations"]
    if mutations.keys() != set(requirements):
        observed.gaps.append("Missing or unrelated mutation evidence")
    for subject in requirements:
        if mutations.get(subject) == "failed":
            observed.failures.append(f"Mutation survived for {subject}")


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

    observed.files = outputs.verify(plan.folder / "out", plan.job.outputs, validate)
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
    code, _ = _run(plan.job.command, plan, capture=False)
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


def supervise(project: Path, attempt: Attempt, records: Path, change: str | None = None) -> Completion:
    """Supervise one new local worker and independently check its artifacts and project.

    Use a trusted existing records directory outside the project. Supply absolute executable paths.
    Only the private Earnest check inherits the caller's environment and configured judge selector.
    Invalid plans raise ValueError. Reusing an attempt in the same run raises FileExistsError.
    """
    plan = _reserve(project.resolve(), attempt, records.resolve(), change)
    observed = _Observed()
    signals = (signal.SIGTERM, signal.SIGHUP) if current_thread() is main_thread() else ()
    changed = [sig for sig in signals if signal.getsignal(sig) is signal.SIG_DFL]
    for sig in changed:
        signal.signal(sig, signal.default_int_handler)
    try:
        _execute(plan, observed)
    except KeyboardInterrupt:
        observed.stops.append("Attempt interrupted")
    finally:
        for sig in changed:
            signal.signal(sig, signal.SIG_DFL)
    return _decide(plan, observed)
