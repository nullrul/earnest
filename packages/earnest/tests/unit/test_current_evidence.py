"""The evidence policy checks each named case against the same project inputs."""

import os
from copy import deepcopy
from dataclasses import replace

import pytest

from earnest import adapters, evidence, specs, structural
from earnest.index import BddExample, BddNode, Id, Index, Item, Link, Region, build_index
from tests.bdd_support import pair
from tests.open_changes_support import delta, section, tasks
from tests.sarif import write
from tests.spec_text import HEAD, requirement


SPEC = "openspec/specs/total/spec.md"
REQ = Id("shop", "req", 1)
SCN = Id("shop", "scn", 1)
FEATURE = "tests/shop_scn_1.feature"
BINDING = "tests/test_shop_scn_1.py"
BOUND = BddNode(REQ, SCN, 4, f"{BINDING}::test_shop_scn_1", (BINDING,))
UNIT = "test_total.py::test_pair"
SECOND = "test_total.py::test_empty"
INTEGRATION = "test_order.py::test_order"
HITS = frozenset({("total.py", 2)})
PHASES = ("setup", "call", "teardown")


@pytest.fixture
def project(tmp_path):
    spec = tmp_path / SPEC
    spec.parent.mkdir(parents=True)
    spec.write_text(
        "## Requirements\n### Requirement: Total\n`shop-req-1`\nNeeds: utest, itest\n"
        "The total SHALL equal the sum of the prices.\n"
        "#### Scenario: Two items\n`shop-scn-1`\n- **WHEN** prices are 1 and 2\n- **THEN** the total is 3\n"
    )
    (tmp_path / "total.py").write_text("def total(prices):\n    return sum(prices)\n")
    (tmp_path / "test_total.py").write_text(
        "from total import total\n# [utest->shop-req-1]\n"
        "def test_pair():\n    assert total([1, 2]) == 3\n"
        "def test_empty():\n    assert total([]) == 0\n"
    )
    (tmp_path / "test_order.py").write_text(
        "from total import total\n# [itest->shop-req-1]\ndef test_order():\n    assert total([4]) == 4\n"
    )
    pair(tmp_path, "shop-scn-1", "Two items", imports="from total import total", assertion="assert total([1, 2]) == 3")
    return build_index(specs.read(tmp_path), adapters.scan(tmp_path))


def passes(node):
    return tuple(evidence.Phase(node, when, "passed") for when in PHASES)


def passing_run(index, *bindings, tagged=(UNIT, SECOND, INTEGRATION)):
    """Make independent passing phase and hit records on the measured copy of the index."""
    nodes = (*tagged, *(binding.node for binding in bindings))
    return evidence.Measurement(
        replace(index, bdd_nodes=bindings),
        tuple(phase for node in nodes for phase in passes(node)),
        dict.fromkeys(nodes, HITS),
        (),
    )


def validate_run(root, index, measured):
    required = evidence.required_cases(root, index)
    return evidence.validate(root, evidence.input_version(root, index.scope), required, measured, index.scope)


def check_order(root, index, phases, hits):
    regular = passing_run(index, BOUND, tagged=(UNIT, SECOND))
    measured = replace(regular, phases=regular.phases + phases, hits={**regular.hits, **hits})
    return validate_run(root, index, measured)


def assert_order_error(result):
    assert result.blocked
    assert not result.empty
    assert any(
        finding.level == "error"
        and (finding.path, finding.line) == ("test_order.py", 2)
        and INTEGRATION in finding.message
        for finding in result.findings
    )


# [utest->earnest-req-33]
def test_one_tag_can_require_two_distinct_unit_passes_alongside_integration(tmp_path, project):
    unit = Link("utest", REQ, "test_total.py", 2)
    order = Link("itest", REQ, "test_order.py", 2)
    item = project.defined[REQ.key]
    (match,) = project.pairing.pairs
    assert match.case.examples == (BddExample(4, "Two items", ("shop-scn-1 holds",)),)
    assert set(evidence.required_cases(tmp_path, project)) == {
        evidence.RequiredCase(item, "utest", unit, UNIT),
        evidence.RequiredCase(item, "utest", unit, SECOND),
        evidence.RequiredCase(item, "itest", order, INTEGRATION),
        evidence.RequiredCase(item, "bdd", None, None, match, match.case.examples[0]),
    }


# [utest->earnest-req-33]
def test_missing_default_and_explicit_kinds_block_even_with_no_named_cases(tmp_path):
    default = Item(REQ, SPEC, 2)
    explicit = Item(Id("shop", "req", 2), SPEC, 12, ("itest",))
    index = Index((default, explicit), (), ())
    required = evidence.required_cases(tmp_path, index)
    assert set(required) == {
        evidence.RequiredCase(default, "utest", None, None),
        evidence.RequiredCase(explicit, "itest", None, None),
    }
    measured = evidence.Measurement(index, (), {}, ())
    result = evidence.validate(tmp_path, evidence.input_version(tmp_path), required, measured)
    assert result.blocked
    assert not result.empty


# [utest->earnest-req-33]
def test_a_required_tag_without_a_case_is_still_an_obligation(tmp_path):
    item = Item(REQ, SPEC, 2)
    (tmp_path / "test_total.py").write_text("# [utest->shop-req-1]\n")
    index = build_index(specs.Specs(items=(item,)), adapters.scan(tmp_path))
    required = evidence.required_cases(tmp_path, index)
    (case,) = required
    assert case == evidence.RequiredCase(item, "utest", Link("utest", REQ, "test_total.py", 1), None)
    measured = evidence.Measurement(index, (), {}, ())
    result = evidence.validate(tmp_path, evidence.input_version(tmp_path), required, measured)
    assert result.blocked
    assert any((finding.path, finding.line) == ("test_total.py", 1) for finding in result.findings)


# [utest->earnest-req-33]
def test_unlinked_skip_needs_no_measurement_after_all_required_passes(tmp_path, project):
    optional = "test_extra.py::test_extra"
    skip = (evidence.Phase(optional, "setup", "skipped"), evidence.Phase(optional, "teardown", "passed"))
    result = check_order(tmp_path, project, passes(INTEGRATION) + skip, {INTEGRATION: HITS})
    assert result == evidence.Validation(False, (), {})


# [utest->earnest-req-33]
def test_a_case_without_results_cannot_borrow_a_pass_from_another_file(tmp_path, project):
    other = "test_other.py::test_order"
    assert_order_error(check_order(tmp_path, project, (), {}))
    assert_order_error(check_order(tmp_path, project, passes(other), {INTEGRATION: HITS}))


# [utest->earnest-req-33]
def test_a_passing_unit_case_cannot_cover_for_its_absent_sibling(tmp_path, project):
    required = evidence.required_cases(tmp_path, project)
    measured = passing_run(project, BOUND, tagged=(UNIT, INTEGRATION))
    result = evidence.validate(tmp_path, evidence.input_version(tmp_path), required, measured)
    assert result.blocked
    assert any(SECOND in finding.message for finding in result.findings)


# [utest->earnest-req-33]
def test_each_required_phase_must_be_present_even_with_hits(tmp_path, project):
    for missing in PHASES:
        phases = tuple(phase for phase in passes(INTEGRATION) if phase.when != missing)
        assert_order_error(check_order(tmp_path, project, phases, {INTEGRATION: HITS}))


# [utest->earnest-req-33]
def test_skip_or_failure_in_any_required_phase_prevents_credit(tmp_path, project):
    for when in PHASES:
        for outcome in ("skipped", "failed"):
            phases = tuple(
                evidence.Phase(INTEGRATION, phase, outcome if phase == when else "passed")
                for phase in PHASES
                if when != "setup" or phase != "call"
            )
            result = check_order(tmp_path, project, phases, {INTEGRATION: HITS})
            assert_order_error(result)
            reason = "skip" if outcome == "skipped" else "fail"
            assert any(reason in finding.message.lower() for finding in result.findings)


# [utest->earnest-req-33]
def test_a_passing_case_needs_its_own_measurement(tmp_path, project):
    for hits in ({}, {"test_other.py::test_order": HITS}):
        assert_order_error(check_order(tmp_path, project, passes(INTEGRATION), hits))


# [utest->earnest-req-33]
def test_measured_zero_is_a_gap_even_when_a_sibling_hits_code(tmp_path, project):
    required = evidence.required_cases(tmp_path, project)
    passed = passing_run(project, BOUND)
    measured = replace(passed, hits={**passed.hits, SECOND: frozenset()})
    result = evidence.validate(tmp_path, evidence.input_version(tmp_path), required, measured)
    assert result.blocked
    assert result.empty == {REQ: (SECOND,)}


def assert_bdd_error(result, line):
    assert result.blocked
    assert not result.empty
    (finding,) = result.findings
    assert (finding.rule, finding.level) == ("earnest/evidence-failed", "error")
    assert (finding.path, finding.line) == (FEATURE, line)
    assert str(SCN) in finding.message


# [utest->earnest-req-33]
@pytest.mark.parametrize(
    "bindings",
    [
        (),
        (replace(BOUND, owner=Id("shop", "req", 2)),),
        (replace(BOUND, scenario=Id("shop", "scn", 2)),),
        (replace(BOUND, example=5),),
        (BOUND, BOUND),
        (BOUND, replace(BOUND, node=f"{BINDING}::another")),
    ],
    ids=["absent", "another-owner", "another-scenario", "another-line", "repeated", "ambiguous"],
)
def test_a_passing_case_needs_exactly_one_binding_to_its_own_scenario(tmp_path, project, bindings):
    passed = passing_run(project, BOUND)
    assert validate_run(tmp_path, project, passed) == evidence.Validation(False, (), {})
    wrong = replace(passed, index=replace(project, bdd_nodes=bindings))
    assert_bdd_error(validate_run(tmp_path, project, wrong), 4)


OUTLINE = """Feature: Totals

  @shop-scn-1
  Scenario Outline: Two items
    Then prices 1 and <price> total <result>

    Examples:
      | price | result |
"""
ROW1 = "      | 2     | 3      |\n"
ROW2 = "      | 3     | 4      |\n"
LEFT = replace(BOUND, example=9, node=f"{BOUND.node}[2-3]")
RIGHT = replace(BOUND, example=10, node=f"{BOUND.node}[3-4]")


@pytest.fixture
def outline(tmp_path, project):
    write(tmp_path, FEATURE, OUTLINE + ROW1 + ROW2)
    write(
        tmp_path,
        BINDING,
        """from pytest_bdd import parsers, scenario, then
from total import total

@scenario("shop_scn_1.feature", "Two items")
def test_shop_scn_1():
    pass

@then(parsers.parse("prices 1 and {price:d} total {result:d}"))
def price_total(price, result):
    assert total([1, price]) == result
""",
    )
    return build_index(specs.read(tmp_path), adapters.scan(tmp_path))


# [utest->earnest-req-33]
def test_examples_are_required_before_any_measurement_exists(tmp_path, outline):
    assert not outline.bdd_nodes
    (match,) = outline.pairing.pairs
    owner = outline.defined[REQ.key]
    required = evidence.required_cases(tmp_path, outline)
    assert [case for case in required if case.kind == "bdd"] == [
        evidence.RequiredCase(owner, "bdd", None, None, match, BddExample(9, "Two items", ("prices 1 and 2 total 3",))),
        evidence.RequiredCase(
            owner, "bdd", None, None, match, BddExample(10, "Two items", ("prices 1 and 3 total 4",))
        ),
    ]
    passed = passing_run(outline, LEFT, RIGHT)
    assert validate_run(tmp_path, outline, passed) == evidence.Validation(False, (), {})
    assert_bdd_error(validate_run(tmp_path, outline, passing_run(outline, LEFT)), 10)
    repeated = replace(outline, bdd_nodes=(LEFT, replace(RIGHT, node=LEFT.node)))
    assert validate_run(tmp_path, outline, replace(passed, index=repeated)).blocked


# [utest->earnest-req-33]
@pytest.mark.parametrize("when", PHASES)
def test_every_example_requires_one_passing_result_for_each_phase(tmp_path, outline, when):
    passed = passing_run(outline, LEFT, RIGHT)
    selected = evidence.Phase(RIGHT.node, when, "passed")
    others = tuple(phase for phase in passed.phases if phase != selected)
    for result in (
        (),
        (selected, selected),
        (replace(selected, outcome="failed"),),
        (replace(selected, outcome="skipped"),),
    ):
        measured = replace(passed, phases=others + result)
        assert_bdd_error(validate_run(tmp_path, outline, measured), 10)


# [utest->earnest-req-33]
def test_an_example_needs_its_own_full_node_pass_and_hits(tmp_path, outline):
    passed = passing_run(outline, LEFT, RIGHT)
    no_result = replace(passed, phases=tuple(p for p in passed.phases if p.node != RIGHT.node))
    no_hits = replace(passed, hits={k: v for k, v in passed.hits.items() if k != RIGHT.node})
    for measured in (no_result, no_hits, replace(passed, failing=(RIGHT.node,))):
        assert_bdd_error(validate_run(tmp_path, outline, measured), 10)

    zero = replace(passed, hits={**passed.hits, RIGHT.node: frozenset()})
    result = validate_run(tmp_path, outline, zero)
    assert result.blocked
    assert not result.findings
    (gap,) = structural.measured(outline, structural.traced(outline), result.empty)
    assert (gap.rule, gap.path, gap.line) == ("earnest/gap", SPEC, 2)
    assert RIGHT.node in gap.message
    assert LEFT.node not in gap.message


# [utest->earnest-req-33]
@pytest.mark.parametrize("rows", ["", ROW1 + ROW1], ids=["empty", "indistinguishable"])
def test_an_unusable_outline_cannot_drop_its_obligation(tmp_path, outline, rows):
    write(tmp_path, FEATURE, OUTLINE + rows)
    index = build_index(specs.read(tmp_path), adapters.scan(tmp_path))
    (match,) = index.pairing.pairs
    assert match.case.examples == ()
    required = evidence.required_cases(tmp_path, index)
    assert [case for case in required if case.kind == "bdd"] == [
        evidence.RequiredCase(index.defined[REQ.key], "bdd", None, None, match, None)
    ]
    assert_bdd_error(validate_run(tmp_path, index, passing_run(index, LEFT, RIGHT)), 4)


# [utest->earnest-req-33]
@pytest.mark.parametrize("state", ["missing", "mismatched", "retired"])
def test_only_retiring_the_scenario_removes_its_obligation_during_authoring(tmp_path, project, state):
    original = (tmp_path / SPEC).read_text()
    extra = "#### Scenario: No items\n`shop-scn-2`\n- **WHEN** there are no prices\n- **THEN** the total is zero\n"
    if state == "retired":
        write(tmp_path, SPEC, original + "\n" + extra)
        pair(tmp_path, "shop-scn-2", "No items", imports="from total import total", assertion="assert total([]) == 0")
        edited = original
    else:
        edited = original + "\n" + extra
        if state == "mismatched":
            pair(tmp_path, "shop-scn-2", "Two more items")
    write(tmp_path, delta("revise", "total"), section("MODIFIED", edited.removeprefix("## Requirements\n")))
    write(tmp_path, tasks("revise"), "- [ ] Verify the total\n")
    index = build_index(specs.read(tmp_path, "revise"), adapters.scan(tmp_path))
    assert index.unfinished
    assert not index.invalid
    required = evidence.required_cases(tmp_path, index)
    absent = [case for case in required if case.kind == "bdd" and case.pair is None]
    result = validate_run(tmp_path, index, passing_run(index, BOUND))
    if state == "retired":
        assert absent == []
        assert result == evidence.Validation(False, (), {})
    else:
        assert absent == [evidence.RequiredCase(index.defined[REQ.key], "bdd", None, None)]
        assert result == evidence.Validation(True, (), {})  # Structural checks already locate the missing link.
    expected = "earnest/gap" if state == "mismatched" else "earnest/pending"
    assert any(f.rule == expected and f.subject == "shop-scn-2" for f in structural.check(index))


# [utest->earnest-req-33]
def test_edits_to_measured_inputs_invalidate_an_otherwise_complete_pass(tmp_path, project):
    (tmp_path / "pytest.ini").write_text("[pytest]\n")
    version = evidence.input_version(tmp_path)
    required = evidence.required_cases(tmp_path, project)
    measured = passing_run(project, BOUND)
    (tmp_path / ".earnest").mkdir()
    (tmp_path / ".earnest/assessment.json").write_text("{}")
    assert not evidence.validate(tmp_path, version, required, measured).blocked
    for name in (SPEC, "test_order.py", "total.py", "pytest.ini", FEATURE, BINDING):
        path = tmp_path / name
        before = path.read_text()
        path.write_text(before + "# edit\n")
        with pytest.raises(evidence.EvidenceError, match=r"(?i)chang"):
            evidence.validate(tmp_path, version, required, measured)
        path.write_text(before)
        assert evidence.input_version(tmp_path) == version


# [utest->earnest-req-33]
@pytest.mark.parametrize(
    "path",
    ["tests/data/expected.json", "test/prices.csv", "fixtures/.samples/amount", "expected.json", "golden/atlas.json"],
)
@pytest.mark.parametrize("edited", ["project", "copy"])
def test_required_fixture_data_is_bound_to_the_run(files_repo, tmp_path, path, edited):
    repo = files_repo(
        {
            SPEC: HEAD + requirement(statement="The total SHALL equal the sum of the prices."),
            "total.py": "def total(prices):\n    return sum(prices)\n",
            "test_total.py": (
                "from pathlib import Path\nfrom total import total\n# [utest->shop-req-1]\n"
                f"def test_pair():\n    assert total([1, 2]) == int(Path({path!r}).read_text())\n"
            ),
            path: "3\n",
        }
    )
    pair(repo, "shop-scn-1", "Work works", imports="from total import total", assertion="assert total([1, 2]) == 3")
    index = build_index(specs.read(repo), adapters.scan(repo))
    assert [(case.kind, case.node) for case in evidence.required_cases(repo, index)] == [("utest", UNIT), ("bdd", None)]
    version = evidence.input_version(repo)
    copy = evidence._copy(repo, tmp_path / "copy")
    evidence.verify_inputs(copy, version)
    target = repo if edited == "project" else copy
    (target / path).write_text("4\n")
    with pytest.raises(evidence.EvidenceError, match="inputs changed"):
        evidence.verify_inputs(target, version)


# [utest->earnest-req-33]
def test_fixture_inventory_ignores_generated_outputs_and_private_files(files_repo, tmp_path):
    repo = files_repo({"tests/data/expected.json": "3\n"})
    version = evidence.input_version(repo)
    excluded = [
        "tests/build/data.json",
        "tests/dist/generated.py",
        "tests/.earnest/assessment.json",
        "tests/.pytest_cache/v/cache/nodeids",
        "tests/cache/CACHEDIR.TAG",
        "tests/cache/result.csv",
        "tests/data/.env",
        "tests/data/.env.local",
        "tests/reports/results.json",
        "golden/.private.json",
        "golden/.private/settings.json",
        "golden/credentials.json",
        "golden/key.pem",
        "reports/results.json",
        "check.sarif",
        ".coverage",
        "coverage.xml",
        "coverage.json",
        "junit.xml",
    ]
    files_repo(dict.fromkeys(excluded, "generated\n"))
    evidence.verify_inputs(repo, version)
    evidence.verify_inputs(evidence._copy(repo, tmp_path / "copy"), version)


def assert_spec_is_bound(repo, path, tmp_path):
    assert specs.read(repo).items[0].path == path
    version = evidence.input_version(repo)
    copy = evidence._copy(repo, tmp_path / "copy")
    changed = HEAD + requirement(statement="The system SHALL reject the request.")
    (repo / path).write_text(changed)
    with pytest.raises(evidence.EvidenceError, match="inputs changed"):
        evidence.verify_inputs(repo, version)

    assert (copy / path).read_text() == HEAD + requirement()
    evidence.verify_inputs(copy, version)
    (copy / path).write_text(changed)
    with pytest.raises(evidence.EvidenceError, match="inputs changed"):
        evidence.verify_inputs(copy, version)


# [utest->earnest-req-33]
def test_a_main_spec_in_a_capability_named_build_is_bound_to_the_run(files_repo, tmp_path):
    path = "openspec/specs/build/spec.md"
    repo = files_repo({path: HEAD + requirement()})
    assert_spec_is_bound(repo, path, tmp_path)


# [utest->earnest-req-33]
@pytest.mark.skipif(os.name == "nt", reason="symlinks")
def test_a_linked_specs_directory_binds_the_main_spec_at_its_logical_path(files_repo, tmp_path):
    repo = files_repo({"shared/total/spec.md": HEAD + requirement()})
    (repo / "openspec").mkdir()
    (repo / "openspec/specs").symlink_to(repo / "shared", target_is_directory=True)
    assert_spec_is_bound(repo, SPEC, tmp_path)


# [utest->earnest-req-33]
@pytest.mark.skipif(os.name == "nt", reason="symlinks")
@pytest.mark.parametrize("target", ["shared/total/spec.md", "docs/total.md"], ids=["spec", "markdown"])
def test_a_linked_main_spec_binds_an_in_project_spec_file_at_its_logical_path(files_repo, tmp_path, target):
    repo = files_repo({target: HEAD + requirement()})
    (repo / SPEC).parent.mkdir(parents=True)
    (repo / SPEC).symlink_to(repo / target)
    assert_spec_is_bound(repo, SPEC, tmp_path)


# [utest->earnest-req-33]
@pytest.mark.skipif(os.name == "nt", reason="symlinks")
def test_a_main_spec_link_outside_the_project_is_refused_before_copying(tmp_path):
    repo = tmp_path / "repo"
    target = tmp_path / "spec.md"
    target.write_text(HEAD + requirement())
    (repo / SPEC).parent.mkdir(parents=True)
    (repo / SPEC).symlink_to(target)
    with pytest.raises(evidence.EvidenceError, match=r"cannot verify linked input openspec/specs/total/spec\.md"):
        evidence.input_version(repo)
    with pytest.raises(evidence.EvidenceError, match=r"cannot verify linked input openspec/specs/total/spec\.md"):
        evidence._copy(repo, tmp_path / "copy")
    assert not (tmp_path / "copy").exists()


# [utest->earnest-req-34]
def test_merged_evidence_keeps_extensions_only_for_the_same_valid_key_and_result(tmp_path, project):
    index = replace(
        project,
        bdd_nodes=(BOUND,),
        links=(*project.links, Link("impl", REQ, "total.py", 2)),
        regions=(*project.regions, Region(REQ, "total.py", 1, 2)),
    )
    req = str(REQ)
    levels = {req: "judged"}
    key = evidence._KeyInputs(tmp_path, index, "mutmut 3.8.0").key(index.defined[REQ.key])
    passed = {"key": key, "result": "passed"}
    details = {"details": {"detected": [2]}}
    unrelated = {"shop-req-2": {**passed, "note": "untouched"}}
    missing = {"result": "passed"}
    malformed = {"key": "invalid", "result": "passed"}
    empty = {"key": {}, "result": "passed"}
    for previous, current, retained in (
        (passed, passed, details),
        (passed, {**passed, "result": "failed"}, {}),
        (passed, {**passed, "key": {**key, "tool": "mutmut 3.9.0"}}, {}),
        (missing, passed, {}),
        (malformed, passed, {}),
        (missing, missing, {}),
        (malformed, malformed, {}),
        (empty, empty, {}),
    ):
        held = deepcopy({req: {**previous, **details}, **unrelated})
        fresh = deepcopy({req: current})
        assert evidence.merged(held, fresh, index, levels) == {req: {**current, **retained}, **unrelated}
        assert held == {req: {**previous, **details}, **unrelated}
        assert fresh == {req: current}
        assert evidence.merged(held, {}, index, levels) == unrelated
