"""Judge: the questions each traced requirement with a statement asks, the model that answers them, and its observations (D14)."""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import asdict, dataclass, field, replace
from importlib.resources import files
from itertools import batched
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Literal, Protocol

from earnest import specs
from earnest.index import Index, Item, Override, Region, digest, line_count
from earnest.judge.change import (
    Comparison,
    Pair,
    Part,
    compare,
    diff,
    identified,
    judged_text,
    matches_scenario_ids,
    scenarios_reassigned,
    scenarios_removed,
    text_digest,
)
from earnest.reporter import VERSION, Finding, Record, canonical, location


if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    import anthropic
    from anthropic.types import OutputConfigParam


# The questions, and the artifact types whose regions each asks about.
KINDS = {"implemented": frozenset({"impl"}), "tested": frozenset({"utest", "itest"})}
QUESTIONS = tuple(KINDS)
_PROMPT = files(__package__).joinpath("prompt.txt").read_bytes()  # the bytes PROMPT_HASH names are the text sent
_CHANGE = files(__package__).joinpath("change.txt").read_bytes()
PROMPT_HASH = digest(_PROMPT)
MAX_TOKENS = 16000  # room for the thinking Opus 5.5 always does, and the verdict after it
_RESULTS = ("satisfied", "not-satisfied")


class JudgeError(Exception):
    """The judge cannot run: no model is named, its file cannot be read or is malformed, or an answer is missing."""


@dataclass(frozen=True)
class Verdict:
    """The judge's answer to one question: its result, its reasoning and the file and line it rests on."""

    result: str
    reasoning: str
    path: str
    line: int


@dataclass(frozen=True)
class Question:
    """One question about one requirement: `implemented` or `tested`, and the regions it asks about.

    The question text shows the item's statement, and `tagged` holds its code and test regions by question, both of
    which the text shows too. Each part of `diffs` is a changed region of `tagged`: its text is the diff that the
    question shows in place of the region's lines, and a region with no part is shown in full. Each part of `gone` is a
    region that no longer exists: its text is the diff that removes its lines, shown after the regions of its label.
    """

    item: Item
    kind: str
    tagged: Mapping[str, tuple[Region, ...]]
    diffs: tuple[Part, ...] = ()
    gone: tuple[Part, ...] = ()

    @property
    def regions(self) -> tuple[Region, ...]:
        """Return the regions this question asks about."""
        return self.tagged[self.kind]

    @property
    def subject(self) -> str:
        """Return the requirement's id."""
        return str(self.item.id)


class Model(Protocol):
    """A model that answers questions: the stub, or a real model."""

    @property
    def id(self) -> str:
        """Return the model's id, which a record entry carries."""

    def ask(self, question: Question) -> Verdict:
        """Return the verdict of a question."""

    def change(self, old: Item, new: Item, /) -> bool:
        """Return whether the new text of a requirement demands something that its old text did not."""


@dataclass(frozen=True)
class Stub:
    """The stub model: canned verdicts keyed by requirement id, then by question, and canned answers to the change question.

    It reads no prompt.
    """

    id: str
    answers: Mapping[str, Mapping[str, Verdict]]
    changes: Mapping[str, bool] = field(default_factory=dict)

    def ask(self, question: Question) -> Verdict:
        """Return the canned verdict of a question.

        Raises:
            JudgeError: the file holds no answer to it.
        """
        verdict = self.answers.get(question.subject, {}).get(question.kind)
        if verdict is None:
            msg = f"the stub model's file holds no answer to `{question.subject}` {question.kind}"
            raise JudgeError(msg)
        return verdict

    def change(self, _old: Item, new: Item, /) -> bool:
        """Return the canned answer to the change question of a requirement: true for yes.

        Raises:
            JudgeError: the file holds no `change` answer to it.
        """
        answer = self.changes.get(str(new.id))
        if answer is None:
            msg = f"the stub model's file holds no answer to `{new.id}` change"
            raise JudgeError(msg)
        return answer


@dataclass(frozen=True)
class Judgement:
    """What the judge layer adds: its findings, the observations of record and each requirement's trace level."""

    findings: list[Finding]
    observations: list[dict[str, object]]
    levels: dict[str, str]
    slot: dict[str, object]  # the record's `judge` slot as this run leaves it: one entry per requirement judged


def fingerprint(root: Path, found: Sequence[Region]) -> str:
    """Return the 12 hex digits that name the text of regions, whatever their paths, lines, order and line ends."""
    # a region runs to the next tag, so the blank lines at its end come and go with what follows it
    texts = [region_bytes(root, region).replace(b"\r\n", b"\n").rstrip() for region in found]
    # digests of one width keep the regions apart
    return digest("".join(sorted(map(digest, texts))).encode()).removeprefix("sha256:")[:12]


def region_bytes(root: Path, region: Region) -> bytes:
    """Return a region's lines from root's work tree; the record's region text and the question text both slice them here."""
    return b"\n".join((root / region.path).read_bytes().split(b"\n")[region.first - 1 : region.last])


def _kept(entry: object) -> Verdict | None:
    """Return an entry's saved verdict, or None when it is not one this release wrote."""
    try:
        return _verdict(entry)
    except (TypeError, KeyError):
        return None


def load_model(value: str | None, root: Path) -> Model:
    """Return the model `EARNEST_JUDGE` names: `stub:<path>` or `anthropic:<model>`.

    A stub's path is absolute or relative to the working directory, whatever root is. Root is the directory whose
    files the questions' regions name, which a real model reads into each question.

    Raises:
        JudgeError: the value is unset or names no known model, the file cannot be read or is not the object of
            canned verdicts, or the SDK's client cannot start.
    """
    if not value:
        msg = "earnest needs a model: set EARNEST_JUDGE to anthropic:<model> or stub:<path of a canned-verdict file>"
        raise JudgeError(msg)
    kind, _, path = value.partition(":")
    if kind == "anthropic" and path:
        return _claude(value, root)
    if kind != "stub" or not path:
        msg = f"EARNEST_JUDGE names no model Earnest knows: {value!r}; use anthropic:<model> or stub:<path>"
        raise JudgeError(msg)
    return _read_stub(Path(path))


def _claude(value: str, root: Path) -> Claude:
    """Return the `anthropic:` model; the SDK resolves its own credentials, and earnest reads no key.

    Raises:
        JudgeError: the SDK's client cannot start.
    """
    import anthropic  # noqa: PLC0415  # only an `anthropic:` value loads the SDK, so stub runs never import it

    try:
        client = anthropic.Anthropic()
    except anthropic.AnthropicError as error:
        msg = f"the model {value} cannot start: {error}"
        raise JudgeError(msg) from error
    return Claude(value, root, client)


# The verdict object the model is asked for through structured outputs: the stub's canned-verdict answer.
_SCHEMA: dict[str, object] = {
    "type": "object",
    "properties": {
        "result": {"type": "string", "enum": list(_RESULTS)},
        "reasoning": {"type": "string"},
        "location": {
            "type": "object",
            "properties": {"file": {"type": "string"}, "line": {"type": "integer"}},
            "required": ["file", "line"],
            "additionalProperties": False,
        },
    },
    "required": ["result", "reasoning", "location"],
    "additionalProperties": False,
}


# The change question's answer, through structured outputs: yes or no and a reasoning; the stub's `change` key holds
# the yes or no alone.
_CHANGE_SCHEMA: dict[str, object] = {
    "type": "object",
    "properties": {"answer": {"type": "string", "enum": ["yes", "no"]}, "reasoning": {"type": "string"}},
    "required": ["answer", "reasoning"],
    "additionalProperties": False,
}


SCHEMA_HASH = digest(canonical({"questions": list(QUESTIONS), "verdict": _SCHEMA, "change": _CHANGE_SCHEMA}).encode())
# Version 3 always used main specs and this exact protocol. A later schema must never inherit its answers.
_LEGACY_VERSION = 3
_LEGACY_SCHEMA = "sha256:67a07a2758603e802bfb48e7d7263547fbe87d9b84de7b152f5335e066542f16"


@dataclass(frozen=True)
class Claude:
    """A Claude model through the `anthropic` SDK; its id is the `EARNEST_JUDGE` value, verbatim."""

    id: str
    root: Path
    client: anthropic.Anthropic

    def ask(self, question: Question) -> Verdict:
        """Send the question's text and return the model's structured verdict.

        Raises:
            JudgeError: the API fails, the model refuses or stops early, or its reply is not a verdict.
        """
        text = question_text(self.root, question)  # built outside the try: earnest's own errors are not the model's
        asked = f"`{question.subject}` {question.kind}"
        return self._answer(asked, text, _SCHEMA, lambda data: _verdict(_from_line_one(data)))

    def change(self, old: Item, new: Item, /) -> bool:
        """Send the old and the new text of a requirement and return whether the model says its demand changed.

        Raises:
            JudgeError: the API fails, the model refuses or stops early, or its reply is not yes or no with a reasoning.
        """
        return self._answer(f"`{new.id}` change", change_text(old, new), _CHANGE_SCHEMA, _changed)

    def _answer[T](self, asked: str, text: str, schema: dict[str, object], read: Callable[[object], T]) -> T:
        """Send text with a schema for its answer, and return what `read` makes of the reply's JSON."""
        import anthropic  # noqa: PLC0415  # loaded already by load_model; named here for its error class

        # gating answer 3: effort is pinned in code, the answer comes through structured outputs, and no sampling
        # parameter is sent
        config: OutputConfigParam = {"effort": "high", "format": {"type": "json_schema", "schema": schema}}
        name = self.id.partition(":")[2]
        try:
            reply = self.client.messages.create(
                model=name,
                max_tokens=MAX_TOKENS,
                messages=[{"role": "user", "content": text}],
                output_config=config,
            )
        except (anthropic.AnthropicError, TypeError, ValueError) as error:
            # the SDK rejects a request unsent with a TypeError (no credentials) or a ValueError (max_tokens over the
            # non-streaming limit); its wording is not a contract, so every one of them cannot run
            msg = f"the model {self.id} cannot answer {asked}: {error}"
            raise JudgeError(msg) from error
        if reply.model != name:  # an alias: bind the entry to the model that answers
            msg = f"the model {self.id} answered {asked} as {reply.model}: set EARNEST_JUDGE=anthropic:{reply.model}"
            raise JudgeError(msg)
        if reply.stop_reason != "end_turn":  # a refusal, or a reply cut off at max_tokens
            msg = f"the model {self.id} stopped on {asked} with {reply.stop_reason}"
            raise JudgeError(msg)
        answered = "".join(block.text for block in reply.content if block.type == "text")
        try:
            return read(json.loads(answered))
        except (ValueError, TypeError, KeyError, RecursionError) as error:
            msg = f"the model {self.id} gave a malformed answer to {asked}: {error}"
            raise JudgeError(msg) from error


def _from_line_one(answer: object) -> object:
    """Return the reply with a line below 1 read as line 1: structured outputs cannot hold the model to a minimum."""
    if isinstance(answer, dict) and isinstance(where := answer.get("location"), dict):
        line = where.get("line")
        if isinstance(line, int) and not isinstance(line, bool) and line < 1:
            return {**answer, "location": {**where, "line": 1}}
    return answer


def question_text(root: Path, question: Question) -> str:
    """Return what one question sends: prompt.txt, then the question, the statement, the code and the tests.

    Each field is labelled. A region is its lines from root's files, or its diff when the question holds one, between
    a BEGIN line naming its `path:first-last` (escaped) and an END line; a diff's BEGIN line ends with `diff`. A region
    that is gone has no lines now, so its diff follows the regions of its label.
    """
    lines = ["", f"Question: {question.kind}", "Statement:", question.item.statement]
    for label, kind in (("Code regions:", "implemented"), ("Test regions:", "tested")):
        lines.append(label)
        shown = {(each.path, each.first, each.last): each for each in question.diffs if each.type in KINDS[kind]}
        for region in question.tagged[kind]:
            span = f"{escaped(region.path)}:{region.first}-{region.last}"
            if changed := shown.get((region.path, region.first, region.last)):
                lines += _block(f"{span} diff", changed.text.encode())
            else:
                lines += _block(span, region_bytes(root, region))
        for gone in question.gone:
            if gone.type in KINDS[kind]:
                lines += _block(f"{escaped(gone.path)}:{gone.first}-{gone.last} diff", gone.text.encode())
    return _PROMPT.decode("utf-8") + "\n".join(lines) + "\n"


def change_text(old: Item, new: Item) -> str:
    """Return what the change question sends: change.txt, then the old and the new text as blocks."""
    both = [
        "",
        "Old text:",
        *_block("old", judged_text(old).encode()),
        "New text:",
        *_block("new", judged_text(new).encode()),
    ]
    return _CHANGE.decode("utf-8") + "\n".join(both) + "\n"


def _block(name: str, data: bytes) -> list[str]:
    """Return an untrusted block: its lines between a BEGIN and an END line that carry a tag from their digest.

    The lines cannot forge the END, as they cannot know the tag.
    """
    tag = digest(data).removeprefix("sha256:")[:16]
    return [f"BEGIN {tag} {name}", data.decode(errors="replace"), f"END {tag}"]


def _read_stub(path: Path) -> Stub:
    """Return the stub model of a file of canned verdicts: its verdicts and its answers to the change question.

    Raises:
        JudgeError: the file cannot be read or is not the object of canned verdicts.
    """
    try:
        data = path.read_bytes()
        answers, changes = _answers(json.loads(data, object_pairs_hook=_unique))
        return Stub("stub:" + digest(data), answers, changes)
    except OSError as error:
        msg = f"the stub model's file cannot be read: {error}"
        raise JudgeError(msg) from error
    except (ValueError, TypeError, KeyError, RecursionError) as error:  # UnicodeDecodeError is a ValueError
        msg = f"the stub model's file {path} is not an object of canned verdicts: {error}"
        raise JudgeError(msg) from error


def _unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
    """Return the object of pairs; a key named twice raises, as json.loads would keep only the last."""
    if twice := sorted(key for key, count in Counter(key for key, _ in pairs).items() if count > 1):
        msg = f"it names {', '.join(map(escaped, twice))} more than once"
        raise ValueError(msg)
    return dict(pairs)


def _answers(data: object) -> tuple[dict[str, dict[str, Verdict]], dict[str, bool]]:
    if not isinstance(data, dict):
        msg = "the file is not a JSON object"
        raise TypeError(msg)
    answers: dict[str, dict[str, Verdict]] = {}
    changes: dict[str, bool] = {}
    for subject, asked in data.items():
        if not isinstance(asked, dict) or not set(asked) <= {*QUESTIONS, "change"}:
            msg = f"each requirement maps {', '.join(QUESTIONS)} or change to an answer, not {asked!r}"
            raise TypeError(msg)
        answers[str(subject)] = {kind: _verdict(answer) for kind, answer in asked.items() if kind != "change"}
        if "change" in asked:
            changes[str(subject)] = _yes(asked["change"])
    return answers, changes


def _yes(answer: object) -> bool:
    if answer not in ("yes", "no"):
        msg = f"the answer to the change question is yes or no, not {answer!r}"
        raise TypeError(msg)
    return answer == "yes"


def _changed(answer: object) -> bool:
    if not isinstance(answer, dict) or not isinstance(answer["reasoning"], str):
        msg = f"an answer to the change question is an object with an answer and a reasoning, not {answer!r}"
        raise TypeError(msg)
    return _yes(answer["answer"])


def _verdict(answer: object) -> Verdict:
    if not isinstance(answer, dict):
        msg = f"an answer is an object, not {answer!r}"
        raise TypeError(msg)
    result, reasoning, where = answer["result"], answer["reasoning"], answer["location"]
    if result not in _RESULTS or not isinstance(reasoning, str) or not isinstance(where, dict):
        msg = f"an answer has a result of {' or '.join(_RESULTS)}, a reasoning and a location: {answer!r}"
        raise TypeError(msg)
    path, line = where["file"], where["line"]
    if not isinstance(path, str) or not isinstance(line, int) or isinstance(line, bool) or line < 1:
        msg = f"a location is a file and a line from 1: {where!r}"
        raise TypeError(msg)
    return Verdict(result, reasoning, path, line)


def questions(index: Index, levels: Mapping[str, str]) -> list[Question]:
    """Return the two questions of each traced requirement with SHALL or MUST in its statement, in index order."""
    asked: list[Question] = []
    for item in index.defined.values():
        if item.shall and levels.get(str(item.id)) == "traced":
            tagged = {kind: regions(index, item, KINDS[kind]) for kind in QUESTIONS}
            asked.extend(Question(item, kind, tagged) for kind in QUESTIONS)
    return asked


def regions(index: Index, item: Item, kinds: frozenset[str]) -> tuple[Region, ...]:
    """Return the item's covered code or tagged test regions, in region order."""
    return tuple(_typed(index, item, kinds))


def _typed(index: Index, item: Item, kinds: frozenset[str]) -> dict[Region, str]:
    """Map each region to the type of the first link of the requested kinds in it."""
    found: dict[Region, str] = {}
    for tag in index.links:
        if tag.target == item.id and tag.type in kinds:
            for region in index.regions_at(tag.path, tag.line):
                if region.target == item.id:
                    found.setdefault(region, tag.type)
    return found


def _parts(root: Path, index: Index, item: Item) -> tuple[Part, ...]:
    """Return the item's code and test regions as a record entry keeps them: the tag's type, the lines and their text."""
    return tuple(
        Part(tag, region.path, region.first, region.last, region_bytes(root, region).decode(errors="replace"))
        for kind in QUESTIONS
        for region, tag in _typed(index, item, KINDS[kind]).items()
    )


def observation(question: Question, author: str, verdict: Verdict) -> dict[str, object]:
    """Return an observation of record: an inspection of one question, by the judge or the maintainer."""
    return {
        "method": "inspection",
        "subject": question.subject,
        "question": question.kind,
        "author": author,
        "result": verdict.result,
        "reasoning": verdict.reasoning,
        "location": location(verdict.path, verdict.line),
    }


type _Old = Mapping[tuple[str, str], tuple[Item, ...] | None]  # each spec file read from Git, by commit and path


@dataclass(frozen=True)
class _Plan:
    """One traced requirement against its record entry: its two questions, its regions now and what they changed."""

    questions: tuple[Question, ...]
    parts: tuple[Part, ...]
    entry: Mapping[str, object]
    compared: Comparison
    legacy: bool

    @property
    def needs_history(self) -> bool:
        """Verify edits and recover version 3 scenario IDs from the spec at the saved commit."""
        return self.compared.text == "changed" or (
            self.compared.text == "same" and self.legacy and bool(self.item.steps)
        )

    @property
    def item(self) -> Item:
        """Return the requirement."""
        return self.questions[0].item

    @property
    def commit(self) -> str | None:
        """Return the commit that a usable entry names."""
        commit = self.entry.get("commit")
        return commit if self.compared.text != "unusable" and isinstance(commit, str) else None


def judge(index: Index, levels: Mapping[str, str], model: Model, root: Path, record: Record) -> Judgement:
    """Ask each question that no standing override answers and no saved verdict answers; return what the run adds.

    The record's `judge` slot keeps one entry per requirement. A requirement whose text and regions are as its entry
    holds them asks nothing. One whose regions changed asks from diffs, and one whose text changed asks the model first
    whether its demand did. The slot this run leaves holds an entry for each requirement it judged, read from root's
    work tree, and Git gives the old text of a changed requirement.

    Raises:
        JudgeError: the model cannot answer a question.
        OSError: a code or test file cannot be read.
    """
    head = specs.head(root)
    plans = [_plan(root, index, model, record, group) for group in batched(questions(index, levels), len(QUESTIONS))]
    old = _old_texts(root, head, plans)
    standing, found = overrides(index)
    observations: list[dict[str, object]] = []
    satisfied: dict[str, int] = {}
    requirements: dict[str, object] = {}
    for plan in plans:
        before = _item_at(old, plan.commit, plan.item) if plan.needs_history else None
        full = _in_full(plan, before, model)
        # A removed scenario can leave both verdicts valid while invalidating a scenario-bound extension.
        keep_extensions = not full and (before is None or set(before.scenario_ids) == set(plan.item.scenario_ids))
        verdicts: dict[str, Verdict] = {}
        for question in plan.questions:
            override = standing.get((question.subject, question.kind))
            now = fingerprint(root, question.regions)
            if override is not None:
                observed = observation(
                    question, "maintainer", Verdict("satisfied", override.reason, override.path, override.line)
                )
                if override.fingerprint != now:
                    verdicts[question.kind] = _settle(plan, question, full, model)
                    rerun = observation(question, "judge", located(root, question, verdicts[question.kind]))
                    found.append(drift(override, now, observed, rerun))
            else:
                verdicts[question.kind] = _settle(plan, question, full, model)
                verdict = located(root, question, verdicts[question.kind])
                observed = observation(question, "judge", verdict)
                if verdict.result != "satisfied":
                    found.append(not_satisfied(question, verdict, now, observed))
            observations.append(observed)
            satisfied[question.subject] = satisfied.get(question.subject, 0) + (observed["result"] == "satisfied")
        requirements[str(plan.item.id)] = {
            **(plan.entry if keep_extensions else {}),
            "scope": "main",
            "schema": SCHEMA_HASH,
            "scenario_ids": list(plan.item.scenario_ids),
            "commit": _commit(plan, head, old),
            "text": text_digest(plan.item),
            "model": model.id,
            "prompt": PROMPT_HASH,
            "regions": [asdict(part) for part in plan.parts],
            "verdicts": {kind: _saved(verdict) for kind, verdict in verdicts.items()},
        }
    levels = {req: "judged" if satisfied.get(req) == len(QUESTIONS) else level for req, level in levels.items()}
    observations.sort(key=lambda each: (str(each["subject"]), str(each["question"])))
    return Judgement(found, observations, levels, {"requirements": requirements})


def compatible(entry: Mapping[str, object], version: int | None, item: Item) -> bool:
    """Check protocol fields before interpreting the entry. Only version 3 had implicit keys."""
    if not identified(item) or entry.get("prompt") != PROMPT_HASH:
        return False
    if version is None:
        return SCHEMA_HASH == _LEGACY_SCHEMA and entry.keys().isdisjoint({"scope", "schema", "scenario_ids"})
    if version == _LEGACY_VERSION:
        return (
            SCHEMA_HASH == _LEGACY_SCHEMA
            and entry.get("scope", "main") == "main"
            and entry.get("schema", _LEGACY_SCHEMA) == _LEGACY_SCHEMA
        )
    return (
        version == VERSION
        and entry.get("scope") == "main"
        and entry.get("schema") == SCHEMA_HASH
        and isinstance(entry.get("scenario_ids"), list)
    )


def _plan(root: Path, index: Index, model: Model, record: Record, group: Sequence[Question]) -> _Plan:
    """Return one requirement's questions and the comparison with its compatible entry, if any."""
    item = group[0].item
    saved = record.judge.get("requirements")
    raw = saved.get(str(item.id)) if isinstance(saved, dict) else None
    entry = raw if isinstance(raw, dict) else {}
    parts = _parts(root, index, item)
    usable = entry if compatible(entry, record.version, item) else None
    compared = compare(usable, item, model.id, PROMPT_HASH, parts)
    return _Plan(tuple(group), parts, entry, compared, record.version == _LEGACY_VERSION)


def _old_texts(root: Path, head: str | None, plans: Sequence[_Plan]) -> _Old:
    """Read, in one call, each spec file that a plan needs at a commit; map each commit and path to its items.

    Read the saved commit for changed text or missing legacy IDs. Read HEAD when it might supply a new
    commit for the current text and IDs. A pair that Git cannot give maps to None.
    """
    wanted: dict[tuple[str, str], None] = {}
    for plan in plans:
        if plan.commit and plan.needs_history:
            wanted[plan.commit, plan.item.path] = None
        if head and not (plan.compared.text == "same" and plan.commit == head):
            wanted[head, plan.item.path] = None
    pairs = list(wanted)
    return dict(zip(pairs, specs.items_at(root, pairs), strict=True)) if pairs else {}


def _item_at(old: _Old, commit: str | None, item: Item) -> Item | None:
    """Return the item with item's id from its spec file at a commit, when Git gave that file."""
    found = old.get((commit, item.path)) if commit else None
    matches = [each for each in found or () if each.id == item.id and each.path == item.path]
    return matches[0] if len(matches) == 1 and identified(matches[0]) else None


def _in_full(plan: _Plan, before: Item | None, model: Model) -> bool:
    """Return whether the requirement is judged in full: it has no usable entry or no old text, or its demand changed.

    The change question is asked here, when the text changed and more than scenarios were removed.
    """
    if not plan.needs_history:
        return plan.compared.text == "unusable"
    if before is None or text_digest(before) != plan.entry.get("text"):
        return True
    if not matches_scenario_ids(plan.entry, before):
        return True
    if plan.compared.text == "same":
        return before.scenario_ids != plan.item.scenario_ids
    if scenarios_reassigned(before, plan.item):
        return True
    return not scenarios_removed(before, plan.item) and model.change(before, plan.item)


def _settle(plan: _Plan, question: Question, full: bool, model: Model) -> Verdict:
    """Return the verdict of a question: the saved one while every region is the same, else the model's answer.

    The model gets the changed regions as diffs when the entry holds a verdict for the question, and every region in
    full when it holds none, or when the requirement is judged in full.
    """
    verdicts = plan.entry.get("verdicts")
    saved = _kept(verdicts.get(question.kind)) if isinstance(verdicts, dict) and not full else None
    if saved is None:
        return model.ask(question)
    pairs = plan.compared.pairs
    if all(pair.state == "same" for pair in pairs):
        return _moved(saved, pairs)
    return model.ask(replace(question, diffs=_diffs(pairs, "changed"), gone=_diffs(pairs, "removed")))


def _moved(verdict: Verdict, pairs: Sequence[Pair]) -> Verdict:
    """Return the verdict with its line moved with its region: the same lines below the region's first line."""
    for pair in pairs:
        if pair.old and pair.new and pair.old.path == verdict.path and pair.old.first <= verdict.line <= pair.old.last:
            return replace(verdict, line=verdict.line - pair.old.first + pair.new.first)
    return verdict


def _diffs(pairs: Sequence[Pair], state: Literal["changed", "removed"]) -> tuple[Part, ...]:
    """Return each pair in a state as a part that holds its diff, at the current lines, or at the old ones if gone."""
    return tuple(
        replace(
            shown := pair.new or pair.old,
            text=diff(pair.old.text, pair.new.text if pair.new else "", pair.old.first, shown.first),
        )
        for pair in pairs
        if pair.old and pair.state == state
    )


def _commit(plan: _Plan, head: str | None, old: _Old) -> str | None:
    """Return the commit of the new entry: HEAD when it holds the judged text, else the old commit while it holds it."""
    same = plan.compared.text == "same" and not plan.needs_history
    if head and ((same and plan.commit == head) or _has_text(old, head, plan.item)):
        return head
    if plan.commit and (same or _has_text(old, plan.commit, plan.item)):
        return plan.commit
    return None


def _has_text(old: _Old, commit: str, item: Item) -> bool:
    before = _item_at(old, commit, item)
    return before is not None and before.scenario_ids == item.scenario_ids and text_digest(before) == text_digest(item)


def _saved(verdict: Verdict) -> dict[str, object]:
    return {
        "result": verdict.result,
        "reasoning": verdict.reasoning,
        "location": {"file": verdict.path, "line": verdict.line},
    }


def located(root: Path, question: Question, verdict: Verdict) -> Verdict:
    """Return the verdict, at the item's heading when its location is no line of a file in root's work tree."""
    path = PurePosixPath(verdict.path)  # drops `.` parts and doubled slashes, keeps `..`
    parts = path.parts
    file = root / path
    try:  # a symlink anywhere on the path may point out of the tree, and an unreadable file is no location either
        inside = (
            bool(parts)
            and not path.is_absolute()
            and ".." not in parts
            and ".git" not in parts
            and file.is_file()
            and file.resolve() == root.resolve() / path
            and verdict.line <= line_count(file.read_bytes())
        )
    except OSError:
        inside = False
    if not inside:
        return replace(verdict, path=question.item.path, line=question.item.line)
    return replace(verdict, path=path.as_posix())


def overrides(index: Index) -> tuple[dict[tuple[str, str], Override], list[Finding]]:
    """Return the standing overrides by id and kind, and a `duplicate` for each repeat of an id and kind."""
    standing: dict[tuple[str, str], Override] = {}
    found: list[Finding] = []
    # an override under a duplicate of its item stands for nothing: only the defining item's overrides count
    defining = [each for each in index.items if index.defined.get(each.id.key) is each]
    for written in (override for each in defining for override in each.overrides):
        key = (str(written.target), written.kind)
        first = standing.setdefault(key, written)
        if first is not written:
            message = (
                f"`{written.target}` {written.kind} is already overridden at {first.path}:{first.line}:"
                " keep one of the two overrides"
            )
            found.append(Finding(written.path, written.line, "earnest/duplicate", key[0], message))
    return standing, found


def drift(written: Override, now: str, observed: Mapping[str, object], rerun: Mapping[str, object]) -> Finding:
    """Return `override-drift` at an override whose regions have the fingerprint now, with its observation and the rerun."""
    message = (
        f"the override of `{written.target}` {written.kind} drifted: it names the fingerprint {written.fingerprint}, and"
        f" what it is about now has {now}; the judge now answers {rerun['result']}; review the change, then write {now}"
        " in the override"
    )
    subject = str(written.target)
    return Finding(
        written.path, written.line, "earnest/override-drift", subject, message, observations=(observed, rerun)
    )


def not_satisfied(question: Question, verdict: Verdict, now: str, observed: Mapping[str, object]) -> Finding:
    """Return `judge-not-satisfied` at the verdict's location when a region asked about holds it, else at the item's heading."""
    inside = any(_holds(region, verdict.path, verdict.line) for region in question.regions)
    path, line = (verdict.path, verdict.line) if inside else (question.item.path, question.item.line)
    message = (
        f"the judge answered `{question.subject}` {question.kind} with not-satisfied (an override of it names the"
        f" fingerprint {now}): {escaped(verdict.reasoning)}"
    )
    return Finding(path, line, "earnest/judge-not-satisfied", question.subject, message, observations=(observed,))


def escaped(text: str) -> str:
    """Return the model's text with each control character, a newline or an ANSI escape, written as its escape."""
    return "".join(character if character.isprintable() else ascii(character)[1:-1] for character in text)


def _holds(region: Region, path: str, line: int) -> bool:
    return region.path == path and region.first <= line <= region.last
