"""Run local processes and the private Earnest check against a disposable counter."""

import json
import sys
import time
from importlib import import_module

import pytest

from earnest import cli
from tests.open_changes_support import MAIN, delta, item, main, offline, rename_section
from tests.sarif import record


WORKER = """
import signal, sys
from pathlib import Path

assert sys.argv[2] == "worker argument with spaces"
Path("count.txt").write_text("1")
Path("result.json").write_text('{"status":"Complete"}')
print("worker stdout")
if sys.argv[1] == "interrupt":
    signal.raise_signal(signal.SIGTERM)
"""

VALIDATOR = """
import sys, time
from pathlib import Path

mode, manifest, output = sys.argv[1:]
manifest, output = Path(manifest), Path(output)
assert output == Path.cwd() / "count.txt"
match = output.read_text() == manifest.read_text()
manifest.with_name("validated").write_text(mode)
if mode == "change":
    manifest.write_text("2")
print("accepted" if match else "rejected", flush=True)
if mode == "stall":
    time.sleep(10)
"""


@pytest.fixture
def project(files_repo, monkeypatch):
    root = files_repo({MAIN: main(item(1)), delta("rename"): rename_section("Count 1", "First order")})
    offline(root, 1)
    monkeypatch.setenv("EARNEST_JUDGE", f"stub:{root / 'stub.json'}")
    return root


@pytest.fixture
def run(project, tmp_path):
    supervisor = import_module("earnest.supervisor")
    output = import_module("earnest.outputs").Output
    records = tmp_path / "records"
    records.mkdir()
    manifest = tmp_path / "expected count"
    manifest.write_text("1")
    validator = tmp_path / "validate.py"
    validator.write_text(VALIDATOR)

    def start(mode, change=None, seconds=120):
        validation = (sys.executable, str(validator), mode, str(manifest))
        job = supervisor.Attempt(
            run="counter",
            attempt=mode,
            worker="writer",
            command=(sys.executable, "-c", WORKER, mode, "worker argument with spaces"),
            deadline=time.time() + seconds,
            inputs=(manifest, validator),
            outputs=(output(path="count.txt", validator=validation),),
        )
        return supervisor.supervise(project, job, records, change=change)

    return start


@pytest.mark.parametrize("change", [None, "rename"])
def test_real_check_binds_both_measured_nodes_to_the_selected_scope(project, run, change):
    expected = cli.plan_check(project, change)
    done = run("ready", change)
    assert done.status == "Complete", done.reasons
    path = done.receipt
    assert path == project.parent / "records/counter/ready/result.json"
    plan = json.loads(path.with_name("plan.json").read_bytes())
    result = json.loads(path.read_bytes())
    check = result["check"]
    assert result["worker_exit"] == check["exit"] == 0
    assert check["correlation"] == result["correlation"] == plan["correlation"]
    assert check["plan"] == plan["plan"] == expected
    assert expected["scope"] == ("main" if change is None else "change:rename")
    assert expected["requirements"] == ["shop-req-1"]
    assert {row["node"] for row in check["outcomes"]} == {
        "tests/test_1.py::test_count_1",
        "tests/test_shop_scn_1.py::test_shop_scn_1",
    }
    assert all(row["status"] == "passed" and row["hits"] > 0 for row in check["outcomes"])
    assert result["outputs"]["count.txt"]["status"] == "accepted"
    assert result["outputs"]["count.txt"]["version"]
    assessment = record(project)
    history = assessment if change is None else assessment["changeScopes"]["change:rename"]
    assert history["evidence"]["shop-req-1"]["result"] == "passed"
    assert plan["correlation"] not in json.dumps(assessment)
    for raw in ("worker argument with spaces", "worker stdout"):
        assert raw not in json.dumps([plan, result])


def test_a_validator_cannot_change_its_own_reference_input_and_certify_the_file(run, tmp_path):
    done = run("change")
    assert (tmp_path / "validated").read_text() == "change"
    assert (tmp_path / "expected count").read_text() == "2"
    assert done.status == "Incomplete"
    assert "input" in " ".join(done.reasons).lower()


def test_worker_interruption_with_both_file_and_claim_of_completion_is_incomplete(run, tmp_path):
    done = run("interrupt")
    assert done.status == "Incomplete"
    assert (done.receipt.parent / "out/count.txt").read_text() == "1"
    assert json.loads((done.receipt.parent / "out/result.json").read_bytes()) == {"status": "Complete"}
    assert json.loads(done.receipt.read_bytes())["check"] is None
    assert not (tmp_path / "validated").exists()


def test_validator_must_exit_before_the_same_deadline_even_after_printing_acceptance(run, tmp_path):
    started = time.monotonic()
    done = run("stall", change="rename", seconds=2)
    assert time.monotonic() - started < 8
    assert (tmp_path / "validated").read_text() == "stall"
    assert done.status == "Incomplete"
    assert json.loads(done.receipt.read_bytes())["check"] is None
