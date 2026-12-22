"""Verify declared artifacts independently of the worker that produced them."""

import hashlib
import os
import re
import stat
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath
from unicodedata import normalize


_Launch = Callable[[tuple[str, ...]], tuple[int | None, bytes]]


@dataclass(frozen=True)
class Output:
    """One required file relative to the worker's output directory and its trusted validator command."""

    path: str
    validator: tuple[str, ...]


def _portable_key(name: str) -> Path:
    path = Path(name)
    if (
        not path.parts
        or path.is_absolute()
        or ".." in path.parts
        or path.as_posix() != name
        or "\\" in name
        or PureWindowsPath(name).drive
        or not name.isprintable()
    ):
        message = "Expected a canonical relative output path"
        raise ValueError(message)
    # Use canonical caseless matching for comparisons only. Validators receive the original spelling.
    return Path(normalize("NFD", normalize("NFD", name).casefold()))


def validate_outputs(expected: tuple[Output, ...]) -> None:
    """Require distinct file paths and absolute validator executables before worker launch."""
    if not isinstance(expected, tuple) or not expected:
        message = "Declare at least one output"
        raise ValueError(message)
    paths = set()
    for item in expected:
        if not isinstance(item, Output) or not isinstance(item.path, str) or not item.path.strip():
            message = "Invalid output declaration"
            raise ValueError(message)
        paths.add(_portable_key(item.path))
        argv = item.validator
        if (
            not isinstance(argv, tuple)
            or not argv
            or any(not isinstance(arg, str) or "\0" in arg for arg in argv)
            or not Path(argv[0]).is_absolute()
        ):
            message = "Expected output validator arguments with an absolute executable"
            raise ValueError(message)
    if len(paths) != len(expected) or any(parent in paths for path in paths for parent in path.parents):
        message = "Duplicate or overlapping output paths"
        raise ValueError(message)


def _identity(info: os.stat_result) -> tuple[int, ...] | None:
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        return None
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _current(path: Path) -> tuple[int, ...] | None:
    try:
        if any(parent.is_symlink() for parent in reversed(path.parents)):
            return None
        return _identity(path.lstat())
    except (OSError, ValueError):
        return None


def fingerprint(path: Path) -> str | None:
    """Return the content digest of a stable regular file with one link, refusing redirects."""
    before = _current(path)
    if before is None:
        return None
    try:
        # A concurrent replacement by a pipe must never block the deadline.
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
            if _identity(os.fstat(stream.fileno())) != before:
                return None
            version = hashlib.file_digest(stream, "sha256").hexdigest()
    except OSError:
        return None
    return "sha256:" + version if _current(path) == before else None


def _decision(argv: tuple[str, ...], launch: _Launch) -> str:
    try:
        code, reply = launch(argv)
    except OSError:
        return "unavailable"
    match = re.fullmatch(rb"(accepted|rejected)(?:\r?\n)?", reply)
    return match.group(1).decode("ascii") if code == 0 and match else "unavailable"


def verify(folder: Path, expected: tuple[Output, ...], launch: _Launch) -> dict[str, dict[str, str | None]]:
    """Check every available artifact once and keep each verdict bound to its own bytes."""
    validate_outputs(expected)
    folder = folder.absolute()
    # A validator cannot supply a missing sibling or replace another validator's input.
    originals = {item.path: _current(folder / item.path) for item in expected}
    results: dict[str, dict[str, str | None]] = {}
    for item in expected:
        path = folder / item.path
        before = originals[item.path]
        version = fingerprint(path) if before is not None else None
        status = "missing" if before is None else "unavailable"
        if version is not None and _current(path) == before:
            status = _decision((*item.validator, str(path)), launch)
        results[item.path] = {"status": status, "version": version}
    for name, before in originals.items():
        if before is not None and _current(folder / name) != before:
            results[name]["status"] = "unavailable"
    return results
