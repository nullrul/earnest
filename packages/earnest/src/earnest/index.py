"""Grammar and index: IDs, tags and near-misses, joined with the requirements and scenarios that the spec reader found."""

import hashlib
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, replace
from functools import cached_property
from typing import TYPE_CHECKING, Literal


if TYPE_CHECKING:
    from earnest.specs import Specs


TYPES = ("utest", "itest")  # the artifact types of a tag, and the entries of a `Needs:` line
KINDS = ("req", "scn")
_ID = r"([a-z][a-z0-9]*(?:-[a-z0-9]+)*)-(req|scn)-([1-9][0-9]{0,8})"  # nine digits at most
ID_ENTRY = re.compile(_ID)
_TAG = re.compile(rf"\[\s*({'|'.join(TYPES)})\s*->\s*{_ID}\s*\]")
_BRACKETS = re.compile(r"\[[^\[\]]*\]")  # no bracket inside, so that every line parses in one pass
_MARKS = ("-req-", "-scn-")  # a token with none of them is no attempt at an ID
_FORM = "<project>-<req|scn>-<number>"
_TAG_SHAPE = re.compile(r"\[\s*([^\]\s>-]*)\s*->\s*(\S*?)\s*\]")


@dataclass(frozen=True)
class Line:
    """One line a host adapter hands to the grammar, numbered from 1."""

    number: int
    text: str


def digest(data: bytes) -> str:
    """Return `sha256:` and the lower-case hex SHA-256 of data."""
    return "sha256:" + hashlib.sha256(data).hexdigest()


@dataclass(frozen=True)
class Source:
    """One scanned code file: its comment lines, the numbers of the lines that hold code, and the lines Git counts."""

    path: str
    lines: tuple[Line, ...]
    code_lines: frozenset[int] = frozenset()
    line_count: int = 0


@dataclass(frozen=True)
class Id:
    """An ID: the project, the kind (`req` or `scn`) and the number."""

    project: str
    kind: str
    number: int

    @property
    def key(self) -> tuple[str, int]:
        """Return the kind and number, which pick the item an ID names whatever its project."""
        return self.kind, self.number

    def of(self, project: str | None) -> "Id":
        """Return the ID as it is to be written: with the project's name, when the project has one."""
        return self if project is None else replace(self, project=project)

    def __str__(self) -> str:
        """Return the ID as it is written, `project-kind-number`."""
        return f"{self.project}-{self.kind}-{self.number}"


def to_id(match: re.Match[str], first: int = 1) -> Id:
    """Return the ID that a match of `ID_ENTRY` holds, its groups starting at first."""
    project, kind, number = match.groups()[first - 1 : first + 2]
    return Id(project, kind, int(number))


@dataclass(frozen=True)
class Override:
    """An `Override:` line: the ID and kind it overrides, the fingerprint it names, its reason, and its place."""

    target: Id
    kind: str
    fingerprint: str
    reason: str
    path: str
    line: int


@dataclass(frozen=True)
class Item:
    """A requirement or scenario with an ID: where its heading sits, its `Needs:` types, its statement and overrides.

    The statement, the overrides, `shall`, the heading's name and the steps derive from the lines, so they take no part
    in equality: two items with one ID, place and needs are the same item. `shall` says that the statement has SHALL or
    MUST outside a code fence. A requirement's `steps` hold one tuple for each scenario under it: the lines of the
    scenario's body after its ID line, as written, blank lines left out. Its `scenario_ids` follow the same order,
    with an empty string for a missing ID. A scenario itself has neither steps nor nested IDs.
    """

    id: Id
    path: str
    line: int
    needs: tuple[str, ...] | None = None
    statement: str = field(default="", compare=False)
    overrides: tuple[Override, ...] = field(default=(), compare=False)
    shall: bool = field(default=False, compare=False)
    name: str = field(default="", compare=False)
    steps: tuple[tuple[str, ...], ...] = field(default=(), compare=False)
    scenario_ids: tuple[str, ...] = field(default=(), compare=False)
    retained: bool = field(default=False, compare=False)  # A modified body kept this ID from its main owner.

    @property
    def from_delta(self) -> bool:
        """Return whether the selected change provided this item's body."""
        return self.path.startswith("openspec/changes/")

    @property
    def owns_id(self) -> bool:
        """A surviving main item keeps its number even if a different delta claims it first."""
        return not self.from_delta or self.retained


@dataclass(frozen=True)
class Link:
    """An ID named by a tag in code or a test: the tag's artifact type, the ID, and where it was written."""

    type: str
    target: Id
    path: str
    line: int


@dataclass(frozen=True)
class NearMiss:
    """Text that nearly parses as a tag, an ID line or a key line, with its canned fix."""

    path: str
    line: int
    text: str
    fix: str


@dataclass(frozen=True)
class Problem:
    """A requirement or scenario that the spec reader cannot take whole: its rule, its place, its subject and its fix.

    The subject is its ID, with the heading's name beside it, or the heading's name alone while it has no ID.
    """

    rule: Literal["no-id", "no-statement", "no-scenario", "delta"]
    path: str
    line: int
    subject: str
    fix: str
    name: str = ""


@dataclass(frozen=True)
class Region:
    """The lines of a file that a tag governs, from `first` to `last` inclusive."""

    target: Id
    path: str
    first: int
    last: int


@dataclass(frozen=True)
class Resolution:
    """What a written ID names: its item, or None when it names none.

    An ID that names no item carries the item that has its number under another project's name, when there is one.
    """

    item: Item | None
    closest: Item | None = None


@dataclass(frozen=True)
class Index:
    """The graph that the check and the judge share."""

    items: tuple[Item, ...]
    links: tuple[Link, ...]
    near_misses: tuple[NearMiss, ...]
    regions: tuple[Region, ...] = ()
    problems: tuple[Problem, ...] = ()
    project: str | None = None
    scope: str = "main"
    affected: frozenset[Id] = frozenset()
    removed: frozenset[Id] = frozenset()
    unfinished: bool = False
    invalid: bool = False

    @cached_property
    def defined(self) -> dict[tuple[str, int], Item]:
        """Keep the first definition of each kind and number, preferring a surviving main owner."""
        found: dict[tuple[str, int], Item] = {}
        for item in self.items:
            first = found.setdefault(item.id.key, item)
            if first is not item and not first.owns_id and item.owns_id:
                # The conflicting addition may sort before the main capability. Keep the owner's position.
                del found[item.id.key]
                found[item.id.key] = item
        return found

    @cached_property
    def regions_by_path(self) -> dict[str, tuple[Region, ...]]:
        """Map each file to its tag regions, in region order."""
        found: dict[str, list[Region]] = {}
        for region in self.regions:
            found.setdefault(region.path, []).append(region)
        return {path: tuple(regions) for path, regions in found.items()}

    def regions_at(self, path: str, line: int) -> tuple[Region, ...]:
        """Return the tag regions of a file that hold a line, by the Region rule."""
        return tuple(region for region in self.regions_by_path.get(path, ()) if region.first <= line <= region.last)

    @cached_property
    def resolutions(self) -> dict[Id, Resolution]:
        """Resolve each ID the links name, once per ID written, by kind and number."""
        return {target: self._resolve(target) for target in dict.fromkeys(link.target for link in self.links)}

    def _resolve(self, target: Id) -> Resolution:
        item = self.defined.get(target.key)
        if item is None or item.id.project != target.project:
            return Resolution(None, closest=item)
        return Resolution(item)


def split_lines(text: str) -> tuple[Line, ...]:
    """Number text's lines from 1, split at each newline alone, as Git counts them; a final newline adds no line."""
    return tuple(Line(number, raw) for number, raw in enumerate(text.removesuffix("\n").split("\n"), 1)) if text else ()


def line_count(data: bytes) -> int:
    """Return the lines in data as `split_lines` numbers them: one per newline, and one for a last line without one."""
    return data.count(b"\n") + (1 if data and not data.endswith(b"\n") else 0)


def build_index(specs: "Specs", sources: Iterable[Source]) -> Index:
    """Join the specs' items with the tags of every source, keeping the order of the sources and of their lines."""
    links: list[Link] = []
    misses: list[NearMiss] = list(specs.near_misses)
    regions: list[Region] = []
    for source in sources:
        found_links, found_misses = _tags(source)
        links.extend(found_links)
        misses.extend(found_misses)
        regions.extend(_regions(source, found_links))
    return Index(
        specs.items,
        tuple(links),
        tuple(misses),
        tuple(sorted(regions, key=_region_order)),
        specs.problems,
        specs.project,
        scope=specs.scope,
        affected=specs.affected,
        removed=specs.removed,
        unfinished=specs.unfinished,
        invalid=specs.invalid,
    )


def _region_order(region: Region) -> tuple[str, int, str]:
    return region.path, region.first, str(region.target)


def _regions(source: Source, tags: Sequence[Link]) -> list[Region]:
    """Derive the regions of a file's tags by the Region rule.

    A tag governs the lines from itself to the next group of tags, or to the end of the file. Tags with no code line
    from one to the next are one group, and share the region that follows them, which starts at the group's first tag.
    A code line on a tag's own line counts as code. The regions of one ID that overlap or touch merge into one.
    """
    groups: list[list[Link]] = []
    for tag in sorted(tags, key=lambda link: link.line):
        if groups and not any(line in source.code_lines for line in range(groups[-1][-1].line, tag.line)):
            groups[-1].append(tag)
        else:
            groups.append([tag])
    spans: dict[Id, list[tuple[int, int]]] = {}
    for group, after in zip(groups, [*groups[1:], None], strict=False):
        last = after[0].line - 1 if after else max(source.line_count, group[-1].line)
        for tag in group:
            spans.setdefault(tag.target, []).append((group[0].line, last))
    return [
        Region(target, source.path, first, last) for target, found in spans.items() for first, last in _merge(found)
    ]


def _merge(spans: list[tuple[int, int]]) -> list[tuple[int, int]]:
    merged: list[tuple[int, int]] = []
    for first, last in sorted(spans):
        if merged and first <= merged[-1][1] + 1:
            merged[-1] = (merged[-1][0], max(merged[-1][1], last))
        else:
            merged.append((first, last))
    return merged


def has_marks(text: str) -> bool:
    """Return whether text holds a mark of an ID, which makes a malformed one an attempt and not plain text."""
    return any(mark in text for mark in _MARKS)


def id_fix(token: str) -> str:
    """Return the canned fix for a token that is meant as an ID and fails the grammar: the first row that fits."""
    if "~" in token:
        return f"remove `~` and the revision: write the ID as `{_FORM}`, such as `shop-req-12`"
    if re.search(r"[A-Z]", token):
        return "write the ID in lower case"
    if re.search(r"(?<=-)0[0-9]*$", token):
        return "write the number from 1, without a leading zero"
    kind = re.fullmatch(r"[a-z][a-z0-9-]*-([a-z]+)-[0-9]+", token)
    if kind and kind.group(1) not in KINDS:
        return "write `req` or `scn` between the project and the number"
    return f"rewrite it as `{_FORM}`, with a project of lower-case letters, digits and hyphens, and a number from 1"


def _tag_fix(text: str) -> str:
    if re.match(rf"\[\s*(?:{'|'.join(TYPES)})\s*-(?!>)", text):
        return "write `->` between the artifact type and the ID"
    if shape := _TAG_SHAPE.fullmatch(text):
        artifact, token = shape.groups()
        return id_fix(token) if artifact in TYPES else "use `utest` or `itest` as the artifact type"
    return f"rewrite it as `[type->{_FORM}]`, with the type `utest` or `itest`"


def _tags(source: Source) -> tuple[list[Link], list[NearMiss]]:
    links: list[Link] = []
    misses: list[NearMiss] = []
    for line in source.lines:
        for candidate in _BRACKETS.finditer(line.text):
            text = candidate.group()
            if re.match(r"\[\s*impl\s*->", text):
                continue  # Historical implementation tags have no bearing on traceability.
            if tag := _TAG.fullmatch(text):
                links.append(Link(tag.group(1), to_id(tag, 2), source.path, line.number))
            elif has_marks(text):
                misses.append(NearMiss(source.path, line.number, text, _tag_fix(text)))
    return links, misses
