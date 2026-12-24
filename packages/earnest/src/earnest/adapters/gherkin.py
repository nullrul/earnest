"""Read a feature file with the parser that pytest-bdd uses, and find the individual cases a runner must execute."""

import io
import re
from collections.abc import Iterator, Sequence
from typing import Any

from gherkin.dialect import Dialect
from gherkin.errors import CompositeParserException
from gherkin.parser import Parser
from gherkin.token_scanner import TokenScanner

from earnest.index import ID_ENTRY, BddExample, BddScenario, Line, Problem, Source, UnreadTag


type _Node = dict[str, Any]  # one part of the parser's tree

_PARAMETER = re.compile(r"<(.+?)>")  # the pattern of pytest-bdd
_CLOSED_ROW = re.compile(r"(?:\\.|[^\\])*\|")
_REJECTED_FIX = (
    "none of its scenarios is read. Correct this line or what puts it out of place, such as a doc string above it that"
    " is never closed. The Gherkin parser says"
)
_BINARY_FIX = (
    "none of its scenarios is read. If it is a feature file, remove the NUL byte in this line, or save the file as UTF-8"
    " if it is in another encoding, such as UTF-16"
)
_EXAMPLES_FIX = (
    "give it Examples tables with a uniquely named column for each `<name>` in its title and steps, a `|` at the end of"
    " each row, and rows that differ in their rendered title or steps"
)


def _scenarios(parent: _Node, steps: tuple[str, ...] = ()) -> Iterator[tuple[_Node, tuple[str, ...]]]:
    """Yield each scenario of a feature or rule, with its steps after those of the backgrounds that apply to it."""
    for child in parent["children"]:
        ((kind, node),) = child.items()
        if kind == "rule":
            yield from _scenarios(node, steps)
            continue
        own = steps + tuple(step["text"] for step in node["steps"])
        if kind == "background":
            steps = own  # the parser puts it before the scenarios
        else:
            yield node, own


def _render(title: str, steps: tuple[str, ...], names: list[str], cells: list[str]) -> tuple[str, tuple[str, ...]]:
    values = dict(zip(names, cells, strict=True))
    title, *body = (_PARAMETER.sub(lambda match: values[match[1]], text) for text in (title, *steps))
    return title, tuple(body)


def _doubled(cells: list[str]) -> list[str]:
    """Return the cells as pytest-bdd holds them, those of the heading row too: with each backslash doubled."""
    return [cell.replace("\\", "\\\\") for cell in cells]


def _table(table: _Node, title: str, steps: tuple[str, ...], lines: Sequence[str]) -> list[BddExample]:
    """Reject the entire table if a row or placeholder cannot be resolved uniquely."""
    if "tableHeader" not in table:
        return []
    rows = [table["tableHeader"], *table["tableBody"]]
    # The parser drops the text after the last pipe of a row without a word.
    if not all(_CLOSED_ROW.fullmatch(lines[row["location"]["line"] - 1].strip()) for row in rows):
        return []
    names, *cells = [[cell["value"] for cell in row["cells"]] for row in rows]
    if not names or not all(names) or len(set(names)) != len(names):
        return []
    examples = []
    for row, texts in zip(rows[1:], cells, strict=True):
        try:
            written = _render(title, steps, names, texts)
            rendered = _render(title, steps, _doubled(names), _doubled(texts))
        except KeyError:
            return []
        examples.append(BddExample(row["location"]["line"], *rendered, None if written == rendered else written))
    return examples


def _examples(scenario: _Node, steps: tuple[str, ...], lines: Sequence[str]) -> tuple[BddExample, ...]:
    """Return a case for each row, or none if a table has no usable row or two rows look the same to the runner."""
    title = scenario["name"]
    tables = [_table(table, title, steps, lines) for table in scenario["examples"]]
    examples = tuple(row for table in tables for row in table)
    # A runner can identify a row only by its rendered title and steps, never by execution order.
    texts = {(row.title, row.steps) for row in examples}, {row.jest_text for row in examples}
    if not all(tables) or any(len(distinct) != len(examples) for distinct in texts):
        return ()
    return examples


def _idle(node: _Node, path: str) -> Iterator[UnreadTag]:
    """Yield each scenario ID that tags a feature, rule or Examples heading, where it links no scenario."""
    for child in [*node.get("children", ()), *node.get("examples", ())]:
        yield from _idle(child.get("rule") or child.get("scenario") or child, path)
    for tag in () if "steps" in node else node.get("tags", ()):
        name = tag["name"].removeprefix("@")
        if (match := ID_ENTRY.fullmatch(name)) and match[2] == "scn":
            yield UnreadTag(path, tag["location"]["line"], name)


def binary(path: str, before: bytes) -> Source:
    """Report a feature file that counts as binary, at the line of the NUL byte that follows the bytes before."""
    line = len(io.StringIO(before.decode("latin-1") + "\0", newline=None).readlines())
    return Source(path, (), problems=(Problem("binary-feature", path, line, path, _BINARY_FIX),))


def scan(path: str, text: str) -> Source:
    """Read every scenario with its direct tags. A file that the parser rejects and an outline without cases are problems.

    A line ends as pytest-bdd reads it: at a newline, a carriage return or both.
    """
    scanner = TokenScanner("")
    scanner.io = io.StringIO(text, newline=None)  # given the text itself, it would open a file of that name
    lines = scanner.io.getvalue().split("\n")
    try:
        feature = Parser().parse(scanner).get("feature", {"children": [], "language": "en"})
    except CompositeParserException as error:
        line = error.errors[0].location["line"]
        fix = f"{_REJECTED_FIX} `{error.errors[0]}`"
        return Source(path, (), problems=(Problem("bad-feature", path, line, path, fix),))
    outlines = Dialect.for_name(feature["language"]).scenario_outline_keywords
    scenarios = []
    problems = []
    for node, steps in _scenarios(feature):
        line, title = node["location"]["line"], node["name"]
        if node["examples"] or node["keyword"] in outlines:
            examples = _examples(node, steps, lines)
        else:
            examples = (BddExample(line, title, steps),)
        if not examples:
            problems.append(Problem("no-examples", path, line, title, _EXAMPLES_FIX))
        tags = tuple(Line(tag["location"]["line"], tag["name"].removeprefix("@")) for tag in node["tags"])
        scenarios.append(BddScenario(path, line, title, tags, examples))
    return Source(path, (), scenarios=tuple(scenarios), unread=tuple(_idle(feature, path)), problems=tuple(problems))
