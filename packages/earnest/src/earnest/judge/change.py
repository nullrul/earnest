"""What changed in a requirement since its record entry: the judged text, its region pairs and their diffs (C4, C7, C8)."""

import difflib
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import zip_longest
from typing import Literal

from earnest.index import TYPES, Item, digest


# A region as the record keeps it, by field, and the types that it can have.
_SHAPE = {"type": str, "path": str, "first": int, "last": int, "text": str}
_TYPES = frozenset({"impl", *TYPES})


@dataclass(frozen=True)
class Part:
    """A covered code region or tagged test region: its artifact type, its path, its first and last line, and its lines as one text."""

    type: str
    path: str
    first: int
    last: int
    text: str


@dataclass(frozen=True)
class Pair:
    """A region of the entry and the current region at its place; `old` or `new` is None for a new or removed one."""

    old: Part | None
    new: Part | None

    @property
    def state(self) -> Literal["same", "changed", "new", "removed"]:
        """Return `new` or `removed` when a side is missing, else `same` or `changed` by the text, wherever the lines are."""
        if self.old is None:
            return "new"
        if self.new is None:
            return "removed"
        return "same" if self.old.text == self.new.text else "changed"


@dataclass(frozen=True)
class Comparison:
    """A requirement against its entry: `unusable` when the entry cannot be used, else `same` or `changed` text, and the pairs."""

    text: Literal["same", "changed", "unusable"]
    pairs: tuple[Pair, ...]


def _statement(item: Item) -> str:
    return item.statement if item.shown_statement is None else item.shown_statement


def _steps(item: Item) -> tuple[tuple[str, ...], ...]:
    return item.steps if item.shown_steps is None else item.shown_steps


def judged_text(item: Item) -> str:
    """Return the statement and the steps of each scenario, a blank line between the statement and each scenario.

    Both come without the HTML comments that no reader sees.
    """
    # shortcut: a statement with a blank line and no scenario reads as a statement with a scenario; lint reports it
    return "\n\n".join([_statement(item), *("\n".join(steps) for steps in _steps(item))])


def text_digest(item: Item) -> str:
    """Return the digest of the judged text, which a record entry keeps."""
    return digest(judged_text(item).encode())


def identified(item: Item) -> bool:
    """Return whether each scenario has a distinct ID aligned with its steps."""
    ids = item.scenario_ids
    return len(item.steps) == len(ids) == len(set(ids)) and all(ids)


def matches_scenario_ids(entry: Mapping[str, object], item: Item) -> bool:
    """Match the ordered scenario IDs after protocol validation. Only legacy entries can omit them."""
    return "scenario_ids" not in entry or entry["scenario_ids"] == list(item.scenario_ids)


def _scenarios(item: Item) -> dict[str, tuple[str, ...]]:
    """Return the shown steps of each scenario by its ID, which `identified` has found distinct."""
    return dict(zip(item.scenario_ids, _steps(item), strict=True))


def scenarios_reassigned(old: Item, new: Item) -> bool:
    """Detect replaced IDs or an intact body moving between surviving IDs."""
    before, after = _scenarios(old), _scenarios(new)
    if before.keys() - after.keys() and after.keys() - before.keys():
        return True
    changed = [key for key in before.keys() & after.keys() if before[key] != after[key]]
    # A body on both sides of this subset must have changed IDs, even if an unchanged scenario shares it.
    return bool({before[key] for key in changed} & {after[key] for key in changed})


def scenarios_removed(old: Item, new: Item) -> bool:
    """Return whether the statements are equal and each current scenario has the steps of its own old scenario."""
    return _statement(old) == _statement(new) and _scenarios(new).items() <= _scenarios(old).items()


def compare(entry: Mapping[str, object] | None, item: Item, model: str, parts: Sequence[Part]) -> Comparison:
    """Compare a requirement and its current regions with its record entry.

    An entry is usable when it has a text digest, regions of the shape the record keeps and the current model; the
    caller has checked its prompt. Identical text with different saved IDs cannot serve the same scenarios. Changed text and legacy
    IDs require a separate check against the prior spec. With no usable entry every current region is new.
    """
    held = entry_parts(entry.get("regions")) if entry is not None and entry.get("model") == model else None
    if entry is None or held is None or not isinstance(entry.get("text"), str):
        return Comparison("unusable", pair((), parts))
    if entry["text"] != text_digest(item):
        return Comparison("changed", pair(held, parts))
    if not matches_scenario_ids(entry, item):
        return Comparison("unusable", pair((), parts))
    return Comparison("same", pair(held, parts))


def pair(old: Sequence[Part], new: Sequence[Part]) -> tuple[Pair, ...]:
    """Pair old and current regions by artifact type, path and place among the regions of that type in that file.

    The place follows the lines, not the order given, so a region keeps its pair wherever its lines move. Pairs come in
    type, path and place order.
    """
    before, after = _places(old), _places(new)
    return tuple(
        Pair(one, two)
        for key in sorted(before.keys() | after.keys())
        for one, two in zip_longest(before.get(key, []), after.get(key, []))
    )


def diff(old: str, new: str, old_first: int, new_first: int) -> str:
    """Return the unified diff of two region texts with as many context lines as the longer one, and no file header.

    The header counts from each region's first file line, so a line it gives is a line of the file.
    """
    before, after = (text.split("\n") if text else [] for text in (old, new))
    lines = list(difflib.unified_diff(before, after, n=max(len(before), len(after)), lineterm=""))
    lines = lines[2:]  # the first two lines name the files, and there are none
    if not lines:
        return ""
    # the context holds both texts whole, so the one hunk starts at the first line of each side
    lines[0] = re.sub(r"-\d+(,\d+)? \+\d+", rf"-{old_first}\1 +{new_first}", lines[0])
    return "\n".join(lines)


def _places(parts: Sequence[Part]) -> dict[tuple[str, str], list[Part]]:
    found: dict[tuple[str, str], list[Part]] = {}
    for part in sorted(parts, key=lambda each: (each.first, each.last)):
        found.setdefault((part.type, part.path), []).append(part)
    return found


def entry_parts(raw: object) -> tuple[Part, ...] | None:
    """Return the entry's regions as parts, or None unless Earnest could have saved each of them."""
    if not isinstance(raw, list) or not all(_saved_region(each) for each in raw):
        return None
    return tuple(Part(**each) for each in raw)


def _saved_region(each: object) -> bool:
    """Check a saved region without opening its file, which may be deleted: fields, kind, safe path and line count."""
    if not (
        isinstance(each, dict)
        and each.keys() == _SHAPE.keys()
        and all(type(each[key]) is kind for key, kind in _SHAPE.items())
    ):
        return False
    path, text = each["path"], each["text"]
    try:
        path.encode(errors="surrogateescape")  # a file name that is not UTF-8 arrives as surrogates and stays valid
        text.encode()
    except UnicodeEncodeError:
        return False
    return (
        each["type"] in _TYPES
        # Splitting the recorded POSIX path preserves empty components and explicit dots.
        and "\0" not in path
        and {"", ".", "..", ".git"}.isdisjoint(path.split("/"))
        and each["first"] > 0
        and each["last"] - each["first"] == text.count("\n")
    )
