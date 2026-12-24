"""Exercise the counter supervisor through the example command, using only the offline compiler."""

import fcntl
import json
import re
import signal
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest

from earnest import lean, outputs, supervisor
from earnest.index import digest
from tests.capacity_proof_support import CASES, Example, InProcessExample


# Pause the copied compiler at a selected protocol operation, after it has produced its
# output but before it exits. Its lock disappears on exit, including on cancellation.
_PAUSE = r"""
import fcntl
location = Path(__file__).parent
with (location / "launches").open("a") as launches:
    launches.write(json.dumps(sys.argv[1:]) + "\n")
for flag in ("--stdin", "-o", "--run"):
    gate = location / flag
    if flag in sys.argv and gate.is_file():
        with gate.open() as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            gate.with_suffix(".active").touch()
            limit = time.monotonic() + 15
            while not gate.with_suffix(".resume").exists():
                if time.monotonic() > limit:
                    sys.exit("test did not release compiler")
                time.sleep(0.01)
"""


def _pausing(copy):
    with copy.lean.open("a") as script:
        script.write(_PAUSE)
    return copy


@pytest.fixture
def example(tmp_path):
    return _pausing(Example(tmp_path))


@contextmanager
def _command(example, folder, *options, pause=()):
    gates = [example.lean.with_name(flag) for flag in pause]
    for gate in gates:
        gate.touch()
    with subprocess.Popen(
        [sys.executable, "-B", example.project / "prove.py", "run", folder, *options],
        cwd=example.project.parents[1],
        env={"PATH": str(example.lean.parent), "LANG": "C.UTF-8"},
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
        text=True,
    ) as child:
        try:
            yield child
        finally:
            for gate in gates:
                gate.with_suffix(".resume").touch()
            if child.poll() is None:
                try:
                    child.communicate(timeout=10)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.communicate()
                    raise


def _active(example, child, flag):
    gate = example.lean.with_name(flag)
    limit = time.monotonic() + 10
    while not gate.with_suffix(".active").exists():
        if child.poll() is not None:
            pytest.fail(f"command exited before Lean {flag}: {child.communicate()}")
        assert time.monotonic() < limit, flag
        time.sleep(0.01)
    assert child.poll() is None
    return gate


def _receipt(child, folder, expected, timeout=15):
    out, err = child.communicate(timeout=timeout)
    assert "Traceback" not in err
    return _bound(child.returncode, json.loads(out), folder, expected)


def _bound(code, result, folder, expected):
    assert result == json.loads((folder / "result.json").read_bytes())
    plan = json.loads((folder / "plan.json").read_bytes())
    for key in ("attempt", "binding"):
        assert result[key] == plan[key]
        assert result[key]
    assert (code, result["status"]) == expected, result
    assert all(result[key]["status"] for key in ("validation", "proof", "behavior"))
    if code:
        assert result["reasons"]
    return result


def _refused(example, folder, *options):
    with _command(example, folder, *options) as child:
        out, err = child.communicate(timeout=10)
        assert child.returncode > 0
        assert err.strip()
        assert "Traceback" not in err
        assert not out


def test_all_obligations_are_published_before_the_first_challenge_returns(example):
    folder = example.record("planned")
    deadline = time.time() + 30
    with _command(example, folder, "--deadline", str(deadline), pause=("--stdin",)) as child:
        gate = _active(example, child, "--stdin")
        assert not (folder / "result.json").exists()
        assert not list((folder / "out").iterdir())
        initial = (folder / "plan.json").read_bytes()
        plan = json.loads(initial)
        assert plan["worker"]
        assert plan["deadline"] == deadline
        assert plan["output"] == "Proof.lean"
        assert plan["candidate"] is None
        assert len(plan["cases"]) == 5
        assert {case["id"] for case in plan["cases"]} == CASES.keys()
        for case in plan["cases"]:
            sample = CASES[case["id"]]
            assert case["title"] == sample.title
            assert case["node"] == sample.node
            assert case["args"] == list(sample.args)
            assert case["expected"] == sample.expected
        gate.with_suffix(".resume").touch()
        result = _receipt(child, folder, (0, "Verified"))
    assert (folder / "plan.json").read_bytes() == initial
    assert result["behavior"]["status"] == "passed"
    for section in ("calls", "tests"):
        rows = result["behavior"][section]
        assert sorted(row["node"] for row in rows) == sorted(case["node"] for case in plan["cases"])
        assert all(row["binding"] == plan["binding"] and row["build"] == result["proof"]["build"] for row in rows)


def test_a_current_header_cannot_authorize_extra_proof_declarations(example, tmp_path):
    code, _ = example.run("original")
    assert code == 0
    original = (example.record("original") / "out/Proof.lean").read_bytes()
    supplied = tmp_path / "extended.lean"
    changed = original + b"\ntheorem unrelated : True := by trivial\n"
    supplied.write_bytes(changed)
    launches = example.lean.with_name("launches")
    before = launches.read_bytes()
    code, result = example.run("submitted", candidate=supplied)
    assert code != 0
    assert result["validation"]["status"] == "verified"
    assert result["proof"]["status"] in {"stale", "rejected"}
    assert supplied.read_bytes() == changed
    assert not (example.record("submitted") / "out/Proof.lean").exists()
    commands = [json.loads(row) for row in launches.read_bytes().removeprefix(before).splitlines()]
    assert any("--stdin" in argv for argv in commands)
    assert not any("-o" in argv or "--run" in argv for argv in commands)


def test_receipt_binds_the_input_bytes_review_and_checked_artifact(example):
    code, result = example.run("bound")
    assert (code, result["status"]) == (0, "Verified")
    folder = example.record("bound")
    plan = json.loads((folder / "plan.json").read_bytes())
    paths = {
        "spec": example.project / "openspec/specs/remaining-capacity/spec.md",
        "challenges": example.project / "IndependentCases.json",
        "contract": example.project / "frozen-v1/Contract.lean",
        "review": example.project / "frozen-v1/validation.json",
        "counter": example.project / "Counter.lean",
        "feature": example.project / "tests/remaining.feature",
        "tests": example.project / "tests/test_counter.py",
        "validate": example.project / "validate.py",
        "generator": example.project / "prove.py",
        "lean": example.lean,
        "checker": Path(lean.__file__).resolve(),
    }
    versions = result["versions"]
    for key, path in paths.items():
        assert plan["inputs"][key] == str(path)
        assert versions[key] == plan["versions"][key] == digest(path.read_bytes())
    assert result["validation"]["status"] == "verified"
    assert (
        versions["validation"]
        == result["validation"]["fingerprint"]
        == json.loads(paths["review"].read_bytes())["reviewed"]
    )
    assert result["proof"]["status"] == "checked"
    assert versions["source"] == digest((folder / "out/Proof.lean").read_bytes())
    for key in ("source", "theorem", "proofModule", "counterModule", "driver", "toolchain", "build"):
        assert versions[key] == result["proof"][key]
        assert re.fullmatch(r"sha256:[0-9a-f]{64}", versions[key])


def test_existing_records_are_exclusive_even_when_empty(example):
    folder = example.record("existing")
    folder.mkdir()
    launches = example.lean.with_name("launches")
    _refused(example, folder)
    assert not list(folder.iterdir())
    assert not launches.exists()
    code, _ = example.run("finished")
    assert code == 0
    folder = example.record("finished")
    files = [launches, folder / "plan.json", folder / "result.json", folder / "out/Proof.lean"]
    before = [(path.read_bytes(), path.stat().st_mtime_ns) for path in files]
    _refused(example, folder)
    assert [(path.read_bytes(), path.stat().st_mtime_ns) for path in files] == before


def test_invalid_record_location_and_nonfinite_deadline_fail_before_launch(example):
    inside = example.project / "not-independent"
    outside = example.record("unbounded")
    _refused(example, inside)
    _refused(example, outside, "--deadline", "nan")
    assert not inside.exists()
    assert not outside.exists()
    assert not example.lean.with_name("launches").exists()


def test_expired_attempt_has_three_sections_and_never_launches_lean(example):
    folder = example.record("expired")
    with _command(example, folder, "--deadline", str(time.time() - 1)) as child:
        result = _receipt(child, folder, (2, "Incomplete"))
    assert result["validation"]["status"] != "verified"
    assert result["proof"]["status"] != "checked"
    assert result["behavior"]["status"] == "incomplete"
    assert not example.lean.with_name("launches").exists()


def _stopped(child, folder, gate, timeout):
    return _unfinished(_receipt(child, folder, (2, "Incomplete"), timeout), gate)


def _unfinished(result, gate):
    assert result["proof"]["status"] != "checked"
    assert result["behavior"]["status"] == "incomplete"
    assert not result["behavior"].get("calls")
    # The paused compiler must have exited without a release from this test.
    limit = time.monotonic() + 1
    with gate.open() as handle:
        while True:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                assert time.monotonic() < limit, "compiler still running"
                time.sleep(0.01)
    return result


@pytest.mark.parametrize("flag", ["--stdin", "-o"], ids=["generation", "proof-check"])
def test_interrupt_stops_the_active_compiler_and_preserves_partial_evidence(example, flag):
    folder = example.record("interrupted")
    with _command(example, folder, pause=(flag,)) as child:
        gate = _active(example, child, flag)
        child.send_signal(signal.SIGINT)
        result = _stopped(child, folder, gate, 6)
    assert "interrupt" in " ".join(result["reasons"]).lower()
    assert (result["validation"]["status"] == "verified") == (flag == "-o")
    assert (folder / "out/Proof.lean").exists() == (flag == "-o")


def test_validation_and_proof_check_share_one_deadline(tmp_path, monkeypatch):
    """Move the supervisor's clock at each paused compiler, so that the speed of the machine decides nothing.

    The command, its two child processes and their stop are real. A stop may take 2 s after the deadline.
    """
    example = _pausing(InProcessExample(tmp_path))
    folder = example.record("shared-budget")
    # Validation spends 900 of the 1000 seconds, and the proof check spends the rest.
    spend = {"--stdin": 900, "-o": 100}
    gates = {flag: example.lean.with_name(flag) for flag in spend}
    for gate in gates.values():
        gate.touch()
    skipped, budgets, left = [], [], []
    clock = SimpleNamespace(
        time=lambda: time.time() + sum(skipped),
        monotonic=lambda: time.monotonic() + sum(skipped),
        sleep=time.sleep,
    )

    class Child(subprocess.Popen):
        def communicate(self, input=None, timeout=None):  # noqa: A002 - the name in Popen
            """Wait for as long as the supervisor asks, on its own clock."""
            budgets.append(timeout)
            left.append(limit - clock.time())
            cap = time.monotonic() + 60
            end = float("inf") if timeout is None else clock.monotonic() + timeout
            while True:
                try:
                    return super().communicate(input, timeout=0.01)
                except subprocess.TimeoutExpired:
                    if clock.monotonic() >= end:
                        raise
                if time.monotonic() >= cap:
                    pytest.fail(f"child still running after 60 real seconds, with a timeout of {timeout}")
                for flag in [flag for flag in spend if gates[flag].with_suffix(".active").exists()]:
                    skipped.append(spend.pop(flag))
                    if flag == "--stdin":
                        gates[flag].with_suffix(".resume").touch()

    monkeypatch.setattr(supervisor, "time", clock)
    monkeypatch.setattr(subprocess, "Popen", Child)
    limit = time.time() + 1000
    code, result = example.run("shared-budget", deadline=limit)
    assert not spend, "a phase never reached its compiler"
    assert None not in budgets, "a phase got no timeout"
    for budget, rest in zip(budgets[:2], left[:2], strict=True):
        assert budget == pytest.approx(rest, abs=1), "a phase got a budget other than what is left of the deadline"
    validation, proof_check, *_ = budgets
    assert 900 < validation <= 1000
    assert 0 < proof_check <= 100, "the proof check got more than validation left"
    _unfinished(_bound(code, result, folder, (2, "Incomplete")), gates["-o"])
    assert "deadline" in " ".join(result["reasons"]).lower()
    assert result["validation"]["status"] == "verified"


@pytest.mark.parametrize("name", ["tests/remaining.feature", "out/Proof.lean"])
def test_an_edit_during_execution_invalidates_the_attempt_even_when_answers_stay_correct(example, name):
    folder = example.record("edited")
    path = (folder if name.startswith("out/") else example.project) / name
    with _command(example, folder, pause=("--run",)) as child:
        gate = _active(example, child, "--run")
        original = path.read_bytes()
        path.write_bytes(original + b"\n")
        gate.with_suffix(".resume").touch()
        result = _receipt(child, folder, (2, "Incomplete"))
    assert path.read_bytes() == original + b"\n"
    assert any(word in " ".join(result["reasons"]).lower() for word in ("changed", "stale", "unavailable", "version"))


def test_private_build_under_aliased_temporary_parent_checks_and_runs_the_same_counter(example, tmp_path):
    code, original = example.run("approved")
    assert (code, original["status"]) == (0, "Verified")
    folder = example.record("approved")
    plan = json.loads((folder / "plan.json").read_bytes())
    private = tmp_path / "private"
    private.mkdir()
    alias = tmp_path / "tmp"
    alias.symlink_to(private, target_is_directory=True)
    # Keep the example's nested pytest session separate. Only its temporary parent changes.
    script = """
import json, runpy, sys
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

folder, alias = map(Path, sys.argv[1:])
plan = json.loads((folder / "plan.json").read_bytes())
check = runpy.run_path("prove.py")["check"]
builds = []

@contextmanager
def temporary():
    with TemporaryDirectory(dir=alias) as name:
        build = Path(name)
        assert build.parent == alias
        yield name
        if (build / "Counter.olean").is_file():
            assert (build / "Counter.lean").read_bytes() == Path(plan["inputs"]["counter"]).read_bytes()
            builds.append(name)

check.__globals__["TemporaryDirectory"] = temporary
reply = check(plan, Path(plan["inputs"]["lean"]), folder / "out/Proof.lean")
print(json.dumps([reply, builds]))
"""
    child = subprocess.run(
        [sys.executable, "-B", "-c", script, folder, alias],
        cwd=example.project,
        env={"PATH": str(example.lean.parent), "LANG": "C.UTF-8"},
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert child.returncode == 0, child.stderr
    result, builds = json.loads(child.stdout)
    assert len(builds) == 1
    assert not list(private.iterdir())
    assert result["proof"] == original["proof"], result["reasons"]
    assert result["binding"] == plan["binding"]
    assert outputs.assess_counter(plan, result["proof"], result["behavior"]) == ([], [])


def test_bdd_setup_failure_before_any_steps_rejects_the_planned_case(example):
    node = CASES["capacity-scn-3"].node
    with (example.project / "tests/test_counter.py").open("a") as source:
        source.write(f"""
import pytest

@pytest.fixture(autouse=True)
def require_setup(request):
    if request.node.nodeid == {node!r}:
        pytest.fail("Cannot prepare the over-capacity example")
""")
    code, result = example.run("setup-failure")
    assert result["proof"]["status"] == "checked"
    behavior = result["behavior"]
    (row,) = (test for test in behavior["tests"] if test["node"] == node)
    assert (row["setup"], row["call"]) == ("failed", "missing")
    assert {call["id"] for call in behavior["calls"]} == CASES.keys() - {"capacity-scn-3"}
    assert (code, result["status"], behavior["status"]) == (1, "Failed", "failed"), result["reasons"]
    assert any("capacity-scn-3" in reason and "fail" in reason.lower() for reason in result["reasons"])


def test_pytest_interruption_after_a_planned_assertion_failure_retains_the_partial_run(example):
    tests = example.project / "tests/test_counter.py"
    source = tests.read_text()
    assertion = "assert counter(17, 16) == 1"
    assert source.count(assertion) == 1
    tests.write_text(
        source.replace(assertion, "assert counter(17, 16) == 2")
        + """
import pytest

@pytest.fixture(autouse=True)
def stop_after_first_failure(request):
    if request.session.testsfailed:
        pytest.exit("Interrupted after recording the failure", returncode=2)
"""
    )
    code, result = example.run("pytest-interrupted")
    behavior = result["behavior"]
    assert behavior["exit"] == 2
    (failed,) = (row for row in behavior["tests"] if row["id"] == "capacity-req-1")
    assert (failed["setup"], failed["call"]) == ("passed", "failed")
    (call,) = behavior["calls"]
    assert (call["node"], call["args"], call["output"]) == (failed["node"], [17, 16], "1\n")
    assert (code, result["status"], behavior["status"]) == (2, "Incomplete", "incomplete"), result["reasons"]
    assert any("interrupt" in reason.lower() for reason in result["reasons"])


@pytest.mark.parametrize("extra_call", [False, True], ids=["unrelated-skip", "unplanned-call"])
@pytest.mark.parametrize("phase", ["call", "teardown"])
def test_optional_skip_does_not_hide_an_unplanned_counter_call(example, tmp_path, extra_call, phase):
    ran = tmp_path / "optional-ran"
    with (example.project / "tests/test_counter.py").open("a") as source:
        source.write(f"""
import pytest
from pathlib import Path

@pytest.fixture
def display():
    yield
    if {phase!r} == "teardown":
        pytest.skip("Optional display cleanup unavailable")

def test_optional_display(display{", counter" if extra_call else ""}):
    {"assert counter(5, 6) == 0" if extra_call else ""}
    Path({str(ran)!r}).touch()
    if {phase!r} == "call":
        pytest.skip("Optional display unavailable")
""")
    code, result = example.run("optional")
    assert ran.is_file()
    behavior = result["behavior"]
    assert result["proof"]["status"] == "checked"
    assert behavior["exit"] == 0
    assert len(behavior["calls"]) == (6 if extra_call else 5)
    (optional,) = (row for row in behavior["tests"] if row["node"].endswith("::test_optional_display"))
    assert optional["setup"] == "passed"
    assert optional[phase] == "skipped"
    assert optional["call" if phase == "teardown" else "teardown"] == "passed"
    required = [row for row in behavior["tests"] if row is not optional]
    assert len(required) == 5
    assert all(row["setup"] == row["call"] == row["teardown"] == "passed" for row in required)
    if extra_call:
        assert (code, result["status"], behavior["status"]) == (2, "Incomplete", "incomplete")
        assert "Unexpected number of counter calls" in result["reasons"]
        (extra,) = (call for call in behavior["calls"] if call["node"].endswith("::test_optional_display"))
        assert extra["args"] == [5, 6]
    else:
        assert (code, result["status"], behavior["status"]) == (0, "Verified", "passed"), result["reasons"]
        assert not result["reasons"]


@pytest.mark.parametrize("redirect", [False, True], ids=["aliased-parent", "redirected-leaf"])
def test_resubmission_accepts_an_aliased_parent_but_requires_a_regular_proof_leaf(example, tmp_path, redirect):
    code, original = example.run("fresh")
    assert code == 0
    proof = example.record("fresh") / "out/Proof.lean"
    source = proof.read_bytes()
    if redirect:
        submitted = tmp_path / "Redirected.lean"
        submitted.symlink_to(proof)
    else:
        alias = tmp_path / "alias"
        alias.symlink_to(proof.parent, target_is_directory=True)
        submitted = alias / proof.name

    code, result = example.run("resubmitted", candidate=submitted)
    assert result["validation"]["status"] == "verified"
    assert proof.read_bytes() == source
    assert result["binding"] != original["binding"]
    output = example.record("resubmitted") / "out/Proof.lean"
    if redirect:
        assert (code, result["status"], result["proof"]["status"]) == (2, "Incomplete", "missing")
        assert "Cannot read the submitted capacity proof" in result["reasons"]
        assert not output.exists()
        assert not result["behavior"]["calls"]
    else:
        assert (code, result["status"], result["proof"]["status"]) == (0, "Verified", "checked"), result["reasons"]
        assert output.read_bytes() == source
        assert result["versions"]["source"] == digest(source)
        assert not result["reasons"]


@pytest.mark.parametrize(
    ("tags", "valid"),
    [
        ("@smoke @capacity-scn-3", True),
        ("@capacity-scn-3 @capacity-scn-2", False),
        ("@capacity-scn-3 @capacity-scn-3", False),
        ("@capacity-scn-2", False),
    ],
    ids=["ordinary-tag", "ambiguous", "duplicate", "mismatched"],
)
def test_over_capacity_needs_one_matching_scenario_id_among_its_tags(example, tags, valid):
    feature = example.project / "tests/remaining.feature"
    original = feature.read_text()
    assert original.count("@capacity-scn-3") == 1
    feature.write_text(original.replace("@capacity-scn-3", tags))
    code, result = example.run("scenario-tags")
    assert result["proof"]["status"] == "checked"
    behavior = result["behavior"]
    if valid:
        assert (code, result["status"], behavior["status"]) == (0, "Verified", "passed"), result["reasons"]
        assert not result["reasons"]
        (case,) = (call for call in behavior["calls"] if call["id"] == "capacity-scn-3")
        assert (case["node"], case["args"], case["output"]) == (
            "tests/test_counter.py::test_over_capacity",
            [5, 6],
            "0\n",
        )
    else:
        assert (code, result["status"], behavior["status"]) == (2, "Incomplete", "incomplete")
        assert any("capacity-scn-3" in reason for reason in result["reasons"])
