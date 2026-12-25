"""Tests for the TypeScript host adapter."""

import time

import pytest

import tests.conftest
from earnest.adapters import typescript
from earnest.index import Line


TAG = "// [utest->shop-req-1]"


# Guards on speed, which no requirement states.
def test_a_long_line_of_unclosed_slashes_is_read_in_linear_time(monkeypatch):
    monkeypatch.setattr(tests.conftest, "_TURNS", 1_000_000)  # for a text this long
    started = time.perf_counter()
    assert typescript.scan("(/a[" * 200_000 + f"\n{TAG}\n") == (Line(2, TAG),)
    assert time.perf_counter() - started < 20


def test_in_a_tsx_file_elements_that_never_close_are_read_as_code(monkeypatch):
    monkeypatch.setattr(tests.conftest, "_TURNS", 1_000_000)
    text = "x = <a>{" * 20_000 + f"\n{TAG}\n"
    assert typescript.scan(text, jsx=True) == (Line(2, TAG),)


# TypeScript rejects these inputs, and no requirement says how the broken line itself is read.
def test_a_closing_tag_in_a_file_read_without_jsx_opens_no_regular_expression():
    assert typescript.scan(f"return <p>Loading</p>; {TAG}\n") == (Line(1, TAG),)


def test_a_file_that_is_not_valid_typescript_is_read_as_far_as_it_goes():
    assert typescript.scan("const = 1; // x~y\n") == (Line(1, "// x~y"),)


def test_an_html_like_comment_reads_as_code():
    assert typescript.scan(f"let x = a\n--> `\n{TAG}\n`\n// `\n") == (Line(5, "// `"),)


# The lines that hold code decide which tags share the tests below them.
# [utest->earnest-req-143]
def test_code_lines_skip_comments_and_blank_lines():
    text = "// [utest->shop-req-1]\nlet x = 1; // trailing\n\n/* block\n comment */\nlet y = 2;\n"
    assert typescript.code_lines(text) == frozenset({2, 6})


def test_code_lines_count_template_literal_lines():
    assert typescript.code_lines("const s = `a\n// not a comment\nb`;\n// done\n") == frozenset({1, 2, 3})


def test_code_lines_after_a_block_comment_on_the_same_line():
    assert typescript.code_lines("/* a\n b */ let x = 1;\n") == frozenset({2})


def test_code_lines_past_256_keep_their_numbers():
    assert typescript.code_lines("let x = 1;\n" * 299 + f"{TAG}\n") == frozenset(range(1, 300))


def test_in_a_tsx_file_the_lines_of_an_element_hold_code():
    text = "const a = <p /* one */\n  x={1 /* two */}>\n  {/* three */}\n  // text\n</p>;\n"
    assert typescript.code_lines(text, jsx=True) == frozenset({1, 2, 3, 4, 5})


def test_code_lines_keep_their_numbers_after_a_bom_crlf_and_a_lone_cr():
    text = "\ufefflet a; // one\r\nlet b; // two\rlet c; // three\n/* four\r\n*/\n"
    assert typescript.code_lines(text) == frozenset({1, 2})


# Each test below reads the comment lines that test tags are read from, at their own lines: a tag that is
# missed, or read from a literal, is a broken link reported wrongly or not at all.
# [utest->earnest-req-144]
def test_line_and_block_comments_are_read_line_by_line():
    lines = typescript.scan("// [utest->shop-req-1]\nconst x = 1; /* one\n[utest->shop-req-2] */\n")
    assert lines == (Line(1, "// [utest->shop-req-1]"), Line(2, "/* one"), Line(3, "[utest->shop-req-2] */"))


def test_tag_shaped_text_inside_strings_and_template_literals_is_text():
    text = (
        'const url = "https://example.com/[utest->shop-req-1]";\n'
        "const note = 'a // b';\n"
        "const t = `line // [utest->shop-req-2]\n${f(x)} // still text`;\n"
        "// [utest->shop-req-3]\n"
    )
    assert typescript.scan(text) == (Line(5, "// [utest->shop-req-3]"),)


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
    text = f'{code}\nconst s = "[utest->shop-req-4]";\n// [utest->shop-req-1]\n'
    assert typescript.scan(text) == (Line(3, "// [utest->shop-req-1]"),)


@pytest.mark.parametrize(
    "code",
    [
        "const half = total / 2;",
        "const ratio = (a + b) / c;",
        "i++ / 2;",
        "x! / 2;",
        "obj.return / 2;",
    ],
)
def test_a_slash_that_divides_or_closes_a_jsx_tag_opens_no_regular_expression(code):
    assert typescript.scan(f"{code} // [utest->shop-req-1]\n") == (Line(1, "// [utest->shop-req-1]"),)


@pytest.mark.parametrize("quote", ["'", '"', "`"])
def test_a_string_continued_by_a_backslash_under_crlf_ends_on_its_next_line(quote):
    lf = f"const s = {quote}a\\\nb{quote}; // [utest->shop-req-1]\n// [utest->shop-req-2]\n"
    assert typescript.scan(lf) == (Line(2, "// [utest->shop-req-1]"), Line(3, "// [utest->shop-req-2]"))
    crlf = typescript.scan(lf.replace("\n", "\r\n"))
    assert tuple(Line(line.number, line.text.rstrip()) for line in crlf) == typescript.scan(lf)


def test_a_line_past_256_keeps_its_number():
    text = "let x = 1;\n" * 299 + f"{TAG}\n"
    assert typescript.scan(text) == (Line(300, TAG),)


def test_text_inside_a_template_nested_in_a_substitution_is_text():
    text = (
        "// [utest->shop-req-1]\n"
        "export function total(prices: number[]): number {\n"
        "  const unit = `${`// [utest->shop-req-2]`}`;\n"
        "  const nested = `a ${b ? `c ${`// d`}` : { e: `}` }.e} f // g`;\n"
        "  return prices.length;\n"
        "}\n"
        "// [utest->shop-req-2]\n"
    )
    assert typescript.scan(text) == (Line(1, "// [utest->shop-req-1]"), Line(7, "// [utest->shop-req-2]"))


def test_code_inside_a_substitution_reads_as_code_comments_and_regular_expressions_too():
    text = "const t = `${x // [utest->shop-req-1]\n}${/`/.source} // text ${'}' /* } */}`;\n// [utest->shop-req-2]\n"
    assert typescript.scan(text) == (
        Line(1, "// [utest->shop-req-1]"),
        Line(2, "/* } */"),
        Line(3, "// [utest->shop-req-2]"),
    )


@pytest.mark.parametrize(
    ("before", "regex"),
    [("if (shown)", "/\\{/"), ("if (shown) { n--; }", "/\\{/"), ("if (x)", "/{/"), ("if (x) {}", "/{/")],
)
def test_a_brace_in_a_regular_expression_after_a_header_or_a_block_leaves_its_substitution_open(before, regex):
    text = (
        "export const banner = `${(() => { " + before + " " + regex + ".test(label); return 1; })()}\n"
        "// [utest->shop-req-2]\n"
        "`;\n"
        f"{TAG}\n"
    )
    assert typescript.scan(text) == (Line(4, TAG),)


@pytest.mark.parametrize(
    "code",
    [
        "for (const m of /`/g.exec(s) ?? []) {}",
        "for await (const m of x) /`/.test(m);",
        "if (ok) /`/.test(s);",
        "with (o) /`/.test(s);",
        "while (f(i--)) /`/.exec(s);",
        "if (ok) /`/.test(s) && 1 < /`/.lastIndex;",
        "if (x) /re/ < /`re`/;",
        "const n = 1 </`/.lastIndex;",
        "function f() {}\n/`/.test(s);",
        "x = 1\nfunction f(): { a: number } { return o }\n/`/.test(s);",
        "class A extends B<{ x: 1 }> {}\n/`/.test(s);",
        "switch (a) { case 1: {} /`/.test(s); default: {} /`/.test(s); }",
        "label: {} /`/.test(s);",
        "if (a) {} else {} /`/.test(s);",
        "export default /`/;",
    ],
)
def test_a_slash_in_expression_position_opens_a_regular_expression(code):
    assert typescript.scan(f'{code}\nconst s = "[utest->shop-req-4]";\n{TAG}\n') == (Line(code.count("\n") + 3, TAG),)


@pytest.mark.parametrize(
    "code",
    [
        "f<T>(x)! / 2;",
        "new X<T>(x)! / 2;",
        "obj.if(a) / 2;",
        "obj?.return / 2;",
        "const cut = `${of / 2}/${of / 4}`;",
        "x = {} / 2;",
        "x = function () {} / 2;",
        "x = class {} / 2;",
        "const r = 1. / 2;",
    ],
)
def test_a_slash_after_an_operand_divides(code):
    assert typescript.scan(f"{code} // [utest->shop-req-1]\n") == (Line(1, TAG),)


def test_a_parenthesized_default_export_divides():
    assert typescript.scan(f"export default (class {{}})\n/ 2; {TAG}\n") == (Line(2, TAG),)


def test_a_comparison_before_a_line_break_reads_on():
    assert typescript.scan(f"if (i < n) x = a >\n  b; {TAG}\n") == (Line(2, TAG),)


@pytest.mark.parametrize(
    "code",
    [
        '() => {}\n/[//]/.test(" x");\n() => {}\n/1]/g',
        "let x = 1;\nexport default function () {}\n/[// x]/.test(s)",
        "let x = 1;\nexport default function* () {}\n/[// x]/.test(s)",
        "let x = 1;\nexport default class {}\n/[// x]/.test(s)",
        'let x = 1;\nx < y > !/[//] x/.test("")',
        'let x = 1;\nnew X<T>!/[//] x/.test("")',
        "export const amountOf = pick<number>\n{} /'[' // x]/",
        "let x = 1;\nf<\nT>\n{} /'[' // x]/",
        "a<<T>(x: T) => T>\n{} /'[' // x]/",
    ],
)
def test_what_typescript_reads_as_a_regular_expression_hides_its_slashes(code):
    assert typescript.scan(f"{code}\n{TAG}\n") == (Line(code.count("\n") + 2, TAG),)


def test_in_a_tsx_file_a_less_than_before_a_regular_expression_stays_an_operator():
    assert typescript.scan(f"return <p>Loading</p>; {TAG}\n", jsx=True) == (Line(1, TAG),)
    for code in ("1 < /`/.lastIndex;", "1 <</`/.lastIndex;"):
        assert typescript.scan(f"{code}\n{TAG}\n", jsx=True) == (Line(2, TAG),)


@pytest.mark.parametrize(
    "code",
    [
        "const a = <p>a // b</p>;",
        "const a = <p>\n  // text /* too */ ' \" `\n</p>;",
        "const a = <>\n  <b>// x</b> {1} <br /> // y\n</>;",
        "const a = <a.b c-d:e='//' f={`}`} g={<i>//</i>} h=<i/> {...rest}>//</a.b>;",
        "const a = <p>{cond ? <b>//</b> : null}</p >;",
        "const a = <Foo<string, () => void> x='>' />;",
        "const a = x && <p>don't // stop</p>;",
    ],
)
def test_in_a_tsx_file_jsx_text_is_no_comment(code):
    assert typescript.scan(f"{code}\n{TAG}\n", jsx=True) == (Line(code.count("\n") + 2, TAG),)


def test_in_a_tsx_file_comments_in_tags_and_containers_are_read():
    text = "const a = <p /* one */\n  x={1 /* two */}>\n  {/* three */}\n  // text\n</p>;\n"
    assert typescript.scan(text, jsx=True) == (Line(1, "/* one */"), Line(2, "/* two */"), Line(3, "/* three */"))


@pytest.mark.parametrize(
    "code",
    [
        "const f = <T,>(x: T) => x;",
        "const f = <T extends object>(x: T) => x;",
        "const f = <T = string,>(x: T) => x;",
        "type F = <T>(x: T) => T;",
        "const f: <T>(x: { a: T }) => T = g;",
        "interface I { <T>(x: T): T }",
        "let v: A<<T>() => void>;",
    ],
)
def test_in_a_tsx_file_a_generic_opens_no_jsx(code):
    assert typescript.scan(f"{code} // x\n{TAG}\n", jsx=True) == (Line(1, "// x"), Line(2, TAG))


def test_without_jsx_a_type_assertion_opens_no_element():
    assert typescript.scan(f"const a = <any>b; // x\n{TAG}\n") == (Line(1, "// x"), Line(2, TAG))


def test_bom_crlf_and_lone_cr_keep_line_numbers():
    text = "\ufefflet a; // one\r\nlet b; // two\rlet c; // three\n/* four\r\n*/\n"
    assert typescript.scan(text) == (
        Line(1, "// one"),
        Line(2, "// two"),
        Line(2, "// three"),
        Line(3, "/* four"),
        Line(4, "*/"),
    )


@pytest.mark.parametrize(
    "code",
    [
        "x = x.of\n{}\n/`/.test(s);",
        "if (a) label: {} /`/.test(s);",
        "x = function () { label: {} /`/.test(s); } / 2;",
    ],
)
def test_a_block_after_a_property_name_or_a_label_still_ends_before_a_regular_expression(code):
    assert typescript.scan(f"{code}\n{TAG}\n") == (Line(code.count("\n") + 2, TAG),)


def test_in_a_tsx_file_type_arguments_right_after_a_name_keep_the_element_open():
    text = "x = <Foo<string> /* c */>// t</Foo>;\n" + f"{TAG}\n"
    assert typescript.scan(text, jsx=True) == (Line(1, "/* c */"), Line(2, TAG))


def test_in_a_tsx_file_a_default_member_of_a_type_argument_starts_no_case():
    # The division stands as deep as the type literal, where a `case` left waiting would be taken up.
    text = "const a = <Foo<{ default; }>/>;\n{ { { x = c ? d : {} / 2; " + TAG + "\n} } }\n"
    assert typescript.scan(text, jsx=True) == (Line(2, TAG),)


def test_a_shebang_line_holds_no_comment():
    text = f"#!/usr/bin/env node // [utest->shop-req-2] is no comment\n{TAG}\n"
    assert typescript.scan(text) == (Line(2, TAG),)


# Each test below finds the static test calls that bind the required Jest cases, whatever their outcomes.
# [utest->earnest-req-33]
def test_declarations_give_one_based_positions_of_the_identifier():
    text = (
        '\ufefftest("a", () => {});\r\n'
        '  it.only("b", f); test.skip("c", f);\r\n'
        'it\n  .todo("d");\n'
        '/* \U0001f600 */ it("e", f);\n'
        'earnestScenario("x.feature", "shop-scn-1", 4, []);\n'
        "const t = `${test(`n`)}`;\n"
        "x(...it());\n"
    )
    assert typescript.declarations(text) == (
        (1, 1, "test"),
        (2, 3, "test"),
        (2, 20, "test"),
        (3, 1, "test"),
        (5, 10, "test"),
        (6, 1, "scenario"),
        (7, 14, "test"),
        (8, 6, "test"),
    )


@pytest.mark.parametrize(
    ("code", "form"),
    [
        ('it.each([1])("a", f);', "it.each"),
        ('test.each`a|b`("a", f);', "test.each"),
        ('test.each<Row>(rows)("a", f);', "test.each"),
        ('test.failing("a", f);', "test.failing"),
        ('it.concurrent("a", f);', "it.concurrent"),
        ('it.only.each([1])("a", f);', "it.only.each"),
        ('xit.each([1])("a", f);', "xit.each"),
        ('xtest.failing("a", f);', "xtest.failing"),
        ('fit.each([1])("a", f);', "fit.each"),
        ('test.concurrent.only("a", f);', "test.concurrent.only"),
    ],
)
def test_declarations_name_an_unsupported_spelling(code, form):
    assert typescript.declarations(code) == ((1, 1, form),)


@pytest.mark.parametrize(
    "code",
    [
        "obj.test('a'); obj?.it('a');",
        "function test(a) {} function* it() {}",
        "const o = { test(a) { return 1 }, async it(): void {} };",
        "class C { static test(a = f()) {} }",
        "// test('a')\n/* it('a') */",
        "const s = \"test('a')\" + 'it(1)' + `earnestScenario()`;",
        "const r = /test(a)/;",
        "const f = test; type T = typeof it;",
        "testing('a'); mytest('a'); exit('a');",
    ],
)
def test_text_that_declares_no_case_is_left_out(code):
    assert typescript.declarations(code) == ()


@pytest.mark.parametrize("name", ["xit", "xtest", "fit"])
def test_the_other_names_of_a_jest_test_declare_one(name):
    assert typescript.declarations(f'  {name}("a", f);') == ((1, 3, "test"),)


def test_jsx_text_and_tag_names_declare_no_case():
    text = "const a = <test it='it('>test('a')</test>;\nconst b = <p>{it('b', f)}</p>;\n"
    assert typescript.declarations(text, jsx=True) == ((2, 15, "test"),)


# Each test below tells Jest's own `fit`, which registers a case, from a function of the project.
# [utest->earnest-req-146]
def test_a_function_named_fit_inside_a_test_is_the_code_under_test():
    text = 'test("a", () => { expect(fit(box)).toBe(1); fit.each(x); });\nfit("b", f);\n'
    assert typescript.declarations(text) == ((1, 1, "test"), (2, 1, "test"))


@pytest.mark.parametrize(
    "declaration",
    [
        'import { fit } from "../src/a";',
        'import { one, fit } from "../src/a";',
        'import { model as fit } from "../src/a";',
        'import fit from "../src/a";',
        'import * as fit from "../src/a";',
        'import fit = require("../src/a");',
        "const fit = (n) => n;",
        "function fit(n) { return n; }",
        "class fit {}",
        'const { one, fit } = require("../src/a");',
        'const { model: fit } = require("../src/a");',
    ],
)
@pytest.mark.parametrize(
    "use",
    [
        'describe("d", () => {\n  const model = fit(1);\n  test("t", f);\n});',
        'describe("d", () => {\n  beforeEach(() => fit(1));\n  test("t", f);\n});',
        'test("t", f);\nfunction helper() {\n  return fit(1);\n}',
    ],
    ids=["describe", "before-each", "helper"],
)
def test_a_file_that_declares_or_imports_fit_does_not_mean_jests(declaration, use):
    text = f"{declaration}\n{use}\n"
    assert typescript.owns_fit(text)
    assert [form for _, _, form in typescript.declarations(text)] == ["test"]
    assert typescript.declarations(text)[0][0] == next(
        number for number, line in enumerate(text.split("\n"), 1) if 'test("t"' in line
    )


@pytest.mark.parametrize(
    "declaration",
    [
        'import { fit, test } from "@jest/globals";',
        'import { fit as focus } from "../src/a";',
        'import type { fit } from "../src/a";',
        'import { type fit } from "../src/a";',
        "declare const fit: (name: string, fn: () => void) => void;",
        'const { fit: other } = require("../src/a");',
        'const other = { fit: 1 }; // import { fit } from "x"',
    ],
)
def test_jests_own_fit_still_declares_a_case(declaration):
    text = f'{declaration}\nfit("t", f);\n'
    assert not typescript.owns_fit(text)
    assert (2, 1, "test") in typescript.declarations(text)
