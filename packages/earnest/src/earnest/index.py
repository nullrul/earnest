import hashlib
import io
import json
import re
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from functools import cached_property
from itertools import pairwise
from typing import TYPE_CHECKING, Any, Literal, TypeGuard


if TYPE_CHECKING:
    from earnest.specs import Specs


TYPES = ("utest", "itest")
KINDS = ("req", "scn")
_ID = r"([a-z][a-z0-9]*(?:-[a-z0-9]+)*)-(req|scn)-([1-9][0-9]{0,8})"
ID_ENTRY = re.compile(_ID)
_TAG = re.compile(rf"\[\s*({'|'.join(TYPES)})\s*->\s*{_ID}\s*\]")
_INNERMOST_BRACKETS = re.compile(r"\[[^\[\]]*\]")
_MARKS = ("-req-", "-scn-")
_FORM = "<project>-<req|scn>-<number>"
LOOSE_TAG_TEXT = re.compile(rf"\[\s*(?:{'|'.join(TYPES)})\s*->[^\[\]\n]*\]")
_TAG_SHAPE = re.compile(r"\[\s*([^\]\s>-]*)\s*->\s*(\S*?)\s*\]")


@dataclass(frozen=True)
class Line:
    """One line a host adapter hands to the grammar, numbered from 1."""

    number: int
    text: str


def digest(data: bytes) -> str:
    """Return `sha256:` and the lower-case hex SHA-256 of data."""
    return "sha256:" + hashlib.sha256(data).hexdigest()


def shaped(value: object, shape: Mapping[str, type]) -> TypeGuard[dict[str, Any]]:
    """Return whether value is an object with exactly the keys of shape, each of exactly its type: a bool is no int."""
    return (
        isinstance(value, dict)
        and value.keys() == shape.keys()
        and all(type(value[key]) is kind for key, kind in shape.items())
    )


def encode(data: Mapping[str, object]) -> bytes:
    """Return the JSON text of data that a receipt holds and a fingerprint covers, the same for any order of its keys.

    Raises:
        ValueError: data holds NaN or an infinity, which JSON cannot represent.
    """
    return (json.dumps(data, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


@dataclass(frozen=True)
class BddExample:
    """One expected execution at its scenario or example row, with the title and steps that pytest-bdd renders."""

    line: int
    title: str
    steps: tuple[str, ...]
    for_jest: tuple[str, tuple[str, ...]] | None = None

    @property
    def jest_text(self) -> tuple[str, tuple[str, ...]]:
        """The title and steps of this case in Jest."""
        return self.for_jest or (self.title, self.steps)


@dataclass(frozen=True)
class BddScenario:
    """A feature heading with every direct tag in source order, including repeated tags without the leading @."""

    path: str
    line: int
    title: str
    tags: tuple[Line, ...]
    examples: tuple[BddExample, ...]


@dataclass(frozen=True)
class Declaration:
    """One static `test`, `it` or `earnestScenario` call in a TypeScript file, with one-based UTF-16 columns."""

    path: str
    line: int
    column: int
    form: str


@dataclass(frozen=True)
class UnreadTag:
    """A tag that links nothing where it is, though it was probably meant to."""

    path: str
    line: int
    text: str


Rule = Literal[
    "no-id",
    "no-statement",
    "no-scenario",
    "open-fence",
    "list-fence",
    "loose-fence",
    "ambiguous-fence",
    "hidden-steps",
    "delta",
    "bad-feature",
    "binary-feature",
    "no-examples",
]


@dataclass(frozen=True)
class Problem:
    """A requirement, scenario or file that a reader cannot take whole: its rule, its place, its subject and its fix."""

    rule: Rule
    path: str
    line: int
    subject: str
    fix: str
    name: str = ""


@dataclass(frozen=True)
class Source:
    """One scanned file with code and comments or the scenarios in a feature."""

    path: str
    lines: tuple[Line, ...]
    code_lines: frozenset[int] = frozenset()
    line_count: int = 0
    scenarios: tuple[BddScenario, ...] = ()
    declarations: tuple[Declaration, ...] = ()
    unread: tuple[UnreadTag, ...] = ()
    problems: tuple[Problem, ...] = ()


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


def named(found: Id | None, name: str) -> tuple[str, str]:
    """Return a problem's subject and the name beside it: an ID with the heading's name, or that name alone."""
    return (str(found), name) if found else (name, "")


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
class Mark:
    """A maintainer's mark, which only the judge's confirmation lets count: what it names, the reason, and its place."""

    target: Id
    fingerprint: str
    reason: str
    path: str
    line: int
    unmutable: bool = False


@dataclass(frozen=True)
class Item:
    """A requirement or scenario with an ID: where its heading sits, its `Needs:` types, statement, overrides and marks."""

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
    marks: tuple[Mark, ...] = field(default=(), compare=False)
    retained: bool = field(default=False, compare=False)
    shown_statement: str | None = field(default=None, compare=False)
    shown_steps: tuple[tuple[str, ...], ...] | None = field(default=None, compare=False)

    @property
    def from_delta(self) -> bool:
        """Return whether the selected change provided this item's body."""
        return self.path.startswith("openspec/changes/")

    @property
    def owns_id(self) -> bool:
        """A surviving main item keeps its number even if a different delta claims it first."""
        return not self.from_delta or self.retained


@dataclass(frozen=True)
class BddNode:
    """One measured case bound to its owner, scenario, example line, full node ID and source paths."""

    owner: Id
    scenario: Id
    example: int
    node: str
    paths: tuple[str, ...]


@dataclass(frozen=True)
class BddPair:
    """One unique spec and feature match, with a parent only when ownership is unambiguous."""

    parent: Item | None
    scenario: Item
    case: BddScenario
    tag_line: int


_BddReason = Literal["no-id", "near-miss", "other-project", "duplicate", "unwanted", "orphaned"]


@dataclass(frozen=True)
class BddIssue:
    """A feature claim that cannot establish a match, with the relevant spec scenario when known."""

    case: BddScenario
    tag: Line | None
    reason: _BddReason
    scenario: Item | None


@dataclass(frozen=True)
class BddPairing:
    """Unique matches, unmatched spec headings, rejected feature claims and IDs with conflicting claims."""

    pairs: tuple[BddPair, ...]
    missing: tuple[Item, ...]
    issues: tuple[BddIssue, ...]
    conflicts: frozenset[Id]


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
class Region:
    """The lines of a file that a tag governs, from `first` to `last` inclusive."""

    target: Id
    path: str
    first: int
    last: int

    def holds(self, path: str, line: int) -> bool:
        """Return whether this line of this file is one of the region's."""
        return self.path == path and self.first <= line <= self.last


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
    scenarios: tuple[BddScenario, ...] = ()
    bdd_nodes: tuple[BddNode, ...] = ()
    declarations: tuple[Declaration, ...] = ()
    unread: tuple[UnreadTag, ...] = ()

    @cached_property
    def defined(self) -> dict[tuple[str, int], Item]:
        """Keep the first definition of each kind and number, preferring a surviving main owner."""
        in_owner_order: dict[tuple[str, int], Item] = {}
        for item in self.items:
            first = in_owner_order.setdefault(item.id.key, item)
            if first is not item and not first.owns_id and item.owns_id:
                del in_owner_order[item.id.key]
                in_owner_order[item.id.key] = item
        return in_owner_order

    @cached_property
    def pairing(self) -> BddPairing:
        """Count all claims before resolving a match, keeping static pairs separate from measured test regions."""
        definitions_per_number = Counter(item.id.key for item in self.items)
        specs = [
            item
            for item in self.items
            if item.id.kind == "scn" and (self.project is None or item.id.project == self.project)
        ]
        duplicates = {str(item.id) for item in specs if definitions_per_number[item.id.key] > 1}
        titles = Counter(item.name.strip() for item in specs)
        uniquely_defined = {str(item.id): item for item in specs if definitions_per_number[item.id.key] == 1}
        parents = _scenario_parents(self.items, definitions_per_number)

        id_tags_by_case = [(case, [tag for tag in case.tags if has_marks(tag.text.lower())]) for case in self.scenarios]
        claims_per_id = Counter(tag.text for _, tags in id_tags_by_case for tag in tags)
        hints = {
            item.name.strip(): item
            for identifier, item in uniquely_defined.items()
            if identifier not in claims_per_id and titles[item.name.strip()] == 1
        }
        pairs: list[BddPair] = []
        issues: list[BddIssue] = []
        for case, tags in id_tags_by_case:
            title = case.title.strip()
            if not tags:
                issues.append(BddIssue(case, None, "no-id", hints.get(title)))
            for tag in tags:
                scenario = uniquely_defined.get(tag.text)
                repeated = len(tags) > 1 or claims_per_id[tag.text] > 1 or tag.text in duplicates
                problem = _bdd_tag_problem(tag, self.project, repeated=repeated)
                if problem is not None:
                    if problem in ("near-miss", "other-project"):
                        scenario = hints.get(title)
                    issues.append(BddIssue(case, tag, problem, scenario))
                elif scenario is None:
                    issues.append(BddIssue(case, tag, "orphaned", None))
                elif title != scenario.name.strip():
                    issues.append(BddIssue(case, tag, "unwanted", scenario))
                else:
                    pairs.append(BddPair(parents.get(tag.text), scenario, case, tag.number))

        matched = {pair.scenario.id for pair in pairs}
        missing = tuple(item for item in uniquely_defined.values() if item.id not in matched)
        conflicts = frozenset(
            issue.scenario.id
            for issue in issues
            if issue.reason != "no-id" and issue.scenario is not None and issue.scenario.id not in matched
        )
        return BddPairing(tuple(pairs), missing, tuple(issues), conflicts)

    @cached_property
    def regions_by_path(self) -> dict[str, tuple[Region, ...]]:
        """Map each file to its tag regions, in region order."""
        found: dict[str, list[Region]] = {}
        for region in self.regions:
            found.setdefault(region.path, []).append(region)
        return {path: tuple(regions) for path, regions in found.items()}

    def regions_at(self, path: str, line: int) -> tuple[Region, ...]:
        """Return the tag regions of a file that hold a line."""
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


def _scenario_parents(items: tuple[Item, ...], definitions_per_number: Counter[tuple[str, int]]) -> dict[str, Item]:
    requirements = [item for item in items if item.id.kind == "req"]
    requirements_per_scenario = Counter(scenario for item in requirements for scenario in item.scenario_ids)
    return {
        scenario: item
        for item in requirements
        if definitions_per_number[item.id.key] == 1
        for scenario in item.scenario_ids
        if scenario and requirements_per_scenario[scenario] == 1
    }


def _bdd_tag_problem(tag: Line, project: str | None, *, repeated: bool) -> _BddReason | None:
    match = ID_ENTRY.fullmatch(tag.text)
    if match is None or match[2] != "scn":
        return "near-miss"
    if project is not None and match[1] != project:
        return "other-project"
    return "duplicate" if repeated else None


def split_lines(text: str) -> tuple[Line, ...]:
    """Number text's lines from 1, split at each newline alone, as Git counts them; a final newline adds no line."""
    return tuple(Line(number, raw.removesuffix("\n")) for number, raw in enumerate(io.StringIO(text), 1))


def line_count(data: bytes) -> int:
    """Return the lines in data as `split_lines` numbers them: one per newline, and one for a last line without one."""
    return len(io.BytesIO(data).readlines())


def build_index(specs: "Specs", sources: Iterable[Source]) -> Index:
    """Join the specs' items with the tags of every source, keeping the order of the sources and of their lines."""
    sources = list(sources)
    tags = [_tags(source) for source in sources]
    return Index(
        specs.items,
        tuple(link for links, _ in tags for link in links),
        (*specs.near_misses, *(miss for _, misses in tags for miss in misses)),
        tuple(region for source, (links, _) in zip(sources, tags, strict=True) for region in _regions(source, links)),
        (*specs.problems, *(problem for source in sources for problem in source.problems)),
        specs.project,
        scope=specs.scope,
        affected=specs.affected,
        removed=specs.removed,
        unfinished=specs.unfinished,
        invalid=specs.invalid,
        scenarios=tuple(scenario for source in sources for scenario in source.scenarios),
        declarations=tuple(declaration for source in sources for declaration in source.declarations),
        unread=tuple(tag for source in sources for tag in source.unread),
    )


def _regions(source: Source, tags: Sequence[Link]) -> list[Region]:
    tag_groups: list[list[Link]] = []
    for tag in sorted(tags, key=lambda link: link.line):
        if tag_groups and not any(line in source.code_lines for line in range(tag_groups[-1][-1].line, tag.line)):
            tag_groups[-1].append(tag)
        else:
            tag_groups.append([tag])
    regions: list[Region] = []
    for group, next_group in pairwise([*tag_groups, []]):
        last_line = next_group[0].line - 1 if next_group else max(source.line_count, group[-1].line)
        targets = dict.fromkeys(tag.target for tag in group)
        regions.extend(Region(target, source.path, group[0].line, last_line) for target in targets)
    return regions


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
        for candidate in _INNERMOST_BRACKETS.finditer(line.text):
            text = candidate.group()
            if re.match(r"\[\s*impl\s*->", text):
                continue
            if tag := _TAG.fullmatch(text):
                links.append(Link(tag.group(1), to_id(tag, 2), source.path, line.number))
            elif has_marks(text):
                misses.append(NearMiss(source.path, line.number, text, _tag_fix(text)))
    return links, misses
