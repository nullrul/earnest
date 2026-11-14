"""TypeScript host adapter: the `comment` nodes of tree-sitter's TypeScript parse, or its TSX parse for `.tsx`."""

import tree_sitter_typescript
from tree_sitter import Language, Node, Parser

from earnest.index import COMMENT, TAG_CANDIDATES, Line


_PARSERS = {
    False: Parser(Language(tree_sitter_typescript.language_typescript())),
    True: Parser(Language(tree_sitter_typescript.language_tsx())),
}


class ParseError(Exception):
    """A file that holds tag-shaped text does not parse as TypeScript, so its comments cannot be told from its code."""


def scan(text: str, *, jsx: bool = False) -> tuple[Line, ...]:
    """Return the comment lines, one per physical line, as the TypeScript grammar, or with jsx the TSX one, reads them.

    Text in a string, template, regular expression or JSX text is no comment.

    Raises:
        ParseError: see `_leaves`.
    """
    data, leaves = _leaves(text, jsx)
    return tuple(
        Line(number, part)
        for leaf in leaves
        if leaf.type == "comment"
        for number, part in enumerate(
            data[leaf.start_byte : leaf.end_byte].decode().split("\n"), leaf.start_point.row + 1
        )
    )


def code_lines(text: str, *, jsx: bool = False) -> frozenset[int]:
    """Return the numbers of the lines that hold code: every line spanned by a token that is no comment.

    A string or template literal that spans lines holds code on each of them.

    Raises:
        ParseError: see `_leaves`.
    """
    _, leaves = _leaves(text, jsx)
    return frozenset(
        row + 1
        for leaf in leaves
        if leaf.type != "comment"
        for row in range(leaf.start_point.row, leaf.end_point.row + 1)
    )


def _leaves(text: str, jsx: bool) -> tuple[bytes, list[Node]]:
    """Return the text as UTF-8 and its parse's leaves, tokens and comments, in order; rows count line feeds alone.

    Raises:
        ParseError: the text holds tag-shaped text and its parse holds an error, a missing token, an HTML-like
            comment, which the grammar reads as a comment and TypeScript as code, as in a line that opens with `-->`,
            or a `/` after an arrow function, which the grammar reads as division and TypeScript as a regular
            expression or an error, so that `//` inside it reads as a comment.
    """
    data = text.encode()
    root = _PARSERS[jsx].parse(data).root_node
    leaves: list[Node] = []
    first: Node | None = None  # the first of those nodes, in document order
    nodes = [root]
    while nodes:  # a stack, not recursion, so deep nesting cannot overflow Python's
        node = nodes.pop()
        if first is None and (
            node.is_error or node.is_missing or node.type == "html_comment" or _divides_an_arrow_function(node)
        ):
            first = node
        if node.child_count == 0:
            leaves.append(node)
        nodes.extend(reversed(node.children))
    # shortcut: tree-sitter's grammar, not the TypeScript compiler, decides what parses, so a tagged file in syntax the
    # pinned grammar lacks, such as `export type *` or `in`/`out` variance, refuses too; upgrade the pin when it parses.
    # An untagged file's errors change nothing, as its comments and code lines feed only its tags' regions.
    if (root.has_error or first is not None) and TAG_CANDIDATES[COMMENT].search(text):
        at = root if first is None else first
        cause = (
            "an HTML-like comment, which TypeScript reads as code"
            if at.type == "html_comment"
            else "a `/` after an arrow function, which TypeScript never reads as division"
            if _divides_an_arrow_function(at)
            else "a syntax error"
        )
        msg = f"line {at.start_point.row + 1} holds {cause}, so its comments cannot be told from its code"
        raise ParseError(msg)
    return data, leaves


def _divides_an_arrow_function(node: Node) -> bool:
    """Return whether node is a `/` whose left operand is an arrow function, as only the grammar reads one."""
    left = node.parent.child_by_field_name("left") if node.type == "/" and node.parent else None
    return left is not None and left.type == "arrow_function"
