"""Equivalent mutants: a person marks one surviving mutant, and only the judge's confirmation stops it from counting."""

from __future__ import annotations

from dataclasses import dataclass, field
from importlib.resources import files
from typing import TYPE_CHECKING

from earnest import judge
from earnest.index import digest
from earnest.judge import claude_code
from earnest.reporter import Finding, canonical, location


if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from pathlib import Path

    from earnest.evidence import Mutant
    from earnest.index import Index, Mark


_PROMPT = files(__package__).joinpath("equivalent.txt").read_text(encoding="utf-8")
SLOT = "equivalents"  # the key of the saved answers in the record's `judge` slot
_SAVED = {
    **dict.fromkeys(("model", "question", "result", "reasoning", "path", "before", "after"), str),
    "line": int,
}

type _Key = tuple[str, str]  # a requirement and a mutant's fingerprint


@dataclass(frozen=True)
class Settled:
    """What the marks came to: the mutants that no longer count, why other marks do not hold, and what to report and save."""

    confirmed: frozenset[_Key] = frozenset()
    doubts: Mapping[_Key, str] = field(default_factory=dict)
    findings: tuple[Finding, ...] = ()
    slot: Mapping[str, object] = field(default_factory=dict)


def question_text(root: Path, mutant: Mutant) -> str:
    """Render the file as it is, then the original and the mutated code. The maintainer's reason stays out of it."""
    change = mutant.change
    if change is None:
        msg = f"{mutant.key} holds no code to compare"
        raise ValueError(msg)
    path = judge.escaped(mutant.path)
    lines = [
        "",
        f"Changed line: {path}:{mutant.line}",
        "The file with the original code:",
        *judge._block(path, (root / mutant.path).read_bytes()),
    ]
    if change.name:  # without a name the change holds the whole file, which is shown already
        lines += ["Original code:", *judge._block(f"original {change.name}", change.original.encode())]
    lines += ["Mutated code:", *judge._block(f"mutated {change.name or path}", change.mutated.encode())]
    return _PROMPT + "\n".join(lines) + "\n"


def saved(slot: Mapping[str, object] | None, req: str, fingerprint: str) -> dict[str, object] | None:
    """Return a well-formed saved answer to one mark, or None."""
    row: object = slot
    for key in (SLOT, req, fingerprint):
        row = row.get(key) if isinstance(row, dict) else None
    if (
        isinstance(row, dict)
        and row.keys() == _SAVED.keys()
        and all(type(row[key]) is kind for key, kind in _SAVED.items())
        and claude_code.validated_equivalence({key: row[key] for key in ("result", "reasoning")})
    ):
        return row
    return None


def confirmed(slot: Mapping[str, object] | None, req: str, fingerprint: str) -> dict[str, object] | None:
    """Return the saved answer to one mark if it confirms it."""
    row = saved(slot, req, fingerprint)
    return row if row is not None and row["result"] == claude_code.EQUIVALENT else None


def settle(
    root: Path,
    index: Index,
    survivors: Sequence[Mutant],
    model: judge.Model | claude_code.ClaudeCode,
    slot: Mapping[str, object],
) -> Settled:
    """Ask about each marked survivor that no saved answer of the same judge about the same text covers.

    A question without a usable answer leaves its mutant counting, so it never stops the check. After a failed request
    to Claude Code no other one is sent.

    Raises:
        OSError: a marked file cannot be read.
    """
    marks, findings = _marks(index)
    accepted: set[_Key] = set()
    doubts: dict[_Key, str] = {}
    answers: dict[str, dict[str, object]] = {}
    failure = ""
    marked = {
        (mutant.subject, mutant.fingerprint): mutant
        for mutant in survivors
        if (mutant.subject, mutant.fingerprint) in marks
    }
    for key, mutant in marked.items():
        text = question_text(root, mutant)
        question = digest((text + canonical(claude_code.EQUIVALENT_SCHEMA)).encode())
        row = saved(slot, *key)
        if row is None or (row["model"], row["question"]) != (model.id, question):
            if failure:
                doubts[key] = f"the judge was not asked, because an earlier request failed: {failure}"
                continue
            try:
                result, reasoning = _ask(model, key, text)
            except (claude_code.CLIError, judge.JudgeError) as error:
                doubts[key] = f"the judge gave no usable answer: {error}"
                failure = str(error) if isinstance(error, claude_code.CLIError) else ""
                continue
            row = {"model": model.id, "question": question, "result": result, "reasoning": reasoning}
        before, after = mutant.edit
        row = {**row, "path": mutant.path, "line": mutant.line, "before": before, "after": after}
        answers.setdefault(key[0], {})[key[1]] = row
        if row["result"] == claude_code.EQUIVALENT:
            accepted.add(key)
            findings.append(_note(marks[key], row))
        else:
            doubts[key] = f"the judge answered {row['result']}: {judge.escaped(str(row['reasoning']))}"
    findings += [_drift(mark) for key, mark in marks.items() if key not in marked]
    doubts = {
        key: f"its mark at {marks[key].path}:{marks[key].line} does not count: {why}" for key, why in doubts.items()
    }
    return Settled(frozenset(accepted), doubts, tuple(findings), {SLOT: answers} if answers else {})


def recorded(index: Index, levels: Mapping[str, str], slot: Mapping[str, object]) -> list[Finding]:
    """Return a note for each confirmed mark of a requirement that lint finds evidenced from the record."""
    return [
        _note(mark, row)
        for (req, fingerprint), mark in _marks(index)[0].items()
        if levels.get(req) == "evidenced" and (row := confirmed(slot, req, fingerprint)) is not None
    ]


def _ask(model: judge.Model | claude_code.ClaudeCode, key: _Key, text: str) -> tuple[str, str]:
    return model.equivalent(text) if isinstance(model, claude_code.ClaudeCode) else model.equivalent(*key, text)


def _marks(index: Index) -> tuple[dict[_Key, Mark], list[Finding]]:
    """Return each mark by its requirement and fingerprint, and a `duplicate` for each repeat."""
    marks: dict[_Key, Mark] = {}
    found = []
    for mark in (mark for item in index.defined.values() for mark in item.marks):
        key = str(mark.target), mark.fingerprint
        if (first := marks.setdefault(key, mark)) is not mark:
            message = f"`{key[0]}` already marks {key[1]} at {first.path}:{first.line}: keep one of the two marks"
            found.append(Finding(mark.path, mark.line, "earnest/duplicate", key[0], message))
    return marks, found


def _note(mark: Mark, row: Mapping[str, object]) -> Finding:
    """Say who marked what and why, and what the judge answered."""
    req, path, line = str(mark.target), str(row["path"]), int(str(row["line"]))
    before, after, reasoning = (judge.escaped(str(row[key])) for key in ("before", "after", "reasoning"))
    message = (
        f"`{req}` counts a surviving mutant as equivalent: it turns `{before}` into `{after}` at {path}:{line}; marked here"
        f" because: {judge.escaped(mark.reason)}; confirmed by the judge {row['model']}: {reasoning}"
    )
    common = {"method": "inspection", "subject": req, "question": "equivalent", "result": claude_code.EQUIVALENT}
    observations = (
        {**common, "author": "maintainer", "reasoning": mark.reason, "location": location(mark.path, mark.line)},
        {**common, "author": "judge", "reasoning": row["reasoning"], "location": location(path, line)},
    )
    return Finding(mark.path, mark.line, "earnest/equivalent", req, message, observations)


def _drift(mark: Mark) -> Finding:
    message = (
        f"no surviving mutant of `{mark.target}` has the fingerprint {mark.fingerprint}, so this mark counts for nothing:"
        " its code changed or a test now kills it; remove the mark, or write the line that the mutant's error prints"
    )
    return Finding(mark.path, mark.line, "earnest/equivalent-drift", str(mark.target), message)
