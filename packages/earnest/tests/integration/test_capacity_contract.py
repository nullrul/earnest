"""Check the capacity example's command, review and file boundaries in disposable projects."""

import json
import re
import runpy
import shutil
import subprocess
import sys
from contextlib import chdir
from pathlib import Path

import pytest

import earnest


EXAMPLE = Path("examples/capacity-counter")
SPEC = "openspec/specs/remaining-capacity/spec.md"
CASES = "IndependentCases.json"


@pytest.fixture
def counter(tmp_path):
    # mutmut runs a copy of the tests one folder deeper, so the depth of this file is not fixed.
    source = next(top / EXAMPLE for top in Path(__file__).resolve().parents if (top / EXAMPLE).is_dir())
    copy = tmp_path / EXAMPLE
    for name in ("validate.py", SPEC, CASES):
        (copy / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / name, copy / name)
    return copy


def _snapshot(root):
    return {path: (path.read_bytes(), path.stat().st_mtime_ns) if path.is_file() else None for path in root.rglob("*")}


def _refusal(run):
    assert run.returncode > 0
    assert not run.stdout
    assert run.stderr.strip()
    assert "Traceback" not in run.stderr
    return run.stderr.lower()


def _without_lean(root):
    empty = root / "empty-bin"
    empty.mkdir()
    before = _snapshot(root)
    run = subprocess.run(
        [sys.executable, "-B", EXAMPLE / "validate.py", "prepare"],
        cwd=root,
        env={"PATH": str(empty), "PYTHONPATH": str(Path(earnest.__file__).parents[1])},
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    assert _snapshot(root) == before
    return _refusal(run)


def test_missing_lean_reports_the_tool_and_leaves_no_evidence(counter, tmp_path):
    reason = _without_lean(tmp_path)
    assert "lean" in reason
    assert any(word in reason for word in ("install", "path", "missing", "unavailable", "find", "found", "no such"))


def test_unresolved_equality_precedes_tool_selection(counter, tmp_path):
    spec = counter / SPEC
    text = spec.read_text().replace("at or above capacity", "above capacity")
    spec.write_text(
        text[: text.index("#### Scenario: Exactly full")] + text[text.index("#### Scenario: Over capacity") :]
    )
    reason = _without_lean(tmp_path)
    assert "maintainer" in reason
    assert "full" in reason or "equal" in reason


def test_an_independent_ambiguity_goes_to_the_maintainer_before_lean(counter, tmp_path):
    path = counter / CASES
    data = json.loads(path.read_text())
    data["ambiguities"] = ["What result is allowed for five occupied slots out of five?"]
    path.write_text(json.dumps(data))
    reason = _without_lean(tmp_path)
    assert "maintainer" in reason
    assert "ambig" in reason or "unresolved" in reason


@pytest.mark.parametrize("removed", [("C08",), ("C09",), ("C08", "C09")], ids=["permitted", "forbidden", "both"])
def test_missing_scenario_witness_is_reported_before_lean(counter, tmp_path, removed):
    path = counter / CASES
    data = json.loads(path.read_text())
    witnesses = {c["id"]: c for c in data["cases"] if c["scenario"] == "capacity-scn-4"}
    assert {key: c["permitted"] for key, c in witnesses.items()} == {"C08": True, "C09": False}
    # Keep every case ID and expectation. Unrelated examples cannot cover zero capacity.
    for key in removed:
        case = witnesses[key]
        case.update(
            scenario=None, capacity=7, occupied=2, result=5 if case["permitted"] else 4, why="Five slots remain."
        )
    path.write_text(json.dumps(data))
    assert "capacity-scn-4" in _without_lean(tmp_path)


@pytest.fixture
def programs():
    return []


@pytest.fixture
def invoke(counter, tmp_path, monkeypatch, capsys, programs):
    """Replace only Lean discovery and its responses. Decisions never use the independent permit flags."""
    cases = json.loads((counter / CASES).read_text())["cases"]
    triples = [(case["capacity"], case["occupied"], case["result"]) for case in cases]
    matrix = [
        [r <= c for c, _, r in triples],
        [r > 0 if c == n else r == max(c - n, 0) for c, n, r in triples],
        [r == max(c - n, 0) for c, n, r in triples],
    ]

    def command(*args, edit_during_run=None):
        def lean(argv, **kwargs):
            assert Path(argv[0]).name == "lean"
            if list(argv[1:]) == ["--version"]:
                out = "Lean (version 4.19.0, x86_64-unknown-linux-gnu, commit 6caaee842e94, Release)"
            else:
                assert "--stdin" in argv
                assert kwargs["input"]
                programs.append(kwargs["input"])
                if edit_during_run:
                    edit_during_run.write_bytes(edit_during_run.read_bytes() + b"\n")
                out = json.dumps(matrix)
            text = kwargs.get("text") or kwargs.get("encoding")
            return subprocess.CompletedProcess(argv, 0, out if text else out.encode(), "" if text else b"")

        monkeypatch.setattr(shutil, "which", lambda name: "/offline/lean" if name == "lean" else None)
        monkeypatch.setattr(subprocess, "run", lean)
        with chdir(tmp_path):
            main = runpy.run_path(str(counter / "validate.py"))["main"]
            status = main(list(args))
        out, err = capsys.readouterr()
        return subprocess.CompletedProcess(args, status, out, err)

    return command


def _prepare(invoke):
    run = invoke("prepare")
    assert run.returncode == 0, run.stderr
    return json.loads(run.stdout)["fingerprint"]


def test_a_changed_expectation_reports_the_disagreement_and_blocks_freezing(counter, invoke, tmp_path, programs):
    pin = _prepare(invoke)
    path = counter / CASES
    data = json.loads(path.read_text())
    last = data["cases"][-1]
    assert (last["id"], last["permitted"]) == ("C26", False)
    last["permitted"] = True
    path.write_text(json.dumps(data))
    before = _snapshot(tmp_path)
    assert "c26" in _refusal(invoke("prepare"))
    assert "c26" in _refusal(invoke("freeze", "--reviewed", pin))
    # Changing the answer key must leave Lean's question alone.
    assert len(programs) == 3
    assert programs[0] == programs[1] == programs[2]
    questions = re.findall(r"\bdecide\s*\(\s*(\w+)\s+(\d+)\s+(\d+)\s+(\d+)\s*\)", programs[0])
    assert len(data["cases"]) == 26
    assert questions == [
        (relation, str(case["capacity"]), str(case["occupied"]), str(case["result"]))
        for relation in ("weak", "overstrict", "accepts")
        for case in data["cases"]
    ]
    assert _snapshot(tmp_path) == before


@pytest.mark.parametrize("name", [SPEC, CASES])
def test_a_byte_change_during_lean_invalidates_the_result(counter, invoke, name):
    pin = _prepare(invoke)
    path = counter / name
    original = path.read_bytes()
    reason = _refusal(invoke("freeze", "--reviewed", pin, edit_during_run=path))
    assert "change" in reason or "stale" in reason
    assert path.read_bytes() == original + b"\n"
    assert not (counter / "frozen-v1").exists()


def test_a_new_fingerprint_cannot_review_itself(counter, invoke, tmp_path):
    pin = _prepare(invoke)
    path = counter / CASES
    path.write_text(path.read_text().replace("Three slots", "3 slots"))
    fresh = _prepare(invoke)
    assert fresh != pin
    before = _snapshot(tmp_path)
    assert "review" in _refusal(invoke("freeze", "--reviewed", fresh))
    assert _snapshot(tmp_path) == before


def test_an_incomplete_version_cannot_be_verified_or_overwritten(counter, invoke, tmp_path):
    pin = _prepare(invoke)
    frozen = counter / "frozen-v1"
    frozen.mkdir()
    (frozen / "Contract.lean").write_text("-- interrupted freeze\n")
    before = _snapshot(tmp_path)
    _refusal(invoke("verify"))
    assert _snapshot(tmp_path) == before
    _refusal(invoke("freeze", "--reviewed", pin))
    assert _snapshot(tmp_path) == before


def test_verifying_a_matching_review_is_read_only(counter, invoke, tmp_path):
    pin = _prepare(invoke)
    freeze = invoke("freeze", "--reviewed", pin)
    assert freeze.returncode == 0, freeze.stderr
    assert (counter / "frozen-v1/validation.json").is_file()
    before = _snapshot(tmp_path)
    verified = invoke("verify")
    assert verified.returncode == 0, verified.stderr
    assert json.loads(verified.stdout)["fingerprint"] == pin
    assert _snapshot(tmp_path) == before
