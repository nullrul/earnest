"""Tests for how the TypeScript adapter tells comments and test calls from the rest of a file."""

import time

import pytest

from earnest.adapters import typescript
from earnest.index import Line


TAG = "// [utest->shop-req-1]"
# A regular expression that holds a backtick. Read as a division, the backtick opens a template that hides what follows.
RE = "/`/.test(s);"
LOST = "[utest->shop-req-1]"


def comments(text, *, jsx=False):
    return [(line.number, line.text) for line in typescript.scan(text, jsx=jsx)]


def unread(text, *, jsx=False):
    return [(line.number, line.text) for line in typescript.unread(text, jsx=jsx)]


def forms(text, *, jsx=False):
    return [form for _, _, form in typescript.declarations(text, jsx=jsx)]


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


# A guard on speed, which no requirement states.
@pytest.mark.parametrize(
    "text",
    [
        f"`{LOST}`;" * 40_000,
        "`" + f"// {LOST}\n" * 40_000 + "`",
        f"'{LOST * 40_000}'",
        "`" + "/* " * 200_000 + LOST + "`",
    ],
    ids=["templates", "lines", "string", "openers"],
)
def test_many_tags_outside_comments_are_found_in_linear_time(text):
    started = time.perf_counter()
    unread(text)
    assert time.perf_counter() - started < 20


# TypeScript rejects these inputs, and no requirement says how the text on a broken line or in a broken template is read.
def test_an_unclosed_parenthesis_in_a_substitution_leaves_the_text_after_it_text():
    assert comments(f"const a = `${{f(x}}`;\n{TAG}\n") == [(2, TAG)]


def test_a_half_written_file_with_a_stray_closing_parenthesis_still_divides():
    assert comments(f"x = a) / 2; {TAG}\n") == [(1, TAG)]


def test_in_a_tsx_file_a_mismatched_closing_tag_hides_no_comment():
    text = f"const a = <p>// one\n</q>;\n{TAG}\n"
    assert comments(text, jsx=True) == [(1, "// one"), (3, TAG)]


# The lines that hold code decide which tags share the tests below them.
# [utest->earnest-req-143]
def test_a_leading_blank_line_is_counted_before_the_first_line_of_code():
    assert typescript.code_lines("\nlet x = 1;\n") == frozenset({2})


def test_in_a_ts_file_a_comment_after_a_type_assertion_holds_no_code():
    assert typescript.code_lines("const n = <number>x;\n// </number>\n") == frozenset({1})


# TypeScript rejects the inputs of the tests below.
# [utest->earnest-req-145]
@pytest.mark.parametrize(
    ("code", "jsx"),
    [
        ("}", False),
        ("f(1)) }", False),
        ("const a = { b: f(1;", False),
        ("const a = [1, 2;", False),
        ("const a = <p b={<L<M}>;", True),
        ("const a = <div ", True),
        ("const a = <p>it's", True),
        ("const a = <ul><li>", True),
        ("const a = <ul><li></ul>;", True),
        ("const a = <p></q>;", True),
        ("const a = 1;</p>", True),
    ],
)
def test_a_missing_or_extra_bracket_or_jsx_tag_hides_no_tag_below_it(code, jsx):
    assert comments(f"{code}\n{TAG}\n", jsx=jsx) == [(2, TAG)]


@pytest.mark.parametrize(
    ("code", "jsx"), [("const a = `${f(x}`;", False), ("const a = `${ {b: 1 }`;", False), ("const a = <p>a ` b;", True)]
)
def test_a_tag_below_a_backtick_and_a_bracket_or_jsx_tag_too_few_is_read_or_reported(code, jsx):
    text = f"{code}\n{TAG}\n"
    assert comments(text, jsx=jsx) == [(2, TAG)] or unread(text, jsx=jsx) == [(2, LOST)]


@pytest.mark.parametrize("after", ['it("b", () => {', "it."])
def test_a_test_file_cut_off_inside_a_call_keeps_the_calls_above(after):
    assert (1, 1, "test") in typescript.declarations(f'test("a", f);\n{after}')


# Each test below reads the comment lines that test tags are read from. A comment that is missed, or read where there is
# none, is a broken link reported wrongly or not at all.
# [utest->earnest-req-144]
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
        "switch (a) { case 1: label: {} RE }",
        "switch (a) { case 0: x = y\ndefault: {} RE }",
        "for (;;) { break }\nRE",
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
        'x = "8" / 2;',
        'x = c ? "a" : {} / 2;',
        "x = c ? `a` : {} / 2;",
        "x = c ? /a/ : {} / 2;",
        "x = c ? a.b : {} / 2;",
        "f(c ? a : {} / 2);",
        "x = { a: {} / 2 };",
    ],
)
def test_a_slash_after_a_value_divides(code):
    assert comments(f"{code} {TAG}\n") == [(code.count("\n") + 1, TAG)]


@pytest.mark.parametrize(
    "before",
    [
        "x = { a: 1 };",
        "function f() {}",
        "declare function f(): void;",
        "declare function f(): number\nfunction g() {}",
        "declare module M { function f(): void }",
    ],
)
def test_a_declaration_awaits_no_body_past_its_own_end(before):
    # A body still awaited would take the `{` of the division, first outside a block and then in one.
    for after in ("x = 1 + {} / 2;", "{ x = 1 + {} / 2; }"):
        assert comments(f"{before}\n{after} {TAG}\n") == [(before.count("\n") + 2, TAG)]


@pytest.mark.parametrize(
    "code",
    [
        "x = { class: 1 + {} / 2 };",
        "x = { function: 1 + {} / 2 };",
        "class K { class = 1 + {} / 2; }",
        "class K { class?: any = 1 + {} / 2; }",
        "class K { class!: any\nb = 1 + {} / 2; }",
        "enum E { class, b = 1 + {} / 2 }",
        "abstract class K { abstract class(): void\nb = 1 + {} / 2; }",
        "abstract class K { abstract function(): void\nb = 1 + {} / 2; }",
    ],
)
def test_a_member_spelled_like_a_declaration_awaits_no_body(code):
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


@pytest.mark.parametrize("parameter", ["T extends U", "T = any", "T,"])
def test_in_a_tsx_file_a_generic_opens_no_element_even_if_a_string_seems_to_close_it(parameter):
    assert comments(f'const f = <{parameter}>(x = "</T>") => x; {TAG}\n', jsx=True) == [(1, TAG)]


def test_in_a_tsx_file_a_comment_after_nested_type_arguments_of_an_element_is_read():
    assert comments(f"x = <Foo<A<T extends U ? X : Y>> {TAG}\n b />;\n", jsx=True) == [(1, TAG)]


def test_in_a_tsx_file_the_comments_of_a_generic_type_are_read_once():
    text = f"// one\ntype F = <T>(x: T) /* two */ => T;\n{TAG}\n"
    assert comments(text, jsx=True) == [(1, "// one"), (2, "/* two */"), (3, TAG)]


@pytest.mark.parametrize("name", ["function", "class"])
@pytest.mark.parametrize(
    "members",
    ["{a, NAME: 1}", "{a, NAME() {}}", "{NAME() {}}", "{a, b: 1, NAME: {}}", "{get NAME() { return 1 }}"],
)
def test_a_property_named_like_a_declaration_leaves_the_next_block_a_block(name, members):
    code = f"f({members.replace('NAME', name)}, () => {{ {{}} {RE} }})"
    assert comments(f"{code} {TAG}\n") == [(1, TAG)]


@pytest.mark.parametrize(
    "code",
    [
        "interface I { a: 1, function(): void }\nfunction g() { if (a) {} RE }",
        "type T = { a: 1, class(): void };\nfunction g() { if (a) {} RE }",
        "class A { function!: T }\nfunction g() { if (a) {} RE }",
        "function f(): void;\nfunction f() {} RE",
        "function f(): T\nasync function f() {} RE",
        "function f(): T\nclass A extends B<{}> {} RE",
        "class A<T extends {} = {}> {} RE",
        "export default async function () {} RE",
        "async\nfunction f() {} RE",
        "x = async\nfunction f() {} RE",
        "x = async // c\nfunction f() {} RE",
        "x = async /* a\nb */ function f() {} RE",
        "export default function (): void {} RE",
        'import "a"\nfunction f() {} RE',
        "x = 1\nasync function f() {} RE",
        "x = 1\nlabel: {} RE",
    ],
)
def test_a_declaration_after_one_without_a_body_or_a_semicolon_still_ends_before_a_regular_expression(code):
    assert comments(f"{code.replace('RE', RE)} {TAG}\n")[-1] == (code.count("\n") + 1, TAG)


@pytest.mark.parametrize("name", ["case", "default"])
@pytest.mark.parametrize(
    "code",
    [
        'export {NAME} from "a";',
        'export {NAME as x} from "a";',
        "export {x as NAME};",
        'import {NAME as x} from "a";',
        "class K {NAME}",
        "class K {NAME = 1}",
        "class K {NAME() {}}",
        "class K {static NAME; get NAME() { return 1 }}",
        "interface I {NAME}",
        "interface I {NAME?: string}",
        "enum E {NAME}",
    ],
)
def test_a_member_or_export_named_like_a_switch_clause_awaits_no_colon(name, code):
    # The division stands as deep as the name did and deeper, where a clause left waiting would take up the `:`.
    text = code.replace("NAME", name)
    for after in ("(c ? d : {} / 1)", "{ (c ? d : {} / 1) }"):
        assert comments(f"{text}\n{after} {TAG}\n") == [(2, TAG)]


@pytest.mark.parametrize(
    "code",
    [
        "switch (a) { case b ? 1 : 2: {} RE }",
        "switch (a) { case 1: switch (b) { default: {} RE } case 2: {} RE }",
        "switch (a) { case (() => { switch (b) { case 1: } })(): {} RE }",
    ],
)
def test_a_switch_clause_ends_at_its_own_colon(code):
    assert comments(f"{code.replace('RE', RE)} {TAG}\n") == [(1, TAG)]


@pytest.mark.parametrize(
    "code",
    [
        "for (;;) { break\nRE }",
        "for (;;) { continue\nRE }",
        "debugger\nRE",
        "a: for (;;) { break a\nRE }",
        "a: for (;;) { continue /* why */ a // now\nRE }",
        "a: for (;;) { break\na: {} RE }",
        "for (;;) { break /*\n*/ a\n/ 1 }",
        "for (;;) { break\nfunction f() {} RE }",
        'import "a"\nRE',
        'export * from "a"\nRE',
    ],
)
def test_a_statement_that_a_line_break_ends_is_followed_by_a_regular_expression(code):
    assert comments(f"{code.replace('RE', RE)} {TAG}\n")[-1] == (code.count("\n") + 1, TAG)


@pytest.mark.parametrize(
    "code",
    [
        "x = async function () {} / 1;",
        "x = async function* () {} / 1;",
        "x = async /* why */ function f() {} / 1;",
        "f(async function () {} / 1);",
        "x = c ? a : async function () {} / 1;",
        "x = function <T extends {} = {}>() {} / 1;",
        "function f(): void\nvoid function () {} / 1;",
        "x = { y: [a, function () {} / 1] };",
    ],
)
def test_a_function_expression_is_a_value_that_a_slash_divides(code):
    assert comments(f"{code} {TAG}\n")[-1] == (code.count("\n") + 1, TAG)


@pytest.mark.parametrize("name", ["a.b", "a-b", "a:b"])
@pytest.mark.parametrize("attribute", ["extends q", 'extends q="1"', "/* c */ extends /* d */ q"])
def test_in_a_tsx_file_no_generic_has_a_name_with_a_dot_hyphen_or_colon(name, attribute):
    code = f"<{name} {attribute}>it() // text</{name}>"
    assert TAG not in [text for _, text in comments(f"{code}\n", jsx=True)]
    assert "// text" not in "".join(text for _, text in comments(f"{code}\n", jsx=True))
    assert forms(code, jsx=True) == []


# TypeScript accepts the first five and rejects the others: whatever the reader makes of them, the tag is not dropped.
@pytest.mark.parametrize(
    ("code", "line"),
    [
        ("type A = {}\n/`/.test(s); // TAG\n", 2),
        ("type A = {}\n/`/.test(s); // a `b` TAG\n", 2),
        ("type A = {}\n/`/.test(s)\n/**\n * Calls `f` twice.\n * TAG\n */\nf();\n", 5),
        ("type A = {}\n/`/.test(s)\n/*\n  Calls `f` twice.\n  TAG\n*/\nf();\n", 5),
        ("type A = {}\n/`/.test(s)\n/* Calls `f`\n  TAG and `g` */\nf();\n", 4),
        ("const s = 'a; // TAG\n", 1),
        ("const s = 'a; // TAG\\'\n", 1),
        ("const s = 1; TAG\n", 1),
        ("const r = /a TAG/;\n", 1),
        ("#! // TAG\n", 1),
        ("\nconst s = 1; TAG\n", 2),
        ("/* a */TAG;\n", 1),
        ("\ufeffconst s = 1;\r\n[ itest -> shop-req-1 ]\r\n", 2),
    ],
)
def test_a_tag_that_cannot_be_text_is_reported_when_it_is_read_from_no_comment(code, line):
    text = code.replace("TAG", LOST)
    assert LOST not in "".join(comment for _, comment in comments(text))
    assert unread(text) == [(line, "[ itest -> shop-req-1 ]" if "itest" in text else LOST)]


@pytest.mark.parametrize(
    ("template", "lines"),
    [
        ("`\n// TAG\n`", [2]),
        ("`\n/*\n  TAG\n*/ TAG`", [3]),
        ("`\n/**\n * TAG\n * TAG\n`", [3, 4]),
        ("`${a} // TAG\n${b}\n// TAG`", [1, 3]),
        ("`TAG`", []),
        ("`// a\nTAG`", []),
        ("`https://example.com/TAG`", []),
        ("'// ' + `TAG`", [1]),
        ("f('src/*', \"/*\", './*', '@/*', '**/*') + `${dir}/*.ts` + `\nTAG`", []),
        ("1; /* a */ /** b\n */ `\nTAG`", []),
        ("`/* a */TAG`", []),
        ("`${a}TAG`", []),
        ("`TAG` + `\n// TAG`", [2]),
    ],
)
def test_a_tag_in_a_template_is_reported_only_behind_a_comment_mark(template, lines):
    assert unread(f"const t = {template.replace('TAG', LOST)};\n") == [(line, LOST) for line in lines]


@pytest.mark.parametrize(
    "code",
    [
        f"const s = '// {LOST}';",
        f'const s = "/* {LOST} */";',
        f"const s = 'it\\'s // {LOST}';",
        f"// {LOST}",
        f"/* a\n{LOST} */",
        "const s = 1; [utest->shop];",
        "x[utest-shop-req-1];",
    ],
)
def test_a_tag_in_a_comment_or_a_closed_string_and_text_that_is_no_tag_are_not_reported(code):
    assert unread(f"{code}\n") == []


def test_a_tag_in_a_comment_hides_no_tag_outside_one_and_needs_no_line_break_after_it():
    assert unread(f"{TAG}\nconst s = 1; {LOST}\n") == [(2, LOST)]
    assert unread(f"x;\n{TAG}") == []


def test_in_a_tsx_file_a_tag_in_an_attribute_over_two_lines_is_reported():
    text = f'x = <p title="a\n{TAG}" />;\n'
    assert comments(text, jsx=True) == []
    assert unread(text, jsx=True) == [(2, LOST)]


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


# Each test below tells Jest's own `fit`, which registers a case, from a function of the project.
# [utest->earnest-req-146]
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
        "import fit = Models.fit;",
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
        "import alias = Outer.Inner;\nrun({ fit, mode: 'all' });",
        "import type = Outer.Inner;\nrun({ fit, mode: 'all' });",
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
