import re
from typing import NamedTuple

from earnest.index import LOOSE_TAG_TEXT, Line, has_marks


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
_CLOSED_STRING = re.compile(r"'(?:\\.|[^'\\\n])*'|\"(?:\\.|[^\"\\\n])*\"")
_COMMENT_IN_PLAIN_TEXT = re.compile(
    r"(?P<line_but_not_url>(?<!:)//[^\n]*)"
    r"|(?P<block_but_not_path>(?<![\w.*@'\"\\/}])/\*[\s\S]*?(?:\*/|\Z))"
)
_WORD_FLAGS = re.compile(r"[\w$]*")
_GAP = re.compile(r"(?:\s|//[^\n\r\u2028\u2029]*|/\*[\s\S]*?\*/)*+")
_NAME = re.compile(r"(?![0-9])[\w$][\w$.:\-]*")
_LABEL = re.compile(r"(?![0-9])[\w$\u200c\u200d]+")
_STRING_ATTRIBUTE = re.compile(r"'[^']*'?|\"[^\"]*\"?")
_JSX_TEXT = re.compile(r"[^{}<>]+")
_CLOSING_TAG = re.compile(r"/[\w$.:\-]*\s*>")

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
_BEFORE_OBJECT = (_BEFORE_REGEX - {"else", "do"}) | frozenset(
    {"=", "(", "[", ",", ":", "?", "??", "!", "&", "|", "+", "-", "*", "/", "%", "^", "~", "<", "...", "as"}
    | {"satisfies", "const", "let", "var"}
)
_BEFORE_DECLARATION = frozenset({"", ";", "{", "}", ")", "export", "default", "declare", "abstract", "else", "do"})
_NOT_BEFORE_BODY = frozenset({":", "|", "&", "<", ",", "=", "=>", "?", "extends"})
_STATEMENTS = frozenset({"block", "body", "switch"})
_BEFORE_METHOD = frozenset(
    {"", "{", ",", ";", "}", "*", "async", "get", "set", "static", "public", "private", "protected", "override"}
)
_TESTS = frozenset({"test", "it", "xtest", "xit", "fit"})
_CALLS = _TESTS | {"earnestScenario"}


class _Token(NamedTuple):
    kind: str
    value: str
    start: int
    line: int


class _AwaitedBody(NamedTuple):
    depth: int
    is_expression: bool


class _State(NamedTuple):
    previous_is_operand: bool = False
    previous: str = ""
    before: str = ""
    before_is_operand: bool = False
    awaiting_body: tuple[_AwaitedBody, ...] = ()


class _Frame(NamedTuple):
    kind: str
    is_header: bool = False
    name: str = ""
    backtrack_to: tuple[int, _State] | None = None
    element_start: int | None = None
    unclosed: int = 0


def _certain_match(pattern: re.Pattern[str], text: str, position: int) -> re.Match[str]:
    if (found := pattern.match(text, position)) is None:
        raise AssertionError(pattern.pattern)
    return found


class _Lexer:
    def __init__(self, text: str, *, jsx: bool) -> None:
        self.text = text
        self.jsx = jsx
        self.position = 0
        self.line = 1
        self.tokens: list[_Token] = []
        self.frames: list[_Frame] = []
        self.state = _State()
        self.not_jsx: set[int] = set()
        self.indexed_start = self.indexed_end = -1
        self.closing_slashes: list[int] = []

    def run(self) -> list[_Token]:
        if self.text.startswith("#!"):
            self.emit(_NEWLINE.split(self.text, maxsplit=1)[0])
        while True:
            while self.position < len(self.text):
                top = self.frames[-1].kind if self.frames else ""
                if top == "tag":
                    self.tag()
                elif top == "text":
                    self.jsx_text()
                else:
                    self.code()
            if not any(frame.backtrack_to for frame in self.frames):
                return self.tokens
            self.reject_element(at_end=True)

    def emit(self, value: str, kind: str = "other") -> None:
        self.tokens.append(_Token(kind, value, self.position, self.line))
        self.position += len(value)
        self.line += value.count("\n")

    def significant(self, value: str, *, operand: bool = False) -> None:
        state = self.state
        self.state = state._replace(
            previous_is_operand=operand,
            previous=value,
            before=state.previous,
            before_is_operand=state.previous_is_operand,
        )

    def code(self) -> None:
        match = _certain_match(_TOKEN, self.text, self.position)
        kind, value = str(match.lastgroup), match.group()
        if kind in {"comment", "space"}:
            self.emit(value, kind)
        elif kind in {"literal", "number"}:
            self.emit(value, kind)
            ends_import = self.state.previous in {"from", "import"} and kind == "literal"
            if ends_import:
                self.significant(";")
            else:
                self.significant(value, operand=True)
        elif kind == "word":
            self.word(value)
        elif value == "`":
            self.template(value)
        elif (
            value == "/" and not self.state.previous_is_operand and not self.closes_tag() and (end := self.regex_end())
        ):
            self.emit(self.text[self.position : end], "literal")
            self.significant("/re/", operand=True)
        elif value == "<" and self.jsx and not self.state.previous_is_operand and self.opens_element():
            self.open_element(_Frame("tag", backtrack_to=(len(self.tokens), self.state)))
        else:
            self.punct(value)

    def word(self, value: str) -> None:
        state = self.state
        if state.previous == ".":  # even a keyword is a property name there
            self.emit(value, "word")
            self.significant("." + value, operand=True)
            return
        if value in {"break", "continue", "debugger"}:
            self.jump(value)
            return
        if value == "of":
            operand = not state.previous_is_operand  # a keyword only after the binding of a `for`
        else:
            operand = value not in _BEFORE_REGEX
            if value in {"function", "class"}:
                self.await_body(value)
            elif value in {"case", "default"} and self.frames and self.frames[-1].kind == "switch":
                self.frames[-1] = self.frames[-1]._replace(unclosed=1)
        self.emit(value, "word")
        self.significant(value, operand=operand)

    def jump(self, value: str) -> None:
        """`break`, `continue` and `debugger` end their statement without a `;`, also with a label on their line."""
        self.emit(value, "word")
        gap = _certain_match(_GAP, self.text, self.position)
        label = _LABEL.match(self.text, gap.end())
        if label and not _NEWLINE.search(gap.group()):
            self.gap()
            self.emit(label.group(), "word")
        self.significant(";")

    def await_body(self, value: str) -> None:
        state = self.state
        operand, previous = state.previous_is_operand, state.previous
        if previous == "async" and not self.on_new_line():
            operand, previous = state.before_is_operand, state.before
        expression = not (operand or previous in _BEFORE_DECLARATION)
        after = self.skip(self.position + len(value))
        if self.text.startswith((":", ",", "?", "!", "="), after):
            return
        if self.text.startswith("(", after) and not (expression or previous == "default"):
            return  # a method: only an expression or a default export has no name
        if not expression:
            self.stop_awaiting_bodies(len(self.frames))
        awaited = _AwaitedBody(len(self.frames), expression)
        self.state = self.state._replace(awaiting_body=(*self.state.awaiting_body, awaited))

    def on_new_line(self) -> bool:
        for token in reversed(self.tokens):
            if token.kind not in {"comment", "space"}:
                break
            if _NEWLINE.search(token.value):
                return True
        return False

    def stop_awaiting_bodies(self, depth: int) -> None:
        """A TypeScript overload or interface member has no body."""
        shallower = tuple(each for each in self.state.awaiting_body if each.depth < depth)
        self.state = self.state._replace(awaiting_body=shallower)

    def template(self, opening: str) -> None:
        match = _certain_match(_TEMPLATE, self.text, self.position + len(opening))
        value = opening + match.group()
        self.emit(value, "literal")
        if match.group().endswith("${"):
            self.frames.append(_Frame("subst"))
            self.significant("(")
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
            self.frames.append(_Frame("paren", is_header=header, name=state.previous))
        elif top.kind == "targs" and value in {"<", ">"}:
            self.type_arguments(top, value)
        elif value == ";":
            self.stop_awaiting_bodies(len(self.frames))
        elif value == "?" and top.kind == "switch" and top.unclosed:
            self.frames[-1] = top._replace(unclosed=top.unclosed + 1)
        self.emit(value, "punct")
        if value in {"!", "++", "--"}:  # each can be prefix or postfix
            self.state = state._replace(previous=value, before=state.previous)
            return
        if value == ":" and self.ends_label():
            value = ";"
        self.significant("." if value == "?." else value, operand=value == "]")

    def close_paren(self, top: _Frame) -> None:
        header = False
        if top.kind == "paren":
            header = self.frames.pop().is_header
        self.emit(")", "punct")
        closes_switch_header = top.kind == "paren" and top.name == "switch"
        self.significant("switch" if closes_switch_header else ")", operand=not header)

    def type_arguments(self, top: _Frame, value: str) -> None:
        if value == "<":
            self.frames[-1] = top._replace(unclosed=top.unclosed + 1)
        elif top.unclosed > 1:
            self.frames[-1] = top._replace(unclosed=top.unclosed - 1)
        else:
            self.frames.pop()

    def ends_label(self) -> bool:
        state = self.state
        top = self.frames[-1] if self.frames else _Frame("block")
        if top.kind == "switch" and top.unclosed:
            self.frames[-1] = top._replace(unclosed=top.unclosed - 1)
            return top.unclosed == 1
        if top.kind not in _STATEMENTS or not state.previous.isidentifier():
            return False
        starts_statement = state.before_is_operand and not state.before.isidentifier()
        return starts_statement or state.before in {"", ";", "{", "}", ")", "else", "do"}

    def open_brace(self) -> None:
        state = self.state
        awaiting = state.awaiting_body
        if awaiting and awaiting[-1].depth == len(self.frames) and state.previous not in _NOT_BEFORE_BODY:
            kind = "body" if awaiting[-1].is_expression else "block"
            self.state = state._replace(awaiting_body=awaiting[:-1])
        elif state.previous == "switch":
            kind = "switch"
        else:
            kind = "object" if state.previous in _BEFORE_OBJECT else "block"
        self.frames.append(_Frame(kind))

    def close_brace(self) -> None:
        while self.frames and self.frames[-1].kind == "paren":
            self.frames.pop()
        kind = self.frames.pop().kind if self.frames else "block"
        self.stop_awaiting_bodies(len(self.frames) + 1)
        if kind == "subst":
            self.template("}")
        else:
            self.emit("}", "punct")
            self.significant("}", operand=kind in {"body", "object"})

    def closes_tag(self) -> bool:
        return self.text.startswith("<", self.position - 1) and bool(_CLOSING_TAG.match(self.text, self.position))

    def regex_end(self) -> int:
        start = self.position
        if not self.indexed_start <= start < self.indexed_end:
            self.index_closing_slashes(start)
        end = self.closing_slashes[start + 1 - self.indexed_start]
        if end <= start + 1:
            return 0
        return _certain_match(_WORD_FLAGS, self.text, end + 1).end()

    def index_closing_slashes(self, start: int) -> None:
        newline = _NEWLINE.search(self.text, start)
        self.indexed_start, self.indexed_end = start, newline.start() if newline else len(self.text)
        size = self.indexed_end - start
        outside_class, inside_class = [0] * (size + 2), [0] * (size + 2)
        for index in range(size - 1, -1, -1):
            character = self.text[start + index]
            if character == "\\":
                outside_class[index], inside_class[index] = outside_class[index + 2], inside_class[index + 2]
                continue
            outside_class[index] = start + index if character == "/" else outside_class[index + 1]
            inside_class[index] = inside_class[index + 1]
            if character == "[":
                outside_class[index] = inside_class[index + 1]
            elif character == "]":
                inside_class[index] = outside_class[index + 1]
        self.closing_slashes = outside_class

    def skip(self, position: int) -> int:
        return _certain_match(_GAP, self.text, position).end()

    def opens_element(self) -> bool:
        """In TSX a generic's `=` or `extends` after the name means that this `<` opens no element."""
        if self.position in self.not_jsx:
            return False
        start = self.skip(self.position + 1)
        if self.text.startswith(">", start):
            return True
        if not (name := _NAME.match(self.text, start)):
            return False
        after = self.skip(name.end())
        if self.text.startswith("=", after):
            return False
        word = _NAME.match(self.text, after)
        if not word or word.group() != "extends" or not _LABEL.fullmatch(name.group()):  # no type is named `a.b`
            return True
        return self.text.startswith(("=", ">", "/"), self.skip(word.end()))  # an attribute named `extends`

    def open_element(self, frame: _Frame) -> None:
        start = self.position
        self.emit("<")
        self.gap()
        if name := _NAME.match(self.text, self.position):
            self.emit(name.group())
        self.frames.append(frame._replace(name=name.group() if name else "", element_start=start))
        self.significant("<")

    def gap(self) -> None:
        while match := _TOKEN.match(self.text, self.position):
            if match.lastgroup not in {"comment", "space"}:
                return
            self.emit(match.group(), match.lastgroup)

    def tag(self) -> None:
        self.gap()
        text, position = self.text, self.position
        frame = self.frames[-1]
        if position >= len(text):
            return
        if text.startswith("/>", position):
            self.emit("/>")
            self.close_element()
        elif text[position] == ">":
            self.emit(">")
            self.frames[-1] = frame._replace(kind="text")
        elif text[position] == "{":
            self.open_container()
        elif text[position] == "<" and self.state.previous != "=":
            self.emit("<")
            self.frames.append(_Frame("targs", unclosed=1))
            self.significant("<")
        elif text[position] == "<":
            self.open_element(_Frame("tag"))
        elif attribute := _STRING_ATTRIBUTE.match(text, position) or _NAME.match(text, position):
            self.emit(attribute.group())
            self.significant(attribute.group(), operand=True)
        elif text[position] == "=":
            self.emit("=")
            self.significant("=")
        else:
            self.reject_element()

    def jsx_text(self) -> None:
        text, position = self.text, self.position
        if chunk := _JSX_TEXT.match(text, position):
            self.emit(chunk.group())
        elif text[position] == "{":
            self.open_container()
        elif text[position] != "<":
            self.reject_element()  # `>` and `}` are no JSX text
        elif text.startswith("/", self.skip(position + 1)):
            self.closing_tag()
        else:
            self.open_element(_Frame("tag"))

    def closing_tag(self) -> None:
        self.emit("<")
        self.gap()
        self.emit("/")
        self.gap()
        name = _NAME.match(self.text, self.position)
        if name:
            self.emit(name.group())
        self.gap()
        if (name.group() if name else "") != self.frames[-1].name or not self.text.startswith(">", self.position):
            self.reject_element()
            return
        self.emit(">")
        self.close_element()

    def open_container(self) -> None:
        self.emit("{", "punct")
        self.frames.append(_Frame("container"))
        self.significant("(")

    def close_element(self) -> None:
        self.frames.pop()
        self.significant("</>", operand=True)

    def reject_element(self, *, at_end: bool = False) -> None:
        outermost = next(index for index, frame in enumerate(self.frames) if frame.backtrack_to) if at_end else -1
        while True:
            frame = self.frames.pop()
            if frame.element_start is not None:
                self.not_jsx.add(frame.element_start)
            if frame.backtrack_to and (not at_end or len(self.frames) == outermost):
                break
        kept, self.state = frame.backtrack_to
        first = self.tokens[kept]
        self.position, self.line = first.start, first.line
        del self.tokens[kept:]


def _code(tokens: list[_Token]) -> list[_Token]:
    return [token for token in tokens if token.kind not in {"comment", "space"}]


def _padded_values(code: list[_Token]) -> list[str]:
    return [token.value if token.kind in {"word", "punct"} else token.kind for token in code] + [""] * 3


def _tokens(text: str, *, jsx: bool) -> tuple[str, list[_Token]]:
    text = text.removeprefix("\ufeff").replace("\r\n", "\n")
    return text, _Lexer(text, jsx=jsx).run()


def scan(text: str, *, jsx: bool = False) -> tuple[Line, ...]:
    """Return the comment lines outside string, template, regular expression and JSX text, one per physical line.

    Set jsx for a `.tsx` file. Lines end at a newline alone, as Git counts them.
    """
    comments: list[Line] = []
    for token in _tokens(text, jsx=jsx)[1]:
        if token.kind == "comment":
            comments.extend(Line(number, part) for number, part in enumerate(token.value.split("\n"), token.line))
    return tuple(comments)


def unread(text: str, *, jsx: bool) -> tuple[Line, ...]:
    """Return each tag that `scan` leaves out and that was probably meant as one, at the line it starts on."""
    if not LOOSE_TAG_TEXT.search(text):
        return ()
    text, tokens = _tokens(text, jsx=jsx)
    plain_comments = [match.span() for match in _COMMENT_IN_PLAIN_TEXT.finditer(text)]
    found: list[Line] = []
    number, counted = 1, 0
    index, next_comment = -1, 0
    in_closed_string = False
    for tag in LOOSE_TAG_TEXT.finditer(text):
        at, held = tag.start(), index
        while index + 1 < len(tokens) and tokens[index + 1].start <= at:
            index += 1
        while next_comment < len(plain_comments) and plain_comments[next_comment][1] <= at:
            next_comment += 1
        token = tokens[index]
        if index != held:
            in_closed_string = _CLOSED_STRING.fullmatch(token.value) is not None
        if token.kind == "comment" or in_closed_string or not has_marks(tag.group()):
            continue
        template = token.kind == "literal" and token.value.startswith(("`", "}"))
        commented = next_comment < len(plain_comments) and plain_comments[next_comment][0] <= at
        if template and not commented:
            continue
        number, counted = number + text.count("\n", counted, at), at
        found.append(Line(number, tag.group()))
    return tuple(found)


def code_lines(text: str, *, jsx: bool = False) -> frozenset[int]:
    """Return the numbers of the lines that hold code: every line of each token that is no comment or space."""
    found: set[int] = set()
    for token in _code(_tokens(text, jsx=jsx)[1]):
        found.update(range(token.line, token.line + token.value.count("\n") + 1))
    return frozenset(found)


def declarations(text: str, *, jsx: bool = False) -> tuple[tuple[int, int, str], ...]:
    """Return the line, column and form of each static `test`, `it`, `xtest`, `xit`, `fit` or `earnestScenario` call.

    Both count from 1 and point at the name that starts the call. The column counts UTF-16 code units. The form is
    "test" for a call of a test name, also of `test` and `it` with `.only`, `.skip` or `.todo`, "scenario" for
    `earnestScenario`, and else the spelling, such as "it.each". An aliased call is not found. `fit` is the code's own
    function in a file that `owns_fit`, and inside another call found here, since a test cannot hold a test.
    """
    text, tokens = _tokens(text, jsx=jsx)
    code = _code(tokens)
    values = _padded_values(code)
    closes = _closing_parens(values)
    calls = _CALLS - {"fit"} if _declares_fit(code, values) else _CALLS
    found: list[tuple[int, int, str]] = []
    number, counted, column = 1, 0, 1
    inside = 0
    for index, token in enumerate(code):
        if token.kind != "word" or token.value not in calls or (token.value == "fit" and index < inside):
            continue
        if (form := _form(code, values, closes, index)) is None:
            continue
        if form in {"test", "scenario"}:
            inside = max(inside, closes.get(values.index("(", index), 0))
        if token.line != number:
            number, counted, column = token.line, text.rfind("\n", counted, token.start) + 1, 1
        column += len(text[counted : token.start].encode("utf-16-le", "surrogatepass")) // 2
        counted = token.start
        found.append((number, column, form))
    return tuple(found)


def owns_fit(text: str) -> bool:
    """Return whether the file declares a value `fit`, or imports one from anything but `@jest/globals`."""
    code = _code(_tokens(text, jsx=False)[1])
    return _declares_fit(code, _padded_values(code))


def _declares_fit(code: list[_Token], values: list[str]) -> bool:
    for index, value in enumerate(values[: len(code)]):
        if values[index - 1] in {".", "declare"}:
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
    if values[start] == "type" and values[start + 1] != ",":
        return False
    bound = False
    for index in range(start, len(code)):
        if code[index].kind == "literal" and values[index + 1] != "as":
            return bound and code[index].value[1:-1] != "@jest/globals"
        if values[index] == "=":  # `import a = B.c` or `import a = require("m")`, which binds the whole module
            return bound
        if values[index] == "fit" and values[index - 1] != "type":
            bound = bound or values[index + 1] in {",", "}", "from", "="}
    return False


def _binds_fit(values: list[str], opening: int) -> bool:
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
    previous = values[index - 1]
    if previous in {".", "?.", "function"}:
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
    closes: dict[int, int] = {}
    opened: list[int] = []
    for index, value in enumerate(values):
        if value == "(":
            opened.append(index)
        elif value == ")" and opened:
            closes[opened.pop()] = index + 1
    return closes


def _past_type_arguments(values: list[str], index: int) -> int:
    depth = 0
    while index < len(values) - 1:
        depth += (values[index] == "<") - (values[index] == ">")
        index += 1
        if not depth:
            break
    return index
