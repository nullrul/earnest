"""The limits of the original pytest run, and the process call that enforces them.

A tag covers every test down to the next one.
"""

import os
import subprocess
import sys
import time
from types import SimpleNamespace

import pytest

from earnest import evidence, pytest_runner


BINDING = "sha256:" + "a" * 64


def python(code):
    return [sys.executable, "-c", code]


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def assert_ended(pid):
    """Wait for the process whose number is in the file pid to end."""
    number = int(pid.read_text(encoding="utf-8"))
    deadline = time.monotonic() + 5
    while alive(number) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not alive(number)


@pytest.fixture
def clock(monkeypatch):
    """Let a test say what time the limits see."""
    now = SimpleNamespace(at=1000.0)
    monkeypatch.setattr(pytest_runner, "time", SimpleNamespace(monotonic=lambda: now.at))
    return now


# [utest->earnest-req-106]
def test_a_call_without_a_limit_of_its_own_waits_once_for_the_whole_total(tmp_path, monkeypatch):
    waits, communicate = [], subprocess.Popen.communicate

    def wait(child, *args, **kwargs):
        waits.append(kwargs["timeout"])
        return communicate(child, *args, **kwargs)

    monkeypatch.setattr(subprocess.Popen, "communicate", wait)
    monkeypatch.setattr(evidence, "_POLL", 0.01)
    done = evidence._process(python("import time; time.sleep(0.2); print('done')"), tmp_path, {})
    assert (done.returncode, done.stdout) == (0, b"done\n")
    assert waits == [900]


# [utest->earnest-req-167]
def test_the_original_run_may_take_four_hours():
    assert evidence.ORIGINAL_TIMEOUT == 14400


def test_a_run_within_its_limits_keeps_all_output_across_the_looks(tmp_path, monkeypatch):
    monkeypatch.setattr(evidence, "_POLL", 0.02)
    monkeypatch.setattr(evidence, "RUN_TIMEOUT", 0.01)  # the total of the other runs does not apply
    looks = []

    def within():
        looks.append(None)
        return False

    code = (
        "import sys, time\n"
        "for n in range(5):\n"
        "    print(n, flush=True); print(n, file=sys.stderr, flush=True); time.sleep(0.1)\n"
        "raise SystemExit(3)"
    )
    done = evidence._process(python(code), tmp_path, {}, within)
    assert (done.returncode, done.stdout, done.stderr) == (3, b"0\n1\n2\n3\n4\n", b"0\n1\n2\n3\n4\n")
    assert len(looks) > 1


def test_a_run_over_a_limit_is_ended_with_all_that_it_started(tmp_path, monkeypatch):
    monkeypatch.setattr(evidence, "_POLL", 0.02)
    pid = tmp_path / "pid"
    command = ["/bin/sh", "-c", f"sleep 60 & echo $! > {pid}; wait"]
    started = time.monotonic()
    assert evidence._process(command, tmp_path, {}, lambda: pid.exists() and pid.stat().st_size > 0) is None
    assert time.monotonic() - started < 30
    assert_ended(pid)


def test_an_interrupted_look_at_the_limits_ends_the_run(tmp_path, monkeypatch):
    monkeypatch.setattr(evidence, "_POLL", 0.02)
    pid = tmp_path / "pid"
    command = ["/bin/sh", "-c", f"sleep 60 & echo $! > {pid}; wait"]

    def interrupt():
        if pid.exists() and pid.stat().st_size > 0:
            raise KeyboardInterrupt
        return False

    with pytest.raises(KeyboardInterrupt):
        evidence._process(command, tmp_path, {}, interrupt)
    assert_ended(pid)


def test_the_idle_limit_is_passed_only_after_its_seconds(tmp_path, clock):
    limits = pytest_runner._Limits(tmp_path / "outcomes")  # which no phase has written yet
    clock.at = 1900.0
    assert not limits.over()
    assert limits.passed == ""
    clock.at = 1900.5
    assert limits.over()
    assert limits.passed == "it finished no test phase for 900 s"


def test_each_finished_phase_starts_the_idle_limit_again(tmp_path, clock):
    outcomes = tmp_path / "outcomes"
    limits = pytest_runner._Limits(outcomes)
    for at, written in ((1800.0, "setup\n"), (2600.0, "setup\ncall\n")):
        outcomes.write_text(written, encoding="utf-8")
        clock.at = at
        assert not limits.over()
    clock.at = 3500.0
    assert not limits.over()
    clock.at = 3500.5
    assert limits.over()
    assert limits.passed == "it finished no test phase for 900 s"


def test_the_total_limit_is_passed_only_after_its_seconds_even_with_progress(tmp_path, clock):
    outcomes = tmp_path / "outcomes"
    limits = pytest_runner._Limits(outcomes)
    for number in range(1, 19):
        outcomes.write_text("phase\n" * number, encoding="utf-8")
        clock.at = 1000.0 + 800 * number
        assert not limits.over()
    outcomes.write_text("phase\n" * 19, encoding="utf-8")
    clock.at = 15400.5
    assert limits.over()
    assert limits.passed == "it took more than 14400 s in total"


def test_the_total_limit_itself_is_still_within_it(tmp_path, clock, monkeypatch):
    monkeypatch.setattr(evidence, "ORIGINAL_TIMEOUT", 100)
    limits = pytest_runner._Limits(tmp_path / "outcomes")
    clock.at = 1100.0
    assert not limits.over()


def test_a_suite_that_stops_finishing_tests_is_ended_with_all_that_it_started(tmp_path, monkeypatch):
    monkeypatch.setattr(evidence, "RUN_TIMEOUT", 6)
    monkeypatch.setattr(evidence, "_POLL", 0.05)
    pid = tmp_path / "pid"
    (tmp_path / "test_stuck.py").write_text(
        "import subprocess\n"
        "def test_stuck():\n"
        "    child = subprocess.Popen(['sleep', '60'])\n"
        f"    open({str(pid)!r}, 'w').write(str(child.pid))\n"
        "    child.wait()\n",
        encoding="utf-8",
    )
    with pytest.raises(evidence.EvidenceError) as error:
        pytest_runner.run(tmp_path, [], BINDING)
    assert str(error.value) == "coverage: pytest timed out: it finished no test phase for 6 s"
    assert_ended(pid)


def test_a_suite_over_its_total_is_ended_although_its_tests_still_finish(tmp_path, monkeypatch):
    monkeypatch.setattr(evidence, "ORIGINAL_TIMEOUT", 3)
    monkeypatch.setattr(evidence, "_POLL", 0.05)
    (tmp_path / "test_long.py").write_text(
        "import time\nimport pytest\n"
        "@pytest.mark.parametrize('n', range(300))\n"
        "def test_long(n):\n"
        "    time.sleep(0.2)\n",
        encoding="utf-8",
    )
    started = time.monotonic()
    with pytest.raises(evidence.EvidenceError) as error:
        pytest_runner.run(tmp_path, [], BINDING)
    assert str(error.value) == "coverage: pytest timed out: it took more than 3 s in total"
    assert time.monotonic() - started < 30  # the whole suite takes a minute
