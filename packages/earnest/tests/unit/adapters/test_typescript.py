"""Tests for the TypeScript host adapter."""

import pytest
import tree_sitter
import tree_sitter_typescript

from earnest import adapters, cli
from earnest.adapters import typescript
from earnest.index import Line


def test_the_pinned_binding_loads_both_pinned_grammars():
    """`Language` refuses a grammar whose ABI the binding does not support, so loading both proves the pins match."""
    for grammar in (tree_sitter_typescript.language_typescript(), tree_sitter_typescript.language_tsx()):
        version = tree_sitter.Language(grammar).abi_version
        assert tree_sitter.MIN_COMPATIBLE_LANGUAGE_VERSION <= version <= tree_sitter.LANGUAGE_VERSION


def test_a_line_past_256_keeps_its_number():
    """tree-sitter 0.26.0 builds each `Point` unsafely, so a row past CPython's cached ints reads wrong or crashes."""
    text = "let x = 1;\n" * 299 + "// [impl->req~a~1]\n"
    assert typescript.scan(text) == (Line(300, "// [impl->req~a~1]"),)
    assert typescript.code_lines(text) == frozenset(range(1, 300))


def test_line_and_block_comments_are_read_line_by_line():
    lines = typescript.scan("// [impl->req~a~1]\nconst x = 1; /* one\n[impl->req~b~1] */\n")
    assert lines == (Line(1, "// [impl->req~a~1]"), Line(2, "/* one"), Line(3, "[impl->req~b~1] */"))


def test_tag_shaped_text_inside_strings_and_template_literals_is_text():
    text = (
        'const url = "https://example.com/[impl->req~a~1]";\n'
        "const note = 'a // b';\n"
        "const t = `line // [impl->req~b~1]\n${f(x)} // still text`;\n"
        "// [impl->req~c~1]\n"
    )
    assert typescript.scan(text) == (Line(5, "// [impl->req~c~1]"),)


def test_tag_shaped_text_inside_a_template_nested_in_a_substitution_is_text():
    """The inner template's backtick ends no outer one, so its `//` text opens no comment that would end a region early."""
    text = (
        "// [impl->req~cart-total~1]\n"
        "export function total(prices: number[]): number {\n"
        "  const unit = `${`// [impl->req~free-shipping~1]`}`;\n"
        "  const nested = `a ${b ? `c ${`// d`}` : { e: `}` }.e} f // g`;\n"
        "  return prices.length;\n"
        "}\n"
        "// [impl->req~free-shipping~1]\n"
    )
    assert typescript.scan(text) == (Line(1, "// [impl->req~cart-total~1]"), Line(7, "// [impl->req~free-shipping~1]"))


@pytest.mark.parametrize("before", ["if (shown)", "if (shown) { n--; }"])
def test_a_brace_in_a_regular_expression_after_an_if_header_or_a_block_leaves_its_substitution_open(before):
    """After `if (...)` or a `}` a `/` opens a regular expression, so its `{` opens no brace that would keep `}` from ending `${`."""
    text = (
        "export const banner = `${(() => { " + before + " /\\{/.test(label); return 1; })()}\n"
        "// [impl->req~free-shipping~1]\n"
        "`;\n"
        "// [impl->req~cart-total~1]\n"
    )
    assert typescript.scan(text) == (Line(4, "// [impl->req~cart-total~1]"),)


def test_code_inside_a_substitution_reads_as_code_comments_and_regular_expressions_too():
    text = "const t = `${x // [impl->req~a~1]\n}${/`/.source} // text`;\n// [impl->req~b~1]\n"
    assert typescript.scan(text) == (Line(1, "// [impl->req~a~1]"), Line(3, "// [impl->req~b~1]"))


@pytest.mark.parametrize(
    "code",
    [
        's = s.replace(/`/g, "");',
        "const trail = /\\/*$/;",
        "return /\\/*/.test(s);",
        "const quote = /[/`]/;",
        "for (const m of /`/g.exec(s) ?? []) {}",
        "if (ok) /`/.test(s);",
        "while (f(i--)) /`/.exec(s);",
        "if (ok) /`/.test(s) && 1 < /`/.lastIndex;",
        "const n = 1 </`/.lastIndex;",  # no JSX in a .ts file, so `</` opens no closing tag
    ],
)
def test_a_regular_expression_literal_opens_no_template_or_comment(code):
    text = f'{code}\nconst s = "[impl->req~x~1]";\n// [impl->req~a~1]\n'
    assert typescript.scan(text) == (Line(3, "// [impl->req~a~1]"),)


@pytest.mark.parametrize(
    "code",
    [
        "const half = total / 2;",
        "const ratio = (a + b) / c;",
        "i++ / 2;",
        "x! / 2;",
        "obj.return / 2;",
        "obj.if(a) / 2;",
        "const cut = `${of / 2}/${of / 4}`;",
    ],
)
def test_a_slash_that_divides_opens_no_regular_expression(code):
    assert typescript.scan(f"{code} // [impl->req~a~1]\n") == (Line(1, "// [impl->req~a~1]"),)


def test_in_a_tsx_file_a_slash_right_after_a_lone_less_than_closes_a_jsx_tag():
    """As TypeScript reads a .tsx file: `</` is one token, but `< /` and `<</` are operators before a regular expression."""
    tsx = adapters._SCANS[".tsx"][1]
    assert tsx("return <p>Loading</p>; // [impl->req~a~1]\n")[0] == (Line(1, "// [impl->req~a~1]"),)
    for code in ("1 < /`/.lastIndex;", "1 <</`/.lastIndex;"):
        assert tsx(f"{code}\n// [impl->req~a~1]\n")[0] == (Line(2, "// [impl->req~a~1]"),)


@pytest.mark.parametrize("quote", ["'", '"', "`"])
def test_a_string_continued_by_a_backslash_under_crlf_ends_on_its_next_line(quote):
    lf = f"const s = {quote}a\\\nb{quote}; // [impl->req~a~1]\n// [impl->req~b~1]\n"
    assert typescript.scan(lf) == (Line(2, "// [impl->req~a~1]"), Line(3, "// [impl->req~b~1]"))
    crlf = typescript.scan(lf.replace("\n", "\r\n"))
    assert tuple(Line(line.number, line.text.rstrip()) for line in crlf) == typescript.scan(lf)


def test_code_lines_skip_comments_and_blank_lines():
    text = "// [impl->req~a~1]\nlet x = 1; // trailing\n\n/* block\n comment */\nlet y = 2;\n"
    assert typescript.code_lines(text) == frozenset({2, 6})


def test_code_lines_count_template_literal_lines():
    assert typescript.code_lines("const s = `a\n// not a comment\nb`;\n// done\n") == frozenset({1, 2, 3})


def test_code_lines_after_a_block_comment_on_the_same_line():
    assert typescript.code_lines("/* a\n b */ let x = 1;\n") == frozenset({2})


@pytest.mark.parametrize("before", ["if (x)", "if (x) {}"])
def test_an_unescaped_brace_in_a_regular_expression_after_a_header_or_a_block_leaves_its_substitution_open(before):
    text = (
        "export const t = `${(() => { " + before + " /{/.test(s); return 1; })()}\n"
        "// [impl->req~a~1]\n"
        "`;\n"
        "// [impl->req~b~1]\n"
    )
    assert typescript.scan(text) == (Line(4, "// [impl->req~b~1]"),)


def test_a_regular_expression_after_an_if_header_then_one_after_a_less_than_opens_no_template():
    text = 'if (x) /re/ < /`re`/;\nconst s = "[impl->req~x~1]";\n// [impl->req~a~1]\n'
    assert typescript.scan(text) == (Line(3, "// [impl->req~a~1]"),)


def test_a_tag_inside_a_template_literal_is_no_tag():
    assert typescript.scan("const t = `// [impl->req~a~1]`;\n") == ()


def test_a_tag_after_a_regular_expression_is_found():
    assert typescript.scan("const r = /[/]/g; // [impl->req~a~1]\n") == (Line(1, "// [impl->req~a~1]"),)


def test_in_a_tsx_file_jsx_text_is_no_comment():
    tsx = adapters._SCANS[".tsx"][1]
    assert tsx("const a = <p>a // b</p>;\n// [impl->req~a~1]\n")[0] == (Line(2, "// [impl->req~a~1]"),)


def test_an_untagged_file_that_does_not_parse_is_read_as_far_as_it_goes():
    assert typescript.scan("const = 1; // x~y\n") == (Line(1, "// x~y"),)


@pytest.mark.parametrize(
    ("text", "cause"),
    [
        ("const = 1;\n// [impl->req~a~1]\n", "line 1 holds a syntax error"),  # an ERROR node
        ("function f() {\n// [impl->req~a~1]\n", "line 2 holds a syntax error"),  # a MISSING `}`
        # TypeScript reads `-->` as `--` and `>`, so the tag sits in a template, where the grammar reads a comment
        (
            "let x = a\n--> `\n// [impl->req~a~1]\n`\n// `\n",
            "line 2 holds an HTML-like comment, which TypeScript reads as code",
        ),
    ],
)
def test_a_tagged_file_that_does_not_parse_refuses_the_check(files_repo, monkeypatch, capsys, text, cause):
    monkeypatch.chdir(files_repo({"src/a.ts": text}))
    assert cli.main(["check"]) == 2
    out, err = capsys.readouterr()
    assert out == ""
    assert err == f"earnest: cannot read the tags of src/a.ts: {cause}, so its comments cannot be told from its code\n"
