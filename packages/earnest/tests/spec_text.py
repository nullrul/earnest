"""Text builders for the spec files and code files that the tests write."""


def spec(*blocks):
    """Return the text of a spec.md whose first requirement starts at line 9, after the header and a blank line."""
    return "# orders Specification\n\n## Purpose\n\nTake orders.\n\n## Requirements\n\n" + "".join(blocks)


def block(name, req_id, scn_id, *, statement="The system SHALL accept an order.", keys=(), scenario=True):
    """Return a requirement and its scenario, each with the ID line given, or none, and a blank line after it.

    With all parts it takes 13 lines. A requirement of `keys` lines takes the lines and a blank one more, and one with
    no scenario takes the six lines of its heading, ID, statement and the blanks between them.
    """
    lines = [f"### Requirement: {name}", ""]
    lines += [f"`{req_id}`", ""] if req_id else []
    lines += [statement, ""]
    lines += [*keys, ""] if keys else []
    if scenario:
        lines += [f"#### Scenario: {name} works", ""]
        lines += [f"`{scn_id}`", ""] if scn_id else []
        lines += ["- **WHEN** a member acts", "- **THEN** the system answers", ""]
    return "\n".join(lines) + "\n"


def code(kind, *ids):
    """Return a Python file with a tag of the kind for each ID, the first on line 1 and each next 5 lines below."""
    return "".join(f"# [{kind}->{each}]\ndef item_{n}() -> int:\n    return {n}\n\n\n" for n, each in enumerate(ids, 1))


SPEC = "openspec/specs/a/spec.md"
HEAD = "# a Specification\n\n## Purpose\n\nA.\n\n## Requirements\n\n"  # eight lines: the first block starts at line 9


def requirement(req_id="shop-req-1", scn_id="shop-scn-1", statement="The system SHALL work.", name="Work"):
    """Return one requirement and its scenario, 12 lines, with a blank line before the next block."""
    return (
        f"### Requirement: {name}\n\n`{req_id}`\n\n{statement}\n\n#### Scenario: {name} works\n\n`{scn_id}`\n\n"
        "- **WHEN** a member acts\n- **THEN** the system answers\n\n"
    )
