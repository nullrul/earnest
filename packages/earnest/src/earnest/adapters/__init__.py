"""Host adapters: the walk over the project folder, and the adapter, picked by suffix, that reads each code file."""

from collections.abc import Callable
from pathlib import Path

from earnest.adapters import python, typescript
from earnest.index import Line, Source, has_marks, split_lines


_Adapter = tuple[Callable[[str], tuple[Line, ...]], Callable[[str], frozenset[int]]]

# Each suffix an adapter reads: the scan that gives its comment lines, and the scan that gives the lines that hold code.
_SCANS: dict[str, _Adapter] = {
    ".py": (python.scan, python.code_lines),
    ".ts": (typescript.scan, typescript.code_lines),
    ".tsx": (typescript.scan, typescript.code_lines),
    ".mts": (typescript.scan, typescript.code_lines),
    ".cts": (typescript.scan, typescript.code_lines),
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
    """Scan each Python and TypeScript file of the project, in path order.

    Hidden and generated folders, a top-level `mutants`, virtual environments and nested projects are left out, and so
    are symlinks, binary files, which hold a NUL byte in their first 8000 bytes, and files with no mark of an ID, since
    every tag holds one, written or not. Text decodes as UTF-8, with a byte order mark dropped and each byte that is not
    UTF-8 replaced.

    Raises:
        OSError: a folder or a file cannot be read.
    """
    sources: list[Source] = []
    for path in walk(root, lambda folder: folder == root / "mutants" or _unscanned(folder)):
        file = root / path
        adapter = _SCANS.get(file.suffix)
        if adapter is None or file.is_symlink() or not file.is_file():
            continue
        if (found := _source(path, file.read_bytes(), adapter)) is not None:
            sources.append(found)
    return sources


def _source(path: str, data: bytes, adapter: _Adapter) -> Source | None:
    """Return the source of a file's bytes as its suffix's adapter reads them, or None: binary, or with no mark."""
    if b"\0" in data[:8000]:
        return None
    text = data.decode("utf-8-sig", errors="replace")
    if not has_marks(text):
        return None
    scan_lines, code_lines = adapter
    return Source(path, scan_lines(text), code_lines(text), len(split_lines(text)))
