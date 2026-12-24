"""The Jest runner trusts nothing in a result that the request, the project and the manifests do not confirm."""

import json
import os
import signal
import sys
import time
from copy import deepcopy
from pathlib import Path
from subprocess import CompletedProcess

import pytest

from earnest import adapters, evidence, jest_runner, specs
from earnest.index import build_index
from tests.sarif import write
from tests.spec_text import HEAD, requirement


SPEC = "openspec/specs/sign/spec.md"
SIGN = "src/sign.ts"
UNIT = "tests/sign.test.ts"
STEPS = "tests/sign.steps.test.ts"
FEATURE = "tests/sign.feature"
FILES = {
    SPEC: HEAD + requirement() + requirement("shop-req-2", "shop-scn-2", name="Rest"),
    SIGN: (
        "export function sign(value: number): string {\n"
        "  if (value < 0) {\n"
        '    return "negative";\n'
        "  }\n"
        '  return "positive";\n'
        "}\n"
    ),
    "tests/helper.ts": "export const one = 1;\n",
    "src/types.d.ts": "declare const x: number;\n",
    UNIT: (
        'import { sign } from "../src/sign";\n'
        "// [utest->shop-req-1]\n"
        'test("negative", () => { expect(sign(-1)).toBe("negative"); });\n'
        "// [utest->shop-req-2]\n"
        'test("positive", () => { expect(sign(1)).toBe("positive"); });\n'
    ),
    STEPS: (
        'import { sign } from "../src/sign";\n'
        'earnestScenario("tests/sign.feature", "shop-scn-1", 3, [\n'
        '  ["it is negative", () => { expect(sign(-1)).toBe("negative"); }],\n'
        "]);\n"
    ),
    FEATURE: "Feature: Signs\n  @shop-scn-1\n  Scenario: Work works\n    Then it is negative\n",
}
VERSIONS = {
    "jest": "30.2.0",
    "jest-circus": "30.2.0",
    "jest-environment-node": "30.2.0",
    "babel-jest": "30.2.0",
    "@babel/core": "7.29.21",
    "@babel/parser": "7.29.21",
    "@babel/preset-typescript": "7.27.1",
    "@babel/plugin-transform-modules-commonjs": "7.27.1",
}
NEGATIVE, POSITIVE, ROW = f"{UNIT}::3:1", f"{UNIT}::5:1", f"{STEPS}::2:1[3]"
BELOW = {"path": SIGN, "line": 2, "column": 13, "operator": "<", "replacement": ">="}
BINDING = "sha256:" + "a" * 64


def case(node, lines, **changes):
    file, _, place = node.rpartition("::")
    line, column = place.partition("[")[0].split(":")
    return {
        "node": node,
        "file": file,
        "line": int(line),
        "column": int(column),
        "origin": [int(line)],
        "title": "a case",
        "status": "passed",
        "phase": None,
        "assertion": False,
        "message": "",
        "hits": {SIGN: lines},
        "context": {},
        "excluded": {},
        "sites": [dict(BELOW)],
        "feature": None,
        "loaded": [],
        **changes,
    }


def failure(**changes):
    return {"status": "failed", "phase": "call", "assertion": True, "message": "expected", **changes}


ROW_FEATURE = {
    "path": FEATURE,
    "line": 3,
    "id": "shop-scn-1",
    "example": 3,
    "title": "Work works",
    "steps": ["it is negative"],
    "completed": ["it is negative"],
}


def cases():
    return [
        case(NEGATIVE, [1, 2, 3], loaded=["tests/helper.ts"]),
        case(POSITIVE, [1, 2, 5]),
        case(ROW, [1, 2, 3], feature=dict(ROW_FEATURE)),
    ]


SOURCE = {"loaded": [], "lines": [1, 2, 3, 5], "mixed": []}


class Node:
    """Answer each launch in place of the bridge, keeping its request and environment."""

    def __init__(self):
        """Report every case as passed until a test edits the report, or the outcome of a change."""
        self.requests = []
        self.envs = []
        self.commands = []
        self.original = cases()
        self.edit = lambda data, _: data
        self.changed = lambda case, _: case
        self.alone = lambda case: case
        self.done = (0, b"")

    def __call__(self, command, root, env):
        request = json.loads(Path(command[2]).read_text())
        assert root == Path(request["root"])
        self.commands.append(command)
        self.requests.append(request)
        self.envs.append(env)
        rows = deepcopy(self.original)
        if request["selected"] is not None:
            rows = [row for row in rows if row["node"] in request["selected"]]
            if request["mutation"] is None:
                rows = [new for row in rows if (new := self.alone(row)) is not None]
        if request["mutation"] is not None:
            rows = [new for row in rows if (new := self.changed(row, request["mutation"])) is not None]
        data = {
            "binding": request["binding"],
            "mutation": request["mutation"],
            "versions": dict(VERSIONS),
            "failures": [],
            "inventory": {SIGN: [1, 2, 3, 5]},
            "cases": rows,
        }
        if request["selected"] is None and request["mutation"] is None:
            data["sources"] = {SIGN: dict(SOURCE)}
        data = self.edit(data, request)
        if data is None:
            pass
        elif isinstance(data, str):
            Path(request["output"]).write_text(data)
        else:
            Path(request["output"]).write_text(json.dumps(data))
        return None if self.done is None else CompletedProcess(command, self.done[0], b"", self.done[1])


def install(root, versions=VERSIONS):
    for name, version in versions.items():
        write(root, f"node_modules/{name}/package.json", json.dumps({"name": name, "version": version}))


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "repo"
    for path, text in FILES.items():
        write(root, path, text)
    install(root)
    return root


@pytest.fixture
def node(monkeypatch):
    fake = Node()
    monkeypatch.setattr(jest_runner.shutil, "which", lambda name: f"/tools/{name}")
    monkeypatch.setattr(evidence, "_process", fake)
    return fake


def prepared(root):
    index = build_index(specs.read(root), adapters.scan(root))
    return jest_runner.prepare(root, index, evidence.required_cases(root, index), evidence.input_version(root))


def execute(root):
    return jest_runner.run(root, prepared(root), BINDING)


# [utest->earnest-req-33]
def test_the_request_lists_every_test_and_production_file_and_each_expected_row(project, node, monkeypatch):
    for name in ("NODE_OPTIONS", "NODE_PATH", "JEST_WORKER_ID", "BABEL_ENV", "EARNEST_JUDGE", "ANTHROPIC_API_KEY"):
        monkeypatch.setenv(name, "inherited")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", "inherited")
    monkeypatch.setenv("ORDINARY", "kept")
    write(project, "tests/extra.spec.tsx", "test('extra', () => {});\n")
    write(project, "src/__tests__/deep.ts", "test('deep', () => {});\n")
    result = execute(project)
    (request,) = node.requests
    output = Path(request.pop("output"))
    assert not output.is_relative_to(project)
    assert request == {
        "binding": BINDING,
        "root": str(project.resolve()),
        "modules": str(project.resolve() / "node_modules"),
        "tests": ["src/__tests__/deep.ts", "tests/extra.spec.tsx", STEPS, UNIT],
        "production": [SIGN],
        "ownFit": [],
        "features": [
            {
                "path": FEATURE,
                "line": 3,
                "id": "shop-scn-1",
                "example": 3,
                "title": "Work works",
                "steps": ["it is negative"],
            }
        ],
        "packages": {name: 7 if name.startswith("@babel/") else 30 for name in VERSIONS},
        "operators": {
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
        },
        "selected": None,
        "mutation": None,
    }
    (command,) = node.commands
    assert command[0] == "/tools/node"
    assert Path(command[1]).is_absolute()
    assert Path(command[1]).name == "jest_bridge.cjs"
    (env,) = node.envs
    assert env["ORDINARY"] == "kept"
    assert "inherited" not in env.values()
    assert result.versions == VERSIONS
    first, second, row = result.cases
    assert (first.node, first.hits) == (NEGATIVE, frozenset({(SIGN, 1), (SIGN, 2), (SIGN, 3)}))
    assert first.loaded == ("tests/helper.ts",)
    assert second.sites == (jest_runner.Site(**BELOW),)
    assert row.feature.steps == row.feature.completed == ("it is negative",)


# [utest->earnest-req-33]
def test_one_outcome_becomes_the_three_phases_that_the_common_gate_reads(project, node):
    _, second, row = node.original
    second.update(failure())
    row.update(status="skipped")
    phases = jest_runner.phases(execute(project))
    assert [(phase.node, phase.when, phase.outcome) for phase in phases] == [
        (NEGATIVE, "setup", "passed"),
        (NEGATIVE, "call", "passed"),
        (NEGATIVE, "teardown", "passed"),
        (POSITIVE, "setup", "passed"),
        (POSITIVE, "call", "failed"),
        (POSITIVE, "teardown", "passed"),
        (ROW, "setup", "skipped"),
        (ROW, "teardown", "passed"),
    ]
    assert {phase.location for phase in phases} == {UNIT, STEPS}


@pytest.mark.parametrize(
    ("phase", "expected"),
    [
        ("setup", [("setup", "failed"), ("teardown", "passed")]),
        ("teardown", [("setup", "passed"), ("call", "passed"), ("teardown", "failed")]),
    ],
)
def test_a_hook_failure_stays_apart_from_the_body(project, node, phase, expected):
    node.original[0].update(failure(phase=phase, assertion=False))
    phases = jest_runner.phases(execute(project))
    assert [(p.when, p.outcome) for p in phases if p.node == NEGATIVE] == expected


def on_case(**changes):
    def edit(data, _):
        data["cases"][0].update(changes)
        return data

    return edit


def on_data(**changes):
    return lambda data, _: {**data, **changes}


def on_site(**changes):
    return on_case(sites=[{**BELOW, **changes}])


def on_feature(**changes):
    def edit(data, _):
        data["cases"][2]["feature"].update(changes)
        return data

    return edit


def on_source(**changes):
    return on_data(sources={SIGN: {**SOURCE, **changes}})


def without_sources(data, _):
    del data["sources"]
    return data


def without_hits(data, _):
    del data["cases"][1]["hits"]
    return data


def repeated(data, _):
    data["cases"].append(data["cases"][0])
    return data


def looped(data, _):
    data["cases"][0]["node"] += "[#1]"
    return data


def undeclared(data, _):
    data["cases"].append(case(f"{UNIT}::3:27", [1]))
    return data


INVALID = {
    "no report": (lambda *_: None, "wrote no readable result"),
    "not JSON": (lambda *_: "{", "wrote no readable result"),
    "repeated key": (lambda *_: '{"binding": 1, "binding": 2}', "more than once"),
    "not an object": (lambda *_: "[]", "result"),
    "deep nesting": (lambda *_: "[" * 200_000, "wrote no readable result"),
    "extra key": (on_data(extra=1), "extra"),
    "other binding": (on_data(binding="sha256:" + "0" * 64), "another run"),
    "other mutation": (on_data(mutation=BELOW), "another change"),
    "other version": (on_data(versions={**VERSIONS, "jest": "30.3.0"}), "jest 30.3.0"),
    "missing version": (on_data(versions={"jest": "30.2.0"}), "versions"),
    "suite failure": (
        on_data(failures=[{"file": UNIT, "message": "SyntaxError: Unexpected token"}]),
        rf"{UNIT}.*SyntaxError",
    ),
    "suite totals": (lambda data, _: {"binding": data["binding"], "numPassedTests": 3}, "individual measurements"),
    "case without hits": (without_hits, "individual measurements"),
    "case without its own hits": (on_case(hits=None), "individual measurements"),
    "case key": (on_case(extra=1), "extra"),
    "foreign test": (on_case(file="tests/other.test.ts"), "tests/other.test.ts"),
    "foreign node": (on_case(node=f"{UNIT}::9:9"), "9:9"),
    "status": (on_case(status="unrecognized"), "unrecognized"),
    "text origin": (on_case(node=f"{UNIT}::unlocated[#1]", line=None, column=None, origin=["4"]), "origin"),
    "boolean line": (on_case(line=True), "line"),
    "test outside its file": (on_case(node=f"{UNIT}::99:1", line=99), "99"),
    "column outside its line": (on_case(node=f"{UNIT}::3:900", column=900), "900"),
    "no test at the location": (on_case(node=f"{UNIT}::3:6", column=6), "3:6"),
    "half a location": (on_case(node=f"{UNIT}::unlocated[#1]", line=None), "location"),
    "hit in a test": (on_case(hits={UNIT: [1]}), UNIT),
    "hit outside the file": (on_case(hits={SIGN: [1, 9999]}), "9999"),
    "hit that is not in the inventory": (on_case(hits={SIGN: [4]}), "inventory"),
    "text line": (on_case(hits={SIGN: ["1"]}), "line"),
    "context without a hit": (on_case(hits={}, sites=[], context={SIGN: [1]}), "context"),
    "foreign inventory": (on_data(inventory={"node_modules/a.ts": [1]}), "node_modules/a.ts"),
    "excluded line that no hit shares": (on_case(excluded={SIGN: [[1, 5]]}), "excluded"),
    "excluded arm": (on_case(excluded={SIGN: [[2]]}), "excluded"),
    "site operator": (on_site(operator="+", replacement="-"), "operator"),
    "site replacement": (on_site(replacement=">"), "operator"),
    "site column": (on_site(column=14), "operator"),
    "site on an unmeasured line": (on_case(hits={SIGN: [1]}), "operator"),
    "site twice": (on_case(sites=[BELOW, BELOW]), "operator"),
    "passed with a failure phase": (on_case(phase="call"), "phase"),
    "failed without a phase": (on_case(status="failed"), "phase"),
    "hook assertion": (on_case(**failure(phase="setup")), "phase"),
    "row title": (on_feature(title="Another"), "feature"),
    "row line": (on_feature(line=2), "feature"),
    "unmatched steps": (on_feature(line=None, title=None), "feature"),
    "unmatched expected row": (on_feature(line=None, title=None, steps=[]), "feature"),
    "loaded outside": (on_case(loaded=["../outside.ts"]), "outside.ts"),
    "loaded absolute": (on_case(loaded=["/etc/passwd"]), "/etc/passwd"),
    "loaded absent": (on_case(loaded=["tests/absent.ts"]), "absent.ts"),
    "no sources": (without_sources, "sources"),
    "foreign source": (on_data(sources={SIGN: SOURCE, "src/b.ts": SOURCE}), "src/b.ts"),
    "missing source": (on_data(sources={}), SIGN),
    "source key": (on_source(extra=1), "extra"),
    "source without lines": (on_data(sources={SIGN: {"loaded": []}}), "lines"),
    "source outside the file": (on_source(lines=[1, 9999]), "9999"),
    "source short of the inventory": (on_source(lines=[1]), "inventory"),
    "source not loaded but measured": (on_source(loaded=None), "inventory"),
    "source refused but measured": (on_data(sources={SIGN: {"error": "no"}}), "loaded"),
    "mixed line without code": (on_source(mixed=[4]), "inventory"),
    "two registrations": (repeated, "more than once"),
    "loop at a tagged location": (looped, "more than once"),
    "registration the source does not declare": (undeclared, "3:27"),
}


# [utest->earnest-req-33]
@pytest.mark.parametrize("invalid", list(INVALID))
def test_a_result_that_does_not_fit_its_request_is_no_evidence(project, node, invalid):
    node.edit, message = INVALID[invalid]
    with pytest.raises(evidence.EvidenceError, match=message) as error:
        execute(project)
    assert str(error.value).startswith("jest: ")


def of_sources(row, inventory):
    return lambda data, _: {**data, "sources": {SIGN: row}, "inventory": inventory, "cases": []}


# [utest->earnest-req-51]
@pytest.mark.parametrize(
    ("edit", "expected"),
    [
        (on_source(), evidence.Source(frozenset({1, 2, 3, 5}))),
        (
            on_source(loaded=[2, 4], lines=[1, 2, 3, 4, 5], mixed=[1]),
            evidence.Source(frozenset({1, 2, 3, 4, 5}), frozenset({2, 4}), frozenset({1})),
        ),
        (on_source(lines=[1, 2, 3, 4, 5]), evidence.Source(frozenset({1, 2, 3, 4, 5}))),
        (of_sources({"loaded": None, "lines": [1], "mixed": []}, {}), evidence.Source(frozenset({1}))),
        (
            of_sources({"error": "src/sign.ts holds JSX"}, {}),
            evidence.Source(reason="no test loads it, and Babel refuses it: src/sign.ts holds JSX"),
        ),
    ],
    ids=["loaded", "run on load", "not reached on load", "unloaded", "refused"],
)
def test_the_original_run_states_the_executable_lines_of_each_production_file(project, node, edit, expected):
    node.edit = edit
    assert execute(project).sources == {SIGN: expected}


# [utest->earnest-req-51]
def test_a_change_states_no_sources(project, node):
    node.edit = lambda data, request: {**data, "sources": {SIGN: SOURCE}} if request["selected"] else data
    with pytest.raises(evidence.EvidenceError, match="sources"):
        challenge(project, NEGATIVE)


# [utest->earnest-req-33]
def test_an_untagged_loop_and_an_unlocated_test_keep_their_own_names(project, node):
    write(project, "tests/loop.test.ts", "for (const n of [1, 2]) test(`n${n}`, () => {});\n")
    path = "tests/loop.test.ts"
    names = [f"{path}::1:25[#1]", f"{path}::1:25[#2]", f"{path}::unlocated[#1]"]
    loop = [case(name.replace("unlocated", "1:25"), [], hits={}, sites=[]) for name in names]
    loop[2].update(node=names[2], line=None, column=None)
    node.original += loop
    assert [each.node for each in execute(project).cases][3:] == names


# [utest->earnest-req-33]
@pytest.mark.parametrize("name", ["xit", "xtest", "fit"])
def test_each_other_name_of_a_jest_test_has_a_place(project, node, name):
    write(project, UNIT, FILES[UNIT].replace('test("negative"', f'{name}("negative"'))
    assert execute(project).cases[0].node == NEGATIVE


# [utest->earnest-req-33]
def test_an_unlocated_test_stops_the_run_only_when_it_can_belong_to_a_tag(project, node):
    first = "const check = test.skip;\n"
    body = 'check("hidden", () => {});\n'
    write(project, UNIT, first + body + FILES[UNIT] + body)
    hidden = {"hits": {}, "sites": [], "status": "skipped", "line": None, "column": None}
    unlocated = case(f"{UNIT}::1:1", [], **hidden) | {"node": f"{UNIT}::unlocated[#1]"}
    located = [case(NEGATIVE.replace("3:1", "5:1"), [1, 2, 3]), case(POSITIVE.replace("5:1", "7:1"), [1, 2, 5])]
    node.original = [*located, {**unlocated, "origin": [2]}]  # above the first tag
    assert execute(project).cases[2].status == "skipped"
    for origin, place in (([8], "8"), ([2, 8], "8"), ([], r"\?")):
        node.original[2] = {**unlocated, "origin": origin}
        with pytest.raises(evidence.EvidenceError, match=rf"jest: {UNIT}:{place} registers a test below a tag"):
            execute(project)


# [utest->earnest-req-33]
def test_a_located_test_registered_below_a_tag_stops_the_run_unless_its_own_place_is_tagged(project, node):
    write(project, UNIT, 'test("free", () => {});\n' + FILES[UNIT])
    free = case(f"{UNIT}::1:1", [1, 2, 5], origin=[1, 6])
    tagged = [case(f"{UNIT}::4:1", [1, 2, 3], origin=[4, 6]), case(f"{UNIT}::6:1", [1, 2, 5], origin=[6])]
    node.original = tagged
    assert len(execute(project).cases) == 2
    node.original = [*tagged, free]
    with pytest.raises(evidence.EvidenceError, match=rf"jest: {UNIT}:6 registers a test below a tag"):
        execute(project)


# [utest->earnest-req-33]
def test_an_unlocated_feature_binding_cannot_supply_an_execution(project, node):
    node.original[2].update(node=f"{STEPS}::unlocated[#1]", line=None, column=None)
    with pytest.raises(evidence.EvidenceError, match="shop-scn-1"):
        execute(project)


# [utest->earnest-req-33]
def test_columns_count_utf16_units_after_the_byte_order_mark_and_crlf_are_read_away(project, node):
    source = 'export const face = (n: number) =>\r\n  "\U0001f600" + n;\r\n'
    (project / SIGN).write_bytes(b"\xef\xbb\xbf" + source.encode())
    plus = {"path": SIGN, "line": 2, "column": 8, "operator": "+", "replacement": "-"}
    node.edit = lambda data, _: {
        **data,
        "inventory": {SIGN: [1, 2]},
        "sources": {SIGN: {**SOURCE, "lines": [1, 2]}},
    }
    node.original = [case(NEGATIVE, [1, 2], sites=[plus])]
    assert execute(project).cases[0].sites == (jest_runner.Site(**plus),)


# [utest->earnest-req-33]
def test_a_failed_exit_gives_the_reason_of_the_bridge(project, node):
    node.done = (3, b"jest bridge: a retry is not supported\n")
    with pytest.raises(evidence.EvidenceError, match=r"jest: .*exited 3.*a retry is not supported"):
        execute(project)
    node.done = None
    with pytest.raises(evidence.EvidenceError, match=r"jest: .*timed out after \d+ s"):
        execute(project)


# [utest->earnest-req-33]
@pytest.mark.parametrize("name", list(VERSIONS))
def test_each_package_must_be_installed_with_the_supported_major(project, name):
    assert jest_runner.identity(project) == VERSIONS
    manifest = project / "node_modules" / name / "package.json"
    for text, message in [
        (json.dumps({"name": name, "version": "31.0.0"}), rf"{name} 31\.0\.0 is not {name} (30|7)"),
        (json.dumps({"name": "other", "version": VERSIONS[name]}), f"{name}.*package.json"),
        (json.dumps({"name": name, "version": 30}), f"{name}.*package.json"),
        ("[]", f"{name}.*package.json"),
        ("{", f"{name}.*package.json"),
    ]:
        manifest.write_text(text)
        with pytest.raises(evidence.EvidenceError, match=message):
            jest_runner.identity(project)
    manifest.unlink()
    with pytest.raises(evidence.EvidenceError, match=f"jest: {name} is not installed"):
        jest_runner.identity(project)


# [utest->earnest-req-33]
def test_a_missing_node_is_named_before_any_run(project, monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    with pytest.raises(evidence.EvidenceError, match="jest: node is not installed"):
        prepared(project)


def test_python_and_unlinked_typescript_projects_need_no_jest(tmp_path):
    write(tmp_path, SPEC, HEAD + requirement())
    write(tmp_path, "tests/a.test.ts", 'test("free", () => {});\n')
    write(tmp_path, "tests/b.test.ts", '// [utest->shop-req-9]\ntest("unknown", () => {});\n')
    assert prepared(tmp_path) is None


def real_node(folder, body, monkeypatch):
    """Put a small real program first on PATH, so that a run starts an actual process group."""
    program = folder / "bin" / "node"
    write(folder, "bin/node", f"#!{sys.executable} -IS\nimport os, subprocess, sys, time\n{body}")
    program.chmod(0o700)
    monkeypatch.setenv("PATH", str(program.parent))


HANG = (
    "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
    "open({!r}, 'w').write(f'{{os.getpid()}} {{child.pid}}')\n"
    "time.sleep(60)\n"
)


def gone(pid):
    """A killed child of our own child can stay a zombie until init reaps it."""
    for _ in range(100):
        try:
            state = Path(f"/proc/{pid}/stat").read_text().rpartition(")")[2].split()[0]
        except (FileNotFoundError, ProcessLookupError):
            return True
        if state == "Z":
            return True
        time.sleep(0.05)
    return False


# [utest->earnest-req-33]
@pytest.mark.skipif(not Path("/proc/self/stat").exists(), reason="reads the process states of Linux")
@pytest.mark.parametrize("interrupt", [False, True], ids=["timeout", "interrupt"])
def test_a_stopped_run_leaves_no_process_behind(project, tmp_path, monkeypatch, interrupt):
    pids = tmp_path / "pids"
    real_node(tmp_path, HANG.format(str(pids)), monkeypatch)
    inputs = prepared(project)
    if interrupt:
        previous = signal.signal(signal.SIGALRM, signal.default_int_handler)
        signal.setitimer(signal.ITIMER_REAL, 1.5)
        try:
            with pytest.raises(KeyboardInterrupt):
                jest_runner.run(project, inputs, BINDING)
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, previous)
    else:
        monkeypatch.setattr(evidence, "RUN_TIMEOUT", 1.5)
        with pytest.raises(evidence.EvidenceError, match="timed out"):
            jest_runner.run(project, inputs, BINDING)
    found = [int(pid) for pid in pids.read_text().split()]
    assert len(found) == 2
    assert os.getpid() not in found
    assert all(gone(pid) for pid in found)


def challenge(root, *nodes):
    return jest_runner.campaign(execute(root), "shop-req-1", nodes)


# [utest->earnest-req-4]
def test_each_site_runs_once_in_its_own_copy_with_the_owners_cases_only(project, node):
    copies = []

    def fail(row, _):
        copies.append(node.requests[-1]["root"])
        assert (Path(copies[-1]) / SIGN).read_text() == FILES[SIGN]
        assert not (Path(copies[-1]) / "node_modules").exists()
        return {**row, **failure()}

    node.changed = fail
    (found,) = challenge(project, NEGATIVE, ROW)
    assert found == evidence.Mutant(SIGN, 2, "< to >= (column 13)", 1, "shop-req-1")
    original, alone, change = node.requests
    assert alone["mutation"] is None
    for key in ("selected", "tests", "modules", "production"):
        assert alone[key] == change[key]
    assert len({request["binding"] for request in node.requests}) == 3
    assert alone["root"] not in {original["root"], change["root"]}
    assert change["selected"] == sorted([NEGATIVE, ROW])
    assert change["tests"] == sorted([UNIT, STEPS])
    assert change["mutation"] == BELOW
    assert change["binding"] != original["binding"]
    assert change["modules"] == original["modules"]
    assert len(set(copies)) == 1
    assert copies[0] != str(project)
    assert not Path(copies[0]).exists()


# [utest->earnest-req-4]
def test_a_completed_run_without_a_linked_assertion_on_the_change_is_a_miss(project, node):
    assert [mutant.code for mutant in challenge(project, NEGATIVE, ROW)] == [0]
    node.changed = lambda row, _: {**row, **failure(), "sites": []}  # it failed, and never reached the changed token
    assert [mutant.code for mutant in challenge(project, NEGATIVE, ROW)] == [0]


# [utest->earnest-req-4]
@pytest.mark.parametrize(
    ("change", "message"),
    [
        (failure(message="expected 1"), rf"pass only together with other tests: {ROW}.* failed .*expected 1"),
        ({"status": "skipped"}, "pass only together with other tests.*skipped"),
        (None, "did not finish on their own.*gave no result"),
    ],
    ids=["failed", "skipped", "missing"],
)
def test_the_owners_cases_must_pass_alone_before_the_first_change(project, node, change, message):
    node.alone = lambda row: row if row["node"] != ROW else change and {**row, **change}
    node.changed = lambda row, _: {**row, **failure()}
    with pytest.raises(evidence.EvidenceError, match=message.replace("[3]", r"\[3\]")) as error:
        challenge(project, NEGATIVE, ROW)
    assert str(error.value).startswith("jest: the tests of shop-req-1 ")
    assert [request["mutation"] for request in node.requests] == [None, None]


def of_row(**changes):
    return lambda row, _: {**row, **changes} if row["node"] == ROW else {**row, **failure()}


INCONCLUSIVE = {
    "runtime error": (of_row(**failure(assertion=False, message="TypeError: x")), "TypeError: x"),
    "setup": (of_row(**failure(phase="setup", assertion=False)), "setup"),
    "teardown": (of_row(**failure(phase="teardown", assertion=False)), "teardown"),
    "skipped": (of_row(status="skipped"), "skipped"),
    "todo": (of_row(status="todo"), "todo"),
    "missing": (lambda row, _: None if row["node"] == ROW else {**row, **failure()}, "no result"),
}


# [utest->earnest-req-4]
@pytest.mark.parametrize("reason", list(INCONCLUSIVE))
def test_an_inconclusive_case_takes_precedence_over_another_cases_detection(project, node, reason):
    node.changed, message = INCONCLUSIVE[reason]
    with pytest.raises(evidence.EvidenceError, match=message) as error:
        challenge(project, NEGATIVE, ROW)
    for part in ("jest: ", "shop-req-1", f"{SIGN}:2", "< to >= (column 13)", ROW):
        assert part in str(error.value)


# [utest->earnest-req-4]
def test_a_runner_error_during_a_change_names_the_owner_and_the_site(project, node):
    def compile_error(data, request):
        return data if request["mutation"] is None else {**data, "failures": [{"file": UNIT, "message": "no parse"}]}

    node.edit = compile_error
    with pytest.raises(evidence.EvidenceError, match=rf"jest: .*{SIGN}:2 for shop-req-1.*no parse"):
        challenge(project, NEGATIVE)


# [utest->earnest-req-4]
def test_an_edit_before_a_change_runs_stops_the_campaign(project, node):
    result = execute(project)
    (project / SIGN).write_text(FILES[SIGN].replace("0", "1"))
    with pytest.raises(evidence.EvidenceError, match="inputs changed"):
        jest_runner.campaign(result, "shop-req-1", [NEGATIVE])
    assert len(node.requests) == 1


# [utest->earnest-req-4]
def test_no_executed_operator_means_no_run_and_no_detection(project, node):
    for row in node.original:
        row["sites"] = []
    assert challenge(project, NEGATIVE, ROW) == []
    assert len(node.requests) == 1
