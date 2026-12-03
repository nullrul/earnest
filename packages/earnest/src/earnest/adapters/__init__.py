"""Host adapters: the walk over the project folder, and the adapter, picked by suffix, that reads each file's lines."""

from collections.abc import Callable
from pathlib import Path

from earnest.adapters import gherkin, markdown, python, typescript
from earnest.index import COMMENT, GHERKIN, MARKDOWN, Line, Source, digest, split_lines


_Scan = Callable[[str], tuple[tuple[Line, ...], frozenset[int]]]
_Code = Callable[[str], frozenset[int]]
_Adapter = tuple[str, _Scan, _Code | None]


def _unfenced(scan: Callable[[str], tuple[Line, ...]]) -> _Scan:
    return lambda text: (scan(text), frozenset())


# Each suffix an adapter reads: its surface, the scan that gives its lines and the lines inside its code fences, and
# the scan that gives the lines that hold code (None for Markdown, which holds no code lines).
_SCANS: dict[str, _Adapter] = {
    ".md": (MARKDOWN, markdown.scan, None),
    ".feature": (GHERKIN, _unfenced(gherkin.scan), gherkin.code_lines),
    ".py": (COMMENT, _unfenced(python.scan), python.code_lines),
    ".ts": (COMMENT, _unfenced(typescript.scan), typescript.code_lines),
    ".tsx": (COMMENT, _unfenced(typescript.scan), typescript.code_lines),
    ".mts": (COMMENT, _unfenced(typescript.scan), typescript.code_lines),
    ".cts": (COMMENT, _unfenced(typescript.scan), typescript.code_lines),
}


def walk(root: Path, left_out: Callable[[Path], bool]) -> list[str]:
    """Return the files below root, as sorted paths relative to it, less the folders that left_out is true for.

    A symlink is listed and never followed, so a link to a folder above it makes no loop.

    Raises:
        OSError: a folder cannot be read.
    """
    found: list[str] = []
    for folder, below, files in root.walk(on_error=_stop):
        below[:] = [name for name in below if not left_out(folder / name)]
        found.extend((folder / name).relative_to(root).as_posix() for name in files)
    return sorted(found)


def _stop(error: OSError) -> None:
    raise error


def is_virtual_environment(folder: Path) -> bool:
    """Return whether folder is a virtual environment, by the file that each one holds, whatever its name."""
    return (folder / "pyvenv.cfg").is_file()


def _unscanned(folder: Path) -> bool:
    return (
        folder.name.startswith(".")
        or folder.name in {"node_modules", "build", "dist"}
        or is_virtual_environment(folder)
        or (folder / "openspec").is_dir()  # a project of its own
    )


def scan(root: Path) -> list[Source]:
    """Scan each file of the project whose suffix an adapter reads, in path order.

    Hidden and generated folders, a top-level `mutants`, virtual environments and nested projects are left out, and so
    are symlinks, binary files, which hold a NUL byte in their first 8000 bytes, and code files with no `~`, since every
    tag holds one. Text decodes as UTF-8, with a byte order mark dropped and each byte that is not UTF-8 replaced. Each
    source carries the digest of the raw bytes.

    Raises:
        OSError: a folder or a file cannot be read.
    """
    sources: list[Source] = []
    for path in walk(root, lambda folder: folder == root / "mutants" or _unscanned(folder)):
        file = root / path
        adapter = _SCANS.get(file.suffix)
        if adapter is None or file.is_symlink() or not file.is_file():
            continue
        if (found := source(path, file.read_bytes(), adapter)) is not None:
            sources.append(found)
    return sources


def source(path: str, data: bytes, adapter: _Adapter) -> Source | None:
    """Return the source of a file's bytes as its suffix's adapter reads them, or None: binary, or code with no `~`."""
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
