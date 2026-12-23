"""Integration: `earnest lint` over a project folder, from the spec files and the scan to the exit code."""

import os

import pytest

from earnest import cli
from tests.bdd_support import pair
from tests.open_changes_support import MAIN, delta, item, section, tasks
from tests.sarif import located, sarif_run, write


def spec(req="shop-req-1", scn="shop-scn-1", name="Answer"):
    return (
        "# orders Specification\n\n## Purpose\n\nAnswer.\n\n## Requirements\n\n"
        f"### Requirement: {name}\n\n`{req}`\n\nThe service SHALL answer.\n\n"
        f"#### Scenario: It answers\n\n`{scn}`\n\n- **WHEN** asked\n- **THEN** it answers\n"
    )


CHAIN = {
    "openspec/specs/orders/spec.md": spec(),
    "tests/answers.feature": "Feature: Answers\n\n  @shop-scn-1\n  Scenario: It answers\n    Then the answer is 42\n",
    "src/app.py": "def answer() -> int:\n    return 42\n",
    "tests/test_app.py": "# [utest->shop-req-1]\ndef test_answer() -> None:\n    assert True\n",
}


def lint(cwd, monkeypatch, capsys, *args):
    monkeypatch.chdir(cwd)
    code = cli.main(["lint", *args])
    out, err = capsys.readouterr()
    return code, sarif_run(out), err


def test_a_complete_chain_passes_with_every_requirement_traced(files_repo, monkeypatch, capsys):
    code, run, err = lint(files_repo(CHAIN), monkeypatch, capsys)
    assert (code, run["results"]) == (0, [])
    assert run["properties"]["traceLevels"] == {"shop-req-1": "traced"}
    assert err.startswith("traced 100%, judged 0%, evidenced 0%; requirements: 1\n")


def test_a_lint_reads_the_folder_it_runs_in_and_its_subfolders(files_repo, monkeypatch, capsys):
    extra = spec("shop-req-2", "shop-scn-2", "More")
    repo = files_repo(
        {f"app/{path}": text for path, text in CHAIN.items()}
        | {"app/openspec/specs/more notes/spec.md": extra, "outside/openspec/specs/outside/spec.md": extra}
    )
    pair(repo / "app", "shop-scn-2", "It answers")
    code, run, _ = lint(repo / "app", monkeypatch, capsys)
    assert code == 1
    assert list(run["properties"]["traceLevels"]) == ["shop-req-1", "shop-req-2"]
    assert {located(result) for result in run["results"]} == {("openspec/specs/more%20notes/spec.md", 9)}


@pytest.mark.parametrize("kind", ["scn", "req"])
@pytest.mark.parametrize("folder", ["billing", "returns"], ids=["foreign-first", "local-first"])
def test_a_duplicate_number_across_projects_cannot_trace_or_preview_a_pair(
    files_repo, monkeypatch, capsys, kind, folder
):
    foreign = f"openspec/specs/{folder}/spec.md"
    req, scn = ("other-req-1", "shop-scn-2") if kind == "req" else ("shop-req-2", "other-scn-1")
    repo = files_repo(
        {
            **CHAIN,
            foreign: spec(req, scn, "Another answer"),
            "tests/test_more.py": f"from src.app import answer\n# [utest->{req}]\ndef test_more():\n    assert answer() == 42\n",
            delta("add"): section("ADDED", item(3)),
            "src/counter.py": "def count(orders):\n    return len(orders)\n",
            "tests/test_count.py": "from src.counter import count\n# [utest->shop-req-3]\ndef test_count():\n    assert count(['order']) == 1\n",
        }
    )
    if kind == "req":
        pair(repo, "shop-scn-2", "It answers")
    pair(repo, "shop-scn-3", "Count 3 works")

    code, run, err = lint(repo, monkeypatch, capsys, "--change", "add")
    assert code == 1, err
    duplicate = max(MAIN, foreign), 9 if kind == "req" else 15
    assert duplicate in {located(r) for r in run["results"] if r["ruleId"] == "earnest/duplicate"}
    props = run["properties"]
    if kind == "req":
        owner = req if foreign < MAIN else "shop-req-1"
        expected = {owner: "untraced"}
    else:
        expected = {"shop-req-1": "untraced", "shop-req-2": "untraced"}
    assert props["traceLevels"] == {**expected, "shop-req-3": "traced"}
    assert [
        (entry["id"], test["scenarioId"])
        for entry in props["requirements"]
        for test in entry["tests"]
        if test["kind"] == "bdd"
    ] == [("shop-req-3", "shop-scn-3")]


def test_first_addition_lists_only_the_unique_bdd_tag_at_its_own_line(files_repo, monkeypatch, capsys):
    selected = ("--change", "first")
    repo = files_repo(
        {
            delta("first"): section("ADDED", spec().split("## Requirements\n\n")[1]),
            tasks("first"): "- [ ] Link the answer scenario\n",
            "tests/test_app.py": CHAIN["tests/test_app.py"],
            "examples/app/openspec/specs/orders/spec.md": spec(),
        }
    )
    pair(repo / "examples/app", "shop-scn-1", "It answers")
    unit = {"kind": "utest", "path": "tests/test_app.py", "line": 1}
    code, run, err = lint(repo, monkeypatch, capsys, *selected)
    assert code == 0, err
    assert run["properties"]["scope"] == "change:first"
    assert run["properties"]["traceLevels"] == {"shop-req-1": "untraced"}
    assert run["properties"]["requirements"][0]["tests"] == [unit]
    (note,) = run["results"]
    assert (note["ruleId"], note["level"], located(note)) == ("earnest/pending", "note", (delta("first"), 9))

    path = "tests/flows/answer.feature"
    write(
        repo,
        path,
        "Feature: Answers\n\n  @smoke\n  @shop-scn-1\n  @fast\n  Scenario: It answers\n    Then the answer is 42\n",
    )
    code, run, err = lint(repo, monkeypatch, capsys, *selected)
    assert (code, run["results"]) == (0, []), err
    assert run["properties"]["traceLevels"] == {"shop-req-1": "traced"}
    assert run["properties"]["requirements"] == [
        {
            "id": "shop-req-1",
            "heading": "Answer",
            "scenarioIds": ["shop-scn-1"],
            "tests": [unit, {"kind": "bdd", "scenarioId": "shop-scn-1", "path": path, "line": 4}],
        }
    ]

    pair(repo, "shop-scn-1", "It answers")
    code, run, err = lint(repo, monkeypatch, capsys, *selected)
    assert code == 1, err
    assert run["properties"]["traceLevels"] == {"shop-req-1": "untraced"}
    assert run["properties"]["requirements"][0]["tests"] == [unit]
    assert not run["properties"].get("pending")
    assert {located(r) for r in run["results"] if r["ruleId"] == "earnest/duplicate"} == {
        (path, 4),
        ("tests/shop_scn_1.feature", 3),
    }


@pytest.mark.parametrize(
    "data",
    [
        b"# Caf\xe9\n\n## Purpose\n\nAnswer.\n\n## Requirements\n\n",
        b"# A\r x\n\n## Purpose\n\nAnswer.\n\n## Requirements\n\n",
    ],
    ids=["not-utf-8", "lone-carriage-return"],
)
def test_bytes_that_are_not_utf_8_or_a_lone_carriage_return_move_no_line(data, files_repo, monkeypatch, capsys):
    repo = files_repo({"openspec/specs/orders/spec.md": ""})
    tail = spec().split("## Requirements\n\n")[1]
    (repo / "openspec/specs/orders/spec.md").write_bytes(data + tail.encode())
    pair(repo, "shop-scn-1", "It answers")
    code, run, _ = lint(repo, monkeypatch, capsys)
    assert code == 1
    assert {located(result) for result in run["results"]} == {("openspec/specs/orders/spec.md", 9)}


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads any file")
@pytest.mark.parametrize("path", ["openspec/specs/orders/spec.md", "openspec/specs"])
def test_a_file_or_folder_that_cannot_be_read_exits_2_with_one_line_on_stderr(files_repo, monkeypatch, capsys, path):
    repo = files_repo({"openspec/specs/orders/spec.md": spec()})
    unreadable = repo / path
    mode = unreadable.stat().st_mode
    unreadable.chmod(0o000)
    try:
        monkeypatch.chdir(repo)
        code = cli.main(["lint"])
    finally:
        unreadable.chmod(mode)
    out, err = capsys.readouterr()
    assert (code, out) == (2, "")
    assert err.startswith("earnest: ")
    assert path in err
    assert len(err.splitlines()) == 1
