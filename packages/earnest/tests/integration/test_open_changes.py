"""Exercise one selected OpenSpec change from a project without Git, using only offline judges."""

import json
import re
from shutil import copytree
from unittest.mock import patch

import pytest

from earnest import cli, evidence, reporter
from tests.judge_support import cli_result, fake_claude
from tests.open_changes_support import MAIN, delta, invoke, item, main, offline, section, tasks
from tests.sarif import located, read, record, run_earnest, sarif_run, write


SELECT = ("--change", "build")
ADDITION = delta("build", "reports")
TASKS = tasks("build")
OPEN = "- [ ] Verify orders\n"
SECOND = "tests/test_2.py"
REVISED = "The counter SHALL return 1 for a single order."


def _stopped(run, code, *, measurements=0):
    assert run.code == code, run.err
    assert run.measurements == measurements
    assert run.judgements == run.mutations == 0
    assert not run.questions
    assert not run.observations
    assert set(run.levels.values()) <= {"traced", "untraced"}
    assert run.before == run.after


def _snapshot(root):
    return {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def _unit(n):
    return {"kind": "utest", "path": f"tests/test_{n}.py", "line": 3}


def _bdd(n, *, line=3):
    return {"kind": "bdd", "scenarioId": f"shop-scn-{n}", "path": f"tests/shop_scn_{n}.feature", "line": line}


@pytest.fixture(scope="module")
def saved(tmp_path_factory):
    """Seed genuine scoped history once through the installed console script. Each edit uses a new copy."""
    root = tmp_path_factory.mktemp("preview")
    offline(root, 1, 2)
    write(root, MAIN, main(item(1)))
    write(root, delta("build"), section("MODIFIED", item(1, statement=REVISED)))
    write(root, ADDITION, section("ADDED", item(2)))
    write(root, TASKS, OPEN)
    # Change only a sample input to exercise failed and passing-but-empty runs with unchanged test text.
    test = read(root, SECOND).replace("\n\n", "\nfrom pathlib import Path\n")
    check = """if Path("receipt.txt").exists():
        assert Path("receipt.txt").read_text() == "1"
    else:
        assert value() == (0 if Path("empty.txt").exists() else 1)"""
    write(root, SECOND, test.replace("assert value() == 1", check))
    with pytest.MonkeyPatch.context() as env:
        env.setenv("EARNEST_JUDGE", "stub:stub.json")
        checked = run_earnest(root, "check", *SELECT)
    assert checked.returncode == 0, checked.stderr
    props = sarif_run(checked.stdout)["properties"]
    assert props["traceLevels"] == dict.fromkeys(("shop-req-1", "shop-req-2"), "evidenced")
    assert props["requirements"] == [
        {"id": f"shop-req-{n}", "heading": f"Count {n}", "scenarioIds": [f"shop-scn-{n}"], "tests": [_unit(n), _bdd(n)]}
        for n in (1, 2)
    ]
    assert set(record(root)["changeScopes"]["change:build"]["judge"]["requirements"]) == {"shop-req-1", "shop-req-2"}
    assert not (root / ".git").exists()
    return root


def test_unavailable_inputs_and_a_valid_empty_scope_have_different_exits(tmp_path, capsys):
    offline(tmp_path)
    for command in ("lint", "check"):
        missing = invoke(tmp_path, capsys, command)
        _stopped(missing, 2)
        assert not missing.out
        assert "no OpenSpec specs or changes" in missing.err
    write(tmp_path, MAIN, main(item(1)))
    write(tmp_path, ADDITION, section("ADDED", item(2)))
    write(tmp_path, delta("last"), section("REMOVED", "### Requirement: Count 1"))
    for command in ("lint", "check"):
        unknown = invoke(tmp_path, capsys, command, "--change", "unavailable")
        _stopped(unknown, 2)
        assert not unknown.out
        assert "unavailable" in unknown.err
        assert "unrecognized arguments" not in unknown.err
        empty = invoke(tmp_path, capsys, command, "--change", "last")
        _stopped(empty, 0 if command == "lint" else 2)
        assert empty.props["scope"] == "change:last"
        assert empty.props["requirements"] == []
        assert empty.levels == {}
        assert not empty.results
        assert "requirements: 0" in empty.err


def test_an_invalid_edit_cannot_reuse_prior_evidence(tmp_path, capsys, saved):
    root = copytree(saved, tmp_path / "project")
    before = _snapshot(root)
    lint = invoke(root, capsys, "lint", *SELECT)
    assert lint.code == lint.measurements == lint.judgements == lint.mutations == 0, lint.err
    assert lint.levels == {"shop-req-1": "evidenced", "shop-req-2": "evidenced"}
    assert _snapshot(root) == before
    path = delta("build", "extra")
    write(root, path, section("REMOVED", "### Requirement: Missing"))
    for command in ("lint", "check"):
        run = invoke(root, capsys, command, *SELECT)
        _stopped(run, 1)
        assert run.before == (saved / reporter.RECORD).read_bytes()
        (problem,) = run.results
        assert (problem["ruleId"], problem["level"], located(problem)) == ("earnest/delta", "error", (path, 3))
        assert "Missing" in problem["message"]["text"]


def test_unfinished_addition_reports_both_id_errors_and_the_next_free_number(tmp_path, capsys):
    offline(tmp_path, 1)
    write(tmp_path, MAIN, main(item(1)))
    write(tmp_path, delta("archive/2026-01-01-old"), section("ADDED", item(37)))
    broken = item(2).replace("`shop-req-2`", "").replace("shop-scn-2", "shop-scn-1")
    write(tmp_path, ADDITION, section("ADDED", broken))
    write(tmp_path, TASKS, OPEN)
    for command in ("lint", "check"):
        run = invoke(tmp_path, capsys, command, *SELECT)
        _stopped(run, 1)
        errors = {(r["ruleId"], located(r)): r["message"]["text"] for r in run.results if r["level"] == "error"}
        assert "shop-req-38" in errors["earnest/no-id", (ADDITION, 3)]
        assert any(
            "shop-scn-1" in errors.get(key, "")
            for key in (("earnest/duplicate", (ADDITION, 9)), ("earnest/delta", (ADDITION, 11)))
        ), run.err


def test_finished_addition_needs_a_statement_at_its_heading(tmp_path, capsys):
    offline(tmp_path, 2)
    write(tmp_path, ADDITION, section("ADDED", item(2, statement="The counter returns one.")))
    write(tmp_path, TASKS, "- [x] Verify orders\n")
    for command in ("lint", "check"):
        run = invoke(tmp_path, capsys, command, *SELECT)
        assert run.code == 1, run.err
        (problem,) = run.results
        assert (problem["ruleId"], problem["level"], located(problem)) == (
            "earnest/no-statement",
            "error",
            (ADDITION, 3),
        )
        assert "SHALL" in problem["message"]["text"]


def _two_scenarios():
    extra = item(4).split("#### Scenario: ")[1]
    return item(1).replace("#### Scenario: ", f"#### Scenario: {extra}#### Scenario: ")


def test_a_first_addition_lists_ids_in_spec_order_and_tags_in_scan_order(tmp_path, monkeypatch):
    offline(tmp_path, 1, matches={4: "Count 4 works", 1: "Count 1 works"})
    write(tmp_path, ADDITION, section("ADDED", _two_scenarios()))
    feature = "tests/shop_scn_1.feature"
    write(tmp_path, feature, "# Count a single order\n" + read(tmp_path, feature))
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    for command, level in (("lint", "traced"), ("check", "evidenced")):
        selected = run_earnest(tmp_path, command, *SELECT)
        assert selected.returncode == 0, selected.stderr
        run = sarif_run(selected.stdout)
        assert not run["results"]
        props = run["properties"]
        assert props["scope"] == "change:build"
        assert props["traceLevels"] == {"shop-req-1": level}
        assert props["requirements"] == [
            {
                "id": "shop-req-1",
                "heading": "Count 1",
                "scenarioIds": ["shop-scn-4", "shop-scn-1"],
                "tests": [_unit(1), _bdd(1, line=4), _bdd(4)],
            }
        ]
        assert not (tmp_path / "openspec/specs").exists()
    saved = record(tmp_path)["changeScopes"]["change:build"]["judge"]["requirements"]
    assert saved["shop-req-1"]["scenario_ids"] == ["shop-scn-4", "shop-scn-1"]


def test_the_console_lists_only_selected_links_in_spec_order(tmp_path, monkeypatch):
    offline(tmp_path, 3)
    write(tmp_path, MAIN, main(item(3)))
    write(tmp_path, delta("build"), section("ADDED", _two_scenarios(), item(2)))
    write(tmp_path, TASKS, OPEN)
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    before = _snapshot(tmp_path)
    for command in ("lint", "check"):
        default = run_earnest(tmp_path, command)
        assert default.returncode == 0, default.stderr
        props = sarif_run(default.stdout)["properties"]
        assert set(props) == {"traceLevels", "percentages"} | ({"observations"} if command == "check" else set())
        assert set(props["traceLevels"]) == {"shop-req-3"}
        if command == "lint":
            assert _snapshot(tmp_path) == before
        selected = run_earnest(tmp_path, command, *SELECT)
        assert selected.returncode == (0 if command == "lint" else 1), selected.stderr
        run = sarif_run(selected.stdout)
        props = run["properties"]
        assert props["scope"] == "change:build"
        assert props["requirements"] == [
            {
                "id": f"shop-req-{n}",
                "heading": f"Count {n}",
                "scenarioIds": ["shop-scn-4", "shop-scn-1"] if n == 1 else [f"shop-scn-{n}"],
                "tests": [_unit(3), _bdd(3)] if n == 3 else [],
            }
            for n in (3, 1, 2)
        ]
        assert [(r["ruleId"], r["level"]) for r in run["results"]] == [("earnest/pending", "note")] * 5
        assert {r["properties"]["observations"][0]["subject"]: located(r) for r in run["results"]} == {
            "shop-req-1": (delta("build"), 3),
            "shop-scn-4": (delta("build"), 9),
            "shop-scn-1": (delta("build"), 17),
            "shop-req-2": (delta("build"), 25),
            "shop-scn-2": (delta("build"), 31),
        }
        assert props["pending"] == 5
        assert "observations" not in props
        assert f"pending: {props['pending']}" in selected.stderr
        assert "findings: 5, errors: 0" in selected.stderr
        if command == "lint":
            assert _snapshot(tmp_path) == before


@pytest.mark.parametrize("original", [True, False], ids=["original", "copy"])
@pytest.mark.parametrize("path", [ADDITION, TASKS], ids=["delta", "tasks"])
@pytest.mark.parametrize("operation", ["add", "edit", "omit"])
def test_selected_inputs_are_rechecked_during_measurement(tmp_path, capsys, saved, *, original, path, operation):
    root = copytree(saved, tmp_path / "project")
    if operation == "add":
        if path == TASKS:
            (root / path).rename(tmp_path / "old-tasks.md")
        else:
            path = delta("build", "reports/more")
    text = OPEN if path == TASKS else section("ADDED", item(3))
    if operation == "edit":
        text = read(root, path) + "\n"
    target = str(root / path) if original else path
    # A fixture test edits one of its own disposable inputs while Earnest is measuring it.
    action = "p.unlink()" if operation == "omit" else f"p.write_text({text!r})"
    source = "tests/test_1.py"
    write(
        root,
        source,
        read(root, source)
        + (
            f"    from pathlib import Path\n    p = Path({target!r})\n"
            f"    p.parent.mkdir(parents=True, exist_ok=True)\n    {action}\n"
        ),
    )
    run = invoke(root, capsys, "check", *SELECT)
    _stopped(run, 2, measurements=1)
    assert "inputs changed" in run.err
    assert run.before == (saved / reporter.RECORD).read_bytes()


@pytest.mark.parametrize("problem", ["missing", "failed", "empty"])
@pytest.mark.parametrize("warm", [False, True], ids=["cold", "warm"])
def test_one_missing_or_bad_case_blocks_all_verdicts(tmp_path, capsys, saved, problem, warm):
    root = copytree(saved, tmp_path / "project")
    if not warm:
        (root / reporter.RECORD).rename(tmp_path / "prior.json")
    if problem == "missing":
        write(root, SECOND, read(root, SECOND).replace("[utest->shop-req-2]", "unlinked"))
    else:
        write(root, "empty.txt" if problem == "failed" else "receipt.txt", "1")
    run = invoke(root, capsys, "check", *SELECT)
    _stopped(run, 1, measurements=1)
    assert run.before == ((saved / reporter.RECORD).read_bytes() if warm else None)
    assert run.props["requirements"][1]["tests"] == ([_bdd(2)] if problem == "missing" else [_unit(2), _bdd(2)])
    (finding,) = run.results
    assert finding["properties"]["observations"][0]["subject"] == "shop-req-2"
    assert (finding["ruleId"], finding["level"], located(finding)) == {
        "missing": ("earnest/pending", "note", (ADDITION, 3)),
        "failed": ("earnest/evidence-failed", "error", (SECOND, 3)),
        "empty": ("earnest/gap", "error", (ADDITION, 3)),
    }[problem]
    if problem != "missing":
        assert "test_count_2" in finding["message"]["text"]
    if problem == "empty":
        assert "ran no implementation code" in finding["message"]["text"]


def test_a_pending_tag_for_a_retired_requirement_does_not_block_its_sibling(tmp_path, capsys):
    offline(tmp_path, 1, 2, matches={2: "Count 2 works"})
    write(tmp_path, MAIN, main(item(1), item(2)))
    write(tmp_path, delta("build"), section("REMOVED", "### Requirement: Count 1"))
    write(tmp_path, TASKS, OPEN)
    run = invoke(tmp_path, capsys, "check", *SELECT)
    assert run.code == 0, run.err
    assert run.measurements == run.judgements == run.mutations == 1
    assert run.levels == {"shop-req-2": "evidenced"}
    assert run.props["requirements"] == [
        {"id": "shop-req-2", "heading": "Count 2", "scenarioIds": ["shop-scn-2"], "tests": [_unit(2), _bdd(2)]}
    ]
    assert [(q.subject, q.kind) for q in run.questions] == [("shop-req-2", "implemented"), ("shop-req-2", "tested")]
    (note,) = run.results
    assert (note["ruleId"], note["level"], located(note)) == ("earnest/pending", "note", ("tests/test_1.py", 3))
    view = record(tmp_path)["changeScopes"]["change:build"]
    assert set(view["evidence"]) == set(view["judge"]["requirements"]) == {"shop-req-2"}


MODEL = "claude-scope-fixture-5"
SUBJECT = "shop-req-1"


def _full_pair(calls, statement):
    assert [call["kind"] for call in calls] == ["status", "print"]
    args = calls[1]["argv"]
    assert "--print" in args
    assert args[args.index("--model") + 1] == MODEL
    schema = json.loads(args[args.index("--json-schema") + 1])
    assert set(schema["required"]) == set(schema["properties"]) == {"implemented", "tested"}
    prompt = calls[1]["stdin"]
    assert re.findall(r"^Question: (\w+)$", prompt, re.MULTILINE) == ["implemented", "tested"]
    for text in (statement, "- **THEN** the result is 1", "    return 1\n", "assert value() == 1"):
        assert prompt.count(text) == 2
    assert not re.search(r"^BEGIN .* diff$", prompt, re.MULTILINE)


def test_identical_changes_measure_again_and_reuse_only_their_own_pair(tmp_path, capsys, monkeypatch):
    root = tmp_path / "project"
    offline(root, 1)
    write(root, MAIN, main(item(1)))
    for name in ("alpha", "beta"):
        write(root, delta(name), section("MODIFIED", item(1, statement=REVISED)))
    fake = fake_claude(tmp_path, monkeypatch)
    pair = json.loads(read(root, "stub.json"))[SUBJECT]
    replies = {
        scope: {kind: {**v, "reasoning": f"{scope} {v['reasoning']}"} for kind, v in pair.items()}
        for scope in ("main", "change:alpha", "change:beta")
    }
    fake.configure(*(cli_result(reply) for reply in replies.values()))
    monkeypatch.chdir(root)
    monkeypatch.setenv("EARNEST_JUDGE", f"claude-code:{MODEL}")
    observed = {}
    for name in (None, "alpha", "beta", "beta", "alpha", None):
        scope = f"change:{name}" if name else "main"
        previous = len(fake.calls)
        args = ["check", "--change", name] if name else ["check"]
        with patch.object(evidence, "_process", wraps=evidence._process) as started:
            code = cli.main(args)
        out, err = capsys.readouterr()
        assert code == 0, err
        assert sum(c.args[0][1:3] == ["-m", "pytest"] for c in started.call_args_list) == 1
        props = sarif_run(out)["properties"]
        assert props["traceLevels"] == {SUBJECT: "evidenced"}
        assert props.get("scope", "main") == scope
        rows = props["observations"]
        assert [row["question"] for row in rows] == ["implemented", "tested"]
        for row in rows:
            expected = replies[scope][row["question"]]
            assert (row["subject"], row["author"], row["result"]) == (SUBJECT, "judge", "satisfied")
            assert row["reasoning"] == expected["reasoning"]
            assert row["location"] == reporter.location(expected["location"]["file"], expected["location"]["line"])
        calls = fake.calls[previous:]
        if scope in observed:
            assert calls == []
            assert rows == observed[scope]
        else:
            _full_pair(calls, REVISED if name else "The counter SHALL return 1.")
            observed[scope] = rows
    fake.sdk.assert_not_called()
    assert [call["kind"] for call in fake.calls] == ["status", "print"] * 3
    for call in fake.calls:
        assert call["executable"] == str(fake.executable)
        assert call["home"] == str(fake.home)
    saved = record(root)
    assert set(saved["changeScopes"]) == {"change:alpha", "change:beta"}
    for scope, reply in replies.items():
        view = saved if scope == "main" else saved["changeScopes"][scope]
        entry = view["judge"]["requirements"][SUBJECT]
        assert entry["model"] == f"claude-code:{MODEL}"
        assert entry["scope"] == scope
        assert entry["verdicts"] == reply
        assert set(view["evidence"]) == {SUBJECT}
