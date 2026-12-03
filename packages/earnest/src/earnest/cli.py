"""Command surface: `earnest check`, which wires the scanner, the index and the checks."""

import argparse
import os
import signal
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from earnest import adapters, ears, evidence, git, judge, reporter, structural
from earnest.index import Source, build_index
from earnest.reporter import Finding, Run


@dataclass(frozen=True)
class _World:
    """Everything one run reads before it decides anything."""

    root: Path
    commit: str
    sources: list[Source]
    dirty: bool
    record: reporter.Record


@dataclass(frozen=True)
class _Result:
    """What a run prints and returns."""

    log: str
    summary: str
    code: int


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line and return its exit code.

    The exit code is 0 when no finding is error-level, 1 when one is, and 2 when the command cannot run: Git cannot
    answer, a file or the record cannot be read or written, the record is corrupt or newer, the judge's model or mutmut
    cannot run, or the reader of the log or the summary goes away. An interrupt (Ctrl-C, SIGTERM or SIGHUP) also exits 2, after the run's cleanup.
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
    # main never dispatches on the bare command, so a bare `earnest` must stop here rather than run the check
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="trace the repository; SARIF 2.1.0 on stdout, a summary on stderr")
    check.add_argument("--judge", action="store_true", help="ask the model EARNEST_JUDGE names each judge question")
    check.add_argument(
        "--evidence", action="store_true", help="run the tests and mutmut on the tagged code; implies --judge"
    )
    args = parser.parse_args(argv)
    try:
        result = _check(_read(), args)
    except (git.GitError, OSError, reporter.RecordError, judge.JudgeError, evidence.EvidenceError) as error:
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


def _read() -> _World:
    root = git.repo_root(Path.cwd())
    commit = git.head_commit(root)
    files = git.work_tree_files(root)
    sources = adapters.scan(root, files)
    dirty = any(adapters.reads(path) for path in git.changes(root))
    return _World(root, commit, sources, dirty, reporter.read_record(root))


def _check(world: _World, args: argparse.Namespace) -> _Result:
    model = judge.load_model(os.environ.get("EARNEST_JUDGE"), world.root) if args.judge or args.evidence else None
    index = build_index(world.sources)
    levels = structural.traced(index)
    asked: list[Finding] = []
    cache: dict[str, object] | None = None
    observations: tuple[Mapping[str, object], ...] | None = None
    if model is not None:
        judged = judge.judge(index, levels, model, world.root, world.record)
        levels, asked, cache, observations = judged.levels, judged.findings, judged.cache, tuple(judged.observations)
    proof = evidence.gather(world.root, index, levels) if args.evidence else None  # after the judge
    failed = evidence.evidence_failed(world.root, index, proof) if proof is not None else []
    entries = world.record.evidence
    if proof is not None:
        stamp = {"commit": world.commit, "dirty": world.dirty}
        kept = evidence.entries(world.root, index, levels, proof, failed)
        entries = evidence.merged(
            world.record.evidence, {req: {**entry, **stamp} for req, entry in kept.items()}, index, levels
        )
    current = evidence.keys(world.root, index, entries)  # a held key counts only when the tree still gives it
    levels = evidence.evidenced(levels, entries, current, judged=model is not None)
    findings = [*structural.check(index), *ears.findings(index), *asked, *failed]
    if cache is not None:
        world.record.judge, world.record.evidence = cache, entries
        reporter.write_record(world.root, world.record)
    run = Run(
        world.commit,
        world.dirty,
        model=None if model is None else model.id,
        prompt=None if model is None else judge.PROMPT_HASH,
        observations=observations,
        evidence=args.evidence,
    )
    code = 1 if any(found.level == "error" for found in findings) else 0
    return _Result(reporter.sarif(findings, levels, run), reporter.summary(findings, levels), code)
