"""Read main specs, optionally applying one open change in memory and retaining each block's source."""

import os
import re
import subprocess
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from itertools import pairwise
from pathlib import Path, PurePosixPath
from typing import Literal, NamedTuple

from earnest import adapters, changes
from earnest.changes import Bundle, Edit
from earnest.index import (
    ID_ENTRY,
    KINDS,
    TYPES,
    Id,
    Item,
    Line,
    Mark,
    NearMiss,
    Override,
    Problem,
    has_marks,
    id_fix,
    split_lines,
    to_id,
)
from earnest.reporter import valid_change_name


_FENCE = re.compile(r"\s*(`{3,}|~{3,})(.*)")
# A fence after one or more list markers, or a task's box. OpenSpec does not see it open there.
_LIST_FENCE = re.compile(r"[ \t]*(?:(?:[-*+]|[0-9]{1,9}[.)])[ \t]+)+(?:\[[ xX]\][ \t]+)?(`{3,}|~{3,})(.*)")
_HEADING = re.compile(r"(#{1,6})\s+(.+)")
_CLOSING_HASHES = re.compile(r"[ \t]+#+[ \t]*$")
_REQUIREMENT = re.compile(r"###\s*Requirement:\s*(\S.*)", re.IGNORECASE)
_SCENARIO = re.compile(r"Scenario:\s*\S.*", re.IGNORECASE)
_RENAME = re.compile(r"\s*[-*+]?\s*(FROM|TO):\s*`?###\s*Requirement:\s*(.+?)`?\s*")
_REMOVAL = re.compile(r"\s*[-*+]\s*`?###\s*Requirement:\s*(.+?)`?\s*")
_LIST_ITEM = re.compile(r"^( *)(?:[-*+]|\d+[.)]) +")
_UNCHECKED = re.compile(r"\[ \](?:\s|$)")
_CODE_INDENT = 4
_MAPPING_KEY = re.compile(r"""(?:"[^"]+"|'[^']+'|[\w.-]+)\s*:(?:\s|$)""")
# What ends a paragraph, and so a code span: a blank line or the start of a comment, quote, heading or list item.
_BREAK = r"\n[ \t]*(?:\n|\Z|<!--|>|#{1,6}[ \t]|(?:[-*+]|[0-9]{1,9}[.)])[ \t])"
# From left to right: an escaped character, a code span, backticks that open none, or a comment, which alone is hidden.
_COMMENT = re.compile(rf"\\.|(`+)(?!`)(?:(?!{_BREAK}).)+?(?<!`)\1(?!`)|`+|(?P<comment><!--.*?(?:--!?>|\Z))", re.DOTALL)
# The same for what the judge reads, which must keep all that a reader may see. A comment that starts a line opens raw
# HTML up to the end of the line that holds `-->`, or to the end of the file. Any other is hidden only if every Markdown
# version agrees: it is closed in the same paragraph and holds no `--`, nor a `|`, which could end a table cell. A new
# line in it or in a code span starts with plain text, which cannot end the paragraph.
_PLAIN_LINE = r"""\n[ \t]*(?=[^\W\d_]|["'(\[]|-->)"""
_HIDDEN = re.compile(
    r"(?P<blank>\n[ \t]*(?=\n))|\\[^\n]"
    rf"|(?P<code>`+)(?!`)(?:[^\n]|{_PLAIN_LINE})+?(?<!`)(?P=code)(?!`)"
    r"|^[ ]{0,3}(?P<block><!--)"
    rf"|(?P<inline><!--(?!-?>)(?:(?!--)[^|\n]|{_PLAIN_LINE})*-->)|(?P<stray>`+|~{{3,}}|<!--)",
    re.MULTILINE,
)
_HTML_COMMENT = re.compile(r"<!--(?:-?>|.*?(?:--!?>|\Z))", re.DOTALL)
# The start of a line that indentation could make code, also after list or quote markers.
_CODE_LIKE = re.compile(r"(?:[ \t>*+-]|[0-9]{1,9}[.)])*?(?:[ ]{4}|\t)")
_TABLE_LIKE = re.compile(r"\||\n[ \t]*:")  # a cell, or a delimiter row such as `:-:`
# A heading, which its line ends, or a comment that starts a list item or quote, which a line outside of it ends.
_ENDS_EARLY = re.compile(r"(?:[ \t>*+-]|[0-9]{1,9}[.)])*(?:#{1,6}[ \t]|<!--)")
# In one line: an escaped character, a code span or a backtick that opens none.
_CODE = re.compile(r"\\.|(?P<run>`+)(?!`).+?(?<!`)(?P=run)(?!`)|(?P<stray>`+)")
_OPENER = re.compile(r"<[A-Za-z/!?]")  # what can start a comment, a tag or other raw HTML
_WHOLE_COMMENT = re.compile(r"[ \t]*<!--[^<`]*-->[ \t]*")
_SCENARIO_FIX = "write `#### Scenario: <name>` with an ID and steps under a requirement"
_ID_LINE = re.compile(r"`([^`]*)`")
# The number an ID line takes, with or without a leftover `~N`, in any case and after any zeros: its fix keeps it.
_NUMBERED = re.compile(r"-(req|scn)-0*([1-9][0-9]{0,8})(?:~|$)", re.IGNORECASE | re.ASCII)
_SHALL = re.compile(r"\b(?:SHALL|MUST)\b")
_KEY_NAME = "(Needs|Override|Equivalent|Unmutable)"
# A key line as written, or decorated: indentation, list and quote markers, the start of a comment and emphasis may come
# before its key. Its letters fold case in ASCII alone, so a letter such as the long s, which Unicode folds to `s`,
# stands in for none.
_KEY = re.compile(
    rf"[ \t]*(?:(?:[-*+]|[0-9]+\.)[ \t]+|(?:>|<!--)[ \t]*)*[*_]*{_KEY_NAME}[*_]*[ \t]*:", re.IGNORECASE | re.ASCII
)
# OpenSpec takes a `**Key**: value` line for metadata and leaves it out of the requirement text whose length it limits.
_KEY_LINE = re.compile(r"(Needs|Override|Equivalent|Unmutable|\*\*(?:Override|Equivalent|Unmutable)\*\*):(?: (\S.*))?")
# What a fence must not hide in silence. Other level-one headings are left out, as a shell comment looks like one.
_ACTED_ON = re.compile(
    r"(?i:#{2,6}\s+\S|#\s+Requirements\b|###Requirement:|####Scenario:)"
    rf"|(?:{_RENAME.pattern}|{_REMOVAL.pattern}|{_KEY_LINE.pattern})$"
)
_OVERRIDE = re.compile(ID_ENTRY.pattern + r" (implemented|tested) at ([0-9a-f]{12}),\s*(\S.*)")
_MARK = re.compile(ID_ENTRY.pattern + r" at ([0-9a-f]{32}),\s*(\S.*)")
_UNMUTABLE = re.compile(ID_ENTRY.pattern + r" at ([0-9a-f]{12}),\s*(\S.*)")
_NO_REASON = re.compile(r"<reason>|<!--.*?(?:--!?>|$)|[\W_]", re.IGNORECASE)  # what alone gives no reason
_KEY_FIX = "write the key exactly as `{}: `, with a capital, no {}formatting and one space after the colon"
_TYPE_LIST = ", ".join(f"`{kind}`" for kind in TYPES[:-1]) + f" and `{TYPES[-1]}`"
_NEEDS_FIX = f"write the types separated by `, `, each one of {_TYPE_LIST}"
_OVERRIDE_FIX = (
    "rewrite it as `<project>-<req|scn>-<number> implemented at <fingerprint>, <reason>`, or `tested` for"
    " tests, with the 12 hex digits that the judge's finding prints"
)
_MARK_FIX = (
    "rewrite it as `<project>-req-<number> at <fingerprint>, <reason>`, with the 32 hex digits that the error of the"
    " one surviving mutant prints and your own reason why it behaves like the original"
)
_UNMUTABLE_FIX = (
    "rewrite it as `<project>-req-<number> at <fingerprint>, <reason>`, with the 12 hex digits that the error of code"
    " with nothing to mutate prints and your own reason why no test can change that"
)
_KIND_FIX = "a requirement's ID has `req`, and a scenario's has `scn`"
_MISPLACED_FIX = "move it into the requirement's text, above its first scenario"
_NO_STATEMENT_FIX = "write what the system does with the word SHALL or MUST"
_HIDDEN_NEEDS_FIX = "an HTML comment hides it from a reader: move it out of the comment or delete it"
_FENCE_FIX = "close the code fence, or make it longer than a fence inside it: it hides the lines below it"
_LIST_FENCE_FIX = (
    "move the code fence to a line of its own below the list marker: on that line OpenSpec does not see it"
)
_LOOSE_FENCE_FIX = (
    "close the fence around line {} where it should end, or indent each line in it at least as far as its opening"
    " marker and its closing marker exactly as far"
)
_HIDDEN_STEPS_FIX = "move its steps out of the HTML comment, or delete the scenario"
_NO_SCENARIO_FIX = "add a `#### Scenario:` with an ID line"
_NOTHING = (
    "this folder has no OpenSpec specs or changes: earnest needs a spec in `openspec/specs/` or a change in"
    " `openspec/changes/`"
)
_SCENARIO_LEVEL = 4
_REQUIREMENT_LEVEL = 3
_SECTION_LEVEL = 2
# Seconds one Git process may take. Measured on this repository on 2026-12-06 (368 commits, 4 main specs): `head` and
# `items_at` for every main spec at HEAD, at the first commit with `openspec/specs/` and at the first commit with a
# spec.md took at most 130 ms over three runs of 30, 100 and 30 calls, so 30 s is more than 200 times the slowest. A
# timeout gives none, so a requirement is then judged in full: slow but safe, so the limit is far above the measure.
GIT_TIMEOUT = 30
_OID = re.compile(r"[0-9a-fA-F]{40}|[0-9a-fA-F]{64}")  # SHA-1 and SHA-256 object ids
_DEPTH = 3  # `specs/<capability>/spec.md`, and `changes/<change>/<file>`


class SpecsError(Exception):
    """The project or the selected change has no usable input."""


@dataclass(frozen=True)
class Block:
    """A requirement or scenario as OpenSpec sees it: its heading, and the ID on the line under it, if it has one.

    A scenario's `steps` are the lines of its body after its ID line, blank lines left out. Its `shown_steps` are those
    lines without hidden comments.
    """

    kind: str
    name: str
    path: str
    line: int
    id: Id | None
    scenarios: tuple["Block", ...] = ()
    steps: tuple[str, ...] = ()
    shown_steps: tuple[str, ...] = ()


@dataclass(frozen=True)
class Specs:
    """What the spec reader found: the items with an ID, every block, the near-misses, the problems and the project."""

    items: tuple[Item, ...] = ()
    blocks: tuple[Block, ...] = ()
    near_misses: tuple[NearMiss, ...] = ()
    problems: tuple[Problem, ...] = ()
    project: str | None = None
    scope: str = "main"
    affected: frozenset[Id] = frozenset()
    removed: frozenset[Id] = frozenset()
    unfinished: bool = False
    invalid: bool = False


class _Heading(NamedTuple):
    level: int
    title: str
    number: int


class _Main(NamedTuple):
    bundles: tuple[Bundle, ...] = ()
    fence: Problem | None = None  # The code fence that is an error, which no edit in a change repairs.
    tail: Problem | None = None  # Report only if archive would change which requirements are visible.
    hidden: str | None = None  # First requirement archive keeps beyond a level-one heading.


@dataclass
class _File:
    """One spec file as it is read: its lines and what it has given so far."""

    path: str
    lines: tuple[Line, ...]
    fenced: frozenset[int]
    visible: Sequence[str]  # the lines with fences and HTML comments blanked
    shown: Sequence[str]  # the lines as the judge reads them: fences whole, and without each comment surely hidden
    project: str | None
    items: list[Item] = field(default_factory=list)
    misses: list[NearMiss] = field(default_factory=list)
    problems: list[Problem] = field(default_factory=list)


def main_paths(root: Path) -> list[str]:
    """List main spec paths relative to the project, following the specs folder but no linked subfolders."""
    folder = root / "openspec/specs"
    if not folder.is_dir():
        return []
    return [f"openspec/specs/{path}" for path in _walk(folder) if path.endswith("/spec.md")]


def change_paths(root: Path, change: str) -> list[str]:
    """Enumerate the exact selected delta and task inputs afresh, without following links."""
    if not valid_change_name(change):
        msg = f"invalid change name {change!r}: select one open change by name"
        raise SpecsError(msg)
    parent = root / "openspec/changes"
    selected = parent / change
    folder = selected / "specs"
    if any(p.is_symlink() or not p.is_dir() for p in (parent.parent, parent, selected, folder)) or not any(
        p.name == change for p in parent.iterdir()
    ):
        msg = f"cannot select change {change!r}: expected a visible directory at {folder.relative_to(root)}"
        raise SpecsError(msg)
    paths = []
    for path in _walk(folder):
        source = folder / path
        if path == "spec.md":
            msg = f"{source.relative_to(root)} has no capability: place the delta under specs/<capability>/"
            raise SpecsError(msg)
        if source.is_symlink() or (path.endswith("/spec.md") and not source.is_file()):
            msg = f"cannot read selected change input {source.relative_to(root)}: expected an unlinked file"
            raise SpecsError(msg)
        if path.endswith("/spec.md"):
            paths.append(source.relative_to(root).as_posix())
    if not paths:
        msg = f"change {change!r} has no specs/<capability>/spec.md"
        raise SpecsError(msg)
    tasks = selected / "tasks.md"
    if tasks.is_symlink() or (tasks.exists() and not tasks.is_file()):
        msg = f"cannot read selected change input {tasks.relative_to(root)}: expected an unlinked file"
        raise SpecsError(msg)
    if tasks.is_file():
        paths.append(tasks.relative_to(root).as_posix())
    return paths


def read(root: Path, change: str | None = None) -> Specs:
    """Read main requirements and scenarios and optionally preview exactly one named change.

    A requirement is a heading in the Requirements section, and a scenario is a fourth-level heading below it with text
    under it. OpenSpec 2.2.0 reads them so too, but also takes a deeper heading directly under a requirement as a
    scenario. Hidden folders are left out, and a linked folder is followed only when it is `openspec/specs/` itself.

    Raises:
        SpecsError: no project, an invalid selection or a selected file without a delta operation.
        OSError: a folder or a file cannot be read.
    """
    selected = change_paths(root, change) if change is not None else []
    openspec = root / "openspec"
    mains = main_paths(root)
    paths = _walk(openspec, skip=openspec / "specs") if openspec.is_dir() else []
    parts = {path: PurePosixPath(path).parts for path in paths}
    if not mains and not any(_is_open_change(part) for part in parts.values()):
        raise SpecsError(_NOTHING)
    texts = {path: _text(root / path) for path in (*mains, *selected)}
    main_tokens = [token for path in mains for token in _tokens(texts[path])]
    deltas = [path for path in selected if path.endswith("/spec.md")]
    active_tokens = [token for path in deltas for token in _tokens(texts[path], delta=True)]
    inventory = [
        token
        for path, part in parts.items()
        if part[0] == "changes"
        and part[-1] == "spec.md"
        and f"openspec/{path}" not in texts
        and not (openspec / path).is_symlink()
        for token in _tokens(_text(openspec / path), delta=True)
    ]
    free = _next_free([*main_tokens, *active_tokens, *inventory])
    project = _project(main_tokens) or _project(active_tokens if change is not None else inventory)
    main = {path.removeprefix("openspec/specs/"): _read_file(path, texts[path], project) for path in mains}
    files = {
        path.removeprefix(f"openspec/changes/{change}/specs/"): _source(path, texts[path], project) for path in deltas
    }
    unfinished = any(_unfinished(texts[path]) for path in selected if path.endswith("/tasks.md"))
    found = _assemble(main, files, project, "main" if change is None else f"change:{change}", unfinished=unfinished)
    return _suggest_ids(found, free)


def _assemble(
    sources: dict[str, _Main], files: dict[str, _File], project: str | None, scope: str, *, unfinished: bool
) -> Specs:
    """Resolve each capability once, then check ownership across the whole projection."""
    main = {key: source.bundles for key, source in sources.items()}
    updates = {key: _apply(sources.get(key, _Main()), file) for key, file in files.items()}
    effective = main | {key: update.bundles for key, update in updates.items()}
    bundles = [bundle for key in sorted(effective) for bundle in effective[key]]
    affected = frozenset(i for update in updates.values() for i in update.affected)
    removed = frozenset(i for update in updates.values() for i in update.removed)
    invalid, retained = _check_owners(main, effective, files, removed) if files else (False, set())
    # Keep errors from surviving main blocks and all selected edits, including rejected ones.
    diagnostics = [bundle for bundle in bundles if bundle.block.path.startswith("openspec/specs/")]
    fences = tuple(source.fence for source in sources.values() if source.fence)
    return Specs(
        tuple(
            replace(item, retained=True) if item in retained else item for bundle in bundles for item in bundle.items
        ),
        tuple(bundle.block for bundle in bundles),
        tuple(miss for bundle in diagnostics for miss in bundle.near_misses)
        + tuple(miss for file in files.values() for miss in file.misses),
        fences
        + tuple(problem for bundle in diagnostics for problem in bundle.problems)
        + tuple(problem for file in files.values() for problem in file.problems),
        project,
        scope,
        affected,
        removed,
        unfinished,
        invalid or bool(fences) or any(file.problems or file.misses for file in files.values()),
    )


def _retains_id(key: str, bundle: Bundle, item: Item, owner: tuple[str, int, str] | None) -> bool:
    """A retitle keeps its ID unless a sibling with the original title still holds it."""
    if owner is None or owner[:2] != (key, bundle.origin_line):
        return False
    title = owner[2]
    return item.name == title or not any(i.id.key == item.id.key and i.name == title for i in bundle.items)


def _check_owners(
    main: dict[str, tuple[Bundle, ...]],
    effective: dict[str, tuple[Bundle, ...]],
    files: dict[str, _File],
    removed: frozenset[Id],
) -> tuple[bool, set[Item]]:
    """Track the original parent by capability and heading line, even while repairing a missing ID."""
    owners = {i.id.key: (key, b.block.line, i.name) for key, bundles in main.items() for b in bundles for i in b.items}
    active = Counter(i.id.key for bundles in effective.values() for b in bundles for i in b.items)
    retired = {i.key for i in removed}
    invalid = False
    retained: set[Item] = set()
    for key, file in files.items():
        for bundle in effective[key]:
            if bundle.block.path != file.path:
                continue
            for item in bundle.items:
                number = item.id.key
                if _retains_id(key, bundle, item, owners.get(number)):
                    retained.add(item)
                if active[number] > 1 or item.id.project != file.project:
                    invalid = True  # Structural checks locate the duplicate or wrong project.
                elif number in retired or (number in owners and item not in retained):
                    fix = "keep this ID with its original requirement and use a new number here"
                    file.problems.append(Problem("delta", file.path, bundle.id_line(item), str(item.id), fix))
    return invalid, retained


def _check_boundaries(main: _Main, file: _File, bundles: Sequence[Bundle]) -> None:
    """A retained boundary can hide an addition. Dropping it can expose an unchecked requirement."""
    if main.tail and not main.bundles and bundles:  # The boundary is in the preamble.
        file.problems.append(main.tail)
    if main.tail and main.hidden and main.bundles:
        owner = main.bundles[-1].block  # A rename keeps this location and the heading in its body.
        if not any((b.block.path, b.block.line) == (owner.path, owner.line) for b in bundles):
            fix = (
                f"move `{main.hidden}` into Requirements before editing `{owner.name}` so it is checked before archive"
            )
            file.problems.append(replace(main.tail, fix=fix))
    for bundle in bundles[:-1]:
        block = bundle.block
        tail = main.tail if block.path != file.path else None
        if tail and block.line <= tail.line <= block.line + bundle.raw.count("\n"):
            file.problems.append(tail)


def _apply(main: _Main, file: _File) -> changes.Resolved:
    edits = _delta(file)
    if not edits and not file.problems:
        msg = f"{file.path} has no delta operations: add, modify, remove or rename a requirement"
        raise SpecsError(msg)
    update = changes.resolve(main.bundles, edits)
    _check_boundaries(main, file, update.bundles)
    file.problems.extend(update.problems)
    restored = {p.line for p in update.problems if p.name}
    retained = {b.block.line for b in update.bundles if b.block.path == file.path}
    for edit in edits:
        if edit.bundle is None or (not update.problems and edit.line not in retained):
            continue
        # A retained ID needs the specific restore instruction, never a competing fresh number.
        file.misses.extend(m for m in edit.bundle.near_misses if m.line not in restored)
        file.problems.extend(p for p in edit.bundle.problems if p.rule != "no-id" or p.line not in restored)
    return update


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
        if _OID.fullmatch(commit) and _spec_path(path) is not None
    ]
    found: list[tuple[Item, ...] | None] = [None] * len(pairs)
    for (at, _), data in zip(asked, _blobs(root, [name for _, name in asked]), strict=True):
        if data is not None:
            path = pairs[at][1]
            if path.startswith("openspec/changes/"):
                edits = _delta(_source(path, _decode(data), None))
                bundles = tuple(edit.bundle for edit in edits if edit.bundle is not None)
            else:
                bundles = _read_file(path, _decode(data), None).bundles
            found[at] = tuple(item for b in bundles for item in b.items)
    return tuple(found)


def _spec_path(path: str) -> tuple[str, str] | None:
    """Return the source scope and relative capability file of a safe single-line Git batch name."""
    parts = path.split("/")
    if any(char in path for char in "\r\n\x00") or any(not part or part.startswith(".") for part in parts):
        return None
    match parts:
        case ["openspec", "specs", _, *_, "spec.md"]:
            return "main", path.removeprefix("openspec/specs/")
        case ["openspec", "changes", name, "specs", _, *_, "spec.md"] if valid_change_name(name):
            return f"change:{name}", path.removeprefix(f"openspec/changes/{name}/specs/")
        case _:
            return None


def history_paths(path: str, scope: str) -> tuple[str, ...]:
    """Derive prior bodies only from the current capability and the requested scope."""
    parsed = _spec_path(path)
    if parsed is None or parsed[0] not in {"main", scope}:
        return ()
    if scope == "main":
        return (path,)
    name = scope.removeprefix("change:")
    if not scope.startswith("change:") or not valid_change_name(name):
        return ()
    tail = parsed[1]
    return f"openspec/specs/{tail}", f"openspec/changes/{name}/specs/{tail}"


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


def _tokens(text: str, *, delta: bool = False) -> list[str]:
    """Return the tokens that stand alone in backticks on a line of text outside code fences, wherever they are."""
    lines = split_lines(text)
    fenced, *_ = _fenced(lines, delta=delta)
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


def _fenced(lines: Sequence[Line], *, delta: bool = False) -> tuple[frozenset[int], int | None, int]:
    """Return masked lines, as OpenSpec masks them, the opening line of the first fence that is an error, and a doubt.

    The doubt is the first line from which Markdown could see other fences than OpenSpec does, or the line after the last.
    That is a closing line indented unlike its opening one, or a line in the fence that is indented less. From there on
    `_source` reports the first line in a fence that the reader would act on.

    That fence runs to the end, or it meets the opening of another that would nest in it: a later fence closes it then.
    A fence opens on three or more backticks or tildes, and a backtick fence's info string holds no backtick. It closes
    on the same character, at least as many, with nothing after them.

    A fence on a list marker is an error too. OpenSpec takes its closing line for an opening one, so what a reader sees
    below it could be masked. Masking from the marker on instead could hide a heading that OpenSpec and a reader see.
    """
    start = _frontmatter(lines) if delta else 0
    fenced = set(range(1, start + 1))
    fence = ""
    opening = unclosed = None
    indent, doubt = 0, len(lines) + 1
    for line in lines[start:]:
        text = line.text.expandtabs(_CODE_INDENT)  # Markdown compares columns
        marker = _FENCE.fullmatch(text)
        if fence:
            fenced.add(line.number)
            if _leaves(text, indent):
                doubt = min(doubt, line.number)
            if marker and marker.group(1).startswith(fence):
                if not marker.group(2).strip():
                    if marker.start(1) != indent:
                        doubt = min(doubt, line.number)
                    fence = ""
                    opening = None
                elif _opens(marker):
                    unclosed = unclosed or opening
        elif marker and _opens(marker):
            fenced.add(line.number)
            fence = marker.group(1)
            opening = line.number
            indent = marker.start(1)
        elif (listed := _LIST_FENCE.fullmatch(text)) and _opens(listed):
            unclosed = unclosed or line.number
    return frozenset(fenced), unclosed or opening, doubt


def _leaves(line: str, indent: int) -> bool:
    """Return whether a line is indented less, so that it could end the list item that holds a fence or a comment."""
    return bool(line.strip()) and len(line) - len(line.lstrip()) < indent


def _opens(marker: re.Match[str]) -> bool:
    return not (marker.group(1).startswith("`") and "`" in marker.group(2))


def _frontmatter(lines: Sequence[Line]) -> int:
    """Distinguish leading metadata from thematic breaks using OpenSpec's mapping and heading tests."""
    if not lines or lines[0].text.rstrip() != "---":
        return 0
    keyed = commented = False
    for line in lines[1:]:
        text = line.text
        if re.match(r"^#{2,6}(?:\s|$)", text) or _REQUIREMENT.fullmatch(text):
            return 0
        if text.rstrip() == "---":
            return line.number if keyed or not commented else 0
        if keyed or not text.strip():
            continue
        if text.lstrip().startswith("#"):
            commented = True
        elif _MAPPING_KEY.match(text):
            keyed = True
        else:
            return 0
    return 0


def _visible_lines(lines: Sequence[Line], masked: frozenset[int]) -> list[str]:
    """Blank comments without moving the text after them. A code span that shows `<!--` opens no comment."""
    text = "\n".join("" if line.number in masked else line.text for line in lines)
    return _COMMENT.sub(lambda m: re.sub(r"[^\n]", " ", m[0]) if m["comment"] else m[0], text).split("\n")


def _shown_lines(lines: Sequence[Line], masked: frozenset[int]) -> list[str]:
    """Return the lines without the HTML comments that no reader sees, and any other line exactly as written.

    When in doubt a comment stays, because the judge must not read less than a reader. That is after an unpaired backtick,
    a tilde fence or a comment in doubt in the same paragraph, where indentation could make it code, and where a heading,
    a table row, a quote or a list item could end inside it.
    """
    raw = "\n".join(line.text for line in lines)
    if "<!--" not in raw or "\r" in raw:  # Markdown ends a line at a carriage return too
        return [line.text for line in lines]
    text = "\n".join(" " * len(line.text) if line.number in masked else line.text for line in lines)
    left: list[str] = []
    at = kept = paragraph = 0
    stray = False
    while found := _HIDDEN.search(text, at):
        start, at = found.span()
        if found["blank"]:
            paragraph, stray = at, False
        elif found["stray"]:
            stray = True
        elif found["block"]:
            start = found.start("block")
            closer = raw.find("-->", start + 2)  # Markdown sees no fence in it, and `<!-->` is whole
            end = _line_end(raw, closer) if closer >= 0 else len(raw)
            indent = start - found.start()
            if any(_leaves(line, indent) for line in raw[start:end].split("\n")[1:]):
                paragraph, stray = start, True
                continue
            left += [raw[kept:start], _HTML_COMMENT.sub(lambda m: "\n" * m[0].count("\n"), raw[start:end])]
            kept = paragraph = at = end
            stray = False
            if raw.count("\n", 0, at) + 1 in masked:  # it ends inside a fence, so all later fences are in doubt
                break
        elif found["inline"] or (found["code"] and re.search(r"[\n|]", found[0])):
            below = text[at : _line_end(text, _line_end(text, at) + 1)]
            stray = stray or _in_doubt(text[paragraph:start], found[0], below)
            if found["inline"] and not stray:
                left += [raw[kept:start], "\n" * found[0].count("\n")]
                kept = at
    shown = "".join([*left, raw[kept:]]).split("\n")
    return [now if now == line.text else now.rstrip() for now, line in zip(shown, lines, strict=True)]


def _line_end(text: str, at: int) -> int:
    end = text.find("\n", at)
    return end if end >= 0 else len(text)


def _in_doubt(before: str, token: str, after: str) -> bool:
    """Return whether a comment or a code span could be none, by its paragraph before it and up to the line below."""
    line = before[before.rfind("\n") + 1 :]
    if _CODE_LIKE.match(line):
        return True
    table = bool(_TABLE_LIKE.search(before + after))
    return ("\n" in token and (table or bool(_ENDS_EARLY.match(line + token)))) or ("|" in token and table)


def _obscured(file: _File, number: int) -> str:
    """Return how to fix what could hide an override or mark at a line from a reader, or an empty text.

    This is stricter than Markdown, so that no parser has to agree with it. Above the line, `<` before a letter, `/`, `!`
    or `?` may stand only in a code span or a whole comment on one line, even in a fence. All other ways to hide a line
    start at a `[` and end at a blank line.
    """
    stray = bracket = False  # since the last blank line: an unpaired backtick, and a `[` outside code
    for line in file.lines[: number - 1]:
        for text in line.text.removesuffix("\r").split("\r"):  # Markdown ends a line there too
            if not text.strip(" \t"):
                stray = bracket = False
                continue
            bare = text if stray else _CODE.sub(lambda m: "`" if m["stray"] else " ", text)
            if _OPENER.search(bare) and not _WHOLE_COMMENT.fullmatch(text):
                return (
                    f"line {line.number} could hide it from a reader: move it above that line, or there write each `<`"
                    " in a code span and each comment alone, both closed on the same line"
                )
            stray = stray or "`" in bare
            bracket = bracket or "[" in bare
    return "put a blank line above it, since the `[` before it could hide it from a reader" if bracket else ""


def _unfinished(text: str) -> bool:
    lines = split_lines(text)
    masked, *_ = _fenced(lines, delta=True)
    limit = _CODE_INDENT
    for line in _visible_lines(lines, masked):
        if not line.strip():
            continue
        body = line.expandtabs(_CODE_INDENT)
        item = _LIST_ITEM.match(body)
        if item and len(item[1]) < limit:
            if _UNCHECKED.match(body, item.end()):
                return True
            limit = item.end() + _CODE_INDENT  # A child list is relative to its parent's text.
        elif not body.startswith(" "):
            limit = _CODE_INDENT
    return False


def _source(path: str, text: str, project: str | None, *, delta: bool = True) -> _File:
    lines = split_lines(text)
    fenced, opening, doubt = _fenced(lines, delta=delta)
    shown = _shown_lines(lines, fenced.union(range(doubt, len(lines) + 1)))
    file = _File(path, lines, fenced, _visible_lines(lines, fenced), shown, project)
    if opening is not None:  # what it hides is unknown, so report it wherever it stands
        text = lines[opening - 1].text
        if _FENCE.fullmatch(text):
            file.problems.append(Problem("open-fence", path, opening, text.strip(), _FENCE_FIX))
        else:
            file.problems.append(Problem("list-fence", path, opening, text.strip(), _LIST_FENCE_FIX))
    elif hidden := next((n for n in lines[doubt - 1 :] if n.number in fenced and _ACTED_ON.match(n.text)), None):
        fix = _LOOSE_FENCE_FIX.format(doubt)
        file.problems.append(Problem("loose-fence", path, hidden.number, hidden.text.strip(), fix))
    return file


def _heads(file: _File, *, delta: bool = False) -> list[_Heading]:
    heads = []
    for line in file.lines:
        if line.number in file.fenced:
            continue
        if delta and line.text.lower().startswith(("###requirement:", "####scenario:")):
            # Keep malformed headings visible instead of appending them to a sibling's steps.
            depth = len(line.text) - len(line.text.lstrip("#"))
            heads.append(_Heading(depth, line.text.rstrip(), line.number))
        elif delta and (req := _REQUIREMENT.fullmatch(line.text)):
            heads.append(_Heading(_REQUIREMENT_LEVEL, "Requirement: " + _trim(req[1]), line.number))
        elif found := _HEADING.fullmatch(line.text.rstrip(" \t")):
            heads.append(_Heading(len(found.group(1)), _trim(found[2]), line.number))
    return heads


def _trim(title: str) -> str:
    return _CLOSING_HASHES.sub("", title).strip()


def _read_file(path: str, text: str, project: str | None) -> _Main:
    file = _source(path, text, project, delta=False)
    fence = next(iter(file.problems), None)
    heads = _heads(file)
    section = next((index for index, head in enumerate(heads) if head.title.lower() == "requirements"), None)
    if section is None:
        return _Main((), fence)
    bundles = tuple(_bundle(file, heads, index) for index in _children(heads, section))
    # Archive appends before the next H2, but an H1 already ends the section for the reader.
    following = iter(heads[section + 1 :])
    end = next((h for h in following if h.level <= _SECTION_LEVEL), None)
    if end is None:
        return _Main(bundles, fence)
    if end.level == 1:
        fix = "use a level-two heading so additions stay inside the Requirements section after archive"
        tail = Problem("delta", path, end.number, end.title, fix)
        for head in following:
            if head.level == _SECTION_LEVEL:
                break
            if match := _REQUIREMENT.fullmatch(file.lines[head.number - 1].text):
                return _Main(bundles, fence, tail, _trim(match[1]))
        return _Main(bundles, fence, tail)
    return _Main(bundles, fence)


def _bundle(file: _File, heads: Sequence[_Heading], index: int) -> Bundle:
    """Capture a requirement's complete body and only the diagnostics that belong to it."""
    local = _File(file.path, file.lines, file.fenced, file.visible, file.shown, file.project)
    block = _requirement(local, heads, index)
    # Archive includes a trailing H1 in the raw block a replacement removes.
    stop = next((h.number - 1 for h in heads[index + 1 :] if 1 < h.level <= heads[index].level), len(file.lines))
    raw = "\n".join(line.text for line in file.lines[block.line - 1 : stop])
    return Bundle(block, tuple(local.items), raw, tuple(local.misses), tuple(local.problems))


def _delta(file: _File) -> list[Edit]:
    """Parse each level-two section separately so rename pairs never span sections."""
    heads = _heads(file, delta=True)
    sections = [i for i, head in enumerate(heads) if head.level == _SECTION_LEVEL]
    edits: list[Edit] = []
    orphans: list[Problem] = []
    for start, stop in pairwise([*sections, len(heads)]):
        title = heads[start].title.lower()
        if title in {"added requirements", "modified requirements"}:
            edits.extend(
                _body_edits(file, heads, range(start + 1, stop), "add" if title == "added requirements" else "modify")
            )
        elif title in {"renamed requirements", "removed requirements"}:
            end = heads[stop].number - 1 if stop < len(heads) else len(file.lines)
            lines = [line for line in file.lines[heads[start].number : end] if line.number not in file.fenced]
            edits.extend(_renames(file, lines) if title == "renamed requirements" else _removals(file, lines))
        elif title.startswith("scenario:"):
            file.problems.append(Problem("delta", file.path, heads[start].number, heads[start].title, _SCENARIO_FIX))
        elif re.search(r"\brequirements?$", title):
            fix = f"replace `{heads[start].title}` with ADDED, MODIFIED, REMOVED or RENAMED Requirements"
            orphans.extend(
                Problem("delta", file.path, h.number, _trim(match[1]), fix)
                for h in heads[start + 1 : stop]
                if h.level == _REQUIREMENT_LEVEL and (match := _REQUIREMENT.fullmatch(file.visible[h.number - 1]))
            )
    if edits:  # A standalone main spec has no delta operations and follows the unavailable-input path.
        file.problems.extend(orphans)
    return edits


def _body_edits(file: _File, heads: Sequence[_Heading], indices: range, kind: Literal["add", "modify"]) -> list[Edit]:
    edits = []
    filled: set[int] = set()
    for index in indices:
        head = heads[index]
        if head.level == _REQUIREMENT_LEVEL and head.title.startswith("Requirement: "):
            bundle = _bundle(file, heads, index)
            filled = {s.line for s in bundle.block.scenarios}
            edits.append(Edit(kind, bundle.block.name, file.path, head.number, bundle))
        elif head.level == _REQUIREMENT_LEVEL:
            fix = "write a requirement heading as `### Requirement: <name>`"
            file.problems.append(Problem("delta", file.path, head.number, head.title, fix))
        elif head.level == 1 and edits:
            fix = "move the top-level heading above the delta sections or fence it as an example"
            file.problems.append(Problem("delta", file.path, head.number, head.title, fix))
        elif head.level == _SCENARIO_LEVEL or re.match(r"Scenario\b", head.title, re.IGNORECASE):
            if head.number not in filled:
                file.problems.append(Problem("delta", file.path, head.number, head.title, _SCENARIO_FIX))
    return edits


def _removals(file: _File, lines: Sequence[Line]) -> list[Edit]:
    edits = []
    for line in lines:
        if match := _REQUIREMENT.fullmatch(line.text) or _REMOVAL.fullmatch(line.text):
            edits.append(Edit("remove", _trim(match[1]), file.path, line.number))
        elif re.match(r"\s*(?:[-*+]\s*)?`?###\s", line.text):
            fix = "remove a requirement by its `### Requirement: <name>` heading"
            file.problems.append(Problem("delta", file.path, line.number, line.text.strip(), fix))
    return edits


def _renames(file: _File, lines: Sequence[Line]) -> list[Edit]:
    pending: Line | None = None
    edits = []
    fix = "pair FROM: and TO: in this section, each naming a `### Requirement: <name>` heading"
    for line in lines:
        match = _RENAME.fullmatch(line.text)
        if not match:
            if re.match(r"\s*[-*+]?\s*(?:FROM|TO)\b", line.text, re.IGNORECASE):
                file.problems.append(Problem("delta", file.path, line.number, line.text.strip(), fix))
            continue
        name = _trim(match[2])
        if match[1] == "FROM":
            if pending:
                file.problems.append(Problem("delta", file.path, pending.number, pending.text, fix))
            pending = Line(line.number, name)
        elif pending:
            edits.append(Edit("rename", pending.text, file.path, pending.number, to=name, to_line=line.number))
            pending = None
        else:
            file.problems.append(Problem("delta", file.path, line.number, name, fix))
    if pending:
        file.problems.append(Problem("delta", file.path, pending.number, pending.text, fix))
    return edits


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


def _has_scenario(file: _File, heads: Sequence[_Heading], index: int) -> bool:
    body = _body(file, heads, index)
    if file.path.startswith("openspec/specs/"):
        return any(line.text.strip() for line in body)
    return bool(_SCENARIO.fullmatch(heads[index].title)) and any(
        line.number not in file.fenced and line.text.strip() and _token(file, line) is None for line in body
    )


def _requirement(file: _File, heads: Sequence[_Heading], index: int) -> Block:
    head = heads[index]
    name = _name(head.title, "Requirement")
    found, rest = _identify(file, "req", head, _body(file, heads, index), name)
    needs, overrides, marks, kept = _keys(file, found, rest)
    shall = any(
        _SHALL.search(file.visible[line.number - 1]) and _SHALL.search(file.shown[line.number - 1]) for line in kept
    )
    scenarios = [
        child
        for child in _children(heads, index)
        if heads[child].level == _SCENARIO_LEVEL and _has_scenario(file, heads, child)
    ]
    subject, beside = (str(found), name) if found else (name, "")
    if not shall:
        commented = any(_SHALL.search(line.text) for line in kept if line.number not in file.fenced)
        fix = _NO_STATEMENT_FIX + (" outside any HTML comment" if commented else "")
        file.problems.append(Problem("no-statement", file.path, head.number, subject, fix, beside))
    if not scenarios:
        file.problems.append(Problem("no-scenario", file.path, head.number, subject, _NO_SCENARIO_FIX, beside))
    slot = len(file.items)  # the requirement's item goes in before its scenarios' items, once it has their steps
    blocks = tuple(_scenario(file, heads, child, stated=shall) for child in scenarios)
    if found is not None:
        steps = tuple(block.steps for block in blocks)
        shown_steps = tuple(block.shown_steps for block in blocks)
        scenario_ids = tuple(str(block.id) if block.id else "" for block in blocks)
        file.items.insert(
            slot,
            Item(
                found,
                file.path,
                head.number,
                needs,
                _statement([line.text for line in kept]),
                overrides,
                shall,
                name,
                steps,
                scenario_ids,
                marks,
                shown_statement=_statement(_shown(file, kept)),
                shown_steps=shown_steps,
            ),
        )
    return Block("req", name, file.path, head.number, found, blocks)


def _scenario(file: _File, heads: Sequence[_Heading], index: int, *, stated: bool) -> Block:
    """Read a scenario. One without a visible step is an error, unless its requirement already has one for its text."""
    head = heads[index]
    name = _name(head.title, "Scenario")
    found, rest = _identify(file, "scn", head, _body(file, heads, index), name)
    for line in rest:
        if _key_match(file, line):
            file.misses.append(NearMiss(file.path, line.number, line.text.rstrip(), _MISPLACED_FIX))
    if found is not None:
        file.items.append(Item(found, file.path, head.number, name=name))
    steps = tuple(line.text for line in rest if line.text.strip())
    shown = tuple(text for text in _shown(file, rest) if text.strip())
    if stated and steps and not shown:
        subject, beside = (str(found), name) if found else (name, "")
        file.problems.append(Problem("hidden-steps", file.path, head.number, subject, _HIDDEN_STEPS_FIX, beside))
    return Block("scn", name, file.path, head.number, found, steps=steps, shown_steps=shown)


def _shown(file: _File, lines: Sequence[Line]) -> list[str]:
    """Return what the judge reads of the lines, leaving out each line that a comment filled and the blank one after it."""
    found: list[str] = []
    dropped = False
    for line in lines:
        text = file.shown[line.number - 1]
        if text.strip():
            dropped = False
        elif line.text.strip():
            dropped = True
            continue
        elif dropped and not (found and found[-1].strip()):
            continue
        found.append(text)
    return found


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
        file.problems.append(Problem("no-id", file.path, head.number, name, _move_id_fix(file, kind, body)))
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


def _move_id_fix(file: _File, kind: str, body: Sequence[Line]) -> str:
    """Reuse a misplaced ID. Leave new numbers for the final set of surviving blocks."""
    for line in body:
        token = _token(file, line)
        if token and (found := ID_ENTRY.fullmatch(token)) and to_id(found).kind == kind:
            return f"move `{token}` up to the first line under the heading"
    return ""


def _suggest_ids(found: Specs, free: dict[str, int]) -> Specs:
    """Only effective missing IDs consume fresh numbers. Restorations and removed blocks consume none."""
    fixes = {
        (p.path, p.line): "resolve the conflicting edit before assigning a new ID"
        for p in found.problems
        if p.rule == "no-id" and not p.fix
    }
    if not fixes:
        return found
    prefix = "" if found.project else "choose a project name of lower-case letters, digits and hyphens, then "
    for req in found.blocks:
        for block in (req, *req.scenarios):
            location = block.path, block.line
            if block.id is None and location in fixes:
                identifier = Id(found.project or "<project>", block.kind, free[block.kind])
                free[block.kind] += 1
                fixes[location] = f"{prefix}write `{identifier}` on the first line under the heading"
    problems = tuple(
        replace(p, fix=fixes[p.path, p.line]) if p.rule == "no-id" and not p.fix else p for p in found.problems
    )
    return replace(found, problems=problems)


def _key_match(file: _File, line: Line) -> re.Match[str] | None:
    """Recognize a key line outside code fences. An override or mark inside an HTML comment is text: no reader sees it.

    A `Needs:` line there stays a key line, so that `_key` can refuse it: as text it could drop a needed test silently.
    """
    key = None if line.number in file.fenced else _KEY.match(line.text.rstrip())
    if key and key.group(1).lower() != "needs":
        return key if _KEY.match(file.visible[line.number - 1]) else None
    return key


def _keys(
    file: _File, owner: Id | None, rest: Sequence[Line]
) -> tuple[tuple[str, ...] | None, tuple[Override, ...], tuple[Mark, ...], list[Line]]:
    """Read a requirement's key lines: its needs, overrides and marks, and the lines that are its statement."""
    needs: tuple[str, ...] | None = None
    overrides: list[Override] = []
    marks: list[Mark] = []
    kept: list[Line] = []
    for line in rest:
        key = _key_match(file, line)
        if key is None:
            kept.append(line)
            continue
        found = _key(file, owner, line, key)
        if isinstance(found, Override):
            overrides.append(found)
        elif isinstance(found, Mark):
            marks.append(found)
        elif found is not None:
            needs = found
    return needs, tuple(overrides), tuple(marks), kept


def _key(file: _File, owner: Id | None, line: Line, key: re.Match[str]) -> tuple[str, ...] | Override | Mark | None:
    """Read one key line: its types, its override or its mark, or None after reporting it as a near-miss."""
    text = line.text.rstrip()
    hidden = not _KEY.match(file.visible[line.number - 1])  # only a `Needs:` line gets here from inside a comment
    exact = _KEY_LINE.fullmatch(text)
    if hidden or exact is None:
        name = key.group(1).capitalize()
        fix = _KEY_FIX.format(name, "") if name == "Needs" else _KEY_FIX.format(f"**{name}**: ` or `{name}", "other ")
        file.misses.append(NearMiss(file.path, line.number, text, _HIDDEN_NEEDS_FIX if hidden else fix))
        return None
    name, value = exact.group(1).strip("*"), exact.group(2) or ""
    if name == "Needs":
        types = _needs(value)
        if types is None:
            file.misses.append(NearMiss(file.path, line.number, text, _NEEDS_FIX))
        return types
    if owner is None:  # the block has no ID yet, and the line has nothing to stand under
        return None
    if fix := _obscured(file, line.number):
        file.misses.append(NearMiss(file.path, line.number, text, fix))
        return None
    read: Override | Mark | NearMiss
    if name == "Override":
        read = _override(file, line.number, owner, value or text)
    else:
        read = _mark(file, line.number, owner, value or text, unmutable=name == "Unmutable")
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
    if fix := _misplaced(file, owner, target, "override"):
        return NearMiss(file.path, number, value, fix)
    kind, fingerprint, reason = parsed.group(4, 5, 6)
    return Override(target, kind, fingerprint, reason.strip(), file.path, number)


def _mark(file: _File, number: int, owner: Id, value: str, *, unmutable: bool) -> Mark | NearMiss:
    """Read an `Equivalent:` or `Unmutable:` value under owner: a mark of owner, or a near-miss."""
    pattern, fix = (_UNMUTABLE, _UNMUTABLE_FIX) if unmutable else (_MARK, _MARK_FIX)
    parsed = pattern.fullmatch(value)
    if parsed is None or not _NO_REASON.sub("", parsed.group(5)):
        return NearMiss(file.path, number, value, fix)
    target = to_id(parsed)
    if fix := _misplaced(file, owner, target, "mark"):
        return NearMiss(file.path, number, value, fix)
    fingerprint, reason = parsed.group(4, 5)
    return Mark(target, fingerprint, reason.strip(), file.path, number, unmutable)


def _misplaced(file: _File, owner: Id, target: Id, what: str) -> str:
    """Return how to fix an override or mark that names another item than the one it sits under, or an empty text."""
    if (target.project, target.key) == (owner.project, owner.key):
        return ""
    fixed = owner.of(file.project)
    if (target.project, target.key) == (fixed.project, fixed.key):  # the line is right, and its item is not
        return f"the item it sits under, `{owner}`, has another project name: write `{fixed}` there"
    return f"name the item the {what} sits under, `{fixed}`, or move it under `{target}`"


def _statement(texts: list[str]) -> str:
    """Return the lines without the blank lines around them."""
    while texts and not texts[0].strip():
        texts.pop(0)
    while texts and not texts[-1].strip():
        texts.pop()
    return "\n".join(texts)
