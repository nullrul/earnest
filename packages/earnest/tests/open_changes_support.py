"""Disposable order specs and an offline recorder for the two Earnest commands."""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from earnest import cli, coverage, evidence, judge, reporter
from tests.bdd_support import pair
from tests.judge_support import answer
from tests.sarif import sarif_run, write
from tests.spec_text import spec


MAIN = "openspec/specs/orders/spec.md"
WITH_UNUSED = "def value():\n    return 1\n\n\ndef unused():\n    return 2\n"


def delta(name: str, cap: str = "orders") -> str:
    return f"openspec/changes/{name}/specs/{cap}/spec.md"


def tasks(name: str) -> str:
    return f"openspec/changes/{name}/tasks.md"


def main(*blocks: str) -> str:
    purpose = "Show the repo maintainer how many orders the counter records at each step."
    return spec(*blocks).replace("Take orders.", purpose, 1)


def item(n: int, name: str | None = None, *, title: str | None = None, statement: str | None = None) -> str:
    name = f"Count {n}" if name is None else name
    title = f"{name} works" if title is None else title
    statement = "The counter SHALL return 1." if statement is None else statement
    return (
        f"### Requirement: {name}\n\n`shop-req-{n}`\n\n{statement}\n\n"
        f"#### Scenario: {title}\n\n`shop-scn-{n}`\n\n"
        "- **GIVEN** the repo maintainer has one order\n"
        "- **WHEN** the maintainer reads the counter\n"
        "- **THEN** the result is 1\n\n"
    )


def section(kind: str, *blocks: str) -> str:
    body = "\n\n".join(block.rstrip("\n") for block in blocks)
    return f"## {kind} Requirements\n\n{body}\n\n"


def rename_section(old: str, new: str) -> str:
    return section("RENAMED", f"- FROM: `### Requirement: {old}`\n- TO: `### Requirement: {new}`")


def snapshot_files(root: Path, *folders: str) -> dict[Path, bytes]:
    return {
        p.relative_to(root): p.read_bytes() for folder in folders for p in (root / folder).rglob("*") if p.is_file()
    }


def offline(root: Path, *numbers: int, matches: dict[int, str] | None = None) -> None:
    """Write unit tests and stub answers for numbers. Explicit matches replace the default BDD cases."""
    source = "src/pkg/value.py"
    write(root, "pytest.ini", "[pytest]\npythonpath = src\n")
    write(root, "src/pkg/__init__.py", "")
    write(root, source, "def value():\n    return 1\n")
    answers = {}
    for n in numbers:
        subject = f"shop-req-{n}"
        test = f"tests/test_{n}.py"
        write(
            root,
            test,
            f"from pkg.value import value\n\n# [utest->{subject}]\ndef test_count_{n}():\n    assert value() == 1\n",
        )
        answers[subject] = {
            "implemented": answer(file=source, line=2, reasoning="The counter returns 1."),
            "tested": answer(file=test, line=5, reasoning="The test requires exactly 1."),
        }
    write(root, "stub.json", json.dumps(answers))
    if matches is None:
        matches = {n: f"Count {n} works" for n in numbers}
    for n, title in matches.items():
        pair(root, f"shop-scn-{n}", title, imports="from pkg.value import value", assertion="assert value() == 1")


def pending_change(root: Path) -> None:
    """Add a second requirement, still being written, whose unit test is missing."""
    offline(root, 1, 2)
    (root / "tests/test_2.py").unlink()
    write(root, delta("add"), section("ADDED", item(2)))
    write(root, tasks("add"), "- [ ] Count twice.\n")


def finished(root: Path, *, missing: bool = True) -> None:
    """Prepare a four-operation archive with an optional missing link for Receipt."""
    name = "revise-orders"
    write(root, MAIN, main(item(1, "Placed"), item(2, "Retired"), item(3, "Default")))
    write(
        root,
        f"openspec/changes/{name}/proposal.md",
        "# Revise order counts\n\n## Why\n\n"
        "The repo maintainer needs a single count for an accepted order and its receipt.\n\n"
        "## What Changes\n\n"
        "- Rename Placed to Accepted and clarify the accepted order count.\n"
        "- Remove Retired and add the Receipt count.\n",
    )
    write(root, tasks(name), "## Orders\n\n- [x] Revise the order counts and add Receipt.\n")
    accepted = item(1, "Accepted", title="Placed works", statement="The counter SHALL return 1 for an accepted order.")
    write(
        root,
        delta(name),
        rename_section("Placed", "Accepted")
        + section("REMOVED", "### Requirement: Retired")
        + section("MODIFIED", accepted)
        + section("ADDED", item(4, "Receipt")),
    )
    matches = {1: "Placed works", 3: "Default works", 4: "Receipt works"}
    offline(root, *((1, 3) if missing else (1, 3, 4)), matches=matches)


@dataclass(frozen=True)
class Result:
    code: int
    out: str
    err: str
    run: dict[str, Any]
    before: bytes | None
    after: bytes | None
    questions: list[judge.Question]
    measurements: int
    mutations: int
    judgements: int

    @property
    def props(self) -> dict[str, Any]:
        return self.run.get("properties", {})

    @property
    def levels(self) -> dict[str, str]:
        return self.props.get("traceLevels", {})

    @property
    def results(self) -> list[dict[str, Any]]:
        return self.run.get("results", [])

    @property
    def observations(self) -> list[dict[str, Any]]:
        return self.props.get("observations", [])


def invoke(root: Path, capsys: pytest.CaptureFixture[str], *args: str) -> Result:
    """Run the CLI with the file stub, counting real calls separately from reported observations."""
    record = root / reporter.RECORD
    before = record.read_bytes() if record.exists() else None
    capsys.readouterr()
    with (
        pytest.MonkeyPatch.context() as environment,
        patch.object(coverage, "discover", wraps=coverage.discover) as measured,
        patch.object(evidence, "gather", wraps=evidence.gather) as gathered,
        patch.object(judge, "judge", wraps=judge.judge) as judged,
        patch.object(judge.Stub, "ask", autospec=True, side_effect=judge.Stub.ask) as asked,
    ):
        environment.chdir(root)
        environment.setenv("EARNEST_JUDGE", "stub:stub.json")
        try:
            code = cli.main(list(args))
        except SystemExit as error:
            if not isinstance(error.code, int):
                raise
            code = error.code
    out, err = capsys.readouterr()
    return Result(
        code=code,
        out=out,
        err=err,
        run=sarif_run(out) if out else {},
        before=before,
        after=record.read_bytes() if record.exists() else None,
        questions=[call.args[1] for call in asked.call_args_list],
        measurements=measured.call_count,
        mutations=gathered.call_count,
        judgements=judged.call_count,
    )
