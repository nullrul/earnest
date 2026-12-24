"""Find where each test that pytest collected starts, so that none in a tagged region is left out without a word."""

import ast
import contextlib
import warnings
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Collected:
    """One case that pytest collected, run or not: its node, what holds it, and what `pytest_observer` saw of its code.

    `names` holds its classes and its function without parameters, and nothing for a case that is no Python function,
    such as a doctest. `places` holds the file and first line of its code, as far as they lie in the project. `inherited`
    says that its class takes the function from another one. `feature` is the feature file of a pytest-bdd scenario.
    """

    node: str
    names: tuple[str, ...]
    places: tuple[tuple[str, int], ...]
    inherited: bool = False
    feature: str | None = None

    @property
    def path(self) -> str:
        """Return the file whose collection gave the case."""
        return self.node.partition("::")[0]

    @property
    def test(self) -> str:
        """Return the node of the test without its parameters."""
        return "::".join((self.path, *self.names)) if self.names else self.node


class Starts:
    """Read each file once, and say on which lines a collected test starts."""

    def __init__(self, root: Path) -> None:
        """Name the project."""
        self._root = root
        self._trees: dict[str, ast.Module] = {}

    def of(self, case: Collected) -> tuple[set[tuple[str, int]], bool]:
        """Return each place where the test starts, and whether these are all.

        A test starts where its file binds its name or that of its class, and also where its code is, which can be
        another file. They are not all if the file shows no such name, as for a test that `setattr` adds.
        """
        places = {(path, self._definition(path, line)) for path, line in case.places}
        if not case.names:
            return places, True
        named = list(_named(self._tree(case.path).body, case.names, inherited=case.inherited))
        return places | {(case.path, line) for line in named if line}, bool(named) and None not in named

    def _tree(self, path: str) -> ast.Module:
        if path not in self._trees:
            self._trees[path] = ast.Module([], [])  # what cannot be read shows no name, so its tests are reported
            with warnings.catch_warnings(), contextlib.suppress(OSError, SyntaxError, ValueError, RecursionError):
                warnings.simplefilter("ignore", SyntaxWarning)
                self._trees[path] = ast.parse((self._root / path).read_bytes())
        return self._trees[path]

    def _definition(self, path: str, line: int) -> int:
        """Return the `def` line of a function whose code starts at its first decorator."""
        if not path.endswith(".py"):
            return line
        for node in ast.walk(self._tree(path)):
            if (
                isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
                and node.decorator_list
                and min(each.lineno for each in node.decorator_list) == line
            ):
                return node.lineno
        return line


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
