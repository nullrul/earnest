"""A person's marks and the proved models, which only the judge's confirmation lets count.

An `Equivalent` mark stops one surviving mutant from counting, for every requirement that measures it. An `Unmutable`
mark clears the error of the one requirement that holds it, whose measured code holds nothing to mutate. A model, whose
proof Lean accepted, needs the judge's confirmation that it states its requirement.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from functools import partial
from importlib.resources import files
from typing import TYPE_CHECKING

from earnest import judge
from earnest.index import Region, digest, line_count, shaped
from earnest.judge import claude_code
from earnest.judge.change import _statement, _steps, judged_text
from earnest.reporter import REJECTIONS, Finding, canonical


if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence
    from pathlib import Path

    from earnest.evidence import Mutant
    from earnest.index import Index, Mark
    from earnest.proof import Model


_PROMPT = files(__package__).joinpath("equivalent.txt").read_text(encoding="utf-8")
_UNMUTABLE_PROMPT = files(__package__).joinpath("unmutable.txt").read_text(encoding="utf-8")
_MODEL_PROMPT = files(__package__).joinpath("model.txt").read_text(encoding="utf-8")
# The keys of the saved confirmations in the record's `judge` slot. Older records hold rejections there too.
SLOT = "equivalents"
UNMUTABLE = "unmutable"
MODELS = "models"
_ROW = {**dict.fromkeys(("model", "question", "result", "reasoning", "path"), str), "line": int}
# lint reads an answer about a mutant, so that one also names the question's rules; the digest of `question` covers them
_SAVED = {SLOT: {**_ROW, "prompt": str, "before": str, "after": str}, UNMUTABLE: _ROW, MODELS: _ROW}
_REJECTS = {SLOT: "not-equivalent", UNMUTABLE: "not-satisfied", MODELS: "not-satisfied"}

type _Key = tuple[str, str]  # a requirement and a mutant's fingerprint
# saved answers: confirmations by requirement and fingerprint, rejections by judge and question
type _Rows = dict[str, dict[str, dict[str, object]]]


@dataclass(frozen=True)
class Settled:
    """What the marks came to: what no longer counts, why other marks do not hold, and what to report and save.

    `confirmed` names mutants and `cleared` requirements. `errors` are the findings of the requirements that are not
    cleared or whose model is not confirmed, and `failure` is the request to Claude Code after which no other one is sent.
    `said` holds what the judge answered about each requirement's model, if it was asked.
    """

    confirmed: frozenset[_Key] = frozenset()
    doubts: Mapping[_Key, str] = field(default_factory=dict)
    findings: tuple[Finding, ...] = ()
    slot: Mapping[str, object] = field(default_factory=dict)
    cleared: frozenset[str] = frozenset()
    errors: tuple[Finding, ...] = ()
    failure: str = ""
    said: Mapping[str, str] = field(default_factory=dict)


def question_text(root: Path, mutant: Mutant) -> str:
    """Render the file as it is, then the original and the mutated code. The maintainer's reason stays out of it."""
    change = mutant.change
    if change is None:
        raise ValueError(f"{mutant.key} holds no code to compare")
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


def _protocol() -> str:
    """Identify the question's rules and the answer's schema, so that lint can tell an answer to an older question."""
    return digest((_PROMPT + canonical(claude_code.EQUIVALENT_SCHEMA)).encode())


def saved(slot: Mapping[str, object] | None, req: str, fingerprint: str, kind: str = SLOT) -> dict[str, object] | None:
    """Return a well-formed saved answer to one mark, or None."""
    row: object = slot
    for key in (kind, req, fingerprint):
        row = row.get(key) if isinstance(row, dict) else None
    return row if isinstance(row, dict) and _well_formed(row, kind) else None


def _well_formed(row: Mapping[str, object], kind: str) -> bool:
    return (
        shaped(row, _SAVED[kind])
        # the citation of a verdict is checked against the tests where it is reused
        and (
            kind != SLOT
            or claude_code.validated_equivalence({key: row[key] for key in ("result", "reasoning")}) is not None
        )
    )


def _same(slot: Mapping[str, object], fingerprint: str, asked: Mapping[str, object]) -> dict[str, object] | None:
    """Return the saved answer of one judge to one question, from any requirement."""
    rows = slot.get(SLOT)
    found = (
        row
        for req in (rows if isinstance(rows, dict) else ())
        if (row := saved(slot, req, fingerprint)) is not None
        and (row["model"], row["question"]) == (asked["model"], asked["question"])
    )
    return next(found, None)


def confirmed(slot: Mapping[str, object] | None, req: str, fingerprint: str) -> dict[str, object] | None:
    """Return the answer that a requirement's result rests on, if it confirms the mark and nothing speaks against it.

    It must follow today's rules and come from the verdicts' judge. A rejection of the same question by that judge
    outweighs it, wherever the record holds it.
    """
    row = saved(slot, req, fingerprint)
    entries = slot.get("requirements") if slot is not None else None
    entry = entries.get(req) if isinstance(entries, dict) else None
    if (
        slot is None
        or row is None
        or row["prompt"] != _protocol()
        or not isinstance(entry, dict)
        or row["model"] != entry.get("model")
        or row["result"] != claude_code.EQUIVALENT
        or _refusal(rejections(slot), row) is not None
    ):
        return None
    return row


def rejections(slot: Mapping[str, object]) -> _Rows:
    """Return every rejection that a record holds, by judge and question.

    None is ever dropped: whatever a mark, its requirement, its file or the judge became since, the same question can come
    back. Earlier records kept rejections among the other answers, so those parts are read as well.
    """
    kept: _Rows = {}
    for part in (REJECTIONS, SLOT, UNMUTABLE):
        table = slot.get(part)
        for rows in table.values() if isinstance(table, dict) else ():
            for row in rows.values() if isinstance(rows, dict) else ():
                if isinstance(row, dict) and any(
                    _well_formed(row, kind) and row["result"] == rejects for kind, rejects in _REJECTS.items()
                ):
                    _refuse(kept, row)
    return kept


def _refuse(refused: _Rows, row: dict[str, object]) -> None:
    refused.setdefault(str(row["model"]), {}).setdefault(str(row["question"]), row)


def _refusal(refused: _Rows, asked: Mapping[str, object]) -> dict[str, object] | None:
    """Return the rejection by the same judge of the same question."""
    return refused.get(str(asked["model"]), {}).get(str(asked["question"]))


def _slot(kind: str, answers: _Rows, refused: _Rows) -> dict[str, object]:
    return {key: rows for key, rows in ((kind, answers), (REJECTIONS, refused)) if rows}


def fingerprints(index: Index) -> frozenset[str]:
    """Return what the `Equivalent` marks of all requirements name: one mark counts wherever its mutant is measured."""
    return frozenset(mark.fingerprint for item in index.defined.values() for mark in item.marks if not mark.unmutable)


def settle(  # noqa: PLR0913 - the marks' inputs, and the failure that the models may have left
    root: Path,
    index: Index,
    survivors: Sequence[Mutant],
    model: judge.Model | claude_code.ClaudeCode,
    slot: Mapping[str, object],
    *,
    failure: str = "",
) -> Settled:
    """Ask once about each marked survivor that no saved answer of the same judge about the same text covers.

    The question names no requirement, so its answer holds for each one that measures the mutant, and is saved under each.
    A rejected question is never asked again. One without a usable answer leaves its mutant counting, so it never stops
    the check. After a failed request to Claude Code no other one is sent. One mark covers survivors that make the
    identical change. A mark that different changes answer to, in the lines of one requirement or of several, names none
    of them, so it is not asked about.

    Raises:
        OSError: a marked file cannot be read.
    """
    marks, findings = _marks(index, unmutable=False)
    named = _named(marks)
    accepted: set[_Key] = set()
    doubts: dict[_Key, str] = {}
    answers: _Rows = {}
    refused = rejections(slot)
    alive: dict[str, list[Mutant]] = {}
    for each in survivors if named else ():
        if (fingerprint := each.fingerprint) in named:
            alive.setdefault(fingerprint, []).append(each)
    for fingerprint, found in alive.items():
        mutant, holders = found[0], named[fingerprint]
        reqs = dict.fromkeys(each.subject for each in found)  # they measure it, whether or not they mark it
        if (count := len({(each.path, each.line, each.change) for each in found})) > 1:
            why = f"{count} different changes share this fingerprint, and a mark must name exactly one"
        else:
            text = question_text(root, mutant)
            question = digest((text + canonical(claude_code.EQUIVALENT_SCHEMA)).encode())
            asked = {"model": model.id, "prompt": _protocol(), "question": question}
            ask = partial(_ask, model, (str(holders[0].target), fingerprint), text)
            held = _refusal(refused, asked) or _same(slot, fingerprint, asked)
            row, why, failure = _answer(held, asked, ask, failure)
            if row is not None:
                before, after = mutant.edit
                row = {**row, "path": mutant.path, "line": mutant.line, "before": before, "after": after}
                if row["result"] == claude_code.EQUIVALENT:
                    for req in reqs:
                        answers.setdefault(req, {})[fingerprint] = row
                    accepted.update((req, fingerprint) for req in reqs)
                    findings.append(_note(holders, row))
                    continue
                _refuse(refused, row)
                why = f"the judge answered {row['result']}: {judge.escaped(str(row['reasoning']))}"
        for req in reqs:
            mark = marks.get((req, fingerprint), holders[0])
            doubts[req, fingerprint] = f"its mark at {mark.path}:{mark.line} does not count: {why}"
    findings += [_drift(mark) for mark in marks.values() if mark.fingerprint not in alive]
    return Settled(frozenset(accepted), doubts, tuple(findings), _slot(SLOT, answers, refused), failure=failure)


def settle_unmutable(  # noqa: PLR0913 - the same inputs as `settle`, and the failure that it may have left
    root: Path,
    index: Index,
    errors: Sequence[Finding],
    model: judge.Model | claude_code.ClaudeCode,
    slot: Mapping[str, object],
    *,
    failure: str,
) -> Settled:
    """Ask about each marked requirement among errors, those of code with nothing to mutate, and clear the confirmed.

    A mark names the fingerprint of the measured code, so any change to that code voids it. The other errors say which
    line marks the requirement, or why its mark does not count. The maintainer's reason stays out of the question, so
    that no wording of it can win an answer. A saved answer is matched without line numbers, so a moved line asks nothing.
    A rejected question is never asked again, and it can be the question of several requirements.

    Raises:
        OSError: a tagged file cannot be read.
    """
    marks, findings = _marks(index, unmutable=True)
    answers: _Rows = {}
    refused = rejections(slot)
    items = {str(item.id): item for item in index.defined.values()}
    cleared: set[str] = set()
    used: set[_Key] = set()
    kept: list[Finding] = []
    asked_about: list[tuple[Finding, Mark, str, dict[str, str], dict[str, object] | None, str]] = []
    for error in errors:
        item = items[error.subject]
        code, tests = (judge.regions(index, item, judge.KINDS[kind]) for kind in judge.QUESTIONS)
        key = error.subject, judge.fingerprint(root, code)
        if (mark := marks.get(key)) is None:
            advice = (
                "if no such test can exist, a person can put this line with their reason into the requirement's text and"
                f" the judge checks it: `**Unmutable**: {key[0]} at {key[1]}, <reason>`"
            )
            kept.append(replace(error, message=f"{error.message}; {advice}"))
            continue
        used.add(key)
        question = judge.Question(item, "tested", {"implemented": code, "tested": tests})
        text = _UNMUTABLE_PROMPT + "\n".join(["", *judge.shown_blocks(root, question)]) + "\n"
        # not `text`, whose block names carry line numbers
        content = [_UNMUTABLE_PROMPT, claude_code._SCHEMA, judged_text(item)]
        content += [judge.region_digests(root, found) for found in (code, tests)]
        asked = {"model": model.id, "question": digest(canonical(content).encode())}
        # a rejection stands wherever its citation went, a confirmation only while it cites a tagged test
        held = _refusal(refused, asked)
        if held is None and (row := saved(slot, *key, UNMUTABLE)) is not None and _cites(row, tests):
            held = row
        row, why, failure = _answer(held, asked, partial(_ask_cited, model.unmutable, key[0], text, tests), failure)
        if row is not None and row["result"] == _REJECTS[UNMUTABLE]:
            _refuse(refused, row)
        asked_about.append((error, mark, key[1], asked, row, why))
    # only now, because requirements with the same text, code and tests share a question that a later one can lose
    for error, mark, fingerprint, asked, answer, why in asked_about:
        row = _refusal(refused, asked) or answer
        if row is not None and row["result"] != _REJECTS[UNMUTABLE]:
            answers.setdefault(error.subject, {})[fingerprint] = row
            cleared.add(error.subject)
            findings.append(_cleared_note(mark, row))
            continue
        reason = why if row is None else f"the judge answered {row['result']}: {judge.escaped(str(row['reasoning']))}"
        message = f"{error.message}; its mark at {mark.path}:{mark.line} does not count: {reason}"
        kept.append(replace(error, message=message))
    findings += [_stale(mark) for key, mark in marks.items() if key not in used]
    return Settled(
        findings=tuple(findings),
        slot=_slot(UNMUTABLE, answers, refused),
        cleared=frozenset(cleared),
        errors=tuple(kept),
        failure=failure,
    )


def model_text(model: Model) -> str:
    """Render the requirement, the model file and its outputs. The code, the tests and the proof stay out."""
    item = model.item
    lines = ["", "Requirement:", *judge._block("statement", _statement(item).encode())]
    for scenario, steps in zip(item.scenario_ids, _steps(item), strict=True):
        lines += judge._block(scenario, "\n".join(steps).encode())
    lines += ["Model file:", *judge._block(judge.escaped(model.path), model.text.encode())]
    outputs = "\n".join(map(json.dumps, model.answers))
    lines += ["Outputs that Lean computed:", *judge._block("outputs", outputs.encode())]
    return _MODEL_PROMPT + "\n".join(lines) + "\n"


def settle_models(
    models: Sequence[Model], by: judge.Model | claude_code.ClaudeCode, slot: Mapping[str, object]
) -> Settled:
    """Ask once about each proved model that no saved answer of the same judge to the same question covers."""
    answers: _Rows = {}
    refused = rejections(slot)
    errors: list[Finding] = []
    said: dict[str, str] = {}
    failure = ""
    for model in models:
        item, path = model.item, model.path
        req = str(item.id)
        regions = (Region(item.id, path, 1, line_count(model.text.encode())),)
        text = model_text(model)
        asked = {"model": by.id, "question": digest((text + canonical(claude_code._SCHEMA)).encode())}
        held = _refusal(refused, asked)
        if held is None and (row := saved(slot, req, asked["question"], MODELS)) is not None and _cites(row, regions):
            held = row
        earlier = failure
        row, why, failure = _answer(held, asked, partial(_ask_cited, by.confirm, req, text, regions), failure)
        if row is None:
            if not earlier:
                said[req] = f"The judge {by.id} gave no usable answer on whether the model states `{req}`."
            message = f"`{req}` has a model in {path} that no judge confirmed: {why}"
        elif row["result"] == _REJECTS[MODELS]:
            _refuse(refused, row)
            said[req] = f"The judge {by.id} refused the model as a statement of `{req}`."
            message = (
                f"`{req}` has a model that the judge refused, at {path}:{row['line']}:"
                f" {judge.escaped(str(row['reasoning']))}; make the model state the requirement, which is a new question"
            )
        else:
            answers[req] = {asked["question"]: row}
            said[req] = f"The judge {by.id} confirmed that the model states `{req}`."
            continue
        errors.append(Finding(item.path, item.line, "earnest/evidence-failed", req, message))
    return Settled(slot=_slot(MODELS, answers, refused), errors=tuple(errors), failure=failure, said=said)


def recorded(index: Index, levels: Mapping[str, str], slot: Mapping[str, object]) -> list[Finding]:
    """Return a note for each confirmed mark on which a requirement rests that lint finds evidenced from the record."""
    evidenced = [req for req, level in levels.items() if level == "evidenced"]
    return [
        _note(holders, row)
        for fingerprint, holders in _named(_marks(index, unmutable=False)[0]).items()
        if (row := next(filter(None, (confirmed(slot, req, fingerprint) for req in evidenced)), None)) is not None
    ]


def _answer(
    held: dict[str, object] | None,
    asked: Mapping[str, str],
    ask: Callable[[], Mapping[str, object]],
    failure: str,
) -> tuple[dict[str, object] | None, str, str]:
    """Return the saved answer of the same judge to the same question, or a fresh one.

    Without one return why, and after a request to Claude Code failed, that failure, which stops the later ones.
    """
    if held is not None and (held["model"], held["question"]) == (asked["model"], asked["question"]):
        return held, "", failure
    if failure:
        return None, f"the judge was not asked, because an earlier request failed: {failure}", failure
    try:
        return {**asked, **ask()}, "", ""
    except (claude_code.CLIError, judge.JudgeError) as error:
        failed = str(error) if isinstance(error, claude_code.CLIError) else ""
        return None, f"the judge gave no usable answer: {error}", failed


def _ask(model: judge.Model | claude_code.ClaudeCode, key: _Key, text: str) -> dict[str, object]:
    return dict(zip(("result", "reasoning"), model.equivalent(*key, text), strict=True))


def _ask_cited(
    ask: Callable[[str, str, Sequence[Region]], tuple[str, str, str, int]], req: str, text: str, cited: Sequence[Region]
) -> dict[str, object]:
    return dict(zip(("result", "reasoning", "path", "line"), ask(req, text, cited), strict=True))


def _answered(row: Mapping[str, object]) -> judge.Verdict:
    """Return the judge's answer that a saved row holds."""
    return judge.Verdict(str(row["result"]), str(row["reasoning"]), str(row["path"]), int(str(row["line"])))


def _cites(row: Mapping[str, object], tests: Sequence[Region]) -> bool:
    """Check a saved verdict as a fresh one is checked: its result, its reasoning and a citation in the tests."""
    return claude_code.validated_verdict(judge._saved(_answered(row)), tests) is not None


def _observations(kind: str, marks: Sequence[Mark], row: Mapping[str, object]) -> tuple[dict[str, object], ...]:
    """Return what each maintainer said in a mark, then what the judge answered."""
    answer = _answered(row)
    said = [
        (mark.target, "maintainer", replace(answer, reasoning=mark.reason, path=mark.path, line=mark.line))
        for mark in marks
    ]
    said.append((marks[0].target, "judge", answer))
    return tuple(judge.observation(str(target), kind, author, verdict) for target, author, verdict in said)


def _marks(index: Index, *, unmutable: bool) -> tuple[dict[_Key, Mark], list[Finding]]:
    """Return each mark of one sort by its requirement and fingerprint, and a `duplicate` for each repeat."""
    marks: dict[_Key, Mark] = {}
    found = []
    for mark in (mark for item in index.defined.values() for mark in item.marks if mark.unmutable == unmutable):
        key = str(mark.target), mark.fingerprint
        if (first := marks.setdefault(key, mark)) is not mark:
            message = f"`{key[0]}` already marks {key[1]} at {first.path}:{first.line}: keep one of the two marks"
            found.append(Finding(mark.path, mark.line, "earnest/duplicate", key[0], message))
    return marks, found


def _named(marks: Mapping[_Key, Mark]) -> dict[str, list[Mark]]:
    """Group the marks of all requirements by the mutant that they name."""
    named: dict[str, list[Mark]] = {}
    for mark in marks.values():
        named.setdefault(mark.fingerprint, []).append(mark)
    return named


def _note(marks: Sequence[Mark], row: Mapping[str, object]) -> Finding:
    """Say who marked one mutant and why, and what the judge answered: one note, however many marks name it."""
    first, *others = marks
    req, path, line = str(first.target), str(row["path"]), int(str(row["line"]))
    before, after, reasoning = (judge.escaped(str(row[key])) for key in ("before", "after", "reasoning"))
    also = "".join(
        f"; `{mark.target}` marks it too at {mark.path}:{mark.line} because: {judge.escaped(mark.reason)}"
        for mark in others
    )
    message = (
        f"`{req}` marks a surviving mutant that counts as equivalent for every requirement that measures it: it turns"
        f" `{before}` into `{after}` at {path}:{line}; marked here because: {judge.escaped(first.reason)}{also};"
        f" confirmed by the judge {row['model']}: {reasoning}"
    )
    observations = _observations("equivalent", marks, row)
    return Finding(first.path, first.line, "earnest/equivalent", req, message, observations)


def _drift(mark: Mark) -> Finding:
    message = (
        f"no surviving mutant of any requirement has the fingerprint {mark.fingerprint}, so this mark counts for nothing:"
        " its code changed or a test now kills it; remove the mark, or write the line that the mutant's error prints"
    )
    return Finding(mark.path, mark.line, "earnest/equivalent-drift", str(mark.target), message)


def _cleared_note(mark: Mark, row: Mapping[str, object]) -> Finding:
    """Say that a mark cleared its requirement's error, why it was marked and what the judge answered."""
    req, path, line = str(mark.target), str(row["path"]), int(str(row["line"]))
    message = (
        f"`{req}` stays judged, never evidenced: its measured code holds nothing that mutation testing can change, and"
        f" this mark clears the error; marked here because: {judge.escaped(mark.reason)}; confirmed by the judge"
        f" {row['model']}, which cites {judge.escaped(path)}:{line}: {judge.escaped(str(row['reasoning']))}"
    )
    observations = _observations(UNMUTABLE, [mark], row)
    return Finding(mark.path, mark.line, "earnest/unmutable", req, message, observations)


def _stale(mark: Mark) -> Finding:
    message = (
        f"`{mark.target}` has no error of code with nothing to mutate under the fingerprint {mark.fingerprint}, so this"
        " mark counts for nothing: its code changed, or mutation testing now finds code to change or another error there;"
        " remove the mark, or write the line that the error prints"
    )
    return Finding(mark.path, mark.line, "earnest/unmutable-drift", str(mark.target), message)
