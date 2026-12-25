def spec(*blocks):
    return "# orders Specification\n\n## Purpose\n\nTake orders.\n\n## Requirements\n\n" + "".join(blocks)


def block(name, req_id, scn_id, *, statement="The system SHALL accept an order.", keys=(), scenario=True):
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
    return "".join(f"# [{kind}->{each}]\ndef item_{n}() -> int:\n    return {n}\n\n\n" for n, each in enumerate(ids, 1))


SPEC = "openspec/specs/a/spec.md"
HEAD = "# a Specification\n\n## Purpose\n\nA.\n\n## Requirements\n\n"


def requirement(req_id="shop-req-1", scn_id="shop-scn-1", statement="The system SHALL work.", name="Work"):
    return block(name, req_id, scn_id, statement=statement)
