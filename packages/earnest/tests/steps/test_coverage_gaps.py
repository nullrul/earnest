import json
from shutil import copytree
from textwrap import indent

from pytest_bdd import given, scenarios, then, when

from earnest import reporter
from tests.bdd_support import pair
from tests.coverage_gaps_support import (
    EXPRESS,
    FEE,
    FEE_TEST,
    FIRST,
    LOST,
    SECOND,
    SELECT,
    SIGN_STATEMENT,
    UNCOVERED,
    UNMEASURED,
    UNUSED,
    archive_change,
    drop_fee_scenario,
    fee_project,
    finish_change,
    found,
    message,
    one_sign,
    script_sign,
    sign_files,
)
from tests.jest_support import (
    BELOW_THREE,
    JEST_TEST,
    LIMIT,
    LIMIT_SOURCE,
    PYTHON_TEST,
    RETRY,
    RETRY_SOURCE,
    SIGN,
    Case,
    JestProject,
    Source,
    jest_case,
    jest_test,
    python_test,
    requirement,
)
from tests.open_changes_support import invoke, snapshot_files
from tests.sarif import read, record, write, write_all
from tests.spec_text import SPEC, spec


scenarios("coverage_gaps.feature")

LOADED, TYPES = "tools/loaded.py", "src/types.ts"
WRITES = "src/writes.ts"
BROKEN = "tools/broken.py"
THIRD, OTHER_TEST = "shop-req-3", "tests/test_other.py"
OTHER_FILES = ("bin/greet", "tests/helper.py", "conftest.py", "tools/.hidden/made.py")


def comparison(result) -> dict:
    return result.props["coverageComparison"]


def both_languages(folder, **files: str) -> JestProject:
    project = JestProject(folder)
    project.write(
        {
            SPEC: spec(
                requirement(1, "Limit", "The shop SHALL allow a count below 3."),
                requirement(2, "Retry", "The shop SHALL retry below 3 attempts."),
            ),
            "pytest.ini": "[pytest]\npythonpath = src\n",
            "src/pkg/__init__.py": "",
            LIMIT: LIMIT_SOURCE,
            RETRY: RETRY_SOURCE,
            PYTHON_TEST: python_test(1),
            JEST_TEST: jest_test(2),
            "tests/retry.feature": "Feature: Retry\n\n  @shop-scn-2\n  Scenario: Retry works\n    Then 2 is allowed\n",
            "tests/retry.steps.test.ts": 'import { retry } from "../src/retry";\n\n'
            'earnestScenario("tests/retry.feature", "shop-scn-2", 4, [\n'
            '  ["2 is allowed", () => { expect(retry(2)).toBe(true); }],\n]);\n',
        }
    )
    pair(
        project.root,
        "shop-scn-1",
        "Limit works",
        imports="from pkg.limit import allowed",
        assertion="assert allowed(2) is True",
    )
    project.answers({FIRST: (LIMIT, 2, PYTHON_TEST), SECOND: (RETRY, 2, JEST_TEST)})
    return project


RETRY_CASES = (
    jest_case(),
    Case(
        "tests/retry.steps.test.ts",
        'earnestScenario("tests/retry.feature", "shop-scn-2", 4',
        {RETRY: (1, 2)},
        (BELOW_THREE,),
        (BELOW_THREE,),
        scenario="shop-scn-2",
        feature="tests/retry.feature",
        example=4,
    ),
)


@given(
    "the repo maintainer has a tested Python and a tested TypeScript function, each beside one that no test runs",
    target_fixture="project",
)
def untested_functions(tmp_path):
    project = both_languages(tmp_path)
    write(project.root, LIMIT, f"{LIMIT_SOURCE}\n\ndef spare():\n    return 0\n")
    write(project.root, RETRY, f"{RETRY_SOURCE}\nexport function spare(): number {{\n  return 0;\n}}\n")
    project.script(*RETRY_CASES, sources={RETRY: Source((1, 2, 5, 6))})
    return project


@when("the CI pipeline checks both languages twice without edits", target_fixture="checks")
def checked_twice(project, capsys):
    return [project.check(capsys) for _ in range(2)]


@then("each report holds one uncovered note for each untested function at its first uncovered line")
def one_note_each(checks):
    for check in checks:
        assert found(check.result, UNCOVERED) == [(LIMIT, 6), (RETRY, 5)], check.result.err
        assert {row["level"] for row in check.result.results} == {"note"}


@then("no such note names a line that a test runs")
def no_tested_line_named(checks):
    for check in checks:
        assert "line 6 " in message(check.result, (LIMIT, 6))
        assert "lines 5 to 6 " in message(check.result, (RETRY, 5))


@then("both requirements reach evidenced and both checks exit 0")
def both_evidenced(checks):
    for check in checks:
        assert check.result.levels == {FIRST: "evidenced", SECOND: "evidenced"}, check.result.err
        assert check.result.code == 0


@given(
    "the coding agent has added a Python and a TypeScript file that no test loads and a file of types",
    target_fixture="project",
)
def unloaded_files(tmp_path):
    project = both_languages(tmp_path)
    marker = json.dumps(str(tmp_path / "ran-python"))
    write(project.root, LOADED, f"from pathlib import Path\n\nPath({marker}).touch()\n")
    marker = json.dumps(str(tmp_path / "ran-typescript"))
    source = f'import {{ writeFileSync }} from "node:fs";\n\nwriteFileSync({marker}, "");\n'
    write(project.root, WRITES, f"{source}export function late(): number {{\n  return 1;\n}}\n")
    write(project.root, TYPES, "export interface Size {\n  width: number;\n}\n\nexport type Name = string;\n")
    project.script(*RETRY_CASES, sources={WRITES: Source((3, 4, 5), loaded=None), TYPES: Source(loaded=None)})
    return project


@when(
    "the coding agent runs earnest check on the files that write a marker when they run",
    target_fixture="result",
)
def unloaded_checked(project, capsys):
    return project.check(capsys).result


@then("uncovered notes cover the executable lines of the first two files and none names the types")
def unloaded_reported(result):
    assert found(result, UNCOVERED) == [(WRITES, 3), (LOADED, 1)], result.err
    assert "lines 3 to 5 " in message(result, (WRITES, 3))
    assert "lines 1 to 3 " in message(result, (LOADED, 1))
    assert len(result.results) == 2


@then("no marker file exists and the check exits 0")
def nothing_ran(tmp_path, result):
    assert not list(tmp_path.glob("ran-*"))
    assert result.code == 0


@given("the repo maintainer has a passing pytest project with a function that no test runs", target_fixture="project")
def python_only(tmp_path):
    project = JestProject(tmp_path)
    fee_project(project.root)
    return project


@given("it holds a TypeScript file without a linked Jest test and an unloaded Python file that does not parse")
def unmeasurable_files(project):
    write(project.root, RETRY, RETRY_SOURCE)
    write(project.root, BROKEN, "def broken(:\n    return 1\n")


@when("the CI pipeline checks the project with Node on its path", target_fixture="checked")
def unlinked_checked(project, capsys):
    return project.check(capsys)


@then("the function gets an uncovered note")
def function_noted(checked):
    assert found(checked.result, UNCOVERED) == [(FEE, UNUSED)], checked.result.err


@then("each of the two files gets one unmeasured note with its reason and no uncovered note")
def files_unmeasured(checked):
    assert found(checked.result, UNMEASURED) == [(RETRY, 1), (BROKEN, 1)], checked.result.err
    assert "Jest" in message(checked.result, (RETRY, 1))
    assert "invalid syntax" in message(checked.result, (BROKEN, 1))
    assert "earnest-" not in message(checked.result, (BROKEN, 1)), "a temporary path would change on every run"


@then("the check exits 0 without starting Node")
def node_unused(checked):
    assert checked.result.code == 0
    assert not checked.launches


@given("a second requirement whose passing tests run only code outside production files")
def second_requirement(project):
    root = project.root
    write_all(root, dict.fromkeys(OTHER_FILES, "def one():\n    return 1\n\n\ndef spare():\n    return 0\n"))
    write(root, SPEC, f"{read(root, SPEC)}\n{requirement(3, 'Other', 'The shop SHALL answer 1.')}")
    runs = "\n".join(f"assert runpy.run_path({name!r})['one']() == 1" for name in OTHER_FILES)
    body = indent(runs, "    ")
    write(root, OTHER_TEST, f"import runpy\n\n\n# [utest->{THIRD}]\ndef test_other():\n{body}\n")
    pair(root, "shop-scn-3", "Other works", imports="import runpy", assertion=runs)


@when("the coding agent runs earnest check on both requirements", target_fixture="result")
def both_checked(project, capsys):
    return project.check(capsys).result


@then("one error names both tests of the second requirement as running no production code")
def no_production_code_ran(result):
    (error,) = [row["message"]["text"] for row in result.results if row["level"] == "error"]
    assert error.startswith(f"`{THIRD}`"), result.err
    assert "tests/test_shop_scn_3.py::test_shop_scn_3" in error
    assert f"{OTHER_TEST}::test_other ran no implementation code" in error


@then("no uncovered note names a file that holds no production code")
def other_files_unnamed(result):
    assert found(result, UNCOVERED) == [(FEE, UNUSED)], result.err


@then("the check exits 1 without an error for the first requirement")
def only_the_second_fails(result):
    assert result.code == 1
    assert result.levels == {FIRST: "traced", THIRD: "untraced"}, result.err


@given(
    "the repo maintainer has a main assessment in which only the second scenario runs the express fee",
    target_fixture="root",
)
def main_assessed(tmp_path, capsys):
    root = fee_project(tmp_path / "project")
    result = invoke(root, capsys, "check")
    assert (result.code, result.levels) == (0, {FIRST: "evidenced"}), result.err
    assert found(result, LOST) == []
    return root


@given("a finished change removes the second scenario, and its BDD case is deleted")
def scenario_removed(root):
    drop_fee_scenario(root)


@when("the CI pipeline checks the change twice", target_fixture="twice")
def change_checked_twice(root, capsys):
    before = record(root), snapshot_files(root, "src", "tests", "openspec")
    return before, [invoke(root, capsys, "check", *SELECT) for _ in range(2)]


@then("each report holds one newly uncovered warning, at the express fee, which names the requirement")
def loss_reported(twice):
    for result in twice[1]:
        assert found(result, LOST) == [(FEE, EXPRESS)], result.err
        assert FIRST in message(result, (FEE, EXPRESS))
        (level,) = [row["level"] for row in result.results if row["ruleId"] == LOST]
        assert level == "warning"
        assert comparison(result) == {"status": "available", "reasons": []}


@then("the unused function stays an uncovered note and the shared line has no finding")
def old_gap_kept(twice):
    for result in twice[1]:
        assert found(result, UNCOVERED) == [(FEE, UNUSED)]
        assert len(result.results) == 2


@then("both checks exit 0 and leave the source files and the main assessment unchanged")
def nothing_changed(root, twice):
    (main, files), results = twice
    assert [result.code for result in results] == [0, 0]
    assert snapshot_files(root, "src", "tests", "openspec") == files
    after = record(root)
    assert (after["judge"], after["evidence"]) == (main["judge"], main["evidence"])


@when("the coding agent adds comment lines above the function and checks the change", target_fixture="moved")
def code_moved(root, capsys):
    write(root, FEE, f"# The fee depends\n# on the delivery.\n{read(root, FEE)}")
    return invoke(root, capsys, "check", *SELECT)


@then("the newly uncovered warning is at the new line of the express fee")
def loss_moved(moved):
    assert found(moved, LOST) == [(FEE, EXPRESS + 2)], moved.err


@when(
    "the coding agent instead edits the saved text of the function and repeats the check",
    target_fixture="edited",
)
def code_edited(root, capsys):
    source = read(root, FEE).split("\n", 2)[2]
    write(root, FEE, source.replace("return 4", "return 4  # standard"))
    return invoke(root, capsys, "check", *SELECT)


@then("the express fee is an uncovered note whose comparison is unavailable because the code changed")
def loss_unknown(edited):
    assert found(edited, LOST) == []
    assert (FEE, EXPRESS) in found(edited, UNCOVERED), edited.err
    text = message(edited, (FEE, EXPRESS))
    assert "comparison is unavailable" in text
    assert "changed" in text
    assert comparison(edited)["status"] == "partial"


@then("neither check exits nonzero")
def moves_pass(moved, edited):
    assert (moved.code, edited.code) == (0, 0)


@given(
    "the repo maintainer has a main assessment in which only the second Jest scenario runs the negative branch",
    target_fixture="project",
)
def sign_assessed(tmp_path, capsys):
    project = one_sign(tmp_path)
    result = project.check(capsys).result
    assert (result.code, result.levels, result.results) == (0, {FIRST: "evidenced"}, []), result.err
    return project


@given("a finished change removes that scenario, and its feature case and Jest binding are deleted")
def sign_scenario_removed(project):
    finish_change(project.root, SIGN_STATEMENT)
    project.write(sign_files(1))
    script_sign(project, 1)


@when("the CI pipeline checks the TypeScript change", target_fixture="result")
def sign_checked(project, capsys):
    return project.run(capsys, "check", *SELECT).result


@then("the only newly uncovered warning is at the original line of the negative branch")
def sign_loss(result):
    assert found(result, LOST) == [(SIGN, 6)], result.err


@then("the declaration and the condition have no finding and the check exits 0")
def sign_rest(result):
    assert len(result.results) == 1
    assert result.code == 0


@given("the CI pipeline has a project with a function that no test runs", target_fixture="root")
def plain_project(tmp_path):
    return fee_project(tmp_path / "project")


@when(
    "it is checked with no main assessment, a version 3 one, malformed regions and a failing required test",
    target_fixture="attempts",
)
def without_comparison(root, tmp_path, capsys):
    attempts = {"none": invoke(root, capsys, "check")}
    assessed = record(root)

    def variant(name: str, held: dict):
        copy = copytree(root, tmp_path / name)
        write(copy, reporter.RECORD, json.dumps(held))
        return copy

    old = variant("old", {"version": 3, "judge": assessed["judge"], "evidence": {}})
    attempts["version"] = invoke(old, capsys, "check")
    entry = {**assessed["judge"]["requirements"][FIRST], "regions": "lost"}
    malformed = variant("malformed", {**assessed, "judge": {"requirements": {FIRST: entry}}})
    attempts["malformed"] = invoke(malformed, capsys, "check")
    failing = variant("failing", assessed)
    write(failing, FEE_TEST, read(failing, FEE_TEST).replace("== 4", "== 5"))
    attempts["failing"] = invoke(failing, capsys, "check")
    return attempts


@then("each report holds an uncovered note for the function and no newly uncovered warning")
def gaps_remain(attempts):
    for name, result in attempts.items():
        assert (FEE, UNUSED) in found(result, UNCOVERED), (name, result.err)
        assert found(result, LOST) == [], name


@then("each log and summary marks the comparison unavailable with its own reason")
def reasons_given(attempts):
    reasons = set()
    for name, result in attempts.items():
        state = comparison(result)
        assert state["status"] == "unavailable", name
        (reason,) = state["reasons"]
        assert f"coverage comparison: unavailable: {reason}\n" in result.err, name
        reasons.add(reason)
    assert len(reasons) == len(attempts)


@then("only the check with the failing test exits 1")
def only_failure_blocks(attempts):
    assert {name: result.code for name, result in attempts.items()} == {
        "none": 0,
        "version": 0,
        "malformed": 0,
        "failing": 1,
    }


@given(
    "the repo maintainer has checked a change that removes the only scenario of the express fee and archived it",
    target_fixture="archived",
)
def change_archived(tmp_path, capsys):
    root = main_assessed(tmp_path, capsys)
    drop_fee_scenario(root)
    change = invoke(root, capsys, "check", *SELECT)
    archive_change(root)
    return root, change


@when("the coding agent checks the main specs twice without edits", target_fixture="reports")
def main_checked_twice(archived, capsys):
    root, _ = archived
    return [invoke(root, capsys, "check"), invoke(root, capsys, "check"), invoke(root, capsys, "lint")]


@then("the first report holds the same newly uncovered warning as the check of the change")
def loss_still_new(archived, reports):
    _, change = archived
    warning = [row for row in reports[0].results if row["ruleId"] == LOST]
    assert found(reports[0], LOST) == [(FEE, EXPRESS)], reports[0].err
    assert warning == [row for row in change.results if row["ruleId"] == LOST]


@then("the second report holds an uncovered note at that line instead")
def loss_settled(reports):
    assert found(reports[1], LOST) == []
    assert (FEE, EXPRESS) in found(reports[1], UNCOVERED), reports[1].err


@then("lint reports neither and both checks exit 0")
def lint_quiet(reports):
    assert [result.code for result in reports] == [0, 0, 0]
    assert reports[2].results == []
