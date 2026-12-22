"""Disposable projects whose code partly loses its tests: a Python fee and a TypeScript sign."""

import json
from pathlib import Path

from tests.bdd_support import pair
from tests.jest_support import (
    IMPORT_SIGN,
    SIGN,
    SIGN_FEATURE,
    SIGN_SOURCE,
    SIGN_STEPS,
    SIGN_TEST,
    JestProject,
    Source,
    sign_case,
)
from tests.judge_support import answer
from tests.open_changes_support import delta, section, tasks
from tests.sarif import located, write
from tests.spec_text import SPEC, spec


FIRST, SECOND = "shop-req-1", "shop-req-2"
CHANGE = "drop-scenario"
SELECT = ("--change", CHANGE)
UNCOVERED, LOST, UNMEASURED = "earnest/uncovered", "earnest/newly-uncovered", "earnest/unmeasured"

FEE = "src/pkg/fee.py"
FEE_TEST = "tests/test_fee.py"
EXPRESS, UNUSED = 3, 8  # the line that only the second scenario runs, and the one that nothing runs
FEE_SOURCE = """def fee(express):
    if express:
        return 9
    return 4


def unused():
    return 0
"""


def reduced(statement: str, *scenarios: int) -> str:
    """Return the only requirement with the given scenarios, as the main spec or the delta holds it."""
    cases = "".join(
        f"#### Scenario: Case {n} works\n\n`shop-scn-{n}`\n\n- **WHEN** a member acts\n- **THEN** the system answers\n\n"
        for n in scenarios
    )
    return f"### Requirement: Case\n\n`{FIRST}`\n\n{statement}\n\n{cases}"


FEE_STATEMENT = "The shop SHALL charge 9 for express delivery and 4 otherwise."
SIGN_STATEMENT = "The shop SHALL label a number by its sign."


def fee_project(root: Path) -> Path:
    """Share the condition among a unit test and two scenarios, of which only the second runs the express fee."""
    files = {
        SPEC: spec(reduced(FEE_STATEMENT, 1, 2)),
        "pytest.ini": "[pytest]\npythonpath = src\n",
        "src/pkg/__init__.py": "",
        FEE: FEE_SOURCE,
        FEE_TEST: f"from pkg.fee import fee\n\n# [utest->{FIRST}]\ndef test_fee():\n    assert fee(False) == 4\n",
        "stub.json": json.dumps(
            {FIRST: {"implemented": answer(file=FEE, line=2), "tested": answer(file=FEE_TEST, line=5)}}
        ),
    }
    for path, text in files.items():
        write(root, path, text)
    imports = "from pkg.fee import fee"
    pair(root, "shop-scn-1", "Case 1 works", imports=imports, assertion="assert fee(False) == 4")
    pair(root, "shop-scn-2", "Case 2 works", imports=imports, assertion="assert fee(True) == 9")
    return root


def finish_change(root: Path, statement: str) -> None:
    """Write a finished change that leaves the requirement with its first scenario."""
    write(root, tasks(CHANGE), "- [x] Remove the second scenario\n")
    write(root, delta(CHANGE, "a"), section("MODIFIED", reduced(statement, 1)))


def drop_fee_scenario(root: Path) -> None:
    finish_change(root, FEE_STATEMENT)
    for name in ("shop_scn_2.feature", "test_shop_scn_2.py"):
        (root / "tests" / name).unlink()


def archive_change(root: Path) -> None:
    """Apply the change to the main spec and move its folder, as OpenSpec's archive does."""
    write(root, SPEC, spec(reduced(FEE_STATEMENT, 1)))
    folder = root / "openspec/changes"
    (folder / "archive").mkdir()
    (folder / CHANGE).rename(folder / "archive" / f"2026-01-01-{CHANGE}")


SIGN_LINES = {SIGN: Source((4, 5, 6, 8))}
_ROW = """earnestScenario("tests/sign.feature", "shop-scn-{n}", {line}, [
  ["{word} number is labelled", () => {{ expect(sign({value})).toBe("{word}"); }}],
]);
"""
_CASE = "  @shop-scn-{n}\n  Scenario: Case {n} works\n    Then {word} number is labelled\n"
_WORDS = ((1, 4, "positive", 1), (2, 8, "negative", -1))


def sign_files(count: int) -> dict[str, str]:
    """Return the feature and the Jest bindings of the first `count` scenarios."""
    rows = [{"n": n, "line": line, "word": word, "value": value} for n, line, word, value in _WORDS[:count]]
    return {
        SIGN_FEATURE: "Feature: Signs\n\n" + "\n".join(_CASE.format(**row) for row in rows),
        SIGN_STEPS: IMPORT_SIGN + "\n" + "\n".join(_ROW.format(**row) for row in rows),
    }


def one_sign(folder: Path) -> JestProject:
    """Give one requirement a unit test and two scenarios, of which only the second runs the negative branch."""
    project = JestProject(folder)
    project.write(
        {
            SPEC: spec(reduced(SIGN_STATEMENT, 1, 2)),
            SIGN: SIGN_SOURCE,
            SIGN_TEST: f'{IMPORT_SIGN}\n// [utest->{FIRST}]\ntest("labels a number", () => {{\n'
            '  expect(sign(1)).toBe("positive");\n});\n',
            **sign_files(2),
        }
    )
    project.answers({FIRST: (SIGN, 5, SIGN_TEST)})
    script_sign(project, 2)
    return project


def script_sign(project: JestProject, count: int) -> None:
    unit = sign_case(SIGN_TEST, 'test("labels a number"', 8)
    rows = (
        sign_case(
            SIGN_STEPS,
            f'earnestScenario("tests/sign.feature", "shop-scn-{n}", {line}',
            {"positive": 8, "negative": 6}[word],
            scenario=f"shop-scn-{n}",
            feature=SIGN_FEATURE,
            example=line,
        )
        for n, line, word, _ in _WORDS[:count]
    )
    project.script(unit, *rows, sources=SIGN_LINES)


def found(result, rule: str) -> list[tuple[str, int]]:
    """Return the locations of one rule's findings."""
    return [located(row) for row in result.results if row["ruleId"] == rule]


def message(result, place: tuple[str, int]) -> str:
    (text,) = [row["message"]["text"] for row in result.results if located(row) == place]
    return text
