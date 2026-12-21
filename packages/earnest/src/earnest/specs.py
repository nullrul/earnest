"""Spec reader: the requirements and scenarios of `openspec/specs/`, as OpenSpec reads them, with their IDs and key lines."""

import os
import re
import subprocess
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import NamedTuple

from earnest import adapters
from earnest.index import (
    ID_ENTRY,
    KINDS,
    TYPES,
    Id,
    Item,
    Line,
    NearMiss,
    Override,
    Problem,
    has_marks,
    id_fix,
    split_lines,
    to_id,
)


_FENCE = re.compile(r"\s*(`{3,}|~{3,})(.*)")
_HEADING = re.compile(r"(#{1,6})\s+(.+)")
_CLOSING_HASHES = re.compile(r"\s+#+$")
_ID_LINE = re.compile(r"`([^`]*)`")
# The number an ID line takes, with or without a leftover `~N`, in any case and after any zeros: its fix keeps it.
_NUMBERED = re.compile(r"-(req|scn)-0*([1-9][0-9]{0,8})(?:~|$)", re.IGNORECASE | re.ASCII)
_SHALL = re.compile(r"\b(?:SHALL|MUST)\b")
_KEY_NAME = "(Needs|Override)"
# A key line as written, or decorated: indentation, list and quote markers and emphasis may come before its key. Its
# letters fold case in ASCII alone, so a letter such as the long s, which Unicode folds to `s`, stands in for none.
_KEY = re.compile(rf"[ \t]*(?:(?:[-*+]|[0-9]+\.)[ \t]+|>[ \t]*)*[*_]*{_KEY_NAME}[*_]*[ \t]*:", re.IGNORECASE | re.ASCII)
_KEY_LINE = re.compile(rf"{_KEY_NAME}:(?: (\S.*))?")
_OVERRIDE = re.compile(ID_ENTRY.pattern + r" (implemented|tested) at ([0-9a-f]{12}),\s*(\S.*)")
_KEY_FIX = "write the key exactly as `{}: `, with a capital, no formatting and one space after the colon"
_TYPE_LIST = ", ".join(f"`{kind}`" for kind in TYPES[:-1]) + f" and `{TYPES[-1]}`"
_NEEDS_FIX = f"write the types separated by `, `, each one of {_TYPE_LIST}"
_OVERRIDE_FIX = (
    "rewrite it as `<project>-<req|scn>-<number> implemented at <fingerprint>, <reason>`, or `tested` for"
    " tests, with the 12 hex digits that the judge's finding prints"
)
_KIND_FIX = "a requirement's ID has `req`, and a scenario's has `scn`"
_MISPLACED_FIX = "move it into the requirement's text, above its first scenario"
_NO_STATEMENT_FIX = "write what the system does with the word SHALL or MUST"
_NO_SCENARIO_FIX = "add a `#### Scenario:` with an ID line"
_NOTHING = (
    "this folder has no OpenSpec specs or changes: earnest needs a spec in `openspec/specs/` or a change in"
    " `openspec/changes/`"
)
_SCENARIO_LEVEL = 4
# Seconds one Git process may take. Measured on this repository on 2026-12-06 (368 commits, 4 main specs): `head` and
# `items_at` for every main spec at HEAD, at the first commit with `openspec/specs/` and at the first commit with a
# spec.md took at most 130 ms over three runs of 30, 100 and 30 calls, so 30 s is more than 200 times the slowest. A
# timeout gives none, so a requirement is then judged in full: slow but safe, so the limit is far above the measure.
GIT_TIMEOUT = 30
_OID = re.compile(r"[0-9a-fA-F]{40}|[0-9a-fA-F]{64}")  # SHA-1 and SHA-256 object ids
_DEPTH = 3  # `specs/<capability>/spec.md`, and `changes/<change>/<file>`


class SpecsError(Exception):
    """There is nothing to check: no main spec and no open change."""


@dataclass(frozen=True)
class Block:
    """A requirement or scenario as OpenSpec sees it: its heading, and the ID on the line under it, if it has one.

    A scenario's `steps` are the lines of its body after its ID line, blank lines left out.
    """

    kind: str
    name: str
    path: str
    line: int
    id: Id | None
    scenarios: tuple["Block", ...] = ()
    steps: tuple[str, ...] = ()


@dataclass(frozen=True)
class Specs:
    """What the spec reader found: the items with an ID, every block, the near-misses, the problems and the project."""

    items: tuple[Item, ...] = ()
    blocks: tuple[Block, ...] = ()
    near_misses: tuple[NearMiss, ...] = ()
    problems: tuple[Problem, ...] = ()
    project: str | None = None


class _Heading(NamedTuple):
    level: int
    title: str
    number: int


@dataclass
class _File:
    """One spec file as it is read: its lines, what it has given so far, and the next free number of each kind."""

    path: str
    lines: tuple[Line, ...]
    fenced: frozenset[int]
    project: str | None
    free: dict[str, int]
    blocks: list[Block] = field(default_factory=list)
    items: list[Item] = field(default_factory=list)
    misses: list[NearMiss] = field(default_factory=list)
    problems: list[Problem] = field(default_factory=list)


def main_paths(root: Path) -> list[str]:
    """List main spec paths relative to the project, following the specs folder but no linked subfolders."""
    folder = root / "openspec/specs"
    if not folder.is_dir():
        return []
    return [f"openspec/specs/{path}" for path in _walk(folder) if path.endswith("/spec.md")]


def read(root: Path) -> Specs:
    """Read the requirements and scenarios of every `spec.md` below `openspec/specs/` in root.

    A requirement is a heading in the Requirements section, and a scenario is a fourth-level heading below it with text
    under it. OpenSpec 2.2.0 reads them so too, but also takes a deeper heading directly under a requirement as a
    scenario. Hidden folders are left out, and a linked folder is followed only when it is `openspec/specs/` itself.

    Raises:
        SpecsError: root holds neither a main spec nor an open change.
        OSError: a folder or a file cannot be read.
    """
    openspec = root / "openspec"
    mains = main_paths(root)
    paths = _walk(openspec, skip=openspec / "specs") if openspec.is_dir() else []
    parts = {path: PurePosixPath(path).parts for path in paths}
    if not mains and not any(_is_open_change(part) for part in parts.values()):
        raise SpecsError(_NOTHING)
    changes = [f"openspec/{path}" for path, part in parts.items() if part[0] == "changes" and part[-1] == "spec.md"]
    texts = {path: _text(root / path) for path in (*mains, *changes)}
    main_tokens = [token for path in mains for token in _tokens(texts[path])]
    tokens = [*main_tokens, *(token for path in changes for token in _tokens(texts[path]))]
    free = _next_free(tokens)
    project = _project(main_tokens) or _project(tokens)
    files = [_read_file(path, texts[path], project, free) for path in mains]
    return Specs(
        tuple(item for each in files for item in each.items),
        tuple(block for each in files for block in each.blocks),
        tuple(miss for each in files for miss in each.misses),
        tuple(problem for each in files for problem in each.problems),
        project,
    )


def head(root: Path) -> str | None:
    """Return the commit id of `HEAD` in the repository that holds root, or None outside Git or when Git fails."""
    out = _git(root, ["rev-parse", "--verify", "HEAD"])
    answer = out.decode(errors="replace").strip() if out is not None else ""
    return answer if _OID.fullmatch(answer) else None


def items_at(root: Path, pairs: Sequence[tuple[str, str]]) -> tuple[tuple[Item, ...] | None, ...]:
    """Return the items of each pair of commit and spec path, in the order of the pairs, from one `git cat-file`.

    The path is relative to root, as the `path` of an item is. The reader that reads the work tree reads the stored
    text. A pair gives None when Git has no such file, the commit is not 40 or 64 hex digits, or the path has a line
    break, which the batch could not tell from two names. Every pair gives None in a folder without Git, after a failed
    command and after a timeout. With no pair to ask, no process starts.
    """
    asked = [
        (at, f"{commit}:./{path}")
        for at, (commit, path) in enumerate(pairs)
        if _OID.fullmatch(commit) and "\n" not in path
    ]
    found: list[tuple[Item, ...] | None] = [None] * len(pairs)
    for (at, _), data in zip(asked, _blobs(root, [name for _, name in asked]), strict=True):
        if data is not None:
            read_file = _read_file(pairs[at][1], _decode(data), None, dict.fromkeys(KINDS, 1))
            found[at] = tuple(read_file.items)
    return tuple(found)


def _blobs(root: Path, names: Sequence[str]) -> list[bytes | None]:
    """Return the stored file of each name, in order, from one `git cat-file --batch`; None for one that is no file.

    Git answers `<oid> <type> <size>`, the object's bytes and a newline, or `<name> missing`. Output that does not
    parse gives None for every name.
    """
    nothing: list[bytes | None] = [None] * len(names)
    if not names:
        return nothing
    # a folder name that is not UTF-8 reaches here as surrogates, which `surrogateescape` turns back into its bytes
    batch = "".join(f"{name}\n" for name in names).encode("utf-8", "surrogateescape")
    out = _git(root, ["cat-file", "--batch"], batch)
    if out is None:
        return nothing
    found: list[bytes | None] = []
    at = 0
    for _ in names:
        end = out.find(b"\n", at)
        if end < 0:
            return nothing
        answer = out[at:end].split(b" ")
        at = end + 1
        if len(answer) == 3 and answer[2].isdigit():  # noqa: PLR2004 # an object: its id, its type and its size
            stop = at + int(answer[2])
            if out[stop : stop + 1] != b"\n":
                return nothing
            found.append(out[at:stop] if answer[1] == b"blob" else None)
            at = stop + 1
        else:
            found.append(None)
    return found


def _git(root: Path, args: Sequence[str], data: bytes = b"") -> bytes | None:
    """Run `git` with args in root, feeding it data; return its output, or None when it fails, times out or is absent.

    The variables that a run already going hands down, such as `GIT_DIR` in a Git hook, would point Git at another
    repository, so Git gets none of them.
    """
    env = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
    try:
        done = subprocess.run(  # noqa: S603
            ["git", *args],  # noqa: S607
            cwd=root,
            env=env,
            input=data,
            capture_output=True,
            timeout=GIT_TIMEOUT,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout if done.returncode == 0 else None


def _walk(folder: Path, *, skip: Path | None = None) -> list[str]:
    return adapters.walk(folder, lambda each: each == skip or each.name.startswith("."))


def _is_open_change(part: Sequence[str]) -> bool:
    return len(part) >= _DEPTH and part[0] == "changes" and part[1] != "archive"


def _text(file: Path) -> str:
    """Return a spec file's text with CRLF line ends as newlines; a link is followed, as OpenSpec follows it.

    A carriage return alone stays in its line, where OpenSpec ends one: Git counts the lines of a file by its newlines.

    Raises:
        OSError: the file cannot be read, a link to nothing included.
    """
    if file.exists() and not file.is_file():  # a pipe or a socket holds no text, and neither does a link to one
        return ""
    return _decode(file.read_bytes())


def _decode(data: bytes) -> str:
    """Return a spec file's bytes as text: a byte order mark dropped, bad bytes replaced, CRLF as a newline."""
    return data.decode("utf-8-sig", errors="replace").replace("\r\n", "\n")


def _tokens(text: str) -> list[str]:
    """Return the tokens that stand alone in backticks on a line of text outside code fences, wherever they are."""
    lines = split_lines(text)
    fenced = _fenced(lines)
    found = (_ID_LINE.fullmatch(line.text.strip()) for line in lines if line.number not in fenced)
    return [each.group(1) for each in found if each]


def _next_free(tokens: Sequence[str]) -> dict[str, int]:
    """Return the next free number of each kind: one above the highest that a token spells, well formed or not."""
    taken = [(each[1].lower(), int(each[2])) for token in tokens if (each := _NUMBERED.search(token))]
    return {kind: max((number for found, number in taken if found == kind), default=0) + 1 for kind in KINDS}


def _project(tokens: Sequence[str]) -> str | None:
    """Return the name that most IDs among the tokens start with, the first one met when two are equal."""
    common = Counter(each[1] for token in tokens if (each := ID_ENTRY.fullmatch(token))).most_common(1)
    return common[0][0] if common else None


def _fenced(lines: Sequence[Line]) -> frozenset[int]:
    """Return the lines inside code fences, fence lines included; an unclosed fence runs to the end.

    A fence opens on three or more backticks or tildes, and a backtick fence's info string holds no backtick. It closes
    on the same character, at least as many, with nothing after them.
    """
    fenced: set[int] = set()
    fence = ""
    for line in lines:
        marker = _FENCE.fullmatch(line.text)
        if fence:
            fenced.add(line.number)
            if marker and marker.group(1).startswith(fence) and not marker.group(2).strip():
                fence = ""
        elif marker and not (marker.group(1).startswith("`") and "`" in marker.group(2)):
            fenced.add(line.number)
            fence = marker.group(1)
    return frozenset(fenced)


def _read_file(path: str, text: str, project: str | None, free: dict[str, int]) -> _File:
    lines = split_lines(text)
    file = _File(path, lines, _fenced(lines), project, free)
    heads = [
        _Heading(len(found.group(1)), _CLOSING_HASHES.sub("", found.group(2).strip()), line.number)
        for line in lines
        if line.number not in file.fenced and (found := _HEADING.fullmatch(line.text.rstrip()))
    ]
    section = next((index for index, head in enumerate(heads) if head.title.lower() == "requirements"), None)
    for index in _children(heads, section) if section is not None else ():
        file.blocks.append(_requirement(file, heads, index))
    return file


def _children(heads: Sequence[_Heading], parent: int) -> list[int]:
    """Return the headings that are direct children of a heading: no heading between them is of a lower level."""
    level, lowest, found = heads[parent].level, 99, []
    for index in range(parent + 1, len(heads)):
        if heads[index].level <= level:
            break
        if heads[index].level <= lowest:
            found.append(index)
        lowest = min(lowest, heads[index].level)
    return found


def _body(file: _File, heads: Sequence[_Heading], index: int) -> Sequence[Line]:
    """Return the lines under a heading, up to the next heading of the fourth level or above, as OpenSpec reads them."""
    end = next((head.number - 1 for head in heads[index + 1 :] if head.level <= _SCENARIO_LEVEL), len(file.lines))
    return file.lines[heads[index].number : end]


def _name(title: str, prefix: str) -> str:
    return re.sub(rf"^{prefix}:\s*", "", title, flags=re.IGNORECASE)


def _requirement(file: _File, heads: Sequence[_Heading], index: int) -> Block:
    head = heads[index]
    name = _name(head.title, "Requirement")
    found, rest = _identify(file, "req", head, _body(file, heads, index), name)
    needs, overrides, kept = _keys(file, found, rest)
    shall = any(_SHALL.search(line.text) for line in kept if line.number not in file.fenced)
    scenarios = [
        child
        for child in _children(heads, index)
        if heads[child].level == _SCENARIO_LEVEL and any(line.text.strip() for line in _body(file, heads, child))
    ]
    subject, beside = (str(found), name) if found else (name, "")
    if not shall:
        file.problems.append(Problem("no-statement", file.path, head.number, subject, _NO_STATEMENT_FIX, beside))
    if not scenarios:
        file.problems.append(Problem("no-scenario", file.path, head.number, subject, _NO_SCENARIO_FIX, beside))
    slot = len(file.items)  # the requirement's item goes in before its scenarios' items, once it has their steps
    blocks = tuple(_scenario(file, heads, child) for child in scenarios)
    if found is not None:
        steps = tuple(block.steps for block in blocks)
        scenario_ids = tuple(str(block.id) if block.id else "" for block in blocks)
        file.items.insert(
            slot,
            Item(found, file.path, head.number, needs, _statement(kept), overrides, shall, name, steps, scenario_ids),
        )
    return Block("req", name, file.path, head.number, found, blocks)


def _scenario(file: _File, heads: Sequence[_Heading], index: int) -> Block:
    head = heads[index]
    name = _name(head.title, "Scenario")
    found, rest = _identify(file, "scn", head, _body(file, heads, index), name)
    for line in rest:
        if line.number not in file.fenced and _KEY.match(line.text.rstrip()):
            file.misses.append(NearMiss(file.path, line.number, line.text.rstrip(), _MISPLACED_FIX))
    if found is not None:
        file.items.append(Item(found, file.path, head.number, name=name))
    return Block(
        "scn", name, file.path, head.number, found, steps=tuple(line.text for line in rest if line.text.strip())
    )


def _identify(
    file: _File, kind: str, head: _Heading, body: Sequence[Line], name: str
) -> tuple[Id | None, Sequence[Line]]:
    """Return the ID on the first non-blank line under a heading and the lines after it, or report what is wrong.

    A first line that is an ID in backticks, well formed or not, gives its ID or a near-miss. Any other first line
    leaves the block without an ID, and a problem that gives the ID to write.
    """
    first = next((line for line in body if line.text.strip()), None)
    token = _token(file, first) if first is not None else None
    if first is None or token is None:
        file.problems.append(Problem("no-id", file.path, head.number, name, _no_id_fix(file, kind, body)))
        return None, body
    rest = body[body.index(first) + 1 :]
    strict = ID_ENTRY.fullmatch(token)
    if strict and (found := to_id(strict)).kind == kind:
        return found, rest
    file.misses.append(NearMiss(file.path, first.number, token, _KIND_FIX if strict else id_fix(token)))
    return None, rest


def _token(file: _File, line: Line) -> str | None:
    """Return the token of a line that is one backticked token with a mark of an ID, outside code fences."""
    found = None if line.number in file.fenced else _ID_LINE.fullmatch(line.text.strip())
    return found.group(1) if found and has_marks(found.group(1)) else None


def _no_id_fix(file: _File, kind: str, body: Sequence[Line]) -> str:
    """Return the fix for a block with no ID: move the ID that stands further down, else write the next free one."""
    for line in body:
        token = _token(file, line)
        if token and (found := ID_ENTRY.fullmatch(token)) and to_id(found).kind == kind:
            return f"move `{token}` up to the first line under the heading"
    number = file.free[kind]
    file.free[kind] = number + 1
    if file.project is None:
        return (
            "choose a project name of lower-case letters, digits and hyphens, then write"
            f" `<project>-{kind}-{number}` on the first line under the heading"
        )
    return f"write `{file.project}-{kind}-{number}` on the first line under the heading"


def _keys(
    file: _File, owner: Id | None, rest: Sequence[Line]
) -> tuple[tuple[str, ...] | None, tuple[Override, ...], list[Line]]:
    """Read a requirement's key lines: its needs and overrides, and the lines that are its statement."""
    needs: tuple[str, ...] | None = None
    overrides: list[Override] = []
    kept: list[Line] = []
    for line in rest:
        key = None if line.number in file.fenced else _KEY.match(line.text.rstrip())
        if key is None:
            kept.append(line)
            continue
        found = _key(file, owner, line, key)
        if isinstance(found, Override):
            overrides.append(found)
        elif found is not None:
            needs = found
    return needs, tuple(overrides), kept


def _key(file: _File, owner: Id | None, line: Line, key: re.Match[str]) -> tuple[str, ...] | Override | None:
    """Read one key line: its types or its override, or None after reporting it as a near-miss."""
    text = line.text.rstrip()
    exact = _KEY_LINE.fullmatch(text)
    if exact is None:
        file.misses.append(NearMiss(file.path, line.number, text, _KEY_FIX.format(key.group(1).capitalize())))
        return None
    value = exact.group(2) or ""
    if exact.group(1) == "Needs":
        types = _needs(value)
        if types is None:
            file.misses.append(NearMiss(file.path, line.number, text, _NEEDS_FIX))
        return types
    if owner is None:  # the block has no ID yet, and the override has nothing to stand under
        return None
    read = _override(file, line.number, owner, value or text)
    if isinstance(read, NearMiss):
        file.misses.append(read)
        return None
    return read


def _needs(value: str) -> tuple[str, ...] | None:
    """Return the required test types separated by exactly `, `, or None for an invalid value."""
    entries = value.split(", ")
    return tuple(entries) if all(entry in TYPES for entry in entries) else None


def _override(file: _File, number: int, owner: Id, value: str) -> Override | NearMiss:
    """Read an `Override:` value under owner: an override of owner, or a near-miss."""
    parsed = _OVERRIDE.fullmatch(value)
    if parsed is None:
        return NearMiss(file.path, number, value, _OVERRIDE_FIX)
    target = to_id(parsed)
    if (target.project, target.key) != (owner.project, owner.key):  # an override sits under the item it names
        fixed = owner.of(file.project)
        if (target.project, target.key) == (fixed.project, fixed.key):  # the override is right, and its item is not
            fix = f"the item it sits under, `{owner}`, has another project name: write `{fixed}` there"
        else:
            fix = f"name the item the override sits under, `{fixed}`, or move it under `{target}`"
        return NearMiss(file.path, number, value, fix)
    kind, fingerprint, reason = parsed.group(4, 5, 6)
    return Override(target, kind, fingerprint, reason.strip(), file.path, number)


def _statement(lines: Sequence[Line]) -> str:
    """Return the lines as written, without the blank lines around them."""
    texts = [line.text for line in lines]
    while texts and not texts[0].strip():
        texts.pop(0)
    while texts and not texts[-1].strip():
        texts.pop()
    return "\n".join(texts)
