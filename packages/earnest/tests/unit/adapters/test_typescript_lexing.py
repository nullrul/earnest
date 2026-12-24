"""Tests for how the TypeScript adapter tells comments and test calls from the rest of a file."""

import pytest

from earnest.adapters import typescript
from earnest.index import Line


TAG = "// [utest->shop-req-1]"
# A regular expression that holds a backtick. Read as a division, the backtick opens a template that hides what follows.
RE = "/`/.test(s);"


def comments(text, *, jsx=False):
    return [(line.number, line.text) for line in typescript.scan(text, jsx=jsx)]


def forms(text, *, jsx=False):
    return [form for _, _, form in typescript.declarations(text, jsx=jsx)]


# The lines that hold code only decide which tags share a region, which no requirement describes yet.
def test_a_blank_line_of_jsx_text_holds_no_code():
    assert typescript.code_lines("x = <p>\n  one\n\n  two\n</p>;\n", jsx=True) == frozenset({1, 2, 4, 5})


def test_a_leading_blank_line_is_counted_before_the_first_line_of_code():
    assert typescript.code_lines("\nlet x = 1;\n") == frozenset({2})


def test_in_a_ts_file_a_comment_after_a_type_assertion_holds_no_code():
    assert typescript.code_lines("const n = <number>x;\n// </number>\n") == frozenset({1})


# A guard against a crash: each comment would be read however the colon here were taken.
@pytest.mark.parametrize(
    "code",
    [
        'interface Props { "aria-label": string }',
        "const v = c ? f(x)! : y;",
        "const v = c ? f()`t` : d;",
    ],
)
def test_a_colon_after_a_quoted_name_or_in_a_conditional_is_read(code):
    assert comments(f"{code}\n{TAG}\n") == [(2, TAG)]


# TypeScript rejects the inputs of the tests down to the first tag, and no requirement says how such a file is read.
@pytest.mark.parametrize(
    ("code", "jsx"),
    [
        ("}", False),
        ("const a = `${f(x}`;", False),
        ("const a = <p b={<L<M}>;", True),
        ("const a = <div ", True),
        ("const a = <p>", True),
        ("const a = <ul><li>", True),
        ("const a = <ul><li></ul>;", True),
    ],
)
def test_a_half_written_file_still_gives_the_tag_below_the_gap(code, jsx):
    assert comments(f"{code}\n{TAG}\n", jsx=jsx) == [(2, TAG)]


def test_a_half_written_file_with_a_stray_closing_parenthesis_still_divides():
    assert comments(f"x = a) / 2; {TAG}\n") == [(1, TAG)]


def test_in_a_tsx_file_a_mismatched_closing_tag_hides_no_comment():
    text = f"const a = <p>// one\n</q>;\n{TAG}\n"
    assert comments(text, jsx=True) == [(1, "// one"), (3, TAG)]


@pytest.mark.parametrize("after", ['it("b", () => {', "it."])
def test_a_test_file_cut_off_inside_a_call_keeps_the_calls_above(after):
    assert (1, 1, "test") in typescript.declarations(f'test("a", f);\n{after}')


# Each test below reads the comment lines that test tags are read from. A comment that is missed, or read where there is
# none, is a broken link reported wrongly or not at all.
# [utest->earnest-req-1]
def test_a_tag_keeps_its_line_after_a_leading_blank_line():
    assert typescript.scan(f"\n{TAG}\n") == (Line(2, TAG),)


@pytest.mark.parametrize(
    "code",
    [
        "if (a) {}\nfunction f() {} RE",
        "x = y; function f() {} RE",
        "async function f() {} RE",
        "x = function () {};\nif (a) {} RE",
        "for (;;) RE",
        "switch (a) { case 1: {} RE }",
        "switch (a) { case 0: break\ncase 1: {} RE }",
        "switch (a) { case 1: break; default: {} RE }",
        "switch (a) { default: {} RE }",
        "switch (a) { case 1: function f() {} RE }",
        "label: {} RE",
        "a(); label: {} RE",
        "{ label: {} RE }",
        "{} label: {} RE",
        "if (a) label: {} RE",
        "if (a) b(); else label: {} RE",
        "do outer: { inner: {} RE } while (a);",
        "outer: inner: {} RE",
        "function f() { label: {} RE }",
        "if (a) { label: {} RE }",
    ],
)
def test_a_slash_that_starts_a_statement_opens_a_regular_expression(code):
    assert comments(f"{code.replace('RE', RE)}\n{TAG}\n") == [(code.count("\n") + 2, TAG)]


@pytest.mark.parametrize(
    "code",
    [
        "const o = { id: 1, class: 'x' };",
        "enum E { A, class, B }",
        "type T = { a: 1, class?: string };",
        "class A { static class = 1 }",
        "class A { public class; }",
        "export { a as class };",
        'export { a, class } from "./m";',
        "type T = { a: 1, class; b: 2 };",
        "enum E { A, class = 2 }",
    ],
)
def test_a_property_or_name_spelled_class_starts_no_declaration(code):
    assert comments(f"{code}\nfunction g() {{ if (a) {{}} {RE} }}\n{TAG}\n") == [(3, TAG)]


@pytest.mark.parametrize(
    "code",
    [
        "const n = /a/g / 2;",
        "const n = `a` / 2;",
        "const n = a[0] / 2;",
        "i-- / 2;",
        "const n = !{} / 2;",
        "f();\n!{} / 2;",
        "f();\n!function () {} / 2;",
        "f();\n!class {} / 2;",
        "const s = `${{ a: 1 } / 2}`;",
        "const v = c ? a : {} / 2;",
        "switch (a) { case 1: v = c ? d : {} / 2; }",
        "export = function () {} / 2;",
        "x = function (): { a: 1 } { return o } / 2;",
        "x = function (): A | { b: 1 } {} / 2;",
        "x = function (): A & { b: 1 } {} / 2;",
        "x = class extends B<{ a: 1 }> {} / 2;",
        "x = class implements I<string, { a: 1 }> {} / 2;",
        "x = function (a = class {}) {} / 2;",
        'declare module "m" { export default x; }\nif (a) { v = c ? d : {} / 2; }',
    ],
)
def test_a_slash_after_a_value_divides(code):
    assert comments(f"{code} {TAG}\n") == [(code.count("\n") + 1, TAG)]


@pytest.mark.parametrize(
    "code",
    [
        r"const url = /https?:\/\//g;",
        "const r = /[`]/;",
        "const r = /[abc`]/;",
        "const r = /[a/`]/;",
        r"const r = /[\]/`]/;",
        r"const r = /[\d/`]/;",
        r"const r = /[\d]`/;",
    ],
)
def test_the_characters_of_a_regular_expression_open_no_comment_or_template(code):
    assert comments(f"{code}\n{TAG}\n") == [(2, TAG)]


@pytest.mark.parametrize("code", ["const r = /a/", "const n = <any>{} / 2\n"])
def test_a_comment_right_after_a_regular_expression_or_a_lone_slash_is_read(code):
    assert comments(f"{code}{TAG}\n") == [(code.count("\n") + 1, TAG)]


def test_in_a_ts_file_a_type_assertion_opens_no_element_whatever_follows():
    text = f"const n = <number>x; // </number>\n{TAG}\n"
    assert typescript.scan(text) == (Line(1, "// </number>"), Line(2, TAG))


@pytest.mark.parametrize(
    "code",
    [
        "const a = <L<M<N>> b={1}>// text</L>;",
        "const a = <L<() => void>>// text</L>;",
        "const a = <p><L<M<N>>>// text</L></p>;",
        "function f() { return <L<M<string>>>// text</L>; }",
        "const a = <L<M<N<O>>>>// text</L>;",
        "const a = <p b=<b>/* text */</b> />;",
        "const a = <input disabled {...rest}>// text</input>;",
        "const a = <p extends>// text</p>;",
        'const a = <p extends="b">// text</p>;',
        "const a = <p>{ {} / 2 }<br />\n// text\n</p>;",
        "const a = <p b={(g: <T>(x: T) => T) => g}>// text</p>;",
    ],
)
def test_in_a_tsx_file_the_text_of_an_element_is_no_comment(code):
    assert comments(f"{code}\n{TAG}\n", jsx=True) == [(code.count("\n") + 2, TAG)]


@pytest.mark.parametrize(
    "code",
    [
        "const a = <p extends/>;",
        "const n = <a /> / 2;",
        "const a = c ? <a b={d} /> : null;",
    ],
)
def test_in_a_tsx_file_an_element_is_a_value(code):
    assert comments(f"{code} {TAG}\n", jsx=True) == [(1, TAG)]


def test_in_a_tsx_file_the_comments_of_a_generic_type_are_read_once():
    text = f"// one\ntype F = <T>(x: T) /* two */ => T;\n{TAG}\n"
    assert comments(text, jsx=True) == [(1, "// one"), (2, "/* two */"), (3, TAG)]


# Each test below finds the static test calls that bind the required Jest cases, whatever their outcomes.
# [utest->earnest-req-33]
@pytest.mark.parametrize(
    "code",
    [
        'test /* why */("a", f);',
        'it // why\n  .only("a", f);',
        'it?.only("a", f);',
        'const n = <any>x; it("a", f); // </any>',
    ],
)
def test_a_call_is_found_across_comments_and_in_every_spelling_of_a_member(code):
    assert forms(code) == ["test"]


def test_a_tagged_template_on_a_bare_name_declares_no_case():
    assert forms("const s = it`a`;") == []


@pytest.mark.parametrize(
    "after",
    [
        "it.only",
        "test.each<Row",
    ],
)
def test_a_half_written_test_file_keeps_the_calls_above_the_gap(after):
    assert (1, 1, "test") in typescript.declarations(f'test("a", f);\n{after}')


@pytest.mark.parametrize(
    ("code", "jsx", "form"),
    [
        ('setup(1); test("a", () => { fit(box); });', False, "test"),
        ('test("a", () => { render(<p>)</p>); fit(box); });', True, "test"),
        ('earnestScenario("x.feature", "shop-scn-1", 4, [], () => fit(box));', False, "scenario"),
    ],
)
def test_a_function_named_fit_inside_a_case_is_the_code_under_test(code, jsx, form):
    assert forms(code, jsx=jsx) == [form]


@pytest.mark.parametrize(
    "declaration",
    [
        "let fit = make();",
        "var fit = make();",
        "const /* the model */ fit = make();",
        "const n = <any>x;\nconst fit = make(); // </any>",
        "setup.run();\nconst fit = make();",
        "function* fit() {}",
        "const [fit] = models;",
        "const [one, ...fit] = models;",
        "const { ...fit } = sizes;",
        "const { fit = 1 } = sizes;",
        "const { fit, one } = sizes;",
        'import { fit, one } from "../src/a";',
        'import fit, { one } from "../src/a";',
        'import type, { fit } from "../src/a";',
        '"use strict";\nimport { fit } from "../src/a";',
        'import { "fit-model" as fit } from "../src/a";',
    ],
)
def test_every_way_to_declare_or_import_fit_makes_it_the_files_own(declaration):
    text = f"{declaration}\nfit(box);\n"
    assert typescript.owns_fit(text)
    assert typescript.declarations(text) == ()


def test_a_fit_declared_between_two_elements_of_a_tsx_file_is_the_files_own():
    # `owns_fit` reads every file without JSX, so the `/` of a closing tag must open no regular expression there.
    text = "const a = <p>one</p>; const fit = make(); const b = <p>two</p>;\nfit(box);\n"
    assert typescript.owns_fit(text)
    assert typescript.declarations(text, jsx=True) == ()


@pytest.mark.parametrize(
    "other",
    [
        "const k = options.class",
        "const k = options.var",
        "import alias = Outer.Inner;",
        "import alias = Outer.Inner;\nconst r = /x/;\nrun({ fit, mode: 'all' });",
        'import type fit from "../src/a";',
        "const m = await import(path);\nrun({ fit, mode: 'all' });",
        "const u = import.meta.url;\nrun({ fit, mode: 'all' });",
        "const { a } = sizes;\nrun({ fit, b });",
        "const [a] = sizes;\nrun([fit, b]);",
    ],
)
def test_a_name_that_is_only_used_or_imported_as_a_type_leaves_fit_to_jest(other):
    text = f"{other}\nfit(title, body);\n"
    assert not typescript.owns_fit(text)
    assert typescript.declarations(text)[-1] == (text.count("\n"), 1, "test")
