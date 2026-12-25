"""What a caller reads from an attempt: its records, reasons, deadline and child processes.

The worker and the validators are real shell processes. The private check is a real child too, but it imports a small
stand-in package beside the supervisor, which answers from the recorded plan.
"""

import hashlib
import inspect
import json
import os
import re
import signal
import subprocess
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from earnest import cli, outputs, supervisor
from tests.open_changes_support import MAIN, delta, item, main, offline, section
from tests.sarif import write
from tests.unit.test_capacity_proof import GENERATED, VALIDATED, _answered, _observations


REQ = "shop-req-1"
ARTIFACT = "count.txt"
RECORD = ".earnest/assessment.json"
HONEST = '{"evidence": {}, "judge": {"requirements": {}}, "version": 4}'
CHANGED = "Saved assessment changed or unreadable"
NOT_RESTORED = "Saved assessment not restored, restore it before another attempt"
EXPIRED = "Attempt deadline expired"
NO_RESULT = "No worker terminal result"
NO_CHECK = "No matching current check"
MISSING_RESULT = "Missing or unrelated mandatory test result"
INCOMPLETE_TESTS = "Mandatory test evidence incomplete"
UNMATCHED = "Unmatched or duplicate verdict"


def _sh(script, *arguments):
    return ("/bin/sh", "-c", script, *arguments)


def _sha(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def _report(correlation, bound):
    """Return a passing check of the bound plan. The stand-in child gets this function's source."""
    return {
        "correlation": correlation,
        "plan": bound,
        "exit": 0,
        "binding": "sha256:" + "a" * 64,
        "pending": False,
        "outcomes": [
            {"case": i, "node": case["node"] or "tests/test_bdd.py::test_bdd", "status": "passed", "hits": 1}
            for i, case in enumerate(bound["cases"])
        ],
        "verdicts": [
            {"subject": name, "question": question, "result": "satisfied", "author": "judge"}
            for name in bound["requirements"]
            for question in ("implemented", "tested")
        ],
        "mutations": dict.fromkeys(bound["requirements"], "passed"),
        "equivalents": [],
        "unchecked": [],
    }


_STAND_IN = """
def observe_check(correlation, change=None):
    mode = os.environ.get("CHECK_MODE", "")
    seen = {"change": change, "correlation": correlation, "cwd": os.getcwd(), "judge": os.environ.get("EARNEST_JUDGE")}
    Path(os.environ["SEEN"]).write_text(json.dumps(seen))
    plan = json.loads(Path(os.environ["PLAN"]).read_bytes())["plan"]
    report = _report(correlation, dict(reversed(plan.items())))  # a real child does not sort its keys
    if mode == "signal":
        os.kill(os.getpid(), signal.SIGTERM)
    if mode == "interrupted":
        report["exit"] = 130
    if mode == "edit":
        with open(os.environ["EDIT"], "a") as edited:
            edited.write("# changed\\n")
    text = json.dumps(report)
    sys.stdout.write('{"exit": 1, ' + text[1:] if mode == "duplicate" else text)
    return report["exit"]
"""


class _Clock:
    """A clock that moves only when a test or the supervisor's own sleep moves it, with a deadline 60 seconds ahead."""

    def __init__(self):
        self.start = time.time()
        self.deadline = self.start + 60
        self.wall = self.steady = 0.0

    def leave(self, seconds):
        """Move both clocks so that the given time is left."""
        self.wall = self.steady = 60 - seconds

    def sleep(self, seconds):
        self.wall += seconds
        self.steady += seconds

    def install(self, monkeypatch, when=lambda: None):
        """Replace the supervisor's clock. `when` runs before every reading and may move the clock."""

        def read(name):
            when()
            return self.start + getattr(self, name)

        fake = SimpleNamespace(time=lambda: read("wall"), monotonic=lambda: read("steady"), sleep=self.sleep)
        monkeypatch.setattr(supervisor, "time", fake)
        return self

    def expire_at(self, monkeypatch, marker):
        """Set the clock to the deadline once the marker exists, and only once, so that later sleeps still pass."""
        reached = []

        def reach():
            if marker.exists() and not reached:
                reached.append(True)
                self.leave(0)

        return self.install(monkeypatch, reach)


@pytest.fixture
def local(files_repo, tmp_path, monkeypatch):
    project = files_repo({MAIN: main(item(1))})
    offline(project, 1)
    records = tmp_path / "records"
    records.mkdir()
    reference = tmp_path / "reference.txt"
    reference.write_text("1\n")
    package = tmp_path / "own/earnest"
    write(package, "__init__.py", "")
    imports = "import json\nimport os\nimport signal\nimport sys\nfrom pathlib import Path\n\n\n"
    write(package, "cli.py", imports + inspect.getsource(_report) + _STAND_IN)
    monkeypatch.setattr(supervisor, "__file__", str(package / "supervisor.py"))
    monkeypatch.setenv("EARNEST_JUDGE", f"stub:{project / 'stub.json'}")
    monkeypatch.setenv("SEEN", str(tmp_path / "seen.json"))
    monkeypatch.chdir(tmp_path)
    accepts = _sh("echo accepted")
    made = SimpleNamespace(
        project=project,
        records=records,
        reference=reference,
        folder=records / "review/first",
        seen=tmp_path / "seen.json",
        output=outputs.Output,
        accepts=accepts,
    )

    def run(change=None, into=None, **options):
        defaults = {
            "run": "review",
            "attempt": "first",
            "worker": "Local-1",
            "deadline": time.time() + 60,
            "command": _sh("echo 1 > count.txt"),
            "inputs": (reference,),
            "outputs": (outputs.Output(ARTIFACT, accepts),),
        }
        job = supervisor.Attempt(**(defaults | options))
        target = into if into is not None else records
        monkeypatch.setenv("PLAN", str(target / job.run / job.attempt / "plan.json"))
        return supervisor.supervise(made.project, job, target, change)

    made.run = run
    return made


def _receipt(done):
    return json.loads(done.receipt.read_bytes())


def _altered(local, monkeypatch, alter, **options):
    """Run an attempt whose check answers with a passing report that `alter` changed."""
    real = supervisor._run

    def launch(argv, plan, **where):
        if "-I" not in argv:
            return real(argv, plan, **where)
        report = _report(plan.correlation, json.loads(json.dumps(plan.expected)))
        alter(report)
        return report["exit"], json.dumps(report).encode()

    monkeypatch.setattr(supervisor, "_run", launch)
    return local.run(**options)


def _rows(check):
    """Return the one unit outcome and the one BDD outcome."""
    cases = check["plan"]["cases"]
    (unit,) = [row for row in check["outcomes"] if cases[row["case"]]["kind"] == "utest"]
    (bdd,) = [row for row in check["outcomes"] if cases[row["case"]]["kind"] == "bdd"]
    return unit, bdd


def _stray(check, *, first=False):
    row = {**check["outcomes"][0], "case": len(check["plan"]["cases"])}
    check["outcomes"].insert(0 if first else len(check["outcomes"]), row)


def _extra_verdict(check, *, first=False, **change):
    row = {**check["verdicts"][0], **change}
    check["verdicts"].insert(0 if first else len(check["verdicts"]), row)


def _timed(folder, seconds):
    """Return what `_run` reads from a plan: the time left and the folder of the attempt."""
    (folder / "out").mkdir()
    return SimpleNamespace(remaining=lambda: seconds, folder=folder)


def _behaving(tmp_path, monkeypatch, alter):
    """Supervise one counter attempt whose checker reports a checked proof and the behavior that `alter` changed."""

    def check(reply):
        plan = json.loads((tmp_path / "attempt/plan.json").read_bytes())
        proof, behavior = _observations(plan)
        alter(behavior)
        return 0, json.dumps(reply | {"proof": proof, "behavior": behavior}).encode()

    return _answered(tmp_path, monkeypatch, {"validation": VALIDATED, "proof": GENERATED}, check)


# [utest->earnest-req-44]
# [utest->earnest-req-46]
@pytest.mark.parametrize("scope", ["main", "change"])
def test_the_plan_and_the_receipt_record_exactly_what_was_bound(local, tmp_path, scope):
    change = None
    if scope == "change":
        (local.project / MAIN).unlink()
        write(local.project, delta("first"), section("ADDED", item(1)))
        change = "first"
    write(local.project, RECORD, HONEST)
    second = tmp_path / "second.txt"
    second.write_text("2\n")
    deadline = time.time() + 60
    command = _sh("echo 1 > count.txt")
    bound = cli.plan_check(local.project, change)
    done = local.run(change, deadline=deadline, command=command, inputs=(local.reference, second))

    assert (done.status, done.reasons) == ("Complete", ())
    recorded = json.loads((local.folder / "plan.json").read_bytes())
    identity = {"run": "review", "attempt": "first", "worker": "Local-1", "correlation": recorded["correlation"]}
    assert re.fullmatch(r"[0-9a-f]{32}", identity["correlation"])
    assert recorded == {
        **identity,
        "deadline": deadline,
        "command": _sha(json.dumps(list(command)).encode()),
        "inputs": {str(local.reference): _sha(b"1\n"), str(second): _sha(b"2\n")},
        "assessment": _sha(HONEST.encode()),
        "outputs": {ARTIFACT: _sha(json.dumps(list(local.accepts)).encode())},
        "plan": bound,
    }
    receipt = _receipt(done)
    assert receipt.pop("check")["correlation"] == identity["correlation"]
    assert receipt == {
        **identity,
        "status": "Complete",
        "reasons": [],
        "worker_exit": 0,
        "outputs": {ARTIFACT: {"status": "accepted", "version": _sha(b"1\n")}},
    }
    assert json.loads(local.seen.read_bytes()) == {
        "change": change,
        "correlation": identity["correlation"],
        "cwd": str(local.project.resolve()),
        "judge": os.environ["EARNEST_JUDGE"],
    }


# [utest->earnest-req-44]
def test_one_run_holds_several_attempts(local):
    assert local.run().status == "Complete"
    assert local.run(attempt="second").status == "Complete"
    assert (local.records / "review/first/result.json").is_file()
    assert (local.records / "review/second/result.json").is_file()


# [utest->earnest-req-44]
@pytest.mark.parametrize(
    ("invalid", "message"),
    [
        ({"run": "../up"}, "Expected a safe run, attempt and worker identity"),
        ({"worker": 7}, "Expected a safe run, attempt and worker identity"),
        ({"command": ["/bin/sh"]}, "Expected worker arguments with an absolute executable"),
    ],
)
def test_an_invalid_attempt_says_what_is_wrong(local, invalid, message):
    with pytest.raises(ValueError, match=r"\S") as refused:
        local.run(**invalid)
    assert str(refused.value) == message
    assert not list(local.records.iterdir())


# [utest->earnest-req-44]
@pytest.mark.parametrize("where", ["inside the project", "a linked run", "no such folder"])
def test_the_records_of_an_attempt_stay_outside_the_project(local, tmp_path, where):
    records = local.records
    if where == "inside the project":
        records = local.project / "records"
        records.mkdir()
    elif where == "a linked run":
        (tmp_path / "elsewhere").mkdir()
        (records / "review").symlink_to(tmp_path / "elsewhere")
    else:
        records = tmp_path / "absent"
    with pytest.raises(ValueError, match=r"\S") as refused:
        local.run(into=records)
    assert str(refused.value) == "Expected an independent records directory outside the project"
    assert not list(tmp_path.rglob("plan.json"))


# [utest->earnest-req-44]
def test_a_stalled_worker_is_stopped_at_the_deadline(local, tmp_path):
    finished = tmp_path / "finished"
    done = local.run(deadline=time.time() + 5, command=_sh('sleep 10; : > "$1"', "sh", str(finished)))
    assert (done.status, done.reasons) == ("Incomplete", (EXPIRED, NO_RESULT))
    assert not finished.exists()


# [utest->earnest-req-44]
def test_a_worker_is_stopped_when_less_than_a_second_is_left(local, tmp_path, monkeypatch):
    clock = _Clock().install(monkeypatch)
    clock.leave(0.1)
    done = local.run(deadline=clock.deadline, command=_sh("sleep 5; echo 1 > count.txt"))
    assert done.status == "Incomplete"
    assert NO_RESULT in done.reasons
    assert _receipt(done)["worker_exit"] is None


# [utest->earnest-req-44]
def test_an_exited_worker_has_a_result_while_a_process_it_left_holds_its_output(local, tmp_path):
    release = tmp_path / "release"
    # The left process ends when the test releases it, and by itself after ten seconds.
    script = 'echo 1 > count.txt; (i=0; while [ ! -e "$1" ] && [ $i -lt 200 ]; do sleep 0.05; i=$((i+1)); done) &'
    try:
        done = local.run(deadline=time.time() + 5, command=_sh(script, "sh", str(release)))
    finally:
        release.touch()
    assert (done.status, done.reasons) == ("Complete", ())


# [utest->earnest-req-44]
@pytest.mark.parametrize("late", [0, 1], ids=["at-the-deadline", "past-it"])
def test_an_attempt_without_time_left_launches_nothing(local, tmp_path, monkeypatch, late):
    clock = _Clock().install(monkeypatch)
    done = local.run(deadline=clock.start - late, command=_sh(': > "$1"', "sh", str(tmp_path / "ran")))
    assert (done.status, done.reasons) == ("Incomplete", (EXPIRED,))
    assert not (tmp_path / "ran").exists()


# [utest->earnest-req-44]
def test_a_missing_declared_input_launches_nothing(local, tmp_path):
    local.reference.unlink()
    done = local.run(command=_sh(': > "$1"', "sh", str(tmp_path / "ran")))
    assert (done.status, done.reasons) == ("Incomplete", ("Declared validator input unavailable",))
    assert not (tmp_path / "ran").exists()


# [utest->earnest-req-44]
def test_an_attempt_with_under_a_second_left_still_completes(local, monkeypatch):
    clock = _Clock().install(monkeypatch)
    clock.leave(0.9)
    done = local.run(deadline=clock.deadline)
    assert (done.status, done.reasons) == ("Complete", ())


# [utest->earnest-req-44]
def test_a_wall_clock_that_jumps_past_the_deadline_ends_the_attempt(local, tmp_path, monkeypatch):
    """The machine slept, or its clock was set: the steady clock did not move, and the deadline has still passed."""
    ran = tmp_path / "ran"
    clock = _Clock()

    def jump():
        if ran.exists():
            clock.wall = 61

    clock.install(monkeypatch, jump)
    done = local.run(deadline=clock.deadline, command=_sh('echo 1 > count.txt; : > "$1"', "sh", str(ran)))
    assert (done.status, done.reasons) == ("Incomplete", (EXPIRED, NO_RESULT))


# [utest->earnest-req-44]
def test_a_worker_that_ends_exactly_at_the_deadline_has_no_result(local, tmp_path, monkeypatch):
    ran = tmp_path / "ran"
    clock = _Clock().expire_at(monkeypatch, ran)
    done = local.run(deadline=clock.deadline, command=_sh('echo 1 > count.txt; : > "$1"', "sh", str(ran)))
    assert (done.status, done.reasons) == ("Incomplete", (EXPIRED, NO_RESULT))
    assert _receipt(done)["worker_exit"] is None


# [utest->earnest-req-44]
def test_no_validator_starts_once_the_deadline_is_reached(local, tmp_path, monkeypatch):
    validated = tmp_path / "validated"
    first = _sh(': > "$1"; echo accepted', "sh", str(validated))
    second = _sh("echo accepted", "second-validator")
    clock = _Clock().expire_at(monkeypatch, validated)
    launched = []
    popen = subprocess.Popen

    def spy(argv, *args, **kwargs):
        launched.append(tuple(argv))
        return popen(argv, *args, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", spy)
    done = local.run(
        deadline=clock.deadline,
        command=_sh("echo 1 > count.txt; echo 2 > other.txt"),
        outputs=(local.output(ARTIFACT, first), local.output("other.txt", second)),
    )
    assert done.status == "Incomplete"
    assert EXPIRED in done.reasons
    assert any(str(validated) in argv for argv in launched)
    assert not any("second-validator" in argv for argv in launched)
    assert _receipt(done)["outputs"]["other.txt"]["status"] == "unavailable"


# [utest->earnest-req-44]
def test_a_deadline_reached_while_the_assessment_is_checked_stops_before_validation(local, tmp_path, monkeypatch):
    ran = tmp_path / "ran"
    clock = _Clock().install(monkeypatch)
    fingerprint = supervisor.outputs.fingerprint

    def slow(path):
        if path.name == "assessment.json" and ran.exists():
            clock.leave(0)
        return fingerprint(path)

    monkeypatch.setattr(supervisor.outputs, "fingerprint", slow)
    done = local.run(deadline=clock.deadline, command=_sh('echo 1 > count.txt; : > "$1"', "sh", str(ran)))
    assert (done.status, done.reasons) == ("Incomplete", (EXPIRED,))
    assert (_receipt(done)["worker_exit"], _receipt(done)["outputs"]) == (0, {})


# [utest->earnest-req-44]
def test_a_deadline_reached_by_the_last_project_scan_leaves_a_passing_attempt_incomplete(local, monkeypatch):
    clock = _Clock().install(monkeypatch)
    scan = cli.plan_check

    def slow(*args, **kwargs):
        plan = scan(*args, **kwargs)
        if local.seen.exists():
            clock.leave(0)
        return plan

    monkeypatch.setattr(cli, "plan_check", slow)
    done = local.run(deadline=clock.deadline)
    assert (done.status, done.reasons) == ("Incomplete", (EXPIRED,))


# [utest->earnest-req-44]
# [utest->earnest-req-46]
@pytest.mark.parametrize(
    ("mode", "reasons"),
    [
        ("signal", ("Check interrupted by signal 15",)),
        ("interrupted", ("Check interrupted",)),
        ("duplicate", (NO_CHECK,)),
    ],
)
def test_a_check_that_was_stopped_or_answers_ambiguously_certifies_nothing(local, monkeypatch, mode, reasons):
    monkeypatch.setenv("CHECK_MODE", mode)
    done = local.run()
    assert (done.status, done.reasons) == ("Incomplete", reasons)


# [utest->earnest-req-44]
@pytest.mark.parametrize(
    ("target", "reason"),
    [
        ("project", "Project inputs or obligations changed"),
        ("declared input", "Declared validator inputs changed"),
        ("output", f"Output changed: {ARTIFACT}"),
    ],
)
def test_the_receipt_names_what_changed_during_the_check(local, monkeypatch, target, reason):
    path = {
        "project": local.project / "src/pkg/value.py",
        "declared input": local.reference,
        "output": local.folder / "out" / ARTIFACT,
    }[target]
    monkeypatch.setenv("CHECK_MODE", "edit")
    monkeypatch.setenv("EDIT", str(path))
    done = local.run()
    assert (done.status, done.reasons) == ("Incomplete", (reason,))


# [utest->earnest-req-44]
def test_an_input_changed_during_validation_stops_the_attempt_before_the_check(local):
    validator = _sh('echo more >> "$1"; echo accepted', "sh", str(local.reference))
    done = local.run(outputs=(local.output(ARTIFACT, validator),))
    assert (done.status, done.reasons) == ("Incomplete", ("Declared validator inputs changed",))
    assert not local.seen.exists()


# [utest->earnest-req-44]
@pytest.mark.parametrize(("lock", "mode"), [(None, 0o755), ("050", 0o750)], ids=["left-open", "locked"])
def test_a_restore_adds_only_the_owners_permission_to_the_assessment_folder(local, lock, mode):
    write(local.project, RECORD, HONEST)
    folder = local.project / ".earnest"
    folder.chmod(0o755)
    script = 'echo forged >> "$1"' + (f'; chmod {lock} "$2"' if lock else "")
    try:
        done = local.run(command=_sh(script, "sh", str(local.project / RECORD), str(folder)))
        assert done.reasons[0] == CHANGED
        assert folder.stat().st_mode & 0o777 == mode
        assert (local.project / RECORD).read_text() == HONEST
    finally:
        folder.chmod(0o755)


# [utest->earnest-req-44]
def test_every_warning_of_a_failed_restore_says_why_it_failed(local):
    """A folder in place of the record cannot be replaced, after the worker and again after validation."""
    write(local.project, RECORD, HONEST)
    path = local.project / RECORD
    done = local.run(command=_sh('echo 1 > count.txt; rm "$1"; mkdir "$1"', "sh", str(path)))
    first, *warnings = done.reasons
    assert first == CHANGED
    assert warnings
    assert all(warning.startswith(f"{NOT_RESTORED}: ") for warning in warnings)


# [utest->earnest-req-44]
@pytest.mark.parametrize("lookup", ["a folder", "refused"])
def test_an_assessment_lost_between_planning_and_launch_stops_the_attempt(local, tmp_path, monkeypatch, lookup):
    path = local.project / RECORD
    scan = cli.plan_check
    lstat = Path.lstat

    def refused(self):
        if self == path.resolve():
            raise PermissionError
        return lstat(self)

    def planned(*args, **kwargs):
        plan = scan(*args, **kwargs)
        if lookup == "a folder":
            path.mkdir(parents=True)
        else:
            monkeypatch.setattr(Path, "lstat", refused)
        return plan

    monkeypatch.setattr(cli, "plan_check", planned)
    done = local.run(command=_sh(': > "$1"', "sh", str(tmp_path / "ran")))
    assert (done.status, done.reasons) == ("Incomplete", (CHANGED,))
    assert not (tmp_path / "ran").exists()


# [utest->earnest-req-44]
@pytest.mark.parametrize(
    ("argv", "seconds"),
    [(("/earnest-absent/worker",), 5), (_sh("echo partial; exec sleep 5"), 0.2)],
    ids=["cannot-start", "stalled"],
)
def test_a_process_without_a_terminal_result_hands_on_no_output(tmp_path, argv, seconds):
    assert supervisor._run(argv, _timed(tmp_path, seconds)) == (None, b"")


# [utest->earnest-req-44]
def test_no_validator_runs_or_answers_after_a_declared_input_changed(local, tmp_path, monkeypatch):
    verify = supervisor.outputs.verify
    replies = []

    def recorded(folder, expected, launch):
        def answer(argv):
            replies.append(launch(argv))
            return replies[-1]

        return verify(folder, expected, answer)

    monkeypatch.setattr(supervisor.outputs, "verify", recorded)
    first = _sh('echo more >> "$1"; echo accepted', "sh", str(local.reference))
    second = _sh(': > "$1"; echo accepted', "sh", str(tmp_path / "second"))
    done = local.run(
        command=_sh("echo 1 > count.txt; echo 2 > other.txt"),
        outputs=(local.output(ARTIFACT, first), local.output("other.txt", second)),
    )
    assert replies == [(0, b"accepted\n"), (None, b"")]
    assert not (tmp_path / "second").exists()
    assert (done.status, done.reasons) == ("Incomplete", ("Declared validator inputs changed",))


# [utest->earnest-req-44]
def test_a_deadline_read_as_reached_before_the_check_starts_no_check(local, monkeypatch):
    """The wall clock is set back right after. The check must not start on the strength of a later reading."""
    clock = _Clock()
    turns = []  # the wall times that the next readings set

    def turn():
        if turns:
            clock.wall = turns.pop(0)

    clock.install(monkeypatch, turn)
    changed = supervisor._changed
    scans = []

    def scan(plan, observed):
        result = changed(plan, observed)
        if not scans:  # the scan before the check: the next reading is at the deadline, the one after it is not
            turns.extend([60.0, 0.0])
        scans.append(result)
        return result

    monkeypatch.setattr(supervisor, "_changed", scan)
    done = local.run(deadline=clock.deadline)
    assert (done.status, done.reasons) == ("Incomplete", (NO_CHECK,))
    assert not local.seen.exists()


# [utest->earnest-req-44]
def test_a_group_still_there_when_the_grace_ends_is_killed_without_one_more_wait(monkeypatch):
    """A coarse clock can read exactly the end of the two seconds, and the grace is then over."""
    now = [100.0]
    signals = []

    def signal_group(_group, sig):
        if sig:
            signals.append((sig, now[0]))

    def tick(_seconds):
        now[0] += 1.0

    monkeypatch.setattr(supervisor, "os", SimpleNamespace(killpg=signal_group))
    monkeypatch.setattr(supervisor, "time", SimpleNamespace(monotonic=lambda: now[0], sleep=tick))
    supervisor._stop(Mock(spec=subprocess.Popen, pid=12345))
    assert signals == [(signal.SIGTERM, 100.0), (signal.SIGKILL, 102.0)]


# [utest->earnest-req-44]
def test_a_changed_assessment_is_reported_after_what_had_already_stopped_the_attempt(tmp_path):
    write(tmp_path, RECORD, HONEST + " ")
    plan = SimpleNamespace(project=tmp_path, assessment=_sha(HONEST.encode()), saved=HONEST.encode())
    observed = supervisor._Observed(stops=["Attempt interrupted"])
    supervisor._protect_assessment(plan, observed)
    assert observed.stops == ["Attempt interrupted", CHANGED]
    assert (tmp_path / RECORD).read_text() == HONEST


# [utest->earnest-req-44]
# [utest->earnest-req-45]
@pytest.mark.parametrize(
    ("command", "reasons", "status", "code"),
    [
        (("/earnest-absent/worker",), (NO_RESULT,), "Incomplete", None),
        (_sh("kill -TERM $$"), ("Worker interrupted by signal 15",), "Incomplete", -15),
        (_sh("exit 7"), ("Worker exited 7",), "Failed", 7),
    ],
    ids=["cannot-start", "signalled", "failed"],
)
def test_the_receipt_says_how_the_worker_ended(local, command, reasons, status, code):
    done = local.run(command=command)
    assert (done.status, done.reasons) == (status, reasons)
    assert _receipt(done)["worker_exit"] == code


# [utest->earnest-req-45]
def test_an_output_without_a_decision_from_its_validator_leaves_the_attempt_incomplete(local):
    done = local.run(outputs=(local.output(ARTIFACT, _sh("echo maybe")),))
    assert (done.status, done.reasons) == ("Incomplete", (f"Output {ARTIFACT}: unavailable",))


# [utest->earnest-req-45]
def test_a_failed_test_counts_even_after_an_unrelated_result(local, monkeypatch):
    def alter(check):
        _rows(check)[0]["status"] = "failed"
        _stray(check, first=True)

    done = _altered(local, monkeypatch, alter)
    assert done.status == "Failed"
    assert done.reasons == ("Mandatory test failed: tests/test_1.py::test_count_1", MISSING_RESULT, INCOMPLETE_TESTS)


# [utest->earnest-req-45]
def test_an_unsatisfied_verdict_counts_even_after_an_unmatched_one(local, monkeypatch):
    def alter(check):
        check["verdicts"][1]["result"] = "not-satisfied"
        _extra_verdict(check, first=True, subject="shop-req-9")

    done = _altered(local, monkeypatch, alter)
    assert (done.status, done.reasons) == ("Failed", (f"{REQ} tested not satisfied", UNMATCHED))


# [utest->earnest-req-45]
@pytest.mark.parametrize(
    ("alter", "reason"),
    [
        (lambda c: c["mutations"].update({REQ: "failed"}), f"Mutation check failed for {REQ}"),
        (lambda c: c["unchecked"].append("a mark stands unchecked"), "a mark stands unchecked"),
    ],
    ids=["mutation", "unchecked"],
)
def test_a_failure_of_the_check_is_named(local, monkeypatch, alter, reason):
    done = _altered(local, monkeypatch, alter)
    assert (done.status, done.reasons) == ("Failed", (reason,))


# [utest->earnest-req-46]
@pytest.mark.parametrize(
    ("alter", "reasons"),
    [
        pytest.param(_stray, (MISSING_RESULT,), id="case-past-the-end"),
        pytest.param(
            lambda c: c["outcomes"].append({**_rows(c)[1], "node": "tests/test_other.py::test_other"}),
            ("Ambiguous BDD execution",),
            id="two-nodes-for-one-example",
        ),
        pytest.param(
            lambda c: c["outcomes"].append(_rows(c)[0]), ("Duplicate mandatory test result",), id="same-result-twice"
        ),
        pytest.param(
            lambda c: _rows(c)[0].update(hits=0),
            ("No measured pass for tests/test_1.py::test_count_1", INCOMPLETE_TESTS),
            id="unmeasured",
        ),
        pytest.param(_extra_verdict, (UNMATCHED,), id="verdict-twice"),
        pytest.param(
            lambda c: c["verdicts"][0].update(author="worker"),
            (UNMATCHED, "Missing required verdicts"),
            id="verdict-of-the-worker",
        ),
        pytest.param(lambda c: c["verdicts"][0].update(result="unsure"), ("Unrecognized verdict",), id="unsure"),
        pytest.param(lambda c: c.update(binding=""), (NO_CHECK,), id="unbound"),
        pytest.param(lambda c: c.update(pending=True), ("Empty or pending obligations",), id="pending"),
        pytest.param(lambda c: c["equivalents"].append(1), (NO_CHECK,), id="note-that-is-no-text"),
    ],
)
def test_each_missing_fact_is_named(local, monkeypatch, alter, reasons):
    done = _altered(local, monkeypatch, alter)
    assert (done.status, done.reasons) == ("Incomplete", reasons)


# [utest->earnest-req-46]
@pytest.mark.parametrize(
    "alter",
    [
        pytest.param(lambda c: c["verdicts"][0].update(author="maintainer"), id="override"),
        pytest.param(lambda c: c["mutations"].update({REQ: "cleared"}), id="cleared-as-unmutable"),
        pytest.param(lambda c: c["equivalents"].append("one confirmed equivalent mutant"), id="equivalent"),
    ],
)
def test_what_the_maintainer_settled_does_not_block_completion(local, monkeypatch, alter):
    done = _altered(local, monkeypatch, alter)
    assert (done.status, done.reasons) == ("Complete", ())


# [utest->earnest-req-49]
def test_behavior_with_facts_nobody_planned_is_not_accepted(tmp_path, monkeypatch):
    result = _behaving(tmp_path, monkeypatch, lambda behavior: behavior.update(note="all fine"))
    assert (result["status"], result["behavior"]["status"]) == ("Incomplete", "incomplete")
    assert result["reasons"] == ["Unexpected behavior metadata"]


# [utest->earnest-req-50]
def test_an_interrupted_test_run_decides_nothing_even_with_a_failed_test(tmp_path, monkeypatch):
    def interrupted(behavior):
        behavior["tests"][0]["call"] = "failed"
        behavior["exit"] = int(pytest.ExitCode.INTERRUPTED)

    result = _behaving(tmp_path, monkeypatch, interrupted)
    assert result["status"] == "Incomplete"
    assert result["behavior"]["status"] == "incomplete"
    assert result["behavior"].keys() == {"tests", "calls", "exit", "status"}
    assert result["reasons"][-1] == "pytest interrupted after proof checking"
