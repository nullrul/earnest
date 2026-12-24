"""Which tests a tag binds, which cases must pass, what a run may hide, and what stops a mutation run's preparation."""

import json
import os
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from earnest import adapters, evidence
from earnest.index import Id, Index, Item, Link, Region, build_index
from earnest.reporter import Finding
from earnest.specs import Specs
from tests.sarif import write


REQ = "shop-req-1"
OWNER = Id("shop", "req", 1)
ITEM = Item(OWNER, "openspec/specs/shop/spec.md", 9)
TEST_FILE = "tests/test_shop.py"
NODE = f"{TEST_FILE}::test_total"
CALC = "src/pkg/calc.py"
ADD = "def add(a):\n    return a + 1\n"
CODE = [Region(OWNER, "p.py", 5, 8)]
ADVICE = "then add tests or mark a truly equivalent mutant with an `**Equivalent**` line"
NOTHING = "mutation testing can check nothing in the requirement's measured code, so nothing shows its tests check"
NEEDS = "The requirement needs a test that runs code mutation testing can change"


def scanned(root):
    return build_index(Specs(items=(ITEM,)), adapters.scan(root))


def tagged(root, text):
    write(root, TEST_FILE, text)
    return evidence.tagged_tests(root, scanned(root), {("req", 1)})


def required(node=NODE):
    return evidence.RequiredCase(ITEM, "utest", Link("utest", OWNER, TEST_FILE, 1), node)


def run_of(*nodes, scope="main", skipped=()):
    """Make a measurement in which each node passed with a hit, and each skipped node was skipped in setup."""
    phases = tuple(evidence.Phase(node, when, "passed") for node in nodes for when in ("setup", "call", "teardown"))
    phases += tuple(evidence.Phase(node, "setup", "skipped") for node in skipped)
    hits = dict.fromkeys(nodes, frozenset({("total.py", 1)}))
    return evidence.Measurement(Index((ITEM,), (), (), scope=scope), phases, hits, ())


def validate(root, cases, measured):
    return evidence.validate(root, evidence.input_version(root), cases, measured)


def in_c_locale(code, *args):
    """Run code on the copy of Earnest that the tests import, where the locale's encoding is ASCII."""
    env = dict(
        os.environ,
        LC_ALL="C",
        PYTHONUTF8="0",
        PYTHONCOERCECLOCALE="0",
        PYTHONPATH=str(Path(evidence.__file__).parents[1]),
    )
    if env.get("MUTANT_UNDER_TEST") == "stats":  # mutmut's list of the functions used cannot be kept in a child
        del env["MUTANT_UNDER_TEST"]
    command = [sys.executable, "-c", code, *map(str, args)]
    done = subprocess.run(command, env=env, capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


def mutant(subject=REQ):
    return evidence.Mutant("p.py", 6, "p.x_a__mutmut_1", None, subject)


def unmutated(name, line):
    message = (
        f"`{REQ}` stays judged: `{name}` at p.py:{line} is decorated, and mutmut changes no decorated function,"
        " so no test has to catch a change there"
    )
    return Finding("p.py", line, "earnest/unmutated", REQ, message)


def refuse_targets(copy, monkeypatch, stdout, *, code=0, files=("a.py",)):
    """Ask for the targets while mutmut answers stdout, and require the refusal that ends the check with exit 2."""
    done = None if stdout is None else subprocess.CompletedProcess([], code, stdout, b"")
    monkeypatch.setattr(evidence, "_process", lambda *_: done)
    with pytest.raises(evidence.EvidenceError, match=f"could not confirm mutation targets for {REQ}"):
        evidence._targets(copy, REQ, list(files))


# Settings.


# [utest->earnest-req-60]
def test_a_settings_file_that_is_no_toml_is_refused_with_the_parse_fault(tmp_path):
    write(tmp_path, "earnest.toml", "[pytest\n")
    with pytest.raises(evidence.EvidenceError, match=r"earnest\.toml: cannot read it: .*line 1"):
        evidence.settings(tmp_path)


# [utest->earnest-req-60]
def test_a_plain_value_in_place_of_a_table_is_named(tmp_path):
    write(tmp_path, "earnest.toml", "pytest = 3\n")
    with pytest.raises(evidence.EvidenceError, match=r"a plain `pytest`"):
        evidence.settings(tmp_path)


# [utest->earnest-req-60]
def test_an_unknown_key_before_a_valid_table_is_still_refused(tmp_path):
    write(tmp_path, "earnest.toml", "[extra]\n[mutation]\nworkers = 2\n")
    with pytest.raises(evidence.EvidenceError, match=r"not extra"):
        evidence.settings(tmp_path)


# [utest->earnest-req-60]
def test_the_refusal_says_what_can_be_set_and_lists_every_unknown_key(tmp_path):
    write(tmp_path, "earnest.toml", "[other]\n[more]\n")
    with pytest.raises(evidence.EvidenceError) as refused:
        evidence.settings(tmp_path)
    allowed = "only `folder` under `[pytest]`, and `workers` and `time_limit` under `[mutation]`, can be set"
    assert str(refused.value) == f"evidence: earnest.toml: {allowed}, not more, other"


# [utest->earnest-req-60]
def test_an_unknown_plain_key_is_named_once(tmp_path):
    write(tmp_path, "earnest.toml", "other = 1\n")
    with pytest.raises(evidence.EvidenceError, match=r"can be set, not other$"):
        evidence.settings(tmp_path)


# [utest->earnest-req-105]
def test_one_worker_and_a_limit_of_one_second_are_valid_settings(tmp_path):
    write(tmp_path, "earnest.toml", "[mutation]\nworkers = 1\ntime_limit = 1\n")
    assert evidence.settings(tmp_path) == evidence.Settings(".", 1, 1)


# [utest->earnest-req-60]
def test_the_settings_file_is_read_as_utf8_in_any_locale(tmp_path):
    (tmp_path / "earnest.toml").write_bytes("# d\u00e9p\u00f4t\n[mutation]\nworkers = 2\n".encode())
    code = "import sys; from pathlib import Path; from earnest import evidence as e; "
    there = in_c_locale(code + "print(e.settings(Path(sys.argv[1])).workers)", tmp_path)
    assert there == str(evidence.settings(tmp_path).workers) == "2"


# PYTHONPATH.


# [utest->earnest-req-70]
def test_pythonpath_entries_move_into_the_copy_only_for_what_the_copy_holds(tmp_path, monkeypatch):
    project, copy, outside = tmp_path / "project", tmp_path / "copy", tmp_path / "outside"
    for folder in (project / "src", project / "mine", copy / "src", outside):
        folder.mkdir(parents=True)
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join(["src", "mine", str(outside)]))
    assert evidence.python_path(project, copy) == [str(copy / "src"), str(project / "mine"), str(outside)]


# Which tests a tag binds.


# [utest->earnest-req-33]
def test_a_helper_in_a_tagged_region_is_no_test(tmp_path):
    text = "# [utest->shop-req-1]\nLIMIT = 1\n\n\ndef helper():\n    pass\n\n\ndef test_one():\n    pass\n"
    assert tagged(tmp_path, text) == [f"{TEST_FILE}::test_one"]


# [utest->earnest-req-33]
def test_a_tag_on_a_def_line_and_a_one_line_test_at_the_end_are_both_bound(tmp_path):
    text = "def test_one():  # [utest->shop-req-1]\n    pass\n\n\ndef test_two(): pass\n"
    assert tagged(tmp_path, text) == [f"{TEST_FILE}::test_one", f"{TEST_FILE}::test_two"]


# [utest->earnest-req-33]
def test_an_unreadable_test_file_binds_its_functions_and_methods_but_no_nested_def(tmp_path):
    text = (
        "def test_first():  # [utest->shop-req-1]\n"
        "    pass\n"
        "def helper():\n"
        "    pass\n"
        "class TestBox:\n"
        "\n"
        "    def test_method(self):\n"
        "\n"
        "        def test_nested():\n"
        "            pass\n"
        "\n"
        "    async def test_later(self):\n"
        "        pass(\n"
        "def test_last(): pass\n"
    )
    names = ["TestBox::test_later", "TestBox::test_method", "test_first", "test_last"]
    assert tagged(tmp_path, text) == [f"{TEST_FILE}::{name}" for name in names]


# [utest->earnest-req-33]
def test_an_indented_def_in_no_class_is_no_test_of_an_unreadable_file(tmp_path):
    assert tagged(tmp_path, "    # [utest->shop-req-1]\n    def test_one():\n        pass\n") == []


# Which cases must pass.


# [utest->earnest-req-33]
def test_each_of_two_tags_for_one_requirement_binds_its_own_case(tmp_path):
    for name in ("one", "two"):
        write(tmp_path, f"tests/test_{name}.py", f"# [utest->shop-req-1]\ndef test_{name}():\n    pass\n")
    cases = evidence.required_cases(tmp_path, scanned(tmp_path))
    assert sorted(case.node for case in cases) == ["tests/test_one.py::test_one", "tests/test_two.py::test_two"]


# [utest->earnest-req-33]
def test_a_tag_without_a_test_does_not_hide_the_cases_of_later_tags(tmp_path):
    write(tmp_path, "tests/test_one.py", "# [utest->shop-req-1]\nLIMIT = 1\n")
    write(tmp_path, "tests/test_two.py", "\n\n# [utest->shop-req-1]\ndef test_two():\n    pass\n")
    cases = evidence.required_cases(tmp_path, scanned(tmp_path))
    assert [(case.link.path, case.node) for case in cases] == [
        ("tests/test_one.py", None),
        ("tests/test_two.py", "tests/test_two.py::test_two"),
    ]


# [utest->earnest-req-33]
def test_parameters_with_colons_or_brackets_belong_to_their_case(tmp_path):
    result = validate(tmp_path, [required()], run_of(f"{NODE}[x::y]", f"{NODE}[list[int]]"))
    assert not result.blocked, result.findings
    assert [row["node"] for row in result.outcomes] == [f"{NODE}[list[int]]", f"{NODE}[x::y]"]


# [utest->earnest-req-33]
def test_a_name_that_does_not_end_as_a_parameter_keeps_its_brackets():
    assert evidence.test_name("tests/rules.yaml::total [draft] one") == "tests/rules.yaml::total [draft] one"


# [utest->earnest-req-33]
def test_a_skipped_parameter_without_hits_blocks_its_case(tmp_path):
    result = validate(tmp_path, [required()], run_of(f"{NODE}[1]", skipped=[f"{NODE}[2]"]))
    assert result.blocked
    assert any(f"{NODE}[2]" in finding.message for finding in result.findings)


# [utest->earnest-req-33]
def test_the_outcome_of_a_case_that_skipped_after_hits_is_incomplete_under_its_case_number(tmp_path):
    ran = run_of(NODE)
    phases = tuple(replace(p, outcome="skipped") if p.when == "call" else p for p in ran.phases)
    result = validate(tmp_path, [required()], replace(ran, phases=phases))
    assert [(row["case"], row["node"], row["status"]) for row in result.outcomes] == [(0, NODE, "incomplete")]


# [utest->earnest-req-33]
def test_a_case_without_any_link_has_an_incomplete_outcome(tmp_path):
    absent = evidence.RequiredCase(ITEM, "utest", None, None)
    result = validate(tmp_path, [absent], run_of())
    assert result.outcomes == ({"case": 0, "node": "", "status": "incomplete", "hits": 0},)


# [utest->earnest-req-33]
def test_a_tag_without_a_test_is_reported_and_the_cases_after_it_are_still_checked(tmp_path):
    result = validate(tmp_path, [required(node=None), required()], run_of())
    unbound, unrun = result.findings
    assert (unbound.path, unbound.line, unbound.subject) == (TEST_FILE, 1, REQ)
    assert unbound.message.endswith("the required utest tag has no bound test")
    assert NODE in unrun.message


# [utest->earnest-req-42]
def test_validation_is_for_the_main_specs_unless_another_scope_is_named(tmp_path):
    version = evidence.input_version(tmp_path)
    assert not evidence.validate(tmp_path, version, [required()], run_of(NODE)).blocked
    with pytest.raises(evidence.EvidenceError) as refused:
        evidence.validate(tmp_path, version, [required()], run_of(NODE, scope="change:next"))
    assert str(refused.value) == "evidence: the measurement belongs to a different scope"


# [utest->earnest-req-42]
def test_a_change_named_like_an_output_folder_is_validated_with_its_own_inputs(tmp_path):
    write(tmp_path, "openspec/changes/reports/tasks.md", "- [ ] Add the reports\n")
    write(tmp_path, "openspec/changes/reports/specs/shop/spec.md", "## ADDED Requirements\n")
    scope = "change:reports"
    version = evidence.input_version(tmp_path, scope)
    assert not evidence.validate(tmp_path, version, [required()], run_of(NODE, scope=scope), scope).blocked


# [utest->earnest-req-33]
def test_the_only_pytest_suite_of_a_report_is_returned_with_or_without_its_wrapper(tmp_path):
    suite = '<testsuite name="pytest"><properties/><testcase name="test_one"/></testsuite>'
    for text in (suite, f"<testsuites>{suite}</testsuites>", '<testsuite name="pytest"><testcase/></testsuite>'):
        write(tmp_path, "junit.xml", text)
        assert evidence.junit_suite(tmp_path / "junit.xml").get("name") == "pytest"


# [utest->earnest-req-33]
@pytest.mark.parametrize(
    "text",
    ["<testsuites><testsuite/><testsuite/></testsuites>", "<testsuite><testsuite/></testsuite>", "<other/>"],
    ids=["two suites", "nested suite", "another document"],
)
def test_a_report_that_is_not_one_pytest_suite_is_refused(tmp_path, text):
    write(tmp_path, "junit.xml", text)
    with pytest.raises(evidence.EvidenceError) as refused:
        evidence.junit_suite(tmp_path / "junit.xml")
    expected = "evidence: cannot read collected test paths from JUnit report: expected one pytest suite"
    assert str(refused.value) == expected


# [utest->earnest-req-33]
def test_an_absent_report_is_refused_with_the_reason(tmp_path):
    with pytest.raises(evidence.EvidenceError) as refused:
        evidence.junit_suite(tmp_path / "junit.xml")
    assert str(refused.value).startswith("evidence: cannot read collected test paths from JUnit report (")
    assert "junit.xml" in str(refused.value)


# What a run may hide.


# [utest->earnest-req-67]
def test_a_pragma_is_an_error_only_on_a_measured_line(tmp_path):
    pragmas = [("p.py", line, f"pragma{line}") for line in (4, 5, 8, 9)]
    found, nothing = evidence._unchecked(REQ, CODE, [mutant()], (pragmas, {}))
    assert nothing is None
    assert [(f.path, f.line, f.rule, f.subject) for f in found] == [
        ("p.py", 5, "earnest/evidence-failed", REQ),
        ("p.py", 8, "earnest/evidence-failed", REQ),
    ]
    for finding in found:
        assert finding.message.endswith(f"a `# pragma: pragma{finding.line}, {ADVICE}")


# [utest->earnest-req-68]
def test_only_a_decorated_function_with_measured_lines_is_warned_about_beside_a_pragma_error():
    functions = {("p.py", 1): ("outside", [2]), ("p.py", 5): ("a", [7, 6])}
    found, nothing = evidence._unchecked(REQ, CODE, [mutant()], ([("p.py", 5, "hidden")], functions))
    assert nothing is None
    error, warning = found
    assert (error.line, error.rule) == (5, "earnest/evidence-failed")
    assert warning == unmutated("a", 6)


# [utest->earnest-req-69]
@pytest.mark.parametrize("mutants", [[], [mutant("shop-req-2")]], ids=["no mutant", "another requirement's mutant"])
def test_measured_code_without_a_mutant_of_its_requirement_is_an_error(mutants):
    found, nothing = evidence._unchecked(REQ, CODE, mutants, ([], {}))
    assert found == []
    assert (nothing.path, nothing.line, nothing.subject) == ("p.py", 5, REQ)
    assert nothing.message.endswith(f": {NOTHING} anything. {NEEDS}")


# [utest->earnest-req-69]
def test_the_error_of_nothing_to_mutate_names_each_decorated_function():
    functions = {("p.py", 5): ("a", [6]), ("p.py", 7): ("b", [7])}
    _, nothing = evidence._unchecked(REQ, CODE, [], ([], functions))
    why = "mutmut changes no decorated function, and here that is `a` at p.py:6, `b` at p.py:7"
    assert nothing.message.endswith(f": {NOTHING} anything: {why}. {NEEDS}")


# Preparing a mutation run.


# [utest->earnest-req-4]
@pytest.mark.parametrize(
    "answered",
    [
        "not JSON",
        "[]",
        '{"a.py": 1}',
        '{"a.py": ["def (", []]}',
        '{"a.py": ["def x_f__mutmut_1():\\n    pass\\n", ["a.x_f__mutmut_1"]]}',
    ],
    ids=["no JSON", "no object", "no pair", "no Python", "no original function"],
)
def test_an_unusable_answer_of_mutmut_is_an_incomplete_run(tmp_path, monkeypatch, answered):
    write(tmp_path, "a.py", "def f():\n    pass\n")
    refuse_targets(tmp_path, monkeypatch, answered.encode())


# [utest->earnest-req-4]
def test_a_file_that_the_copy_lacks_is_an_incomplete_run(tmp_path, monkeypatch):
    refuse_targets(tmp_path, monkeypatch, json.dumps({"gone.py": ["", []]}).encode(), files=["gone.py"])


# [utest->earnest-req-4]
def test_a_failed_or_timed_out_mutmut_is_an_incomplete_run_whatever_it_printed(tmp_path, monkeypatch):
    write(tmp_path, "a.py", "")
    refuse_targets(tmp_path, monkeypatch, b'{"a.py": ["", []]}', code=1)
    refuse_targets(tmp_path, monkeypatch, None)


# [utest->earnest-req-4]
def test_mutant_names_that_do_not_fit_the_generated_code_are_an_incomplete_run(tmp_path):
    write(tmp_path, "a.py", ADD)
    with pytest.raises(evidence.EvidenceError) as refused:
        evidence._variants(tmp_path, "a.py", ADD, ["a.x_add__mutmut_1"], REQ)
    expected = "evidence: mutmut's names for a.py do not match the generated variants, so its run is incomplete"
    assert str(refused.value) == expected


def package(root):
    """Write a copy of a project with a package, a class and a module that would shadow one the standard library has."""
    write(root, "src/pkg/__init__.py", "# d\u00e9p\u00f4t\ndef start(n):\n    return n + 1\n")
    write(root, CALC, f"{ADD}\n\nclass Box:\n    def size(self):\n        return 2 - 1\n")
    write(root, "json.py", "raise ImportError('the project has a module of this name')\n")
    return ["src/pkg/__init__.py", CALC]


# [utest->earnest-req-4]
def test_mutmut_predicts_each_change_of_the_copy_at_its_line_and_no_other_run_reaches_it(tmp_path, monkeypatch):
    files = package(tmp_path / "copy")
    write(tmp_path, "coverage.rc", f"[run]\ndata_file = {tmp_path / 'leaked'}\n")
    monkeypatch.setenv("COVERAGE_PROCESS_START", str(tmp_path / "coverage.rc"))  # a coverage run of the caller
    found = evidence._targets(tmp_path / "copy", REQ, files)
    assert not list(tmp_path.glob("leaked*"))
    mutants = [each for _, listed in found.values() for each in listed]
    assert {each.subject for each in mutants} == {REQ}
    changes = {(each.path, each.line, *each.edit) for each in mutants}
    assert ("src/pkg/__init__.py", 3, "return n + 1", "return n - 1") in changes
    assert (CALC, 2, "return a + 1", "return a - 1") in changes
    assert (CALC, 7, "return 2 - 1", "return 2 + 1") in changes


# [utest->earnest-req-4]
def test_the_caller_of_the_mutant_prediction_reads_the_sources_as_utf8_in_any_locale(tmp_path):
    # Only the reads in the process that calls _targets are checked: its mutmut child is in UTF-8 mode anyway.
    files = package(tmp_path)
    code = "import sys; from pathlib import Path; from earnest import evidence as e; "
    code += "print(len(e._targets(Path(sys.argv[1]), 'shop-req-1', sys.argv[2:])))"
    assert in_c_locale(code, tmp_path, *files) == str(len(evidence._targets(tmp_path, REQ, files))) == "2"
