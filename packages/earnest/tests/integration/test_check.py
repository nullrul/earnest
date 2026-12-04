"""Integration: `earnest check` over a project folder, from the spec files and the scan to the exit code."""

import os

import pytest

from earnest import cli
from tests.sarif import located, sarif_run


def spec(req="shop-req-1~1", scn="shop-scn-1~1", name="Answer"):
    return (
        "# orders Specification\n\n## Purpose\n\nAnswer.\n\n## Requirements\n\n"
        f"### Requirement: {name}\n\n`{req}`\n\nThe service SHALL answer.\n\n"
        f"#### Scenario: It answers\n\n`{scn}`\n\n- **WHEN** asked\n- **THEN** it answers\n"
    )


CHAIN = {
    "openspec/specs/orders/spec.md": spec(),
    "src/app.py": "# [impl->shop-req-1~1]\ndef answer() -> int:\n    return 42\n",
    "tests/test_app.py": "# [utest->shop-req-1~1]\ndef test_answer() -> None:\n    assert True\n",
}


def check(cwd, monkeypatch, capsys):
    monkeypatch.chdir(cwd)
    code = cli.main(["check"])
    out, err = capsys.readouterr()
    return code, sarif_run(out), err


def test_a_complete_chain_passes_with_every_requirement_traced(files_repo, monkeypatch, capsys):
    code, run, err = check(files_repo(CHAIN), monkeypatch, capsys)
    assert (code, run["results"]) == (0, [])
    assert run["properties"]["traceLevels"] == {"shop-req-1~1": "traced"}
    assert err.startswith("traced 100%, judged 0%, evidenced 0%; requirements: 1\n")


def test_a_check_reads_the_folder_it_runs_in_and_its_subfolders(files_repo, monkeypatch, capsys):
    extra = spec("shop-req-2~1", "shop-scn-2~1", "More")
    repo = files_repo(
        {f"app/{path}": text for path, text in CHAIN.items()}
        | {"app/openspec/specs/more notes/spec.md": extra, "outside/openspec/specs/outside/spec.md": extra}
    )
    code, run, _ = check(repo / "app", monkeypatch, capsys)
    assert code == 1
    assert list(run["properties"]["traceLevels"]) == ["shop-req-1~1", "shop-req-2~1"]
    assert {located(result) for result in run["results"]} == {("openspec/specs/more%20notes/spec.md", 9)}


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
    code, run, _ = check(repo, monkeypatch, capsys)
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
        code = cli.main(["check"])
    finally:
        unreadable.chmod(mode)
    out, err = capsys.readouterr()
    assert (code, out) == (2, "")
    assert err.startswith("earnest: ")
    assert path in err
    assert len(err.splitlines()) == 1
