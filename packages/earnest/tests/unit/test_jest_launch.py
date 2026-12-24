"""Which files a Jest run gets, what a campaign runs and returns, and what each stop of the two says."""

import re
from pathlib import Path

import pytest

from earnest import adapters, evidence, jest_runner, specs
from earnest.index import build_index
from tests.sarif import write
from tests.spec_text import HEAD, requirement
from tests.unit.test_jest_runner import (
    BELOW,
    BINDING,
    FEATURE,
    FILES,
    NEGATIVE,
    ROW,
    SIGN,
    SPEC,
    STEPS,
    UNIT,
    VERSIONS,
    Node,
    case,
    failure,
    install,
)


ONE = {SPEC: HEAD + requirement(), SIGN: FILES[SIGN]}
TAGGED = 'import { sign } from "../src/sign";\n// [utest->shop-req-1]\ntest("negative", () => {});\n'
BINDS = 'earnestScenario("tests/sign.feature", "shop-scn-1", 3, []);\n'
CAMPAIGN = "jest: the change < to >= (column 13) at src/sign.ts:2 for shop-req-1 is incomplete: "
ALONE = "jest: the tests of shop-req-1 did not finish on their own, before any change: "
NEWER = {**VERSIONS, "jest": "30.3.0"}


def project_of(folder, files):
    for path, text in files.items():
        write(folder, path, text)
    install(folder)
    return folder


@pytest.fixture
def project(tmp_path):
    return project_of(tmp_path / "repo", FILES)


@pytest.fixture
def node(monkeypatch):
    fake = Node()
    monkeypatch.setattr(jest_runner.shutil, "which", lambda name: f"/tools/{name}")
    monkeypatch.setattr(evidence, "_process", fake)
    return fake


def prepared(root, change=None):
    index = build_index(specs.read(root, change), adapters.scan(root))
    required = evidence.required_cases(root, index)
    return jest_runner.prepare(root, index, required, evidence.input_version(root, index.scope))


def execute(root, change=None):
    return jest_runner.run(root, prepared(root, change), BINDING)


def campaign(root, *nodes, **options):
    return jest_runner.campaign(execute(root), "shop-req-1", nodes, **options)


def exactly(message):
    return f"^{re.escape(message)}$"


# [utest->earnest-req-33]
def test_a_pytest_case_stays_one_when_its_parameter_looks_like_a_jest_node():
    assert jest_runner.is_node("tests/sign.test.ts::3:1")
    assert not jest_runner.is_node("tests/test_names.py::test_name[src/sign.ts::1]")
    lookalike = "tests/test_names.py::TestName::test_name[src/sign.ts::3:1[4]"  # the parameter ends before the last "]"
    assert not jest_runner.is_node(lookalike)
    assert evidence.test_name(lookalike) == "tests/test_names.py::TestName::test_name"
    in_folder = "tests/a::b/test_names.py::test_name[src/sign.ts::3:1[4]"  # the folder holds the separator too
    assert not jest_runner.is_node(in_folder)
    assert evidence.test_name(in_folder) == "tests/a::b/test_names.py::test_name"


# [utest->earnest-req-33]
@pytest.mark.parametrize("place", ["3:1", "3:1[#2]", "3:1[12]", "unlocated[#1]"])
@pytest.mark.parametrize("path", ["tests/a::b.test.ts", "tests/a.py::b.test.tsx", "a::[id].test.mts", "::a::::b.cts"])
def test_a_jest_case_belongs_to_its_whole_file_path(path, place):
    assert jest_runner.is_node(f"{path}::{place}")
    assert jest_runner.case_file(f"{path}::{place}") == path
    assert evidence.test_name(f"{path}::{place}") == f"{path}::{place.partition('[')[0]}"


# [utest->earnest-req-33]
@pytest.mark.parametrize(
    ("path", "text"),
    [("tests/sign.checks.ts", TAGGED), ("tests/sign.steps.ts", BINDS), ("src/a::b.checks.ts", TAGGED)],
    ids=["a tagged test alone", "a feature binding alone", "a tagged test with a separator in its path"],
)
def test_a_tag_or_a_binding_makes_jest_run_its_file_whatever_its_name(tmp_path, node, path, text):
    root = project_of(tmp_path, {**ONE, path: text, FEATURE: FILES[FEATURE]})
    inputs = prepared(root)
    assert inputs is not None
    assert inputs.tests == (path,)
    assert inputs.production == (SIGN,)


# [utest->earnest-req-33]
def test_a_scenario_outline_without_example_rows_adds_no_expected_row(tmp_path, node):
    outline = (
        "Feature: Signs\n  @shop-scn-1\n  Scenario Outline: Work works\n    Then <it>\n    Examples:\n      | it |\n"
    )
    root = project_of(tmp_path, {**ONE, UNIT: TAGGED, STEPS: BINDS, FEATURE: outline})
    assert prepared(root).features == ()


# [utest->earnest-req-33]
def test_a_location_that_only_reads_like_a_test_call_is_no_test(project, node):
    text = FILES[UNIT] + '/x/.test("y");\n'
    write(project, UNIT, text)
    place = f"{len(text.splitlines())}:5"
    node.original.append(case(f"{UNIT}::{place}", [1, 2, 5]))
    with pytest.raises(evidence.EvidenceError, match=f"{place} is no test location"):
        execute(project)


# [utest->earnest-req-33]
def test_a_test_file_that_is_not_all_utf8_still_runs(project, node):
    (project / UNIT).write_bytes(FILES[UNIT].encode() + b"// caf\xe9\n")
    execute(project)
    assert node.requests[0]["ownFit"] == []


# [utest->earnest-req-33]
def test_the_project_is_read_as_utf8_whatever_the_default_encoding(project, node, monkeypatch):
    manifest = project / "node_modules" / "jest" / "package.json"
    manifest.write_bytes('{"name": "jest", "version": "30.2.0", "author": "Zoë"}'.encode())
    write(project, UNIT, FILES[UNIT] + "const fitÜbung = 1;\n")
    read = Path.read_text

    def read_as_on_an_ascii_machine(file, encoding=None, errors=None):
        return read(file, encoding or "ascii", errors)

    monkeypatch.setattr(Path, "read_text", read_as_on_an_ascii_machine)
    execute(project)
    assert node.requests[0]["ownFit"] == []


# [utest->earnest-req-51]
def test_production_leaves_out_tests_typings_and_every_test_folder_at_any_depth(tmp_path):
    for path in (SIGN, "src/types.d.ts", UNIT, "tests/helper.ts", "src/test/helper.ts", "src/__mocks__/fs.ts"):
        write(tmp_path, path, "export const one = 1;\n")
    assert jest_runner.production(tmp_path) == (SIGN,)


# [utest->earnest-req-33]
def test_packages_that_change_during_a_run_make_it_no_evidence(project, node):
    def upgrade(data, _):
        install(project, NEWER)
        return data

    node.edit = upgrade
    with pytest.raises(evidence.EvidenceError, match=exactly("jest: the installed packages changed during the run")):
        execute(project)


# [utest->earnest-req-33]
def test_a_node_that_cannot_start_stops_the_run(project, tmp_path, monkeypatch):
    absent = tmp_path / "absent" / "node"
    monkeypatch.setattr(jest_runner.shutil, "which", lambda _: str(absent))
    with pytest.raises(evidence.EvidenceError, match=rf"^jest: cannot start node: .*{re.escape(str(absent))}"):
        execute(project)


# [utest->earnest-req-4]
@pytest.mark.parametrize(
    ("stderr", "reason"),
    [
        (b"", "it gave no reason"),
        (b" \n", "it gave no reason"),
        (b"first\xff" + b"b" * 998 + b"\xff\n", "\ufffd" + "b" * 998 + "\ufffd"),
    ],
    ids=["silent", "blank", "the last 1000 characters, not all UTF-8"],
)
def test_a_bridge_that_fails_on_a_change_explains_itself(project, node, stderr, reason):
    def fail(data, request):
        node.done = (3, stderr) if request["mutation"] else (0, b"")
        return data

    node.edit = fail
    with pytest.raises(evidence.EvidenceError, match=exactly(f"{CAMPAIGN}the bridge exited 3: {reason}")):
        campaign(project, NEGATIVE)


# [utest->earnest-req-4]
def test_a_campaign_tries_every_operator_unless_asked_to_end_at_the_first_detection(project, node):
    write(project, SIGN, FILES[SIGN].replace("value < 0", "value < 0 || value > 9"))
    above = {**BELOW, "column": 26, "operator": ">", "replacement": "<="}
    node.original[0]["sites"] = [dict(BELOW), above]
    node.changed = lambda row, _: {**row, **failure()}
    result = execute(project)
    every = jest_runner.campaign(result, "shop-req-1", [NEGATIVE])
    assert [(mutant.key, mutant.code) for mutant in every] == [
        ("< to >= (column 13)", 1),
        ("> to <= (column 26)", 1),
    ]
    assert jest_runner.campaign(result, "shop-req-1", [NEGATIVE], first=True) == every[:1]


# [utest->earnest-req-61]
def test_a_mutant_states_the_whole_file_before_and_after_the_change(project, node):
    (mutant,) = campaign(project, NEGATIVE)
    before = FILES[SIGN].removesuffix("\n")
    assert mutant.change == evidence.Change("", 1, before, before.replace("<", ">="))
    assert mutant.edit == ("if (value < 0) {", "if (value >= 0) {")


# [utest->earnest-req-4]
def test_a_change_runs_only_the_test_files_of_the_cases_it_is_tried_with(project, node):
    campaign(project, NEGATIVE)
    original, *tried = node.requests
    assert original["tests"] == [STEPS, UNIT]
    assert [request["tests"] for request in tried] == [[UNIT], [UNIT]]


# [utest->earnest-req-4]
def test_a_change_runs_the_test_file_whose_path_holds_the_separator_of_a_case_name(tmp_path, node):
    path = "tests/a::b.test.ts"
    root = project_of(tmp_path / "repo", {**ONE, path: TAGGED})
    node.original = [case(f"{path}::3:1", [1, 2, 3])]
    node.changed = lambda row, _: {**row, **failure()}
    (mutant,) = campaign(root, f"{path}::3:1")
    assert mutant.code == 1
    assert [request["tests"] for request in node.requests] == [[path]] * 3


# [utest->earnest-req-4]
def test_an_unchanged_run_that_cannot_finish_is_named_before_any_change(project, node):
    def fail(data, request):
        refused = {**data, "failures": [{"file": UNIT, "message": "no parse"}]}
        return refused if request["selected"] else data

    node.edit = fail
    with pytest.raises(evidence.EvidenceError, match=exactly(f"{ALONE}{UNIT} did not run: no parse")):
        campaign(project, NEGATIVE)


# [utest->earnest-req-4]
def test_a_case_that_does_not_pass_alone_without_a_message_says_so(project, node):
    node.alone = lambda row: {**row, "status": "skipped"}
    message = (
        f"jest: the tests of shop-req-1 pass only together with other tests: {ROW} skipped without them"
        " (no message), so give it all that it needs"
    )
    with pytest.raises(evidence.EvidenceError, match=exactly(message)):
        campaign(project, ROW)


# [utest->earnest-req-4]
def test_an_error_while_a_change_runs_is_named_once(project, node):
    def fail(data, request):
        refused = {**data, "failures": [{"file": UNIT, "message": "no parse"}]}
        return refused if request["mutation"] else data

    node.edit = fail
    with pytest.raises(evidence.EvidenceError, match=exactly(f"{CAMPAIGN}{UNIT} did not run: no parse")):
        campaign(project, NEGATIVE)


# [utest->earnest-req-4]
def test_an_unfinished_case_without_a_phase_or_message_is_still_explained(project, node):
    node.changed = lambda row, _: {**row, "status": "skipped"}
    message = f"{CAMPAIGN}{NEGATIVE} skipped in setup: no assertion ran"
    with pytest.raises(evidence.EvidenceError, match=exactly(message)):
        campaign(project, NEGATIVE)


# [utest->earnest-req-4]
def test_packages_that_change_after_the_original_run_end_the_campaign(project, node):
    result = execute(project)
    install(project, NEWER)
    node.edit = lambda data, _: {**data, "versions": NEWER}
    message = f"{ALONE}the installed packages changed after the original run"
    with pytest.raises(evidence.EvidenceError, match=exactly(message)):
        jest_runner.campaign(result, "shop-req-1", [NEGATIVE])


# [utest->earnest-req-42]
def test_a_change_of_a_selected_scope_runs_in_a_copy_that_holds_that_scope(project, node):
    added = "## ADDED Requirements\n\n" + requirement("shop-req-3", "shop-scn-3", name="Built")
    # A copy leaves out `node_modules` folders, but never the specs of the selected change.
    write(project, "openspec/changes/first/specs/node_modules/spec.md", added)
    result = execute(project, change="first")
    assert result.inputs.scope == "change:first"
    assert [mutant.code for mutant in jest_runner.campaign(result, "shop-req-1", [NEGATIVE])] == [0]
