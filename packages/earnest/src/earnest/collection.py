"""Find where each test that pytest collected starts, so that none in a tagged region is left out without a word."""

import ast
import contextlib
import re
import warnings
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Collected:
    """One case that pytest collected, run or not: its node, what holds it, and what `pytest_observer` saw of its code.

    `names` holds its classes and its function without parameters, and nothing for a case that is no Python function,
    such as a doctest. `places` holds the file and first line of its code, as far as they lie in the project. `inherited`
    says that its class takes the function from another one.
    """

    node: str
    names: tuple[str, ...]
    places: tuple[tuple[str, int], ...]
    inherited: bool = False

    @property
    def path(self) -> str:
        """Return the file whose collection gave the case."""
        return self.node.partition("::")[0]

    @property
    def test(self) -> str:
        """Return the node of the test without its parameters."""
        return "::".join((self.path, *self.names)) if self.names else self.node


def parsed(source: str | bytes) -> ast.Module:
    """Parse with the warnings muted: a SyntaxWarning in a project's file is not Earnest's to print."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        return ast.parse(source)


def git_lines(text: str) -> list[int]:
    """Return the number that Git gives each line of Python, which also ends one at a lone carriage return."""
    numbers = [1]
    for end in re.finditer(r"\r\n?|\n", text):
        numbers.append(numbers[-1] + end[0].endswith("\n"))
    return numbers


class Starts:
    """Read each file once, and say on which lines a collected test starts."""

    def __init__(self, root: Path) -> None:
        """Name the project."""
        self._root = root
        self._files: dict[str, tuple[ast.Module, list[int]]] = {}

    def of(self, case: Collected) -> tuple[set[tuple[str, int]], bool]:
        """Return each place where the test starts, and whether these are all.

        A test starts where its file binds its name or that of its class, and also where its code is, which can be
        another file. They are not all if the file shows no such name, as for a test that `setattr` adds.
        """
        if not case.names:
            return self.code(case), True
        tree, numbers = self._file(case.path)
        named = list(_named(tree.body, case.names, inherited=case.inherited))
        found = {(case.path, numbers[line - 1]) for line in named if line}
        return self.code(case) | found, bool(named) and None not in named

    def code(self, case: Collected) -> set[tuple[str, int]]:
        """Return the places of the test's code alone, as Git counts lines."""
        return {(path, self._definition(path, line)) for path, line in case.places}

    def same(self, case: Collected, nodes: Iterable[str]) -> str | None:
        """Return the one of these tests that has the code of this case, which pytest then collects a second time."""
        code = self.code(case)
        for node in sorted(nodes):
            names = node.split("::")[1:]
            if names[-1] in case.names[-1:] and code & self.of(Collected(node, tuple(names), ()))[0]:
                return node
        return None

    def _file(self, path: str) -> tuple[ast.Module, list[int]]:
        if path not in self._files:
            self._files[path] = ast.Module([], []), [1]  # what cannot be read shows no name, so its tests are reported
            with contextlib.suppress(OSError, SyntaxError, ValueError, RecursionError):
                data = (self._root / path).read_bytes()
                self._files[path] = parsed(data), git_lines(data.decode("latin-1"))
        return self._files[path]

    def _definition(self, path: str, line: int) -> int:
        """Return the `def` line, as Git counts it, of a function whose code starts at its first decorator."""
        if not path.endswith(".py"):
            return line
        tree, numbers = self._file(path)
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
                and node.decorator_list
                and min(each.lineno for each in node.decorator_list) == line
            ):
                line = node.lineno
                break
        return numbers[min(line, len(numbers)) - 1]


def _named(body: Sequence[ast.AST], names: Sequence[str], *, inherited: bool) -> Iterator[int | None]:
    """Yield the line of each statement that binds the test, or its class if that inherits it.

    None stands for a class that shows neither the test nor another class to inherit it from.
    """
    for node, line in _bindings(body, names[0]):
        if isinstance(node, ast.ClassDef) and len(names) > 1:
            yield from list(_named(node.body, names[1:], inherited=inherited)) or [line if inherited else None]
        else:
            yield line


def _bindings(nodes: Sequence[ast.AST], name: str) -> Iterator[tuple[ast.AST, int]]:
    """Yield what binds a name in one scope, also below `if`, `try` and the like, with its line."""
    for node in nodes:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            if node.name == name:
                yield node, node.lineno
        elif isinstance(node, ast.alias):
            if (node.asname or node.name) == name:
                yield node, node.lineno
        elif isinstance(node, ast.Name):
            if node.id == name and isinstance(node.ctx, ast.Store):
                yield node, node.lineno
        elif not isinstance(node, ast.Lambda):
            yield from _bindings(list(ast.iter_child_nodes(node)), name)
