"""Judge: the questions each traced requirement with a statement asks, the model that answers them, and its observations (D14)."""

from __future__ import annotations

import json
import re
from collections import Counter
from contextvars import ContextVar
from dataclasses import asdict, dataclass, field, replace
from importlib.resources import files
from itertools import batched
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Literal, Protocol

from earnest import specs
from earnest.index import Index, Item, Override, Region, digest, line_count
from earnest.judge import claude_code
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
    from collections.abc import Mapping, Sequence


# The questions, and the artifact types whose regions each asks about.
KINDS = {"implemented": frozenset({"impl"}), "tested": frozenset({"utest", "itest"})}
QUESTIONS = tuple(KINDS)
_PROMPT = files(__package__).joinpath("prompt.txt").read_bytes()  # the bytes PROMPT_HASH names are the text sent
_CHANGE = files(__package__).joinpath("change.txt").read_bytes()
PROMPT_HASH = digest(_PROMPT)
_CLI_SELECTOR = re.compile(r"claude-code:claude-[a-z0-9]+(?:[.-][a-z0-9]+)*")
_RESULTS = ("satisfied", "not-satisfied")

# Only the supervised check installs a destination, scoped to this invocation.
completed_pairs: ContextVar[list[dict[str, object]] | None] = ContextVar("earnest_completed_pairs", default=None)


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

    The question text shows the item's statement and scenario steps together with both sets of code and test regions
    in `tagged`. Each part of `diffs` is a changed region of `tagged`: its text is the diff that the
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
    """The offline protocol for stubs and recording models."""

    @property
    def id(self) -> str:
        """Return the model's id, which a record entry carries."""

    def ask(self, question: Question) -> Verdict:
        """Return the verdict of a question."""

    def change(self, old: Item, new: Item, /) -> bool:
        """Return whether the new text of a requirement demands something that its old text did not."""

    def equivalent(self, subject: str, fingerprint: str, text: str, /) -> tuple[str, str]:
        """Return the result and reasoning about one marked mutant of a requirement."""

    def unmutable(self, subject: str, text: str, tests: Sequence[Region], /) -> tuple[str, str, str, int]:
        """Return the verdict on a requirement's marked code, which cites a line of tests."""


type _Judge = Model | claude_code.ClaudeCode


@dataclass(frozen=True)
class Stub:
    """The stub model: canned verdicts keyed by requirement id, then by question, and canned answers to the change question.

    Its answers about marked mutants are keyed by requirement id, then by fingerprint, and those about marked code by
    requirement id. Both are checked when asked for. It reads no prompt.
    """

    id: str
    answers: Mapping[str, Mapping[str, Verdict]]
    changes: Mapping[str, bool] = field(default_factory=dict)
    equivalents: Mapping[str, Mapping[str, object]] = field(default_factory=dict)
    unmutables: Mapping[str, object] = field(default_factory=dict)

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

    def equivalent(self, subject: str, fingerprint: str, _text: str, /) -> tuple[str, str]:
        """Return the canned answer about one marked mutant.

        Raises:
            JudgeError: the file holds no answer to it, or a malformed one.
        """
        held = self.equivalents.get(subject, {})
        if fingerprint not in held:
            msg = f"the stub model's file holds no answer to `{subject}` equivalent {fingerprint}"
            raise JudgeError(msg)
        fields = claude_code.validated_equivalence(held[fingerprint])
        if fields is None:
            msg = f"the stub model's file holds a malformed answer to `{subject}` equivalent {fingerprint}"
            raise JudgeError(msg)
        return fields

    def unmutable(self, subject: str, _text: str, tests: Sequence[Region], /) -> tuple[str, str, str, int]:
        """Return the canned verdict on a requirement's marked code.

        Raises:
            JudgeError: the file holds no answer to it, or a malformed one.
        """
        if subject not in self.unmutables:
            msg = f"the stub model's file holds no answer to `{subject}` unmutable"
            raise JudgeError(msg)
        fields = claude_code.validated_verdict(self.unmutables[subject], tests)
        if fields is None:
            msg = f"the stub model's file holds a malformed answer to `{subject}` unmutable"
            raise JudgeError(msg)
        return fields


@dataclass(frozen=True)
class Judgement:
    """What the judge layer adds: its findings, the observations of record and each requirement's trace level."""

    findings: list[Finding]
    observations: list[dict[str, object]]
    levels: dict[str, str]
    slot: dict[str, object]  # the record's `judge` slot as this run leaves it: one entry per requirement judged


def region_digests(root: Path, found: Sequence[Region]) -> list[str]:
    """Return a digest of the text of each region, whatever its path, lines, order and line ends."""
    # a region runs to the next tag, so the blank lines at its end come and go with what follows it
    return sorted(digest(region_bytes(root, region).replace(b"\r\n", b"\n").rstrip()) for region in found)


def fingerprint(root: Path, found: Sequence[Region]) -> str:
    """Return the 12 hex digits that name the text of regions, whatever their paths, lines, order and line ends."""
    # digests of one width keep the regions apart
    return digest("".join(region_digests(root, found)).encode()).removeprefix("sha256:")[:12]


def region_bytes(root: Path, region: Region) -> bytes:
    """Return a region's lines from root's work tree; the record's region text and the question text both slice them here."""
    return b"\n".join((root / region.path).read_bytes().split(b"\n")[region.first - 1 : region.last])


def load_model(value: str | None, root: Path) -> _Judge:  # noqa: ARG001 - preserve the public call signature
    """Select the configured judge without launching a process. Stub paths are relative to the working directory.

    Raises:
        JudgeError: the selector is missing or invalid, or the stub file is unreadable or malformed.
    """
    if value and _CLI_SELECTOR.fullmatch(value):
        return claude_code.ClaudeCode(value)
    kind, _, path = (value or "").partition(":")
    if kind == "stub" and path:
        return _read_stub(Path(path))
    msg = "set EARNEST_JUDGE to claude-code:<full-id> or stub:<path>"
    raise JudgeError(msg)


_LEGACY_VERSION = 3
_LEGACY_SCHEMA = "sha256:67a07a2758603e802bfb48e7d7263547fbe87d9b84de7b152f5335e066542f16"
# Pin the stub's unchanged single-answer protocol independently of revisions to the CLI batch format.
SCHEMA_HASH = _LEGACY_SCHEMA
CLI_SCHEMA_HASH = digest(canonical(claude_code.protocol(QUESTIONS, digest(_CHANGE))).encode())


def question_text(root: Path, question: Question) -> str:
    """Render the question with the statement and all scenario steps, then the code and tests.

    Each field is labelled. A region is its lines from root's files, or its diff when the question holds one, between
    a BEGIN line naming its `path:first-last` (escaped) and an END line; a diff's BEGIN line ends with `diff`. A region
    that is gone has no lines now, so its diff follows the regions of its label.
    """
    lines = ["", f"Question: {question.kind}", *shown_blocks(root, question)]
    return _PROMPT.decode("utf-8") + "\n".join(lines) + "\n"


def shown_blocks(root: Path, question: Question) -> list[str]:
    """Return the requirement, code and test blocks of a question."""
    lines = ["Requirement:", *_block("requirement", judged_text(question.item).encode())]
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
    return lines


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
        return Stub("stub:" + digest(data), *_answers(json.loads(data, object_pairs_hook=_unique)))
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


def _answers(
    data: object,
) -> tuple[dict[str, dict[str, Verdict]], dict[str, bool], dict[str, dict[str, object]], dict[str, object]]:
    if not isinstance(data, dict):
        msg = "the file is not a JSON object"
        raise TypeError(msg)
    answers: dict[str, dict[str, Verdict]] = {}
    changes: dict[str, bool] = {}
    equivalents: dict[str, dict[str, object]] = {}
    unmutables: dict[str, object] = {}
    for subject, asked in data.items():
        if not isinstance(asked, dict) or not set(asked) <= {*QUESTIONS, "change", "equivalent", "unmutable"}:
            names = ", ".join(QUESTIONS)
            msg = f"each requirement maps {names}, change, equivalent or unmutable to an answer, not {asked!r}"
            raise TypeError(msg)
        answers[str(subject)] = {kind: _verdict(answer) for kind, answer in asked.items() if kind in KINDS}
        if "change" in asked:
            changes[str(subject)] = _yes(asked["change"])
        if "equivalent" in asked:
            if not isinstance(asked["equivalent"], dict):
                msg = f"equivalent maps fingerprints to answers, not {asked['equivalent']!r}"
                raise TypeError(msg)
            equivalents[str(subject)] = asked["equivalent"]
        if "unmutable" in asked:
            unmutables[str(subject)] = asked["unmutable"]
    return answers, changes, equivalents, unmutables


def _yes(answer: object) -> bool:
    if answer not in ("yes", "no"):
        msg = f"the answer to the change question is yes or no, not {answer!r}"
        raise TypeError(msg)
    return answer == "yes"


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
    paths: tuple[str, ...]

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


def judge(index: Index, levels: Mapping[str, str], model: _Judge, root: Path, record: Record) -> Judgement:
    """Ask each question that no standing override answers and no saved verdict answers; return what the run adds.

    The record's `judge` slot keeps one entry per requirement. A requirement whose text and regions are as its entry
    holds them asks nothing. One whose regions changed asks from diffs, and one whose text changed asks the model first
    whether its demand did. The slot this run leaves holds an entry for each requirement it judged, read from root's
    work tree, and Git gives the old text of a changed requirement. A supervisor can retain completed
    effective pairs without receiving raw answers or an unfinished requirement.

    Raises:
        JudgeError: the model cannot answer a question.
        OSError: a code or test file cannot be read.
    """
    head = specs.head(root)
    plans = [_plan(root, index, model, record, group) for group in batched(questions(index, levels), len(QUESTIONS))]
    old = _old_texts(root, head, plans)
    standing, found = overrides(index)
    completed = completed_pairs.get()
    observations: list[dict[str, object]] = []
    satisfied: dict[str, int] = {}
    requirements: dict[str, object] = {}
    for plan in plans:
        before = _item_at(old, plan.commit, plan, plan.entry) if plan.needs_history else None
        try:
            full = _in_full(plan, before, model)
            cases = [(q, fingerprint(root, q.regions), standing.get((q.subject, q.kind))) for q in plan.questions]
            needed = [q for q, now, override in cases if override is None or override.fingerprint != now]
            verdicts = _verdicts(root, model, plan, full, needed)
        except claude_code.CLIError as error:
            raise JudgeError(str(error)) from error
        # A removed scenario can leave both verdicts valid while invalidating a scenario-bound extension.
        keep_extensions = not full and (before is None or set(before.scenario_ids) == set(plan.item.scenario_ids))
        pair = []
        for question, now, override in cases:
            if override is not None:
                observed = observation(
                    question, "maintainer", Verdict("satisfied", override.reason, override.path, override.line)
                )
            if override is None or question.kind in verdicts:
                verdict = located(root, question, verdicts[question.kind])
                current = observation(question, "judge", verdict)
                if override is not None:
                    found.append(drift(override, now, observed, current))
                observed = current
                if verdict.result != "satisfied":
                    found.append(not_satisfied(question, verdict, now, observed))
            pair.append(observed)
            satisfied[question.subject] = satisfied.get(question.subject, 0) + (observed["result"] == "satisfied")
        observations.extend(pair)
        if completed is not None and len(pair) == len(QUESTIONS):
            completed.extend([{key: row[key] for key in ("subject", "question", "result", "author")} for row in pair])
        current_text = {"text": text_digest(plan.item), "scenario_ids": list(plan.item.scenario_ids)}
        requirements[str(plan.item.id)] = {
            **(plan.entry if keep_extensions else {}),
            **current_text,
            "scope": index.scope,
            "schema": CLI_SCHEMA_HASH if isinstance(model, claude_code.ClaudeCode) else SCHEMA_HASH,
            "commit": _commit(plan, head, old, current_text),
            "model": model.id,
            "prompt": PROMPT_HASH,
            "regions": [asdict(part) for part in plan.parts],
            "verdicts": {kind: _saved(verdict) for kind, verdict in verdicts.items()},
        }
    levels = {req: "judged" if satisfied.get(req) == len(QUESTIONS) else level for req, level in levels.items()}
    observations.sort(key=lambda each: (str(each["subject"]), str(each["question"])))
    return Judgement(found, observations, levels, {"requirements": requirements})


def compatible(entry: Mapping[str, object], version: int | None, item: Item, scope: str = "main") -> bool:
    """Check protocol fields for the active scope. Implicit legacy keys only describe main."""
    if not identified(item) or entry.get("prompt") != PROMPT_HASH:
        return False
    model = entry.get("model")
    stub = isinstance(model, str) and model.startswith("stub:")
    if version is None:
        # A raw legacy measurement can omit its model. It never supplies live verdicts.
        return (
            scope == "main"
            and ("model" not in entry or stub)
            and SCHEMA_HASH == _LEGACY_SCHEMA
            and entry.keys().isdisjoint({"scope", "schema", "scenario_ids"})
        )
    if version == _LEGACY_VERSION:
        return (
            scope == "main"
            and stub
            and SCHEMA_HASH == _LEGACY_SCHEMA
            and entry.get("scope", "main") == "main"
            and entry.get("schema", _LEGACY_SCHEMA) == _LEGACY_SCHEMA
        )
    if version != VERSION or entry.get("scope") != scope or not isinstance(entry.get("scenario_ids"), list):
        return False
    if isinstance(model, str) and _CLI_SELECTOR.fullmatch(model):
        return entry.get("schema") == CLI_SCHEMA_HASH
    return stub and entry.get("schema") == SCHEMA_HASH


def _plan(root: Path, index: Index, model: _Judge, record: Record, group: Sequence[Question]) -> _Plan:
    """Return one requirement's questions and the comparison with its compatible entry, if any."""
    item = group[0].item
    saved = record.judge.get("requirements")
    raw = saved.get(str(item.id)) if isinstance(saved, dict) else None
    entry = raw if isinstance(raw, dict) else {}
    parts = _parts(root, index, item)
    usable = entry if compatible(entry, record.version, item, index.scope) else None
    compared = compare(usable, item, model.id, PROMPT_HASH, parts)
    paths = specs.history_paths(item.path, index.scope)
    return _Plan(tuple(group), parts, entry, compared, record.version == _LEGACY_VERSION, paths)


def _old_texts(root: Path, head: str | None, plans: Sequence[_Plan]) -> _Old:
    """Read, in one call, each spec file that a plan needs at a commit; map each commit and path to its items.

    Read the saved commit for changed text or missing legacy IDs. Read HEAD when it might supply a new
    commit for the current text and IDs. A pair that Git cannot give maps to None.
    """
    wanted: dict[tuple[str, str], None] = {}
    for plan in plans:
        for path in plan.paths:
            if plan.commit and plan.needs_history:
                wanted[plan.commit, path] = None
            if head and not (plan.compared.text == "same" and plan.commit == head):
                wanted[head, path] = None
    pairs = list(wanted)
    return dict(zip(pairs, specs.items_at(root, pairs), strict=True)) if pairs else {}


def _item_at(old: _Old, commit: str | None, plan: _Plan, expected: Mapping[str, object]) -> Item | None:
    """Match one exact body across both origins. A repeated ID within either file is ambiguous."""
    if not commit:
        return None
    matches: list[Item] = []
    for path in plan.paths:
        found = old.get((commit, path))
        same_id = [each for each in found or () if each.id == plan.item.id and each.path == path]
        if len(same_id) > 1:
            return None
        matches.extend(
            item
            for item in same_id
            if text_digest(item) == expected.get("text") and matches_scenario_ids(expected, item)
        )
    return matches[0] if len(matches) == 1 and identified(matches[0]) else None


def _in_full(plan: _Plan, before: Item | None, model: _Judge) -> bool:
    """Return whether the requirement is judged in full: it has no usable entry or no old text, or its demand changed.

    The change question is asked here, when the text changed and more than scenarios were removed.
    """
    if not plan.needs_history:
        return plan.compared.text == "unusable"
    if before is None:
        return True
    if plan.compared.text == "same":
        return before.scenario_ids != plan.item.scenario_ids
    if scenarios_reassigned(before, plan.item):
        return True
    if scenarios_removed(before, plan.item):
        return False
    return (
        model.change(change_text(before, plan.item))
        if isinstance(model, claude_code.ClaudeCode)
        else model.change(before, plan.item)
    )


def _verdicts(root: Path, model: _Judge, plan: _Plan, full: bool, needed: Sequence[Question]) -> dict[str, Verdict]:
    """Resolve each kind before asking for the pending answers to this requirement together."""
    settled = {q.kind: _settle(plan, q, full) for q in needed}
    if not isinstance(model, claude_code.ClaudeCode):
        return {kind: model.ask(value) if isinstance(value, Question) else value for kind, value in settled.items()}
    rendered = {
        kind: (question_text(root, value), value.regions)
        for kind, value in settled.items()
        if isinstance(value, Question)
    }
    answers = model.verdicts(rendered) if rendered else {}
    return {kind: value if isinstance(value, Verdict) else Verdict(*answers[kind]) for kind, value in settled.items()}


def _valid_part(part: Part) -> bool:
    """Validate a saved project region without opening its possibly deleted file."""
    if not any(part.type in kinds for kinds in KINDS.values()):
        return False
    # Splitting the recorded POSIX path preserves empty components and explicit dots.
    if "\0" in part.path or any(component in {"", ".", "..", ".git"} for component in part.path.split("/")):
        return False
    try:
        part.path.encode()
        part.text.encode()
    except UnicodeEncodeError:
        return False
    return (
        type(part.first) is int
        and type(part.last) is int
        and 0 < part.first <= part.last
        and part.last - part.first + 1 == part.text.count("\n") + 1
    )


def _kept(entry: object, pairs: Sequence[Pair], *, live: bool) -> Verdict | None:
    """Check a saved answer against its original protocol and, for Claude Code, its original regions."""
    if live:
        parts = tuple(pair.old for pair in pairs if pair.old is not None)
        if not all(_valid_part(part) for part in parts):
            return None
        fields = claude_code.validated_verdict(entry, parts)
        return Verdict(*fields) if fields is not None else None
    try:
        return _verdict(entry)
    except (TypeError, KeyError):
        return None


def _settle(plan: _Plan, question: Question, full: bool) -> Verdict | Question:
    """Keep a valid answer, ask from diffs for changed inputs or ask in full without a usable answer."""
    verdicts = plan.entry.get("verdicts")
    live = plan.entry.get("schema") == CLI_SCHEMA_HASH
    if full or not isinstance(verdicts, dict) or (live and not verdicts.keys() <= KINDS.keys()):
        return question
    pairs = plan.compared.pairs
    own = tuple(pair for pair in pairs if pair.old and pair.old.type in KINDS[question.kind])
    saved = _kept(verdicts.get(question.kind), own, live=live)
    if saved is None:
        return question
    if any(pair.state != "same" for pair in pairs):
        # Both questions show every edit and deletion, even those outside the cited kind.
        if live and not all(_valid_part(pair.old) for pair in pairs if pair.old and pair.state != "same"):
            return question
        return replace(question, diffs=_diffs(pairs, "changed"), gone=_diffs(pairs, "removed"))
    moved = _moved(saved, own)
    if moved is None or (live and claude_code.validated_verdict(_saved(moved), question.regions) is None):
        return question
    return moved


def _moved(verdict: Verdict, pairs: Sequence[Pair]) -> Verdict | None:
    """Translate a citation by its offset, keeping it inside the corresponding current region."""
    for pair in pairs:
        if pair.old and pair.new and pair.old.path == verdict.path and pair.old.first <= verdict.line <= pair.old.last:
            line = verdict.line - pair.old.first + pair.new.first
            return replace(verdict, line=line) if line <= pair.new.last else None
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


def _commit(plan: _Plan, head: str | None, old: _Old, current: Mapping[str, object]) -> str | None:
    """Return the commit of the new entry: HEAD when it holds the judged text, else the old commit while it holds it."""
    same = plan.compared.text == "same" and not plan.needs_history
    if head and ((same and plan.commit == head) or _item_at(old, head, plan, current)):
        return head
    if plan.commit and (same or _item_at(old, plan.commit, plan, current)):
        return plan.commit
    return None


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
