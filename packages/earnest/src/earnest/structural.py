"""Structural checks: the ID findings the index decides without a model, and each requirement's trace level."""

from collections.abc import Iterator, Mapping

from earnest.index import Id, Index, Item, Link, Resolution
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
}


def needs(item: Item) -> tuple[str, ...]:
    """Return the test types needed to trace the item statically."""
    if item.needs is not None:
        return item.needs
    return ("utest",) if item.id.kind == "req" else ()


def check(index: Index) -> list[Finding]:
    """Return the ID findings, in the order of the index; the reporter sorts them.

    The spec reader's problems and near-misses, repeated numbers, project names, links that resolve to no item, covers
    that count toward nothing, and needs that no cover meets.
    """
    return [
        *_problems(index),
        *_near_misses(index),
        *_duplicates(index),
        *_other_projects(index),
        *_links(index),
        *_gaps(index),
    ]


def resolved_covers(index: Index) -> set[tuple[str, Item]]:
    """Return each cover that resolves to an item, as its artifact type and the item."""
    return {(kind, resolution.item) for kind, resolution in _covers(index) if resolution.item is not None}


def traced(index: Index) -> dict[str, str]:
    """Give each requirement its trace level, keyed by its ID: traced when a cover of every type it needs resolves."""
    resolved = resolved_covers(index)
    return {
        str(item.id): "traced" if all((kind, item) in resolved for kind in needs(item)) else "untraced"
        for item in index.defined.values()
        if item.id.kind == "req"
    }


def measured(index: Index, levels: dict[str, str], empty: Mapping[Id, tuple[str, ...]] | None = None) -> list[Finding]:
    """Locate measured zeroes at the requirement, even when another test reached its code."""
    covered = resolved_covers(index) if empty is None else set()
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


def _gaps(index: Index) -> Iterator[Finding]:
    """A need that no cover meets is a gap."""
    covered = {(kind, resolution.item) for kind, resolution in _covers(index)}
    for item in index.defined.values():
        for kind in needs(item):
            if (kind, item) not in covered:
                hint = _COVER_HINTS[kind].format(id=item.id.of(index.project))
                message = f"{_titled(item.id, item.name)} needs a `{kind}` cover and has none: {hint}"
                pending = index.unfinished and item.from_delta and item.id in index.affected
                rule: RuleId = "earnest/pending" if pending else "earnest/gap"
                yield Finding(item.path, item.line, rule, str(item.id), message)


def _covers(index: Index) -> set[tuple[str, Resolution]]:
    """Return each cover as its artifact type and the resolution of the ID it names."""
    return {(link.type, index.resolutions[link.target]) for link in index.links}
