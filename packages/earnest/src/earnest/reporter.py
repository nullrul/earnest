"""Reporter: the SARIF 2.1.0 log, with each requirement's trace level, and the summary that leads with three percentages."""

import fcntl
import json
import os
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal
from urllib.parse import quote


RuleId = Literal[
    "earnest/delta",
    "earnest/duplicate",
    "earnest/equivalent",
    "earnest/equivalent-drift",
    "earnest/evidence-failed",
    "earnest/gap",
    "earnest/judge-not-satisfied",
    "earnest/near-miss",
    "earnest/newly-uncovered",
    "earnest/no-id",
    "earnest/no-scenario",
    "earnest/no-statement",
    "earnest/open-fence",
    "earnest/orphaned",
    "earnest/other-project",
    "earnest/override-drift",
    "earnest/pending",
    "earnest/uncovered",
    "earnest/unmeasured",
    "earnest/unmutable",
    "earnest/unmutable-drift",
    "earnest/unmutated",
    "earnest/unread-feature",
    "earnest/unread-tag",
    "earnest/unwanted",
]
RULES: dict[RuleId, str] = {
    "earnest/delta": "error",
    "earnest/duplicate": "error",
    "earnest/equivalent": "note",
    "earnest/equivalent-drift": "warning",
    "earnest/evidence-failed": "error",
    "earnest/gap": "error",
    "earnest/judge-not-satisfied": "warning",
    "earnest/near-miss": "error",
    "earnest/newly-uncovered": "warning",
    "earnest/no-id": "error",
    "earnest/no-scenario": "error",
    "earnest/no-statement": "error",
    "earnest/open-fence": "error",
    "earnest/orphaned": "error",
    "earnest/other-project": "error",
    "earnest/override-drift": "warning",
    "earnest/pending": "note",
    "earnest/uncovered": "note",
    "earnest/unmeasured": "note",
    "earnest/unmutable": "note",
    "earnest/unmutable-drift": "warning",
    "earnest/unmutated": "warning",
    "earnest/unread-feature": "error",
    "earnest/unread-tag": "warning",
    "earnest/unwanted": "error",
}
LEVELS = ("untraced", "traced", "judged", "evidenced")
_SCHEMA = "https://json.schemastore.org/sarif-2.1.0.json"


@dataclass(frozen=True, order=True)
class Finding:
    """A located result: file, line, rule, the id or text it is about, and a message that names the change to make.

    The observations take no part in equality or order.
    """

    path: str
    line: int
    rule: RuleId
    subject: str
    message: str
    observations: tuple[Mapping[str, object], ...] = field(default=(), compare=False)  # else the trace observation

    @property
    def level(self) -> str:
        """Return the SARIF level, which is the level of the finding's rule."""
        return RULES[self.rule]


def evidence_message(requirement: str, path: str, line: int, cause: str) -> str:
    """Return the message of an `evidence-failed` finding: the requirement, the file and line, and what failed there."""
    return f"`{requirement}` is not evidenced at {path}:{line}: {cause}"


type ComparisonStatus = Literal["available", "partial", "unavailable"]


@dataclass(frozen=True)
class Comparison:
    """How far the uncovered code could be compared with the main assessment, and what stood in the way."""

    status: ComparisonStatus
    reasons: tuple[str, ...] = ()


@dataclass(frozen=True)
class Run:
    """What one run adds to its log besides the findings: the layers it ran, and what they observed."""

    model: str | None = None  # the judge's model id and prompt hash, when the judge layer ran
    prompt: str | None = None
    observations: tuple[Mapping[str, object], ...] | None = None  # the observations of record, when the judge ran
    scope: str = "main"
    requirements: tuple[Mapping[str, object], ...] = ()
    comparison: Comparison | None = None  # only with uncovered code


def layers(run: Run) -> list[str]:
    """Return the layers a run completed: a run with a model got past the judge and the evidence, others only traced."""
    return ["trace"] if run.model is None else ["trace", "judge", "evidence"]


def percentages(levels: Mapping[str, str]) -> dict[str, int]:
    """Return the share of requirements at each level or above, in whole percent rounded down, so 100 means all."""
    ranks = [LEVELS.index(level) for level in levels.values()]
    return {
        name: 100 * sum(rank >= floor for rank in ranks) // len(ranks) if ranks else 0
        for floor, name in enumerate(LEVELS[1:], start=1)
    }


def uri(path: str) -> str:
    """Return a path as a SARIF artifact uri: percent-encoded, with names that are not UTF-8 kept apart."""
    return quote(path, errors="surrogateescape")  # the file system hands over names that are not UTF-8 as surrogates


def _counts(findings: Sequence[Finding]) -> dict[str, int]:
    """Count the notes that tell what a result leaves open or rests on, each only when there is one."""
    names = ("pending", "equivalent", "unmutable")
    return {name: count for name in names if (count := sum(f.rule == f"earnest/{name}" for f in findings))}


def sarif(findings: Sequence[Finding], levels: Mapping[str, str], run: Run) -> str:
    """Return one SARIF 2.1.0 log; it holds no timestamp, so an unchanged repository gives the same bytes."""
    properties: dict[str, object] = {"traceLevels": dict(levels), "percentages": percentages(levels)}
    if run.scope != "main":
        properties |= {"scope": run.scope, "requirements": list(run.requirements)}
    properties |= _counts(findings)
    if run.comparison:
        properties["coverageComparison"] = asdict(run.comparison)
    invocation: dict[str, object] = {"layers": layers(run)}
    if run.observations is not None:
        properties["observations"] = list(run.observations)
        invocation |= {"model": run.model, "prompt": run.prompt}
    body = {
        "tool": {"driver": {"name": "earnest"}},
        "invocations": [
            {
                "executionSuccessful": True,
                "properties": invocation,
            },
        ],
        "results": [_result(finding) for finding in sorted(findings)],
        "properties": properties,
    }
    log = {"$schema": _SCHEMA, "version": "2.1.0", "runs": [body]}
    return json.dumps(log, sort_keys=True, separators=(",", ":")) + "\n"


def summary(findings: Sequence[Finding], levels: Mapping[str, str], comparison: Comparison | None = None) -> str:
    """Return the human summary: the percentages, each level, each finding, then any limit of the comparison."""
    shares = percentages(levels)
    head = (
        f"traced {shares['traced']}%, judged {shares['judged']}%, evidenced {shares['evidenced']}%;"
        f" requirements: {len(levels)}"
    )
    lines = [
        head,
        *(f"  {req}: {level}" for req, level in sorted(levels.items())),
        *(f"{f.path}:{f.line}: {f.level} {f.rule}: {f.message}" for f in sorted(findings)),
    ]
    if comparison and comparison.status != "available":
        lines.append(f"coverage comparison: {comparison.status}: {'; '.join(comparison.reasons)}")
    errors = sum(1 for finding in findings if finding.level == "error")
    lines.append(f"findings: {len(findings)}, errors: {errors}")
    lines[-1] += "".join(f", {name}: {count}" for name, count in _counts(findings).items())
    return "\n".join(lines) + "\n"


def location(path: str, line: int) -> dict[str, object]:
    """Return a SARIF physical location: the file as its artifact uri, and the line."""
    return {"artifactLocation": {"uri": uri(path)}, "region": {"startLine": line}}


def _result(finding: Finding) -> dict[str, object]:
    where = location(finding.path, finding.line)
    observation = {
        "method": "trace",
        "subject": finding.subject,
        "result": finding.rule.removeprefix("earnest/"),
        "reasoning": finding.message,
        "location": where,
    }
    observations = list(finding.observations) or [observation]
    return {
        "ruleId": finding.rule,
        "level": finding.level,
        "message": {"text": finding.message},
        "locations": [{"physicalLocation": where}],
        "properties": {"observations": observations},
    }


RECORD = ".earnest/assessment.json"
REJECTIONS = "rejections"  # the part of a `judge` slot that only grows: rejected marks by judge and question
VERSION = 4
_LEGACY_MAIN = 3
_SCOPED = frozenset({"changeScopes", "mainVersion"})
_KNOWN = _SCOPED | {"version", "judge", "evidence"}
_VERSION_1_ONLY = frozenset({"runs", "bodies", "coverage", "calibration"})  # read and dropped


class RecordError(Exception):
    """The assessment record cannot be used: it does not parse, has the wrong shape, or is newer than this release."""


@dataclass
class Record:
    """The assessment record: the judge's entry for each requirement, under `judge["requirements"]`, and the evidence.

    `extra` holds extensions in this scope. `Record()` is the empty main record.
    """

    version: int = VERSION  # Keep the source version for the judge. Only a write upgrades the record.
    judge: dict[str, object] = field(default_factory=lambda: {"requirements": {}})
    # each requirement's evidence entry, by id: its key and result
    evidence: dict[str, dict[str, object]] = field(default_factory=dict)
    extra: dict[str, object] = field(default_factory=dict)
    scope: str = "main"


def valid_change_name(name: str) -> bool:
    """Recognize one visible change name shared by the spec reader and the assessment."""
    return (
        bool(name)
        and name.isprintable()
        and name == name.strip()
        and name != "archive"
        and not name.startswith(".")
        and "/" not in name
        and "\\" not in name
    )


def _require_change(scope: str) -> None:
    if not scope.startswith("change:") or not valid_change_name(scope.removeprefix("change:")):
        msg = f"{RECORD} has an invalid change scope: {scope!r}"
        raise RecordError(msg)


def canonical(obj: object) -> str:
    """Return obj as canonical JSON, what the record file holds: sorted keys, two-space indent, ASCII, integers only.

    The text ends with one newline.

    Raises:
        TypeError: obj holds a float.
    """
    _integers_only(obj)
    return json.dumps(obj, sort_keys=True, indent=2) + "\n"


def _refuse_symlink(root: Path) -> None:
    """Raise OSError when `.earnest` or the record file is a symlink, which sends the record out of the repository."""
    for link in (root / ".earnest", root / RECORD):
        if link.is_symlink():
            msg = f"{link.relative_to(root).as_posix()} is a symlink; the record must lie in the repository"
            raise OSError(msg)


def unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
    """Return a JSON object of pairs. A repeated key, of which json.loads keeps the last, raises ValueError.

    The message names no key, because the keys of a saved record can be private.
    """
    found = dict(pairs)
    if len(found) != len(pairs):
        message = "an object names a key more than once"
        raise ValueError(message)
    return found


def read_record(root: Path, scope: str = "main") -> Record:
    """Return the active assessment under root. A missing file or scope has no history.

    Raises:
        RecordError: the file does not parse, has the wrong shape, or has a newer `version` than this release reads.
        OSError: the file cannot be read, or `.earnest` or the record file is a symlink.
    """
    if scope != "main":
        _require_change(scope)
    return _history(root).get(scope, Record(scope=scope))


def _history(root: Path) -> dict[str, Record]:
    _refuse_symlink(root)
    try:
        return _records(json.loads((root / RECORD).read_bytes().decode(), object_pairs_hook=unique))
    except FileNotFoundError:
        return {"main": Record()}
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError) as error:  # UnicodeDecodeError: ValueError
        msg = f"{RECORD} is not an assessment record: {type(error).__name__}: {error}"
        raise RecordError(msg) from error


def _slot(record: Record) -> dict[str, object]:
    return {**record.extra, "judge": record.judge, "evidence": record.evidence}


def write_record(root: Path, record: Record) -> None:
    """Replace the active scope atomically, retaining the latest main and sibling slots.

    Lock the directory because replacing the record changes its inode. Only the read, merge and
    replacement need the lock. Readers see a whole file and never need to wait.

    Raises:
        RecordError: the current assessment cannot be read or the scope is invalid.
        BlockingIOError: another writer already holds the directory lock.
        OSError: the directory or the file cannot be written, or `.earnest` or the record file is a symlink; the old
            record stays and no temporary file does.
    """
    if record.scope != "main":
        _require_change(record.scope)
    _refuse_symlink(root)
    directory = root / ".earnest"
    directory.mkdir(exist_ok=True)
    lock = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            msg = f"{RECORD} is busy: another writer is updating the assessment"
            raise BlockingIOError(msg) from error
        _merge_and_replace(root, record)
    finally:
        os.close(lock)


def _merge_and_replace(root: Path, record: Record) -> None:
    history = _history(root)
    held = history.get(record.scope, Record())
    history[record.scope] = replace(record, judge=_with_rejections(record.judge, held.judge))
    main = history.pop("main")
    body = {**_slot(main), "version": VERSION}
    if history:
        body["changeScopes"] = {name: _slot(view) for name, view in history.items()}
        if record.scope != "main" and main.version == _LEGACY_MAIN:
            body["mainVersion"] = _LEGACY_MAIN
    replace_file(root / RECORD, canonical(body).encode(), 0o600)  # Git tracks 100644 either way


def replace_file(path: Path, data: bytes, mode: int = 0o666) -> None:
    """Replace path in one step, so that a reader sees the old or the new file whole. The umask applies to mode."""
    with TemporaryDirectory(dir=path.parent) as stage:
        pending = Path(stage) / path.name
        pending.touch(mode)
        pending.write_bytes(data)
        pending.replace(path)


def _with_rejections(judge: dict[str, object], held: Mapping[str, object]) -> dict[str, object]:
    """Add the rejections that the file holds, as another check can have saved some since this one read it."""
    merged: dict[str, dict[str, object]] = {}
    for table in (held.get(REJECTIONS), judge.get(REJECTIONS)):
        for model, rows in table.items() if isinstance(table, dict) else ():
            if isinstance(rows, dict):
                merged[model] = {**merged.get(model, {}), **rows}
    return {**judge, REJECTIONS: merged} if merged else judge


def _integers_only(obj: object) -> None:
    if isinstance(obj, float):
        msg = f"canonical JSON holds integers only, not {obj!r}"
        raise TypeError(msg)
    if isinstance(obj, Mapping):
        for value in obj.values():
            _integers_only(value)
    elif isinstance(obj, list | tuple):
        for value in obj:
            _integers_only(value)


def _object(value: object, slot: str) -> dict[str, object]:
    if not isinstance(value, dict):
        msg = f"{slot} must be a JSON object"
        raise TypeError(msg)
    return value


def _records(data: object) -> dict[str, Record]:
    if not isinstance(data, dict) or type(data["version"]) is not int or data["version"] < 1:
        msg = "the file is not a JSON object with a version"
        raise TypeError(msg)
    if data["version"] > VERSION:
        msg = f"{RECORD} has version {data['version']}, and this release reads up to version {VERSION}: update earnest"
        raise RecordError(msg)
    _integers_only(data)  # a float would pass the read and crash the next write
    version = data["version"]
    if version != VERSION and _SCOPED.intersection(data):
        msg = "only version 4 supports scoped history"
        raise TypeError(msg)
    changes = _object(data.get("changeScopes", {}), "changeScopes")
    if "mainVersion" in data:
        if data["mainVersion"] != _LEGACY_MAIN or not changes:
            msg = "mainVersion must be 3 during a selected-first migration"
            raise TypeError(msg)
        version = _LEGACY_MAIN
    records = {"main": _view(data, "main", version)}
    for scope, value in changes.items():
        _require_change(scope)
        records[scope] = _view(_object(value, scope), scope, VERSION)
    return records


def _view(data: dict[str, object], scope: str, version: int) -> Record:
    if scope != "main" and (_SCOPED.intersection(data) or "version" in data):
        msg = f"{scope} cannot override the assessment version or scopes"
        raise TypeError(msg)
    known = _KNOWN | _VERSION_1_ONLY if version == 1 else _KNOWN
    extra = {key: value for key, value in data.items() if key not in known}
    if version in (1, 2):  # Only these slots use IDs with `~N` and the old prompt.
        return Record(version=version, extra=extra)
    judge = _object(data["judge"], "judge")
    requirements = _object(judge.get("requirements", {}), "judge.requirements")
    for req, entry in requirements.items():
        _object(entry, f"judge.requirements.{req}")
    evidence = _object(data["evidence"], "evidence")
    return Record(
        version=version,
        judge=judge,
        evidence={req: _object(entry, f"evidence.{req}") for req, entry in evidence.items()},
        extra=extra,
        scope=scope,
    )
