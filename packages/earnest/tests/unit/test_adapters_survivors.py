from earnest import adapters, structural
from earnest.adapters import gherkin
from earnest.index import build_index
from earnest.specs import Specs
from tests.sarif import write


# [utest->earnest-req-165]
def test_a_nul_byte_as_the_first_byte_leaves_a_file_out(tmp_path):
    (tmp_path / "a.py").write_bytes(b"\0\n# [utest->shop-req-1]\n")
    assert adapters.scan(tmp_path) == []


# [utest->earnest-req-143]
def test_a_comment_opener_in_jsx_text_leaves_each_tag_of_a_tsx_file_its_own_test(tmp_path):
    write(
        tmp_path,
        "a.test.tsx",
        "const view = <p>src/*.ts</p>;\n"
        '// [utest->shop-req-1]\ntest("one", () => {});\n'
        '// [utest->shop-req-2]\ntest("two", () => {});\n',
    )
    regions = build_index(Specs(), adapters.scan(tmp_path)).regions
    assert [(str(each.target), each.first, each.last) for each in regions] == [
        ("shop-req-1", 2, 3),
        ("shop-req-2", 4, 5),
    ]


# [utest->earnest-req-185]
def test_a_rejected_feature_file_keeps_its_path():
    source = gherkin.scan("a.feature", "not Gherkin\n")
    assert [problem.rule for problem in source.problems] == ["bad-feature"]
    assert source.path == "a.feature"


# [utest->earnest-req-15]
# [utest->earnest-req-185]
def test_an_outline_without_a_table_is_told_to_give_it_examples():
    source = gherkin.scan("a.feature", "Feature: F\n  Scenario Outline: A\n    Then B\n")
    findings = structural.check(build_index(Specs(), [source]))
    (finding,) = [each for each in findings if each.rule == "earnest/unread-feature"]
    assert finding.line == 2
    assert "Examples" in finding.message
