"""Tests for the TypeScript host adapter."""

import pytest

from earnest.adapters import typescript
from earnest.index import Line


def test_line_and_block_comments_are_read_line_by_line():
    lines = typescript.scan("// [impl->shop-req-1~1]\nconst x = 1; /* one\n[impl->shop-req-2~1] */\n")
    assert lines == (Line(1, "// [impl->shop-req-1~1]"), Line(2, "/* one"), Line(3, "[impl->shop-req-2~1] */"))


def test_tag_shaped_text_inside_strings_and_template_literals_is_text():
    text = (
        'const url = "https://example.com/[impl->shop-req-1~1]";\n'
        "const note = 'a // b';\n"
        "const t = `line // [impl->shop-req-2~1]\n${f(x)} // still text`;\n"
        "// [impl->shop-req-3~1]\n"
    )
    assert typescript.scan(text) == (Line(5, "// [impl->shop-req-3~1]"),)


@pytest.mark.parametrize(
    "code",
    [
        's = s.replace(/`/g, "");',
        "const trail = /\\/*$/;",
        "return /\\/*/.test(s);",
        "const quote = /[/`]/;",
    ],
)
def test_a_regular_expression_literal_opens_no_template_or_comment(code):
    text = f'{code}\nconst s = "[impl->shop-req-4~1]";\n// [impl->shop-req-1~1]\n'
    assert typescript.scan(text) == (Line(3, "// [impl->shop-req-1~1]"),)


@pytest.mark.parametrize(
    "code",
    [
        "const half = total / 2;",
        "const ratio = (a + b) / c;",
        "i++ / 2;",
        "x! / 2;",
        "obj.return / 2;",
        "return <p>Loading</p>;",
    ],
)
def test_a_slash_that_divides_or_closes_a_jsx_tag_opens_no_regular_expression(code):
    assert typescript.scan(f"{code} // [impl->shop-req-1~1]\n") == (Line(1, "// [impl->shop-req-1~1]"),)


@pytest.mark.parametrize("quote", ["'", '"', "`"])
def test_a_string_continued_by_a_backslash_under_crlf_ends_on_its_next_line(quote):
    lf = f"const s = {quote}a\\\nb{quote}; // [impl->shop-req-1~1]\n// [impl->shop-req-2~1]\n"
    assert typescript.scan(lf) == (Line(2, "// [impl->shop-req-1~1]"), Line(3, "// [impl->shop-req-2~1]"))
    crlf = typescript.scan(lf.replace("\n", "\r\n"))
    assert tuple(Line(line.number, line.text.rstrip()) for line in crlf) == typescript.scan(lf)


def test_code_lines_skip_comments_and_blank_lines():
    text = "// [impl->shop-req-1~1]\nlet x = 1; // trailing\n\n/* block\n comment */\nlet y = 2;\n"
    assert typescript.code_lines(text) == frozenset({2, 6})


def test_code_lines_count_template_literal_lines():
    assert typescript.code_lines("const s = `a\n// not a comment\nb`;\n// done\n") == frozenset({1, 2, 3})


def test_code_lines_after_a_block_comment_on_the_same_line():
    assert typescript.code_lines("/* a\n b */ let x = 1;\n") == frozenset({2})
