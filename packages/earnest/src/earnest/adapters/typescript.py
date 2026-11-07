"""TypeScript host adapter: `//` and block comments outside string, template and regular expression literals."""

import re
from collections.abc import Iterator

from earnest.index import Line


# ponytail: JSX text reads as code, so `//` there opens a comment. A TypeScript parser lifts that limit, at the cost of
# a dependency.
_TOKEN = re.compile(
    r"(?P<comment>//[^\n]*|/\*[\s\S]*?(?:\*/|\Z))"
    r"|(?P<literal>'(?:\\(?:\r\n|[\s\S])|[^'\\\n])*'?|\"(?:\\(?:\r\n|[\s\S])|[^\"\\\n])*\"?)"
    r"|(?P<word>[\w$]+)|(?P<space>\s+)|(?P<step>\+\+|--)|(?P<other><<|[\s\S])",
)
# A template's text, from its backtick or the `}` that ends one of its substitutions, to its closing backtick or the
# `${` that opens its next substitution, whose code the scan reads as it reads any, a nested template among it
_TEMPLATE = re.compile(r"[`}](?:\\[\s\S]|\$(?!\{)|[^`\\$])*+(?:(?P<open>\$\{)|`)?")
# Possessive: each alternative opens on a character of its own, so a literal that never closes costs one pass.
# ponytail: that pass may run to the end of the line from each `/` that could open a regular expression, so a line of
# unclosed ones such as `(/a[/a[/a[` scans in time quadratic in its length: minutes at 500 KB lines, hours at megabyte
# lines. Capping regular-expression detection per line bounds it; the TypeScript parser above lifts it too.
_REGEX = re.compile(r"/(?:\\.|\[(?:\\.|[^\]\\\n])*+\]|[^/\\\n\[])++/[A-Za-z]*+")
_HEADERS = frozenset({"if", "for", "while", "with"})  # the keywords whose `(...)` header a statement follows
_BEFORE_REGEX = _HEADERS | frozenset(
    {"return", "typeof", "instanceof", "case", "in", "of", "new", "delete", "void", "throw", "yield", "await"}
)
_CLOSERS = frozenset({")", "]"})


def scan(text: str, *, jsx: bool = False) -> tuple[Line, ...]:
    """Return the comment lines outside string, template and regular expression literals, one per physical line.

    A `/` starts a regular expression unless the token before it ends an operand or, with jsx, as in a `.tsx` file,
    is a lone `<` right before it, as in the closing tag `</p>`, which TypeScript reads as one token there and nowhere
    else. A name, a number, a literal, `)`, `]`, `++` and `--` end an operand; a keyword such as `return` does
    not, unless it follows `.` or `?.` as a property name; `of` is that keyword only after an operand, as in
    `for (x of`; the `)` that closes the header of an `if`, `for`, `while` or `with` ends none, as in `if (x) /re/`;
    nor does a `}`, as in `if (x) {} /re/`, since TypeScript divides the object, function or class one closes only
    once cast, as in `<any>{} / 2`, where a `/` after it can open one; and a postfix `!` leaves the state as it was.
    """
    comments: list[Line] = []
    for kind, value, number in _tokens(text, jsx):
        if kind == "comment":
            comments.extend(Line(number + offset, part) for offset, part in enumerate(value.split("\n")))
    return tuple(comments)


def code_lines(text: str, *, jsx: bool = False) -> frozenset[int]:
    """Return the numbers of the lines that hold code: every line of each token that is no comment or space.

    A string or template literal that spans lines holds code on each of them, and code after a block comment on the
    line where it ends counts, because the tokens are the ones `scan` reads.
    """
    found: set[int] = set()
    for kind, value, number in _tokens(text, jsx):
        if kind not in {"comment", "space"}:
            found.update(range(number, number + value.count("\n") + 1))
    return frozenset(found)


def _tokens(text: str, jsx: bool) -> Iterator[tuple[str | None, str, int]]:
    """Yield each token as its kind, its text and the line it starts on."""
    operand = False  # whether the last token that is no comment or space ends an operand, so a `/` after it divides
    previous = ""  # the last token that is no comment or space
    number = 1  # the line the next token starts on
    position = 0
    braces: list[int] = []  # for each template substitution the scan is in, innermost last: the `{` open in it
    parens: list[bool] = []  # for each `(` open, innermost last: whether it opens a header, as `if (` does
    while token := _TOKEN.match(text, position):
        kind, value = token.lastgroup, token.group()
        closing = jsx and previous == "<" and text[position - 1] == "<"  # `<<` is a token of its own
        if value == "/" and not operand and not closing and (regex := _REGEX.match(text, position)):
            token, kind, value = regex, "literal", regex.group()
        elif (value == "`" or (value == "}" and braces and braces[-1] == 0)) and (
            part := _TEMPLATE.match(text, position)
        ):
            if value == "}":
                braces.pop()  # the substitution ends, and its template's text goes on
            if part["open"] is not None:
                braces.append(0)
            # text that opens a substitution ends no operand, so a `/` after it starts a regular expression
            token, kind, value = part, "literal" if part["open"] is None else "substitution", part.group()
        elif braces and value in {"{", "}"}:
            braces[-1] += 1 if value == "{" else -1
        yield kind, value, number
        if kind not in {"comment", "space"}:
            if value == "(":
                parens.append(previous in _HEADERS and not operand)  # `if` after `.` is a property name, an operand
            header = value == ")" and bool(parens) and parens.pop()
            if value != "!" or text.startswith("=", token.end()):  # a postfix `!` leaves the state as it was
                operand = _ends_operand(kind, value, previous, operand) and not header
            previous = value
        number += value.count("\n")
        position = token.end()


def _ends_operand(kind: str | None, value: str, previous: str, operand: bool) -> bool:
    if kind == "word":
        if value == "of":  # the keyword only after an operand, as in `for (x of`; elsewhere a name, as in `of / 2`
            return previous == "." or not operand
        return previous == "." or value not in _BEFORE_REGEX  # after `.` or `?.`, even a keyword is a property name
    return kind in {"literal", "step"} or value in _CLOSERS
