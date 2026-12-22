"""Exercise the Jest path at the CLI and runner boundary, with scripted observations or the real packages.

Tests of what the real transform and counters observe would prove nothing against a script, so they need the switch.
"""

import json
import os
from dataclasses import asdict, replace
from unittest.mock import patch

import pytest

from earnest import cli, jest_runner
from tests.jest_support import (
    CART,
    FEATURE,
    IMPORT_HELPER,
    NEGATIVE,
    NEGATIVE_CASE,
    NEGATIVE_ROW,
    POSITIVE,
    POSITIVE_CASE,
    POSITIVE_ROW,
    REAL,
    SIGN,
    SIGN_CASES,
    SIGN_STEPS,
    SIGN_TEST,
    STEPS,
    UNIT,
    Fault,
    Site,
    at,
    cart_project,
    one_cases,
    one_project,
    real_only,
    sign_project,
    stopped,
    toolchain,
    unsaved,
)
from tests.sarif import located, read, write


FIRST, SECOND, THIRD = "shop-req-1", "shop-req-2", "shop-req-3"
SOURCE = "src/unit.ts"
IMPORT = 'import { work } from "../src/unit";\n'
BOTH = {FIRST: "evidenced", SECOND: "evidenced"}


def places(check):
    return [located(row) for row in check.result.results if row["level"] == "error"]


@pytest.mark.parametrize("reverse", [False, True], ids=["declared", "reversed"])
def test_cold_and_warm_checks_measure_and_challenge_the_same_code(tmp_path, capsys, reverse):
    project = sign_project(tmp_path, reverse=reverse)
    cold, warm = project.check(capsys), project.check(capsys)
    for check in (cold, warm):
        assert (check.result.code, check.result.levels) == (0, BOTH), check.result.err
        for case in SIGN_CASES:
            assert check.hits(case.node(project.root)) == {(SIGN, line) for line in case.hits[SIGN]}
        assert check.outcomes(1) == {(FIRST, SIGN, 5), (SECOND, SIGN, 5)}
        assert len(check.originals) == 1
        assert len(check.changes) == 2
    assert (len(cold.result.questions), len(warm.result.questions)) == (4, 0)
    assert cold.result.observations == warm.result.observations
    # A fresh binding ties each launch to its own attempt.
    assert cold.originals[0]["binding"] != warm.originals[0]["binding"]


def inline_project(folder):
    project = one_project(folder, INLINE, IMPORT, "expect(work(50)).toBe(0);", "expect(work(40)).toBe(5);")
    project.answers({FIRST: (SOURCE, 2, UNIT)})
    project.script(*inline_cases(2))
    return project


@real_only
@pytest.mark.parametrize("name", ["sign", "cart", "done", "inline"])
def test_the_script_states_what_the_real_packages_observe(tmp_path, capsys, name):
    """Keep the ordinary runs honest: each scripted original equals the record that the real bridge gives."""
    build = {"sign": sign_project, "cart": cart_project, "done": done_project, "inline": inline_project}[name]
    project = build(tmp_path)
    results, run = [], jest_runner.run

    def observe_run(*args, **named):
        results.append(run(*args, **named))
        return results[-1]

    with patch.object(jest_runner, "run", observe_run):
        project.check(capsys)
    observed = {case.node: case for case in results[0].cases}
    assert observed.keys() == {case.node(project.root) for case in project.cases}
    for case in project.cases:
        real, stated = observed[case.node(project.root)], case.record(project.root)
        assert real.status == stated["status"]
        assert real.hits == {(path, line) for path, lines in stated["hits"].items() for line in lines}
        assert real.context == {(path, line) for path, lines in stated["context"].items() for line in lines}
        assert [asdict(site) for site in real.sites] == stated["sites"], case.call
        assert set(real.loaded) == set(stated["loaded"])
        # The numbers of the arms belong to the bridge. Their lines are what the script states.
        assert sorted((path, line) for path, _, line in real.excluded) == sorted(
            (path, line) for path, arms in stated["excluded"].items() for _, line in arms
        )


def test_the_launch_uses_a_disposable_copy_and_the_installed_packages(tmp_path, capsys):
    project = sign_project(tmp_path)
    write(project.root, "jest.config.js", "throw new Error('the project settings must stay out of this run');\n")
    write(project.root, "babel.config.js", "throw new Error('the project settings must stay out of this run');\n")
    check = project.check(capsys)
    assert check.result.code == 0, check.result.err
    assert check.launches
    for launch in check.launches:
        bridge, request = launch["argv"]
        assert os.path.isabs(bridge)  # noqa: PTH117 - a string from the log
        assert os.path.isabs(request)  # noqa: PTH117 - a string from the log
        assert not launch["cwd"].startswith(str(project.root))
        assert launch["request"]["modules"] == str(project.root / "node_modules")
        assert SIGN in launch["request"]["production"]
        assert not {SIGN_TEST, SIGN_STEPS, "tests/helper.ts"}.intersection(launch["request"]["production"])
    assert not {path.name for path in project.root.iterdir()} - {
        *("openspec", "src", "tests", "node_modules", "stub.json", ".earnest"),
        *("jest.config.js", "babel.config.js"),
    }


def test_code_that_no_test_loads_stays_outside_the_evidence(tmp_path, capsys):
    project = sign_project(tmp_path)
    write(project.root, "src/unused.ts", "export function unused(value: number): number {\n  return value + 1;\n}\n")
    check = project.check(capsys)
    assert (check.result.code, check.result.levels) == (0, BOTH), check.result.err
    for subject in (FIRST, SECOND):
        assert set(check.judged(subject)) == {SIGN}
    assert {request["mutation"]["path"] for request in check.changes} == {SIGN}


def test_the_same_title_in_two_files_names_two_cases(tmp_path, capsys):
    project = sign_project(tmp_path)
    other = "tests/other.test.ts"
    call = 'test("labels a number"'
    project.write(
        {
            SIGN_TEST: f"{IMPORT_HELPER}\n{NEGATIVE.replace('a negative number', 'a number')}",
            other: f"{IMPORT_HELPER}\n{POSITIVE.replace('a positive number', 'a number')}",
        }
    )
    cases = replace(NEGATIVE_CASE, call=call), replace(POSITIVE_CASE, call=call, file=other)
    project.script(*cases, NEGATIVE_ROW, POSITIVE_ROW)
    check = project.check(capsys)
    assert (check.result.code, check.result.levels) == (0, BOTH), check.result.err
    first, second = (case.node(project.root) for case in cases)
    assert first != second
    assert check.hits(first) == {(SIGN, 4), (SIGN, 5), (SIGN, 6)}
    assert check.hits(second) == {(SIGN, 4), (SIGN, 5), (SIGN, 8)}


NESTED = """export function work(value: number): string {
  if (value > 0) {
    if (value > 9) {
      return "large";
    }
    return "small";
  }
  return "none";
}
"""
SPANS = """interface Pair {
  first: number;
  second: number;
}

export function work(pair: Pair): number {
  const sum =
    pair.first +
    pair.second;
  return (
    sum
  );
}
"""
SHORT = """export function work(name: string | undefined): string {
  const given = (
    name ||
    fallback()
  );
  return given;
}

function fallback(): string {
  return "member";
}
"""
LATER = """export function work(): () => number {
  const later = (): number => {
    return 1;
  };
  return later;
}
"""
SWITCH = """export function work(kind: string): number {
  switch (kind) {
    case "a":
      return 1;
    case "b":
      return 2;
    default:
      return 3;
  }
}
"""


@real_only
@pytest.mark.parametrize(
    ("source", "body", "lines"),
    [
        pytest.param(NESTED, 'expect(work(5)).toBe("small");', ({1, 2, 3, 6}, {4, 5, 7, 8, 9}), id="nested-arms"),
        pytest.param(
            "\ufeff" + NESTED.replace("\n", "\r\n"),
            'expect(work(5)).toBe("small");',
            ({1, 2, 3, 6}, {4, 5, 7, 8, 9}),
            id="byte-order-mark-and-crlf",
        ),
        pytest.param(
            SPANS,
            "expect(work({ first: 2, second: 3 })).toBe(5);",
            ({6, 7, 8, 9, 10, 11}, {1, 2, 3, 4, 5, 12, 13}),
            id="multiline-spans-below-a-type",
        ),
        pytest.param(
            SHORT, 'expect(work("Ada")).toBe("Ada");', ({1, 2, 3, 6}, {4, 5, 7, 8, 9, 10, 11}), id="short-circuit"
        ),
        pytest.param(LATER, 'expect(typeof work()).toBe("function");', ({1, 2, 5}, {3, 4, 6}), id="unrun-function"),
        pytest.param(SWITCH, 'expect(work("b")).toBe(2);', ({1, 2, 6}, {4, 7, 8, 9, 10}), id="switch"),
    ],
)
def test_a_case_owns_only_the_original_lines_it_ran(tmp_path, capsys, source, body, lines):
    ran, never = lines
    project = one_project(tmp_path, source, IMPORT, body, body)
    project.answers({FIRST: (SOURCE, min(ran), UNIT)})
    cases = one_cases((), ())
    project.script(*cases)
    check = project.check(capsys)
    # A line of a taken path can also hold an operator that the body does not check, so only the location matters here.
    assert check.result.code in {0, 1}, check.result.err
    for case in cases:
        hits = check.hits(case.node(project.root))
        assert {path for path, _ in hits} == {SOURCE}
        found = {line for _, line in hits}
        assert ran <= found
        assert not never & found


@real_only
def test_a_multiline_operator_is_challenged_at_its_own_line(tmp_path, capsys):
    body = "expect(work({ first: 2, second: 3 })).toBe(5);"
    project = one_project(tmp_path, SPANS, IMPORT, body, body)
    project.answers({FIRST: (SOURCE, 8, UNIT)})
    project.script(*one_cases((), ()))
    check = project.check(capsys)
    assert (check.result.code, check.result.levels) == (0, {FIRST: "evidenced"}), check.result.err
    assert check.outcomes(1) == {(FIRST, SOURCE, 8)}
    (request,) = check.changes
    assert request["mutation"] == {"path": SOURCE, "line": 8, "column": 16, "operator": "+", "replacement": "-"}


@real_only
def test_setup_teardown_load_time_and_helpers_supply_no_hits(tmp_path, capsys):
    source = (
        "export function prepare(): number {\n  return 1;\n}\n\n"
        "export const LOADED = prepare();\n\n"
        "export function work(): number {\n  return 2;\n}\n"
    )
    body = "expect(viaHelper()).toBe(2);"
    imports = (
        'import { prepare } from "../src/unit";\nimport { viaHelper } from "./helper";\n\n'
        "prepare();\nbeforeAll(() => { prepare(); });\nbeforeEach(() => { prepare(); });\n"
        "afterEach(() => { prepare(); });\nafterAll(() => { prepare(); });\n"
    )
    project = one_project(tmp_path, source, imports, body, body)
    helper = 'import { work } from "../src/unit";\n\nexport function viaHelper(): number {\n  return work();\n}\n'
    write(project.root, "tests/helper.ts", helper)
    project.answers({FIRST: (SOURCE, 8, UNIT)})
    cases = one_cases((7, 8), (7, 8))
    project.script(*cases)
    check = project.check(capsys)
    assert check.result.code == 0, check.result.err
    for case in cases:
        assert check.hits(case.node(project.root)) == {(SOURCE, 7), (SOURCE, 8)}
    assert set(check.judged(FIRST)) == {SOURCE}


INLINE = "export function work(goods: number): number {\n  return goods >= 50 ? 0 : 5;\n}\n"
INLINE_SITE = Site(SOURCE, 2, ">=")


def inline_cases(second_arm):
    """Each case takes one arm of the conditional on line 2. The arm numbers only need to differ."""
    first, second = one_cases((1, 2), (1, 2), sites=(INLINE_SITE,), kills=(INLINE_SITE,))
    return replace(first, excluded={SOURCE: ((1, 2),)}), replace(second, excluded={SOURCE: ((second_arm, 2),)})


def test_an_untaken_arm_on_a_measured_line_stops_the_check(tmp_path, capsys):
    project = one_project(tmp_path, INLINE, IMPORT, "expect(work(50)).toBe(0);", "expect(work(60)).toBe(0);")
    project.answers({FIRST: (SOURCE, 2, UNIT)})
    project.script(*inline_cases(1))
    check = project.check(capsys)
    stopped(check, 2, None)
    assert SOURCE in check.result.err


def test_the_cases_of_one_owner_can_cover_both_arms_of_a_line(tmp_path, capsys):
    check = inline_project(tmp_path).check(capsys)
    assert (check.result.code, check.result.levels) == (0, {FIRST: "evidenced"}), check.result.err


DONE = 'export function work(): string {\n  return "done";\n}\n'
IS_DONE = 'expect(work()).toBe("done");'


def done_project(folder):
    project = one_project(folder, DONE, IMPORT, IS_DONE, IS_DONE)
    project.answers({FIRST: (SOURCE, 2, UNIT)})
    project.script(*one_cases((1, 2), (1, 2)))
    return project


def test_code_without_an_eligible_operator_earns_no_detection(tmp_path, capsys):
    check = done_project(tmp_path).check(capsys)
    assert (check.result.code, check.result.levels) == (0, {FIRST: "judged"}), check.result.err
    assert not check.changes
    assert not check.proof.mutants


def test_a_failing_hook_leaves_the_required_case_unmet(tmp_path, capsys):
    project = done_project(tmp_path)
    project.edit(UNIT, "// [utest", 'beforeEach(() => { throw new Error("no fixture"); });\n\n// [utest')
    tagged, row = one_cases((1, 2), (1, 2))
    project.script(replace(tagged, hits={}, status="failed", phase="setup"), row)
    check = project.check(capsys)
    stopped(check, 1, None)
    assert places(check) == [(UNIT, 5)]
    assert "setup failed" in check.result.err


@pytest.mark.parametrize(
    ("old", "new"),
    [
        pytest.param('  ["the work is done", () => {', '  // ["the work is done", () => {', id="omitted-step"),
        pytest.param('["the work is done"', '["the work is finished"', id="other-text"),
    ],
)
def test_a_passing_wrapper_needs_each_rendered_step(tmp_path, capsys, old, new):
    project = done_project(tmp_path)
    project.edit(STEPS, old, new)
    tagged, row = one_cases((1, 2), (1, 2))
    if new.startswith("  //"):
        row = replace(row, hits={})
    project.script(tagged, replace(row, omit=("the work is done",)))
    check = project.check(capsys)
    stopped(check, 1, None)
    assert places(check) == [(FEATURE, 4)]


def test_a_second_claim_on_one_example_prevents_a_match(tmp_path, capsys):
    project = done_project(tmp_path)
    again = "tests/again.steps.test.ts"
    write(project.root, again, read(project.root, STEPS))
    tagged, row = one_cases((1, 2), (1, 2))
    project.script(tagged, row, replace(row, file=again))
    check = project.check(capsys)
    stopped(check, 1, None)
    assert places(check) == [(FEATURE, 4)]
    assert "no unique execution" in check.result.err


@pytest.mark.parametrize("form", ["test.each([1, 2])", "test.failing", "test.concurrent"])
def test_an_unsupported_required_form_stops_the_check(tmp_path, capsys, form):
    project = done_project(tmp_path)
    project.edit(UNIT, 'test("works"', f'{form}("works"')
    _, row = one_cases((1, 2), (1, 2))
    project.script(row)
    check = project.check(capsys)
    stopped(check, 2, None)
    assert UNIT in check.result.err


def test_a_source_that_does_not_parse_is_a_tool_error(tmp_path, capsys):
    project = done_project(tmp_path)
    write(project.root, SOURCE, "export function work( {\n")
    project.script(*one_cases((1,), (1,)), faults=() if REAL else (Fault("compile"),))
    check = project.check(capsys)
    stopped(check, 2, None)
    assert SOURCE in check.result.err


# Only the scripted node can finish a run without a usable result.
@pytest.mark.parametrize("kind", ["missing", "exit", "unreadable", "unrecognized", "versions"])
def test_an_unusable_original_result_is_a_tool_error(tmp_path, capsys, kind):
    project = done_project(tmp_path)
    previous = project.check(capsys).result.after
    assert previous is not None
    project.script(*one_cases((1, 2), (1, 2)), faults=(Fault(kind),))
    check = project.check(capsys)
    stopped(check, 2, previous)
    assert len(check.originals) == 1


@pytest.mark.parametrize("kind", ["binding", "versions", "aggregate", "location"])
def test_a_foreign_or_impossible_mutation_result_is_incomplete(tmp_path, capsys, kind):
    project = sign_project(tmp_path)
    previous = project.check(capsys).result.after
    assert previous is not None
    project.script(*SIGN_CASES, faults=(Fault(kind, "mutation"),))
    check = project.check(capsys)
    assert check.result.code == 2, check.result.err
    assert check.changes
    unsaved(check, previous)


@pytest.mark.parametrize(
    ("package", "version"), [("jest", "30.98.0"), ("jest-circus", "30.98.0"), ("@babel/core", "7.98.0")]
)
def test_other_installed_versions_need_a_new_campaign_but_keep_the_verdicts(tmp_path, capsys, package, version):
    project = sign_project(tmp_path)
    assert project.check(capsys).result.levels == BOTH
    # Bare manifests give the version, so the scripted node stands in for the changed packages.
    project.install({package: version})
    project.script(*SIGN_CASES, fake=True)
    assert project.lint(capsys).result.levels == {FIRST: "traced", SECOND: "traced"}
    repeat = project.check(capsys)
    assert (repeat.result.code, repeat.result.levels) == (0, BOTH), repeat.result.err
    assert not repeat.result.questions
    assert project.lint(capsys).result.levels == BOTH


LOOKUP = """const NAMES = ["none", "one"];

export function work(index: number): number {
  return NAMES[index - 1].length;
}
"""
BEFORE = Site(SOURCE, 4, "-")


def test_a_runtime_error_under_mutation_is_inconclusive(tmp_path, capsys):
    body = "expect(work(1)).toBe(4);"
    project = one_project(tmp_path, LOOKUP, IMPORT, body, body)
    project.answers({FIRST: (SOURCE, 4, UNIT)})
    crash = {"sites": (BEFORE,), "crashes": (BEFORE,), "context": {SOURCE: (1,)}}
    project.script(*one_cases((3, 4), (3, 4), **crash))
    check = project.check(capsys)
    assert len(check.changes) == 1
    # The change throws before any assertion runs, so the linked tests have not shown that they notice it.
    assert check.result.code == 2, check.result.err
    assert f"{SOURCE}:4" in check.result.err
    unsaved(check, None)


def test_an_assertion_under_the_same_mutation_is_a_detection(tmp_path, capsys):
    # The fallback has a line of its own, away from the operand that the original run takes.
    source = LOOKUP.replace(".length;", "?.length ??\n    0;")
    body = "expect(work(1)).toBe(4);"
    project = one_project(tmp_path, source, IMPORT, body, body)
    project.answers({FIRST: (SOURCE, 4, UNIT)})
    noticed = {"sites": (BEFORE,), "kills": (BEFORE,), "context": {SOURCE: (1,)}}
    project.script(*one_cases((3, 4), (3, 4), **noticed))
    check = project.check(capsys)
    assert (check.result.code, check.result.levels) == (0, {FIRST: "evidenced"}), check.result.err
    assert check.outcomes(1) == {(FIRST, SOURCE, 4)}


def observe(project, capsys, monkeypatch):
    """Run the supervisor's private check and return its facts, with each planned case beside its outcome."""
    monkeypatch.setenv("PATH", project.search_path())
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    monkeypatch.chdir(project.root)
    plan = cli.plan_check(project.root)
    capsys.readouterr()
    code = cli.observe_check("jest-observation-1")
    out, err = capsys.readouterr()
    facts = json.loads(out)
    assert err == ""
    assert facts["exit"] == code
    assert facts["plan"] == plan
    return facts, [(plan["cases"][row["case"]], row) for row in facts["outcomes"]]


def test_the_supervisor_observes_each_jest_case(tmp_path, capsys, monkeypatch):
    project = sign_project(tmp_path)
    facts, rows = observe(project, capsys, monkeypatch)
    assert facts["exit"] == 0
    assert len(rows) == len(facts["plan"]["cases"]) == 4
    assert {(row["node"], row["status"], row["hits"]) for _, row in rows} == {
        (case.node(project.root), "passed", 3) for case in SIGN_CASES
    }
    assert all(cli.matches_case_node(case, row["node"]) for case, row in rows)
    assert facts["mutations"] == {FIRST: "passed", SECOND: "passed"}
    assert len(facts["verdicts"]) == 4


def test_the_supervisor_observes_a_failed_branch_without_later_results(tmp_path, capsys, monkeypatch):
    project = sign_project(tmp_path)
    project.edit(SIGN, 'return "negative";', 'return "minus";')
    failed = (replace(NEGATIVE_CASE, status="failed"), replace(NEGATIVE_ROW, status="failed"))
    project.script(failed[0], POSITIVE_CASE, failed[1], POSITIVE_ROW)
    facts, rows = observe(project, capsys, monkeypatch)
    assert facts["exit"] == 1
    assert {(case["owner"], case["kind"]): row["status"] for case, row in rows} == {
        (FIRST, "utest"): "failed",
        (FIRST, "bdd"): "failed",
        (SECOND, "utest"): "passed",
        (SECOND, "bdd"): "passed",
    }
    assert not facts["mutations"]
    assert not facts["verdicts"]


def test_the_supervisor_observes_a_survivor_beside_other_detections(tmp_path, capsys, monkeypatch):
    facts, _ = observe(cart_project(tmp_path), capsys, monkeypatch)
    assert facts["exit"] == 1
    assert facts["mutations"] == {FIRST: "passed", SECOND: "failed", THIRD: "passed"}


def test_an_incomplete_owner_outranks_an_earlier_detection(tmp_path, capsys):
    """The first owner's change is detected before the run for the second owner gives no result."""
    project = cart_project(tmp_path)
    cases = project.cases
    previous = project.check(capsys)
    assert previous.result.code == 1, previous.result.err
    project.script(*cases, faults=(Fault("missing", at(Site(CART, 14, ">="))),))
    check = project.check(capsys)
    assert check.result.code == 2, check.result.err
    assert {request["mutation"]["line"] for request in check.changes} >= {9, 14}
    unsaved(check, previous.result.after)


def test_a_requested_real_toolchain_that_is_absent_fails(tmp_path, monkeypatch):
    monkeypatch.setenv("EARNEST_TEST_JEST_ROOT", str(tmp_path))
    with pytest.raises(pytest.fail.Exception, match=r"needs .*jest"):
        toolchain()


def test_a_project_without_installed_packages_stops_with_an_explanation(tmp_path, capsys):
    project = sign_project(tmp_path)
    (project.root / "node_modules").rename(tmp_path / "modules")
    check = project.check(capsys)
    stopped(check, 2, None)
    assert "jest" in check.result.err.casefold()
