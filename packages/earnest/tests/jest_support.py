"""Disposable TypeScript projects, checked with a scripted `node` or, on request, with the real Jest toolchain.

The project files are real TypeScript that behaves as each script states. Ordinary CI has no Node packages, so
`fixtures/jest-runtime/node.py` reports the scripted cases. With EARNEST_TEST_REAL_JEST=1 the same files run under the
real Jest packages of EARNEST_TEST_JEST_ROOT, or of the repository root, and an unusable toolchain fails the test.
The judge is an offline stub in both modes.
"""

import json
import os
import shutil
import subprocess
import sys
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from unittest.mock import patch

import pytest

from earnest import coverage, evidence, reporter
from tests.judge_support import answer
from tests.open_changes_support import Result, invoke
from tests.sarif import read, write
from tests.spec_text import SPEC, block, spec


REAL = os.environ.get("EARNEST_TEST_REAL_JEST") == "1"
RUNTIME = Path(__file__).parent / "fixtures" / "jest-runtime" / "node.py"
REPOSITORY = next(top for top in Path(__file__).resolve().parents if (top / "mise.toml").is_file())
PACKAGES = {
    "jest": "30.2.0",
    "jest-circus": "30.2.0",
    "jest-environment-node": "30.2.0",
    "babel-jest": "30.2.0",
    "@babel/core": "7.29.21",
    "@babel/parser": "7.29.21",
    "@babel/preset-typescript": "7.27.1",
    "@babel/plugin-transform-modules-commonjs": "7.27.1",
}
CHANGES = {
    "+": "-",
    "-": "+",
    "<": ">=",
    ">": "<=",
    "<=": "<",
    ">=": ">",
    "==": "!=",
    "!=": "==",
    "===": "!==",
    "!==": "===",
}
SHORT_TIMEOUT = 3  # seconds, enough for the scripted node to answer and far below its simulated hang
real_only = pytest.mark.skipif(not REAL, reason="set EARNEST_TEST_REAL_JEST=1 to run the real Jest packages")


def requirement(number: int, name: str, statement: str) -> str:
    """Return a requirement of 13 lines, so that the headings start at lines 9, 22 and 35 of the spec."""
    return block(name, f"shop-req-{number}", f"shop-scn-{number}", statement=statement)


def heading(number: int) -> tuple[str, int]:
    return SPEC, 9 + 13 * (number - 1)


@dataclass(frozen=True)
class Site:
    """The only operator of its kind on one original line."""

    path: str
    line: int
    operator: str

    def column(self, root: Path) -> int:
        text = read(root, self.path).split("\n")[self.line - 1]
        assert text.count(f" {self.operator} ") == 1, (self, text)
        return text.index(f" {self.operator} ") + 2


@dataclass(frozen=True)
class Case:
    """What one registered test does. `call` is the text that starts the call, unique in its file."""

    file: str
    call: str
    hits: Mapping[str, tuple[int, ...]]
    sites: tuple[Site, ...] = ()
    kills: tuple[Site, ...] = ()
    crashes: tuple[Site, ...] = ()
    context: Mapping[str, tuple[int, ...]] = field(default_factory=dict)
    excluded: Mapping[str, tuple[tuple[int, int], ...]] = field(default_factory=dict)
    loaded: tuple[str, ...] = ()
    status: str = "passed"
    phase: str = "call"  # where a failed case first failed
    scenario: str = ""
    feature: str = ""
    example: int = 0
    omit: tuple[str, ...] = ()
    ordinal: int = 0
    located: bool = True  # False when the test is registered through another name, such as `const check = test`
    dependent: bool = False  # it passes only after another test of the file

    def position(self, root: Path) -> tuple[int, int]:
        text = read(root, self.file)
        assert text.count(self.call) == 1, (self.call, text)
        before = text[: text.index(self.call)]
        return before.count("\n") + 1, len(before) - (before.rfind("\n") + 1) + 1

    def node(self, root: Path) -> str:
        if not self.located:
            return f"{self.file}::unlocated[#{self.ordinal or 1}]"
        line, column = self.position(root)
        suffix = f"[{self.example}]" if self.scenario else f"[#{self.ordinal}]" if self.ordinal else ""
        return f"{self.file}::{line}:{column}{suffix}"

    def record(self, root: Path) -> dict[str, object]:
        """State the whole observation for the fake, including the changes that this case notices."""
        line, column = self.position(root)
        failed = self.status == "failed"
        spots = {site: [site.path, site.line, site.column(root)] for site in (*self.sites, *self.kills, *self.crashes)}
        return {
            "node": self.node(root),
            "file": self.file,
            "line": line if self.located else None,
            "column": column if self.located else None,
            "origin": [line],
            "title": self.scenario or self.call.partition('"')[2].partition('"')[0],
            "status": self.status,
            "phase": self.phase if failed else None,
            "assertion": failed and self.phase == "call",
            "message": "expect(received).toBe(expected)" if failed else "",
            "hits": {path: list(lines) for path, lines in self.hits.items()},
            "context": {path: list(lines) for path, lines in self.context.items()},
            "excluded": {path: [list(arm) for arm in arms] for path, arms in self.excluded.items()},
            "sites": [
                {
                    "path": site.path,
                    "line": site.line,
                    "column": spots[site][2],
                    "operator": site.operator,
                    "replacement": CHANGES[site.operator],
                }
                for site in self.sites
            ],
            "loaded": list(self.loaded),
            "kills": [spots[site] for site in self.kills],
            "crashes": [spots[site] for site in self.crashes],
            "dependent": self.dependent,
            "binding": {"path": self.feature, "id": self.scenario, "example": self.example, "omit": list(self.omit)}
            if self.scenario
            else None,
        }


@dataclass(frozen=True)
class Fault:
    """A bad outcome of the fake at `any` launch or one kind of it.

    These are the `original` run, an owner's unchanged cases `alone`, any `mutation`, and a site's `path:line:op`.
    """

    kind: str
    when: str = "original"


@dataclass(frozen=True)
class Source:
    """What the bridge reads in one production file. Without a load `loaded` is None."""

    lines: tuple[int, ...] = ()
    loaded: tuple[int, ...] | None = ()
    mixed: tuple[int, ...] = ()
    error: str = ""

    def record(self) -> dict[str, object]:
        if self.error:
            return {"error": self.error}
        loaded = None if self.loaded is None else list(self.loaded)
        return {"loaded": loaded, "lines": list(self.lines), "mixed": list(self.mixed)}


def at(site: Site) -> str:
    return f"{site.path}:{site.line}:{site.operator}"


@dataclass(frozen=True)
class Check:
    """One command with the observed measurement, mutation outcomes, record writes and processes."""

    result: Result
    measured: evidence.Measurement | None
    proof: evidence.Evidence | None
    writes: int
    launches: list[dict[str, object]]
    programs: list[list[str]]

    @property
    def requests(self) -> list[dict]:
        return [launch["request"] for launch in self.launches if launch["request"] is not None]

    @property
    def originals(self) -> list[dict]:
        return [request for request in self.requests if request["mutation"] is None and request["selected"] is None]

    @property
    def alone(self) -> list[dict]:
        """Return the runs of one owner's unchanged cases, which come before its changes."""
        return [request for request in self.requests if request["mutation"] is None and request["selected"] is not None]

    @property
    def changes(self) -> list[dict]:
        return [request for request in self.requests if request["mutation"] is not None]

    def hits(self, node: str) -> set[tuple[str, int]]:
        assert self.measured is not None, self.result.err
        assert node in self.measured.hits, (node, sorted(self.measured.hits), self.result.err)
        return set(self.measured.hits[node])

    def judged(self, subject: str) -> dict[str, set[int]]:
        """Return the lines that the implementation question of one requirement shows, by file."""
        (question,) = [q for q in self.result.questions if (q.subject, q.kind) == (subject, "implemented")]
        lines: dict[str, set[int]] = {}
        for region in question.tagged["implemented"]:
            lines.setdefault(region.path, set()).update(range(region.first, region.last + 1))
        return lines

    def outcomes(self, code: int) -> set[tuple[str, str, int]]:
        """Return the owner, file and line of each mutation outcome: 1 for a detection and 0 for a survivor."""
        assert self.proof is not None, self.result.err
        return {(m.subject, m.path, m.line) for m in self.proof.mutants if m.code == code}


def toolchain() -> Path:
    """Return the real packages, or fail: with the switch set a missing toolchain is never a skip."""
    modules = Path(os.environ.get("EARNEST_TEST_JEST_ROOT") or REPOSITORY).resolve() / "node_modules"
    missing = [name for name in PACKAGES if not (modules / name / "package.json").is_file()]
    if shutil.which("node") is None:
        missing.insert(0, "node")
    if missing:
        pytest.fail(f"EARNEST_TEST_REAL_JEST=1 needs {', '.join(missing)}, looked for packages in {modules}")
    return modules


class JestProject:
    """A project folder, its installed packages and a private `node` that is first on PATH."""

    def __init__(self, folder: Path) -> None:
        """Install the packages, linked when real and as bare manifests otherwise."""
        self.root, self.tools = folder / "project", folder / "bin"
        self.path: str | None = None  # the whole search path, for a check without Node
        self.cases: tuple[Case, ...] = ()
        self._replaced = 0
        self._original: Path | None = None
        self.root.mkdir(parents=True)
        self.tools.mkdir()
        node = self.tools / "node"
        node.write_text(f"#!{sys.executable} -IS\n{RUNTIME.read_text(encoding='utf-8')}", encoding="utf-8")
        node.chmod(0o700)
        if REAL:
            (self.root / "node_modules").symlink_to(toolchain(), target_is_directory=True)
        else:
            self._manifests(PACKAGES)

    def _manifests(self, versions: Mapping[str, str]) -> None:
        for name, version in versions.items():
            write(self.root, f"node_modules/{name}/package.json", json.dumps({"name": name, "version": version}))

    def versions(self) -> dict[str, str]:
        installed = {name: self.root / "node_modules" / name / "package.json" for name in PACKAGES}
        return {name: json.loads(file.read_text())["version"] for name, file in installed.items() if file.is_file()}

    def install(self, changed: Mapping[str, str | None]) -> None:
        """Set the present packages aside for bare manifests with other versions, or without the packages set to None."""
        versions = {**self.versions(), **changed}
        self.set_aside()
        self._manifests({name: version for name, version in versions.items() if version is not None})

    def set_aside(self) -> None:
        """Move the installed packages out of the project, remembering the first ones as the originals."""
        self._replaced += 1
        target = self.tools.parent / f"modules-{self._replaced}"
        (self.root / "node_modules").rename(target)
        self._original = self._original or target

    def restore(self) -> None:
        """Put the original packages back."""
        assert self._original is not None
        original, self._original = self._original, None
        if (self.root / "node_modules").exists():
            self._replaced += 1
            (self.root / "node_modules").rename(self.tools.parent / f"modules-{self._replaced}")
        original.rename(self.root / "node_modules")

    def write(self, files: Mapping[str, str]) -> None:
        for path, text in files.items():
            write(self.root, path, text)

    def edit(self, path: str, old: str, new: str) -> None:
        text = read(self.root, path)
        assert text.count(old) == 1, (path, old)
        write(self.root, path, text.replace(old, new))

    def script(
        self,
        *cases: Case,
        faults: tuple[Fault, ...] = (),
        fake: bool = False,
        sources: Mapping[str, Source] | None = None,
    ) -> None:
        """State what the files now do. A fault or `fake` keeps the scripted node, since no real tool gives it.

        `sources` states the files that hold more than the lines that the cases run.
        """
        self.cases = cases
        inventory: dict[str, set[int]] = {}
        for case in cases:
            for path, lines in case.hits.items():
                inventory.setdefault(path, set()).update(lines)
        for path, source in (sources or {}).items():
            if source.loaded is not None and not source.error:
                inventory.setdefault(path, set()).update(set(source.lines) - set(source.loaded))
        real = shutil.which("node") if REAL and not faults and not fake else None
        script = {
            "real": real,
            "versions": self.versions(),
            "faults": [{"kind": fault.kind, "when": fault.when} for fault in faults],
            "inventory": {path: sorted(lines) for path, lines in inventory.items()},
            "sources": {path: source.record() for path, source in (sources or {}).items()},
            "cases": [case.record(self.root) for case in cases],
        }
        write(self.tools, "script.json", json.dumps(script))

    def node(self, call: str) -> str:
        """Return the node name of the scripted case whose call starts with the text."""
        (case,) = [case for case in self.cases if case.call.startswith(call)]
        return case.node(self.root)

    def answers(self, locations: Mapping[str, tuple[str, int, str]]) -> None:
        """Satisfy both questions about each requirement, citing a code line and its test file."""
        stub = {
            subject: {"implemented": answer(file=path, line=line), "tested": answer(file=test, line=1)}
            for subject, (path, line, test) in locations.items()
        }
        write(self.root, "stub.json", json.dumps(stub))

    def launches(self) -> list[dict[str, object]]:
        log = self.tools / "launches.jsonl"
        return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []

    def search_path(self) -> str:
        return self.path if self.path is not None else os.pathsep.join([str(self.tools), os.environ.get("PATH", "")])

    def run(self, capsys: pytest.CaptureFixture[str], *args: str) -> Check:
        """Run the real CLI, observing its measurement, mutations, writes and child processes without changing them."""
        measurements, proofs, programs = [], [], []
        discover, gather, start = coverage.discover, evidence.gather, subprocess.Popen.__init__
        earlier = len(self.launches())

        def measure(*positional, **named):
            measurements.append(discover(*positional, **named))
            return measurements[-1]

        def challenge(*positional, **named):
            proofs.append(gather(*positional, **named))
            return proofs[-1]

        def launch(process, command, *positional, **named):
            programs.append([os.fsdecode(part) for part in command])
            start(process, command, *positional, **named)

        with (
            patch.dict(os.environ, {"PATH": self.search_path()}),
            patch.object(coverage, "discover", measure),
            patch.object(evidence, "gather", challenge),
            patch.object(subprocess.Popen, "__init__", launch),
            patch.object(reporter, "write_record", wraps=reporter.write_record) as writer,
        ):
            result = invoke(self.root, capsys, *args)
        return Check(
            result,
            measurements[0] if measurements else None,
            proofs[0] if proofs else None,
            writer.call_count,
            self.launches()[earlier:],
            programs,
        )

    def check(self, capsys: pytest.CaptureFixture[str]) -> Check:
        return self.run(capsys, "check")

    def lint(self, capsys: pytest.CaptureFixture[str]) -> Check:
        return self.run(capsys, "lint")


@contextmanager
def short_timeout() -> Iterator[None]:
    """Shorten every runner's own limit, so that a scripted hang ends without a real wait."""
    with patch.object(evidence, "RUN_TIMEOUT", SHORT_TIMEOUT):
        yield


def unsaved(check: Check, previous: bytes | None) -> None:
    """The command left the assessment as it was, byte for byte, without attempting a write."""
    assert check.writes == 0
    assert check.result.before == check.result.after == previous


def stopped(check: Check, code: int, previous: bytes | None) -> None:
    """The command ended before any judgement, reuse, mutation, write or credit."""
    run = check.result
    assert run.code == code, run.err
    assert run.judgements == run.mutations == 0
    assert not run.questions
    assert not run.observations
    assert not check.changes
    unsaved(check, previous)
    assert not {"judged", "evidenced"}.intersection(run.levels.values())
    if run.run:
        assert run.props["percentages"]["judged"] == run.props["percentages"]["evidenced"] == 0


def file_only(check: Check, previous: bytes | None) -> None:
    """Lint read files alone: no Node, no pytest, no mutmut, no judge and no write."""
    run = check.result
    assert run.measurements == run.judgements == run.mutations == 0
    assert not run.questions
    assert not check.launches
    assert not check.programs
    unsaved(check, previous)


# The sign project: two requirements share the declaration and the condition, and each owns one branch.
SIGN = "src/sign.ts"
SIGN_SOURCE = """/** Label a number by its sign. */
export type Sign = "negative" | "positive";

export function sign(value: number): Sign {
  if (value < 0) {
    return "negative";
  }
  return "positive";
}
"""
SIGN_CONTEXT = {SIGN: (2,)}
BELOW_ZERO = Site(SIGN, 5, "<")
HELPER = "tests/helper.ts"
HELPER_SOURCE = """import { sign } from "../src/sign";

export function labelled(value: number): string {
  const label = sign(value);
  return `label: ${label}`;
}
"""
SIGN_TEST = "tests/sign.test.ts"
SIGN_FEATURE = "tests/sign.feature"
SIGN_STEPS = "tests/sign.steps.test.ts"
NEGATIVE = """// [utest->shop-req-1]
test("labels a negative number", () => {
  expect(labelled(-1)).toBe("label: negative");
});
"""
POSITIVE = """// [utest->shop-req-2]
test("labels a positive number", () => {
  expect(labelled(1)).toBe("label: positive");
});
"""
IMPORT_HELPER = 'import { labelled } from "./helper";\n'
IMPORT_SIGN = 'import { sign } from "../src/sign";\n'
SIGN_SCENARIOS = """Feature: Signs

  @shop-scn-1
  Scenario: Negative works
    Then a negative number is labelled

  @shop-scn-2
  Scenario: Positive works
    Then a positive number is labelled
"""
NEGATIVE_STEPS = """earnestScenario("tests/sign.feature", "shop-scn-1", 4, [
  ["a negative number is labelled", () => {
    expect(sign(-1)).toBe("negative");
  }],
]);
"""
POSITIVE_STEPS = """earnestScenario("tests/sign.feature", "shop-scn-2", 8, [
  ["a positive number is labelled", () => {
    expect(sign(1)).toBe("positive");
  }],
]);
"""
SIGN_REQUIREMENTS = (
    requirement(1, "Negative", 'The shop SHALL label a number below zero "negative".'),
    requirement(2, "Positive", 'The shop SHALL label any other number "positive".'),
)


def sign_case(file: str, call: str, branch: int, **changes: object) -> Case:
    """Reach the shared lines and one branch, noticing the inverted condition."""
    fields = {
        "hits": {SIGN: (4, 5, branch)},
        "sites": (BELOW_ZERO,),
        "kills": (BELOW_ZERO,),
        "context": SIGN_CONTEXT,
        **changes,
    }
    return Case(file, call, **fields)


NEGATIVE_CASE = sign_case(SIGN_TEST, 'test("labels a negative number"', 6, loaded=(HELPER,))
POSITIVE_CASE = sign_case(SIGN_TEST, 'test("labels a positive number"', 8, loaded=(HELPER,))
NEGATIVE_ROW = sign_case(
    SIGN_STEPS,
    'earnestScenario("tests/sign.feature", "shop-scn-1", 4',
    6,
    scenario="shop-scn-1",
    feature=SIGN_FEATURE,
    example=4,
)
POSITIVE_ROW = sign_case(
    SIGN_STEPS,
    'earnestScenario("tests/sign.feature", "shop-scn-2", 8',
    8,
    scenario="shop-scn-2",
    feature=SIGN_FEATURE,
    example=8,
)
SIGN_CASES = (NEGATIVE_CASE, POSITIVE_CASE, NEGATIVE_ROW, POSITIVE_ROW)


def sign_project(folder: Path, *, reverse: bool = False) -> JestProject:
    """Link two tagged tests and two feature scenarios to opposite branches, in either registration order."""
    project = JestProject(folder)
    order = -1 if reverse else 1
    project.write(
        {
            SPEC: spec(*SIGN_REQUIREMENTS),
            SIGN: SIGN_SOURCE,
            HELPER: HELPER_SOURCE,
            SIGN_FEATURE: SIGN_SCENARIOS,
            SIGN_TEST: "\n".join([IMPORT_HELPER, *(NEGATIVE, POSITIVE)[::order]]),
            SIGN_STEPS: "\n".join([IMPORT_SIGN, *(NEGATIVE_STEPS, POSITIVE_STEPS)[::order]]),
        }
    )
    project.answers({"shop-req-1": (SIGN, 6, SIGN_TEST), "shop-req-2": (SIGN, 8, SIGN_TEST)})
    project.script(*SIGN_CASES[::order])
    return project


# The cart project: two operators, three requirements and one threshold that only the third one tests exactly.
CART = "src/cart.ts"
CART_SOURCE = """/** What a member pays for the goods and for their delivery. */
export type Amount = number;

/** Deliver for free from this amount. */
export const FREE: Amount = 50;

/** Add the delivery to the goods. */
export function total(goods: Amount, delivery: Amount): Amount {
  return goods + delivery;
}

/** Give the price of the delivery. */
export function shipping(goods: Amount): Amount {
  if (goods >= FREE) {
    return 0;
  }
  return 5;
}
"""
SUM, THRESHOLD = Site(CART, 9, "+"), Site(CART, 14, ">=")
CART_CONTEXT = {CART: (2, 5)}
CART_REQUIREMENTS = (
    requirement(1, "Total", "The cart SHALL add the delivery to the goods."),
    requirement(2, "Shipping", "The cart SHALL deliver for 5, and for free from 50."),
    requirement(3, "Threshold", "The cart SHALL deliver goods of exactly 50 for free."),
)
CART_FEATURE = """Feature: Cart

  @shop-scn-1
  Scenario: Total works
    Then goods of 40 with a delivery of 5 cost 45

  @shop-scn-2
  Scenario: Shipping works
    Then goods of 60 ship for free

  @shop-scn-3
  Scenario: Threshold works
    Then goods of 50 ship for free
"""
CART_STEPS = """import { shipping, total } from "../src/cart";

earnestScenario("tests/cart.feature", "shop-scn-1", 4, [
  ["goods of 40 with a delivery of 5 cost 45", () => { expect(total(40, 5)).toBe(45); }],
]);

earnestScenario("tests/cart.feature", "shop-scn-2", 8, [
  ["goods of 60 ship for free", () => { expect(shipping(60)).toBe(0); }],
]);

earnestScenario("tests/cart.feature", "shop-scn-3", 12, [
  ["goods of 50 ship for free", () => { expect(shipping(50)).toBe(0); }],
]);
"""
SHIPPING_TEST = """import { shipping } from "../src/cart";

// [utest->shop-req-2]
test("prices the delivery", () => {
  expect(shipping(60)).toBe(0);
  expect(shipping(40)).toBe(5);
});
"""
FREE_ROW = {"sites": (THRESHOLD,), "context": CART_CONTEXT, "feature": "tests/cart.feature"}
TOTAL_CASE = Case(
    "tests/total.test.ts", 'test("adds the delivery"', {CART: (8, 9)}, (SUM,), (SUM,), context=CART_CONTEXT
)
SHIPPING_CASE = Case(
    "tests/shipping.test.ts",
    'test("prices the delivery"',
    {CART: (13, 14, 15, 17)},
    (THRESHOLD,),
    context=CART_CONTEXT,
)
CART_CASES = (
    TOTAL_CASE,
    Case(
        "tests/threshold.test.ts",
        'test("ships goods of 50"',
        {CART: (13, 14, 15)},
        (THRESHOLD,),
        (THRESHOLD,),
        context=CART_CONTEXT,
    ),
    Case(
        "tests/cart.steps.test.ts",
        'earnestScenario("tests/cart.feature", "shop-scn-1", 4',
        {CART: (8, 9)},
        (SUM,),
        (SUM,),
        context=CART_CONTEXT,
        feature="tests/cart.feature",
        scenario="shop-scn-1",
        example=4,
    ),
    Case(
        "tests/cart.steps.test.ts",
        'earnestScenario("tests/cart.feature", "shop-scn-2", 8',
        {CART: (13, 14, 15)},
        scenario="shop-scn-2",
        example=8,
        **FREE_ROW,
    ),
    Case(
        "tests/cart.steps.test.ts",
        'earnestScenario("tests/cart.feature", "shop-scn-3", 12',
        {CART: (13, 14, 15)},
        kills=(THRESHOLD,),
        scenario="shop-scn-3",
        example=12,
        **FREE_ROW,
    ),
)


def cart_project(folder: Path) -> JestProject:
    project = JestProject(folder)
    project.write(
        {
            SPEC: spec(*CART_REQUIREMENTS),
            CART: CART_SOURCE,
            "tests/total.test.ts": 'import { total } from "../src/cart";\n\n// [utest->shop-req-1]\n'
            'test("adds the delivery", () => {\n  expect(total(40, 5)).toBe(45);\n});\n',
            "tests/shipping.test.ts": SHIPPING_TEST,
            "tests/threshold.test.ts": 'import { shipping } from "../src/cart";\n\n// [utest->shop-req-3]\n'
            'test("ships goods of 50", () => {\n  expect(shipping(50)).toBe(0);\n});\n',
            "tests/cart.feature": CART_FEATURE,
            "tests/cart.steps.test.ts": CART_STEPS,
        }
    )
    project.answers(
        {
            "shop-req-1": (CART, 9, "tests/total.test.ts"),
            "shop-req-2": (CART, 14, "tests/shipping.test.ts"),
            "shop-req-3": (CART, 14, "tests/threshold.test.ts"),
        }
    )
    project.script(SHIPPING_CASE, *CART_CASES)
    return project


# A project with one requirement and one TypeScript function, for the controls that vary a single body.
UNIT, STEPS, FEATURE = "tests/unit.test.ts", "tests/unit.steps.test.ts", "tests/unit.feature"
ONE_SCENARIO = "Feature: One\n\n  @shop-scn-1\n  Scenario: Work works\n    Then the work is done\n"
ROW = 'earnestScenario("tests/unit.feature", "shop-scn-1", 4'


def one_project(folder: Path, source: str, imports: str, body: str, step: str) -> JestProject:
    """Tag one test for the only requirement and bind its scenario, leaving the script to the caller."""
    project = JestProject(folder)
    project.write(
        {
            SPEC: spec(requirement(1, "Work", "The shop SHALL work.")),
            "src/unit.ts": source,
            UNIT: f'{imports}\n// [utest->shop-req-1]\ntest("works", () => {{\n  {body}\n}});\n',
            STEPS: f'{imports}\n{ROW}, [\n  ["the work is done", () => {{ {step} }}],\n]);\n',
            FEATURE: ONE_SCENARIO,
        }
    )
    return project


def one_cases(hits, step_hits, **changes) -> tuple[Case, Case]:
    """State the tagged test and the scenario of a one-function project."""
    row = {"scenario": "shop-scn-1", "feature": FEATURE, "example": 4}
    return (
        Case(UNIT, 'test("works"', {"src/unit.ts": hits}, **changes),
        Case(STEPS, ROW, {"src/unit.ts": step_hits}, **changes, **row),
    )


# Mixed projects: the Python limit and the TypeScript retry allow a count below 3.
LIMIT, RETRY = "src/pkg/limit.py", "src/retry.ts"
LIMIT_SOURCE = "def allowed(count):\n    return count < 3\n"
RETRY_SOURCE = "export function retry(count: number): boolean {\n  return count < 3;\n}\n"
PYTHON_TEST, JEST_TEST = "tests/test_limit.py", "tests/retry.test.ts"
BELOW_THREE = Site(RETRY, 2, "<")
PYTHON_CHECKS = {
    "strong": "assert allowed(2) is True and allowed(3) is False",
    "weak": "assert allowed(2) in (True, False) and allowed(3) in (True, False)",
}
JEST_CHECKS = {"strong": "expect(retry(2)).toBe(true);", "weak": 'expect(typeof retry(2)).toBe("boolean");'}


def python_test(owner: int, strength: str = "strong") -> str:
    return (
        f"from pkg.limit import allowed\n\n# [utest->shop-req-{owner}]\n"
        f"def test_limit():\n    {PYTHON_CHECKS[strength]}\n"
    )


def jest_test(owner: int, strength: str = "strong") -> str:
    return (
        f'import {{ retry }} from "../src/retry";\n\n// [utest->shop-req-{owner}]\n'
        f'test("allows a retry", () => {{\n  {JEST_CHECKS[strength]}\n}});\n'
    )


def jest_case(strength: str = "strong", **changes: object) -> Case:
    kills = (BELOW_THREE,) if strength == "strong" else ()
    fields = {"hits": {RETRY: (1, 2)}, "sites": (BELOW_THREE,), "kills": kills, **changes}
    return Case(JEST_TEST, 'test("allows a retry"', **fields)
