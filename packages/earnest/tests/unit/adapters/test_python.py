"""Tests for the Python host adapter."""

import pytest

from earnest.adapters import python
from earnest.index import Line


def test_comments_come_with_their_line_numbers_and_strings_stay_text():
    lines = python.scan('x = "# not a comment"  # [utest->shop-req-1]\n\ny = """\n# inside a string\n"""  # second\n')
    assert lines == (Line(1, "# [utest->shop-req-1]"), Line(5, "# second"))


def test_a_comment_after_a_lone_carriage_return_is_read_on_the_line_git_counts():
    assert python.scan("x = 1\r# [utest->shop-req-5]\n") == (Line(1, "# [utest->shop-req-5]"),)


def test_code_lines_keep_what_came_before_a_tokenize_error():
    assert python.code_lines("y = 1\nif 1:\n        x=1\n    y=2\n") == frozenset({1, 2, 3})


# [utest->earnest-req-145]
def test_a_file_that_stops_tokenizing_keeps_the_comments_before_the_error():
    assert python.scan("# [utest->shop-req-1]\ndef f(:\n    x = (\n") == (Line(1, "# [utest->shop-req-1]"),)


def test_a_bad_dedent_keeps_the_comments_before_the_error():
    assert python.scan("# [utest->shop-req-1]\nif 1:\n        x=1\n    y=2\n") == (Line(1, "# [utest->shop-req-1]"),)


def test_a_nul_after_an_indented_bracket_stops_no_scan():
    assert python.scan("# [utest->shop-req-1]\n ]\n \0\n") == (Line(1, "# [utest->shop-req-1]"),)


TAG = "# [utest->shop-req-1]\n"
LOST = "[utest->shop-req-1]"


# [utest->earnest-req-184]
@pytest.mark.parametrize(
    ("text", "lines"),
    [
        pytest.param(f"x = 'abc\n{TAG}y = 1\n{TAG}", [2, 4], id="quote"),
        pytest.param(f"x = 'abc  {TAG}", [1], id="the line of the error"),
        pytest.param(
            f'x = """abc\n{TAG}def f():\n    """Doc."""\n{TAG}', [2, 5], id="quotes that pair with later ones"
        ),
        pytest.param(f'x = f"""abc\n{TAG}', [2], id="f-string"),
        pytest.param(f"if 1:\n        x = 1\n    y = 2\n{TAG}", [4], id="indentation"),
        pytest.param(f"'\n{TAG}", [2], id="no token at all"),
        pytest.param(
            f"y = '{TAG[:-1]}'\n{TAG}x = 'abc\nz = '[utest->shop-req-1]'\n{TAG}", [5], id="read or no comment"
        ),
        pytest.param("x = 'abc\n# [utest->shop] [utest->shop-req-1]\n", [2], id="no mark of an ID"),
    ],
)
def test_each_tag_that_an_error_hides_is_unread_at_its_line(text, lines):
    assert python.unread(text) == tuple(Line(number, LOST) for number in lines)


# [utest->earnest-req-184]
@pytest.mark.parametrize(
    "text",
    [
        "",
        TAG,
        f'"""Doc.\n{TAG}"""\nx = "{TAG[:-1]}"\n',
        f'x = (\n{TAG}y = """\n{TAG}"""\n',
        f"def f(:\n    x = )\n{TAG}",
    ],
    ids=["empty", "comment", "strings", "open bracket", "no valid code"],
)
def test_a_file_whose_comments_are_all_read_has_no_unread_tag(text):
    assert python.unread(text) == ()


# [utest->earnest-req-143]
def test_code_lines_skip_comments_and_blank_lines():
    text = "# [utest->shop-req-1]\nx = 1  # trailing\n\n    \n# second\ny = 2\n"
    assert python.code_lines(text) == frozenset({2, 6})


def test_code_lines_cover_every_line_of_a_multiline_string():
    assert python.code_lines('y = """\n# inside\nstill\n"""\n# done\n') == frozenset({1, 2, 3, 4})
