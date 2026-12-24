"""Walk the project and read each source or feature file with the adapter for its suffix."""

import contextlib
import tomllib
from collections.abc import Callable, Iterator
from functools import partial
from pathlib import Path, PurePosixPath

from earnest.adapters import gherkin, python, typescript
from earnest.index import Declaration, Line, Source, UnreadTag, has_marks, split_lines


_Adapter = tuple[Callable[[str], tuple[Line, ...]], Callable[[str], frozenset[int]]]

SETTINGS = "earnest.toml"  # names where tests run, and nothing that decides what counts as evidence
TYPESCRIPT = frozenset({".ts", ".tsx", ".mts", ".cts"})

# Each suffix an adapter reads: the scan that gives its comment lines, and the scan that gives the lines that hold code.
_SCANS: dict[str, _Adapter] = {
    ".py": (python.scan, python.code_lines),
    **dict.fromkeys(TYPESCRIPT, (typescript.scan, typescript.code_lines)),
    ".tsx": (partial(typescript.scan, jsx=True), partial(typescript.code_lines, jsx=True)),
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


def mutmut_folders(root: Path) -> set[Path]:
    """Return where a hand-run of mutmut leaves its results: at the top, and in the test folder that `earnest.toml` names.

    A file that names none is not refused here. `evidence.test_folder` does that before any test runs.
    """
    folders = {root / "mutants"}
    with contextlib.suppress(OSError, ValueError, KeyError, TypeError):
        folders.add(root / tomllib.loads((root / SETTINGS).read_text(encoding="utf-8"))["pytest"]["folder"] / "mutants")
    return folders


def source_paths(root: Path, *, exclude: Callable[[Path], bool] | None = None) -> Iterator[str]:
    """List regular project source paths before filtering code for test tags."""
    mutmut = mutmut_folders(root)

    def skip(folder: Path) -> bool:
        return folder in mutmut or _unscanned(folder) or (exclude is not None and exclude(folder))

    for path in walk(root, skip):
        file = root / path
        if (file.suffix in _SCANS or file.suffix == ".feature") and not file.is_symlink() and file.is_file():
            yield path


def scan(root: Path) -> list[Source]:
    """Scan Python, TypeScript and Gherkin files in project path order.

    Hidden and generated folders, mutmut's own `mutants`, virtual environments and nested projects are left out, and so
    are symlinks and binary files with a NUL byte in the first 8000 bytes. Only a feature file among those is a problem
    to report. Code files need an ID mark.
    Read feature files even without marks to find untagged scenarios. Decode UTF-8, dropping a byte order mark
    and replacing invalid bytes.

    Raises:
        OSError: a folder or a file cannot be read.
    """
    sources: list[Source] = []
    for path in source_paths(root):
        file = root / path
        if (found := _source(path, file.read_bytes(), _SCANS.get(file.suffix))) is not None:
            sources.append(found)
    return sources


def _source(path: str, data: bytes, adapter: _Adapter | None) -> Source | None:
    """Decode a supported file once. Only code adapters use the ID mark filter."""
    if (nul := data.find(b"\0", 0, 8000)) >= 0:
        return gherkin.binary(path, data[:nul]) if adapter is None else None
    text = data.decode("utf-8-sig", errors="replace")
    if adapter is None:
        return gherkin.scan(path, text)
    if not has_marks(text):
        return None
    scan_lines, code_lines = adapter
    return Source(
        path,
        scan_lines(text),
        code_lines(text),
        len(split_lines(text)),
        declarations=_declarations(path, text),
        unread=_unread(path, text),
    )


def _declarations(path: str, text: str) -> tuple[Declaration, ...]:
    """Locate a TypeScript file's test calls. Python tests are read from their tagged regions later."""
    suffix = PurePosixPath(path).suffix
    if suffix not in TYPESCRIPT:
        return ()
    return tuple(Declaration(path, *place) for place in typescript.declarations(text, jsx=suffix == ".tsx"))


def _unread(path: str, text: str) -> tuple[UnreadTag, ...]:
    """Locate the tags that a code file holds outside every comment read there."""
    suffix = PurePosixPath(path).suffix
    lines = typescript.unread(text, jsx=suffix == ".tsx") if suffix in TYPESCRIPT else python.unread(text)
    return tuple(UnreadTag(path, line.number, line.text) for line in lines)
