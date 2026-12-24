"""Check disposable TypeScript projects through the CLI, with scripted observations or the real Jest packages.

Conditions that real tools never produce, such as a result of another run, keep the scripted `node` in both modes.
"""

from collections.abc import Callable
from dataclasses import replace

from pytest_bdd import given, scenarios, then, when

from tests.bdd_support import pair
from tests.jest_support import (
    BELOW_THREE,
    BELOW_ZERO,
    CART,
    CART_CASES,
    CHANGES,
    IMPORT_HELPER,
    IMPORT_SIGN,
    JEST_TEST,
    LIMIT,
    LIMIT_SOURCE,
    NEGATIVE,
    NEGATIVE_CASE,
    NEGATIVE_ROW,
    NEGATIVE_STEPS,
    POSITIVE,
    POSITIVE_CASE,
    POSITIVE_ROW,
    POSITIVE_STEPS,
    PYTHON_TEST,
    RETRY,
    RETRY_SOURCE,
    SHIPPING_CASE,
    SIGN,
    SIGN_CASES,
    SIGN_CONTEXT,
    SIGN_FEATURE,
    SIGN_REQUIREMENTS,
    SIGN_SOURCE,
    SIGN_STEPS,
    SIGN_TEST,
    SUM,
    THRESHOLD,
    UNIT,
    Case,
    Check,
    Fault,
    JestProject,
    Site,
    at,
    cart_project,
    file_only,
    heading,
    jest_case,
    jest_test,
    one_cases,
    one_project,
    python_test,
    requirement,
    short_timeout,
    sign_project,
    stopped,
    unsaved,
)
from tests.sarif import located, read, write
from tests.spec_text import SPEC, spec


scenarios("jest_coverage.feature")

FIRST, SECOND, THIRD = "shop-req-1", "shop-req-2", "shop-req-3"


def errors(check: Check) -> list[tuple[str, tuple[str, int], str]]:
    """Return each error's rule, file and line, and message."""
    return [
        (row["ruleId"], located(row), row["message"]["text"]) for row in check.result.results if row["level"] == "error"
    ]


def failing(check: Check) -> list[tuple[str, tuple[str, int]]]:
    """Return the owner and location of each finding, which must all be errors of the mutation check."""
    found = check.result.results
    assert {row["ruleId"] for row in found} <= {"earnest/evidence-failed"}, check.result.err
    return [(obs["subject"], located(row)) for row in found for obs in row["properties"]["observations"]]


def passed(check: Check, levels: dict[str, str]) -> bytes:
    """Require a completed, saved check with these levels, and return its assessment."""
    assert check.result.code == 0, check.result.err
    assert check.result.levels == levels
    assert check.writes == 1
    assert check.result.after is not None
    return check.result.after


def incomplete(check: Check, previous: bytes) -> None:
    """The campaign started but gave no verdict: exit 2, an explanation, no report and the earlier assessment."""
    assert check.result.code == 2, check.result.err
    assert check.result.mutations == 1
    assert "incomplete" in check.result.err
    assert not check.result.out
    unsaved(check, previous)


# earnest-scn-132


@given(
    "the repo maintainer tests the cart total and shipping while another requirement tests exactly 50",
    target_fixture="project",
)
def cart(tmp_path):
    return cart_project(tmp_path)


@when(
    "the CI pipeline checks the cart with its addition and its threshold changed in separate runs",
    target_fixture="checked",
)
def cart_checked(project, capsys):
    return project.check(capsys)


@then("the total test detects the first change and only the other requirement detects the threshold change")
def cart_detections(project, checked):
    assert checked.outcomes(1) == {(FIRST, CART, 9), (SECOND, CART, 14), (THIRD, CART, 14)}
    tests = {"total": (SUM, 9), "shipping": (THRESHOLD, 14), "threshold": (THRESHOLD, 14)}
    runs = {}
    for request in checked.changes:
        (owner,) = [name for name in tests if f"tests/{name}.test.ts" in request["tests"]]
        assert owner not in runs, "each owner challenges its only operator once"
        runs[owner] = request["mutation"]
        # Two cases per owner: its tagged test and its scenario, and never another owner's.
        assert len(request["selected"]) == 2, request["selected"]
    for name, (site, line) in tests.items():
        assert runs[name] == {
            "path": CART,
            "line": line,
            "column": site.column(project.root),
            "operator": site.operator,
            "replacement": CHANGES[site.operator],
        }


@then("the check exits 1 with a single error, for shipping's own tests at line 14 of the cart")
def cart_own_tests(checked):
    assert checked.result.code == 1, checked.result.err
    assert failing(checked) == [(SECOND, (CART, 14))]
    assert "its own linked tests catch none of the 1 mutants" in checked.result.results[0]["message"]["text"]
    assert not checked.outcomes(0)  # the threshold test of the other requirement detects the change


@then("only shipping stays judged while the other two requirements are evidenced")
def cart_levels(checked):
    assert checked.result.levels == {FIRST: "evidenced", SECOND: "judged", THIRD: "evidenced"}


@then("adding 50 to the shipping test makes the repeat exit 0 with all three evidenced")
def cart_repaired(project, capsys):
    project.edit(
        "tests/shipping.test.ts",
        "  expect(shipping(40)).toBe(5);\n",
        "  expect(shipping(40)).toBe(5);\n  expect(shipping(50)).toBe(0);\n",
    )
    project.script(replace(SHIPPING_CASE, kills=(THRESHOLD,)), *CART_CASES)
    repeat = project.check(capsys)
    passed(repeat, {FIRST: "evidenced", SECOND: "evidenced", THIRD: "evidenced"})
    assert (SECOND, CART, 14) in repeat.outcomes(1)
    assert not repeat.outcomes(0)


# earnest-scn-133

DUE = "src/due.ts"
DUE_SOURCE = """export function due(goods: number): number {
  if (goods >= 50) {
    return goods;
  }
  return goods + 5;
}
"""
AT_FIFTY, DELIVERY = Site(DUE, 2, ">="), Site(DUE, 5, "+")


@given("the repo maintainer has a passing Jest baseline and a saved assessment", target_fixture="project")
def due_project(tmp_path, capsys):
    project = JestProject(tmp_path)
    project.write(
        {
            SPEC: spec(requirement(1, "Due", "The shop SHALL add 5 for delivery below 50.")),
            DUE: DUE_SOURCE,
            "tests/due.test.ts": 'import { due } from "../src/due";\n\n// [utest->shop-req-1]\n'
            'test("adds the delivery", () => {\n  expect(due(50)).toBe(50);\n  expect(due(40)).toBe(45);\n});\n',
            "tests/due.feature": "Feature: Due\n\n  @shop-scn-1\n  Scenario: Due works\n    Then goods of 60 cost 60\n",
            "tests/due.steps.test.ts": 'import { due } from "../src/due";\n\n'
            'earnestScenario("tests/due.feature", "shop-scn-1", 4, [\n'
            '  ["goods of 60 cost 60", () => { expect(due(60)).toBe(60); }],\n]);\n',
        }
    )
    project.answers({FIRST: (DUE, 2, "tests/due.test.ts")})
    project.script(*due_cases())
    checked = project.check(capsys)
    passed(checked, {FIRST: "evidenced"})
    assert checked.outcomes(1) == {(FIRST, DUE, 2), (FIRST, DUE, 5)}
    return project


def due_cases() -> tuple[Case, Case]:
    both = (AT_FIFTY, DELIVERY)
    return (
        Case("tests/due.test.ts", 'test("adds the delivery"', {DUE: (1, 2, 3, 5)}, both, both),
        Case(
            "tests/due.steps.test.ts",
            'earnestScenario("tests/due.feature", "shop-scn-1", 4',
            {DUE: (1, 2, 3)},
            (AT_FIFTY,),
            (AT_FIFTY,),
            scenario="shop-scn-1",
            feature="tests/due.feature",
            example=4,
        ),
    )


def spoiled_campaigns(project, capsys, *kinds):
    """Detect the threshold change and spoil only the run of the delivery change, which no real tool does on request."""
    attempts = {}
    for kind in kinds:
        project.script(*due_cases(), faults=(Fault(kind, at(DELIVERY)),))
        with short_timeout():
            attempts[kind] = project.check(capsys)
    return attempts


@when(
    "one mutation is detected while the second fails to compile, times out or has a runner error",
    target_fixture="attempts",
)
def broken_campaigns(project, capsys):
    return spoiled_campaigns(project, capsys, "compile", "timeout", "exit")


@when("the second mutation has a missing, ignored, unrecognized or unreadable result", target_fixture="attempts")
def unusable_results(project, capsys):
    return spoiled_campaigns(project, capsys, "missing", "omitted", "skipped", "unrecognized", "unreadable")


@then("each attempt explains the incomplete campaign, exits 2 and preserves the assessment")
def campaign_incomplete(attempts):
    for kind, attempt in attempts.items():
        assert [request["mutation"]["operator"] for request in attempt.changes] == [">=", "+"], kind
        assert attempt.result.before is not None
        incomplete(attempt, attempt.result.before)


# earnest-scn-134


@given("the repo maintainer links passing Python and TypeScript tests to one requirement", target_fixture="mixed")
def one_owner(tmp_path) -> Callable[..., JestProject]:
    """Return a builder of the project, with the strength of the test of each language."""

    def build(name: str, python: str = "strong", jest: str = "strong") -> JestProject:
        project = JestProject(tmp_path / name)
        project.write(
            {
                SPEC: spec(requirement(1, "Retry", "The shop SHALL allow a count below 3.")),
                "pytest.ini": "[pytest]\npythonpath = src\n",
                "src/pkg/__init__.py": "",
                LIMIT: LIMIT_SOURCE,
                RETRY: RETRY_SOURCE,
                PYTHON_TEST: python_test(1, python),
                JEST_TEST: jest_test(1, jest),
            }
        )
        weak = "assert allowed(2) in (True, False)"
        pair(project.root, "shop-scn-1", "Retry works", imports="from pkg.limit import allowed", assertion=weak)
        project.answers({FIRST: (LIMIT, 2, PYTHON_TEST)})
        project.script(jest_case(jest))
        return project

    return build


@when(
    "the CI pipeline checks it with a surviving mutation in each language in turn",
    target_fixture="missed",
)
def weak_languages(mixed, capsys):
    return {
        LIMIT: (RETRY, mixed("weak-python", python="weak").check(capsys)),
        RETRY: (LIMIT, mixed("weak-jest", jest="weak").check(capsys)),
    }


@then("either survivor exits 1 at its original location without detection credit")
def language_survivors(missed):
    for path, (other, check) in missed.items():
        assert check.result.code == 1, check.result.err
        assert failing(check) == [(FIRST, (path, 2))]
        assert (FIRST, path, 2) in check.outcomes(0)
        # The detection in the other language does not excuse the miss.
        assert (FIRST, other, 2) in check.outcomes(1)
        assert (FIRST, other, 2) not in check.outcomes(0)
        assert check.result.levels == {FIRST: "judged"}


@when("the TypeScript campaign is omitted after a Python detection", target_fixture="omitted")
def omitted_campaign(mixed, capsys):
    project = mixed("complete")
    complete = project.check(capsys)
    # A finished process that leaves no result for the only TypeScript change exists only as a scripted outcome.
    project.script(jest_case(), faults=(Fault("missing", at(BELOW_THREE)),))
    return complete, project.check(capsys)


@then("the check exits 2 and preserves the assessment")
def omission_stops(omitted):
    complete, attempt = omitted
    assert any("_mutmut.py" in part for program in attempt.programs for part in program), "the Python campaign runs"
    incomplete(attempt, complete.result.after)


@then("the requirement is evidenced with exit 0 when both campaigns detect every change")
def both_languages(omitted):
    complete, _ = omitted
    passed(complete, {FIRST: "evidenced"})
    assert {(FIRST, LIMIT, 2), (FIRST, RETRY, 2)} == complete.outcomes(1)
    assert not complete.outcomes(0)


# earnest-scn-135

FIRST_BINDING, SECOND_BINDING = "tests/negative.steps.test.ts", "tests/positive.steps.test.ts"


@given(
    "the coding agent has completed a TypeScript check with detection evidence for two requirements",
    target_fixture="project",
)
def separate_bindings(tmp_path, capsys):
    project = sign_project(tmp_path)
    (project.root / SIGN_STEPS).unlink()
    project.write(
        {
            FIRST_BINDING: f"{IMPORT_SIGN}\n{NEGATIVE_STEPS}",
            SECOND_BINDING: f"{IMPORT_SIGN}\n{POSITIVE_STEPS}",
        }
    )
    rows = (replace(NEGATIVE_ROW, file=FIRST_BINDING), replace(POSITIVE_ROW, file=SECOND_BINDING))
    project.script(NEGATIVE_CASE, POSITIVE_CASE, *rows)
    checked = project.check(capsys)
    return project, passed(checked, {FIRST: "evidenced", SECOND: "evidenced"})


@when("the coding agent edits only the first feature binding and runs earnest lint", target_fixture="linted")
def binding_edited(project, capsys):
    disposable, _ = project
    unedited = disposable.lint(capsys)
    assert unedited.result.levels == {FIRST: "evidenced", SECOND: "evidenced"}
    disposable.edit(FIRST_BINDING, "expect(sign(-1))", "expect(sign(-2))")
    return disposable.lint(capsys)


@then("both requirements lose their detection credit")
def both_stale(linted):
    assert linted.result.code == 0, linted.result.err
    assert linted.result.levels == {FIRST: "traced", SECOND: "traced"}


@then("lint runs neither tests nor a judge and leaves the assessment unchanged")
def lint_reads_files(project, linted):
    file_only(linted, project[1])


# earnest-scn-136 and earnest-scn-138

BOTH_BRANCHES = 'test("labels numbers"'


def two_languages(folder) -> JestProject:
    """Give Python the first requirement and TypeScript the second, with nothing in common."""
    project = JestProject(folder)
    project.write(
        {
            SPEC: spec(
                requirement(1, "Limit", "The shop SHALL allow a count below 3."),
                requirement(2, "Positive", "The shop SHALL label a number by its sign."),
            ),
            "pytest.ini": "[pytest]\npythonpath = src\n",
            "src/pkg/__init__.py": "",
            LIMIT: LIMIT_SOURCE,
            PYTHON_TEST: python_test(1),
            SIGN: SIGN_SOURCE,
            SIGN_TEST: f"{IMPORT_SIGN}\n// [utest->shop-req-2]\n{BOTH_BRANCHES}, () => {{\n"
            '  expect(sign(-1)).toBe("negative");\n  expect(sign(1)).toBe("positive");\n});\n',
            SIGN_FEATURE: "Feature: Signs\n\n\n\n\n\n  @shop-scn-2\n  Scenario: Positive works\n"
            "    Then a positive number is labelled\n",
            SIGN_STEPS: f"{IMPORT_SIGN}\n{POSITIVE_STEPS}",
        }
    )
    pair(
        project.root,
        "shop-scn-1",
        "Limit works",
        imports="from pkg.limit import allowed",
        assertion="assert allowed(2) is True",
    )
    project.answers({FIRST: (LIMIT, 2, PYTHON_TEST), SECOND: (SIGN, 5, SIGN_TEST)})
    project.script(*language_cases())
    return project


def language_cases(*, broken: bool = False) -> tuple[Case, Case]:
    # The first assertion fails on the broken branch, so the second one never reaches the other branch.
    hits = {SIGN: (4, 5, 6) if broken else (4, 5, 6, 8)}
    tagged = Case(SIGN_TEST, BOTH_BRANCHES, hits, (BELOW_ZERO,), (BELOW_ZERO,), context=SIGN_CONTEXT)
    return replace(tagged, status="failed") if broken else tagged, POSITIVE_ROW


@given(
    "the repo maintainer has independent Python and TypeScript requirements with detection credit",
    target_fixture="project",
)
def credited_languages(tmp_path, capsys):
    project = two_languages(tmp_path)
    return project, passed(project.check(capsys), {FIRST: "evidenced", SECOND: "evidenced"})


@when(
    "the maintainer runs earnest lint after changing the installed Jest or transformer version",
    target_fixture="linted",
)
def tools_changed(project, capsys):
    disposable, _ = project
    checks = {}
    # Each version keeps the supported major, so only the difference from the recorded one can matter.
    for package, version in {"jest": "30.98.0", "babel-jest": "30.98.0", "@babel/preset-typescript": "7.98.0"}.items():
        disposable.install({package: version})
        checks[package] = disposable.lint(capsys)
        disposable.restore()
        unchanged = disposable.lint(capsys)
        assert unchanged.result.levels == {FIRST: "evidenced", SECOND: "evidenced"}, package
    return checks


@then("only the TypeScript requirement loses detection credit")
def typescript_stale(linted):
    for package, check in linted.items():
        assert check.result.code == 0, (package, check.result.err)
        assert check.result.levels == {FIRST: "evidenced", SECOND: "traced"}, package


@then("lint calls neither runner nor Node and leaves the assessment unchanged")
def lint_starts_nothing(project, linted):
    for check in linted.values():
        file_only(check, project[1])


@given(
    "the coding agent has passing pytest tests and a TypeScript branch checked by a required Jest assertion",
    target_fixture="build",
)
def branch_checked(tmp_path):
    return lambda name: two_languages(tmp_path / name)


@when("the coding agent breaks that branch and checks it with and without a saved assessment", target_fixture="broken")
def branch_broken(build, capsys):
    attempts = []
    for name in ("cold", "warm"):
        project = build(name)
        previous = None
        if name == "warm":
            previous = passed(project.check(capsys), {FIRST: "evidenced", SECOND: "evidenced"})
        project.edit(SIGN, 'return "negative";', 'return "minus";')
        project.script(*language_cases(broken=True))
        attempts.append((project.node(BOTH_BRANCHES), previous, project.check(capsys)))
    return attempts


@then("each check identifies the failed case at its link, exits 1 and leaves the assessment unchanged")
def failure_at_link(broken):
    for node, previous, check in broken:
        assert check.result.code == 1, check.result.err
        ((rule, place, message),) = errors(check)
        assert (rule, place) == ("earnest/evidence-failed", (SIGN_TEST, 3))
        assert node in message
        assert not any(phase.outcome != "passed" for phase in check.measured.phases if phase.node != node)
        unsaved(check, previous)


@then("neither attempt judges, reuses verdicts, runs mutations or awards credit")
def failure_stops(broken):
    for _, previous, check in broken:
        stopped(check, 1, previous)
        assert len(check.originals) == 1


# earnest-scn-137


@given(
    "the repo maintainer links two Jest cases and matching feature scenarios to opposite branches through a helper",
    target_fixture="project",
)
def opposite_branches(tmp_path):
    return sign_project(tmp_path / "declared")


@when("the CI pipeline runs earnest check twice without edits or overrides", target_fixture="twice")
def checked_twice(project, capsys):
    return project.check(capsys), project.check(capsys)


def own_branches(project: JestProject, check: Check) -> None:
    """Each tagged test and each scenario runs the shared lines and one branch of the original file."""
    for case, branch in ((NEGATIVE_CASE, 6), (POSITIVE_CASE, 8), (NEGATIVE_ROW, 6), (POSITIVE_ROW, 8)):
        assert check.hits(case.node(project.root)) == {(SIGN, 4), (SIGN, 5), (SIGN, branch)}, case.call


@then("both checks exit 0 and measure lines 4 and 5 for both tests with 6 for one and 8 for the other")
def shared_lines(project, twice):
    for check in twice:
        passed(check, {FIRST: "evidenced", SECOND: "evidenced"})
        assert not check.result.results
        assert len(check.originals) == 1
        own_branches(project, check)


@then("both judged regions hold the shared declaration and only their own branch of the original file")
def judged_regions(twice):
    first, _ = twice
    for subject, own, other in ((FIRST, 6, 8), (SECOND, 8, 6)):
        regions = first.judged(subject)
        assert set(regions) == {SIGN}, "neither the helper nor generated code is judged"
        assert {2, 4, 5, own} <= regions[SIGN]
        assert other not in regions[SIGN]
        assert max(regions[SIGN]) <= len(SIGN_SOURCE.splitlines())


@then("the first check asks four questions and the second none, with four observations in each report")
def questions_reused(twice):
    first, second = twice
    expected = [(subject, kind) for subject in (FIRST, SECOND) for kind in ("implemented", "tested")]
    assert sorted((q.subject, q.kind) for q in first.result.questions) == expected
    assert second.result.questions == []
    for check in twice:
        assert sorted((row["subject"], row["question"]) for row in check.result.observations) == expected


@then("reversing the execution order preserves each case's original lines")
def reversed_order(tmp_path, capsys):
    project = sign_project(tmp_path / "reversed", reverse=True)
    tests, steps = read(project.root, SIGN_TEST), read(project.root, SIGN_STEPS)
    assert tests.index("a positive number") < tests.index("a negative number")
    assert steps.index("shop-scn-2") < steps.index("shop-scn-1")
    check = project.check(capsys)
    passed(check, {FIRST: "evidenced", SECOND: "evidenced"})
    own_branches(project, check)
    order = list(dict.fromkeys(phase.node for phase in check.measured.phases))
    assert order.index(POSITIVE_CASE.node(project.root)) < order.index(NEGATIVE_CASE.node(project.root))


# earnest-scn-139

OPTIONAL = """test.skip("labels a fraction", () => {
  expect(labelled(0.5)).toBe("label: positive");
});
"""
OPTIONAL_CASE = Case(SIGN_TEST, 'test.skip("labels a fraction"', {}, status="skipped")
REQUIRED_CALL = 'test("labels a positive number"'


@given(
    "the repo maintainer links two Jest cases and leaves an unrelated optional case skipped", target_fixture="project"
)
def optional_skip(tmp_path, capsys):
    project = sign_project(tmp_path)
    restore_required(project)
    return project, passed(project.check(capsys), {FIRST: "evidenced", SECOND: "evidenced"})


def restore_required(project: JestProject) -> None:
    project.write({SIGN_TEST: f"{IMPORT_HELPER}\n{OPTIONAL}\n{NEGATIVE}\n{POSITIVE}"})
    project.script(OPTIONAL_CASE, *SIGN_CASES)


@when("the CI pipeline checks a required execution that is skipped, deselected or omitted", target_fixture="unmet")
def required_absent(project, capsys):
    disposable, _ = project
    attempts = {}

    restore_required(disposable)
    disposable.edit(SIGN_TEST, REQUIRED_CALL, 'test.skip("labels a positive number"')
    skipped = replace(POSITIVE_CASE, call='test.skip("labels a positive number"', hits={}, sites=(), status="skipped")
    skipped = replace(skipped, context={})
    disposable.script(OPTIONAL_CASE, NEGATIVE_CASE, skipped, NEGATIVE_ROW, POSITIVE_ROW)
    attempts["skipped"] = disposable.check(capsys)

    # Focusing the sibling makes Jest deselect every other case of the file.
    restore_required(disposable)
    disposable.edit(SIGN_TEST, 'test("labels a negative number"', 'test.only("labels a negative number"')
    focused = replace(NEGATIVE_CASE, call='test.only("labels a negative number"')
    left_out = replace(skipped, call=REQUIRED_CALL)
    disposable.script(OPTIONAL_CASE, focused, left_out, NEGATIVE_ROW, POSITIVE_ROW)
    attempts["deselected"] = disposable.check(capsys)

    # The declaration stays in the file, but its registration never runs.
    restore_required(disposable)
    disposable.edit(SIGN_TEST, REQUIRED_CALL, f"if (process.env.SHOP_FRACTIONS) {REQUIRED_CALL}")
    disposable.script(OPTIONAL_CASE, NEGATIVE_CASE, NEGATIVE_ROW, POSITIVE_ROW)
    attempts["omitted"] = disposable.check(capsys)
    return attempts


@then("each attempt identifies the unmet case and exits 1 before judgement, reuse or mutation")
def required_unmet(project, unmet):
    tag = next(
        number for number, line in enumerate(read(project[0].root, SIGN_TEST).splitlines(), 1) if "shop-req-2" in line
    )
    for mode, check in unmet.items():
        assert check.result.code == 1, (mode, check.result.err)
        ((rule, place, message),) = errors(check)
        assert (rule, place) == ("earnest/evidence-failed", (SIGN_TEST, tag)), mode
        assert SIGN_TEST in message, mode


@then("each attempt preserves the assessment")
def required_stops(project, unmet):
    for check in unmet.values():
        stopped(check, 1, project[1])


@then("restoring both required executions allows the optional skip")
def optional_allowed(project, capsys):
    disposable, _ = project
    restore_required(disposable)
    passed(disposable.check(capsys), {FIRST: "evidenced", SECOND: "evidenced"})


# earnest-scn-140

OUTLINE = """Feature: Signs

  @shop-scn-1
  Scenario Outline: Negative works
    Given the number <value>
    Then its label is <label>

    Examples:
      | value | label    |
      | -1    | negative |
      | 1     | positive |
"""
OUTLINE_STEPS = """import { sign } from "../src/sign";

let label = "";

earnestScenario("tests/sign.feature", "shop-scn-1", 10, [
  ["the number -1", () => { label = sign(-1); }],
  ["its label is negative", () => { expect(label).toBe("negative"); }],
]);

earnestScenario("tests/sign.feature", "shop-scn-1", 11, [
  ["the number 1", () => { label = sign(1); }],
  ["its label is positive", () => { expect(label).toBe("positive"); }],
]);
"""
LEFT_OUT = '  ["its label is positive", () => { expect(label).toBe("positive"); }],\n'
EXAMPLES = tuple(
    replace(NEGATIVE_ROW, call=f'earnestScenario("tests/sign.feature", "shop-scn-1", {line}', example=line)
    for line in (10, 11)
)
EXAMPLE_CASES = (EXAMPLES[0], replace(EXAMPLES[1], hits={SIGN: (4, 5, 8)}))


@given("the repo maintainer binds a feature with two examples to TypeScript steps", target_fixture="project")
def outline(tmp_path):
    project = sign_project(tmp_path)
    project.write(
        {
            SPEC: spec(SIGN_REQUIREMENTS[0]),
            SIGN_FEATURE: OUTLINE,
            SIGN_STEPS: OUTLINE_STEPS,
            SIGN_TEST: f"{IMPORT_HELPER}\n{NEGATIVE}",
        }
    )
    project.answers({FIRST: (SIGN, 5, SIGN_TEST)})
    project.script(NEGATIVE_CASE, *EXAMPLE_CASES)
    return project


@when("the CI pipeline checks both examples", target_fixture="complete")
def examples_checked(project, capsys):
    return project.check(capsys)


@then("each example is measured against its own production lines")
def example_lines(project, complete):
    passed(complete, {FIRST: "evidenced"})
    for case, branch in zip(EXAMPLE_CASES, (6, 8), strict=True):
        assert complete.hits(case.node(project.root)) == {(SIGN, 4), (SIGN, 5), (SIGN, branch)}
    assert {4, 5, 6, 8} <= complete.judged(FIRST)[SIGN]


@when("a rendered step is left out of a passing wrapper", target_fixture="unfinished")
def step_left_out(project, capsys):
    project.edit(SIGN_STEPS, LEFT_OUT, "")
    project.script(NEGATIVE_CASE, EXAMPLE_CASES[0], replace(EXAMPLE_CASES[1], omit=("its label is positive",)))
    return project.check(capsys)


@then("the repeat identifies the unmet example and exits 1 before judgement, reuse or mutation")
def example_unmet(unfinished):
    assert unfinished.result.code == 1, unfinished.result.err
    ((rule, place, message),) = errors(unfinished)
    assert (rule, place) == ("earnest/evidence-failed", (SIGN_FEATURE, 11))
    assert "shop-scn-1" in message


@then("the assessment of the first run is preserved")
def example_stops(complete, unfinished):
    stopped(unfinished, 1, complete.result.after)


# earnest-scn-141


@given(
    "the coding agent has a passing Jest case with no production hits and a sibling that reaches production",
    target_fixture="project",
)
def empty_case(tmp_path, capsys):
    project = sign_project(tmp_path)
    previous = passed(project.check(capsys), {FIRST: "evidenced", SECOND: "evidenced"})
    project.edit(SIGN_TEST, "expect(labelled(-1))", 'expect("label: negative")')
    empty = replace(NEGATIVE_CASE, hits={}, sites=(), kills=(), context={})
    return project, (empty, *SIGN_CASES[1:]), previous


@when(
    "the coding agent checks it and repeats with only suite totals or with a result from another run",
    target_fixture="attempts",
)
def without_measurement(project, capsys):
    disposable, cases, _ = project
    disposable.script(*cases)
    attempts = {"empty": disposable.check(capsys)}
    # The real bridge always binds its cases to the request, so only the scripted node can give these results.
    for kind in ("aggregate", "binding"):
        disposable.script(*cases, faults=(Fault(kind),))
        attempts[kind] = disposable.check(capsys)
    return attempts


@then("the empty case gets a gap at its requirement with exit 1")
def empty_gap(project, attempts):
    disposable, _, _ = project
    check = attempts["empty"]
    assert check.result.code == 1, check.result.err
    ((rule, place, message),) = errors(check)
    assert (rule, place) == ("earnest/gap", heading(1))
    assert NEGATIVE_CASE.node(disposable.root) in message
    assert check.hits(NEGATIVE_CASE.node(disposable.root)) == set()
    assert check.hits(POSITIVE_CASE.node(disposable.root)) == {(SIGN, 4), (SIGN, 5), (SIGN, 8)}


@then("the other attempts report unavailable measurements with exit 2")
def measurement_unavailable(attempts):
    for kind in ("aggregate", "binding"):
        assert attempts[kind].result.code == 2, (kind, attempts[kind].result.err)
        assert attempts[kind].result.err.startswith("earnest: "), kind
        assert "jest" in attempts[kind].result.err.casefold(), kind


@then("each check stops before judgement, reuse and mutation and leaves the assessment unchanged")
def measurement_stops(project, attempts):
    for kind, check in attempts.items():
        assert len(check.originals) == 1, kind
        stopped(check, 1 if kind == "empty" else 2, project[2])


# earnest-scn-142


@given("the CI pipeline has a TypeScript project with a saved assessment", target_fixture="project")
def saved_project(tmp_path, capsys):
    project = sign_project(tmp_path)
    return project, passed(project.check(capsys), {FIRST: "evidenced", SECOND: "evidenced"})


@when(
    "the pipeline runs earnest check without Node or without the required Jest tools",
    target_fixture="attempts",
)
def without_tools(project, capsys, tmp_path):
    disposable, _ = project
    empty = tmp_path / "no-tools"
    empty.mkdir()
    disposable.path = str(empty)
    attempts = {"node": (disposable.check(capsys), disposable.lint(capsys))}
    disposable.path = None
    for package in ("jest", "babel-jest", "@babel/preset-typescript"):
        disposable.install({package: None})
        attempts[package] = disposable.check(capsys), disposable.lint(capsys)
        disposable.restore()
    return attempts


@then(
    "each check identifies the missing tool, exits 2 before judgement, reuse or mutation and preserves the assessment"
)
def tool_named(project, attempts):
    for tool, (check, _) in attempts.items():
        assert tool in check.result.err.casefold(), check.result.err
        stopped(check, 2, project[1])


@then("earnest lint still checks links without running tools")
def links_checked(project, attempts, capsys, tmp_path):
    disposable, previous = project
    for tool, (_, linted) in attempts.items():
        assert linted.result.code == 0, (tool, linted.result.err)
        assert set(linted.result.levels) == {FIRST, SECOND}
        assert "untraced" not in linted.result.levels.values(), tool
        file_only(linted, previous)
    disposable.path = str(tmp_path / "no-tools")
    disposable.edit(SIGN_TEST, "// [utest->shop-req-2]\n", "")
    unlinked = disposable.lint(capsys)
    assert unlinked.result.code == 1
    assert [(rule, place) for rule, place, _ in errors(unlinked)] == [("earnest/gap", heading(2))]
    file_only(unlinked, previous)


# earnest-scn-143

LOOPED = """// [utest->shop-req-1]
for (const value of [-1, -2]) {
  test("labels a negative number", () => {
    expect(labelled(value)).toBe("label: negative");
  });
}
"""


@given("the repo maintainer needs current Jest evidence for a tagged case", target_fixture="project")
def tagged_case(tmp_path, capsys):
    project = sign_project(tmp_path)
    return project, passed(project.check(capsys), {FIRST: "evidenced", SECOND: "evidenced"})


@when(
    "the CI pipeline checks conflicting registrations or a transform that cannot identify original source",
    target_fixture="attempts",
)
def unresolvable(project, capsys):
    disposable, _ = project
    # Real Babel output always maps back to the file, so only the scripted node reports an impossible line.
    disposable.script(*SIGN_CASES, faults=(Fault("location"),))
    impossible = disposable.check(capsys)
    disposable.edit(SIGN_TEST, NEGATIVE, LOOPED)
    repeated = tuple(replace(NEGATIVE_CASE, ordinal=ordinal) for ordinal in (1, 2))
    disposable.script(*repeated, *SIGN_CASES[1:])
    return {SIGN: impossible, SIGN_TEST: disposable.check(capsys)}


@then("each check explains the ambiguous case or source, exits 2 and preserves the assessment")
def location_explained(project, attempts):
    for source, check in attempts.items():
        assert check.result.code == 2, (source, check.result.err)
        assert source in check.result.err
        unsaved(check, project[1])


@then("neither attempt judges, reuses verdicts or runs mutations")
def location_stops(project, attempts):
    for check in attempts.values():
        assert len(check.originals) == 1
        stopped(check, 2, project[1])


# earnest-scn-383

FIT_SOURCE = "export function fit(value: number): number {\n  return value + 1;\n}\n"
FIT_IMPORT = 'import { fit } from "../src/unit";\n'
FIT_SITE = Site("src/unit.ts", 2, "+")
FIT_HELPER = "\nfunction two() {\n  return fit(1);\n}\n"


@given(
    "the coding agent has a passing Jest case below a tag, in a file that also calls an imported function fit",
    target_fixture="project",
)
def own_fit(tmp_path):
    project = one_project(tmp_path, FIT_SOURCE, FIT_IMPORT, "expect(two()).toBe(2);", "expect(fit(1)).toBe(2);")
    write(project.root, UNIT, read(project.root, UNIT) + FIT_HELPER)
    project.answers({FIRST: ("src/unit.ts", 2, UNIT)})
    return project


@when("the coding agent runs earnest check, and again without the import", target_fixture="checks")
def with_and_without_the_import(project, capsys):
    cases = one_cases((1, 2), (1, 2), sites=(FIT_SITE,), kills=(FIT_SITE,))
    project.script(*cases)
    first = project.check(capsys)
    project.edit(UNIT, FIT_IMPORT, "")
    project.script(*cases, fake=True)  # Jest itself would fail at the `fit` in the test
    return first, project.check(capsys)


@then("the first check requires no case for the fit call and exits 0")
def own_fit_is_no_case(checks):
    passed(checks[0], {FIRST: "evidenced"})


@then("the second check names the fit call as a required case without a result and exits 1")
def jests_fit_is_a_case(checks):
    ((rule, place, message),) = errors(checks[1])
    assert checks[1].result.code == 1
    assert (rule, place) == ("earnest/evidence-failed", (UNIT, 2))
    assert f"required test {UNIT}::8:10: missing result" in message
