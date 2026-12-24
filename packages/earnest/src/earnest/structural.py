"""Structural checks: the ID findings the index decides without a model, and each requirement's trace level."""

from collections.abc import Iterator, Mapping

from earnest.index import BddIssue, Id, Index, Item, Link, Resolution
from earnest.reporter import Finding, RuleId


_COVER_HINTS = {
    "utest": "tag a unit test that verifies it with `[utest->{id}]`",
    "itest": "tag an integration test that verifies it with `[itest->{id}]`",
}
_PROBLEMS: dict[str, tuple[RuleId, str]] = {
    "delta": ("earnest/delta", "cannot be applied"),
    "no-id": ("earnest/no-id", "has no ID"),
    "no-statement": ("earnest/no-statement", "has no statement with SHALL or MUST"),
    "no-scenario": ("earnest/no-scenario", "has no scenario"),
    "hidden-steps": ("earnest/no-scenario", "has no step outside an HTML comment"),
    "open-fence": ("earnest/open-fence", "is never closed"),
    "list-fence": ("earnest/open-fence", "opens a code fence on a list marker"),
    "loose-fence": ("earnest/open-fence", "is in a code fence that Markdown could end before it"),
    "bad-feature": ("earnest/unread-feature", "is not valid Gherkin"),
    "binary-feature": ("earnest/unread-tag", "holds a NUL byte, so it counts as binary"),
    "no-examples": ("earnest/unread-feature", "has no usable examples"),
}
_BDD_TAG_ERRORS: dict[str, tuple[RuleId, str]] = {
    "no-id": ("earnest/no-id", "has no scenario ID"),
    "near-miss": ("earnest/near-miss", "needs a plain scenario ID without a revision or leading zero"),
    "other-project": ("earnest/other-project", "names a different project"),
}


def needs(item: Item) -> tuple[str, ...]:
    """Return the test types needed to trace the item statically."""
    if item.needs is not None:
        return item.needs
    return ("utest",) if item.id.kind == "req" else ()


def check(index: Index) -> list[Finding]:
    """Return the ID findings, in the order of the index; the reporter sorts them.

    What the spec and feature readers cannot take whole, near-misses, tags outside the comments read, repeated numbers,
    project names, links that resolve to no item, covers that count toward nothing, missing covers and mismatched BDD
    scenarios.
    """
    return [
        *_problems(index),
        *_near_misses(index),
        *_unread(index),
        *_duplicates(index),
        *_other_projects(index),
        *_links(index),
        *_gaps(index),
        *_bdd_links(index),
    ]


def resolved_covers(index: Index) -> set[tuple[str, Item]]:
    """Return each cover that resolves to an item, as its artifact type and the item."""
    return {(kind, resolution.item) for kind, resolution in _covers(index) if resolution.item is not None}


def traced(index: Index) -> dict[str, str]:
    """Trace a requirement only when its required test kinds and every scenario have matching links."""
    resolved = resolved_covers(index)
    paired = {(pair.parent, str(pair.scenario.id)) for pair in index.pairing.pairs if pair.parent is not None}
    return {
        str(item.id): "traced"
        if all((kind, item) in resolved for kind in needs(item))
        and all((item, scenario_id) in paired for scenario_id in item.scenario_ids)
        else "untraced"
        for item in index.defined.values()
        if item.id.kind == "req"
    }


def measured(index: Index, levels: dict[str, str], empty: Mapping[Id, tuple[str, ...]] | None = None) -> list[Finding]:
    """Locate measured zeroes at the requirement, even when another test reached its code."""
    covered = resolved_covers(index)  # read only while no measured nodes are given
    findings = []
    for item in index.defined.values():
        subject = str(item.id)
        if empty is None:
            if levels.get(subject) != "traced" or ("impl", item) in covered:
                continue
            tests = "its tagged tests"
        else:
            nodes = empty.get(item.id)
            if not nodes:
                continue
            tests = ", ".join(nodes)
        levels[subject] = "untraced"
        message = (
            f"{_titled(item.id, item.name)}: {tests} ran no implementation code."
            " To fix it, update the tagged test to exercise the implementation."
        )
        findings.append(Finding(item.path, item.line, "earnest/gap", subject, message))
    return findings


def _titled(subject: Id | str, name: str) -> str:
    """Return an ID as a message shows it, with the heading beside it, since an ID alone says nothing of its item."""
    return f"`{subject}` ({name})" if name else f"`{subject}`"


def _problems(index: Index) -> Iterator[Finding]:
    for problem in index.problems:
        rule, reason = _PROBLEMS[problem.rule]
        message = f"{_titled(problem.subject, problem.name)} {reason}: {problem.fix}"
        yield Finding(problem.path, problem.line, rule, problem.subject, message)


def _near_misses(index: Index) -> Iterator[Finding]:
    for miss in index.near_misses:
        yield Finding(miss.path, miss.line, "earnest/near-miss", miss.text, f"`{miss.text}` does not parse: {miss.fix}")


def _unread(index: Index) -> Iterator[Finding]:
    """A tag that links nothing where it is could be a lost link, a test's own text or a group's name, so it warns."""
    for tag in index.unread:
        if tag.path.endswith(".feature"):
            if index.project not in (None, tag.text.partition("-scn-")[0]):
                continue
            repair = (
                "it is on the heading of a feature, a rule or an Examples table. Put it directly above the heading of the"
                " scenario that it names, or remove it"
            )
        elif tag.path.endswith(".py"):
            repair = (
                "Python cannot split this file into tokens. Correct the error above it, such as a string that is never"
                " closed or a line that is indented wrongly. If the tag is text in a string, nothing is lost"
            )
        else:
            repair = (
                "Earnest reads no comment there. If a comment holds it, rewrite the code"
                " before it that Earnest misreads, such as a regular expression with a quote or a backtick, or a statement"
                " without `;`. If it is text, split it, such as `[utest` and `->shop-req-1]`"
            )
        message = f"`{tag.text}` links nothing, because {repair}"
        yield Finding(tag.path, tag.line, "earnest/unread-tag", tag.text, message)


def _duplicates(index: Index) -> Iterator[Finding]:
    for item in index.items:
        first = index.defined[item.id.key]
        if item is not first:
            message = (
                f"{_titled(item.id, item.name)} is already defined at {first.path}:{first.line}:"
                " give one of them another number"
            )
            yield Finding(item.path, item.line, "earnest/duplicate", str(item.id), message)


def _other_projects(index: Index) -> Iterator[Finding]:
    for item in index.defined.values():
        if index.project is not None and item.id.project != index.project:
            message = (
                f"{_titled(item.id, item.name)} is not of the project `{index.project}`:"
                f" write `{item.id.of(index.project)}`"
            )
            yield Finding(item.path, item.line, "earnest/other-project", str(item.id), message)


def _links(index: Index) -> Iterator[Finding]:
    """Turn each link's resolution into its findings: orphaned, and unwanted."""
    for link in index.links:
        resolution = index.resolutions[link.target]
        subject = str(link.target)
        item = resolution.item
        if item is None:
            if index.unfinished and link.target.kind == "req" and link.target in index.removed:
                message = f"`{subject}` was removed by this change: remove the tag or link it to a current requirement"
                yield Finding(link.path, link.line, "earnest/pending", subject, message)
                continue
            close = _closest(index, link.target, resolution.closest)
            yield Finding(link.path, link.line, "earnest/orphaned", subject, f"`{subject}` names no item: {close}")
            continue
        if link.type not in needs(item):
            yield Finding(link.path, link.line, "earnest/unwanted", subject, _unwanted(item, link))


def _unwanted(item: Item, link: Link) -> str:
    shown = _titled(link.target, item.name)
    if item.id.kind == "scn":  # a scenario has no `Needs:` line to add the type to
        return (
            f"{shown} is a scenario, which needs no cover, so it counts toward nothing:"
            " tag the requirement that it belongs to instead"
        )
    return (
        f"{shown} does not need a `{link.type}` cover, so it counts toward nothing:"
        f" use a type it needs, or add `{link.type}` to its `Needs:` line"
    )


def _closest(index: Index, target: Id, closest: Item | None) -> str:
    """Return the advice for a link that names no item: the item with its number, as that item is to be written."""
    if closest is None:
        return "name a requirement that a spec defines, or add it to a spec"
    fixed = closest.id.of(index.project)
    if fixed.project == target.project:  # the link is right, and the item's own finding says what to write
        shown = _titled(closest.id, closest.name)
        return f"the item {shown} has this number under another project name: write `{fixed}` there"
    return f"did you mean {_titled(fixed, closest.name)}?"


def _gap_rule(index: Index, item: Item) -> RuleId:
    """Allow missing links to wait only on unfinished additions and modifications without a conflicting claim."""
    if index.unfinished and item.from_delta and item.id in index.affected and item.id not in index.pairing.conflicts:
        return "earnest/pending"
    return "earnest/gap"


def _gaps(index: Index) -> Iterator[Finding]:
    """A need that no cover meets is a gap."""
    covered = {(kind, resolution.item) for kind, resolution in _covers(index)}
    for item in index.defined.values():
        for kind in needs(item):
            if (kind, item) not in covered:
                hint = _COVER_HINTS[kind].format(id=item.id.of(index.project))
                message = f"{_titled(item.id, item.name)} needs a `{kind}` cover and has none: {hint}"
                yield Finding(item.path, item.line, _gap_rule(index, item), str(item.id), message)


def _bdd_links(index: Index) -> Iterator[Finding]:
    """Locate missing matches on spec headings and rejected feature claims at their tags or headings."""
    for item in index.pairing.missing:
        message = (
            f"{_titled(item.id, item.name)} has no matching BDD scenario: "
            f"put `@{item.id}` directly above one feature scenario with the same title"
        )
        yield Finding(item.path, item.line, _gap_rule(index, item), str(item.id), message)

    retired = {str(target) for target in index.removed if target.kind == "scn"} if index.unfinished else set()
    for issue in index.pairing.issues:
        case, tag = issue.case, issue.tag
        line = case.line if tag is None or issue.reason == "unwanted" else tag.number
        subject = case.title if tag is None else tag.text
        shown = f"`{case.title}`" if tag is None else _titled(subject, case.title)
        rule, repair = _bdd_repair(issue, index.project, removed=subject in retired)
        yield Finding(case.path, line, rule, subject, f"BDD scenario {shown} {repair}")


def _bdd_repair(issue: BddIssue, project: str | None, *, removed: bool) -> tuple[RuleId, str]:
    """Suggest a direct scenario tag only when the index identifies a unique target."""
    if issue.reason == "orphaned":
        if removed:
            return "earnest/pending", "names a scenario removed by this change: update or retire the BDD case"
        return "earnest/orphaned", "has no spec scenario: use the ID of an existing spec scenario with the same title"
    if issue.reason == "duplicate":
        return (
            "earnest/duplicate",
            "has conflicting claims: give each scenario a unique ID and tag exactly one BDD case",
        )
    if issue.reason == "unwanted":
        name = issue.scenario.name  # type: ignore[union-attr]  # the index reports a wrong title only against a scenario
        return "earnest/unwanted", f"has the wrong title: change the BDD heading to `{name}`"
    rule, problem = _BDD_TAG_ERRORS[issue.reason]
    target = str(issue.scenario.id) if issue.scenario else f"{project or '<project>'}-scn-<number>"
    return rule, f"{problem}: write `@{target}` directly above the BDD heading"


def _covers(index: Index) -> set[tuple[str, Resolution]]:
    """Return each cover as its artifact type and the resolution of the ID it names."""
    return {(link.type, index.resolutions[link.target]) for link in index.links}
