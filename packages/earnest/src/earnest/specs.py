import os
import re
import subprocess
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from io import BytesIO
from itertools import pairwise
from pathlib import Path, PurePosixPath
from typing import Literal, NamedTuple

from markdown_it import MarkdownIt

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
    Rule,
    has_marks,
    id_fix,
    named,
    split_lines,
    to_id,
)
from earnest.reporter import valid_change_name


_FENCE = re.compile(r"\s*(`{3,}|~{3,})(.*)")
# OpenSpec does not see a fence open after a list marker or a task's box, and takes its closing line for an opening one.
_LIST_FENCE = re.compile(r"[ \t]*(?:(?:[-*+]|[0-9]{1,9}[.)])[ \t]+)+(?:\[[ xX]\][ \t]+)?(`{3,}|~{3,})(.*)")
_HEADING = re.compile(r"(#{1,6})\s+(.+)")
_CLOSING_HASHES = re.compile(r"(?<![ \t])[ \t]+#+[ \t]*$")
_REQUIREMENT = re.compile(r"###\s*Requirement:\s*(\S.*)", re.IGNORECASE)
_SCENARIO = re.compile(r"Scenario:\s*\S.*", re.IGNORECASE)
_REQUIREMENT_PREFIX = re.compile(r"^Requirement:\s*", re.IGNORECASE)
_SCENARIO_PREFIX = re.compile(r"^Scenario:\s*", re.IGNORECASE)
# Try trailing whitespace only at the start of a run. A long internal gap must not be rescanned at every space.
_EDIT_TARGET = r"\s*`?###\s*Requirement:\s*(.+?)`?(?:(?<!\s)\s+)?"
_RENAME = re.compile(r"\s*(?:[-*+]\s*)?(FROM|TO):" + _EDIT_TARGET)
_REMOVAL = re.compile(r"\s*[-*+]" + _EDIT_TARGET)
_RENAME_LIKE = re.compile(r"\s*(?:[-*+]\s*)?(?i:from|to)\b")
_REMOVAL_LIKE = re.compile(r"\s*(?:[-*+]\s*)?`?###\s")
_LIST_ITEM = re.compile(r"^( *)(?:[-*+]|\d+[.)]) +")
_UNCHECKED = re.compile(r"\[ \](?:\s|$)")
_CODE_INDENT = 4
_MAPPING_KEY = re.compile(r"""(?:"[^"]+"|'[^']+'|[\w.-]+)\s*:(?:\s|$)""")
_PARAGRAPH_END = r"\n[ \t]*(?:\n|\Z|<!--|>|#{1,6}[ \t]|(?:[-*+]|[0-9]{1,9}[.)])[ \t])"
_ESCAPE_OR_CODE = rf"\\.|(`+)(?!`)(?:(?!{_PARAGRAPH_END}).)+?(?<!`)\1(?!`)|`+"
_CODE_OR_COMMENT = re.compile(_ESCAPE_OR_CODE + r"|(?P<comment><!--.*?(?:--!?>|\Z))", re.DOTALL)
# Inside a paragraph, <!--> and <!---> end immediately and an unfinished opener is visible text.
_INLINE_COMMENT = re.compile(_ESCAPE_OR_CODE + r"|(?P<comment><!--(?:-?>|.*?-->))|<!--.*\Z", re.DOTALL)
# Markdown: a comment that starts a line is raw HTML up to the end of the line that holds `-->`, or of the file.
# Versions disagree on whether another one with `--` is a comment, and a `|` in it could end a table cell.
_SAFE_SOFT_BREAK = r"""\n[ \t]*(?=[^\W\d_]|["'(\[]|-->)"""
_HIDDEN = re.compile(
    r"(?P<blank>\n[ \t]*(?=\n))|\\[^\n]"
    rf"|(?P<code>`+)(?!`)(?:[^\n]|{_SAFE_SOFT_BREAK})+?(?<!`)(?P=code)(?!`)"
    r"|^[ ]{0,3}(?P<block><!--)"
    rf"|(?P<inline><!--(?!-?>)(?:(?!--)[^|\n]|{_SAFE_SOFT_BREAK})*-->)|(?P<stray>`+|~{{3,}}|<!--)",
    re.MULTILINE,
)
_HTML_COMMENT = re.compile(r"<!--(?:-?>|.*?(?:--!?>|\Z))", re.DOTALL)
_MAYBE_INDENTED_CODE = re.compile(r"(?:[ \t>*+-]|[0-9]{1,9}[.)])*?(?:[ ]{4}|\t)")
_TABLE_LIKE = re.compile(r"\||\n[ \t]*:")
_HEADING_OR_COMMENT_START = re.compile(r"(?:[ \t>*+-]|[0-9]{1,9}[.)])*(?:#{1,6}[ \t]|<!--)")
_CODE = re.compile(r"\\.|(?P<run>`+)(?!`).+?(?<!`)(?P=run)(?!`)|(?P<stray>`+)")
_HTML_OPENER = re.compile(r"<[A-Za-z/!?]")
_WHOLE_COMMENT = re.compile(r"[ \t]*<!--[^<`]*-->[ \t]*")
_SCENARIO_FIX = "write `#### Scenario: <name>` with an ID and steps under a requirement"
_ID_LINE = re.compile(r"`([^`]*)`")
_TAKEN_NUMBER = re.compile(r"-(req|scn)-0*([1-9][0-9]{0,8})(?:~|$)", re.IGNORECASE | re.ASCII)
_SHALL = re.compile(r"\b(?:SHALL|MUST)\b")
_KEY_NAME = "(Needs|Override|Equivalent|Unmutable)"
# Without `re.ASCII`, `IGNORECASE` also matches U+017F, the long s, as `s`.
_DECORATED_KEY = re.compile(
    rf"[ \t]*(?:(?:[-*+]|[0-9]+\.)[ \t]+|(?:>|<!--)[ \t]*)*[*_]*{_KEY_NAME}[*_]*[ \t]*:", re.IGNORECASE | re.ASCII
)
# OpenSpec takes a `**Key**: value` line for metadata and leaves it out of the requirement text whose length it limits.
_KEY_LINE = re.compile(r"(Needs|Override|Equivalent|Unmutable|\*\*(?:Override|Equivalent|Unmutable)\*\*):(?: (\S.*))?")
_REPORT_IF_FENCED = re.compile(
    r"(?i:#{2,6}\s+\S|#\s+Requirements\b|###Requirement:|####Scenario:)"
    rf"|(?:{_RENAME.pattern}|{_REMOVAL.pattern}|{_KEY_LINE.pattern})$"
)
_OVERRIDE = re.compile(
    ID_ENTRY.pattern + r" (?P<kind>implemented|tested) at (?P<print>[0-9a-f]{12}),\s*(?P<reason>\S.*)"
)
_MARK = re.compile(ID_ENTRY.pattern + r" at (?P<print>[0-9a-f]{32}),\s*(?P<reason>\S.*)")
_UNMUTABLE = re.compile(ID_ENTRY.pattern + r" at (?P<print>[0-9a-f]{12}),\s*(?P<reason>\S.*)")
_NOT_A_REASON = re.compile(r"<reason>|<!--.*?(?:--!?>|$)|[\W_]", re.IGNORECASE)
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
GIT_TIMEOUT = 30
_SHA1_OR_SHA256 = re.compile(r"[0-9a-fA-F]{40}|[0-9a-fA-F]{64}")
_CHANGE_FILE_DEPTH = 3


class SpecsError(Exception):
    """The project or the selected change has no usable input."""


@dataclass(frozen=True)
class Block:
    """A requirement or scenario as OpenSpec sees it: its heading, and the ID on the line under it, if it has one."""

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
    declared: frozenset[str] = field(default=frozenset(), compare=False)


class _Heading(NamedTuple):
    level: int
    title: str
    number: int


class _Main(NamedTuple):
    bundles: tuple[Bundle, ...] = ()
    fence_error: Problem | None = None
    early_end: Problem | None = None
    first_after_end: str | None = None


@dataclass
class _File:
    path: str
    lines: tuple[Line, ...]
    fenced: frozenset[int]
    blanked: Sequence[str]
    shown: Sequence[str]
    project: str | None
    items: list[Item] = field(default_factory=list)
    misses: list[NearMiss] = field(default_factory=list)
    problems: list[Problem] = field(default_factory=list)
    openings: set[int] = field(default_factory=set)
    doubt_from: int = 0
    concealed: set[int] = field(default_factory=set)

    def problem(self, rule: Rule, number: int, subject: str, fix: str, name: str = "") -> None:
        self.problems.append(Problem(rule, self.path, number, subject, fix, name))

    def delta(self, number: int, subject: str, fix: str) -> None:
        self.problem("delta", number, subject, fix)

    def miss(self, number: int, text: str, fix: str) -> None:
        self.misses.append(NearMiss(self.path, number, text, fix))


def main_paths(root: Path) -> list[str]:
    """List main spec paths relative to the project, following the specs folder but no linked subfolders."""
    folder = root / "openspec/specs"
    if not folder.is_dir():
        return []
    return [f"openspec/specs/{path}" for path in _walk(folder) if path.endswith("/spec.md")]


def change_paths(root: Path, change: str) -> list[str]:
    """Enumerate the exact selected delta and task inputs afresh, without following links."""
    if not valid_change_name(change):
        raise SpecsError(f"invalid change name {change!r}: select one open change by name")
    parent = root / "openspec/changes"
    selected = parent / change
    folder = selected / "specs"
    if any(p.is_symlink() or not p.is_dir() for p in (parent.parent, parent, selected, folder)) or not any(
        p.name == change for p in parent.iterdir()
    ):
        raise SpecsError(f"cannot select change {change!r}: expected a visible directory at {folder.relative_to(root)}")
    paths = []
    for path in _walk(folder):
        source = folder / path
        if path == "spec.md":
            raise SpecsError(f"{source.relative_to(root)} has no capability: place the delta under specs/<capability>/")
        if source.is_symlink() or (path.endswith("/spec.md") and not source.is_file()):
            raise SpecsError(f"cannot read selected change input {source.relative_to(root)}: expected an unlinked file")
        if path.endswith("/spec.md"):
            paths.append(source.relative_to(root).as_posix())
    if not paths:
        raise SpecsError(f"change {change!r} has no specs/<capability>/spec.md")
    tasks = selected / "tasks.md"
    if tasks.is_symlink() or (tasks.exists() and not tasks.is_file()):
        raise SpecsError(f"cannot read selected change input {tasks.relative_to(root)}: expected an unlinked file")
    if tasks.is_file():
        paths.append(tasks.relative_to(root).as_posix())
    return paths


def read(root: Path, change: str | None = None) -> Specs:
    """Read main requirements and scenarios and optionally preview exactly one named change.

    Unlike this reader, OpenSpec 2.2.0 also takes a heading below the fourth level, directly under a requirement, as a
    scenario.

    Raises:
        SpecsError: no project, an invalid selection or a selected file without a delta operation.
        OSError: a folder or a file cannot be read.
    """
    selected = change_paths(root, change) if change is not None else []
    openspec = root / "openspec"
    mains = main_paths(root)
    paths = _walk(openspec) if openspec.is_dir() else []
    parts = {path: PurePosixPath(path).parts for path in paths}
    if not mains and not any(_is_open_change(part) for part in parts.values()):
        raise SpecsError(_NOTHING)
    texts = {path: _text(root / path) for path in (*mains, *selected)}
    main_tokens = [token for path in mains for token in _tokens(texts[path])]
    deltas = [path for path in selected if path.endswith("/spec.md")]
    active_tokens = [token for path in deltas for token in _tokens(texts[path], delta=True)]
    others = {
        path: _tokens(_text(openspec / path), delta=True)
        for path, part in parts.items()
        if part[0] == "changes"
        and part[-1] == "spec.md"
        and f"openspec/{path}" not in texts
        and not (openspec / path).is_symlink()
    }
    inventory = [token for tokens in others.values() for token in tokens]
    opened = [token for path, tokens in others.items() if _is_open_change(parts[path]) for token in tokens]
    known = (*main_tokens, *active_tokens, *opened)
    declared = frozenset(token for token in known if (each := ID_ENTRY.fullmatch(token)) and each[2] == "req")
    free = _next_free([*main_tokens, *active_tokens, *inventory])
    project = _project(main_tokens) or _project(active_tokens if change is not None else inventory)
    main = {path.removeprefix("openspec/specs/"): _read_file(path, texts[path], project) for path in mains}
    files = {
        path.removeprefix(f"openspec/changes/{change}/specs/"): _source(path, texts[path], project) for path in deltas
    }
    unfinished = any(_unfinished(texts[path]) for path in selected if path.endswith("/tasks.md"))
    found = _assemble(main, files, project, "main" if change is None else f"change:{change}", unfinished=unfinished)
    return replace(_suggest_ids(found, free), declared=declared)


def _assemble(
    sources: dict[str, _Main], files: dict[str, _File], project: str | None, scope: str, *, unfinished: bool
) -> Specs:
    main = {key: source.bundles for key, source in sources.items()}
    updates = {key: _apply(sources.get(key, _Main()), file) for key, file in files.items()}
    effective = main | {key: update.bundles for key, update in updates.items()}
    bundles = [bundle for key in sorted(effective) for bundle in effective[key]]
    affected = frozenset(i for update in updates.values() for i in update.affected)
    removed = frozenset(i for update in updates.values() for i in update.removed)
    invalid, retained = _check_owners(main, effective, files, removed)
    surviving_main = [bundle for bundle in bundles if bundle.block.path.startswith("openspec/specs/")]
    fences = tuple(source.fence_error for source in sources.values() if source.fence_error)
    return Specs(
        tuple(
            replace(item, retained=True) if item in retained else item for bundle in bundles for item in bundle.items
        ),
        tuple(bundle.block for bundle in bundles),
        tuple(miss for bundle in surviving_main for miss in bundle.near_misses)
        + tuple(miss for file in files.values() for miss in file.misses),
        fences
        + tuple(problem for bundle in surviving_main for problem in bundle.problems)
        + tuple(problem for file in files.values() for problem in file.problems),
        project,
        scope,
        affected,
        removed,
        unfinished,
        invalid or bool(fences) or any(file.problems or file.misses for file in files.values()),
    )


def _retains_id(bundle: Bundle, item: Item, original_title: str | None) -> bool:
    if original_title is None:
        return False
    return item.name == original_title or not any(
        sibling.id.key == item.id.key and sibling.name == original_title for sibling in bundle.items
    )


def _check_owners(
    main: dict[str, tuple[Bundle, ...]],
    effective: dict[str, tuple[Bundle, ...]],
    files: dict[str, _File],
    removed: frozenset[Id],
) -> tuple[bool, set[Item]]:
    # Each original holder can retain an ID when a change repairs duplicates in main.
    owners = {(key, b.block.line, i.id.key): i.name for key, bundles in main.items() for b in bundles for i in b.items}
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
                original = owners.get((key, bundle.origin_line, number)) if bundle.origin_line is not None else None
                if _retains_id(bundle, item, original):
                    retained.add(item)
                if active[number] > 1 or item.id.project != file.project:
                    invalid = True
                elif number in retired and item not in retained:
                    fix = "keep this ID with its original requirement and use a new number here"
                    file.delta(bundle.id_line(item), str(item.id), fix)
    return invalid, retained


def _check_section_end(main: _Main, file: _File, bundles: Sequence[Bundle]) -> None:
    if main.early_end and not main.bundles and bundles:
        file.problems.append(main.early_end)
    if main.early_end and main.first_after_end and main.bundles:
        last_main = main.bundles[-1].block
        if not any((b.block.path, b.block.line) == (last_main.path, last_main.line) for b in bundles):
            fix = (
                f"move `{main.first_after_end}` into Requirements before editing `{last_main.name}` so it is checked"
                " before archive"
            )
            file.problems.append(replace(main.early_end, fix=fix))
    for bundle in bundles[:-1]:
        block = bundle.block
        early_end = main.early_end if block.path != file.path else None
        if early_end and early_end.line <= block.line + bundle.raw.count("\n"):
            file.problems.append(early_end)


def _apply(main: _Main, file: _File) -> changes.Resolved:
    edits = _delta(file)
    if not edits and not file.problems:
        raise SpecsError(f"{file.path} has no delta operations: add, modify, remove or rename a requirement")
    update = changes.resolve(main.bundles, edits)
    _check_section_end(main, file, update.bundles)
    file.problems.extend(update.problems)
    restore_fix_lines = {p.line for p in update.problems if p.name}
    retained = {b.block.line for b in update.bundles if b.block.path == file.path}
    for edit in edits:
        if edit.bundle is None or (not update.problems and edit.line not in retained):
            continue
        file.misses.extend(m for m in edit.bundle.near_misses if m.line not in restore_fix_lines)
        file.problems.extend(p for p in edit.bundle.problems if p.rule != "no-id" or p.line not in restore_fix_lines)
    return update


def head(root: Path) -> str | None:
    """Return the commit id of `HEAD` in the repository that holds root, or None outside Git or when Git fails."""
    out = _git(root, ["rev-parse", "--verify", "HEAD"])
    if out is None:
        return None
    answer = out.decode(errors="replace").strip()
    return answer if _SHA1_OR_SHA256.fullmatch(answer) else None


def items_at(root: Path, pairs: Sequence[tuple[str, str]]) -> tuple[tuple[Item, ...] | None, ...]:
    """Return the items of each pair of commit and spec path, in the order of the pairs, from one `git cat-file`.

    The path is relative to root, as the `path` of an item is. A pair gives None when Git has no such file, the commit
    is not 40 or 64 hex digits, or the path has a line break, which the batch could not tell from two names. Every pair
    gives None in a folder without Git, after a failed command and after a timeout. With no pair to ask, no process
    starts.
    """
    asked = [
        (at, f"{commit}:./{path}")
        for at, (commit, path) in enumerate(pairs)
        if _SHA1_OR_SHA256.fullmatch(commit) and _spec_path(path) is not None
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
    parts = path.split("/")
    if any(char in path for char in "\r\n\x00") or any(not part or part.startswith(".") for part in parts):
        return None
    match parts:
        case ["openspec", "specs", _, *_, "spec.md"]:
            return "main", path.removeprefix("openspec/specs/")
        case ["openspec", "changes", name, "specs", _, *_, "spec.md"] if valid_change_name(name):
            return f"change:{name}", path.removeprefix(f"openspec/changes/{name}/specs/")
    return None


def history_paths(path: str, scope: str) -> tuple[str, ...]:
    """Derive prior bodies only from the current capability and the requested scope, one that `read` accepted."""
    parsed = _spec_path(path)
    if parsed is None or parsed[0] not in {"main", scope}:
        return ()
    if scope == "main":
        return (path,)
    tail = parsed[1]
    return f"openspec/specs/{tail}", f"openspec/changes/{scope.removeprefix('change:')}/specs/{tail}"


def _blobs(root: Path, names: Sequence[str]) -> list[bytes | None]:
    """Git answers `<oid> <type> <size>`, the object's bytes and a newline, or `<name> missing`."""
    nothing: list[bytes | None] = [None] * len(names)
    if not names:
        return nothing
    # a folder name that is not UTF-8 reaches here as surrogates, which `surrogateescape` turns back into its bytes
    batch = "".join(f"{name}\n" for name in names).encode(errors="surrogateescape")
    out = _git(root, ["cat-file", "--batch"], batch)
    if out is None:
        return nothing
    found: list[bytes | None] = []
    answers = BytesIO(out)
    for _ in names:
        line = answers.readline()
        if not line.endswith(b"\n"):
            return nothing
        answer = line.removesuffix(b"\n").split(b" ")
        if len(answer) == 3 and answer[2].isdigit():  # noqa: PLR2004
            data = answers.read(int(answer[2]))
            if answers.read(1) != b"\n":
                return nothing
            found.append(data if answer[1] == b"blob" else None)
        else:
            found.append(None)
    return found


def _git(root: Path, args: Sequence[str], data: bytes = b"") -> bytes | None:
    # A Git hook hands down `GIT_DIR` and the like, which would point Git at another repository.
    env = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
    try:
        done = subprocess.run(  # noqa: S603
            ["git", *args],  # noqa: S607
            cwd=root,
            env=env,
            input=data,
            capture_output=True,
            timeout=GIT_TIMEOUT,
            check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout


def _walk(folder: Path) -> list[str]:
    return adapters.walk(folder, lambda each: each.name.startswith("."))


def _is_open_change(part: Sequence[str]) -> bool:
    return len(part) >= _CHANGE_FILE_DEPTH and part[0] == "changes" and part[1] != "archive"


def _text(file: Path) -> str:
    # A lone carriage return stays: OpenSpec ends a line there, but Git counts lines by newlines alone.
    if file.exists() and not file.is_file():  # reading a pipe or a socket can block
        return ""
    return _decode(file.read_bytes())


def _decode(data: bytes) -> str:
    return data.decode("utf-8-sig", errors="replace").replace("\r\n", "\n")


def _tokens(text: str, *, delta: bool = False) -> list[str]:
    lines = split_lines(text)
    fenced, *_ = _fenced(lines, delta=delta)
    found = (_ID_LINE.fullmatch(line.text.strip()) for line in lines if line.number not in fenced)
    return [each.group(1) for each in found if each]


def _next_free(tokens: Sequence[str]) -> dict[str, int]:
    taken = [(each[1].lower(), int(each[2])) for token in tokens if (each := _TAKEN_NUMBER.search(token))]
    return {kind: max((number for found, number in taken if found == kind), default=0) + 1 for kind in KINDS}


def _project(tokens: Sequence[str]) -> str | None:
    common = Counter(each[1] for token in tokens if (each := ID_ENTRY.fullmatch(token))).most_common()
    return common[0][0] if common else None


def _fenced(lines: Sequence[Line], *, delta: bool) -> tuple[frozenset[int], int | None, int, set[int]]:
    start = _frontmatter(lines) if delta else 0
    fenced = set(range(1, start + 1))
    openings: set[int] = set()
    opener: re.Match[str] | None = None
    open_since = error_fence = None
    doubt_from = len(lines) + 1
    for line in lines[start:]:
        text = line.text.expandtabs(_CODE_INDENT)  # Markdown compares columns
        marker = _FENCE.fullmatch(text)
        if opener is not None:
            fenced.add(line.number)
            if _could_end_list_item(text, opener.start(1)):
                doubt_from = min(doubt_from, line.number)
            if marker and marker.group(1).startswith(opener.group(1)):
                if not marker.group(2).strip():
                    if marker.start(1) != opener.start(1):
                        doubt_from = min(doubt_from, line.number)
                    opener = open_since = None
                elif _opens(marker):
                    error_fence = error_fence or open_since
        elif marker and _opens(marker):
            fenced.add(line.number)
            openings.add(line.number)
            opener, open_since = marker, line.number
        elif (listed := _LIST_FENCE.fullmatch(text)) and _opens(listed):
            error_fence = error_fence or line.number
    return frozenset(fenced), error_fence or open_since, doubt_from, openings


def _literal_lines(lines: Sequence[Line]) -> dict[int, str]:
    """Map the starts of Git lines to CommonMark's literal blocks, without parsing inline text or rendering."""
    numbers = {}
    row = 0
    for line in lines:
        numbers[row] = line.number
        row += 1 + line.text.removesuffix("\r").count("\r")  # Markdown also ends a line at a lone carriage return
    text = "\n".join(line.text for line in lines)
    literal: dict[int, str] = {}
    for token in MarkdownIt("commonmark").disable("inline").parse(text):
        if not token.map:
            continue
        if token.type in {"html_block", "fence", "code_block"}:
            literal.update((numbers[i], token.type) for i in range(*token.map) if i in numbers)
        # Read comments in their own block. An opener inside code cannot hide a decision outside it.
        if token.type in {"html_block", "inline"} and "<!--" in token.content:
            blanked = _blank_comments(token.content, _HTML_COMMENT if token.type == "html_block" else _INLINE_COMMENT)
            for i, raw in enumerate(token.content.split("\n")):
                key = _DECORATED_KEY.match(raw)
                row = token.map[0] + i
                if row in numbers and key and key[1].lower() != "needs" and not _DECORATED_KEY.match(blanked[i]):
                    literal[numbers[row]] = "comment"
    return literal


def _fence_subject(line: Line) -> str:
    return "".join(c if c.isprintable() else ascii(c)[1:-1] for c in line.text.strip())


def _check_fences(file: _File, *, delta: bool) -> None:
    """Check the canonical entries and any malformed lines recognized in their actual section."""
    if not file.openings:
        return
    candidates = [
        line
        for line in file.lines[min(file.openings) :]
        if line.number in file.fenced and (line.number in file.concealed or _REPORT_IF_FENCED.match(line.text))
    ]
    if not candidates:
        return
    start = _frontmatter(file.lines) if delta else 0
    literal = _literal_lines(file.lines[start:])
    loose = (line for line in candidates if line.number >= file.doubt_from)
    if hidden := next((line for line in loose if literal.get(line.number) != "comment"), None):
        fix = _LOOSE_FENCE_FIX.format(file.doubt_from)
        file.problem("loose-fence", hidden.number, _fence_subject(hidden), fix)
        return
    hidden = next((line for line in candidates if line.number not in literal), None)
    if hidden is None:
        return
    marker = max(number for number in file.openings if number < hidden.number)
    if literal.get(marker) == "html_block":
        fix = f"move the fence marker on line {marker} outside the HTML block or comment"
    elif file.lines[marker - 1].text.lstrip(" \t")[0].isspace():
        fix = f"use only spaces or tabs before the fence marker on line {marker}"
    else:
        fix = f"start a separate code block on line {marker} with at most three leading spaces"
    file.problem("ambiguous-fence", hidden.number, _fence_subject(hidden), fix)


def _could_end_list_item(line: str, indent: int) -> bool:
    return bool(line.strip()) and len(line) - len(line.lstrip()) < indent


def _opens(marker: re.Match[str]) -> bool:
    # Markdown: a backtick fence's info string holds no backtick.
    return not (marker.group(1).startswith("`") and "`" in marker.group(2))


def _frontmatter(lines: Sequence[Line]) -> int:
    """Follow OpenSpec's mapping and heading tests, which tell leading metadata from a thematic break."""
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


def _blanked_lines(lines: Sequence[Line], masked: frozenset[int]) -> list[str]:
    text = "\n".join("" if line.number in masked else line.text for line in lines)
    return _blank_comments(text)


def _blank_comments(text: str, pattern: re.Pattern[str] = _CODE_OR_COMMENT) -> list[str]:
    def blank(match: re.Match[str]) -> str:
        if pattern is _HTML_COMMENT or match["comment"]:
            return re.sub(r"[^\n]", " ", match[0])
        return match[0]

    return pattern.sub(blank, text).split("\n")


def _shown_lines(lines: Sequence[Line], masked: frozenset[int]) -> list[str]:
    raw = "\n".join(line.text for line in lines)
    if "<!--" not in raw or "\r" in raw:  # Markdown ends a line at a carriage return too
        return [line.text for line in lines]
    text = "\n".join(" " * len(line.text) if line.number in masked else line.text for line in lines)
    pieces: list[str] = []
    at = copied_to = paragraph_start = 0
    doubtful = False
    while found := _HIDDEN.search(text, at):
        start, at = found.span()
        if found["blank"]:
            paragraph_start, doubtful = at, False
        elif found["stray"]:
            doubtful = True
        elif found["block"]:
            start = found.start("block")
            # `<!-->` is a whole comment, and Markdown sees no fence inside one.
            closer = raw.find("-->", start + 2)
            end = _line_end(raw, closer) if closer >= 0 else len(raw)
            indent = start - found.start()
            if any(_could_end_list_item(line, indent) for line in raw[start:end].split("\n")[1:]):
                paragraph_start, doubtful = start, True
                continue
            pieces += [raw[copied_to:start], _HTML_COMMENT.sub(lambda m: "\n" * m[0].count("\n"), raw[start:end])]
            copied_to = paragraph_start = at = end
            doubtful = False
            closes_inside_fence = raw[:at].count("\n") + 1 in masked
            if closes_inside_fence:
                break
        elif found["inline"] or (found["code"] and re.search(r"[\n|]", found[0])):
            below = text[at : _line_end(text, _line_end(text, at) + 1)]
            doubtful = doubtful or _in_doubt(text[paragraph_start:start], found[0], below)
            if found["inline"] and not doubtful:
                pieces += [raw[copied_to:start], "\n" * found[0].count("\n")]
                copied_to = at
    shown = "".join([*pieces, raw[copied_to:]]).split("\n")
    return [now if now == line.text else now.rstrip() for now, line in zip(shown, lines, strict=True)]


def _line_end(text: str, at: int) -> int:
    end = text.find("\n", at)
    return end if end >= 0 else len(text)


def _in_doubt(before: str, token: str, after: str) -> bool:
    line = before[before.rfind("\n") + 1 :]
    if _MAYBE_INDENTED_CODE.match(line):
        return True
    table = bool(_TABLE_LIKE.search(before + after))
    return ("\n" in token and (table or bool(_HEADING_OR_COMMENT_START.match(line + token)))) or (
        "|" in token and table
    )


def _obscured(file: _File, number: int) -> str:
    # Markdown: what else can hide a line starts at a `[` and ends at a blank line.
    open_backtick = bracket = False
    for line in file.lines[: number - 1]:
        for text in line.text.removesuffix("\r").split("\r"):  # Markdown ends a line there too
            if not text.strip(" \t"):
                open_backtick = bracket = False
                continue
            outside_code = text if open_backtick else _CODE.sub(lambda m: "`" if m["stray"] else " ", text)
            if _HTML_OPENER.search(outside_code) and not _WHOLE_COMMENT.fullmatch(text):
                return (
                    f"line {line.number} could hide it from a reader: move it above that line, or there write each `<`"
                    " in a code span and each comment alone, both closed on the same line"
                )
            open_backtick = open_backtick or "`" in outside_code
            bracket = bracket or "[" in outside_code
    return "put a blank line above it, since the `[` before it could hide it from a reader" if bracket else ""


def _unfinished(text: str) -> bool:
    lines = split_lines(text)
    masked, *_ = _fenced(lines, delta=True)
    code_column = _CODE_INDENT
    for line in _blanked_lines(lines, masked):
        if not line.strip():
            continue
        body = line.expandtabs(_CODE_INDENT)
        item = _LIST_ITEM.match(body)
        if item and len(item[1]) < code_column:
            if _UNCHECKED.match(body, item.end()):
                return True
            code_column = item.end() + _CODE_INDENT
        elif not body.startswith(" "):
            code_column = _CODE_INDENT
    return False


def _source(path: str, text: str, project: str | None, *, delta: bool = True) -> _File:
    lines = split_lines(text)
    fenced, error_fence, doubt_from, openings = _fenced(lines, delta=delta)
    doubted = lines[doubt_from - 1 :]
    shown = _shown_lines(lines, fenced.union(line.number for line in doubted))
    file = _File(path, lines, fenced, _blanked_lines(lines, fenced), shown, project)
    if error_fence is not None:
        text = lines[error_fence - 1].text
        rule: Rule
        rule, fix = ("open-fence", _FENCE_FIX) if _FENCE.fullmatch(text) else ("list-fence", _LIST_FENCE_FIX)
        file.problem(rule, error_fence, text.strip(), fix)
    else:
        file.openings = openings
        file.doubt_from = doubt_from
    return file


def _heads(file: _File, *, delta: bool = False) -> list[_Heading]:
    heads = []
    for line in file.lines:
        if line.number in file.fenced:
            continue
        unspaced = line.text.lower().startswith(("###requirement:", "####scenario:"))
        if delta and unspaced:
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
    heads = _heads(file)
    section = next((index for index, head in enumerate(heads) if head.title.lower() == "requirements"), None)
    children = _children(heads, section) if section is not None else []
    bundles = tuple(_bundle(file, heads, index) for index in children)
    _check_fences(file, delta=False)
    fence_error = next(iter(file.problems), None)
    if section is None:
        return _Main((), fence_error)
    # Archive appends before the next H2, but an H1 already ends the section for the reader.
    following = iter(heads[section + 1 :])
    end = next((h for h in following if h.level <= _SECTION_LEVEL), None)
    if end is None:
        return _Main(bundles, fence_error)
    if end.level == 1:
        fix = "use a level-two heading so additions stay inside the Requirements section after archive"
        early_end = Problem("delta", path, end.number, end.title, fix)
        for head in following:
            if head.level == _SECTION_LEVEL:
                break
            if match := _REQUIREMENT.fullmatch(file.lines[head.number - 1].text):
                return _Main(bundles, fence_error, early_end, _trim(match[1]))
        return _Main(bundles, fence_error, early_end)
    return _Main(bundles, fence_error)


def _bundle(file: _File, heads: Sequence[_Heading], index: int) -> Bundle:
    local = _File(file.path, file.lines, file.fenced, file.blanked, file.shown, file.project, concealed=file.concealed)
    block = _requirement(local, heads, index)
    # Archive includes a trailing H1 in the raw block a replacement removes.
    stop = next((h.number - 1 for h in heads[index + 1 :] if 1 < h.level <= heads[index].level), None)
    raw = "\n".join(line.text for line in file.lines[block.line - 1 : stop])
    return Bundle(block, tuple(local.items), raw, tuple(local.misses), tuple(local.problems))


def _delta(file: _File) -> list[Edit]:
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
            section = file.lines[heads[start].number : end]
            rename = title == "renamed requirements"
            entry = _RENAME_LIKE if rename else _REMOVAL_LIKE
            file.concealed.update(
                line.number for line in section if line.number in file.fenced and entry.match(line.text)
            )
            lines = [line for line in section if line.number not in file.fenced]
            edits.extend(_renames(file, lines) if rename else _removals(file, lines))
        elif title.startswith("scenario:"):
            file.delta(heads[start].number, heads[start].title, _SCENARIO_FIX)
        elif re.search(r"\brequirements?$", title):
            fix = f"replace `{heads[start].title}` with ADDED, MODIFIED, REMOVED or RENAMED Requirements"
            orphans.extend(
                Problem("delta", file.path, h.number, _trim(match[1]), fix)
                for h in heads[start + 1 : stop]
                if h.level == _REQUIREMENT_LEVEL and (match := _REQUIREMENT.fullmatch(file.blanked[h.number - 1]))
            )
    _check_fences(file, delta=True)
    if edits:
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
            file.delta(head.number, head.title, fix)
        elif head.level == 1 and edits:
            fix = "move the top-level heading above the delta sections or fence it as an example"
            file.delta(head.number, head.title, fix)
        elif head.level == _SCENARIO_LEVEL or re.match(r"(?i:scenario)\b", head.title):
            if head.number not in filled:
                file.delta(head.number, head.title, _SCENARIO_FIX)
    return edits


def _removals(file: _File, lines: Sequence[Line]) -> list[Edit]:
    edits = []
    for line in lines:
        if match := _REQUIREMENT.fullmatch(line.text) or _REMOVAL.fullmatch(line.text):
            edits.append(Edit("remove", _trim(match[1]), file.path, line.number))
        elif _REMOVAL_LIKE.match(line.text):
            fix = "remove a requirement by its `### Requirement: <name>` heading"
            file.delta(line.number, line.text.strip(), fix)
    return edits


def _renames(file: _File, lines: Sequence[Line]) -> list[Edit]:
    pending: Line | None = None
    edits = []
    fix = "pair FROM: and TO: in this section, each naming a `### Requirement: <name>` heading"
    for line in lines:
        match = _RENAME.fullmatch(line.text)
        if not match:
            if _RENAME_LIKE.match(line.text):
                file.delta(line.number, line.text.strip(), fix)
            continue
        name = _trim(match[2])
        if match[1] == "FROM":
            if pending:
                file.delta(pending.number, pending.text, fix)
            pending = Line(line.number, name)
        elif pending:
            edits.append(Edit("rename", pending.text, file.path, pending.number, to=name, to_line=line.number))
            pending = None
        else:
            file.delta(line.number, name, fix)
    if pending:
        file.delta(pending.number, pending.text, fix)
    return edits


def _children(heads: Sequence[_Heading], parent: int) -> list[int]:
    level = heads[parent].level
    found: list[int] = []
    for index in range(parent + 1, len(heads)):
        if heads[index].level <= level:
            break
        if not found or heads[index].level <= heads[found[-1]].level:
            found.append(index)
    return found


def _body(file: _File, heads: Sequence[_Heading], index: int) -> Sequence[Line]:
    """As OpenSpec reads a body: up to the next heading of the fourth level or above."""
    end = next((head.number - 1 for head in heads[index + 1 :] if head.level <= _SCENARIO_LEVEL), None)
    return file.lines[heads[index].number : end]


def _has_scenario(file: _File, heads: Sequence[_Heading], index: int) -> bool:
    body = _body(file, heads, index)
    if file.path.startswith("openspec/specs/"):
        return any(line.text.strip() for line in body)
    return bool(_SCENARIO.fullmatch(heads[index].title)) and any(
        line.number not in file.fenced and line.text.strip() and _token(file, line) is None for line in body
    )


def _requirement(file: _File, heads: Sequence[_Heading], index: int) -> Block:
    head = heads[index]
    name = _REQUIREMENT_PREFIX.sub("", head.title)
    found, rest = _identify(file, "req", head, _body(file, heads, index), name)
    needs, overrides, marks, kept = _keys(file, found, rest)
    shall = any(
        _SHALL.search(file.blanked[line.number - 1]) and _SHALL.search(file.shown[line.number - 1]) for line in kept
    )
    scenarios = [
        child
        for child in _children(heads, index)
        if heads[child].level == _SCENARIO_LEVEL and _has_scenario(file, heads, child)
    ]
    subject, beside = named(found, name)
    if not shall:
        commented = any(_SHALL.search(line.text) for line in kept if line.number not in file.fenced)
        fix = _NO_STATEMENT_FIX + (" outside any HTML comment" if commented else "")
        file.problem("no-statement", head.number, subject, fix, beside)
    if not scenarios:
        file.problem("no-scenario", head.number, subject, _NO_SCENARIO_FIX, beside)
    before_scenario_items = len(file.items)
    blocks = tuple(_scenario(file, heads, child, has_statement=shall) for child in scenarios)
    if found is not None:
        steps = tuple(block.steps for block in blocks)
        shown_steps = tuple(block.shown_steps for block in blocks)
        scenario_ids = tuple(str(block.id) if block.id else "" for block in blocks)
        file.items.insert(
            before_scenario_items,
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


def _scenario(file: _File, heads: Sequence[_Heading], index: int, *, has_statement: bool) -> Block:
    head = heads[index]
    name = _SCENARIO_PREFIX.sub("", head.title)
    found, rest = _identify(file, "scn", head, _body(file, heads, index), name)
    for line in rest:
        if _key_match(file, line):
            file.miss(line.number, line.text.rstrip(), _MISPLACED_FIX)
    if found is not None:
        file.items.append(Item(found, file.path, head.number, name=name))
    steps = tuple(line.text for line in rest if line.text.strip())
    shown = tuple(text for text in _shown(file, rest) if text.strip())
    if has_statement and steps and not shown:
        subject, beside = named(found, name)
        file.problem("hidden-steps", head.number, subject, _HIDDEN_STEPS_FIX, beside)
    return Block("scn", name, file.path, head.number, found, steps=steps, shown_steps=shown)


def _shown(file: _File, lines: Sequence[Line]) -> list[str]:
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
    first = next((line for line in body if line.text.strip()), None)
    token = _token(file, first) if first is not None else None
    if first is None or token is None:
        file.problem("no-id", head.number, name, _move_id_fix(file, kind, body))
        return None, body
    rest = body[body.index(first) + 1 :]
    strict = ID_ENTRY.fullmatch(token)
    if strict and (found := to_id(strict)).kind == kind:
        return found, rest
    file.miss(first.number, token, _KIND_FIX if strict else id_fix(token))
    return None, rest


def _token(file: _File, line: Line) -> str | None:
    found = None if line.number in file.fenced else _ID_LINE.fullmatch(line.text.strip())
    return found.group(1) if found and has_marks(found.group(1)) else None


def _move_id_fix(file: _File, kind: str, body: Sequence[Line]) -> str:
    for line in body:
        token = _token(file, line)
        if token and (found := ID_ENTRY.fullmatch(token)) and to_id(found).kind == kind:
            return f"move `{token}` up to the first line under the heading"
    return ""


def _suggest_ids(found: Specs, free: dict[str, int]) -> Specs:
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
    key = _DECORATED_KEY.match(line.text)
    if key and line.number in file.fenced:
        # Commented decisions are inert. A commented Needs line would hide a test obligation.
        if key[1].lower() == "needs" or "<!--" not in key[0]:
            file.concealed.add(line.number)
        return None
    if key and key.group(1).lower() != "needs":
        return key if _DECORATED_KEY.match(file.blanked[line.number - 1]) else None
    return key


def _keys(
    file: _File, owner: Id | None, rest: Sequence[Line]
) -> tuple[tuple[str, ...] | None, tuple[Override, ...], tuple[Mark, ...], list[Line]]:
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
    text = line.text.rstrip()
    hidden_needs = not _DECORATED_KEY.match(file.blanked[line.number - 1])
    exact = _KEY_LINE.fullmatch(text)
    if hidden_needs or exact is None:
        name = key.group(1).capitalize()
        fix = _KEY_FIX.format(name, "") if name == "Needs" else _KEY_FIX.format(f"**{name}**: ` or `{name}", "other ")
        file.miss(line.number, text, _HIDDEN_NEEDS_FIX if hidden_needs else fix)
        return None
    name, value = exact.group(1).replace("*", ""), exact.group(2) or ""
    if name == "Needs":
        types = _needs(value)
        if types is None:
            file.miss(line.number, text, _NEEDS_FIX)
        return types
    if owner is None:
        return None
    if fix := _obscured(file, line.number):
        file.miss(line.number, text, fix)
        return None
    return _claim(file, owner, line.number, name, value or text)


def _needs(value: str) -> tuple[str, ...] | None:
    entries = value.split(", ")
    return tuple(entries) if all(entry in TYPES for entry in entries) else None


def _claim(file: _File, owner: Id, number: int, name: str, value: str) -> Override | Mark | None:
    pattern, fix = {
        "Override": (_OVERRIDE, _OVERRIDE_FIX),
        "Equivalent": (_MARK, _MARK_FIX),
        "Unmutable": (_UNMUTABLE, _UNMUTABLE_FIX),
    }[name]
    parsed = pattern.fullmatch(value)
    if parsed and (name == "Override" or _NOT_A_REASON.sub("", parsed["reason"])):
        target = to_id(parsed)
        fix = _misplaced(file, owner, target, "override" if name == "Override" else "mark")
        if not fix:
            fingerprint, reason = parsed["print"], parsed["reason"].strip()
            if name == "Override":
                return Override(target, parsed["kind"], fingerprint, reason, file.path, number)
            return Mark(target, fingerprint, reason, file.path, number, unmutable=name == "Unmutable")
    file.miss(number, value, fix)
    return None


def _misplaced(file: _File, owner: Id, target: Id, what: str) -> str:
    if (target.project, target.key) == (owner.project, owner.key):
        return ""
    fixed = owner.of(file.project)
    if (target.project, target.key) == (fixed.project, fixed.key):
        return f"the item it sits under, `{owner}`, has another project name: write `{fixed}` there"
    return f"name the item the {what} sits under, `{fixed}`, or move it under `{target}`"


def _statement(texts: list[str]) -> str:
    while texts and not texts[0].strip():
        texts.pop(0)
    while texts and not texts[-1].strip():
        texts.pop()
    return "\n".join(texts)
