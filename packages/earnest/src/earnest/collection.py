import ast
import contextlib
import re
import warnings
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Collected:
    """One case that pytest collected, run or not: its node, what holds it, and what `pytest_observer` saw of its code."""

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
    with warnings.catch_warnings(action="ignore", category=SyntaxWarning):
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
        """Return each place where the test starts, and whether these are all."""
        if not case.names:
            return self.code(case), True
        tree, numbers = self._file(case.path)
        binding_lines = list(_binding_lines(tree.body, case.names, inherited=case.inherited))
        bound = {(case.path, numbers[line - 1]) for line in binding_lines if line}
        return self.code(case) | bound, bool(binding_lines) and None not in binding_lines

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
            self._files[path] = ast.Module([], []), [1]
            with contextlib.suppress(OSError, SyntaxError, ValueError, RecursionError):
                data = (self._root / path).read_bytes()
                self._files[path] = parsed(data), git_lines(data.decode("latin-1"))
        return self._files[path]

    def _definition(self, path: str, line: int) -> int:
        """Python starts a decorated function's code at its first decorator, not at its `def`."""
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


def _binding_lines(body: Sequence[ast.AST], names: Sequence[str], *, inherited: bool) -> Iterator[int | None]:
    for node, line in _bindings(body, names[0]):
        if isinstance(node, ast.ClassDef) and len(names) > 1:
            yield from list(_binding_lines(node.body, names[1:], inherited=inherited)) or [line if inherited else None]
        else:
            yield line


def _bindings(nodes: Sequence[ast.AST], name: str) -> Iterator[tuple[ast.AST, int]]:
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
