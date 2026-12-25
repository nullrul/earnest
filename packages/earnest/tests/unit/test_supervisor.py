"""Decide local attempts through supervise, replacing only the three child processes."""

import json
import os
import select
import signal
import subprocess
import sys
import time
from importlib import import_module
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from earnest import cli
from tests.open_changes_support import MAIN, item, main, offline, snapshot_files
from tests.sarif import write


REQ = "shop-req-1"
ARTIFACT = "count.txt"
HONEST = '{"evidence": {}, "judge": {"requirements": {}}, "version": 4}'
CHANGED = "Saved assessment changed or unreadable"


def _passing_check(plan):
    bound: cli.CheckPlan = plan["plan"]
    return {
        "correlation": plan["correlation"],
        "plan": bound,
        "exit": 0,
        "binding": "sha256:" + "a" * 64,
        "pending": False,
        "outcomes": [
            {
                "case": i,
                "node": case["node"] or "tests/test_shop_scn_1.py::test_shop_scn_1",
                "status": "passed",
                "hits": 1,
            }
            for i, case in enumerate(bound["cases"])
        ],
        "verdicts": [
            {"subject": REQ, "question": question, "result": "satisfied", "author": "judge"}
            for question in ("implemented", "tested")
        ],
        "mutations": {REQ: "passed"},
        "equivalents": [],
        "unchecked": [],
    }


@pytest.fixture
def local(files_repo, tmp_path, monkeypatch):
    supervisor = import_module("earnest.supervisor")
    output = import_module("earnest.outputs").Output
    project = files_repo({MAIN: main(item(1))})
    offline(project, 1)
    monkeypatch.setenv("EARNEST_JUDGE", f"stub:{project / 'stub.json'}")
    records = tmp_path / "records"
    records.mkdir()
    folder = records / "review" / "first"
    validator = tmp_path / "validator.py"
    validator.write_text("print('accepted')\n")
    validate = (sys.executable, str(validator))
    defaults = {
        "run": "review",
        "attempt": "first",
        "worker": "Local-1",
        "deadline": time.time() + 60,
        "command": (sys.executable, "-c", "print('worker-only')"),
        "inputs": (validator,),
        "outputs": (output(path=ARTIFACT, validator=validate),),
    }
    calls = []

    def run(
        *,
        alter=None,
        missing=False,
        child_exit=None,
        validation=b"accepted\n",
        before_check=None,
        worker_ends=None,
        **options,
    ):
        job = supervisor.Attempt(**(defaults | options))

        def launch(argv, *args, **kwargs):
            calls.append(tuple(argv))
            plan = json.loads((folder / "plan.json").read_bytes())
            out = folder / "out"
            if tuple(argv) == job.command:
                assert not any(out.iterdir())
                assert plan["plan"] == cli.plan_check(project)
                if not missing:
                    write(out, ARTIFACT, "1")
                # A worker's own plausible pass is never the check child's response.
                borrowed = json.dumps(_passing_check(plan))
                write(out, "result.json", borrowed)
                return worker_ends() if worker_ends else 0, borrowed.encode()
            if tuple(argv[:-1]) == validate:
                assert argv[-1] == str(out / ARTIFACT)
                if before_check:
                    before_check()
                return 0, validation
            assert "-I" in argv
            check = _passing_check(plan)
            if alter:
                alter(check)
            code = check["exit"] if child_exit is None else child_exit
            return code, json.dumps(check).encode()

        monkeypatch.setattr(supervisor, "_run", launch)
        return supervisor.supervise(project, job, records)

    return SimpleNamespace(run=run, calls=calls, supervisor=supervisor, records=records, folder=folder, project=project)


# [utest->earnest-req-44]
def test_expired_attempt_is_reserved_once_without_launch_even_after_worker_replacement(local):
    previous = os.umask(0)
    try:
        expired = local.run(deadline=time.time() - 1)
    finally:
        os.umask(previous)
    assert expired.status == "Incomplete"
    assert expired.receipt == local.folder / "result.json"
    assert expired.receipt.stat().st_mode & 0o777 == 0o666  # an ordinary file: the umask alone narrows it
    assert json.loads(expired.receipt.read_bytes())["worker_exit"] is None
    before = snapshot_files(local.records, "review")
    with pytest.raises(FileExistsError):
        local.run(worker="local-2")
    assert snapshot_files(local.records, "review") == before
    assert not local.calls


# [utest->earnest-req-44]
@pytest.mark.parametrize(
    "invalid",
    [
        {"run": ".."},
        {"attempt": "nested/name"},
        {"worker": ""},
        {"deadline": float("inf")},
        {"command": ("python", "worker.py")},
        {"command": ()},
        {"command": (sys.executable, "worker\0.py")},
        {"command": (sys.executable, 5)},
        {"outputs": ()},
    ],
)
def test_invalid_plan_cannot_start_a_worker(local, invalid):
    with pytest.raises(ValueError, match=r"\S"):
        local.run(**invalid)
    assert not local.calls
    assert not local.folder.exists()


# [utest->earnest-req-44]
@pytest.mark.parametrize("before", [True, False], ids=["saved", "absent"])
@pytest.mark.parametrize("edit", ["edited", "hard-linked", "removed", "fifo"])
def test_a_changed_assessment_stops_the_attempt_before_the_check(local, tmp_path, before, edit):
    path = local.project / ".earnest/assessment.json"
    empty = '{"evidence": {}, "judge": {"requirements": {}}, "version": 4}'
    if before:
        write(local.project, ".earnest/assessment.json", empty)
    path.parent.mkdir(exist_ok=True)

    def validated():
        path.unlink(missing_ok=True)
        if edit == "fifo":
            os.mkfifo(path)
        elif edit != "removed":
            path.write_text(empty + " ")
        if edit == "hard-linked":
            (tmp_path / "alias").hardlink_to(path)

    done = local.run(before_check=validated)
    assert (path.read_text() if path.exists() else None) == (empty if before else None)
    if edit == "removed" and not before:
        assert done.status == "Complete"
        return
    assert done.status == "Incomplete"
    assert done.reasons == ("Saved assessment changed or unreadable",)
    assert not any("-I" in call for call in local.calls)


# [utest->earnest-req-44]
def test_an_assessment_that_was_never_a_file_of_its_own_stops_the_attempt(local, tmp_path):
    """Its version is unknown before and after the worker, so nothing would show an edit."""
    write(local.project, ".earnest/assessment.json", '{"evidence": {}, "judge": {"requirements": {}}, "version": 4}')
    (tmp_path / "alias").hardlink_to(local.project / ".earnest/assessment.json")
    done = local.run()
    assert (done.status, done.reasons) == ("Incomplete", ("Saved assessment changed or unreadable",))
    assert not local.calls


# [utest->earnest-req-44]
@pytest.mark.parametrize("saved", [True, False], ids=["saved", "absent"])
@pytest.mark.parametrize("end", [0, 7, -signal.SIGKILL, None, KeyboardInterrupt], ids=str)
def test_a_forged_assessment_is_undone_however_the_worker_ends(local, saved, end):
    honest = '{"evidence": {}, "judge": {"requirements": {}}, "version": 4}'
    path = local.project / ".earnest/assessment.json"
    if saved:
        write(local.project, ".earnest/assessment.json", honest)

    def forge():
        write(local.project, ".earnest/assessment.json", honest + " ")
        if end is KeyboardInterrupt:
            raise end
        return end

    done = local.run(worker_ends=forge)
    assert done.status == "Incomplete"
    assert "Saved assessment changed or unreadable" in done.reasons
    assert (path.read_text() if path.exists() else None) == (honest if saved else None)
    assert not any("-I" in call for call in local.calls)


# [utest->earnest-req-44]
@pytest.mark.parametrize("trick", ["linked folder", "file for folder", "locked folder", "folder for file"])
def test_a_worker_cannot_keep_the_old_assessment_from_coming_back(local, tmp_path, trick):
    honest = '{"evidence": {}, "judge": {"requirements": {}}, "version": 4}'
    write(local.project, ".earnest/assessment.json", honest)
    folder = local.project / ".earnest"
    path = folder / "assessment.json"

    def forge():
        path.write_text(honest + " ")
        if trick == "locked folder":
            folder.chmod(0o500)
        elif trick == "folder for file":
            path.unlink()
            path.mkdir()
        else:
            folder.rename(tmp_path / "elsewhere")
            if trick == "linked folder":
                folder.symlink_to(tmp_path / "elsewhere")
            else:
                folder.write_text("")
        return 0

    done = local.run(worker_ends=forge)
    assert (done.status, done.reasons[0]) == ("Incomplete", "Saved assessment changed or unreadable")
    if trick == "folder for file":  # nothing can read an answer from it, and the report asks for a repair
        assert "Saved assessment not restored" in done.reasons[1]
    else:
        assert len(done.reasons) == 1
        assert not folder.is_symlink()
        assert path.read_text() == honest


# [utest->earnest-req-44]
def test_an_assessment_edited_between_its_version_and_its_copy_stops_the_attempt(local, monkeypatch):
    """The copy would bring the edit back, so no worker starts without the bytes that the version names."""
    path = local.project / ".earnest/assessment.json"
    write(local.project, ".earnest/assessment.json", HONEST)
    fingerprint = local.supervisor.outputs.fingerprint

    def edited_after(target):
        version = fingerprint(target)
        if target == path:
            path.write_text(HONEST + " ")
        return version

    monkeypatch.setattr(local.supervisor.outputs, "fingerprint", edited_after)
    done = local.run()
    assert (done.status, done.reasons) == ("Incomplete", (CHANGED,))
    assert json.loads((local.folder / "plan.json").read_bytes())["assessment"] == ""
    assert not local.calls


# [utest->earnest-req-44]
@pytest.mark.parametrize("error", [PermissionError, OSError])
def test_an_assessment_that_cannot_be_looked_up_is_unreadable_and_not_absent(local, monkeypatch, error):
    path = local.project / ".earnest/assessment.json"
    lstat = Path.lstat

    def refused(self):
        if self == path:
            raise error
        return lstat(self)

    def lock():
        monkeypatch.setattr(Path, "lstat", refused)
        return 0

    done = local.run(worker_ends=lock)
    assert (done.status, done.reasons) == ("Incomplete", (CHANGED,))
    assert not any("-I" in call for call in local.calls)


# [utest->earnest-req-44]
def test_a_worker_that_hides_the_assessment_behind_a_link_loop_is_stopped(local):
    folder = local.project / ".earnest"

    def loop():
        folder.symlink_to(folder)
        return 0

    done = local.run(worker_ends=loop)
    assert (done.status, done.reasons) == ("Incomplete", (CHANGED,))
    assert not folder.is_symlink()


# [utest->earnest-req-44]
@pytest.mark.parametrize("saved", [True, False], ids=["saved", "absent"])
def test_a_forged_assessment_is_undone_when_the_validation_is_interrupted(local, saved):
    path = local.project / ".earnest/assessment.json"
    if saved:
        write(local.project, ".earnest/assessment.json", HONEST)

    def forge():
        write(local.project, ".earnest/assessment.json", HONEST + " ")
        raise KeyboardInterrupt

    done = local.run(before_check=forge)
    assert (done.status, done.reasons) == ("Incomplete", (CHANGED, "Attempt interrupted"))
    assert (path.read_text() if path.exists() else None) == (HONEST if saved else None)


# [utest->earnest-req-44]
@pytest.mark.parametrize("during", ["worker_ends", "before_check"])
@pytest.mark.parametrize("step", ["replace_file", "_assessment"])
def test_a_second_interrupt_during_the_restore_leaves_a_warning(local, monkeypatch, during, step):
    write(local.project, ".earnest/assessment.json", HONEST)

    def interrupted(*_args):
        raise KeyboardInterrupt

    def forge():
        write(local.project, ".earnest/assessment.json", HONEST + " ")
        replace = local.supervisor.reporter.replace_file
        if step == "_assessment":
            monkeypatch.setattr(local.supervisor, step, interrupted)
        else:
            monkeypatch.setattr(
                local.supervisor.reporter,
                step,
                lambda path, data: interrupted() if path.name == "assessment.json" else replace(path, data),
            )
        raise KeyboardInterrupt

    done = local.run(**{during: forge})
    assert done.status == "Incomplete"
    assert "Saved assessment not restored, restore it before another attempt" in done.reasons
    assert "Attempt interrupted" in done.reasons
    assert (CHANGED in done.reasons) == (step == "replace_file")


# [utest->earnest-req-44]
def test_the_check_itself_may_save_a_new_assessment(local):
    def save(_check):
        write(local.project, ".earnest/assessment.json", "{}")

    write(local.project, ".earnest/assessment.json", '{"evidence": {}, "judge": {"requirements": {}}, "version": 4}')
    done = local.run(alter=save)
    assert "Saved assessment changed or unreadable" not in done.reasons


# [utest->earnest-req-44]
def test_deadline_still_applies_when_the_successful_check_returns(local, monkeypatch):
    clock = Mock(wraps=time)
    clock.monotonic.return_value = time.monotonic()
    monkeypatch.setattr(local.supervisor, "time", clock)

    def advance(_check):
        clock.monotonic.return_value += 120

    done = local.run(alter=advance)
    assert len(local.calls) == 3
    assert done.status == "Incomplete"
    assert done.reasons


# [utest->earnest-req-44]
@pytest.mark.parametrize(
    "alter",
    [
        pytest.param(lambda c: c.update(correlation="prior-attempt"), id="old-attempt"),
        pytest.param(lambda c: c["plan"].update(project="/other"), id="other-project"),
        pytest.param(lambda c: c["plan"].update(scope="change:other"), id="other-scope"),
        pytest.param(lambda c: c["plan"].update(version="sha256:" + "b" * 64), id="old-inputs"),
        pytest.param(lambda c: c["plan"]["cases"][0].update(owner="shop-req-2"), id="other-obligation"),
    ],
)
def test_unrelated_observations_cannot_certify_the_current_worker(local, alter):
    assert local.run(alter=alter).status == "Incomplete"
    assert len(local.calls) == 3


def _unrelated_unit(check):
    (unit,) = [row for row in check["outcomes"] if row["node"] == "tests/test_1.py::test_count_1"]
    unit["node"] = "tests/test_1.py::test_another_count"


# [utest->earnest-req-46]
@pytest.mark.parametrize(
    "alter",
    [
        pytest.param(lambda c: c.update(binding=""), id="unbound"),
        pytest.param(lambda c: c.update(pending=True), id="pending"),
        pytest.param(lambda c: c["outcomes"].pop(), id="missing-case"),
        pytest.param(lambda c: c["outcomes"].append(c["outcomes"][0]), id="duplicate-case-node"),
        pytest.param(lambda c: c["outcomes"][0].update(case=99), id="unknown-case"),
        pytest.param(_unrelated_unit, id="other-test-in-same-file"),
        pytest.param(lambda c: c["outcomes"][0].update(hits=0), id="unmeasured"),
        pytest.param(lambda c: c["outcomes"][0].update(status="incomplete"), id="missing-pass"),
        pytest.param(lambda c: c["verdicts"][1].update(question="implemented"), id="duplicate-implementation"),
        pytest.param(lambda c: c["verdicts"][1].update(subject="shop-req-2"), id="other-subject"),
        pytest.param(lambda c: c["mutations"].clear(), id="no-detection"),
    ],
)
def test_each_required_fact_matters_even_at_exit_zero(local, alter):
    result = local.run(alter=alter)
    assert result.status == "Incomplete"
    assert result.reasons


# [utest->earnest-req-46]
def test_check_exit_must_agree_with_the_observation_and_succeed(local):
    assert local.run(child_exit=2).status == "Incomplete"


# [utest->earnest-req-45]
@pytest.mark.parametrize("failure", ["test", "verdict", "mutation"])
def test_known_failure_survives_missing_artifact_and_later_check_error(local, failure):
    def fail(check):
        check["exit"] = 2
        if failure == "mutation":
            check["mutations"][REQ] = "failed"
        else:
            check["mutations"].clear()
            if failure == "test":
                check["outcomes"][0]["status"] = "failed"
                check["verdicts"].clear()
            else:
                check["verdicts"][1]["result"] = "not-satisfied"

    result = local.run(missing=True, alter=fail)
    assert result.status == "Failed"
    assert result.reasons
    assert json.loads(result.receipt.read_bytes())["outputs"][ARTIFACT]["status"] == "missing"


# [utest->earnest-req-45]
@pytest.mark.parametrize(("missing", "status"), [(True, "Incomplete"), (False, "Complete")])
def test_a_current_passing_check_requires_the_actual_artifact(local, *, missing, status):
    done = local.run(missing=missing)
    assert done.status == status
    plan = json.loads((local.folder / "plan.json").read_bytes())
    check = json.loads(done.receipt.read_bytes())["check"]
    assert check["correlation"] == plan["correlation"]
    assert check["plan"] == plan["plan"]
    assert {case["kind"] for case in check["plan"]["cases"]} == {"utest", "bdd"}


# [utest->earnest-req-46]
@pytest.mark.parametrize(
    ("mode", "status"),
    [("extra-node", "Incomplete"), ("shared-node", "Incomplete"), ("distinct-parameters", "Complete")],
)
def test_one_node_per_bdd_example_but_distinct_unit_parameters(local, mode, status):
    write(
        local.project,
        "tests/shop_scn_1.feature",
        """Feature: Count
  @shop-scn-1
  Scenario Outline: Count 1 works
    Then check <shop>
    Examples:
      | shop |
      | east |
      | west |
""",
    )

    def executions(check):
        rows = check["outcomes"]
        cases = check["plan"]["cases"]
        east, west = [row for row in rows if cases[row["case"]]["kind"] == "bdd"]
        east["node"] += "[east]"
        west["node"] = east["node"] if mode == "shared-node" else west["node"] + "[west]"
        if mode == "extra-node":
            rows.append({**east, "node": "tests/test_extra.py::test_other"})
        (unit,) = [row for row in rows if cases[row["case"]]["kind"] == "utest"]
        rows.append({**unit, "node": unit["node"] + "[west]"})
        unit["node"] += "[east]"

    assert local.run(alter=executions).status == status


# [utest->earnest-req-44]
@pytest.mark.parametrize("event", ["deadline", "interrupt", "timely"])
def test_timing_of_rejected_output_keeps_both_reasons(local, monkeypatch, event):
    clock = Mock(wraps=time)
    clock.monotonic.return_value = time.monotonic()
    monkeypatch.setattr(local.supervisor, "time", clock)

    def finish(_check):
        if event == "interrupt":
            raise KeyboardInterrupt
        if event == "deadline":
            clock.monotonic.return_value += 120

    result = local.run(alter=finish, validation=b"rejected")
    assert len(local.calls) == 3
    assert result.status == ("Failed" if event == "timely" else "Incomplete")
    reasons = " ".join(result.reasons).lower()
    assert "reject" in reasons
    if event != "timely":
        assert event in reasons


# [utest->earnest-req-44]
@pytest.mark.parametrize("target", ["artifact", "reference"])
def test_final_project_scan_cannot_hide_a_late_edit(local, tmp_path, monkeypatch, target):
    path = local.folder / "out" / ARTIFACT if target == "artifact" else tmp_path / "validator.py"
    original = cli.plan_check

    def scan(*args, **kwargs):
        plan = original(*args, **kwargs)
        path.write_text("changed")
        return plan

    def after_check(_check):
        monkeypatch.setattr(cli, "plan_check", scan)

    result = local.run(alter=after_check)
    assert path.read_text() == "changed"
    assert result.status == "Incomplete"


# [utest->earnest-req-44]
def test_relative_validator_input_is_ambiguous_even_if_readable_before_launch(local, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    reference = Path("validator.py")
    assert reference.is_file()
    with pytest.raises(ValueError, match=r"(?i)absolute|input"):
        local.run(inputs=(reference,))
    assert not local.calls


# A leader that SIGTERM ends, or that exits at once, and its child, which holds the pipe open. On SIGTERM the child cleans
# up for a moment and says so, or it ignores the signal.
_FAMILY = """
import os, signal, sys, time
alive, leader_stays, cleans = map(int, sys.argv[1:])

def clean_up(*_):
    time.sleep(0.3)
    os.write(alive, b" cleaned")
    os._exit(0)

if os.fork():
    time.sleep(60 * leader_stays)
else:
    signal.signal(signal.SIGTERM, clean_up if cleans else signal.SIG_IGN)
    os.write(alive, str(os.getpid()).encode())
    time.sleep(60)
"""


# [utest->earnest-req-44]
@pytest.mark.parametrize("cleans", [True, False], ids=["member-cleans-up", "member-ignores-sigterm"])
@pytest.mark.parametrize("leader_stays", [True, False], ids=["leader-ends-on-sigterm", "leader-already-reaped"])
def test_a_stop_lets_the_group_clean_up_and_leaves_no_process_of_it(local, *, leader_stays, cleans):
    """A check killed too early would leave its runner behind, and a survivor could edit the restored assessment."""
    ours, alive = os.pipe()
    with os.fdopen(ours, "rb", buffering=0) as pipe:
        try:
            leader = subprocess.Popen(
                (sys.executable, "-c", _FAMILY, str(alive), str(int(leader_stays)), str(int(cleans))),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                pass_fds=(alive,),
                start_new_session=True,
            )
        finally:
            os.close(alive)
        with leader:
            member = int(pipe.read(20))
            if not leader_stays:
                leader.wait(timeout=30)
            local.supervisor._stop(leader)
        said = b""
        while ended := bool(select.select([pipe], [], [], 5)[0]):  # the pipe ends with its last holder
            if not (more := pipe.read(20)):
                break
            said += more
        if not ended:
            os.kill(member, signal.SIGKILL)
    assert ended
    assert said == (b" cleaned" if cleans else b"")
    assert leader.returncode == (-signal.SIGTERM if leader_stays else 0)


@pytest.fixture
def group(local, monkeypatch):
    """A child whose leader and last member end at set times of a fake clock, with the signals that its group got."""
    child = Mock(spec=subprocess.Popen, pid=123, args=("worker",), returncode=None)
    state = SimpleNamespace(child=child, now=100.0, leader_ends=100.0, group_ends=100.0, signals=[])

    def signal_group(pid, sig):
        assert pid == child.pid
        if sig:
            state.signals.append((sig, state.now))
        if state.now >= state.group_ends:
            raise state.refusal

    def communicate(*, timeout):
        limit = state.now + timeout
        state.now = max(state.now, min(limit, state.leader_ends))
        if state.leader_ends > limit:
            raise subprocess.TimeoutExpired(child.args, timeout)
        child.returncode = 0
        return b"", None

    def sleep(seconds):
        assert 0 < seconds <= 0.1
        state.now += seconds

    state.refusal = ProcessLookupError
    child.communicate.side_effect = communicate
    monkeypatch.setattr(local.supervisor, "os", SimpleNamespace(killpg=signal_group))
    state.clock = SimpleNamespace(monotonic=lambda: state.now, sleep=sleep)
    monkeypatch.setattr(local.supervisor, "time", state.clock)
    return state


# [utest->earnest-req-44]
@pytest.mark.parametrize("refusal", [ProcessLookupError, PermissionError], ids=["empty", "zombies-on-macos"])
@pytest.mark.parametrize(
    ("leader_ends", "group_ends", "killed"),
    [(0, 0, 0), (0.5, 0.5, 0.5), (0.5, 1.5, 1.5), (0, 1.5, 1.5), (0.5, 60, 2), (60, 60, 2)],
    ids=["gone", "together", "member-later", "leader-gone-member-later", "stubborn-member", "stubborn-leader"],
)
def test_the_whole_group_shares_one_grace_wait_before_the_kill(
    local, group, *, refusal, leader_ends, group_ends, killed
):
    group.refusal = refusal
    group.leader_ends += leader_ends
    group.group_ends += group_ends
    local.supervisor._stop(group.child)
    (first, asked), (last, forced) = group.signals
    assert (first, asked) == (signal.SIGTERM, 100)
    assert last == signal.SIGKILL
    assert forced - 100 == pytest.approx(killed, abs=0.1)
    group.child.wait.assert_called_once()


# [utest->earnest-req-44]
@pytest.mark.parametrize("during", ["leader", "members"])
@pytest.mark.parametrize("refusal", [None, ProcessLookupError, PermissionError], ids=["killed", "empty", "zombies"])
def test_a_second_interrupt_during_the_grace_wait_still_kills_the_group(local, group, refusal, during):
    """A worker that ignores SIGTERM would otherwise survive and could edit the assessment after its restore.

    macOS answers EPERM for a group of zombies. Neither refusal may hide the interrupt.
    """
    group.group_ends += 60

    def interrupt(*_, **__):
        if refusal:
            group.refusal, group.group_ends = refusal, group.now
        raise KeyboardInterrupt

    if during == "leader":
        group.child.communicate.side_effect = interrupt
    else:
        group.clock.sleep = interrupt
    with pytest.raises(KeyboardInterrupt):
        local.supervisor._stop(group.child)
    assert [sig for sig, _ in group.signals] == [signal.SIGTERM, signal.SIGKILL]


# [utest->earnest-req-44]
def test_private_interrupt_preserves_correlation_without_changing_the_public_cli(local, monkeypatch, capsys):
    monkeypatch.chdir(local.project)
    monkeypatch.setattr(cli, "_check", Mock(side_effect=KeyboardInterrupt))
    assert cli.main(["check"]) == 2
    assert capsys.readouterr() == ("", "earnest: interrupted\n")

    code = cli.observe_check("interrupted-attempt")
    out, err = capsys.readouterr()
    assert err == ""
    check = json.loads(out)
    assert check["correlation"] == "interrupted-attempt"
    assert check["exit"] == code == 130


# [utest->earnest-req-44]
@pytest.mark.parametrize(
    ("code", "status"),
    [(130, "Incomplete"), (-signal.SIGTERM, "Incomplete"), (2, "Failed")],
    ids=["caught-interruption", "signal-exit", "tool-error"],
)
def test_rejection_before_check_exit_distinguishes_interruption_from_error(local, code, status):
    def stop(check):
        check.update(exit=code, verdicts=[], mutations={})

    result = local.run(validation=b"rejected", alter=stop, child_exit=code)
    assert len(local.calls) == 3
    assert result.status == status
    reasons = " ".join(result.reasons).lower()
    assert "reject" in reasons
    assert ("interrupt" in reasons) == (code != 2)
