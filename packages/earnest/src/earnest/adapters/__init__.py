"""Host adapters: each listed file's adapter, picked by suffix, hands its lines to the grammar."""

from collections.abc import Callable, Iterable
from pathlib import Path, PurePosixPath

from earnest.adapters import gherkin, markdown, python, typescript
from earnest.index import COMMENT, GHERKIN, MARKDOWN, Line, Source, digest, split_lines


_Scan = Callable[[str], tuple[tuple[Line, ...], frozenset[int]]]
_Code = Callable[[str], frozenset[int]]


def _unfenced(scan: Callable[[str], tuple[Line, ...]]) -> _Scan:
    return lambda text: (scan(text), frozenset())


# Each suffix an adapter reads: its surface, the scan that gives its lines and the lines inside its code fences, and
# the scan that gives the lines that hold code (None for Markdown, which holds no code lines).
_SCANS: dict[str, tuple[str, _Scan, _Code | None]] = {
    ".md": (MARKDOWN, markdown.scan, None),
    ".feature": (GHERKIN, _unfenced(gherkin.scan), gherkin.code_lines),
    ".py": (COMMENT, _unfenced(python.scan), python.code_lines),
    ".ts": (COMMENT, _unfenced(typescript.scan), typescript.code_lines),
    ".tsx": (COMMENT, _unfenced(typescript.scan), typescript.code_lines),
    ".mts": (COMMENT, _unfenced(typescript.scan), typescript.code_lines),
    ".cts": (COMMENT, _unfenced(typescript.scan), typescript.code_lines),
}


def reads(path: str) -> bool:
    """Return whether an adapter reads files with the suffix of path."""
    return PurePosixPath(path).suffix in _SCANS


def scan(root: Path, paths: Iterable[str]) -> list[Source]:
    """Scan each listed file whose suffix an adapter reads, in the order given, which `git.work_tree_files` sorts.

    Other files are skipped, and so are files gone from the work tree, symlinks, whose target Git does not hold,
    binary files, which hold a NUL byte in their first 8000 bytes as Git judges, and code files with no `~`, since
    every tag holds one. Text decodes as UTF-8, with a byte order mark dropped and each byte that is not UTF-8
    replaced. Each source carries the digest of the raw bytes.

    Raises:
        OSError: a file cannot be read.
    """
    sources: list[Source] = []
    for path in paths:
        file = root / path
        if not reads(path) or file.is_symlink() or not file.is_file():
            continue
        if (found := source(path, file.read_bytes())) is not None:
            sources.append(found)
    return sources


def source(path: str, data: bytes) -> Source | None:
    """Return the source of a file's bytes by its suffix's adapter, or None: no adapter, binary, or code with no `~`."""
    adapter = _SCANS.get(PurePosixPath(path).suffix)
    if adapter is None:
        return None
    surface, read, code = adapter
    if b"\0" in data[:8000] or (surface == COMMENT and b"~" not in data):
        return None
    text = data.decode("utf-8-sig", errors="replace")
    lines, fenced = read(text)
    return Source(
        path=path,
        surface=surface,
        lines=lines,
        fenced=fenced,
        code_lines=code(text) if code else frozenset(),
        digest=digest(data),
        line_count=len(split_lines(text)),
    )
