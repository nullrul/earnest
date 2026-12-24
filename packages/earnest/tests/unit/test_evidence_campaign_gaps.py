"""What a check or lint reports and keeps around the mutation campaigns, outcomes, findings and keys."""

import os
import subprocess
import sys
from copy import deepcopy
from dataclasses import replace

import pytest

from earnest import adapters, evidence, jest_runner, judge, reporter, specs
from earnest.index import Id, Mark, Region, build_index
from tests.judge_support import measured
from tests.open_changes_support import invoke
from tests.sarif import write
from tests.unit.test_current_evidence import (
    BINDING,
    BOUND,
    FEATURE,
    INTEGRATION,
    LEFT,
    OUTLINE,
    PHASES,
    REQ,
    RIGHT,
    ROW1,
    ROW2,
    SECOND,
    UNIT,
    outline,
    passing_run,
    project,
    validate_run,
)
from tests.unit.test_evidence import EVIDENCE, REGIONS, mutant, proven, scanned
from tests.unit.test_jest_evidence import (
    CHANGE,
    FIRST,
    NEGATIVE,
    SOURCE,
    detected,
    gate,
    node,
)
from tests.unit.test_jest_evidence import FILES as JEST_FILES
from tests.unit.test_jest_evidence import REQ as JEST_REQ
from tests.unit.test_jest_evidence import REST as JEST_REST
from tests.unit.test_jest_evidence import SIGN as JEST_SIGN
from tests.unit.test_jest_evidence import UNIT as JEST_UNIT
from tests.unit.test_jest_evidence import (
    project as jest_project,
)
from tests.unit.test_jest_runner import failure
from tests.unit.test_mutation_run import held, tries
from tests.unit.test_mutation_run import mutant as numbered


__all__ = ["jest_project", "node", "outline", "project"]  # fixtures of the other modules

LINES = "src/pkg/lines.py"


# [utest->earnest-req-33]
def test_a_test_call_on_the_line_of_its_tag_is_a_required_case(jest_project):
    text = JEST_FILES[JEST_UNIT].replace(
        f'// [utest->{JEST_REQ}]\ntest("negative"', f'/* [utest->{JEST_REQ}] */ test("negative"'
    )
    write(jest_project, JEST_UNIT, text)
    index = build_index(specs.read(jest_project), adapters.scan(jest_project))
    nodes = evidence.jest_nodes(index, [("req", 1)])
    assert [each for each in nodes if each.startswith(JEST_UNIT)] == [f"{JEST_UNIT}::2:27"]


# [utest->earnest-req-33]
def test_a_tagged_call_without_one_fixed_place_says_how_to_write_its_cases(jest_project):
    write(jest_project, JEST_UNIT, JEST_FILES[JEST_UNIT].replace('test("positive"', 'it.each([1])("positive"'))
    index = build_index(specs.read(jest_project), adapters.scan(jest_project))
    with pytest.raises(evidence.EvidenceError) as raised:
        evidence.required_cases(jest_project, index)
    assert str(raised.value).endswith(
        "which cannot be bound to one place: write each required case as its own `test` or `it` call"
    )


# [utest->earnest-req-33]
def test_each_obligation_reports_the_node_status_and_hits_that_were_measured(tmp_path, project):
    index = replace(project, bdd_nodes=(BOUND,))
    required = evidence.required_cases(tmp_path, index)
    untagged = evidence.RequiredCase(index.defined[REQ.key], "itest", None, None)
    measured = passing_run(index, BOUND)
    others = tuple(phase for phase in measured.phases if phase.node not in (SECOND, INTEGRATION))
    failed = (evidence.Phase(SECOND, "setup", "passed"), evidence.Phase(SECOND, "call", "failed"))
    skipped = (evidence.Phase(INTEGRATION, "setup", "skipped"),)
    hits = {**measured.hits, UNIT: measured.hits[UNIT] | {("total.py", 1)}}
    measured = replace(measured, phases=others + failed + skipped, hits=hits)
    result = evidence.validate(tmp_path, evidence.input_version(tmp_path), (untagged, *required), measured)
    by_node = {row["node"]: row for row in result.outcomes}
    assert result.outcomes[0] == {"case": 0, "node": "", "status": "incomplete", "hits": 0}
    assert [row["case"] for row in result.outcomes] == list(range(len(required) + 1))
    assert {name: (row["status"], row["hits"]) for name, row in by_node.items() if name} == {
        UNIT: ("passed", 2),
        SECOND: ("failed", 1),
        INTEGRATION: ("incomplete", 1),
        BOUND.node: ("passed", 1),
    }


# [utest->earnest-req-33]
def test_an_outline_without_usable_examples_says_how_to_repair_it(tmp_path, outline):
    write(tmp_path, FEATURE, OUTLINE)
    index = build_index(specs.read(tmp_path), adapters.scan(tmp_path))
    result = validate_run(tmp_path, index, passing_run(index, LEFT, RIGHT))
    (row,) = [row for row in result.outcomes if not row["node"]]
    assert row == {"case": row["case"], "node": "", "status": "incomplete", "hits": 0}
    assert evidence.required_cases(tmp_path, index)[row["case"]].pair is not None
    (finding,) = result.findings
    assert finding.subject == "shop-req-1"
    assert finding.message.endswith(
        "required BDD scenario `shop-scn-1`: no usable examples. Give the outline distinct rows with complete values"
    )


# [utest->earnest-req-33]
@pytest.mark.parametrize(
    ("phases", "reason"),
    [((), "missing result on the unmutated code"), (PHASES, "steps did not complete")],
    ids=["no-result", "passed-phases"],
)
def test_an_example_whose_steps_did_not_finish_names_its_scenario_and_run(tmp_path, outline, phases, reason):
    write(tmp_path, FEATURE, OUTLINE + ROW1 + ROW2)
    stopped = f"{BINDING}::stopped"
    passed = passing_run(outline, LEFT)
    measured = replace(
        passed,
        phases=passed.phases + tuple(evidence.Phase(stopped, when, "passed") for when in phases),
        hits={**passed.hits, stopped: passed.hits[LEFT.node]},
        incomplete={(REQ, Id("shop", "scn", 1), 10): stopped},
    )
    result = validate_run(tmp_path, outline, measured)
    (finding,) = result.findings
    assert finding.subject == "shop-req-1"
    assert f"required BDD scenario `shop-scn-1` ({stopped}): {reason}" in finding.message


def survivor(line=8, name="x_both__mutmut_1", subject="shop-req-1", mutated="    return 2"):
    change = evidence.Change("both", 7, "def both():\n    return 1", f"def both():\n{mutated}")
    return replace(mutant(LINES, line, 0, name, subject=subject), change=change)


# [utest->earnest-req-128]
@pytest.mark.parametrize(("marked", "settled"), [(None, False), ("own", True), ("other", False)])
def test_a_survivor_leaves_own_detection_open_unless_a_mark_names_it(files_repo, marked, settled):
    repo = files_repo(REGIONS)
    index = scanned(repo)
    alive = survivor()
    req = "shop-req-1"
    item = index.defined["req", 1]
    fingerprints = {"own": alive.fingerprint, "other": "0" * 32}
    if marked:
        item = replace(item, marks=(Mark(item.id, fingerprints[marked], "same", "spec.md", 1),))
    index = replace(index, items=tuple(item if each.id == item.id else each for each in index.items))
    own = evidence._own_catches(index, [alive], [evidence._Found([], {req: False})])
    assert own == ({req: False} if settled else {})


def ran(node_run, nodes):
    """Return the columns of the changes that ran with only cases of nodes."""
    return [
        request["mutation"]["column"]
        for request in node_run.requests
        if request["mutation"] is not None and set(request["selected"]) <= set(nodes)
    ]


FIRST_OWNER, SECOND_OWNER = (NEGATIVE, FIRST), (f"{JEST_UNIT}::5:1", "tests/rest.steps.test.ts::2:1[6]")
TEXT = "value - 1 < 0 - 1"
COLUMNS = [
    CHANGE["column"] - 6 + TEXT.index("-"),
    CHANGE["column"] - 6 + TEXT.index("<"),
    CHANGE["column"] - 6 + TEXT.rindex("-"),
]


def three_changes(root, fake, survives):
    """Give both owners the same three changes on one line. survives says which ones their cases miss."""
    write(root, JEST_SIGN, SOURCE.replace("value < 0", TEXT))
    sites = [
        {**CHANGE, "operator": operator, "replacement": other, "column": column}
        for (operator, other), column in zip([("-", "+"), ("<", ">="), ("-", "+")], COLUMNS, strict=True)
    ]
    for each in fake.original:
        each["sites"] = sites
    fake.changed = lambda each, mutation: (
        each if survives(each["node"], COLUMNS.index(mutation["column"])) else detected(each, mutation)
    )


def none_missed(*_):
    return False


# [utest->earnest-req-127]
# [utest->earnest-req-128]
@pytest.mark.parametrize(
    "survives",
    [
        lambda name, at: at > 0 and name in (*FIRST_OWNER, *SECOND_OWNER),
        lambda name, at: at > 0 and name in FIRST_OWNER,
    ],
    ids=["with-a-survivor", "with-own-catches"],
)
def test_no_owner_runs_a_detected_change_again_when_that_cannot_alter_its_result(jest_project, node, capsys, survives):
    three_changes(jest_project, node, survives)
    invoke(jest_project, capsys, "check")
    assert sorted(set(ran(node, FIRST_OWNER))) == COLUMNS
    assert sorted(ran(node, SECOND_OWNER)) == COLUMNS[1:]


# [utest->earnest-req-128]
def test_the_search_for_an_own_catch_stops_at_the_first_one(jest_project, node, capsys):
    three_changes(jest_project, node, none_missed)
    run = invoke(jest_project, capsys, "check")
    assert run.code == 0, run.err
    assert run.levels == {JEST_REQ: "evidenced", JEST_REST: "evidenced"}
    assert ran(node, SECOND_OWNER) == COLUMNS[:1]


# [utest->earnest-req-4]
def test_a_failure_in_the_search_for_an_own_catch_names_its_requirement(jest_project, node, capsys):
    three_changes(jest_project, node, none_missed)
    node.alone = lambda each: {**each, **failure()} if each["node"] in SECOND_OWNER else each
    run = invoke(jest_project, capsys, "check")
    assert run.code == 2
    assert f"the tests of {JEST_REST} pass only together with other tests" in run.err
    assert run.after is None


# [utest->earnest-req-5]
def test_a_campaign_that_leaves_out_changes_after_a_detection_saves_nothing(jest_project, node, capsys, monkeypatch):
    three_changes(jest_project, node, none_missed)
    campaign = jest_runner.campaign
    monkeypatch.setattr(jest_runner, "campaign", lambda *args, **options: campaign(*args, **options)[:-1])
    run = invoke(jest_project, capsys, "check")
    assert run.code == 2
    assert f"jest: the changes for {JEST_REQ} do not match" in run.err
    assert run.after is None


# [utest->earnest-req-5]
def test_a_search_for_an_own_catch_that_ends_early_without_one_saves_nothing(jest_project, node, capsys, monkeypatch):
    three_changes(jest_project, node, lambda name, *_: name in SECOND_OWNER)
    campaign = jest_runner.campaign

    def short(*args, **options):
        found = campaign(*args, **options)
        return found[:-1] if options["first"] else found  # only the search stops at a first catch

    monkeypatch.setattr(jest_runner, "campaign", short)
    run = invoke(jest_project, capsys, "check")
    assert run.code == 2, run.err
    assert f"jest: the changes for {JEST_REST} do not match" in run.err
    assert run.after is None


# [utest->earnest-req-5]
def test_a_typescript_campaign_covers_only_the_requirements_of_the_run(jest_project, node):
    measured, _ = gate(jest_project)
    selected = evidence._mutated(measured.index, [JEST_SIGN])
    found = evidence._jest_campaign(measured.index, {JEST_REQ: selected[JEST_REQ]}, measured.jest)
    assert {each.subject for each in found.mutants} == {JEST_REQ}
    assert found.own == {JEST_REQ: True}


# [utest->earnest-req-128]
def test_runs_of_mutants_that_do_not_fit_the_results_say_that_the_run_is_incomplete():
    message = "evidence: the runs of the mutants do not fit mutmut's results, so the mutation run is incomplete"
    with pytest.raises(evidence.EvidenceError) as raised:
        evidence._own([numbered(1, 1)], tries(), held(m1=["shop-req-1"]))
    assert str(raised.value) == message


# [utest->earnest-req-72]
def test_a_detection_with_a_non_ascii_name_is_proven_under_an_ascii_locale(tmp_path):
    name = "pkg.x_prüfe__mutmut_1"
    observer = tmp_path / "observer"
    write(tmp_path, "observer/failures", f"observer {name}\n")
    script = (
        "import sys; from pathlib import Path; from earnest import evidence\n"
        f"found = [evidence.Mutant('a.py', 1, {name!a}, 1, 'shop-req-1')]\n"
        "print(evidence._proven(found, Path(sys.argv[1]))[0].code)"
    )
    env = {**os.environ, "LC_ALL": "C", "PYTHONUTF8": "0", "PYTHONCOERCECLOCALE": "0"}
    env["PYTHONPATH"] = os.pathsep.join(sys.path)
    # In this process too: `earnest check` counts no line that only a child process runs.
    assert evidence._proven([evidence.Mutant("a.py", 1, name, 1, "shop-req-1")], observer)[0].code == 1
    done = subprocess.run(
        [sys.executable, "-c", script, str(observer)], env=env, capture_output=True, text=True, check=True, timeout=60
    )
    assert done.stdout == "1\n"


# [utest->earnest-req-103]
def test_a_result_that_is_no_whole_number_is_unreadable():
    assert [evidence._code(code) for code in (None, 0, 1)] == [None, 0, 1]
    for code in ("1", 1.0, True):
        with pytest.raises(TypeError):
            evidence._code(code)


def binding_key(root, index, *nodes):
    """Return the detection key of the requirement when its scenario ran as nodes."""
    source = evidence._KeyInputs(root, replace(index, bdd_nodes=nodes), "mutmut 3.8.0")
    return source.key(index.defined[REQ.key])


# [utest->earnest-req-5]
@pytest.mark.parametrize(
    "name", [f"{BINDING}::TestTotal::test_shop_scn_1", f"{BOUND.node}[XL]"], ids=["method", "parameter"]
)
def test_a_scenario_bound_by_a_method_or_a_named_parameter_gets_a_key(tmp_path, project, name):
    assert binding_key(tmp_path, project, replace(BOUND, node=name))["bdd"][0]["node"] == name


# [utest->earnest-req-5]
def test_a_scenario_without_one_usable_binding_gets_no_key_and_says_why(tmp_path, project):
    for wrong in (replace(BOUND, node=f"{BINDING}::another"), replace(BOUND, scenario=Id("shop", "scn", 9))):
        with pytest.raises(evidence.EvidenceError, match="missing or incompatible BDD binding"):
            binding_key(tmp_path, project, BOUND, wrong)
    spec = tmp_path / "openspec/specs/total/spec.md"
    spec.write_text(spec.read_text() + "#### Scenario: One item\n`shop-scn-2`\n- **WHEN** one\n- **THEN** one\n")
    index = build_index(specs.read(tmp_path), adapters.scan(tmp_path))
    with pytest.raises(evidence.EvidenceError, match="missing or incompatible BDD binding"):
        binding_key(tmp_path, index, BOUND)  # one scenario is paired with no feature
    with pytest.raises(evidence.EvidenceError, match="missing or incompatible BDD binding"):
        binding_key(tmp_path, project, replace(BOUND, node=f"{BINDING}::"))  # a file without a case


# [utest->earnest-req-127]
def test_a_requirement_without_a_linked_case_leaves_the_others_in_the_mutation_run(files_repo, monkeypatch):
    text = EVIDENCE["tests/test_core.py"].replace("def test_size()", "# [utest->shop-req-2]\ndef test_size()")
    repo = files_repo({**EVIDENCE, "tests/test_core.py": text.replace("# [utest->shop-req-1]\n", "")})
    index = scanned(repo)
    regions = [
        Region(Id("shop", "req", 1), "src/pkg/core.py", 3, 3),
        Region(Id("shop", "req", 2), "src/pkg/core.py", 8, 10),
    ]
    runs = []

    def capture(tree, owners, selection):
        runs.append(sorted(owners))
        return evidence._Found()

    monkeypatch.setattr(evidence, "_tool", lambda: "mutmut 3.8.0")
    monkeypatch.setattr(evidence, "_campaign", capture)
    levels = {"shop-req-1": "judged", "shop-req-2": "judged"}
    evidence.gather(repo, measured(index, regions), levels, failing=())
    assert runs == [["shop-req-2"]]


# [utest->earnest-req-60]
def test_a_results_folder_in_the_copy_of_the_test_folder_is_gone_before_the_mutation_run(files_repo, monkeypatch):
    specs_and_tests = {path if path.startswith("openspec/") else f"app/{path}": text for path, text in EVIDENCE.items()}
    repo = files_repo({**specs_and_tests, "earnest.toml": '[pytest]\nfolder = "app"\n'})
    index = scanned(repo)
    copy_project, left = evidence._copy, []

    def keep_results(root, copy, scope):
        copy_project(root, copy, scope)
        write(copy, "app/mutants/src/pkg/core.py.meta", "{}")  # as a `Mutants/` does on a disk that ignores case
        return copy

    def look(tree, owners, selection):
        left.append((tree / "app" / "mutants").exists())
        return evidence._Found()

    monkeypatch.setattr(evidence, "_tool", lambda: "mutmut 3.8.0")
    monkeypatch.setattr(evidence, "_copy", keep_results)
    monkeypatch.setattr(evidence, "_campaign", look)
    code = [Region(Id("shop", "req", 1), "app/src/pkg/core.py", 3, 3)]
    evidence.gather(repo, measured(index, code), {"shop-req-1": "judged"}, failing=())
    assert left == [False]


def recorded_keys(repo, scope="main", parts=()):
    """Ask lint for the key of the first requirement, whose saved entry names these parts as its measured code."""
    index = replace(build_index(specs.read(repo), adapters.scan(repo)), scope=scope)
    entry = {
        "prompt": judge.PROMPT_HASH,
        "model": "stub:unit",
        "schema": judge.SCHEMA_HASH,
        "scope": scope,
        "scenario_ids": ["shop-scn-1"],
        "regions": [
            {"type": kind, "path": path, "first": first, "last": last, "text": ""} for kind, path, first, last in parts
        ],
    }
    recorded = {"requirements": {"shop-req-1": entry}}
    return evidence.keys(repo, index, {"shop-req-1"}, recorded=recorded, version=reporter.VERSION)


CODE = ("impl", "src/pkg/core.py", 3, 3)


# [utest->earnest-req-5]
@pytest.mark.parametrize(
    ("scope", "parts"),
    [("change:first", [CODE]), ("main", [("test", "tests/test_core.py", 5, 6), CODE])],
    ids=["a-change", "tests-listed-first"],
)
def test_lint_finds_the_measured_code_of_a_saved_entry(files_repo, monkeypatch, scope, parts):
    repo = files_repo(EVIDENCE)
    monkeypatch.setattr(evidence, "tool", lambda: "mutmut 3.8.0")
    found = recorded_keys(repo, scope, parts)
    assert found["shop-req-1"]["regions"] == evidence.region_hash(repo, [Region(Id("shop", "req", 1), CODE[1], 3, 3)])


# [utest->earnest-req-5]
@pytest.mark.parametrize(
    "part",
    [
        ("impl", "src/pkg/core.py", 0, 3),
        ("impl", "src/pkg/core.py", 3, 2),
        ("impl", "tests/a.feature", 1, 1),
    ],
    ids=["no-first-line", "ends-before-it-starts", "a-feature"],
)
def test_lint_gives_no_key_for_a_saved_location_that_cannot_be_code(files_repo, monkeypatch, part):
    repo = files_repo({**EVIDENCE, "tests/a.feature": "Feature: A\n  Scenario: Unlinked\n    Then a\n"})
    monkeypatch.setattr(evidence, "tool", lambda: "mutmut 3.8.0")
    assert recorded_keys(repo, parts=[CODE]) != {}
    assert recorded_keys(repo, parts=[CODE, part]) == {}


HASH = "sha256:" + "0" * 64
JEST = {
    "rule": jest_runner.RULE,
    "versions": dict.fromkeys(jest_runner.PACKAGES, "30.0.0"),
    "tests": ["tests/a.test.ts::1:1"],
}


def keeps_extensions(tmp_path, index, change):
    """Return whether a rerun under this key keeps what an earlier entry under the same key holds beyond it."""
    index = replace(index, bdd_nodes=(BOUND,), regions=(*index.regions, Region(REQ, "total.py", 1, 2)))
    key = evidence._KeyInputs(tmp_path, index, "mutmut 3.8.0").key(index.defined[REQ.key])
    fresh = {str(REQ): {"key": change(key), "result": "passed"}}
    held_entry = {str(REQ): {**deepcopy(fresh[str(REQ)]), "details": 1}}
    return "details" in evidence.merged(held_entry, fresh, index, {str(REQ): "judged"})[str(REQ)]


def jest_key(tool="mutmut 3.8.0", **changes):
    return lambda key: {**key, "tool": tool, "jest": {**JEST, **changes}}


MARKS = [{"mark": "0" * 32, "path": "total.py", "digest": HASH}]


# [utest->earnest-req-5]
@pytest.mark.parametrize(
    "change",
    [
        lambda key: {**key, "equivalents": MARKS},
        jest_key(),
        jest_key("jest 30.0.0"),
    ],
    ids=["marks", "jest-beside-python", "jest-alone"],
)
def test_a_well_formed_key_keeps_the_extensions_of_its_entry(tmp_path, project, change):
    assert keeps_extensions(tmp_path, project, change)


# [utest->earnest-req-5]
@pytest.mark.parametrize(
    "change",
    [
        lambda key: {**key, "extra": 1},
        lambda key: {**key, "equivalents": "all"},
        lambda key: {**key, "detection": "older"},
        lambda key: {**key, "tool": "another 1.0"},
        lambda key: {**key, "regions": "sha256:short"},
        lambda key: {**key, "jest": "30.0.0"},
        jest_key(extra=1),
        jest_key(rule="older"),
        jest_key(versions={"jest": "30.0.0"}),
        jest_key(tests={"tests/a.test.ts::1:1": 1}),
        jest_key(tests=[]),
        jest_key(tests=["total.py::test_pair"]),
        jest_key("jest 29.0.0"),
    ],
    ids=[
        "unknown-field",
        "malformed-marks",
        "older-detection",
        "another-tool",
        "no-digest",
        "jest-no-object",
        "jest-unknown-field",
        "jest-older-rule",
        "jest-missing-packages",
        "jest-tests-no-list",
        "jest-no-tests",
        "jest-no-jest-test",
        "jest-of-another-version",
    ],
)
def test_a_malformed_or_outdated_key_keeps_no_extensions(tmp_path, project, change):
    assert not keeps_extensions(tmp_path, project, change)


# [utest->earnest-req-61]
def test_the_survivors_of_a_line_are_listed_together_each_with_why_it_still_counts(files_repo):
    repo = files_repo(REGIONS)
    one, two = survivor(), survivor(name="x_both__mutmut_2", mutated="    return 3")
    doubts = {("shop-req-1", one.fingerprint): "first doubt", ("shop-req-1", two.fingerprint): "second doubt"}
    proof = replace(proven(), mutants=(one, two), doubts=doubts)
    (finding,) = evidence.evidence_failed(repo, scanned(repo), proof)
    assert finding.message == (
        f"`shop-req-1` is not evidenced at {LINES}:8: the mutant x_both__mutmut_1, x_both__mutmut_2 survives the tests"
        " of every requirement: add a test that kills it"
        "; x_both__mutmut_1 turns `return 1` into `return 2`: first doubt"
        "; x_both__mutmut_2 turns `return 1` into `return 3`: second doubt"
    )


# [utest->earnest-req-128]
def test_a_requirement_without_an_own_detection_counts_only_its_own_caught_mutants(files_repo):
    repo = files_repo(REGIONS)
    other = mutant(LINES, 7, 1, "x_both__mutmut_1", subject="shop-req-1")
    own = mutant(LINES, 8, 1, "x_both__mutmut_2", subject="shop-req-2")
    proof = replace(proven(other, own), own={"shop-req-1": True, "shop-req-2": False})
    (finding,) = evidence.evidence_failed(repo, scanned(repo), proof)
    assert finding.message == (
        f"`shop-req-2` is not evidenced at {LINES}:8: its own linked tests catch none of the 1 mutants in its measured"
        " code that the tests of other requirements catch, so nothing shows that they check it: make one of them fail"
        " when this code is wrong"
    )


# [utest->earnest-req-4]
def test_a_run_whose_test_scope_mutmut_does_not_confirm_names_its_requirement(files_repo, monkeypatch):
    repo = files_repo(EVIDENCE)
    launch = evidence._mutate

    def forget(parts, *args):
        launch(parts, *args)
        for part in parts:
            (part.copy / "mutants" / "mutmut-stats.json").unlink()

    monkeypatch.setattr(evidence, "_mutate", forget)
    index = measured(scanned(repo), [Region(Id("shop", "req", 1), "src/pkg/core.py", 3, 3)])
    with pytest.raises(evidence.EvidenceError, match="did not confirm the linked test scope for shop-req-1, so"):
        evidence.gather(repo, index, {"shop-req-1": "judged"}, failing=())
