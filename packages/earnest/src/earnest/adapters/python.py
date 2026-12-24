"""Python host adapter: `#` comments, through `tokenize`."""

import contextlib
import io
import re
import tokenize
from collections.abc import Iterator

from earnest.index import TAG_TEXT, Line, has_marks, split_lines


def scan(text: str) -> tuple[Line, ...]:
    """Return the file's comments, each with its line number.

    A file that stops tokenizing, such as one an agent is halfway through editing, keeps what came before the error.
    """
    return tuple(Line(token.start[0], token.string) for token in _tokens(text) if token.type == tokenize.COMMENT)


# Tokens that stand for no code: a comment, a line break that ends no statement, and the indentation bookkeeping.
_LAYOUT = frozenset(
    {tokenize.COMMENT, tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT, tokenize.ENDMARKER}
)


def code_lines(text: str) -> frozenset[int]:
    """Return the numbers of the lines that hold code: every line of each token that is no comment or layout.

    A string that spans lines holds code on each of them, and a file that stops tokenizing keeps what came before the
    error, as `scan` does.
    """
    found: set[int] = set()
    for token in _tokens(text):
        if token.type not in _LAYOUT:
            found.update(range(token.start[0], token.end[0] + 1))
    return frozenset(found)


def unread(text: str) -> tuple[Line, ...]:
    """Return each tag below a `#` that `scan` leaves out because Python cannot split the file into tokens.

    After the error nothing is read. A quote that is never closed can also end at the opening quotes of a later string,
    so that the lines between look like a string before the error. So a string that spans lines hides no tag here, and a
    string that closes on its line does. A file without such an error has all its comments read.
    """
    tokens = list(_tokens(text))
    row, column = tokens[-1].end if tokens else (1, 0)
    if not "\n".join(text.split("\n")[row - 1 :])[column:].strip():
        return ()
    read = [(token.start, token.end) for token in tokens if token.start[0] == token.end[0]]
    found = []
    for line in split_lines(text):
        for tag in TAG_TEXT.finditer(line.text.partition("#")[2]):
            at = line.number, line.text.index("#") + 1 + tag.start()
            if has_marks(tag.group()) and not any(start <= at < end for start, end in read):
                found.append(Line(line.number, tag.group()))
    return tuple(found)


def _tokens(text: str) -> Iterator[tokenize.TokenInfo]:
    # A lone `\r` would swallow the `#` after it, and Git counts no line there. A NUL can make tokenize raise SystemError.
    spaced = re.sub(r"\r(?!\n)|\0", " ", text)
    with contextlib.suppress(tokenize.TokenError, SyntaxError):
        yield from tokenize.generate_tokens(io.StringIO(spaced).readline)
