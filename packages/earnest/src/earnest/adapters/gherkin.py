"""Locate English Gherkin scenarios and the individual cases a runner must execute."""

import re
from collections.abc import Iterator
from dataclasses import dataclass, field

from earnest.index import BddExample, BddScenario, Line, split_lines


_HEADING = re.compile(
    r"(Feature|Business Need|Ability|Rule|Background|Scenario|Example|Scenario Outline|Scenario Template|Examples|Scenarios):(.*)"
)
_OUTLINES = {"Scenario Outline", "Scenario Template"}
_CASES = {"Scenario", "Example", *_OUTLINES}
_STEP_SECTIONS = _CASES | {"Background"}
_STEP = re.compile(r"(?:Given|When|Then|And|But|\*)\s+(.+)")
_PARAMETER = re.compile(r"<([^<>]+)>")
_ESCAPES = {"n": "\n", "|": "|", "\\": "\\"}


@dataclass
class _Section:
    """One heading, with the steps and separate Examples tables below it."""

    kind: str
    line: int
    title: str
    tags: tuple[Line, ...]
    steps: list[str] = field(default_factory=list)
    tables: list[list[Line]] = field(default_factory=list)

    def add(self, line: Line) -> None:
        """Ignore step data tables. Once an Examples table starts, retain even malformed rows."""
        if self.tables:
            if self.tables[-1] or line.text.startswith("|"):
                self.tables[-1].append(line)
        elif step := _STEP.fullmatch(line.text):
            self.steps.append(step[1])


def _lines(text: str) -> Iterator[Line]:
    """Only a step can introduce a doc string. Quoted descriptions leave following headings visible."""
    delimiter = ""
    in_steps = False
    after_step = False
    for line in split_lines(text):
        value = line.text.strip()
        if delimiter:
            if value == delimiter:
                delimiter = ""
        elif after_step and value.startswith(('"""', "```")):
            delimiter = value[:3]
            after_step = False
        elif value and not value.startswith("#"):
            if heading := _HEADING.fullmatch(value):
                in_steps = heading[1] in _STEP_SECTIONS
            after_step = in_steps and _STEP.fullmatch(value) is not None
            yield Line(line.number, value)


def _sections(text: str) -> Iterator[_Section]:
    tags: list[Line] = []
    section = None
    for line in _lines(text):
        if line.text.startswith("@"):
            tokens = re.split(r"(?<!\S)#", line.text, maxsplit=1)[0].split()
            tags.extend(Line(line.number, token[1:]) for token in tokens if token.startswith("@"))
            continue
        if heading := _HEADING.fullmatch(line.text):
            if heading[1] in {"Examples", "Scenarios"}:
                if section is not None and section.kind in _CASES:
                    section.tables.append([])
            else:
                if section is not None:
                    yield section
                section = _Section(heading[1], line.number, heading[2].strip(), tuple(tags))
        elif section is not None:
            section.add(line)
        tags.clear()
    if section is not None:
        yield section


def _cells(text: str) -> list[str]:
    """Read a whole table row, including escaped pipes, backslashes and newlines."""
    if not text.startswith("|"):
        return []
    cells: list[str] = []
    cell: list[str] = []
    characters = iter(text[1:])
    for char in characters:
        if char == "|":
            cells.append("".join(cell).strip())
            cell.clear()
        elif char == "\\":
            escaped = next(characters, "")
            cell.append(_ESCAPES.get(escaped, "\\" + escaped))
        else:
            cell.append(char)
    return [] if cell else cells


def _render(text: str, values: dict[str, str]) -> str:
    return _PARAMETER.sub(lambda match: values[match[1]], text)


def _table(rows: list[Line], title: str, steps: tuple[str, ...]) -> list[BddExample]:
    """Reject the entire table if a row or placeholder cannot be resolved uniquely."""
    if not rows:
        return []
    names = _cells(rows[0].text)
    if not names or not all(names) or len(set(names)) != len(names):
        return []
    examples = []
    for row in rows[1:]:
        cells = _cells(row.text)
        if len(cells) != len(names):
            return []
        values = dict(zip(names, cells, strict=True))
        try:
            rendered = _render(title, values)
            body = tuple(_render(step, values) for step in steps)
        except KeyError:
            return []
        examples.append(BddExample(row.number, rendered, body))
    return examples


def _examples(section: _Section, steps: tuple[str, ...]) -> tuple[BddExample, ...]:
    if not section.tables and section.kind not in _OUTLINES:
        return (BddExample(section.line, section.title, steps),)
    examples: list[BddExample] = []
    for table in section.tables:
        rows = _table(table, section.title, steps)
        if not rows:
            return ()
        examples.extend(rows)
    # The runner can identify a row only by its rendered title and steps, never by execution order.
    if len({(row.title, row.steps) for row in examples}) != len(examples):
        return ()
    return tuple(examples)


def scan(path: str, text: str) -> tuple[BddScenario, ...]:
    """Keep every heading and direct tag. An unusable outline has no creditable examples."""
    scenarios = []
    background: tuple[str, ...] = ()
    rule: tuple[str, ...] | None = None
    for section in _sections(text):
        if section.kind in _CASES:
            steps = background + (rule or ()) + tuple(section.steps)
            examples = _examples(section, steps)
            scenarios.append(BddScenario(path, section.line, section.title, section.tags, examples))
        elif section.kind == "Rule":
            rule = ()
        elif section.kind == "Background":
            if rule is None:
                background = tuple(section.steps)
            else:
                rule = tuple(section.steps)
        else:
            background, rule = (), None
    return tuple(scenarios)
