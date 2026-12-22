"""Apply a single change's edits to one capability without reading or writing files."""

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Literal

from earnest.index import Id, Item, NearMiss, Problem


if TYPE_CHECKING:
    from earnest.specs import Block


_ORDER = ("rename", "remove", "modify", "add")
# OpenSpec reads plain headings in main but archive addresses only requirement headers.
_ARCHIVE_HEADING = re.compile(r"###\s*Requirement:\s*.+", re.IGNORECASE)


@dataclass(frozen=True)
class Bundle:
    """One requirement with its scenarios, original source text and diagnostics."""

    block: "Block"
    items: tuple[Item, ...]
    raw: str
    near_misses: tuple[NearMiss, ...] = ()
    problems: tuple[Problem, ...] = ()
    origin_line: int | None = None  # The main heading a replacement belongs to, even when it had no ID.

    def id_line(self, block: "Block | Item") -> int:
        """Locate the first nonblank ID line under a heading, or the heading if the ID is absent."""
        if block.id is None and any(p.rule == "no-id" and p.line == block.line for p in self.problems):
            return block.line
        offset = block.line - self.block.line + 1
        body = self.raw.split("\n")[offset:]
        return next((n for n, text in enumerate(body, block.line + 1) if text.strip()), block.line)


@dataclass(frozen=True)
class Edit:
    """One operation at its heading or directive, with the destination of a rename or a whole body."""

    kind: Literal["rename", "remove", "modify", "add"]
    name: str
    path: str
    line: int
    bundle: Bundle | None = None
    to: str | None = None
    to_line: int | None = None

    def problem(self, fix: str, *, destination: bool = False) -> Problem:
        """Locate a conflict at the exact directive that caused it."""
        if destination and self.to:
            return Problem("delta", self.path, self.to_line or self.line, self.to, fix)
        return Problem("delta", self.path, self.line, self.name, fix)


@dataclass(frozen=True)
class Resolved:
    """Effective requirements in spec order, link eligibility and errors introduced by the edits."""

    bundles: tuple[Bundle, ...]
    affected: frozenset[Id]
    removed: frozenset[Id]
    problems: tuple[Problem, ...]


def _fold(name: str) -> str:
    """Fold only for detecting collisions. An edit's target must match exactly."""
    return " ".join(name.lower().split())


def _ordered(edits: Sequence[Edit], problems: list[Problem]) -> Iterator[Edit]:
    """Apply each operation in file order within its phase, locating conflicts at the later directive."""
    sources: dict[str, str] = {}
    destinations: set[str] = set()
    changed: set[str] = set()
    for edit in sorted(edits, key=lambda e: _ORDER.index(e.kind)):
        name = edit.name
        if edit.kind == "rename":
            if not edit.to:
                problems.append(edit.problem("pair FROM with a TO heading in the same section"))
            elif name in sources:
                problems.append(edit.problem("duplicate FROM heading, keep one rename for this requirement"))
            elif edit.to in destinations:
                problems.append(edit.problem("duplicate TO heading, choose a distinct name", destination=True))
            else:
                sources[name] = edit.to
                destinations.add(edit.to)
                yield edit
        elif name in changed:
            problems.append(edit.problem("duplicate or conflicting edit, use one removal, modification or addition"))
        elif edit.kind == "remove" and any(_fold(name) == _fold(source) for source in sources):
            problems.append(edit.problem("the source of a rename cannot also be removed, choose one operation"))
        elif edit.kind == "modify" and name in sources:
            problems.append(edit.problem(f"modify the renamed requirement under its new heading `{sources[name]}`"))
        elif edit.kind == "add" and name in destinations:
            problems.append(edit.problem("this name is a rename destination, choose another heading for the addition"))
        else:
            changed.add(name)
            yield edit


def _rename(bundle: Bundle, name: str) -> Bundle:
    """Change only the heading, retaining the original position, body locations and overrides."""
    items = tuple(replace(item, name=name) if item.id.kind == "req" else item for item in bundle.items)
    _, newline, body = bundle.raw.partition("\n")
    raw = f"### Requirement: {name}{newline}{body}"
    subject, beside = (str(bundle.block.id), name) if bundle.block.id else (name, "")
    problems = tuple(
        replace(p, subject=subject, name=beside) if p.line == bundle.block.line else p for p in bundle.problems
    )
    return replace(bundle, block=replace(bundle.block, name=name), items=items, raw=raw, problems=problems)


def _identity(old: Bundle, new: Bundle) -> Iterator[Problem]:
    """A surviving title must keep its own ID even if two IDs were swapped."""
    titles = {s.name: s.id for s in old.block.scenarios}
    for block in (new.block, *new.block.scenarios):
        original = old.block.id if block.kind == "req" else titles.get(block.name)
        if original is not None and block.id != original:
            fix = f"restore the original ID `{original}` on the first line under the heading"
            yield Problem("delta", block.path, new.id_line(block), str(original), fix, block.name)


def _collision(active: Sequence[Bundle], name: str, source: int | None = None) -> str | None:
    folded = _fold(name)
    return next((b.block.name for i, b in enumerate(active) if i != source and _fold(b.block.name) == folded), None)


def _target_problem(active: Sequence[Bundle], edit: Edit, matches: Sequence[int]) -> Problem | None:
    if len(matches) > 1:
        return edit.problem("ambiguous target, give each main requirement a distinct heading")
    if edit.kind != "add" and not matches:
        close = _collision(active, edit.name)
        hint = f"match `{close}` exactly" if close else "use an existing heading in this capability"
        return edit.problem(f"target not found, {hint}")
    if matches:
        # Archive includes a following plain heading in the body it removes, replaces or compares with an addition.
        # A rename changes only the heading.
        start = matches[0]
        stop = start + (1 if edit.kind == "rename" else 2)
        for bundle in active[start:stop]:
            if not _ARCHIVE_HEADING.fullmatch(bundle.raw.partition("\n")[0]):
                block = bundle.block
                return edit.problem(
                    f"OpenSpec cannot address `{block.name}` as a separate requirement. "
                    f"Write `### Requirement: {block.name}` at {block.path}:{block.line}"
                )
    if edit.kind == "rename" and edit.to:
        other = _collision(active, edit.to, matches[0])
        if other or edit.to == edit.name:
            return edit.problem(f"`{other or edit.name}` already exists, choose a distinct name", destination=True)
    if edit.kind == "add" and not matches and (other := _collision(active, edit.name)):
        return edit.problem(f"`{other}` already exists, choose a distinct heading for the addition")
    return None


def resolve(main: Sequence[Bundle], edits: Sequence[Edit]) -> Resolved:
    """Preview one capability. Only real body edits affect links, and removal retires the whole block."""
    active = list(main)
    affected: set[Id] = set()
    removed: set[Id] = set()
    problems: list[Problem] = []
    for edit in _ordered(edits, problems):
        matches = [i for i, bundle in enumerate(active) if bundle.block.name == edit.name]
        if issue := _target_problem(active, edit, matches):
            problems.append(issue)
            continue
        if edit.kind == "rename" and edit.to:
            active[matches[0]] = _rename(active[matches[0]], edit.to)
        elif edit.kind == "remove":
            removed.update(item.id for item in active.pop(matches[0]).items)
        elif edit.bundle is None:
            problems.append(edit.problem("supply the complete requirement and its scenarios"))
        elif not matches:
            active.append(edit.bundle)
            affected.update(item.id for item in edit.bundle.items)
        else:
            old = active[matches[0]]
            if old.raw.strip() == edit.bundle.raw.strip():
                continue
            if edit.kind == "add":
                problems.append(edit.problem("heading already exists, use MODIFIED or choose another name"))
                continue
            if conflicts := list(_identity(old, edit.bundle)):
                problems.extend(conflicts)
                continue  # An invalid replacement cannot retire the owner or make its test tag pending.
            active[matches[0]] = replace(edit.bundle, origin_line=old.origin_line or old.block.line)
            current = {item.id for item in edit.bundle.items}
            affected.update(current)
            removed.update(item.id for item in old.items if item.id not in current)
    return Resolved(tuple(active), frozenset(affected), frozenset(removed), tuple(problems))
