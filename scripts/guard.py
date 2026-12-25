"""Guard the requirements listed in `.github/guarded-requirements.txt` against a change that breaks their test evidence.

    uv run --project packages/earnest python scripts/guard.py list --base HEAD^1
    uv run --project packages/earnest python scripts/guard.py plan /tmp/plan.pkl
    uv run --project packages/earnest python scripts/guard.py shard /tmp/plan.pkl 0 /tmp/results/shard-0.pkl
    uv run --project packages/earnest python scripts/guard.py verdict /tmp/plan.pkl /tmp/results

`plan` measures the linked tests once and splits the measured lines of the listed requirements into shards. Each
`shard` tries the mutants of its lines under the linked tests of every requirement. `verdict` puts all shards together
and applies Earnest's own rules. It fails when a shard is missing.

This covers the offline part of `earnest check` alone: canned answers stand in for the judge, so nobody has asked
whether the code and tests satisfy a requirement, or whether its `**Equivalent**` and `**Unmutable**` marks are right.
It saves no assessment. Read plans and results only from the same run: they are pickles, which can run code.
"""

import argparse
import ast
import hashlib
import os
import pickle
import re
import shlex
import subprocess
import sys
import tempfile
from bisect import bisect_right
from collections import Counter, defaultdict
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from math import inf
from pathlib import Path, PurePosixPath
from unittest import mock

from earnest import (
    cli,
    coverage,
    evidence,
    judge,
    pytest_runner,
    reporter,
    specs,
    structural,
)
from earnest.index import Index, Item, Region

LIST = ".github/guarded-requirements.txt"
SCOPE = "offline test evidence only: canned answers stand in for the judge, so no requirement or mark was judged"
CANNED = "CANNED for the offline guard. No model read the code or the tests."
MEASURED_LINES = (
    250  # of the listed requirements in one shard, before the next shard starts
)
MAX_SHARDS = 20  # the jobs that a free GitHub account runs at once
_ENTRY = re.compile(r"(?P<id>[a-z0-9-]+-req-[1-9][0-9]*)")
_BINDINGS = re.compile(
    r"^from pytest_bdd import (?:\([^)]*|.*)\bscenarios?\b", re.MULTILINE
)
_RETIRED = re.compile(r"retired (?P<id>[a-z0-9-]+-req-[1-9][0-9]*): (?P<reason>\S.*)")

# pytest's exit codes when it collected tests, met an error in some files, or found none
_COLLECTED = (0, 2, 5)

type Line = tuple[str, int]  # a file and a line
type Block = tuple[str, int]  # a file and the first line of a statement


class GuardError(Exception):
    """The guard cannot vouch for the listed requirements."""


class Canned:
    """Stand in for the judge: every answer is the one that lets the evidence decide alone."""

    id = "stub:offline-guard"

    def ask(self, question: judge.Question) -> judge.Verdict:
        """Call the requirement satisfied, at the first line of its code or tests."""
        first = question.regions[0]
        return judge.Verdict("satisfied", CANNED, first.path, first.first)

    def change(self, _subject: str, _text: str, /) -> bool:
        """Never reached, since the guard starts from an empty record."""
        return True

    def equivalent(
        self, _subject: str, _fingerprint: str, _text: str, /
    ) -> tuple[str, str]:
        """Accept a person's mark unread."""
        return "equivalent", CANNED

    def unmutable(
        self, _subject: str, _text: str, tests: Sequence[Region], /
    ) -> tuple[str, str, str, int]:
        """Accept a person's mark unread."""
        return "satisfied", CANNED, tests[0].path, tests[0].first


@dataclass(frozen=True)
class Plan:
    """One measurement of the unchanged code, and the lines whose mutants each shard tries."""

    version: str
    guarded: tuple[str, ...]
    measured: evidence.Measurement
    left_out: frozenset[
        str
    ]  # unlisted requirements with an unmet test, whose tests catch nothing here
    shards: tuple[frozenset[Line], ...]


@dataclass(frozen=True)
class Result:
    """What one shard found, bound to the exact plan it worked from."""

    plan: str
    shard: int
    found: evidence._Found


def entries(text: str) -> tuple[dict[str, str], list[str]]:
    """Read the list: each ID with an empty string, or with the reason why it is retired, and the faults."""
    found: dict[str, str] = {}
    faults = []
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        match = _ENTRY.fullmatch(line) or _RETIRED.fullmatch(line)
        if match is None:
            faults.append(
                f"{LIST}:{number}: write `<id>` or `retired <id>: <reason>`, not `{line}`"
            )
        elif match["id"] in found:
            faults.append(f"{LIST}:{number}: {match['id']} is listed twice")
        else:
            found[match["id"]] = match.groupdict().get("reason") or ""
    return found, faults


def compared(
    now: Mapping[str, str], before: Mapping[str, str], defined: Collection[str]
) -> tuple[list[str], list[str]]:
    """Return the faults of a list against the base branch's list and the specs, and what a reviewer must see."""
    faults = [
        f"{req} was on the base branch's list and is gone. Restore it, or write `retired {req}: <reason>`"
        for req in before
        if req not in now
    ]
    faults += [
        f"{req} is guarded, but no main spec defines it. Restore it, or write `retired {req}: <reason>`"
        for req, reason in now.items()
        if not reason and req not in defined
    ]
    notes = [
        f"{req} is no longer guarded: {reason}"
        for req, reason in now.items()
        if reason and not before.get(req) and req in before
    ]
    return faults, notes


def _git(*args: str) -> str:
    done = subprocess.run(["git", *args], capture_output=True, text=True, check=False)
    if done.returncode != 0:
        message = f"git {' '.join(args)} failed: {done.stderr.strip()}"
        raise GuardError(message)
    return done.stdout


def base_list(base: str) -> str:
    """Read the list of the base commit. Only a base that lacks the file has an empty one."""
    commit = _git("rev-parse", "--verify", f"{base}^{{commit}}").strip()
    return (
        _git("show", f"{commit}:{LIST}") if _git("ls-tree", commit, "--", LIST) else ""
    )


def guarded(root: Path) -> tuple[str, ...]:
    """Return the listed requirements that are not retired."""
    found, faults = entries((root / LIST).read_text(encoding="utf-8"))
    if faults:
        raise GuardError("\n".join(faults))
    return tuple(req for req, reason in found.items() if not reason)


def check_list(root: Path, base: str) -> tuple[str, ...]:
    """Fail when the list lost an entry without a recorded reason."""
    now, faults = entries((root / LIST).read_text(encoding="utf-8"))
    before, _ = entries(
        base_list(base)
    )  # a fault of the base must not stop the change that repairs it
    defined = {str(item.id) for item in cli._read(root)[0].defined.values()}
    more, notes = compared(now, before, defined)
    for note in notes:
        print(f"::warning file={LIST},title=Requirement retired from the guard::{note}")
    if faults or more:
        raise GuardError("\n".join([*faults, *more]))
    return tuple(req for req, reason in now.items() if not reason)


class Code:
    """The functions of the project, to share out their lines and to tell whose tests call them."""

    def __init__(self, root: Path) -> None:
        """Read each file when it is first needed."""
        self._root = root
        self._files: dict[str, list[tuple[int, float]]] = {}

    def _blocks(self, path: str) -> list[tuple[int, float]]:
        """Return the first line of each statement of the file and its classes, and where a function's body starts.

        Any other statement has no body, since mutmut changes functions alone.
        """
        if path not in self._files:
            found = {1: inf}
            tree = ast.parse((self._root / path).read_text(encoding="utf-8-sig"))
            for each in tree.body:
                inner = each.body if isinstance(each, ast.ClassDef) else ()
                for node in (each, *inner):
                    decorators = getattr(node, "decorator_list", ())
                    first = min([node.lineno, *(each.lineno for each in decorators)])
                    function = isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
                    found[first] = node.body[0].lineno if function else inf
            self._files[path] = sorted(found.items())
        return self._files[path]

    def block(self, path: str, line: int) -> tuple[Block, float]:
        """Return the statement that holds a line, and where its body starts."""
        blocks = self._blocks(path)
        first, body = blocks[bisect_right(blocks, (line, inf)) - 1]
        return (path, first), body

    def called(self, lines: Iterable[Line]) -> set[Block]:
        """Return the functions with a measured line in the body. The `def` line alone runs on import."""
        found = ((line, self.block(path, line)) for path, line in lines)
        return {block for line, (block, body) in found if line >= body}


def split(root: Path, lines: Iterable[Line]) -> tuple[frozenset[Line], ...]:
    """Share out the measured lines, the largest function first. Each line goes to exactly one shard."""
    code = Code(root)
    held: dict[Block, set[Line]] = defaultdict(set)
    weights: Counter[Block] = Counter()
    for path, line in lines:
        block, body = code.block(path, line)
        held[block].add((path, line))
        weights[block] += body < inf
    count = min(MAX_SHARDS, max(1, -(-weights.total() // MEASURED_LINES)))
    shards: list[set[Line]] = [set() for _ in range(count)]
    loads = [0] * count
    for block in sorted(held, key=lambda each: (-weights[each], each)):
        at = loads.index(min(loads))
        shards[at] |= held[block]
        loads[at] += weights[block]
    return tuple(frozenset(shard) for shard in shards if shard)


def _selected(
    index: Index, left_out: Collection[str]
) -> dict[str, tuple[Item, list[Region]]]:
    """Return the measured Python lines of each traced requirement, as `evidence.gather` selects them."""
    levels = structural.traced(index)
    files = evidence.mutation_files(index, levels)
    return {
        req: (item, [region for region in code if region.path in files])
        for req, (item, code) in evidence._mutated(index, files).items()
        if levels[req] == "traced" and req not in left_out
    }


def linked(root: Path, required: Iterable[evidence.RequiredCase]) -> list[str]:
    """Return the tagged tests and all files that bind BDD scenarios, named from the test folder.

    A file of bindings that this misses leaves its scenario without a run, which stops the plan.
    """
    folder = evidence.test_folder(root)
    files = [
        name
        for name in evidence._project_paths(
            root
        )  # the files of the copy that pytest runs in
        if (path := PurePosixPath(name)).match("test_*.py")
        and path.is_relative_to(folder)
        and "fixtures" not in path.parts
        and _BINDINGS.search((root / name).read_text(encoding="utf-8"))
    ]
    nodes = sorted({case.node for case in required if case.node is not None})
    left = [node for node in nodes if node.partition("::")[0] not in files]
    return [evidence.within(folder, name) for name in (*left, *files)]


def collected(copy: Path, options: list[str], folder: str, root: Path) -> list[str]:
    """Return the cases that pytest collects by the project's own settings, named from the test folder.

    A file with a collection error adds none, so the tests in it are missing for their own requirements alone.
    """
    path = os.pathsep.join(evidence.python_path(root, copy.resolve()))
    env = evidence._environment() | ({"PYTHONPATH": path} if path else {})
    command = [sys.executable, "-m", "pytest", "-p", "no:cacheprovider"]
    command += ["-o", f"addopts={shlex.join(options)}", "--rootdir=."]
    # The number replaces any -q or -v of the project, so that each case is one line
    command += ["--collect-only", "--verbosity=-1"]
    done = evidence._process(command, copy / folder, env)
    if done is None:
        message = "pytest timed out while it collected the tests"
        raise GuardError(message)
    out = done.stdout.decode(errors="replace")
    if done.returncode not in _COLLECTED:
        rest = (out + done.stderr.decode(errors="replace"))[-1000:]
        message = (
            f"pytest cannot collect the tests, exit code {done.returncode}: {rest}"
        )
        raise GuardError(message)
    return [line for line in out.splitlines() if "::" in line]


def run_only(tests: Sequence[str]) -> Callable[..., pytest_runner.RunnerResult]:
    """Return a stand-in for `pytest_runner.run` that runs these tests alone, through that function itself.

    pytest runs a test that is named to it even if the project's settings no longer collect it, and stops at a name
    that it cannot find. So a test that a whole run does not collect is not named, and counts as missing.
    """
    original = pytest_runner.run

    def run(
        copy: Path, options: list[str], binding: str, test_folder: str, root: Path
    ) -> pytest_runner.RunnerResult:
        cases = collected(copy, options, test_folder, root)
        known = {case.partition("[")[0] for case in cases}
        known |= {case.partition("::")[0] for case in cases}
        found = [test for test in tests if test in known]
        if not found:  # an empty list of names would run every test
            return pytest_runner.RunnerResult((), {}, (), set())
        with tempfile.TemporaryDirectory(prefix="earnest-guard-") as folder:
            names = Path(folder) / "tests"
            names.write_text("\n".join(found), encoding="utf-8")
            return original(copy, [*options, f"@{names}"], binding, test_folder, root)

    return run


def make_plan(root: Path, reqs: tuple[str, ...]) -> Plan:
    """Run the linked tests once on the unchanged code, as `earnest check` runs all tests before it asks a judge."""
    version = evidence.input_version(root)
    index, levels, _, _ = cli._read(root)
    required = evidence.required_cases(root, index)
    if index.invalid or not levels:
        message = "the specs cannot be checked: see `earnest lint`"
        raise GuardError(message)
    if untraced := [req for req in reqs if levels.get(req) != "traced"]:
        message = (
            f"{', '.join(untraced)} lacks a linked test or scenario: see `earnest lint`"
        )
        raise GuardError(message)
    tests = linked(root, required)
    print(f"running {len(tests)} linked tests and files of BDD bindings", flush=True)
    with mock.patch.object(pytest_runner, "run", run_only(tests)):
        measured = coverage.discover(root, index, required, version=version)
    if measured.jest is not None:
        message = "a linked test runs under Jest, which this guard cannot split"
        raise GuardError(message)
    validation = evidence.validate(root, version, required, measured)
    gaps = structural.measured(measured.index, levels, validation.empty)
    unmet = sorted({*validation.findings, *gaps})
    if rows := [
        f"{each.path}:{each.line}: {each.message}"
        for each in unmet
        if each.subject in reqs
    ]:
        message = "\n".join(["a guarded requirement has an unmet test:", *rows])
        raise GuardError(message)
    left_out = frozenset(each.subject for each in unmet)
    if left_out:
        names = ", ".join(sorted(left_out))
        print(f"Left out, since their own tests do not all pass on their code: {names}")
    selected = _selected(measured.index, left_out)
    lines = {
        line for req in reqs if req in selected for line in _lines(selected[req][1])
    }
    return Plan(version, reqs, measured, left_out, split(root, lines))


def _lines(regions: Iterable[Region]) -> set[Line]:
    return {
        (region.path, line)
        for region in regions
        for line in range(region.first, region.last + 1)
    }


def _within(regions: Iterable[Region], lines: Collection[Line]) -> list[Region]:
    """Cut regions down to these lines."""
    return [
        replace(region, first=line, last=line)
        for region in regions
        for line in range(region.first, region.last + 1)
        if (region.path, line) in lines
    ]


def run_shard(root: Path, plan: Plan, digest: str, number: int) -> Result:
    """Try the mutants on this shard's lines under the linked tests of the listed requirements, then of all.

    The tests of the listed ones alone are far fewer. What they catch is caught, so the second run follows only when
    a mutant without a mark survives them. It starts anew, since its result has to stand on its own.
    """
    evidence.verify_inputs(root, plan.version)
    index, lines = plan.measured.index, plan.shards[number]
    code = Code(root)
    here = {code.block(*line)[0] for line in lines}
    listed: dict[str, tuple[Item, list[Region]]] = {}
    callers: dict[str, tuple[Item, list[Region]]] = {}
    for req, (item, regions) in _selected(index, plan.left_out).items():
        if req in plan.guarded:
            if held := _within(regions, lines):
                listed[req] = item, held
        elif here & code.called(_lines(regions)):
            callers[req] = (
                item,
                [],
            )  # only its tests: a mutant that survives counts against the listed ones alone
    source = evidence._KeyInputs(root, index, evidence._tool())
    inputs = {req: source.key(item) for req, (item, _) in {**listed, **callers}.items()}
    found = evidence._python_campaign(source, listed, inputs, every=False)
    open_ = evidence._open_survivors(index, found.mutants)
    print(
        f"survivors under the tests of the listed requirements: {dict(open_)}",
        flush=True,
    )
    if open_ and callers:
        print(
            f"trying again with the tests of {len(callers)} other requirements",
            flush=True,
        )
        found = evidence._python_campaign(
            source, {**listed, **callers}, inputs, every=False
        )
    evidence.verify_inputs(root, plan.version)
    return Result(digest, number, found)


def joined(plan: Plan, digest: str, results: Sequence[Result]) -> evidence._Found:
    """Put the shards together, and refuse anything but one result of this plan for each."""
    if any(result.plan != digest for result in results):
        message = "a shard's result belongs to another plan"
        raise GuardError(message)
    numbers = sorted(result.shard for result in results)
    if numbers != list(range(len(plan.shards))):
        message = f"expected one result for each of the {len(plan.shards)} shards, and found {numbers}"
        raise GuardError(message)
    own: dict[str, bool] = {}
    for result in results:
        for req, caught in result.found.own.items():
            own[req] = caught or own.get(req, False)
    return evidence._Found(
        [mutant for result in results for mutant in result.found.mutants], own
    )


def judged(root: Path, plan: Plan, found: evidence._Found) -> list[str]:
    """Apply the rules that `earnest check` applies after its mutation run, and return why requirements fail."""
    evidence.verify_inputs(root, plan.version)
    index, record = plan.measured.index, reporter.Record()
    levels = {
        req: level
        for req, level in structural.traced(index).items()
        if req in plan.guarded
    }
    answers = judge.judge(index, levels, Canned(), root, record)
    with mock.patch.object(evidence, "_python_campaign", return_value=found):
        # The plan stops at a failing test of a guarded requirement, and leaves out the others that have one
        proof = evidence.gather(root, index, answers.levels, failing=())
    proof, marks = cli._settled(root, index, proof, Canned(), record)
    failed = evidence.evidence_failed(root, index, proof)
    kept = evidence.entries(root, index, answers.levels, proof, failed)
    current = evidence.keys(root, index, kept, equivalents=proof.equivalents)
    final = evidence.evidenced(answers.levels, kept, current, judged=True)
    found_here = (*answers.findings, *marks.findings, *failed, *proof.unchecked)
    errors = [
        each
        for each in found_here
        if each.level == "error" and each.subject in plan.guarded
    ]
    rows = [f"{each.path}:{each.line}: {each.message}" for each in errors]
    named = {each.subject for each in errors}
    for req in plan.guarded:
        accepted = len(proof.equivalents.get(req, {})) + (req in marks.cleared)
        print(
            f"{req}: {final.get(req, 'untraced')} offline, {accepted} marks accepted unjudged"
        )
        if (
            req not in named
            and final.get(req) != "evidenced"
            and req not in marks.cleared
        ):
            why = [each.message for each in proof.unchecked if each.subject == req]
            state = f"it is {final.get(req, 'untraced')}, not evidenced"
            rows.append(
                "; ".join([f"{req} has no complete test evidence: {state}", *why])
            )
    return rows


def _load[T](path: Path, kind: type[T]) -> T:
    try:
        loaded = pickle.loads(path.read_bytes())  # an artifact of this very run
    except (OSError, EOFError, pickle.UnpicklingError) as error:
        message = f"cannot read {path}: {error}"
        raise GuardError(message) from error
    if not isinstance(loaded, kind):
        message = f"{path} holds no {kind.__name__.lower()}"
        raise GuardError(message)
    return loaded


def _output(name: str, value: str) -> None:
    """Hand a value to the later jobs of the workflow."""
    if file := os.environ.get("GITHUB_OUTPUT"):
        with Path(file).open("a", encoding="utf-8") as out:
            out.write(f"{name}={value}\n")


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=f"Guard the listed requirements: {SCOPE}."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser(
        "list", help="compare the list with the base commit"
    ).add_argument("--base", required=True)
    for name in ("plan", "shard", "verdict"):
        command = commands.add_parser(name)
        command.add_argument("plan", type=Path)
        if name == "shard":
            command.add_argument("number", type=int)
        if name != "plan":
            command.add_argument("results", type=Path)
    return parser.parse_args()


def _run(root: Path, args: argparse.Namespace) -> None:
    if args.command == "list":
        reqs = check_list(root, args.base)
        _output("guarded", str(len(reqs)))
        print(
            f"{len(reqs)} requirements are guarded."
            if reqs
            else "::notice title=Guard::NOTHING IS GUARDED: the list names no requirement."
        )
        return
    if args.command == "plan":
        plan = make_plan(root, guarded(root))
        args.plan.write_bytes(pickle.dumps(plan))
        _output("shards", str(list(range(len(plan.shards)))))
        print(
            f"{len(plan.guarded)} requirements, {sum(map(len, plan.shards))} lines, {len(plan.shards)} shards"
        )
        return
    plan = _load(args.plan, Plan)
    digest = hashlib.sha256(args.plan.read_bytes()).hexdigest()
    if args.command == "shard":
        result = run_shard(root, plan, digest, args.number)
        args.results.parent.mkdir(parents=True, exist_ok=True)
        args.results.write_bytes(pickle.dumps(result))
        print(
            f"shard {args.number} tried {len({mutant.key for mutant in result.found.mutants})} mutants"
        )
        return
    if plan.guarded != guarded(root):
        message = "the plan is for another list"
        raise GuardError(message)
    results = [_load(path, Result) for path in sorted(args.results.glob("**/*.pkl"))]
    if rows := judged(root, plan, joined(plan, digest, results)):
        raise GuardError("\n".join(rows))
    print(f"All {len(plan.guarded)} guarded requirements keep their test evidence.")


def main() -> int:
    """Run one step of the guard: 0 when it passes, 1 when a guarded requirement or the list does not, or cannot be told."""
    args = _arguments()
    print(f"guard {args.command} ({SCOPE})")
    try:
        _run(Path.cwd(), args)
    except (
        GuardError,
        evidence.EvidenceError,
        judge.JudgeError,
        reporter.RecordError,
        specs.SpecsError,
        OSError,
    ) as error:
        print(f"guard: FAILED\n{error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
