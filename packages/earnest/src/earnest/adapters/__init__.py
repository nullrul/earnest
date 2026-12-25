import contextlib
import tomllib
from collections.abc import Callable, Collection, Iterator
from pathlib import Path

from earnest.adapters import gherkin, python, typescript
from earnest.index import Declaration, Source, UnreadTag, has_marks, split_lines


SETTINGS = "earnest.toml"
TYPESCRIPT = frozenset({".ts", ".tsx", ".mts", ".cts"})
_CODE = TYPESCRIPT | {".py"}


def walk(root: Path, left_out: Callable[[Path], bool]) -> list[str]:
    """Return the files below root, as sorted paths relative to it, less the folders that left_out is true for.

    A symlink is listed and never followed.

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


def _unscanned(folder: Path, mutmut: Collection[Path]) -> bool:
    return (
        folder in mutmut
        or folder.name.startswith(".")
        or folder.name in {"node_modules", "build", "dist"}
        or is_virtual_environment(folder)
        or (folder / "openspec").is_dir()
    )


def mutmut_folders(root: Path) -> set[Path]:
    """Return where a hand-run of mutmut leaves its results: at the top, and in the test folder that `earnest.toml` names."""
    folders = {root / "mutants"}
    with contextlib.suppress(OSError, ValueError, KeyError, TypeError):
        folders.add(root / tomllib.loads((root / SETTINGS).read_text(encoding="utf-8"))["pytest"]["folder"] / "mutants")
    return folders


def in_scanned_folder(root: Path, path: Path) -> bool:
    """Return whether a scan of root reads the folder of path, which is relative to root."""
    mutmut = mutmut_folders(root)
    return not any(_unscanned(root / folder, mutmut) for folder in path.parents[:-1])


def source_paths(root: Path, *, exclude: Callable[[Path], bool] | None = None) -> Iterator[str]:
    """List regular project source paths before filtering code for test tags."""
    mutmut = mutmut_folders(root)

    def skip(folder: Path) -> bool:
        return _unscanned(folder, mutmut) or (exclude is not None and exclude(folder))

    for path in walk(root, skip):
        file = root / path
        if (file.suffix in _CODE or file.suffix == ".feature") and not file.is_symlink() and file.is_file():
            yield path


def scan(root: Path) -> list[Source]:
    """Scan Python, TypeScript and Gherkin files in project path order.

    Raises:
        OSError: a folder or a file cannot be read.
    """
    sources: list[Source] = []
    for path in source_paths(root):
        file = root / path
        if (found := _source(path, file.read_bytes(), file.suffix)) is not None:
            sources.append(found)
    return sources


def _source(path: str, data: bytes, suffix: str) -> Source | None:
    if (nul := data.find(b"\0", 0, 8000)) >= 0:
        return gherkin.binary(path, data[:nul]) if suffix == ".feature" else None
    text = data.decode("utf-8-sig", errors="replace")
    if suffix == ".feature":
        return gherkin.scan(path, text)
    if not has_marks(text):
        return None
    typescript_declarations: tuple[tuple[int, int, str], ...] = ()
    if suffix == ".py":
        lines, code, unread = python.scan(text), python.code_lines(text), python.unread(text)
    else:
        jsx = suffix == ".tsx"
        lines, code = typescript.scan(text, jsx=jsx), typescript.code_lines(text, jsx=jsx)
        unread, typescript_declarations = typescript.unread(text, jsx=jsx), typescript.declarations(text, jsx=jsx)
    return Source(
        path,
        lines,
        code,
        len(split_lines(text)),
        declarations=tuple(Declaration(path, *place) for place in typescript_declarations),
        unread=tuple(UnreadTag(path, line.number, line.text) for line in unread),
    )
