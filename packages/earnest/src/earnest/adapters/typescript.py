"""TypeScript host adapter: comments, code lines and static test declarations, read with no parser and no child process.

One pass over the text tells comments and code from strings, templates, regular expressions and, with `jsx=True` for
`.tsx`, JSX text. It is a lexer that keeps the open brackets, not a parser: it assumes valid TypeScript and reads
anything else as far as it goes.
"""

import re
from typing import NamedTuple

from earnest.index import TYPES, Line, has_marks


# ponytail: what a `{`, `)` or `<` means is judged from the two tokens before it, not from a grammar. So a regular
# expression that opens a statement right after an object type alias with no `;` (`type A = {}` and a line break)
# reads as a division. A TypeScript parser lifts this, at the cost of a dependency.
_TOKEN = re.compile(
    r"(?P<comment>//[^\n\r\u2028\u2029]*|/\*[\s\S]*?(?:\*/|\Z))"
    r"|(?P<literal>'(?:\\[\s\S]|[^'\\\n\r])*'?|\"(?:\\[\s\S]|[^\"\\\n\r])*\"?)"
    r"|(?P<number>\.?[0-9](?:[eE][+-][0-9]|[\w.])*)"
    r"|(?P<word>\#?[\w$\u200c\u200d]+)"
    r"|(?P<space>[\s\ufeff]+)"
    r"|(?P<punct>\?\?|\?\.(?![0-9])|\.\.\.|=>|\+\+|--|[\s\S])",
)
_TEMPLATE = re.compile(r"(?:\\[\s\S]|\$(?!\{)|[^`\\$])*+(?:`|\$\{|\\?\Z)")
_NEWLINE = re.compile(r"[\n\r\u2028\u2029]")
_TAG_TEXT = re.compile(rf"\[\s*(?:{'|'.join(TYPES)})\s*->[^\[\]\n]*\]")
_QUOTED = re.compile(r"'(?:\\.|[^'\\\n])*'|\"(?:\\.|[^\"\\\n])*\"")  # closed on its line
_COMMENT_TEXT = re.compile(r"(?<!:)//[^\n]*|/\*[\s\S]*?(?:\*/|\Z)")  # no `//` of a URL
_WORD_FLAGS = re.compile(r"[\w$]*")
_GAP = re.compile(r"(?:\s|//[^\n\r\u2028\u2029]*|/\*[\s\S]*?\*/)*+")
_NAME = re.compile(r"(?![0-9])[\w$][\w$.:\-]*")
_LABEL = re.compile(r"(?![0-9])[\w$\u200c\u200d]+")
_STRING_ATTRIBUTE = re.compile(r"'[^']*'?|\"[^\"]*\"?")
_JSX_TEXT = re.compile(r"[^{}<>]+")
_CLOSING_TAG = re.compile(r"/[\w$.:\-]*\s*>")  # after a `<`, this `/` opens no regular expression, in any file

_BEFORE_REGEX = frozenset(
    {
        "return",
        "typeof",
        "instanceof",
        "case",
        "in",
        "new",
        "delete",
        "void",
        "throw",
        "yield",
        "await",
        "else",
        "do",
        "default",
        "extends",
    }
)
# After one of these a `{` opens a value or a type, which a `/` can divide, and not a block.
_BEFORE_OBJECT = (_BEFORE_REGEX - {"else", "do"}) | frozenset(
    {"=", "(", "[", ",", ":", "?", "??", "!", "&", "|", "+", "-", "*", "/", "%", "^", "~", "<", "...", "as"}
    | {"satisfies", "const", "let", "var"}
)
# After one of these, or after an operand, `function` and `class` open a declaration and not an expression.
_BEFORE_DECLARATION = frozenset({"", ";", "{", "}", ")", "export", "default", "declare", "abstract", "else", "do"})
# After one of these a `{` in the header of a function or class opens a type or a default, and not the body.
_IN_HEADER = frozenset({":", "|", "&", "<", ",", "=", "=>", "?", "extends"})
_STATEMENTS = frozenset({"block", "body", "switch"})  # each frame that can hold statements
# After one of these a name with `(...)` and then `{` or `:` is a method and not a call.
_BEFORE_METHOD = frozenset(
    {"", "{", ",", ";", "}", "*", "async", "get", "set", "static", "public", "private", "protected", "override"}
)
_TESTS = frozenset({"test", "it", "xtest", "xit", "fit"})  # each a name of Jest's own
_CALLS = _TESTS | {"earnestScenario"}


class _Token(NamedTuple):
    kind: str  # "comment", "space", "directive" (`#!`), "literal", "number", "word", "punct", "tag" (inside a JSX tag) or "text"
    value: str
    start: int


class _State(NamedTuple):
    operand: bool = False  # whether the last significant token ends an operand, so that a `/` after it divides
    previous: str = ""  # the last significant token
    before: str = ""  # the one before it
    before_operand: bool = False  # what `operand` was before the last one
    pending: tuple[tuple[int, bool], ...] = ()  # each `function` or `class` that awaits its body: depth, is a value


class _Frame(NamedTuple):
    # "block", "body" (the block of a function or class expression, which a `/` can divide), "switch", "object", "paren", "subst" (`${`) and "container" (`{` in JSX) hold code, "targs" holds the type
    # arguments of a JSX tag, and "tag" and "text" are a JSX element before and after its `>`.
    kind: str
    flag: bool = False  # "paren": the header of an `if`, `while`, `for` or `with`
    name: str = ""  # "tag" and "text": the element's name
    # the outermost element opened from code holds what to go back to when it proves to be no element
    restore: tuple[int, _State] | None = None  # tokens kept and state
    start: int | None = None  # "tag" and "text": the position of the element's `<`
    depth: int = 0  # "targs": the `<` still open. "switch": each `:` that its last `case` or `default` still awaits


def _match(pattern: re.Pattern[str], text: str, position: int) -> re.Match[str]:
    """Match a pattern that matches at every position asked, such as one that can match no text."""
    if (found := pattern.match(text, position)) is None:
        raise AssertionError(pattern.pattern)
    return found


class _Lexer:
    def __init__(self, text: str, *, jsx: bool) -> None:
        self.text = text
        self.jsx = jsx
        self.position = 0
        self.tokens: list[_Token] = []
        self.frames: list[_Frame] = []
        self.state = _State()
        self.not_jsx: set[int] = set()  # each `<` that opened no element
        self.line_start = self.line_end = -1  # the line that `outside` covers
        self.outside: list[int] = []  # for each position of it, the `/` that ends a regular expression body from there

    def run(self) -> list[_Token]:
        if self.text.startswith("#!"):
            self.emit("directive", _NEWLINE.split(self.text, maxsplit=1)[0])
        while True:
            while self.position < len(self.text):
                top = self.frames[-1].kind if self.frames else ""
                if top == "tag":
                    self.tag()
                elif top == "text":
                    self.jsx_text()
                else:
                    self.code()
            if not any(frame.restore for frame in self.frames):
                return self.tokens
            self.fail(at_end=True)

    def emit(self, kind: str, value: str) -> None:
        self.tokens.append(_Token(kind, value, self.position))
        self.position += len(value)

    def significant(self, value: str, *, operand: bool) -> None:
        state = self.state
        self.state = state._replace(
            operand=operand, previous=value, before=state.previous, before_operand=state.operand
        )

    def code(self) -> None:
        match = _match(_TOKEN, self.text, self.position)  # `punct` takes any character
        kind, value = str(match.lastgroup), match.group()
        if kind in {"comment", "space"}:
            self.emit(kind, value)
        elif kind in {"literal", "number"}:
            self.emit(kind, value)
            if self.state.previous in {"from", "import"} and kind == "literal":  # the module, which ends its statement
                self.significant(";", operand=False)
            else:
                self.significant(value, operand=True)
        elif kind == "word":
            self.word(value)
        elif value == "`":
            self.template(value)
        elif value == "/" and not self.state.operand and not self.closes_tag() and (end := self.regex_end()):
            self.emit("literal", self.text[self.position : end])
            self.significant("/re/", operand=True)
        elif value == "<" and self.jsx and not self.state.operand and self.opens_element():
            self.open_element(_Frame("tag", restore=(len(self.tokens), self.state)))
        else:
            self.punct(value)

    def word(self, value: str) -> None:
        state = self.state
        if state.previous == ".":  # even a keyword is a property name there
            self.emit("word", value)
            self.significant("." + value, operand=True)
            return
        if value in {"break", "continue", "debugger"}:
            self.jump(value)
            return
        if value == "of":
            operand = not state.operand  # a keyword only after the binding of a `for`
        else:
            operand = value not in _BEFORE_REGEX
            if value in {"function", "class"}:
                self.declare(value)
            elif value in {"case", "default"} and self.frames and self.frames[-1].kind == "switch":
                self.frames[-1] = self.frames[-1]._replace(depth=1)
        self.emit("word", value)
        self.significant(value, operand=operand)

    def jump(self, value: str) -> None:
        """Read `break`, `continue` or `debugger`, with the label on its line. It ends its statement without a `;`."""
        self.emit("word", value)
        gap = _match(_GAP, self.text, self.position)
        label = _LABEL.match(self.text, gap.end())
        if value != "debugger" and label and not _NEWLINE.search(gap.group()):
            self.gap()
            self.emit("word", label.group())
        self.significant(";", operand=False)

    def declare(self, value: str) -> None:
        """Await the body of the `function` or `class` here, unless it is a name such as the key in `{ class: 1 }`."""
        state = self.state
        operand, previous = state.operand, state.previous
        if previous == "async" and not self.on_new_line():
            operand, previous = state.before_operand, state.before
        overload = previous == "void" and any(depth == len(self.frames) for depth, _ in state.pending)
        expression = not (operand or overload or previous in _BEFORE_DECLARATION)
        after = self.skip(self.position + len(value))
        if self.text.startswith((":", ",", "?", "!", "=", ";", "}", ")"), after):
            return
        if previous == "," and self.frames and self.frames[-1].kind == "object":
            return
        if self.text.startswith("(", after) and (value == "class" or not (expression or previous == "default")):
            return  # a method: only an expression or a default export has no name
        if not expression:
            self.forget(len(self.frames))
        self.state = self.state._replace(pending=(*self.state.pending, (len(self.frames), expression)))

    def on_new_line(self) -> bool:
        """Return whether a line break stands between the last significant token and here."""
        for token in reversed(self.tokens):
            if token.kind not in {"comment", "space"}:
                break
            if _NEWLINE.search(token.value):
                return True
        return False

    def forget(self, depth: int) -> None:
        """Await no body at this depth or deeper: an overload or a member of an interface has none."""
        self.state = self.state._replace(pending=tuple(each for each in self.state.pending if each[0] < depth))

    def template(self, opening: str) -> None:
        """Emit a template chunk, from its backtick or the `}` of a substitution to the next backtick or `${`."""
        match = _match(_TEMPLATE, self.text, self.position + len(opening))  # it takes the end of the text too
        value = opening + match.group()
        self.emit("literal", value)
        if match.group().endswith("${"):
            self.frames.append(_Frame("subst"))
            self.significant("(", operand=False)
        else:
            self.significant("`", operand=True)

    def punct(self, value: str) -> None:
        state = self.state
        top = self.frames[-1] if self.frames else _Frame("")
        if value == "}":
            self.close_brace()
            return
        if value == ")":
            self.close_paren(top)
            return
        if value == "{":
            self.open_brace()
        elif value == "(":
            header = state.previous in {"if", "while", "for", "with"}
            header = header or (state.previous, state.before) == ("await", "for")
            self.frames.append(_Frame("paren", flag=header, name=state.previous))
        elif top.kind == "targs" and value in {"<", ">"}:
            self.type_arguments(top, value)
        elif value == ";":
            self.forget(len(self.frames))
        elif value == "?" and top.kind == "switch" and top.depth:
            self.frames[-1] = top._replace(depth=top.depth + 1)
        self.emit("punct", value)
        if value in {"!", "++", "--"}:  # prefix or postfix, it leaves the state as it was
            self.state = state._replace(previous=value, before=state.previous)
            return
        if value == ":" and self.ends_label():
            value = ";"
        self.significant("." if value == "?." else value, operand=value == "]")

    def close_paren(self, top: _Frame) -> None:
        header = False
        if top.kind == "paren":
            header = self.frames.pop().flag
            self.forget(len(self.frames) + 1)
        self.emit("punct", ")")
        # the `{` after the header of a `switch` opens the one place where `case` and `default` await a `:`
        self.significant("switch" if top.kind == "paren" and top.name == "switch" else ")", operand=not header)

    def type_arguments(self, top: _Frame, value: str) -> None:
        if value == "<":
            self.frames[-1] = top._replace(depth=top.depth + 1)
        elif self.state.previous != "=>":
            if top.depth > 1:
                self.frames[-1] = top._replace(depth=top.depth - 1)
            else:
                self.frames.pop()

    def ends_label(self) -> bool:
        """Return whether the `:` here ends a `case` or a label, so that a block can follow it."""
        state = self.state
        top = self.frames[-1] if self.frames else _Frame("block")
        if top.kind == "switch" and top.depth:
            self.frames[-1] = top._replace(depth=top.depth - 1)
            return top.depth == 1
        if top.kind not in _STATEMENTS or not state.previous.isidentifier():
            return False
        # a name right after an operand starts a statement, unless a word such as `as` joins the two
        after_statement = state.before_operand and not state.before.isidentifier()
        return after_statement or state.before in {"", ";", "{", "}", ")", "else", "do"}

    def open_brace(self) -> None:
        state = self.state
        if state.pending and state.pending[-1][0] == len(self.frames) and state.previous not in _IN_HEADER:
            kind = "body" if state.pending[-1][1] else "block"
            self.state = state._replace(pending=state.pending[:-1])
        elif state.previous == "switch":
            kind = "switch"
        else:
            kind = "object" if state.previous in _BEFORE_OBJECT else "block"
        self.frames.append(_Frame(kind))

    def close_brace(self) -> None:
        while self.frames and self.frames[-1].kind in {"paren", "targs"}:
            self.frames.pop()
        kind = self.frames.pop().kind if self.frames else "block"
        self.forget(len(self.frames) + 1)
        if kind == "subst":
            self.template("}")
        else:
            self.emit("punct", "}")
            self.significant("}", operand=kind in {"body", "object"})

    def closes_tag(self) -> bool:
        """Return whether the `/` here reads as part of `</p>`."""
        return self.text.startswith("<", self.position - 1) and bool(_CLOSING_TAG.match(self.text, self.position))

    def regex_end(self) -> int:
        """Return where the regular expression that opens here ends, or 0 when its line closes none."""
        start = self.position  # no `//` or `/*` here: `_TOKEN` takes those as a comment
        if not self.line_start <= start < self.line_end:
            self.index_line(start)
        end = self.outside[start + 1 - self.line_start]
        if end <= start + 1:
            return 0
        return _match(_WORD_FLAGS, self.text, end + 1).end()

    def index_line(self, start: int) -> None:
        """Find, for each position from start to the end of its line, the `/` that would close a body from there.

        One pass from the end of the line, so that a line of unclosed `/` costs no more than any other.
        """
        newline = _NEWLINE.search(self.text, start)
        self.line_start, self.line_end = start, newline.start() if newline else len(self.text)
        size = self.line_end - start
        outside, inside = [0] * (size + 2), [0] * (size + 2)  # outside and inside a `[...]` class
        for index in range(size - 1, -1, -1):
            character = self.text[start + index]
            if character == "\\":
                outside[index], inside[index] = outside[index + 2], inside[index + 2]
                continue
            outside[index] = start + index if character == "/" else outside[index + 1]
            inside[index] = inside[index + 1]
            if character == "[":
                outside[index] = inside[index + 1]
            elif character == "]":
                inside[index] = outside[index + 1]
        self.outside = outside

    def skip(self, position: int) -> int:
        """Return the position after the spaces and comments at position."""
        return _match(_GAP, self.text, position).end()

    def opens_element(self) -> bool:
        """Return whether the `<` here can open a JSX element: a `>` or a name follows, and no generic's `,` or `=`."""
        if self.position in self.not_jsx:
            return False
        start = self.skip(self.position + 1)
        if self.text.startswith(">", start):
            return True
        if not (name := _NAME.match(self.text, start)):
            return False
        after = self.skip(name.end())
        if self.text.startswith((",", "="), after):
            return False
        word = _NAME.match(self.text, after)
        if not word or word.group() != "extends" or not _LABEL.fullmatch(name.group()):  # no type is named `a.b`
            return True
        return self.text.startswith(("=", ">", "/"), self.skip(word.end()))  # an attribute named `extends`

    def open_element(self, frame: _Frame) -> None:
        """Read `<` and the name, or `<>` for a fragment."""
        start = self.position
        self.emit("tag", "<")
        self.gap()
        if name := _NAME.match(self.text, self.position):
            self.emit("tag", name.group())
        self.frames.append(frame._replace(name=name.group() if name else "", start=start))
        self.significant("<", operand=False)  # so that a `<` next opens type arguments and no attribute value

    def gap(self) -> None:
        """Emit the spaces and comments here."""
        while match := _TOKEN.match(self.text, self.position):
            if match.lastgroup not in {"comment", "space"}:
                return
            self.emit(match.lastgroup, match.group())

    def tag(self) -> None:
        self.gap()
        text, position = self.text, self.position
        frame = self.frames[-1]
        if position >= len(text):
            return
        if text.startswith("/>", position):
            self.emit("tag", "/>")
            self.close_element()
        elif text[position] == ">":
            self.emit("tag", ">")
            self.frames[-1] = frame._replace(kind="text")
        elif text[position] == "{":
            self.open_container()
        elif text[position] == "<" and self.state.previous != "=":
            self.emit("tag", "<")  # type arguments, as in `<List<string> ...>`
            self.frames.append(_Frame("targs", depth=1))
            self.significant("<", operand=False)
        elif text[position] == "<":
            self.open_element(_Frame("tag"))
        elif attribute := _STRING_ATTRIBUTE.match(text, position) or _NAME.match(text, position):
            self.emit("tag", attribute.group())
            self.significant(attribute.group(), operand=True)
        elif text[position] == "=":
            self.emit("tag", "=")
            self.significant("=", operand=False)
        else:
            self.fail()

    def jsx_text(self) -> None:
        text, position = self.text, self.position
        if chunk := _JSX_TEXT.match(text, position):
            self.emit("text", chunk.group())
        elif text[position] == "{":
            self.open_container()
        elif text[position] != "<":
            self.fail()  # `>` and `}` are no JSX text
        elif text.startswith("/", self.skip(position + 1)):
            self.closing_tag()
        else:
            self.open_element(_Frame("tag"))

    def closing_tag(self) -> None:
        self.emit("tag", "<")
        self.gap()
        self.emit("tag", "/")
        self.gap()
        name = _NAME.match(self.text, self.position)
        if name:
            self.emit("tag", name.group())
        self.gap()
        if (name.group() if name else "") != self.frames[-1].name or not self.text.startswith(">", self.position):
            self.fail()
            return
        self.emit("tag", ">")
        self.close_element()

    def open_container(self) -> None:
        self.emit("punct", "{")
        self.frames.append(_Frame("container"))
        self.significant("(", operand=False)

    def close_element(self) -> None:
        self.frames.pop()
        self.significant("</>", operand=True)

    def fail(self, *, at_end: bool = False) -> None:
        """Go back to the `<` that opened the innermost element read from code, which is then read as an operator.

        A generic such as `<T>(x: T) => T` in a type gets here at its `=>`, since JSX text holds no `>`. An element
        still open inside it would end at the same place, so none of them is tried again. At the end of the text no
        open element closes, so this goes back to the outermost one.
        """
        outermost = next(index for index, frame in enumerate(self.frames) if frame.restore) if at_end else -1
        while True:
            frame = self.frames.pop()
            if frame.start is not None:
                self.not_jsx.add(frame.start)
            if frame.restore and (not at_end or len(self.frames) == outermost):
                break
        kept, self.state = frame.restore
        self.position = frame.start or 0  # an element frame has its start
        del self.tokens[kept:]


def _tokens(text: str, *, jsx: bool) -> tuple[str, list[_Token]]:
    """Return text less one byte order mark and with CRLF as LF, and its tokens."""
    text = text.removeprefix("\ufeff").replace("\r\n", "\n")
    return text, _Lexer(text, jsx=jsx).run()


def scan(text: str, *, jsx: bool = False) -> tuple[Line, ...]:
    """Return the comment lines outside string, template, regular expression and JSX text, one per physical line.

    Set jsx for a `.tsx` file. Lines end at a newline alone, as Git counts them.
    """
    text, tokens = _tokens(text, jsx=jsx)
    comments: list[Line] = []
    number, counted = 1, 0
    for token in tokens:
        if token.kind == "comment":
            number, counted = number + text.count("\n", counted, token.start), token.start
            comments.extend(Line(number + offset, part) for offset, part in enumerate(token.value.split("\n")))
    return tuple(comments)


def unread(text: str, *, jsx: bool = False) -> tuple[Line, ...]:
    """Return each tag that `scan` leaves out and that was probably meant as one, at the line it starts on.

    This assumes nothing about why the reader took a comment for something else. A tag is no valid code, and a string
    that its line does not close is no valid string, so either shows that the text was misread. A regular expression has
    no use for a tag. A template can hold a test's own text, so there only a tag that follows `//` or `/*` counts, in the
    template or before it on its first line. A tag in a string that is closed counts as text.
    """
    if not _TAG_TEXT.search(text):
        return ()
    text, tokens = _tokens(text, jsx=jsx)
    found: list[Line] = []
    number, counted = 1, 0
    index = -1  # the token that holds the tag
    commented: list[tuple[int, int]] | None = None  # what reads as a comment in it, once a tag asks
    for tag in _TAG_TEXT.finditer(text):
        while index + 1 < len(tokens) and tokens[index + 1].start <= tag.start():
            index += 1
            commented = None
        token = tokens[index]
        if token.kind == "comment" or not has_marks(tag.group()) or _QUOTED.fullmatch(token.value):
            continue
        if token.value.startswith(("`", "}")) and token.kind == "literal":
            if commented is None:
                line, end = text.rfind("\n", 0, token.start) + 1, token.start + len(token.value)
                commented = [match.span() for match in _COMMENT_TEXT.finditer(text, line, end)]
            if not any(first < tag.start() < last for first, last in commented):
                continue
        number, counted = number + text.count("\n", counted, tag.start()), tag.start()
        found.append(Line(number, tag.group()))
    return tuple(found)


def code_lines(text: str, *, jsx: bool = False) -> frozenset[int]:
    """Return the numbers of the lines that hold code: every line of each token that is no comment or space.

    A string, template literal or JSX text that spans lines holds code on each of them that is not blank inside JSX
    text, and code after a block comment on the line where it ends counts.
    """
    text, tokens = _tokens(text, jsx=jsx)
    found: set[int] = set()
    number, counted = 1, 0
    for token in tokens:
        if token.kind in {"comment", "space"}:
            continue
        number, counted = number + text.count("\n", counted, token.start), token.start
        if token.kind == "text":
            found.update(number + offset for offset, part in enumerate(token.value.split("\n")) if part.strip())
        else:
            found.update(range(number, number + token.value.count("\n") + 1))
    return frozenset(found)


def declarations(text: str, *, jsx: bool = False) -> tuple[tuple[int, int, str], ...]:
    """Return the line, column and form of each static `test`, `it`, `xtest`, `xit`, `fit` or `earnestScenario` call.

    Both count from 1 and point at the name that starts the call. The column counts UTF-16 code units. The form is
    "test" for a call of a test name, also of `test` and `it` with `.only`, `.skip` or `.todo`, "scenario" for
    `earnestScenario`, and else the spelling, such as "it.each". An aliased call is not found. `fit` is the code's own
    function in a file that `owns_fit`, and inside another call found here, since a test cannot hold a test.
    """
    text, tokens = _tokens(text, jsx=jsx)
    code = [token for token in tokens if token.kind not in {"comment", "space"}]
    values = [token.value if token.kind in {"word", "punct"} else token.kind for token in code]
    values += ["", "", ""]  # so that a look ahead needs no bounds check
    closes = _closing_parens(values)
    calls = _CALLS - {"fit"} if _declares_fit(code, values) else _CALLS
    found: list[tuple[int, int, str]] = []
    number, counted, column = 1, 0, 1  # the line and column of the position counted
    inside = 0  # the index after the last call found
    for index, token in enumerate(code):
        if token.kind != "word" or token.value not in calls or (token.value == "fit" and index < inside):
            continue
        if (form := _form(code, values, closes, index)) is None:
            continue
        if form in {"test", "scenario"}:
            inside = max(inside, closes.get(values.index("(", index), 0))
        lines = text.count("\n", counted, token.start)
        if lines:
            counted, column = text.rfind("\n", counted, token.start) + 1, 1
        column += len(text[counted : token.start].encode("utf-16-le", "surrogatepass")) // 2
        number, counted = number + lines, token.start
        found.append((number, column, form))
    return tuple(found)


def owns_fit(text: str) -> bool:
    """Return whether the file declares the name `fit`, or imports it from anything but `@jest/globals`."""
    code = [token for token in _tokens(text, jsx=False)[1] if token.kind not in {"comment", "space"}]
    values = [token.value if token.kind in {"word", "punct"} else token.kind for token in code]
    return _declares_fit(code, [*values, "", "", ""])


# ponytail: a parameter named `fit`, or one in a later declarator of `const a = 1, fit = 2`, is not seen. The call is
# then read as Jest's, and the run stops if it is not.
def _declares_fit(code: list[_Token], values: list[str]) -> bool:
    for index, value in enumerate(values[: len(code)]):
        previous = values[index - 1] if index else ""
        if previous in {".", "declare"}:
            continue
        if value == "import" and values[index + 1] not in {"(", "."}:
            if _imports_fit(code, values, index + 1):
                return True
        elif value in {"const", "let", "var", "function", "class"}:
            after = index + (2 if values[index + 1] == "*" else 1)
            if values[after] == "fit" or (values[after] in {"{", "["} and _binds_fit(values, after)):
                return True
    return False


def _imports_fit(code: list[_Token], values: list[str], start: int) -> bool:
    """Return whether the import that goes on at start binds the value `fit` from another module than Jest's."""
    if values[start] == "type" and values[start + 1] not in {"from", ",", "="}:
        return False
    bound = False
    for index in range(start, len(code)):
        if code[index].kind == "literal" and values[index + 1] != "as":
            return bound and code[index].value[1:-1] != "@jest/globals"
        if values[index] == "fit" and values[index - 1] != "type":
            bound = bound or values[index + 1] in {",", "}", "from", "="}
    return False


def _binds_fit(values: list[str], opening: int) -> bool:
    """Return whether the destructuring pattern that opens here binds the name `fit`."""
    depth = 0
    for index in range(opening, len(values)):
        value = values[index]
        depth += (value in {"{", "["}) - (value in {"}", "]"})
        if not depth:
            break
        if (
            value == "fit"
            and values[index - 1] in {"{", "[", ",", ":", "..."}
            and values[index + 1] in {",", "}", "]", "="}
        ):
            return True
    return False


def _form(code: list[_Token], values: list[str], closes: dict[int, int], index: int) -> str | None:
    """Return the form of the call that the name at index starts, or None when it starts none."""
    previous = values[index - 1] if index else ""
    before = values[index - 2] if index > 1 else ""
    if previous in {".", "?.", "function"} or (previous, before) == ("*", "function"):
        return None
    names = [values[index]]
    after = index + 1
    while values[after] in {".", "?."} and after + 1 < len(code) and code[after + 1].kind == "word":
        names.append(values[after + 1])
        after += 2
    member = len(names) > 1
    if member and values[after] == "<":
        after = _past_type_arguments(values, after)
    tagged = member and after < len(code) and code[after].kind == "literal" and code[after].value.startswith("`")
    if values[after] != "(" and not tagged:
        return None
    if not member:
        if previous in _BEFORE_METHOD and values[closes.get(after, len(code))] in {"{", ":"}:
            return None
        return "scenario" if names == ["earnestScenario"] else "test"
    supported = names[0] in {"test", "it"} and names[1:] in (["only"], ["skip"], ["todo"])
    return "test" if supported and not tagged else ".".join(names)


def _closing_parens(values: list[str]) -> dict[int, int]:
    """Return, for each `(` that closes, the index after its `)`."""
    closes: dict[int, int] = {}
    opened: list[int] = []
    for index, value in enumerate(values):
        if value == "(":
            opened.append(index)
        elif value == ")" and opened:
            closes[opened.pop()] = index + 1
    return closes


def _past_type_arguments(values: list[str], index: int) -> int:
    """Return the index after the `>` that matches the `<` at index."""
    depth = 0
    while index < len(values) - 1:
        depth += (values[index] == "<") - (values[index] == ">")
        index += 1
        if not depth:
            break
    return index
