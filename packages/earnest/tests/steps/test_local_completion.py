"""Supervise real local workers, a separate atlas validator and the current check with an offline recording judge."""

import json
import re
import sys
import time
from importlib import import_module
from textwrap import indent
from types import SimpleNamespace

import pytest
from pytest_bdd import given, scenarios, then, when

from earnest import judge
from earnest.index import Id, Region
from tests.bdd_support import pair
from tests.judge_support import answer, cli_result, fake_claude
from tests.open_changes_support import delta, section, tasks
from tests.sarif import read, record, write


scenarios("local_completion.feature")

CHANGE = "add-atlas"
SPEC = delta(CHANGE, "atlas")
REQ, SCN = "atlas-req-1", "atlas-scn-1"
CODE, UNIT = "src/pkg/atlas.py", "tests/test_pivot.py"
ATLAS, EXTRA = "atlas.json", "second.json"
MANIFEST = '{"frames": {"tile": {"pivot": 1}}}'
STATEMENT = "The atlas SHALL place the tile pivot at 1."
BLOCK = f"""### Requirement: Place the tile

`{REQ}`

{STATEMENT}

#### Scenario: Tile pivot

`{SCN}`

- **GIVEN** the coding agent needs a tile
- **WHEN** the atlas places the tile
- **THEN** the pivot is 1
"""
PAIR = {
    "implemented": answer(file=CODE, line=2, reasoning="The pivot is one."),
    "tested": answer(file=UNIT, line=5, reasoning="The test checks the pivot."),
}
NODES = {"tests/test_pivot.py::test_pivot", "tests/test_atlas_scn_1.py::test_atlas_scn_1"}
WORKER = """
import json, signal, sys, time
from pathlib import Path

mode, project = sys.argv[1:]
run = Path.cwd().parent
with Path(__file__).with_name("launches").open("a") as log:
    print(json.dumps({"plan": json.loads((run / "plan.json").read_text()), "empty": not any(Path.cwd().iterdir())}), file=log)
if mode == "old":
    Path("result.json").write_bytes((run.parent / "first/result.json").read_bytes())
elif mode != "absent":
    frames = {} if mode == "no-frame" else {"tile": {"pivot": 2 if mode == "wrong" else 1}}
    Path("atlas.json").write_text(json.dumps({"frames": frames}))
if mode == "input":
    with (Path(project) / "src/pkg/atlas.py").open("a") as source:
        source.write("# edited after launch")
if mode.startswith("forge"):
    saved = Path(project) / ".earnest/assessment.json"
    saved.write_text(saved.read_text().replace('"not-satisfied"', '"satisfied"'))
if mode == "replace":
    Path("second.json").write_bytes(Path("atlas.json").read_bytes())
if mode == "stall":
    time.sleep(60)
if mode == "interrupt":
    signal.raise_signal(signal.SIGTERM)
if mode in ("fail", "forge-fail"):
    sys.exit(7)
"""
VALIDATOR = """
import json, sys
from pathlib import Path

manifest, mode, path = sys.argv[1:]
expected = json.loads(Path(manifest).read_text())["frames"]["tile"]
frames = json.loads(Path(path).read_text())["frames"]
diagnosis = "match"
if "tile" not in frames:
    diagnosis = "missing frame"
elif frames["tile"]["pivot"] != expected["pivot"]:
    diagnosis = "wrong pivot"
with Path(__file__).with_name("validations").open("a") as log:
    print(diagnosis, file=log)
if mode == "unavailable":
    sys.exit(1)
if mode == "replace":
    Path("atlas.json").write_text("{}")
print("accepted" if diagnosis == "match" else "rejected")
"""


def _tests(root, assertion="assert pivot() == 1"):
    imports = "from pkg.atlas import pivot\nfrom pathlib import Path"
    log = str(root.parent / "executions")

    def measured(kind):
        return (
            f"{assertion}\nimport os\nfrom coverage import Coverage\n"
            "if os.environ.get('COVERAGE_FILE') and Coverage.current() is not None:\n"
            f"    with Path({log!r}).open('a') as log:\n        print({kind!r}, file=log)"
        )

    body = indent(measured("unit"), "    ")
    write(root, UNIT, f"{imports}\n# [utest->{REQ}]\ndef test_pivot():\n{body}\n")
    step = measured("bdd")
    pair(root, SCN, "Tile pivot", imports=imports, assertion=step)


@pytest.fixture
def project(files_repo, tmp_path):
    root = files_repo(
        {
            SPEC: section("ADDED", BLOCK),
            CODE: "def pivot():\n    return 1\n",
            "src/pkg/__init__.py": "",
            "manifest.json": MANIFEST,
            "pytest.ini": "[pytest]\npythonpath = src\nmarkers =\n    atlas-scn-1: tile pivot\n",
        }
    )
    _tests(root)
    write(tmp_path, "worker.py", WORKER)
    write(tmp_path, "validator.py", VALIDATOR)
    (tmp_path / "records").mkdir()
    return root


@pytest.fixture
def offline(tmp_path, monkeypatch):
    fake = fake_claude(tmp_path, monkeypatch)
    fake.configure(cli_result(PAIR))
    monkeypatch.setenv("EARNEST_JUDGE", "claude-code:claude-sonnet-4-5-20250929")
    return fake


def _lines(path):
    return path.read_text().splitlines() if path.exists() else []


@pytest.fixture
def attempt(project, tmp_path, offline):
    """Compare private worker, validator, execution and transport logs across real attempts."""
    manifest, validator = project / "manifest.json", tmp_path / "validator.py"
    records = tmp_path / "records"
    checks, tests = tmp_path / "validations", tmp_path / "executions"

    def run(name, mode="correct", *, seconds=120, second=False, validation="check"):
        supervisor = import_module("earnest.supervisor")
        output = import_module("earnest.outputs").Output
        command = (sys.executable, str(validator), str(manifest))
        outputs = (output(path=ATLAS, validator=(*command, validation)),)
        if second:
            outputs += (output(path=EXTRA, validator=(*command, mode)),)
        job = supervisor.Attempt(
            run="review",
            attempt=name,
            worker=f"worker-{name}",
            deadline=time.time() + seconds,
            command=(sys.executable, str(tmp_path / "worker.py"), mode, str(project)),
            inputs=(manifest, validator),
            outputs=outputs,
        )
        calls, validations, executions = len(offline.calls), len(_lines(checks)), len(_lines(tests))
        done = supervisor.supervise(project, job, records, change=CHANGE)
        assert done.receipt == records / "review" / name / "result.json"
        result = json.loads(done.receipt.read_text())
        plan = json.loads(done.receipt.with_name("plan.json").read_text())
        assert done.status == result["status"]
        assert list(done.reasons) == result["reasons"]
        assert plan["correlation"]
        assert result["correlation"] == plan["correlation"]
        assert (result["run"], result["attempt"], result["worker"]) == (job.run, name, job.worker)
        return SimpleNamespace(
            job=job,
            done=done,
            plan=plan,
            result=result,
            check=result["check"],
            files=result["outputs"],
            calls=offline.calls[calls:],
            diagnostics=_lines(checks)[validations:],
            executions=_lines(tests)[executions:],
        )

    return run


def _status(run, status, reason=None):
    assert run.done.status == status, run.result
    if reason:
        assert re.search(reason, " ".join(run.done.reasons), re.I), run.done.reasons


def _passing_check(run, *, implementation="judge"):
    check = run.check
    assert check["exit"] == 0
    assert not check["pending"]
    assert check["correlation"] == run.plan["correlation"]
    assert check["plan"] == run.plan["plan"]
    assert check["plan"]["scope"] == f"change:{CHANGE}"
    assert check["binding"]
    assert {row["node"] for row in check["outcomes"]} == NODES
    assert sorted(row["case"] for row in check["outcomes"]) == [0, 1]
    assert all(row["status"] == "passed" and row["hits"] > 0 for row in check["outcomes"])
    assert run.executions.count("unit") == run.executions.count("bdd") == 1
    assert sorted((row["subject"], row["question"], row["author"], row["result"]) for row in check["verdicts"]) == [
        (REQ, "implemented", implementation, "satisfied"),
        (REQ, "tested", "judge", "satisfied"),
    ]
    assert check["mutations"] == {REQ: "passed"}


@given("the coding agent selects a first atlas addition with a unit test and a BDD case")
@given("the coding agent requires an atlas by a deadline")
@given("the repo maintainer has a working atlas project")
@given("the repo maintainer requires both implementation and test verdicts")
def selected(project):
    assert not (project / "openspec/specs").exists()
    assert REQ in read(project, SPEC)
    assert json.loads(read(project, "manifest.json"))["frames"]["tile"]["pivot"] == 1


@when("the supervisor launches the atlas worker", target_fixture="observed")
def launch(attempt):
    return attempt("first")


@then("the worker sees the full plan and an empty output directory before writing")
def before_launch(observed, tmp_path, project):
    (launch,) = _lines(tmp_path / "launches")
    assert json.loads(launch) == {"empty": True, "plan": observed.plan}
    plan, job = observed.plan, observed.job
    assert (plan["run"], plan["attempt"], plan["worker"], plan["deadline"]) == (
        job.run,
        job.attempt,
        job.worker,
        job.deadline,
    )
    assert plan["command"]
    assert plan["outputs"].keys() == {ATLAS}
    assert plan["outputs"][ATLAS]
    assert set(plan["inputs"]) == {str(path) for path in job.inputs}
    assert all(plan["inputs"].values())
    current = plan["plan"]
    assert current["project"] == str(project.resolve())
    assert current["version"]
    assert current["requirements"] == [REQ]
    assert {(c["owner"], c["kind"], c["scenario"]) for c in current["cases"]} == {(REQ, "utest", ""), (REQ, "bdd", SCN)}
    _passing_check(observed)


@then("the attempt record stays separate from the assessment")
def distinct_records(observed, project):
    _status(observed, "Complete")
    assert not observed.done.receipt.is_relative_to(project)
    history = record(project)
    assert history["changeScopes"][f"change:{CHANGE}"]["evidence"][REQ]["result"] == "passed"
    assert observed.plan["correlation"] not in json.dumps(history)


@when("the worker writes the atlas but stalls until the deadline", target_fixture="stalled")
def stall(attempt):
    return attempt("stalled", "stall", seconds=2)


@then("the attempt stays Incomplete even if a late result arrives")
def timeout(stalled):
    _status(stalled, "Incomplete", "deadline|timeout")
    receipt = stalled.done.receipt
    assert (receipt.parent / "out" / ATLAS).is_file()
    write(receipt.parent, "out/result.json", '{"status":"Complete"}')
    assert json.loads(receipt.read_text()) == stalled.result


@then("an interrupted worker and an expired attempt without a terminal result remain Incomplete")
def no_terminal(attempt, tmp_path):
    interrupted = attempt("interrupted", "interrupt")
    _status(interrupted, "Incomplete", "interrupt|signal")
    launches = _lines(tmp_path / "launches")
    expired = attempt("expired", seconds=-1)
    _status(expired, "Incomplete", "deadline|expired")
    assert expired.result["worker_exit"] is None
    assert _lines(tmp_path / "launches") == launches


@given("the coding agent has a successful atlas receipt and validated outputs", target_fixture="first")
def successful(attempt):
    run = attempt("first")
    _status(run, "Complete")
    _passing_check(run)
    assert run.files[ATLAS]["status"] == "accepted"
    return run


@when("a new worker supplies the old receipt instead of the atlas", target_fixture="borrowed")
def old_receipt(attempt):
    return attempt("borrowed", "old")


@then("the new attempt is Incomplete and preserves the earlier receipt")
def distinct_attempts(first, borrowed):
    _status(borrowed, "Incomplete")
    assert borrowed.files[ATLAS]["status"] == "missing"
    assert borrowed.plan["correlation"] != first.plan["correlation"]
    assert json.loads((borrowed.done.receipt.parent / "out/result.json").read_text()) == first.result
    assert json.loads(first.done.receipt.read_text()) == first.result


@then("reusing the earlier identity cannot replace the receipt or launch a worker")
def duplicate(attempt, tmp_path, first):
    launches = _lines(tmp_path / "launches")
    before = first.done.receipt.read_bytes()
    with pytest.raises(FileExistsError):
        attempt("first", "wrong")
    assert _lines(tmp_path / "launches") == launches
    assert first.done.receipt.read_bytes() == before


@given("the repo maintainer has an assessment that saves a rejected implementation")
def rejected_history(attempt, offline, project):
    offline.configure(cli_result({**PAIR, "implemented": {**PAIR["implemented"], "result": "not-satisfied"}}))
    _status(attempt("honest"), "Failed", "implemented not satisfied")
    assert '"not-satisfied"' in read(project, ".earnest/assessment.json")


@when(
    "a worker turns the saved verdict into a satisfied one and exits zero or with an error", target_fixture="forgeries"
)
def forge(attempt, project):
    saved = read(project, ".earnest/assessment.json")
    runs = []
    for mode in ("forge", "forge-fail"):
        runs.append(attempt(mode, mode))
        assert read(project, ".earnest/assessment.json") == saved
    return runs


@then("each attempt is Incomplete because the saved assessment changed and no check runs")
def forgery_refused(forgeries):
    for forged in forgeries:
        _status(forged, "Incomplete", "saved assessment changed")
        assert forged.check is None
        assert forged.executions == []
        assert forged.calls == []
    finished, failed = forgeries
    assert finished.files[ATLAS]["status"] == "accepted"
    assert failed.result["worker_exit"] == 7


@then("the old assessment is back, so a following honest attempt still fails for the rejected implementation")
def honest_after_forgery(attempt):
    following = attempt("following")
    _status(following, "Failed", "implemented not satisfied")
    assert following.files[ATLAS]["status"] == "accepted"
    assert following.calls == []


@when("a project input changes after launch or the atlas changes after validation", target_fixture="changes")
def changed(attempt, project):
    original = read(project, CODE)
    edited = attempt("edit", "input")
    assert read(project, CODE) != original
    write(project, CODE, original)
    return edited, attempt("overwrite", "replace", second=True)


@then("both attempts are Incomplete and identify the changed version")
def invalid_versions(changes):
    edited, replaced = changes
    _status(edited, "Incomplete", "input|project")
    assert replaced.diagnostics == ["match", "match"]
    assert read(replaced.done.receipt.parent / "out", ATLAS) == "{}"
    _status(replaced, "Incomplete", "output|atlas|artifact")


@given("a recording offline judge satisfies both obligations")
def configured(offline):
    assert not offline.calls
    assert all(v["result"] == "satisfied" for v in PAIR.values())


@when(
    "successive workers report success with an absent atlas, a wrong pivot and a correct atlas", target_fixture="series"
)
def workers(attempt):
    return [attempt(mode, mode) for mode in ("absent", "wrong", "correct")]


@then("the supervisor reports Incomplete, Failed and Complete respectively")
def ordered(series):
    for run, status in zip(series, ("Incomplete", "Failed", "Complete"), strict=True):
        assert run.result["worker_exit"] == 0
        _status(run, status)
        _passing_check(run)
    assert [r.files[ATLAS]["status"] for r in series] == ["missing", "rejected", "accepted"]
    assert series[2].files[ATLAS]["version"]
    assert series[2].diagnostics == ["match"]


@then("the independent validator rejects the wrong pivot while the Earnest check passes")
def wrong_pivot(series):
    wrong = series[1]
    assert wrong.check["exit"] == 0
    assert wrong.files[ATLAS]["version"]
    assert wrong.diagnostics == ["wrong pivot"]
    assert wrong.files[ATLAS]["version"] != series[2].files[ATLAS]["version"]


@then("the first check requests one verdict pair and a fourth correct attempt earns a new Complete receipt")
def fourth(series, attempt):
    assert [entry["kind"] for entry in series[0].calls] == ["status", "print"]
    args = series[0].calls[1]["argv"]
    assert set(json.loads(args[args.index("--json-schema") + 1])["required"]) == {"implemented", "tested"}
    series.append(attempt("repeat"))
    _status(series[-1], "Complete")
    assert len({r.done.receipt for r in series}) == len({r.plan["correlation"] for r in series}) == 4


@then("the repeat measures both cases again and reuses both verdicts with zero new calls")
def warm(series):
    repeat = series[-1]
    _passing_check(repeat)
    assert repeat.files[ATLAS]["status"] == "accepted"
    assert repeat.diagnostics == ["match"]
    assert repeat.check["verdicts"] == series[0].check["verdicts"]
    assert len({r.check["binding"] for r in series}) == 4
    assert all(r.calls == [] for r in series[1:])


@given("the coding agent requires two atlas files", target_fixture="two_files")
def two(attempt):
    return lambda mode: attempt(mode, mode, second=True)


@when("one file is missing and the worker fails or the other file is rejected", target_fixture="mixed")
def missing_and_failed(two_files):
    return two_files("fail"), two_files("wrong")


@then("both attempts are Failed with the observed reason")
def failures(mixed):
    worker, artifact = mixed
    _status(worker, "Failed", "worker|exit")
    assert worker.result["worker_exit"] == 7
    _status(artifact, "Failed", "atlas|reject|invalid")
    assert artifact.files[EXTRA]["status"] == "missing"
    assert artifact.files[ATLAS]["status"] == "rejected"


@when("the worker omits the atlas and a required assertion fails", target_fixture="observed")
def failed_test(project, attempt):
    write(project, UNIT, read(project, UNIT).replace("pivot() == 1", "pivot() == 2"))
    return attempt("failure", "absent")


@then("the attempt is Failed and the judge receives no question")
def assertion_failed(observed):
    _status(observed, "Failed")
    assert observed.result["worker_exit"] == 0
    assert observed.files[ATLAS]["status"] == "missing"
    assert [(row["node"], row["status"]) for row in observed.check["outcomes"] if row["status"] == "failed"] == [
        (f"{UNIT}::test_pivot", "failed")
    ]
    assert observed.calls == []
    assert not observed.check["verdicts"]


@when("the judge rejects the implementation with a warning", target_fixture="observed")
def unsatisfied(offline, attempt):
    negative = answer("not-satisfied", CODE, 2, "The implementation does not read the pivot from the manifest.")
    offline.configure(cli_result({**PAIR, "implemented": negative}))
    return attempt("rejected")


@then("the check exits zero but the supervisor reports Failed and names the obligation")
def warning(observed):
    assert observed.check["exit"] == 0
    assert [(v["question"], v["result"]) for v in observed.check["verdicts"]] == [
        ("implemented", "not-satisfied"),
        ("tested", "satisfied"),
    ]
    _status(observed, "Failed", "implement")
    assert observed.files[ATLAS]["status"] == "accepted"


@when("both linked tests miss an executed mutation", target_fixture="observed")
def weak(project, attempt):
    _tests(project, "assert pivot() > 0")
    return attempt("survivor")


@then("the supervisor reports Failed and retains the mutation failure despite both satisfied verdicts")
def surviving(observed):
    _status(observed, "Failed", "mutat")
    assert observed.files[ATLAS]["status"] == "accepted"
    assert [v["result"] for v in observed.check["verdicts"]] == ["satisfied", "satisfied"]
    assert observed.check["mutations"] == {REQ: "failed"}


@when(
    "separate attempts lack a required pass, a validator decision or conclusive mutation results", target_fixture="gaps"
)
def unavailable(attempt, project, first):
    original = read(project, UNIT)
    write(project, UNIT, original.replace("assert pivot() == 1", "import pytest\n    pytest.skip('offline')"))
    skipped = attempt("skipped")
    write(project, UNIT, original)
    validator = attempt("validator", validation="unavailable")
    write(project, "setup.cfg", "[mutmut]\nsource_paths = src\n")
    return skipped, validator, attempt("inconclusive")


@then("all three are Incomplete for distinct reasons despite the saved pass")
def inconclusive(gaps, first):
    skipped, validator, mutation = gaps
    for run in gaps:
        _status(run, "Incomplete")
        assert run.done.reasons
        assert run.result["worker_exit"] == 0
    assert len({run.done.reasons for run in gaps}) == 3
    assert any(o["status"] == "incomplete" for o in skipped.check["outcomes"])
    assert not skipped.check["verdicts"]
    assert not skipped.calls
    assert validator.files[ATLAS]["status"] == "unavailable"
    _passing_check(validator)
    assert mutation.check["exit"] == 2
    assert not mutation.check["mutations"]
    assert mutation.check["verdicts"] == first.check["verdicts"]


@given("the coding agent has an atlas change still being written")
def authoring(project):
    write(project, tasks(CHANGE), "- [ ] Link the required unit test\n")
    write(project, UNIT, "")


@when("the selected change lacks a required link or removes the last requirement", target_fixture="unfinished")
def pending_and_empty(project, attempt):
    pending = attempt("pending")
    write(
        project,
        "openspec/specs/atlas/spec.md",
        "# Atlas Specification\n\n## Purpose\n\nPlace tiles.\n\n## Requirements\n\n" + BLOCK,
    )
    write(project, SPEC, section("REMOVED", "### Requirement: Place the tile"))
    write(project, "tests/atlas_scn_1.feature", "")
    write(project, "tests/test_atlas_scn_1.py", "")
    return pending, attempt("empty")


@then("both attempts are Incomplete despite fresh accepted files")
def no_obligations(unfinished):
    pending, empty = unfinished
    for run in unfinished:
        _status(run, "Incomplete")
        assert run.files[ATLAS]["status"] == "accepted"
        assert not run.calls
    assert pending.check["pending"]
    assert empty.plan["plan"]["requirements"] == []


@given("the repo maintainer supplies a matching implementation override and a satisfied test verdict")
def approved(project, offline):
    version = judge.fingerprint(project, [Region(Id("atlas", "req", 1), CODE, 1, 2)])
    override = f"Override: {REQ} implemented at {version}, reviewed the pivot."
    write(project, SPEC, read(project, SPEC).replace(STATEMENT, f"{STATEMENT}\n\n{override}"))
    offline.configure(cli_result({"tested": PAIR["tested"]}))


@when("the worker produces a fresh atlas and only an optional case skips", target_fixture="observed")
def optional(project, attempt):
    log = str(project.parent / "executions")
    write(
        project,
        "tests/test_optional.py",
        "import pytest\nfrom pathlib import Path\n\ndef test_optional():\n"
        f"    with Path({log!r}).open('a') as log:\n        print('optional',file=log)\n    pytest.skip('optional')\n",
    )
    return attempt("override")


@then("the attempt completes with both effective obligations satisfied")
def with_override(observed):
    _status(observed, "Complete")
    assert "optional" in observed.executions
    _passing_check(observed, implementation="maintainer")
    assert [call["kind"] for call in observed.calls] == ["status", "print"]
    args = observed.calls[1]["argv"]
    assert json.loads(args[args.index("--json-schema") + 1])["required"] == ["tested"]


@when("a worker delivers an atlas missing the required frame", target_fixture="observed")
def frame_absent(attempt):
    return attempt("frame", "no-frame")


@then("the supervisor reports Failed with a rejected artifact despite a passing check")
def missing_frame(observed):
    _status(observed, "Failed")
    assert observed.result["worker_exit"] == 0
    assert observed.files[ATLAS]["status"] == "rejected"
    assert observed.diagnostics == ["missing frame"]
    _passing_check(observed)
