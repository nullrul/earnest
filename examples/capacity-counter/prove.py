"""Generate, check and exercise the capacity proof in one supervised attempt."""

import argparse
import inspect
import json
import shutil
import sys
import time
from collections.abc import Callable
from contextlib import chdir, redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import pytest
import validate
from earnest import lean, outputs, specs, supervisor
from earnest.adapters import gherkin
from earnest.index import Source, build_index, digest

ROOT = Path(__file__).resolve().parent
_MISSING = ROOT / ".no-lean"
_TEST = "tests/test_counter.py"
_FEATURE = "tests/remaining.feature"
_UNIT_ID = "capacity-req-1"
_THEOREM = """
theorem remaining_correct (capacity occupied : Nat) :
    accepts capacity occupied (remaining capacity occupied) := by
  unfold accepts remaining
  split
  · rename_i h
    exact Nat.sub_add_cancel (Nat.le_of_lt h)
  · rename_i h
    exact Nat.sub_eq_zero_of_le (Nat.le_of_not_gt h)
"""
# The supervisor strips the environment. Preserve the active virtual environment and
# load the exact package and example selected by the parent, including for a wheel.
_CHILD = """
import runpy, sys
from pathlib import Path
sys.path[:0] = [str(Path(sys.argv[2]).parent), sys.argv[1]]
runpy.run_path(sys.argv[2])["_child"](*sys.argv[3:])
"""
Packet = dict[str, Any]


def run(folder: Path, candidate: Path | None, deadline: float) -> Packet:
    """Declare the five obligations independently of which tests are present."""
    executable = shutil.which("lean")
    inputs = {
        "spec": validate.SPEC,
        "challenges": validate.CASES,
        "contract": validate.FROZEN / "Contract.lean",
        "review": validate.FROZEN / "validation.json",
        "counter": ROOT / "Counter.lean",
        "feature": ROOT / _FEATURE,
        "tests": ROOT / _TEST,
        "validate": ROOT / "validate.py",
        "generator": ROOT / "prove.py",
        "lean": Path(executable).resolve() if executable else _MISSING,
        "checker": Path(lean.__file__).resolve(),
    }
    required = {_UNIT_ID: ("Last slot", 17, 16, 1), **validate._SCENARIOS}
    cases = [
        {
            "node": f"{_TEST}::test_{title.lower().replace(' ', '_')}",
            "id": key,
            "title": title,
            "args": [capacity, occupied],
            "expected": expected,
        }
        for key, (title, capacity, occupied, expected) in required.items()
    ]
    command = (
        str(Path(sys.executable).absolute()),
        "-I",
        "-B",
        "-c",
        _CHILD,
        str(inputs["checker"].parents[1]),
        str(inputs["generator"]),
    )
    return supervisor.supervise_counter(
        ROOT,
        folder.absolute(),
        command=command,
        inputs=inputs,
        cases=cases,
        deadline=deadline,
        # Canonicalize an aliased parent but leave the leaf for the regular-file check.
        candidate=candidate.parent.resolve() / candidate.name if candidate else None,
    )


def _source(plan: Packet, contract: bytes) -> bytes:
    """Bind the trusted theorem to the stable sources, never to an attempt or submission."""
    versions = json.dumps(plan["versions"], sort_keys=True).encode()
    header = f"-- Capacity inputs {digest(versions)}\nimport Counter\n\n"
    return header.encode() + contract + _THEOREM.encode()


def _submission_issue(plan: Packet, source: bytes) -> tuple[str, str] | None:
    if plan["candidate"] is None:
        return None
    path = Path(plan["candidate"])
    if not plan["candidateDigest"]:
        return "missing", "Cannot read the submitted capacity proof"
    if outputs.fingerprint(path) != plan["candidateDigest"]:
        return "stale", "Submitted proof changed during validation"
    with path.open("rb") as stream:
        supplied = stream.read(len(source) + 1)
    if supplied == source:
        return None
    if (
        supplied.startswith(b"-- Capacity inputs ")
        and supplied.partition(b"\n")[2] == source.partition(b"\n")[2]
    ):
        return "stale", "Submitted proof has a stale input version"
    return "rejected", "Submitted proof differs from the generated theorem"


def generate(plan: Packet, executable: Path) -> Packet:
    """Validate first, then write only the canonical proof for the reviewed counter."""
    reply: Packet = {
        "binding": plan["binding"],
        "validation": {"status": "unavailable"},
        "proof": {"status": "unavailable"},
        "reasons": [],
    }
    try:
        if executable == _MISSING:
            raise lean.CheckerUnavailableError("Lean was not found on PATH")
        inputs, evidence = validate.verified_inputs(executable)
    except (lean.CheckerUnavailableError, OSError) as error:
        reply["reasons"].append(f"Validation unavailable: {error}")
    except (ValueError, RecursionError, specs.SpecsError) as error:
        reply["validation"]["status"] = "failed"
        reply["reasons"].append(f"Contract validation failed: {error}")
    else:
        reply["validation"] = {
            "status": "verified",
            "fingerprint": lean.fingerprint(evidence),
        }
        if (ROOT / "Counter.lean").read_bytes() != lean.COUNTER:
            reply["proof"]["status"] = "stale"
            reply["reasons"].append(
                "The counter differs from the reviewed implementation"
            )
            return reply
        source = _source(plan, inputs.contract)
        if issue := _submission_issue(plan, source):
            reply["proof"]["status"], reason = issue
            reply["reasons"].append(reason)
        else:
            with Path("Proof.lean").open("xb") as target:
                target.write(source)
            reply["proof"] = {"status": "generated", "source": digest(source)}
    return reply


class _Observer:
    """Record actual pytest phases and driver calls in the single checking process."""

    def __init__(
        self, plan: Packet, executable: Path, build: Path, proof: dict[str, str]
    ):
        self.executable, self.build, self.proof = executable, build, proof
        self.identity = {"binding": plan["binding"], "build": proof["build"]}
        self.planned = {case["node"]: case["id"] for case in plan["cases"]}
        # Pair the verified copy before pytest-bdd turns repeated tags into a set.
        claims = gherkin.scan(_FEATURE, Path(_FEATURE).read_text(encoding="utf-8"))
        feature = Source(_FEATURE, (), scenarios=claims)
        links = build_index(specs.read(ROOT), [feature]).pairing
        self.scenarios = {
            (pair.case.line, pair.case.title): str(pair.scenario.id)
            for pair in links.pairs
        }
        self.tests: list[Packet] = []
        self.calls: list[Packet] = []

    def pytest_runtest_logstart(self, nodeid: str) -> None:
        self.tests.append(
            {
                **self.identity,
                "node": nodeid,
                "id": "",
                "setup": "missing",
                "call": "missing",
                "teardown": "missing",
            }
        )

    @pytest.hookimpl(tryfirst=True)
    def pytest_runtest_setup(self, item: pytest.Item) -> None:
        if (
            item.nodeid == f"{_TEST}::test_last_slot"
            and isinstance(item, pytest.Function)
            and (inspect.getcomments(item.obj) or "").strip()
            == f"# [utest->{_UNIT_ID}]"
        ):
            self.tests[-1]["id"] = _UNIT_ID

    def pytest_bdd_before_scenario(
        self, request: pytest.FixtureRequest, feature: Any, scenario: Any
    ) -> None:
        row = self.tests[-1]
        if (
            request.node.nodeid != row["node"]
            or Path(feature.filename) != Path.cwd() / _FEATURE
        ):
            return
        key = self.scenarios.get((scenario.line_number, scenario.name))
        if key and key in scenario.tags:
            row["id"] = key

    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
        row = self.tests[-1]
        if report.nodeid != row["node"]:
            return
        # A failed setup precedes the BDD hook. A node alone can identify that
        # failure, but a pass still needs the actual scenario tag and title.
        if report.when == "setup" and report.failed and not row["id"]:
            row["id"] = self.planned.get(report.nodeid, "")
        row[report.when] = report.outcome

    @pytest.fixture
    def counter(self, request: pytest.FixtureRequest) -> Callable[[int, int], int]:
        def invoke(capacity: int, occupied: int) -> int:
            try:
                code, output = lean.invoke_counter(
                    self.executable, self.build, self.proof, capacity, occupied
                )
            except lean.ValidationError as error:
                pytest.skip(f"Counter unavailable: {error}")
            self.calls.append(
                {
                    **self.identity,
                    "node": request.node.nodeid,
                    "id": self.tests[-1]["id"],
                    "args": [capacity, occupied],
                    "exit": code,
                    "output": output,
                }
            )
            if code:
                pytest.fail(f"Counter exited with status {code}")
            return int(output)

        return invoke


def observe(
    plan: Packet, executable: Path, build: Path, proof: dict[str, str]
) -> Packet:
    """Run only the copied example in a fresh directory, keeping stdout for the wire reply."""
    with TemporaryDirectory() as copy, chdir(copy):
        Path("tests").mkdir()
        for key, name in (("tests", _TEST), ("feature", _FEATURE)):
            source = (ROOT / name).read_bytes()
            if digest(source) != plan["versions"][key]:
                raise ValueError(f"{name} changed before execution")
            Path(name).write_bytes(source)
        observer = _Observer(plan, executable, build, proof)
        markers = "".join(
            f"    {key}: capacity example\n" for key in validate._SCENARIOS
        )
        Path("pytest.ini").write_text(
            f"[pytest]\nmarkers =\n{markers}", encoding="utf-8"
        )
        args = [
            "-c",
            "pytest.ini",
            "--noconftest",
            "--disable-plugin-autoload",
            "-p",
            "pytest_bdd.plugin",
            "-p",
            "no:cacheprovider",
            "-q",
            _TEST,
        ]
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            code = pytest.main(args, plugins=[observer])
    return {"tests": observer.tests, "calls": observer.calls, "exit": int(code)}


def check(plan: Packet, executable: Path, artifact: Path) -> Packet:
    """Reconstruct the proof independently and exercise the very same checked module."""
    reply: Packet = {
        "binding": plan["binding"],
        "proof": {"status": "unavailable"},
        "behavior": {},
        "reasons": [],
    }
    try:
        inputs, _ = validate.verified_inputs(executable)
        source = _source(plan, inputs.contract)
        if artifact.read_bytes() != source:
            reply["proof"]["status"] = "stale"
            reply["reasons"].append("Proof changed after generation")
            return reply
        implementation = (ROOT / "Counter.lean").read_bytes()
        with TemporaryDirectory() as temporary:
            build = Path(temporary).resolve(strict=True)
            proof = lean.check_proof(executable, build, implementation, source)
            reply["proof"] = proof
            reply["behavior"] = observe(plan, executable, build, proof)
    except lean.ProofRejectedError as error:
        reply["proof"]["status"] = "rejected"
        reply["reasons"].append(str(error))
    except (
        ValueError,
        OSError,
        ImportError,
        RecursionError,
        specs.SpecsError,
    ) as error:
        reply["reasons"].append(f"Capacity check unavailable: {error}")
    return reply


def _child(action: str, plan_file: str, artifact: str | None = None) -> None:
    plan = json.loads(Path(plan_file).read_bytes())
    executable = Path(plan["inputs"]["lean"])
    if action == "generate" and artifact is None:
        reply = generate(plan, executable)
    elif action == "check" and artifact is not None:
        reply = check(plan, executable, Path(artifact))
    else:
        raise ValueError("Invalid capacity check action")
    print(json.dumps(reply, allow_nan=False))


def main() -> int:
    """Print the persisted counter receipt and return its independent decision."""
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("action", choices=["run"])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--candidate", type=Path)
    parser.add_argument("--deadline", type=float, default=time.time() + 120)
    args = parser.parse_args()
    try:
        receipt = run(args.folder, args.candidate, args.deadline)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    print(json.dumps(receipt, allow_nan=False))
    return {"Verified": 0, "Failed": 1, "Incomplete": 2}[receipt["status"]]


if __name__ == "__main__":
    sys.exit(main())
