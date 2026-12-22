"""Command surface: `earnest lint`, the checks of the files, and `earnest check`, which adds the judge and the evidence."""

import argparse
import os
import signal
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from earnest import adapters, coverage, evidence, judge, reporter, specs, structural
from earnest.index import TYPES, Id, Index, build_index
from earnest.reporter import Finding, Record, Run


@dataclass(frozen=True)
class _Result:
    """What a run prints and returns."""

    log: str
    summary: str
    code: int


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line and return its exit code.

    An error or blocked mandatory evidence exits 1. An empty check or a command that cannot run exits 2: the folder has
    no OpenSpec specs or changes, a folder, a file or the record cannot be read or written, the record is corrupt or
    newer, `earnest check` has no model in `EARNEST_JUDGE` or the model or mutmut cannot run, or the reader of the log or
    the summary goes away. An interrupt (Ctrl-C, SIGTERM or SIGHUP) also exits 2, after the run's cleanup.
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
        return _main(argv)
    except KeyboardInterrupt:  # raised after the run's processes and temp copy are cleaned up on the way out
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


def _main(argv: Sequence[str] | None) -> int:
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
        help="lint, measure the code each tagged test runs, ask the model named by EARNEST_JUDGE, and run mutmut",
    )
    for command in (lint, check):
        command.add_argument(
            "--change", action="append", metavar="NAME", help="apply one open change to the main specs"
        )
    args = parser.parse_args(argv)
    if args.change and len(args.change) > 1:
        parser.error("--change selects one open change and can only be given once")
    change = args.change[0] if args.change else None
    try:
        root = Path.cwd()
        handler = _lint if args.command == "lint" else _check
        result = handler(root) if change is None else handler(root, change)
    except (OSError, specs.SpecsError, reporter.RecordError, judge.JudgeError, evidence.EvidenceError) as error:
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
    record = reporter.read_record(root) if change is None else reporter.read_record(root, index.scope)
    levels = structural.traced(index)
    return index, levels, structural.check(index), record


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
    """Keep the same scope on every report, including stops before judgement."""
    run = run or Run()
    if index.scope != "main":
        run = replace(run, scope=index.scope, requirements=_requirements(index))
    summary = reporter.summary(findings, levels)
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
        levels = evidence.evidenced(levels, record.evidence, current, judged=False)
    return _report(index, levels, findings)


def _check(root: Path, change: str | None = None) -> _Result:
    """Require current test passes before judgement or reuse, then save the completed mutation check."""
    model = judge.load_model(os.environ.get("EARNEST_JUDGE"), root)  # before any file is read
    scope = "main" if change is None else f"change:{change}"
    version = evidence.input_version(root, scope)
    index, levels, findings, record = _read(root, change)
    if index.invalid or not levels:
        return _report(index, levels, findings, blocked=True)
    required = evidence.required_cases(root, index)
    binding = coverage.attempt_binding(root, version, scope)
    measured = coverage.discover(root, index, required, binding=binding, version=version)
    validation = evidence.validate(root, version, required, measured, scope)
    index = measured.index
    gaps = structural.measured(index, levels, validation.empty)
    findings.extend(validation.findings)
    findings.extend(gaps)
    if validation.blocked:
        return _report(index, levels, findings, blocked=True)

    judged = judge.judge(index, levels, model, root, record)
    evidence.verify_inputs(root, version, scope)
    proof = evidence.gather(root, index, judged.levels, failing=measured.failing)
    failed = evidence.evidence_failed(root, index, proof)
    kept = evidence.entries(root, index, judged.levels, proof, failed)
    entries = evidence.merged(record.evidence, kept, index, judged.levels)
    current = evidence.keys(root, index, entries)  # a held key counts only when the tree still gives it
    levels = evidence.evidenced(judged.levels, entries, current, judged=True)
    findings = [*findings, *judged.findings, *failed]
    record.judge.update(judged.slot)
    record.evidence = entries
    evidence.verify_inputs(root, version, scope)
    reporter.write_record(root, record)
    run = Run(model=model.id, prompt=judge.PROMPT_HASH, observations=tuple(judged.observations), evidence=True)
    return _report(index, levels, findings, run)
