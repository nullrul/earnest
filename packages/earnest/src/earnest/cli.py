"""Command surface: `earnest lint`, the checks of the files, and `earnest check`, which adds the judge and the evidence."""

import argparse
import json
import os
import signal
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TypedDict

from earnest import adapters, coverage, evidence, jest_runner, judge, reporter, specs, structural
from earnest.index import TYPES, Id, Index, build_index
from earnest.judge import equivalent
from earnest.proof import Model, folder_findings, notes, prove, uncompared
from earnest.reporter import Finding, Record, Run


OBSERVED_INTERRUPT = 130  # Private checks distinguish interruption from an ordinary tool error.


@dataclass(frozen=True)
class _Result:
    """What a run prints and returns."""

    log: str
    summary: str
    code: int


class CasePlan(TypedDict):
    """The owner and static identity of a mandatory test or one scenario example."""

    owner: str
    kind: str
    path: str
    line: int
    node: str
    scenario: str
    example: int


class CheckPlan(TypedDict):
    """Current project inputs and obligations before any tests run."""

    project: str
    scope: str
    version: str
    requirements: list[str]
    cases: list[CasePlan]


class _Observation(TypedDict):
    """Only the current facts the supervisor can use, even on an early return."""

    plan: CheckPlan | None
    binding: str
    pending: bool
    outcomes: tuple[evidence.CaseOutcome, ...]
    verdicts: list[dict[str, object]]
    mutations: dict[str, object]
    equivalents: list[str]
    unchecked: list[str]


def observe_check(correlation: str, change: str | None = None) -> int:
    """Run one private check from the project root and emit only its correlated observations."""
    facts = _Observation(
        plan=None, binding="", pending=False, outcomes=(), verdicts=[], mutations={}, equivalents=[], unchecked=[]
    )
    args = ["check"] if change is None else ["check", f"--change={change}"]
    pairs = judge.completed_pairs.set(facts["verdicts"])
    survivors = evidence.verified_survivors.set(facts["mutations"])
    try:
        code = main(args, _observation=facts)
    finally:
        evidence.verified_survivors.reset(survivors)
        judge.completed_pairs.reset(pairs)
    sys.stdout.write(json.dumps({"correlation": correlation, "exit": code, **facts}) + "\n")
    return code


def main(argv: Sequence[str] | None = None, *, _observation: _Observation | None = None) -> int:
    """Run the command line and return its exit code.

    An error or blocked mandatory evidence exits 1. An empty check or a command that cannot run exits 2: the folder has
    no OpenSpec specs or changes, a folder, a file or the record cannot be read or written, the record is corrupt or
    newer, `earnest check` has no model in `EARNEST_JUDGE` or the model, mutmut or Jest cannot run, or the reader of the
    log or the summary goes away. An interrupt (Ctrl-C, SIGTERM or SIGHUP) also exits 2, after the run's cleanup.
    """
    if sys.stdout is None or sys.stderr is None:  # Python leaves a closed fd 1 or 2 as None, with nowhere to write
        return 2
    # a SIGTERM or SIGHUP ends Python without unwinding, leaving a run's process group and temp copy behind
    # only a default handler changes: an ignored SIGHUP, as nohup sets, or a caller's own handler stays
    numbers = [getattr(signal, name) for name in ("SIGTERM", "SIGHUP") if hasattr(signal, name)]
    changed = [number for number in numbers if signal.getsignal(number) is signal.SIG_DFL]
    for number in changed:
        signal.signal(number, signal.default_int_handler)
    try:
        return _main(argv, _observation)
    except KeyboardInterrupt:  # raised after the run's processes and temp copy are cleaned up on the way out
        if _observation is not None:
            return OBSERVED_INTERRUPT
        _say("interrupted")
        return 2
    finally:  # the caller, such as a test run calling main in-process, gets its own handlers back
        for number in changed:
            signal.signal(number, signal.SIG_DFL)
        # a gone reader or dead terminal: devnull, so the shutdown flush cannot replace the exit code with 120
        try:
            sys.stdout.flush()
            sys.stderr.flush()
        except OSError:
            _quiet()


def _say(line: str) -> None:
    try:
        sys.stderr.write(f"earnest: {line}\n")
        sys.stderr.flush()
        sys.stdout.flush()  # unflushed stdout bytes would otherwise hit a gone reader at shutdown
    except OSError:  # a hung-up terminal or closed pipe: devnull stops the shutdown flush turning exit 2 into 120
        _quiet()


def _quiet() -> None:
    devnull = os.open(os.devnull, os.O_WRONLY)
    os.dup2(devnull, sys.stdout.fileno())
    os.dup2(devnull, sys.stderr.fileno())


def _main(argv: Sequence[str] | None, observation: _Observation | None = None) -> int:
    parser = argparse.ArgumentParser(prog="earnest", description="Requirements traceability for LLM-written code.")
    # main never dispatches on the bare command, so a bare `earnest` must stop here rather than run a command
    commands = parser.add_subparsers(dest="command", required=True)
    lint = commands.add_parser(
        "lint",
        allow_abbrev=False,
        help="check the files of the project in this folder, with no model; SARIF 2.1.0 on stdout, a summary on stderr",
    )
    check = commands.add_parser(
        "check",
        allow_abbrev=False,
        help="lint, measure the code each tagged test runs, ask the model named by EARNEST_JUDGE, and change that "
        "code: pytest and mutmut run Python tests, and the project's own Jest 30 runs TypeScript tests; also report the "
        "code that no test runs, and warn where it lost its last test since the main assessment",
    )
    for command in (lint, check):
        command.add_argument(
            "--change", action="append", metavar="NAME", help="apply one open change to the main specs"
        )
    check.add_argument(
        "--all-mutants",
        action="store_true",
        help=f"try every mutant of the measured Python code, also one that only requirements with"
        f" {evidence.SURVIVOR_LIMIT} survivors measure; the exit code follows the same rules",
    )
    args = parser.parse_args(argv)
    if args.change and len(args.change) > 1:
        parser.error("--change selects one open change and can only be given once")
    change = args.change[0] if args.change else None
    try:
        root = Path.cwd()
        if observation is not None and args.command == "check":
            return _check(root, change, observation, every=args.all_mutants).code
        result = _lint(root, change) if args.command == "lint" else _check(root, change, every=args.all_mutants)
    except (OSError, specs.SpecsError, reporter.RecordError, judge.JudgeError, evidence.EvidenceError) as error:
        if observation is None:
            _say(str(error))
        return 2
    try:
        sys.stdout.write(result.log)
        sys.stdout.flush()
        sys.stderr.write(result.summary)
        sys.stderr.flush()
    except BrokenPipeError:  # a reader went away, as `head` does: stay silent and send what is left to devnull
        _quiet()
        return 2
    except OSError as error:  # a write failed (disk full, I/O error): say why; _say goes quiet if stderr is dead too
        _say(f"cannot write the result: {error}")
        return 2
    return result.code


def _read(root: Path, change: str | None = None) -> tuple[Index, dict[str, str], list[Finding], Record]:
    """Read the specs, the code and the record, and return the index, its trace levels, the ID findings and the record."""
    found = specs.read(root, change)
    index = build_index(found, adapters.scan(root))
    record = reporter.read_record(root, index.scope)
    levels = structural.traced(index)
    return index, levels, structural.check(index) + folder_findings(root, found, index), record


def _requirements(index: Index) -> tuple[Mapping[str, object], ...]:
    """List the preview in spec order with the current tag locations in scan order."""
    tests: dict[Id, list[dict[str, object]]] = {}
    for link in index.links:
        if link.type in TYPES and index.resolutions[link.target].item is not None:
            tests.setdefault(link.target, []).append({"kind": link.type, "path": link.path, "line": link.line})
    for pair in sorted(index.pairing.pairs, key=lambda match: (match.case.path, match.tag_line)):
        if pair.parent is not None:
            tests.setdefault(pair.parent.id, []).append(
                {"kind": "bdd", "scenarioId": str(pair.scenario.id), "path": pair.case.path, "line": pair.tag_line}
            )
    return tuple(
        {"id": str(item.id), "heading": item.name, "scenarioIds": item.scenario_ids, "tests": tests.get(item.id, [])}
        for item in index.defined.values()
        if item.id.kind == "req"
    )


def _report(
    index: Index,
    levels: Mapping[str, str],
    findings: Sequence[Finding],
    run: Run | None = None,
    *,
    blocked: bool = False,
) -> _Result:
    """Keep the same scope on every report, including stops before judgement. The SARIF log leaves main's list out."""
    run = replace(run or Run(), scope=index.scope, requirements=_requirements(index))
    summary = reporter.summary(findings, levels, run.comparison)
    code = int(index.invalid or any(f.level == "error" for f in findings))
    if blocked and not code:
        if levels:
            summary += "earnest: pending required test links prevent judgement\n"
            code = 1
        else:
            summary += "earnest: no requirements to check in this scope\n"
            code = 2
    return _Result(reporter.sarif(findings, levels, run), summary, code)


def _lint(root: Path, change: str | None = None) -> _Result:
    """Run the checks of the files, with the evidence levels the record holds, and write nothing."""
    index, levels, findings, record = _read(root, change)
    if levels and not index.invalid:
        current = evidence.keys(root, index, record.evidence, recorded=record.judge, version=record.version)
        levels = evidence.evidenced(levels, record.evidence, current)
        findings += equivalent.recorded(index, levels, record.judge)
    return _report(index, levels, findings)


def _case_plan(case: evidence.RequiredCase) -> CasePlan:
    pair, link = case.pair, case.link
    return CasePlan(
        owner=str(case.item.id),
        kind=case.kind,
        path=pair.case.path if pair else link.path if link else "",
        line=pair.tag_line if pair else link.line if link else 0,
        node=case.node or "",
        scenario=str(pair.scenario.id) if pair else case.missing_scenario,
        example=case.example.line if case.example else 0,
    )


def matches_case_node(case: CasePlan, node: str) -> bool:
    """Check a reported node against a static test or a dynamically bound BDD example."""
    base = evidence.test_name(node)
    path = jest_runner.case_file(base)
    if not path or not all(base.removeprefix(path).removeprefix("::").split("::")):
        return False
    if case["kind"] == "bdd":
        # The observed child binds the executable to a specific feature, scenario and example.
        return bool(case["scenario"] and case["example"] > 0)
    return base == case["node"]


def _expected(root: Path, index: Index, levels: Mapping[str, str]) -> tuple[evidence.RequiredCase, ...]:
    """Bind the same obligations in preflight and in the current check, including absent links."""
    return () if index.invalid or not levels else evidence.required_cases(root, index)


def _plan(
    root: Path, index: Index, version: str, required: tuple[evidence.RequiredCase, ...]
) -> tuple[CheckPlan, tuple[evidence.RequiredCase, ...]]:
    """Number obligations identically across processes without relying on scan or set iteration order."""
    rows = [(_case_plan(case), case) for case in required]
    rows.sort(key=lambda row: reporter.canonical(row[0]))
    plan = CheckPlan(
        project=str(root.resolve()),
        scope=index.scope,
        version=version,
        requirements=sorted(str(item.id) for item in index.defined.values() if item.id.kind == "req"),
        cases=[identity for identity, _ in rows],
    )
    return plan, tuple(case for _, case in rows)


def plan_check(root: Path, change: str | None = None) -> CheckPlan:
    """Resolve the current scope and mandatory cases without running tests, judging or writing an assessment."""
    root = root.resolve()
    scope = "main" if change is None else f"change:{change}"
    version = evidence.input_version(root, scope)
    index, levels, _, _ = _read(root, change)
    plan, _ = _plan(root, index, version, _expected(root, index, levels))
    evidence.verify_inputs(root, version, scope)
    return plan


def _ask_models(
    models: Sequence[Model], model: judge.Model | judge.claude_code.ClaudeCode, record: Record
) -> tuple[list[Finding], str]:
    settled = equivalent.settle_models(models, model, record.judge)
    record.judge.pop(equivalent.MODELS, None)
    record.judge.update(settled.slot)
    return [*notes(models, settled.said), *settled.errors, *uncompared(models)], settled.failure


def _settled(  # noqa: PLR0913 - the evidence's inputs, and the failure that the models may have left
    root: Path,
    index: Index,
    proof: evidence.Evidence,
    model: judge.Model | judge.claude_code.ClaudeCode,
    record: Record,
    *,
    failure: str = "",
) -> tuple[evidence.Evidence, equivalent.Settled]:
    """Settle the maintainer's marks, and take the saved answers that this check replaces out of the record."""
    parts = (equivalent.SLOT, equivalent.UNMUTABLE, reporter.REJECTIONS)
    history = {slot: record.judge.pop(slot, None) for slot in parts}
    if proof.failing:  # no mutation ran, so no mark can be told stale
        kept = equivalent.rejections(history)
        return proof, equivalent.Settled(slot={reporter.REJECTIONS: kept} if kept else {})
    marks = equivalent.settle(root, index, evidence.counted(index, proof.mutants), model, history, failure=failure)
    proof = evidence.settled(proof, marks)
    history |= marks.slot  # with the rejections of this check, which `code.slot` then holds as well
    code = equivalent.settle_unmutable(root, index, proof.blank, model, history, failure=marks.failure)
    findings, slot = (*marks.findings, *code.findings), {**marks.slot, **code.slot}
    marks = replace(marks, findings=findings, slot=slot, cleared=code.cleared)
    return replace(proof, unchecked=(*proof.unchecked, *code.errors)), marks


def _observe_mutations(
    observation: _Observation,
    proof: evidence.Evidence,
    marks: equivalent.Settled,
    entries: Callable[[evidence.Evidence], Mapping[str, Mapping[str, object]]],
) -> None:
    """Give the supervisor the mutation facts of this check.

    Its completion does not block on the warnings: it reads the results as if there were none.
    """
    errors = tuple(each for each in proof.unchecked if each.rule == "earnest/evidence-failed")
    observation["unchecked"] = [each.message for each in errors]
    if proof.mutants:
        found = entries(replace(proof, unchecked=errors))
        observation["mutations"] = {req: entry["result"] for req, entry in found.items()}
    # outside the branch: a run tries only measured mutants, and confirmed marks can take out every one of them
    observation["equivalents"] = [note.message for note in marks.findings if note.rule == "earnest/equivalent"]
    # a confirmed `Unmutable` mark leaves no mutation result to have, and completion does not wait for one
    observation["mutations"] = {**observation["mutations"], **dict.fromkeys(marks.cleared, "cleared")}


def _check(
    root: Path, change: str | None = None, observation: _Observation | None = None, *, every: bool = False
) -> _Result:
    """Require current test passes before judgement or reuse, then save the completed mutation check."""
    model = judge.load_model(os.environ.get("EARNEST_JUDGE"))  # before any file is read
    scope = "main" if change is None else f"change:{change}"
    version = evidence.input_version(root, scope)
    index, levels, findings, record = _read(root, change)
    main = record if change is None else reporter.read_record(root)
    required = _expected(root, index, levels)
    ordered = required
    if observation is not None:
        observation["plan"], ordered = _plan(root, index, version, required)
        observation["pending"] = index.unfinished
    if index.invalid or not levels:
        return _report(index, levels, findings, blocked=True)
    proved = prove(root, index)
    findings += proved.findings
    if proved.stopped:
        return _report(index, levels, [*findings, *notes(proved.models)], blocked=True)
    binding = coverage.attempt_binding(root, version, scope)
    if observation is not None:
        observation["binding"] = binding
    measured = coverage.discover(root, index, required, binding=binding, version=version)
    validation = evidence.validate(root, version, ordered, measured, scope)
    if observation is not None:
        observation["outcomes"] = validation.outcomes
    index = measured.index
    gaps = structural.measured(index, levels, validation.empty)
    uncovered, comparison = coverage.compare(root, measured, main, blocked=validation.blocked)
    findings += [*validation.findings, *gaps, *uncovered]
    if validation.blocked:
        return _report(index, levels, [*findings, *notes(proved.models)], Run(comparison=comparison), blocked=True)

    evidence.verify_tools(root, measured)
    evidence.verify_mutable(root, index, levels)
    judged = judge.judge(index, levels, model, root, record)
    evidence.verify_inputs(root, version, scope)
    evidence.verify_tools(root, measured)
    modelled, failure = _ask_models(proved.models, model, record)
    proof = evidence.gather(root, index, judged.levels, failing=measured.failing, jest=measured.jest, every=every)
    proof, marks = _settled(root, index, proof, model, record, failure=failure)
    failed = evidence.evidence_failed(root, index, proof)
    kept = evidence.entries(root, index, judged.levels, proof, failed)
    if observation is not None:
        _observe_mutations(
            observation, proof, marks, lambda read: evidence.entries(root, index, judged.levels, read, failed)
        )
    entries = evidence.merged(record.evidence, kept, index, judged.levels)
    # `entries` passes only a judged requirement. A held entry never counts: its code is gone, or `merged` drops it.
    levels = evidence.credited(judged.levels, kept)
    findings = [*findings, *judged.findings, *modelled, *marks.findings, *failed, *proof.unchecked]
    record.judge.update({**judged.slot, **marks.slot})
    if change is None:
        coverage.keep_unjudged(root, index, record)
    record.evidence = entries
    evidence.verify_inputs(root, version, scope)
    evidence.verify_tools(root, measured)
    reporter.write_record(root, record)
    run = Run(
        model=model.id,
        prompt=judge.PROMPT_HASH,
        observations=tuple(judged.observations),
        comparison=comparison,
    )
    return _report(index, levels, findings, run)


if __name__ == "__main__":  # without this, `python -m earnest.cli` runs nothing and exits 0, which reads as a pass
    sys.exit(main())
