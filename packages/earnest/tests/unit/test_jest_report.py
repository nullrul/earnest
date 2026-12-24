"""The report of the Jest bridge is read only as far as it fits the request and the original files."""

import io
import json
from copy import deepcopy

import pytest

from earnest import evidence, jest_runner
from tests.jest_support import PACKAGES
from tests.sarif import write


BINDING = "sha256:" + "a" * 64
SRC, TEST, STEPS = "src/a.ts", "tests/a.test.ts", "tests/a.steps.test.ts"
FILES = {
    SRC: "export function f(a: number) {\n  return a < 1;\n}\n",
    TEST: '// [utest->shop-req-1]\ntest("one", () => {});\nexpect(1);\n',
    STEPS: 'earnestScenario("tests/a.feature", "shop-scn-1", 4, []);\n',
}
NODE = f"{TEST}::2:1"
BELOW = {"path": SRC, "line": 2, "column": 12, "operator": "<", "replacement": ">="}
ROW = {"path": "tests/a.feature", "id": "shop-scn-1", "example": 3}
EXPECTED = {**ROW, "line": 3, "title": "Work works", "steps": ["it works"]}


def case(node=NODE, **changes):
    file, _, place = node.partition("::")
    line, column = place.partition("[")[0].split(":")
    return {
        "node": node,
        "file": file,
        "line": int(line),
        "column": int(column),
        "origin": [int(line)],
        "title": "a case",
        "status": "passed",
        "phase": None,
        "assertion": False,
        "message": "",
        "hits": {SRC: [1, 2]},
        "context": {},
        "excluded": {},
        "sites": [dict(BELOW)],
        "feature": None,
        "loaded": [],
        **changes,
    }


def execution(**changes):
    """Report one example of a feature, registered at the only call of its file."""
    feature = {**EXPECTED, "completed": ["it works"], **changes}
    return case(f"{STEPS}::1:1[{feature['example']}]", feature=feature)


class Run:
    """One request against files on disk, and the report that a bridge would answer it with."""

    def __init__(
        self,
        folder,
        files=None,
        *,
        selected=None,
        features=(EXPECTED,),
        required=(),
        tagged=None,
        declared=None,
        own_fit=(),
    ):
        """Write the files, read them as the reader does before a run, and prepare a report that it accepts."""
        self.root, self.output = folder / "copy", folder / "result.json"
        files = {**FILES, **(files or {})}
        for path, text in files.items():
            if isinstance(text, bytes):
                (self.root / path).parent.mkdir(parents=True, exist_ok=True)
                (self.root / path).write_bytes(text)
            else:
                write(self.root, path, text)
        tests = tuple(path for path in files if path.startswith("tests/"))
        inputs = jest_runner.Inputs(
            self.root,
            "version",
            "main",
            tests,
            (SRC,),
            tuple(features),
            frozenset(required),
            tagged or {},
            declared or {},
            frozenset(own_fit),
        )
        request = {"binding": BINDING, "tests": list(tests), "selected": selected, "mutation": None}
        self.reader = jest_runner._Reader(self.root, inputs, request, dict(PACKAGES))
        self.data = {
            "binding": BINDING,
            "mutation": None,
            "versions": dict(PACKAGES),
            "failures": [],
            "inventory": {SRC: [1, 2, 3]},
            "cases": [case()],
        }
        if selected is None:
            self.data["sources"] = {SRC: {"loaded": [], "lines": [1, 2, 3], "mixed": []}}

    def read(self, **changes):
        """Let the reader read the accepted report with these keys changed."""
        return self.read_text(json.dumps({**self.data, **changes}, ensure_ascii=False))

    def read_text(self, report):
        self.output.write_text(report, encoding="utf-8")
        return self.reader.read(self.output)

    def one(self, row):
        (found,) = self.read(cases=[row])
        return found

    def refusal(self, **changes):
        with pytest.raises(evidence.EvidenceError) as error:
            self.read(**changes)
        return str(error.value).removeprefix("jest: ")


def of_case(**changes):
    return {"cases": [case(**changes)]}


def of_site(**changes):
    return of_case(sites=[{**BELOW, **changes}])


def of_feature(**changes):
    row = execution()
    row["feature"].update(changes)
    return {"cases": [row]}


def of_source(**changes):
    return {"sources": {SRC: {"loaded": [], "lines": [1, 2, 3], "mixed": [], **changes}}}


def of_failure(**changes):
    return {"failures": [{"file": TEST, "message": "no parse", **changes}]}


MALFORMED = {
    "failures": ({"failures": 1}, "the failures is no list"),
    "failure": ({"failures": [1]}, "the failure is no object"),
    "failed file": (of_failure(file=1), "the file is no text"),
    "failed message": (of_failure(message=1), "the message is no text"),
    "versions": ({"versions": 1}, "the versions is no object"),
    "inventory": ({"inventory": 1}, "the inventory is no object"),
    "inventory file": ({"inventory": {SRC: 1}}, "the inventory is no list"),
    "inventory line": ({"inventory": {SRC: [-1]}}, "the inventory line is no number: -1"),
    "line zero": ({"inventory": {SRC: [0]}}, f"the inventory has a line outside {SRC}: 0 to 0"),
    "line past the end": ({"inventory": {SRC: [4]}}, f"the inventory has a line outside {SRC}: 4 to 4"),
    "case": ({"cases": [1]}, "the case is no object"),
    "file": (of_case(file=1), "the file is no text"),
    "node": ({"cases": [case() | {"node": 1}]}, "the node is no text"),
    "title": (of_case(title=1), "the title is no text"),
    "origin": (of_case(origin=1), "the origin is no list"),
    "origin line": (of_case(origin=["4"]), "the origin is no number: '4'"),
    "location line": (of_case(line="2"), "the location line is no number: '2'"),
    "location column": (of_case(column="1"), "the location column is no number: '1'"),
    "status": (of_case(status="odd"), "unknown status 'odd'"),
    "phase": (of_case(status="failed", phase="odd"), "unknown phase 'odd'"),
    "hits file": (of_case(hits={SRC: 1}), "the hits is no list"),
    "hit": (of_case(hits={SRC: ["1"]}), "the hits line is no number: '1'"),
    "context": (of_case(context=1), "the context is no object"),
    "context file": (of_case(context={SRC: 1}), "the context is no list"),
    "message": (of_case(message=1), "the message is no text"),
    "NUL in a text": (of_case(message="a\0b"), "the message is no text"),
    "loaded": (of_case(loaded=1), "the loaded files is no list"),
    "loaded file": (of_case(loaded=[1]), "the loaded files is no text"),
    "excluded": (of_case(excluded=1), "the excluded arms are no object"),
    "excluded file": (of_case(excluded={SRC: 1}), "the excluded arms is no list"),
    "excluded arm": (of_case(excluded={SRC: [1]}), "the excluded arm is no list"),
    "excluded part": (of_case(excluded={SRC: [["a", 2]]}), "the excluded arm is no number: 'a'"),
    "excluded without a hit": (
        of_case(excluded={"src/b.ts": [[0, 1]]}),
        "an excluded arm in src/b.ts shares no line with a hit",
    ),
    "sites": (of_case(sites=1), "the sites is no list"),
    "site": (of_case(sites=[1]), "the site is no object"),
    "site path": (of_site(path=1), "the path is no text"),
    "site line": (of_site(line="2"), "the line is no number: '2'"),
    "site column": (of_site(column="12"), "the column is no number: '12'"),
    "site operator": (of_site(operator="**"), "unknown operator '**'"),
    "site without a hit": (of_site(path="src/b.ts"), "src/b.ts:2:12 is no executed operator <"),
    "site twice": (of_case(sites=[BELOW, BELOW]), "a case names one operator more than once"),
    "feature": (of_case(feature=1), "the feature is no object"),
    "feature path": (of_feature(path=1), "the feature path is no text"),
    "feature ID": (of_feature(id=1), "the feature ID is no text"),
    "feature example": (of_feature(example="3"), "the feature example is no number: '3'"),
    "feature steps": (of_feature(steps=1), "the feature steps is no list"),
    "completed steps": (of_feature(completed=1), "the completed steps is no list"),
    "sources": ({"sources": 1}, "the sources is no object"),
    "source": ({"sources": {SRC: 1}}, "the source is no object"),
    "loaded lines": (of_source(loaded=1), "the source is no list"),
    "executable lines": (of_source(lines=1), "the source is no list"),
    "Babel's reason": (
        {"inventory": {}, "cases": [], "sources": {SRC: {"error": 1}}},
        "the error is no text",
    ),
    "hit outside the inventory": (
        {"inventory": {}, **of_case()},
        f"a hit of {NODE} in {SRC} is not in the inventory",
    ),
}


# [utest->earnest-req-33]
@pytest.mark.parametrize("name", list(MALFORMED))
def test_a_malformed_value_is_refused_by_its_name(tmp_path, name):
    changes, message = MALFORMED[name]
    assert Run(tmp_path).refusal(**deepcopy(changes)) == f"cannot use the result: {message}"


# [utest->earnest-req-33]
def test_a_report_that_is_no_object_is_refused(tmp_path):
    with pytest.raises(evidence.EvidenceError, match=r"^jest: cannot use the result: the result is no object$"):
        Run(tmp_path).read_text("[]")


# [utest->earnest-req-33]
def test_every_missing_and_unknown_key_is_named(tmp_path):
    message = "cannot use the result: the result has missing or unknown keys: aa, zz"
    assert Run(tmp_path).refusal(zz=1, aa=2) == message


# [utest->earnest-req-33]
def test_a_report_that_cannot_be_read_says_why(tmp_path):
    run = Run(tmp_path)
    with pytest.raises(evidence.EvidenceError, match=r"^jest: the bridge wrote no readable result: FileNotFoundError$"):
        run.reader.read(run.output)
    with pytest.raises(evidence.EvidenceError) as error:
        run.read_text('{"binding": 1, "binding": 2}')
    assert str(error.value) == "jest: cannot read the result: an object names a key more than once"


# [utest->earnest-req-33]
def test_a_report_is_read_as_utf8_whatever_the_encoding_of_the_locale(tmp_path, monkeypatch):
    run = Run(tmp_path)
    monkeypatch.setattr(io, "text_encoding", lambda encoding: encoding or "ascii")
    assert run.one(case(message="expected “é”")).message == "expected “é”"


# [utest->earnest-req-33]
@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"binding": "sha256:" + "0" * 64}, "the result belongs to another run"),
        ({"mutation": BELOW}, "the result belongs to another change"),
        (of_failure(message="x" * 1001), f"{TEST} did not run: {'x' * 1000}"),
    ],
    ids=["run", "change", "failure"],
)
def test_a_report_of_another_request_or_of_a_failed_file_stops_the_run(tmp_path, changes, message):
    assert Run(tmp_path).refusal(**changes) == message


# [utest->earnest-req-33]
def test_a_selected_run_takes_only_its_own_cases_and_states_no_sources(tmp_path):
    run = Run(tmp_path, selected=[NODE])
    assert [each.node for each in run.read()] == [NODE]
    assert run.reader.sources == {}
    extra = [case(), case(f"{TEST}::2:1[#2]"), case(f"{TEST}::2:1[#1]")]
    message = f"the result has the test {NODE}[#1], which this run did not select"
    assert Run(tmp_path, selected=[NODE]).refusal(cases=extra) == message


# [utest->earnest-req-33]
def test_a_repeated_test_is_named_whole_also_in_a_folder_with_a_bracket(tmp_path):
    path = "tests/[#1]/a.test.ts"
    run = Run(tmp_path, {path: FILES[TEST]})
    node = f"{path}::2:1"
    message = f"{node} is registered more than once, so its evidence is ambiguous"
    assert run.refusal(cases=[case(node), case(node)]) == message


# [utest->earnest-req-33]
def test_a_required_location_registered_in_a_loop_is_refused_in_a_folder_with_a_bracket(tmp_path):
    path = "tests/[#1]/a.test.ts"
    node = f"{path}::2:1"
    run = Run(tmp_path, {path: FILES[TEST]}, required=(node,))
    message = f"{node} is registered more than once, so its evidence is ambiguous"
    assert run.refusal(cases=[case(f"{node}[#1]")]) == message


# [utest->earnest-req-33]
def test_an_accepted_case_keeps_arm_zero_and_the_first_300_characters_of_its_message(tmp_path):
    found = Run(tmp_path).one(case(excluded={SRC: [[0, 2]]}, message="x" * 301))
    assert found.excluded == frozenset({(SRC, 0, 2)})
    assert found.message == "x" * 300


# [utest->earnest-req-33]
def test_an_example_that_matches_no_expected_row_is_an_execution_without_a_line(tmp_path):
    steps = ["it works"]
    found = Run(tmp_path, features=()).one(execution(line=None, title=None, steps=[], completed=steps))
    assert found.feature == jest_runner.Feature(EXPECTED["path"], None, "shop-scn-1", 3, None, (), tuple(steps))


# [utest->earnest-req-33]
@pytest.mark.parametrize(
    "loaded",
    ["../outside.ts", "tests//a.test.ts", "tests/absent.ts"],
    ids=["above the project", "another spelling", "absent"],
)
def test_a_loaded_file_is_named_by_its_own_path_inside_the_project(tmp_path, loaded):
    write(tmp_path, "outside.ts", "export {};\n")
    message = f"cannot use the result: the loaded file {loaded} is not in the project"
    assert Run(tmp_path).refusal(**of_case(loaded=[loaded])) == message


# [utest->earnest-req-33]
@pytest.mark.parametrize(
    ("line", "column"), [(0, 1), (2, 0), (99, 1)], ids=["line zero", "column zero", "past the end"]
)
def test_a_location_outside_the_original_file_is_refused(tmp_path, line, column):
    message = f"cannot use the result: {TEST}:{line}:{column} lies outside the original file"
    assert Run(tmp_path).refusal(cases=[case(f"{TEST}::{line}:{column}")]) == message


# [utest->earnest-req-33]
def test_the_carriage_return_of_a_line_end_is_no_column(tmp_path):
    run = Run(tmp_path, {TEST: b"a();\r\nb();\r\n"})
    message = f"cannot use the result: {TEST}:1:5 lies outside the original file"
    assert run.refusal(cases=[case(f"{TEST}::1:5")]) == message


# [utest->earnest-req-33]
@pytest.mark.parametrize(
    ("text", "line"),
    [
        (b'\xef\xbb\xbftest("one", () => {});\n', 1),
        (b'// \xff\ntest("one", () => {});\n', 2),
        (b'\ntest("one", () => {});\n', 2),
    ],
    ids=["byte order mark", "bytes that are not UTF-8", "blank first line"],
)
def test_locations_are_found_in_the_file_as_the_bridge_counts_them(tmp_path, text, line):
    node = f"{TEST}::{line}:1"
    assert Run(tmp_path, {TEST: text}).one(case(node)).node == node


# [utest->earnest-req-33]
def test_a_column_inside_a_character_of_two_units_is_no_test_location(tmp_path):
    run = Run(tmp_path, {TEST: '/*\U0001f600*/test("one", () => {});\n'})
    message = f"cannot use the result: {TEST}::1:4 is no test location in the original file"
    assert run.refusal(cases=[case(f"{TEST}::1:4")]) == message


def no_location(node):
    return f"cannot use the result: {node} is no test location in the original file"


# [utest->earnest-req-33]
def test_a_location_must_hold_a_call_that_registers_a_test(tmp_path):
    node = f"{TEST}::3:1"
    assert Run(tmp_path).refusal(cases=[case(node)]) == no_location(node)


# [utest->earnest-req-33]
def test_a_location_must_be_one_that_the_scan_declares(tmp_path):
    run = Run(tmp_path, {TEST: 'test("one", () => {});\ntest("two", () => {});\n'}, declared={TEST: {(1, 1)}})
    node = f"{TEST}::2:1"
    assert run.refusal(cases=[case(node)]) == no_location(node)


# [utest->earnest-req-33]
def test_fit_registers_a_test_unless_the_file_has_its_own_and_never_a_feature(tmp_path):
    files = {TEST: 'fit("one", () => {});\n', STEPS: 'fit("shop-scn-1", 4, []);\n'}
    node = f"{TEST}::1:1"
    assert Run(tmp_path, files).one(case(node)).node == node
    assert Run(tmp_path, files, own_fit=[TEST]).refusal(cases=[case(node)]) == no_location(node)
    assert Run(tmp_path, files).refusal(cases=[execution()]) == no_location(f"{STEPS}::1:1")


BELOW_A_TAG = (
    "registers a test below a tag through another name or a helper: call `test` or `it` there, or move it above the"
    " first tag or to a file without tags"
)


# [utest->earnest-req-33]
def test_the_line_of_a_tag_is_already_below_it(tmp_path):
    text = '/* [utest->shop-req-1] */ test("one", () => {});\n'
    run = Run(tmp_path, {TEST: text}, tagged={TEST: ((1, 1),)})
    node = f"{TEST}::1:27"
    assert run.one(case(node, origin=[1])).node == node
    unlocated = case() | {"node": f"{TEST}::unlocated[#1]", "line": None, "column": None, "origin": [1]}
    assert run.refusal(cases=[unlocated]) == f"{TEST}:1 {BELOW_A_TAG}"


# [utest->earnest-req-51]
def test_babels_reason_for_an_unmeasured_file_is_kept_to_300_characters(tmp_path):
    run = Run(tmp_path)
    run.read(inventory={}, cases=[], sources={SRC: {"error": "x" * 301}})
    assert run.reader.sources == {SRC: evidence.Source(reason=f"no test loads it, and Babel refuses it: {'x' * 300}")}


# [utest->earnest-req-4]
def test_a_change_is_tried_only_on_the_operators_that_the_named_cases_executed(tmp_path):
    run = Run(tmp_path, {SRC: "export const g = (a: number) =>\n  a < 1 + a;\n"})
    below = {**BELOW, "column": 5}
    plus = {**BELOW, "column": 9, "operator": "+", "replacement": "-"}
    other = f"{TEST}::2:1[#1]"
    cases = run.read(
        inventory={SRC: [1, 2]},
        sources={SRC: {"loaded": [], "lines": [1, 2], "mixed": []}},
        cases=[case(sites=[below]), case(other, sites=[plus])],
    )
    result = jest_runner.Result(run.reader.inputs, dict(PACKAGES), cases, {})
    assert jest_runner.sites(result, [NODE]) == (jest_runner.Site(**below),)


# [utest->earnest-req-4]
@pytest.mark.parametrize(
    ("text", "operator"),
    [("<= 1", "<="), ("<< 1", "<<"), ("a < 1", "")],
    ids=["longer", "shift", "none"],
)
def test_an_operator_is_the_whole_punctuator_at_its_own_column(text, operator):
    assert jest_runner._operator(text) == operator
