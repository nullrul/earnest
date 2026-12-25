"""Jest cases pass the same gate, regions, campaigns and keys as pytest cases, and change nothing for Python."""

import json
import re
from copy import deepcopy
from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import patch

import pytest

from earnest import adapters, cli, coverage, evidence, jest_runner, judge, reporter, specs, structural
from earnest.index import Declaration, Id, build_index
from tests.judge_support import answer
from tests.open_changes_support import invoke
from tests.sarif import located, write
from tests.spec_text import HEAD, requirement
from tests.unit.test_jest_runner import BELOW, SIGN, SPEC, VERSIONS, Node, case, failure, install


REQ, REST, LIMIT = "shop-req-1", "shop-req-2", "shop-req-3"
UNIT, STEPS, FEATURE = "tests/sign.test.ts", "tests/sign.steps.test.ts", "tests/sign.feature"
SOURCE = (
    "export type Sign = string;\n"
    "export function sign(value: number): Sign {\n"
    "  if (value < 0) {\n"
    '    return "negative";\n'
    "  }\n"
    '  return "positive";\n'
    "}\n"
)
FILES = {
    SPEC: HEAD + requirement() + requirement(REST, "shop-scn-2", name="Rest"),
    SIGN: SOURCE,
    UNIT: (
        'import { sign } from "../src/sign";\n'
        f"// [utest->{REQ}]\n"
        'test("negative", () => { expect(sign(-1)).toBe("negative"); });\n'
        f"// [utest->{REST}]\n"
        'test("positive", () => { expect(sign(1)).toBe("positive"); });\n'
    ),
    STEPS: (
        'import { sign } from "../src/sign";\n'
        f'earnestScenario("{FEATURE}", "shop-scn-1", 3, [\n'
        '  ["it is negative", () => { expect(sign(-1)).toBe("negative"); }],\n'
        "]);\n"
    ),
    "tests/rest.steps.test.ts": (
        'import { sign } from "../src/sign";\n'
        f'earnestScenario("{FEATURE}", "shop-scn-2", 6, [\n'
        '  ["it is positive", () => { expect(sign(1)).toBe("positive"); }],\n'
        "]);\n"
    ),
    FEATURE: (
        "Feature: Signs\n"
        "  @shop-scn-1\n  Scenario: Work works\n    Then it is negative\n"
        "  @shop-scn-2\n  Scenario: Rest works\n    Then it is positive\n"
    ),
    "tests/helper.ts": "export const one = 1;\n",
}
NEGATIVE, POSITIVE = f"{UNIT}::3:1", f"{UNIT}::5:1"
FIRST, SECOND = f"{STEPS}::2:1[3]", "tests/rest.steps.test.ts::2:1[6]"
CHANGE = {**BELOW, "line": 3}
NEGATIVE_LINES, POSITIVE_LINES = [2, 3, 4], [2, 3, 6]


def row(scenario, example, step):
    return {"path": FEATURE, "id": scenario, "example": example, "completed": [step]}


def cases():
    common = {"sites": [CHANGE], "context": {SIGN: [1]}}
    return [
        case(NEGATIVE, NEGATIVE_LINES, **common),
        case(POSITIVE, POSITIVE_LINES, **common),
        case(FIRST, NEGATIVE_LINES, feature=row("shop-scn-1", 3, "it is negative"), **common),
        case(SECOND, POSITIVE_LINES, feature=row("shop-scn-2", 6, "it is positive"), **common),
    ]


def detected(each, _):
    return {**each, **failure()}


def measured_lines(data, _):
    """State the lines of SOURCE, which only an original run also gives as the file's executable lines."""
    lines = [2, 3, 4, 6]
    sources = {"sources": {SIGN: {**data["sources"][SIGN], "lines": lines}}} if "sources" in data else {}
    return {**data, "inventory": {SIGN: lines}, **sources}


@pytest.fixture
def node(monkeypatch):
    """Answer the bridge alone. pytest and mutmut stay real processes."""
    fake, real = Node(), evidence._process
    fake.original = cases()
    fake.changed = detected
    fake.edit = measured_lines
    fake.programs = []

    def process(command, root, env, *over):
        fake.programs.append(command)
        bridge = len(command) == 3 and command[1].endswith("jest_bridge.cjs")
        return fake(command, root, env) if bridge else real(command, root, env, *over)

    monkeypatch.setattr(jest_runner.shutil, "which", lambda name: f"/tools/{name}")
    monkeypatch.setattr(evidence, "_process", process)
    return fake


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "repo"
    for path, text in FILES.items():
        write(root, path, text)
    install(root)
    answers = {
        subject: {"implemented": answer(file=SIGN, line=line), "tested": answer(file=UNIT, line=line)}
        for subject, line in ((REQ, 3), (REST, 5))
    }
    write(root, "stub.json", json.dumps(answers))
    return root


def scanned(root):
    return build_index(specs.read(root), adapters.scan(root))


def gate(root):
    """Measure and validate as the check does."""
    index = scanned(root)
    required = evidence.required_cases(root, index)
    measured = coverage.discover(root, index, required)
    return measured, evidence.validate(root, evidence.input_version(root), required, measured)


def code(measured, owner):
    return [
        (region.path, region.first, region.last)
        for region in measured.index.regions
        if str(region.target) == owner and region.path == SIGN
    ]


def saved(root):
    file = root / reporter.RECORD
    return json.loads(file.read_text())["evidence"] if file.exists() else None


# [utest->earnest-req-33]
def test_the_static_calls_of_a_tagged_region_are_the_required_cases(project):
    index = scanned(project)
    assert index.declarations == (
        Declaration("tests/rest.steps.test.ts", 2, 1, "scenario"),
        Declaration(STEPS, 2, 1, "scenario"),
        Declaration(UNIT, 3, 1, "test"),
        Declaration(UNIT, 5, 1, "test"),
    )
    required = evidence.required_cases(project, index)
    assert [(str(each.item.id), each.kind, each.node) for each in required if each.kind != "bdd"] == [
        (REQ, "utest", NEGATIVE),
        (REST, "utest", POSITIVE),
    ]
    assert evidence.tagged_tests(project, index, [("req", 1), ("req", 2)]) == []
    plan = cli.plan_check(project)
    (unit,) = [each for each in plan["cases"] if each["node"] == NEGATIVE]
    assert cli.matches_case_node(unit, NEGATIVE)
    assert not cli.matches_case_node(unit, POSITIVE)
    (example,) = [each for each in plan["cases"] if each["scenario"] == "shop-scn-1"]
    assert cli.matches_case_node(example, FIRST)


# [utest->earnest-req-33]
@pytest.mark.parametrize("call", ["it.each([1])", "test.concurrent", "test.failing"])
def test_a_tagged_call_without_one_fixed_place_stops_the_check_and_never_lint(project, node, capsys, call):
    text = FILES[UNIT].replace('test("positive"', f'{call}("positive"')
    write(project, UNIT, text)
    index = scanned(project)
    with pytest.raises(evidence.EvidenceError, match=rf"jest: {UNIT}:5 .*`{re.escape(call.partition('(')[0])}`"):
        evidence.required_cases(project, index)
    assert invoke(project, capsys, "check").code == 2
    assert not node.programs
    assert invoke(project, capsys, "lint").code == 0


# [utest->earnest-req-33]
def test_a_feature_binding_below_a_tag_never_fills_the_tag(project):
    write(project, UNIT, FILES[UNIT] + 'earnestScenario("tests/x.feature", "shop-scn-9", 1, []);\n')
    assert evidence.jest_nodes(scanned(project)) == [NEGATIVE, POSITIVE]
    write(project, UNIT, f'// [utest->{REQ}]\nearnestScenario("tests/x.feature", "shop-scn-9", 1, []);\n')
    (unbound,) = [each for each in evidence.required_cases(project, scanned(project)) if each.link]
    assert unbound.node is None


# [utest->earnest-req-33]
def test_each_owner_gets_its_own_branch_the_shared_lines_and_the_declarations(project, node):
    measured, result = gate(project)
    assert not result.blocked
    assert not result.findings
    assert code(measured, REQ) == [(SIGN, 1, 4)]
    assert code(measured, REST) == [(SIGN, 1, 3), (SIGN, 6, 6)]
    assert measured.hits[NEGATIVE] == {(SIGN, 2), (SIGN, 3), (SIGN, 4)}
    assert {each.node for each in measured.index.bdd_nodes} == {FIRST, SECOND}
    assert [outcome["status"] for outcome in result.outcomes] == ["passed"] * 4
    assert len(node.programs) == 1  # a project without Python starts no pytest


# [utest->earnest-req-33]
def test_an_empty_body_is_a_gap_and_other_unmet_outcomes_are_failures_at_the_link(project, node):
    first = node.original[0]
    first.update(hits={}, context={}, sites=[])
    _, result = gate(project)
    assert result.blocked
    assert not result.findings
    assert result.empty == {Id("shop", "req", 1): (NEGATIVE,)}
    for change, words in [
        ({"status": "skipped"}, "setup skipped"),
        ({"status": "todo"}, "setup skipped"),
        (failure(), "call failed"),
        (failure(phase="setup", assertion=False), "setup failed"),
        (failure(phase="teardown", assertion=False), "teardown failed"),
    ]:
        node.original = cases()
        node.original[0].update(change)
        _, result = gate(project)
        assert result.blocked
        (finding,) = result.findings
        assert (finding.path, finding.line, finding.subject) == (UNIT, 2, REQ)
        assert f"{NEGATIVE}: {words}" in finding.message
    node.original = cases()[1:]
    _, result = gate(project)
    assert "missing result" in result.findings[0].message


# [utest->earnest-req-33]
def test_only_a_unique_complete_feature_execution_meets_its_example(project, node):
    node.original[2]["feature"]["completed"] = []
    measured, result = gate(project)
    assert [each.node for each in measured.index.bdd_nodes] == [SECOND]
    assert "steps did not complete" in result.findings[0].message

    second = deepcopy(cases()[2])
    path = "tests/again.steps.test.ts"
    write(project, path, FILES[STEPS])
    second.update(node=f"{path}::2:1[3]", file=path)
    node.original = [*cases(), second]
    measured, result = gate(project)
    assert [each.node for each in measured.index.bdd_nodes] == [SECOND]
    assert "no unique execution" in result.findings[0].message
    assert "earnestScenario" in result.findings[0].message


# [utest->earnest-req-33]
def test_a_claim_in_the_other_language_makes_an_example_ambiguous(project, node):
    write(
        project,
        "tests/test_sign.py",
        "from pytest_bdd import scenario, then\n\n@scenario('sign.feature', 'Work works')\ndef test_work():\n    pass\n\n"
        "@then('it is negative')\ndef negative():\n    pass\n",
    )
    measured, result = gate(project)
    assert [each.node for each in measured.index.bdd_nodes] == [SECOND]
    assert result.blocked
    assert "no unique execution" in result.findings[0].message


# [utest->earnest-req-33]
def test_a_feature_binds_its_typescript_helpers_and_refuses_code_that_no_key_can_bind(project, node):
    write(project, "tests/data.json", "{}")
    node.original[2]["loaded"] = ["tests/data.json", "tests/helper.ts"]
    measured, _ = gate(project)
    (first,) = [each for each in measured.index.bdd_nodes if each.node == FIRST]
    assert first.paths == ("tests/helper.ts", STEPS)
    write(project, "tests/helper.js", "module.exports = 1;\n")
    node.original[2]["loaded"] = ["tests/helper.js"]
    with pytest.raises(evidence.EvidenceError, match=r"jest: .*shop-scn-1.*tests/helper\.js"):
        gate(project)


# [utest->earnest-req-33]
@pytest.mark.parametrize("loaded", ["../outside.ts", "tests//helper.ts", "tests/absent.ts"])
def test_a_binding_that_loads_no_current_source_gives_no_evidence(project, node, capsys, loaded):
    node.original[2]["loaded"] = [loaded]
    run = invoke(project, capsys, "check")
    assert run.code == 2, run.err
    assert not run.questions
    assert saved(project) is None


# [utest->earnest-req-33]
def test_an_arm_on_a_line_that_no_case_ran_is_refused(project, node):
    node.original[0]["excluded"] = {SIGN: [[7, 6]]}
    with pytest.raises(evidence.EvidenceError, match=rf"jest: {SIGN}:6 .*{REQ}.*separate lines"):
        gate(project)


# [utest->earnest-req-33]
def test_a_line_with_an_arm_that_no_case_of_the_owner_ran_is_refused(project, node):
    node.original[0]["excluded"] = {SIGN: [[7, 3]]}
    gate(project)  # the owner's feature case ran the arm
    node.original[2]["excluded"] = {SIGN: [[7, 3], [8, 3]]}
    with pytest.raises(evidence.EvidenceError, match=rf"jest: {SIGN}:3 .*{REQ}.*separate lines"):
        gate(project)
    node.original[3].update(failure())  # an unmet case elsewhere is a finding, which comes first
    _, result = gate(project)
    assert result.blocked
    assert result.findings


# [utest->earnest-req-33]
def test_an_untagged_failure_stops_the_mutations_as_an_untagged_pytest_failure_does(project, node, capsys):
    path = "tests/free.test.ts"
    write(project, path, 'test("free", () => {});\n')
    node.original.append(case(f"{path}::1:1", [], hits={}, sites=[], **failure()))
    run = invoke(project, capsys, "check")
    assert run.code == 2
    assert f"the untagged test {path}::1:1 fails" in run.err
    assert "mutmut" not in run.err
    assert run.after is None


# [utest->earnest-req-4]
# [utest->earnest-req-5]
def test_a_check_changes_each_owners_operators_and_lint_reuses_the_result_from_files(project, node, capsys):
    with patch.object(evidence, "tool", return_value=None), patch.object(evidence, "_tool") as mutmut:
        run = invoke(project, capsys, "check")
        assert (run.code, run.err.splitlines()[0]) == (
            0,
            "traced 100%, judged 100%, evidenced 100%; requirements: 2",
        ), run.err
        assert len(run.questions) == 4
        mutmut.assert_not_called()
        assert [(request["selected"], bool(request["mutation"])) for request in node.requests] == [
            (None, False),
            *(([FIRST, NEGATIVE], changed) for changed in (False, True)),
            *(([SECOND, POSITIVE], changed) for changed in (False, True)),
        ]
        node.programs.clear()
        lint = invoke(project, capsys, "lint")
        assert lint.levels == {REQ: "evidenced", REST: "evidenced"}
        assert not node.programs
        assert lint.after == run.after
    entry = saved(project)[REQ]
    assert entry["result"] == "passed"
    assert entry["key"].keys() == {"regions", "tests", "tool", "detection", "pool", "bdd", "jest"}
    assert entry["key"]["tool"] == "jest 30.2.0"
    assert entry["key"]["jest"] == {"rule": jest_runner.RULE, "versions": VERSIONS, "tests": sorted([NEGATIVE, FIRST])}
    assert [part["node"] for part in entry["key"]["bdd"]] == [FIRST]
    repeat = invoke(project, capsys, "check")
    assert repeat.code == 0
    assert not repeat.questions


# [utest->earnest-req-4]
# [utest->earnest-req-5]
def test_a_test_path_with_the_separator_of_a_case_name_is_checked_and_reused_like_any_other(project, node, capsys):
    renamed = {UNIT: "tests/a::b[id].test.ts", STEPS: "tests/a::::b[id].steps.test.ts"}
    for old, new in renamed.items():
        (project / old).rename(project / new)
    text = (project / "stub.json").read_text() + "\n" + json.dumps(node.original)
    for old, new in renamed.items():
        text = text.replace(old, new)
    stub, rows = text.split("\n")
    write(project, "stub.json", stub)
    node.original = json.loads(rows)
    run = invoke(project, capsys, "check")
    assert run.code == 0, run.err
    unit, step = f"{renamed[UNIT]}::3:1", f"{renamed[STEPS]}::2:1[3]"
    assert saved(project)[REQ]["key"]["jest"]["tests"] == [step, unit]
    assert invoke(project, capsys, "lint").levels == {REQ: "evidenced", REST: "evidenced"}


def undetected(each, _):
    return each


# [utest->earnest-req-4]
# [utest->earnest-req-127]
def test_a_survivor_is_reported_at_its_original_line_for_each_owner(project, node, capsys):
    node.changed = undetected
    run = invoke(project, capsys, "check")
    assert run.code == 1
    assert [located(finding) for finding in run.results] == [(SIGN, 3)] * 2
    for req, finding in zip((REQ, REST), run.results, strict=True):
        assert req in finding["message"]["text"]
        assert "the mutant < to >= (column 13) survives the tests" in finding["message"]["text"]
    assert run.levels == {REQ: "judged", REST: "judged"}
    assert {req: entry["result"] for req, entry in saved(project).items()} == {REQ: "failed", REST: "failed"}


# [utest->earnest-req-128]
def test_an_owner_whose_cases_detect_nothing_fails_although_others_detect_the_change(project, node, capsys):
    node.changed = lambda each, _: each if each["node"] in (NEGATIVE, FIRST) else detected(each, _)
    run = invoke(project, capsys, "check")
    assert run.code == 1
    (finding,) = run.results
    assert located(finding) == (SIGN, 3)
    assert f"`{REQ}`" in finding["message"]["text"]
    assert "its own linked tests catch none of the 1 mutants" in finding["message"]["text"]
    assert run.levels == {REQ: "judged", REST: "evidenced"}
    assert {req: entry["result"] for req, entry in saved(project).items()} == {REQ: "failed", REST: "passed"}


# [utest->earnest-req-127]
# [utest->earnest-req-128]
@pytest.mark.parametrize("weak", [(NEGATIVE, FIRST), (POSITIVE, SECOND)], ids=["first", "second"])
def test_a_change_that_one_owner_detects_counts_for_another_that_detects_a_second_one(project, node, capsys, weak):
    write(project, SIGN, SOURCE.replace("value < 0", "value - 1 < 0 - 1"))
    text = "value - 1 < 0 - 1"
    changes = [
        {**CHANGE, "operator": operator, "column": CHANGE["column"] - 6 + at}
        for operator, at in [("-", text.index("-")), ("<", text.index("<")), ("-", text.rindex("-"))]
    ]
    for each in node.original:
        each["sites"] = changes
    node.changed = lambda each, mutation: (
        each if each["node"] in weak and mutation["operator"] == "<" else detected(each, mutation)
    )
    run = invoke(project, capsys, "check")
    assert run.code == 0, run.err
    assert run.levels == {REQ: "evidenced", REST: "evidenced"}


# [utest->earnest-req-61]
# [utest->earnest-req-62]
def test_a_typescript_survivor_is_marked_confirmed_and_shown_like_a_python_one(project, node, capsys):
    node.changed = undetected
    text = invoke(project, capsys, "check").results[0]["message"]["text"]
    assert "turns `if (value < 0) {` into `if (value >= 0) {`" in text
    fingerprint = re.search(rf"`\*\*Equivalent\*\*: {REQ} at ([0-9a-f]{{32}}), <reason>`", text)[1]
    write(
        project,
        SPEC,
        FILES[SPEC]
        .replace("`shop-req-1`\n", f"`shop-req-1`\n\n**Equivalent**: {REQ} at {fingerprint}, same\n")
        .replace("`shop-req-2`\n", f"`shop-req-2`\n\n**Equivalent**: {REST} at {fingerprint}, same\n"),
    )
    answers = json.loads((project / "stub.json").read_text())
    for req in (REQ, REST):
        answers[req]["equivalent"] = {fingerprint: {"result": "equivalent", "reasoning": "It is."}}
    write(project, "stub.json", json.dumps(answers))
    with patch.object(judge.Stub, "equivalent", autospec=True, side_effect=judge.Stub.equivalent) as asked:
        run = invoke(project, capsys, "check")
    ((_, subject, name, question),) = [call.args for call in asked.call_args_list]
    assert (subject, name) == (REQ, fingerprint)
    assert SOURCE in question
    assert SOURCE.replace("value < 0", "value >= 0").rstrip() in question
    assert run.code == 0, run.err
    (note,) = run.results  # one change, although both requirements mark it
    assert note["ruleId"] == "earnest/equivalent"
    assert f"{SIGN}:3" in note["message"]["text"]
    assert run.levels == {REQ: "judged", REST: "judged"}  # no test detected any change
    write(project, SIGN, SOURCE + "// edited\n")
    run = invoke(project, capsys, "check")
    assert run.code == 1
    assert {row["ruleId"] for row in run.results} == {"earnest/evidence-failed", "earnest/equivalent-drift"}


# [utest->earnest-req-4]
def test_an_error_in_the_cases_of_a_later_owner_leaves_a_survivor_open(project, node, capsys):
    def change(each, _):
        return each if each["node"] in (NEGATIVE, FIRST) else {**each, **failure(assertion=False)}

    node.changed = change
    survivors = {}
    token = evidence.verified_survivors.set(survivors)
    try:
        run = invoke(project, capsys, "check")
    finally:
        evidence.verified_survivors.reset(token)
    assert run.code == 2
    assert run.after is None
    assert survivors == {}  # the later cases might have detected the change


# [utest->earnest-req-5]
# [utest->earnest-req-69]
def test_an_empty_operator_inventory_gives_no_detection(project, node, capsys):
    for each in node.original:
        each["sites"] = []
    run = invoke(project, capsys, "check")
    assert run.code == 1
    assert run.err.count("mutation testing can check nothing") == 2
    assert run.levels == {REQ: "judged", REST: "judged"}
    assert saved(project) == {}


# [utest->earnest-req-5]
@pytest.mark.parametrize("omitted", ["all", "one", "repeated", "foreign"])
def test_a_campaign_must_give_one_outcome_for_each_executed_operator(project, node, capsys, monkeypatch, omitted):
    campaign = jest_runner.campaign

    def partial(*args, **options):
        found = campaign(*args, **options)
        foreign = [evidence.Mutant(SIGN, 4, found[0].key, 1, found[0].subject)]
        return {"all": [], "one": found[1:], "repeated": found * 2, "foreign": foreign}[omitted]

    monkeypatch.setattr(jest_runner, "campaign", partial)
    run = invoke(project, capsys, "check")
    assert run.code == 2
    assert f"jest: the changes for {REQ}" in run.err
    assert run.after is None


# [utest->earnest-req-5]
# [utest->earnest-req-129]
def test_a_binding_edit_or_another_package_version_invalidates_every_result_that_rests_on_it(project, node, capsys):
    assert invoke(project, capsys, "check").code == 0
    node.programs.clear()
    evidenced = {REQ: "evidenced", REST: "evidenced"}
    write(project, STEPS, FILES[STEPS] + "// edit\n")
    assert invoke(project, capsys, "lint").levels == {REQ: "traced", REST: "traced"}
    write(project, STEPS, FILES[STEPS])
    assert invoke(project, capsys, "lint").levels == evidenced
    for name, version in [("jest", "30.3.0"), ("@babel/core", "7.30.0"), ("babel-jest", "31.0.0")]:
        install(project, {name: version})
        assert set(invoke(project, capsys, "lint").levels.values()) == {"traced"}
        install(project)
    (project / "node_modules/jest/package.json").unlink()
    lint = invoke(project, capsys, "lint")
    assert lint.code == 0
    assert set(lint.levels.values()) == {"traced"}
    assert not node.programs


# [utest->earnest-req-5]
@pytest.mark.parametrize("moment", ["judge", "gather", "entries"])
def test_a_package_change_during_the_check_saves_nothing(project, node, capsys, monkeypatch, moment):
    module = judge if moment == "judge" else evidence
    original = getattr(module, moment)

    def upgrade(*args, **kwargs):
        result = original(*args, **kwargs)
        install(project, {"jest": "30.3.0"})
        return result

    monkeypatch.setattr(module, moment, upgrade)
    run = invoke(project, capsys, "check")
    assert run.code == 2
    assert "changed" in run.err
    assert run.after is None


# [utest->earnest-req-5]
def test_an_unchanged_result_keeps_the_extensions_of_its_entry(project, node, capsys):
    assert invoke(project, capsys, "check").code == 0
    record = json.loads((project / reporter.RECORD).read_text())
    record["evidence"][REQ]["annotation"] = "keep"
    record["evidence"][REST]["annotation"] = "drop"
    record["evidence"][REST]["key"]["jest"]["rule"] = "older"
    write(project, reporter.RECORD, json.dumps(record))
    assert invoke(project, capsys, "check").code == 0
    entries = saved(project)
    assert entries[REQ]["annotation"] == "keep"
    assert "annotation" not in entries[REST]


@pytest.mark.parametrize(
    ("bad", "other"),
    [
        ({"node": f"{STEPS}::2:1"}, "evidenced"),
        ({"node": f"{STEPS}::2:1[4]"}, "evidenced"),
        ({"node": f"{STEPS}::unlocated[3]"}, "evidenced"),
        # a well-formed row with a file that the other entry's own list lacks
        ({"paths": [STEPS, "tests/test_a.py"]}, "traced"),
        ({"paths": ["tests/helper.ts"]}, "traced"),
        ({"paths": [STEPS, "node_modules/jest/index.ts"]}, "evidenced"),
    ],
)
def test_lint_rejects_a_saved_jest_binding_that_names_no_current_execution(project, node, capsys, bad, other):
    assert invoke(project, capsys, "check").code == 0
    record = json.loads((project / reporter.RECORD).read_text())
    record["evidence"][REQ]["key"]["bdd"][0].update(bad)
    write(project, reporter.RECORD, json.dumps(record))
    assert invoke(project, capsys, "lint").levels == {REQ: "traced", REST: other}


PYTHON = {
    "pytest.ini": "[pytest]\npythonpath = src\n",
    "src/pkg/__init__.py": "",
    "src/pkg/limit.py": "def allowed(count):\n    return count < 3\n",
    "tests/limit.feature": "Feature: Limits\n  @shop-scn-3\n  Scenario: Limit works\n    Then two are allowed\n",
    "tests/test_steps.py": (
        "from pytest_bdd import scenario, then\nfrom pkg.limit import allowed\n\n"
        "@scenario('limit.feature', 'Limit works')\ndef test_works():\n    pass\n\n"
        "@then('two are allowed')\ndef two():\n    assert allowed(2)\n"
    ),
}


def with_python(root, owner):
    """Add a Python limit under its own requirement, and tag its unit test with owner."""
    for path, text in PYTHON.items():
        write(root, path, text)
    write(root, SPEC, FILES[SPEC] + requirement(LIMIT, "shop-scn-3", name="Limit"))
    write(
        root,
        "tests/test_limit.py",
        "from pkg.limit import allowed\n\n"
        + "".join(f"# [utest->{each}]\n" for each in dict.fromkeys((owner, LIMIT)))
        + "def test_limit():\n    assert allowed(2)\n    assert not allowed(3)\n",
    )
    answers = json.loads((root / "stub.json").read_text())
    python = {
        "implemented": answer(file="src/pkg/limit.py", line=2),
        "tested": answer(file="tests/test_limit.py", line=4),
    }
    write(root, "stub.json", json.dumps({**answers, LIMIT: python}))


# [utest->earnest-req-5]
def test_a_python_requirement_beside_typescript_keeps_its_own_key_when_jest_changes(project, node, capsys):
    with_python(project, LIMIT)
    run = invoke(project, capsys, "check")
    assert run.code == 0, run.err
    assert set(run.levels.values()) == {"evidenced"}
    keys = {req: entry["key"] for req, entry in saved(project).items()}
    assert "jest" not in keys[LIMIT]
    assert keys[LIMIT]["tool"] == evidence.tool()
    install(project, {"jest": "30.3.0"})
    assert invoke(project, capsys, "lint").levels == {REQ: "traced", REST: "traced", LIMIT: "evidenced"}


# [utest->earnest-req-5]
@pytest.mark.parametrize("outcome", [(1, 1), (0, 1), (1, 0)])
def test_a_mixed_requirement_needs_both_campaigns(project, node, capsys, monkeypatch, outcome):
    python, typescript = outcome
    with_python(project, REQ)
    seen = []

    def campaign(copy, owners, selection):
        seen.append(
            {req: ([region.path for region in owner.regions], owner.tests.nodes) for req, owner in owners.items()}
        )
        mutants = [
            evidence.Mutant("src/pkg/limit.py", 2, "pkg.limit.x_allowed__mutmut_1", python if req == REQ else 1, req)
            for req in owners
        ]
        return evidence._Found(mutants, {each.subject: True for each in mutants if each.code})

    monkeypatch.setattr(evidence, "_campaign", campaign)
    if not typescript:
        node.changed = undetected
    run = invoke(project, capsys, "check")
    assert seen[0][REQ] == (["src/pkg/limit.py"], ("tests/test_limit.py::test_limit",))
    assert (REQ, [FIRST, NEGATIVE]) in [(REQ, request["selected"]) for request in node.requests]
    passed = bool(python and typescript)
    assert run.code == int(not passed), run.err
    assert run.levels[REQ] == ("evidenced" if passed else "judged")
    key = saved(project)[REQ]["key"]
    assert key["tool"] == evidence.tool()
    assert key["jest"]["tests"] == sorted([NEGATIVE, FIRST])
    places = {located(finding) for finding in run.results if REQ in finding["message"]["text"]}
    assert len(run.results) == (2 if python and not typescript else len(places))  # the other owner's line too
    assert places == (set() if passed else {(SIGN, 3) if python else ("src/pkg/limit.py", 2)})


# [utest->earnest-req-5]
def test_an_omitted_typescript_campaign_after_a_python_detection_saves_nothing(project, node, capsys, monkeypatch):
    with_python(project, REQ)
    monkeypatch.setattr(
        evidence,
        "_campaign",
        lambda _copy, owners, _: evidence._Found(
            [evidence.Mutant("src/pkg/limit.py", 2, "pkg.limit.x__mutmut_1", 1, req) for req in owners],
            dict.fromkeys(owners, True),
        ),
    )
    node.changed = lambda *_: None
    run = invoke(project, capsys, "check")
    assert run.code == 2
    assert "gave no result" in run.err
    assert run.after is None


# [utest->earnest-req-5]
def test_typescript_code_without_its_original_run_cannot_be_challenged(project, node):
    measured, _ = gate(project)
    with pytest.raises(evidence.EvidenceError, match=f"jest: the original run of {REQ}"):
        evidence.gather(project, measured.index, {REQ: "judged", REST: "judged"}, failing=())


# [utest->earnest-req-5]
def test_a_python_only_project_launches_no_node_and_keeps_its_key_and_record(tmp_path, node, capsys):
    root = tmp_path / "python"
    write(root, "stub.json", "{}")
    with_python(root, LIMIT)
    write(root, SPEC, HEAD + requirement(LIMIT, "shop-scn-3", name="Limit"))
    write(root, "tests/free.test.ts", 'test("free", () => {});\n')
    write(root, "tests/other.test.ts", '// [utest->other-req-9]\ntest("not ours", () => {});\n')
    measured = coverage.discover(root, scanned(root))
    assert measured.jest is None
    assert not measured.unresolved
    run = invoke(root, capsys, "check")
    assert not node.requests
    assert not [command for command in node.programs if "node" in Path(command[0]).name]
    entry = saved(root)[LIMIT]
    item = measured.index.defined["req", 3]
    # The literal key of this project. Another value would discard every saved Python detection.
    assert entry["key"] == {
        "regions": "sha256:8b4b80e14dbff1c9f1c24ebc7f6eef70d96828b2adea8be3dabd9a684a0777e9",
        "tests": "sha256:d77aaf14e4d347dabd07901fa3320ed1767367e03ce9fbf19a6bb791cc60cf59",
        "tool": evidence.tool(),
        "detection": "linked-test-failure-v8",
        "bdd": [
            {
                "scenario": "shop-scn-3",
                "example": 3,
                "feature": "tests/limit.feature",
                "node": "tests/test_steps.py::test_works",
                "paths": ["tests/test_steps.py"],
                "digest": "sha256:b44b947db39fd3a9b938f549c2286efe7161a0e7e301101df87282f6aae37560",
            }
        ],
        "pool": {
            "tests": "sha256:801ac61847bfd8212bb635dad8c4be9ecc92880012d7801b719b7233fb713645",
            "files": [
                {
                    "path": "tests/limit.feature",
                    "digest": "sha256:58caf72cdb00995734c240382bdfa1308ddae87bc9a85bea36880a90987eb5e4",
                },
                {
                    "path": "tests/test_steps.py",
                    "digest": "sha256:c96851551dbda000ef6679a318af141cb5e4e7d73732b840c707f3503b2e4e08",
                },
            ],
        },
    }
    assert evidence._KeyInputs(root, measured.index, evidence.tool()).key(item) == entry["key"]
    assert run.levels[LIMIT] == "evidenced"
    assert structural.traced(measured.index) == {LIMIT: "traced"}


# [utest->earnest-req-33]
def test_missing_jest_stops_the_check_before_any_test_and_leaves_lint_alone(project, capsys, monkeypatch):
    started = []
    monkeypatch.setattr(evidence, "_process", lambda *args: started.append(args) or CompletedProcess([], 0, b"", b""))
    monkeypatch.setattr(jest_runner.shutil, "which", lambda _: None)
    run = invoke(project, capsys, "check")
    assert (run.code, run.err) == (2, "earnest: jest: node is not installed, and the TypeScript tests need it\n")
    assert invoke(project, capsys, "lint").code == 0
    assert not started
