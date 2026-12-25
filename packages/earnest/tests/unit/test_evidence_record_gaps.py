"""What a saved result rests on, what ends it, and what the check says when it cannot measure or trust one."""

import hashlib
import json
import os
import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from earnest import adapters, evidence, judge, specs
from earnest.evidence import Change
from earnest.index import Id, Region, build_index
from tests.judge_support import measured
from tests.sarif import write
from tests.unit import test_evidence as shared
from tests.unit.test_evidence import (
    EVIDENCE,
    JUDGED,
    KILLED,
    LEVELS,
    fake_python,
    mutant,
    proven,
    requirement,
    scanned,
)
from tests.unit.test_jest_runner import VERSIONS, install


# the two fixtures, which pytest finds by name
bound_cases = shared.bound_cases
binding_history = shared.binding_history
REQ, REQ_2 = "shop-req-1", "shop-req-2"
CORE = "src/pkg/core.py"
TOOL = "mutmut 3.8.0"
JEST = {**EVIDENCE, "web/a.test.ts": '// [utest->shop-req-1]\ntest("a", () => {});\n'}
JEST_NODE = "web/a.test.ts::2:1"


def refusal(call, *args, **kwargs):
    """Return the whole message of the EvidenceError that call raises."""
    with pytest.raises(evidence.EvidenceError) as caught:
        call(*args, **kwargs)
    return str(caught.value)


def with_jest(files_repo):
    """Return a project with a tagged Jest test beside its pytest ones, and the packages that run it."""
    repo = files_repo(JEST)
    install(repo)
    return repo


def stubbed_runs(monkeypatch, python=None):
    """Replace both campaigns and the look for mutmut, and return the selections that the Python run gets."""
    selections = []

    def campaign(copy, owners, selection):
        selections.append((owners, selection))
        return python or evidence._Found()

    monkeypatch.setattr(evidence, "_tool", lambda: TOOL)
    monkeypatch.setattr(evidence, "_campaign", campaign)
    monkeypatch.setattr(evidence, "_jest_campaign", lambda *_: evidence._Found())
    return selections


# The mutation run that `gather` sets up.


# [utest->earnest-req-104]
# [utest->earnest-req-105]
# [utest->earnest-req-106]
def test_only_the_option_lifts_the_survivor_limit_and_the_run_keeps_its_settings(files_repo, monkeypatch):
    repo = files_repo({**EVIDENCE, "earnest.toml": "[mutation]\nworkers = 3\ntime_limit = 5\n"})
    selections = stubbed_runs(monkeypatch)
    evidence.gather(repo, scanned(repo), LEVELS, failing=())
    evidence.gather(repo, scanned(repo), LEVELS, failing=(), every=True)
    efforts = [selection.effort for _, selection in selections]
    assert efforts == [evidence._Effort(".", 20, 3, 5), evidence._Effort(".", 0, 3, 5)]


# [utest->earnest-req-5]
@pytest.mark.parametrize("levels", [{REQ: "judged", REQ_2: "untraced"}, {REQ: "judged"}], ids=["untraced", "unnamed"])
def test_a_requirement_that_is_not_traced_is_neither_mutated_nor_bound(files_repo, monkeypatch, levels):
    repo = files_repo(EVIDENCE)
    selections = stubbed_runs(monkeypatch)
    index = measured(scanned(repo), [Region(Id("shop", "req", 2), CORE, 3, 3)])  # in the file of the traced one
    found = evidence.gather(repo, index, levels, failing=())
    assert set(found.inputs) == {REQ}
    ((owners, _),) = selections
    assert set(owners) == {REQ}


# [utest->earnest-req-4]
def test_a_failing_jest_test_with_a_tag_is_the_result_and_no_run_starts(files_repo, monkeypatch):
    repo = with_jest(files_repo)
    selections = stubbed_runs(monkeypatch)
    found = evidence.gather(repo, scanned(repo), LEVELS, failing=(JEST_NODE,))
    assert (found.failing, found.mutants, selections) == ((JEST_NODE,), (), [])


# [utest->earnest-req-4]
@pytest.mark.parametrize(
    ("failing", "message"),
    [
        (
            ("tests/test_free.py::test_a", "tests/test_free.py::test_b"),
            (
                "evidence: the untagged test tests/test_free.py::test_a, tests/test_free.py::test_b fails on the"
                " unmutated code, so mutmut cannot run"
            ),
        ),
        (
            ("web/b.test.ts::2:1",),
            "evidence: the untagged test web/b.test.ts::2:1 fails on the unmutated code, so the mutations cannot run",
        ),
    ],
    ids=["pytest", "jest"],
)
def test_a_failing_untagged_test_is_named_with_the_run_that_it_stops(files_repo, monkeypatch, failing, message):
    repo = with_jest(files_repo)
    stubbed_runs(monkeypatch)
    assert refusal(evidence.gather, repo, scanned(repo), LEVELS, failing=failing) == message


# [utest->earnest-req-45]
@pytest.mark.parametrize(("code", "caught"), [(0, True), (1, False)], ids=["survivor", "no own catch"])
def test_a_private_check_records_a_survivor_or_a_missing_own_catch_as_failed(files_repo, monkeypatch, code, caught):
    repo = files_repo(EVIDENCE)
    stubbed_runs(monkeypatch, python=evidence._Found([mutant(CORE, 3, code)], {REQ: caught}))
    kept = {}
    token = evidence.verified_survivors.set(kept)
    try:
        evidence.gather(repo, scanned(repo), LEVELS, failing=())
    finally:
        evidence.verified_survivors.reset(token)
    assert kept == {REQ: "failed"}


# [utest->earnest-req-67]
@pytest.mark.parametrize(
    ("body", "hidden"),
    [
        ("    if n > 0:  # pragma: no mutate\n        return 1\n    return 0\n", [2]),
        ("    # pragma: no mutate block\n    if n > 0:\n        return 1\n    return 0\n", [3, 4, 5]),
    ],
    ids=["line", "block"],
)
def test_a_pragma_that_hides_a_mutant_is_reported_at_its_own_line(files_repo, monkeypatch, body, hidden):
    repo = files_repo({**EVIDENCE, CORE: "def one(n):\n" + body})
    stubbed_runs(monkeypatch)
    end = body.count("\n") + 1
    index = measured(build_index(specs.read(repo), adapters.scan(repo)), [Region(Id("shop", "req", 1), CORE, 2, end)])
    found = evidence.gather(repo, index, LEVELS, failing=())
    assert [(each.path, each.line, each.subject) for each in found.unchecked] == [(CORE, line, REQ) for line in hidden]
    assert all("no mutate" in each.message for each in found.unchecked)


# [utest->earnest-req-60]
def test_a_run_starts_in_the_folder_it_is_given(tmp_path):
    command = [sys.executable, "-c", "import os, sys; sys.exit(0 if os.path.exists('here') else 3)"]
    write(tmp_path, "here", "")
    assert evidence._run(command, tmp_path, dict(os.environ)) == 0


# [utest->earnest-req-4]
def test_a_run_that_takes_too_long_has_no_exit_code(tmp_path, monkeypatch):
    monkeypatch.setattr(evidence, "RUN_TIMEOUT", 0.2)
    command = [sys.executable, "-c", "import time; time.sleep(60)"]
    assert evidence._run(command, tmp_path, dict(os.environ)) is None


# The original run.


# [utest->earnest-req-33]
@pytest.mark.parametrize(
    ("whens", "failing", "hits", "reason"),
    [
        ((), False, True, "missing result on the unmutated code"),
        (("setup", "call"), False, True, "missing or duplicate test phase on the unmutated code"),
        (("setup", "call", "teardown"), True, True, "failed on the unmutated code"),
        (("setup", "call", "teardown"), False, False, "missing coverage measurement"),
    ],
)
def test_a_required_test_without_a_current_pass_says_why(files_repo, whens, failing, hits, reason):
    repo = files_repo(EVIDENCE)
    index = scanned(repo)
    node = "tests/test_core.py::test_one"
    run = evidence.Measurement(
        index,
        tuple(evidence.Phase(node, when, "passed") for when in whens),
        {node: frozenset({(CORE, 3)})} if hits else {},
        (node,) if failing else (),
    )
    required = [case for case in evidence.required_cases(repo, index) if case.node == node]
    result = evidence.validate(repo, evidence.input_version(repo), required, run)
    (finding,) = result.findings
    assert finding.message.endswith(f"required test {node}: {reason}")


# [utest->earnest-req-33]
def test_an_installed_package_that_changes_during_the_check_is_refused(tmp_path):
    install(tmp_path)
    run = SimpleNamespace(jest=SimpleNamespace(versions={**VERSIONS, "jest": "30.0.0-old"}))
    message = refusal(evidence.verify_tools, tmp_path, run)
    assert message == "jest: the installed packages changed during the check"


# [utest->earnest-req-33]
def test_the_scope_is_main_unless_a_change_is_named(tmp_path):
    write(tmp_path, "a.py", "x = 1\n")
    version = evidence.input_version(tmp_path)
    assert version == evidence.input_version(tmp_path, "main")
    evidence.verify_inputs(tmp_path, version)
    write(tmp_path, "a.py", "x = 2\n")
    assert refusal(evidence.verify_inputs, tmp_path, version) == "evidence: project inputs changed during the check"


# [utest->earnest-req-33]
def test_the_inputs_of_a_change_are_checked_again_under_that_change(tmp_path):
    write(tmp_path, "openspec/changes/two/specs/build/spec.md", "## ADDED Requirements\n")
    version = evidence.input_version(tmp_path, "change:two")
    evidence.verify_inputs(tmp_path, version, "change:two")
    (tmp_path / "openspec/changes/two/specs/build/spec.md").unlink()
    message = refusal(evidence.verify_inputs, tmp_path, version, "change:two")
    assert message.startswith("evidence: project inputs changed during the check: change 'two' has no specs/")


# [utest->earnest-req-33]
def test_a_link_to_bound_data_is_followed(tmp_path):
    write(tmp_path, "data/expected.json", "3\n")
    (tmp_path / "expected.json").symlink_to(tmp_path / "data/expected.json")
    before = evidence.input_version(tmp_path)
    write(tmp_path, "data/expected.json", "4\n")
    assert evidence.input_version(tmp_path) != before


# [utest->earnest-req-33]
@pytest.mark.parametrize(
    ("link", "target", "reason"),
    [
        ("expected.json", "reports/expected.json", "the link leads to a file that is not a bound input"),
        ("openspec/specs/greet/spec.md", "docs/greet.txt", "the link leads to no `.md` file"),
        ("openspec/specs/greet/spec.md", ".drafts/greet.md", "the link leads into a hidden folder or to a hidden file"),
    ],
    ids=["unbound data", "spec without markdown", "hidden spec"],
)
def test_a_link_to_a_file_that_the_run_cannot_follow_is_refused(tmp_path, link, target, reason):
    write(tmp_path, target, "3\n")
    (tmp_path / link).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / link).symlink_to(tmp_path / target)
    assert refusal(evidence.input_version, tmp_path) == f"evidence: cannot verify linked input {link}: {reason}"


# mutmut and what it leaves behind.


# [utest->earnest-req-4]
def test_a_mutmut_that_cannot_be_used_is_named(monkeypatch):
    def missing(name):
        raise evidence.PackageNotFoundError(name)

    monkeypatch.setattr(evidence, "version", missing)
    assert refusal(evidence._tool) == "evidence: mutmut is not installed"
    monkeypatch.setattr(evidence, "version", lambda _: "4.0.0")
    assert refusal(evidence._tool) == "evidence: mutmut 4.0.0 is not mutmut 3, whose results Earnest reads"


def absent_under(there, own="3.8.0"):
    return f"evidence: mutmut under {sys.executable} is {there}, not the {own} that Earnest reads"


# [utest->earnest-req-4]
@pytest.mark.parametrize(
    "script",
    [None, "echo 3.8.0; exit 1", "printf '\\377'"],
    ids=["no interpreter", "failed", "undecodable"],
)
def test_an_interpreter_that_cannot_name_its_mutmut_stops_the_check(tmp_path, monkeypatch, script):
    python = str(tmp_path / "none") if script is None else fake_python(tmp_path, script)
    monkeypatch.setattr(evidence, "version", lambda _: "3.8.0")
    monkeypatch.setattr(sys, "executable", python)
    there = "\ufffd" if script and script.startswith("printf") else "missing"
    assert refusal(evidence._tool) == absent_under(there)


# [utest->earnest-req-4]
def test_an_interpreter_that_does_not_answer_in_time_stops_the_check(monkeypatch):
    monkeypatch.setattr(evidence, "version", lambda _: "3.8.0")
    monkeypatch.setattr(evidence, "_process", lambda *_: None)
    assert refusal(evidence._tool) == absent_under("missing")


# [utest->earnest-req-4]
def test_the_interpreter_is_asked_for_its_mutmut_without_the_caller_s_python_path(tmp_path, monkeypatch):
    write(tmp_path, "mutmut-3.0.0.dist-info/METADATA", "Name: mutmut\nVersion: 3.0.0\n")
    own = evidence.version("mutmut")
    monkeypatch.setattr(evidence, "version", lambda _: own)
    monkeypatch.setenv("PYTHONPATH", str(tmp_path))
    assert evidence._tool() == f"mutmut {own}"


# [utest->earnest-req-4]
def test_the_interpreter_is_asked_without_the_variables_of_a_running_test_run(tmp_path, monkeypatch):
    python = fake_python(tmp_path, '[ -z "$COVERAGE_RUN" ] && echo 3.8.0')
    monkeypatch.setattr(evidence, "version", lambda _: "3.8.0")
    monkeypatch.setattr(sys, "executable", python)
    monkeypatch.setenv("COVERAGE_RUN", "true")
    assert evidence._tool() == "mutmut 3.8.0"


def part(root, targets, *, stopped=()):
    """Write what one mutmut process leaves for targets: each file's text, and each mutant's exit code."""
    for path, (text, mutants) in targets.items():
        write(root, f"copy/mutants/{path}", text)
        codes = {each.key: None if each.key in stopped else 1 for each in mutants}
        write(root, f"copy/mutants/{path}.meta", json.dumps({"exit_code_by_key": codes}))
    (root / "observer").mkdir(exist_ok=True)
    if stopped:
        (root / "observer/stopped").write_text("".join(f"{name}\n" for name in stopped), encoding="utf-8")
    names = frozenset(each.key for _, mutants in targets.values() for each in mutants)
    return evidence._Part(root / "copy", root / "observer", names, [], {})


# [utest->earnest-req-4]
def test_the_results_of_every_mutated_file_are_read_and_a_missing_one_is_named(tmp_path):
    targets = {
        path: ("x = 1\n", [evidence.Mutant(path, 1, f"{path[0]}.x_f__mutmut_1", None, REQ)])
        for path in ("a.py", "b.py")
    }
    done = part(tmp_path, targets)
    assert [(each.path, each.code) for each in evidence._tried(done, targets)] == [("a.py", 1), ("b.py", 1)]
    (tmp_path / "copy/mutants/a.py.meta").unlink()
    assert refusal(evidence._tried, done, targets) == "evidence: mutmut gave no readable result for a.py"


# A locale whose own encoding is ASCII, with Python's switches to UTF-8 off.
ASCII = {"LC_ALL": "C", "PYTHONUTF8": "0", "PYTHONCOERCECLOCALE": "0"}
READ = """
import sys
from pathlib import Path
from earnest import evidence

root = Path(sys.argv[1])
key = "a.x\\u01c1Box\\u01c1f__mutmut_1"
targets = {"a.py": ("name = '\\u01c1'\\n", [evidence.Mutant("a.py", 1, key, None, "shop-req-1")])}
part = evidence._Part(root / "copy", root / "observer", frozenset({key}), [], {})
assert [each.code for each in evidence._tried(part, targets)] == [evidence._UNTRIED]
"""


# [utest->earnest-req-103]
def test_names_and_code_with_other_letters_are_read_in_any_locale(tmp_path):
    key = "a.x\u01c1Box\u01c1f__mutmut_1"  # mutmut's name of a method
    targets = {"a.py": ("name = '\u01c1'\n", [evidence.Mutant("a.py", 1, key, None, REQ)])}
    done = part(tmp_path, targets, stopped=(key,))
    assert [each.code for each in evidence._tried(done, targets)] == [evidence._UNTRIED]
    env = {**os.environ, **ASCII, "PYTHONPATH": str(Path(evidence.__file__).parents[1])}
    if env.get("MUTANT_UNDER_TEST") == "stats":  # mutmut's list of the functions used cannot be kept in a child
        del env["MUTANT_UNDER_TEST"]
    child = subprocess.run(
        [sys.executable, "-c", READ, str(tmp_path)], env=env, capture_output=True, text=True, check=False
    )
    assert child.returncode == 0, child.stderr


# [utest->earnest-req-105]
def test_the_workers_keep_the_mutants_of_one_function_together():
    names = ["a__mutmut_b__mutmut_1", "a__mutmut_c__mutmut_1", "a__mutmut_c__mutmut_2", "g__mutmut_1"]
    wanted = [mutant(CORE, 1, None, name) for name in names]
    shares = evidence._shares(wanted, 2)
    assert sorted(len(share) for share in shares) == [2, 2]
    assert [wanted[1], wanted[2]] in shares


# [utest->earnest-req-106]
def test_a_mutation_run_that_takes_exactly_its_limit_is_not_over_it():
    evidence._require_time(REQ, evidence.RUN_TIMEOUT, 50.0, 50.0)
    assert "more than 50.0 s in total" in refusal(evidence._require_time, REQ, 0, 50.5, 50.0)
    assert "it finished no test and no mutant" in refusal(evidence._require_time, REQ, evidence.RUN_TIMEOUT + 1, 0, 50)


# What the check reports.


def told(repo, *mutants, failing=()):
    """Return the messages of the findings of this evidence."""
    found = evidence.Evidence(TOOL, failing, mutants)
    return [each.message for each in evidence.evidence_failed(repo, scanned(repo), found)]


# [utest->earnest-req-4]
def test_a_mutant_status_that_mutmut_does_not_list_is_named_by_its_code(files_repo):
    repo = files_repo(EVIDENCE)
    assert refusal(told, repo, mutant(CORE, 3, 99)) == (
        f"evidence: mutmut left pkg.mod.x_f__mutmut_1 at {CORE}:3 the exit code 99, which mutmut does not list, so its"
        " run is incomplete"
    )


CHANGE = Change("one", 2, "def one():\n    return 1", "def one():\n    return 2")


# [utest->earnest-req-61]
def test_a_survivor_is_shown_with_its_short_name_and_the_line_that_marks_it(files_repo):
    repo = files_repo(EVIDENCE)
    survivor = replace(mutant(CORE, 3, 0), change=CHANGE)
    (message,) = told(repo, survivor)
    assert "the mutant x_f__mutmut_1 survives the tests of every requirement" in message
    assert message.endswith(
        "; x_f__mutmut_1 turns `return 1` into `return 2`: if both always behave the same, put this line with your"
        " reason into the requirement's text and the judge checks it, once for every requirement that measures this code:"
        f" `**Equivalent**: shop-req-1 at {survivor.fingerprint}, <reason>`"
    )


# [utest->earnest-req-103]
def test_mutants_that_were_not_tried_point_to_the_option_for_all(files_repo):
    repo = files_repo(EVIDENCE)
    (message,) = told(repo, mutant(CORE, 3, evidence._UNTRIED))
    assert message.endswith("run `earnest check --all-mutants` for the full list")


# [utest->earnest-req-33]
def test_the_failing_tests_of_one_tag_are_named_together(files_repo):
    test = "# [utest->shop-req-1]\nclass TestBox:\n    def test_a(self):\n        pass\n    def test_b(self):\n        pass\n"
    repo = files_repo({**EVIDENCE, "tests/test_core.py": test})
    nodes = tuple(f"tests/test_core.py::TestBox::{name}" for name in ("test_a", "test_b"))
    (message,) = told(repo, failing=nodes)
    assert message.endswith(f"its test {nodes[0]}, {nodes[1]} fails on the unmutated code: fix the test or the code")


# What a saved result is bound to.


# [utest->earnest-req-33]
@pytest.mark.parametrize("edited", [CORE, "tests/test_core.py"])
def test_an_edit_during_the_mutation_run_records_no_result(files_repo, edited):
    repo = files_repo(EVIDENCE)
    index = scanned(repo)
    before = evidence._KeyInputs(repo, index, TOOL).key(requirement(index, REQ))
    proof = replace(proven(*KILLED), inputs={REQ: before})
    message = f"evidence: the code or tests for {REQ} changed during the mutation run, so its run is incomplete"
    write(repo, edited, EVIDENCE[edited].replace("1", "7"))
    assert refusal(evidence.entries, repo, index, JUDGED, proof, ()) == message
    (repo / "tests/test_core.py").unlink()
    assert refusal(evidence.entries, repo, index, JUDGED, proof, ()) == message


MARK = "f" * 32


# [utest->earnest-req-62]
def test_a_result_is_bound_to_each_confirmed_mark_and_to_its_whole_file(files_repo):
    repo = files_repo(EVIDENCE)
    index = scanned(repo)
    proof = replace(proven(*KILLED), equivalents={REQ: {MARK: CORE}})
    held = evidence.entries(repo, index, JUDGED, proof, ())
    digest = "sha256:" + hashlib.sha256((repo / CORE).read_bytes()).hexdigest()
    assert held[REQ]["key"]["equivalents"] == [{"mark": MARK, "path": CORE, "digest": digest}]
    assert "equivalents" not in held[REQ_2]["key"]
    assert evidence.keys(repo, index, held, equivalents=proof.equivalents)[REQ] == held[REQ]["key"]


# [utest->earnest-req-62]
@pytest.mark.parametrize(
    "rows",
    [
        5,
        [5],
        ["row"],
        [{}],
        [{"mark": MARK, "path": CORE}],
        [{"note": MARK, "path": CORE, "digest": "x"}],
        [{"mark": MARK, "path": 3, "digest": "x"}],
    ],
)
def test_lint_counts_a_malformed_list_of_marks_for_nothing(binding_history, rows):
    held, lint = binding_history
    altered = {**held, REQ: {"result": "passed", "key": {**held[REQ]["key"], "equivalents": rows}}}
    traced = dict.fromkeys(held, "traced")
    levels = evidence.evidenced(traced, altered, lint(altered), judged=False)
    assert levels == {**traced, REQ_2: "evidenced"}


# [utest->earnest-req-5]
@pytest.mark.parametrize("paths", [5, [1], ["tests/test_a.py", 1]])
def test_lint_counts_a_binding_with_malformed_paths_for_nothing(binding_history, paths):
    held, lint = binding_history
    first, last = held[REQ]["key"]["bdd"]
    key = {**held[REQ]["key"], "bdd": [{**first, "paths": paths}, last]}
    assert lint({**held, REQ: {"result": "passed", "key": key}}) == {REQ_2: held[REQ_2]["key"]}


# [utest->earnest-req-5]
def test_lint_counts_bindings_that_are_no_list_for_nothing(binding_history):
    held, lint = binding_history
    altered = {**held, REQ: {"result": "passed", "key": {**held[REQ]["key"], "bdd": 5}}}
    assert lint(altered) == {REQ_2: held[REQ_2]["key"]}


# [utest->earnest-req-129]
@pytest.mark.parametrize("rows", [[{"digest": "x"}], [{"path": "a.py"}], [{}], [5]])
def test_lint_counts_a_malformed_list_of_linked_tests_for_nothing(binding_history, rows):
    held, lint = binding_history
    key = {**held[REQ]["key"], "pool": {**held[REQ]["key"]["pool"], "files": rows}}
    altered = {**held, REQ: {"result": "passed", "key": key}}
    assert lint(altered) == {REQ_2: held[REQ_2]["key"]}


# [utest->earnest-req-129]
def test_lint_ends_a_result_that_lists_a_feature_file_that_no_case_runs(bound_cases, binding_history):
    repo, _ = bound_cases
    held, lint = binding_history
    text = b"Feature: Z\n"
    (repo / "tests/z.feature").write_bytes(text)
    row = {"path": "tests/z.feature", "digest": f"sha256:{hashlib.sha256(text).hexdigest()}"}
    pool = held[REQ]["key"]["pool"]
    files = sorted([*pool["files"], row], key=lambda each: each["path"])
    key = {**held[REQ]["key"], "pool": {**pool, "files": files}}
    assert lint({**held, REQ: {"result": "passed", "key": key}})[REQ] != key


# [utest->earnest-req-5]
def test_lint_drops_a_result_whose_test_was_deleted_under_it(files_repo, monkeypatch):
    repo = files_repo(EVIDENCE)
    index = scanned(repo)
    region = {"type": "impl", "path": CORE, "first": 3, "last": 3, "text": "    return 1"}
    recorded = {"requirements": {REQ: {"prompt": judge.PROMPT_HASH, "regions": [region]}}}
    monkeypatch.setattr(evidence, "tool", lambda: TOOL)
    held = {REQ: {"result": "passed", "key": {"pool": {"files": []}}}}
    assert set(evidence.keys(repo, index, held, recorded=recorded)) == {REQ}
    (repo / "tests/test_core.py").unlink()
    assert evidence.keys(repo, index, held, recorded=recorded) == {}


# [utest->earnest-req-5]
def test_a_step_file_that_is_no_longer_a_file_is_a_broken_binding(bound_cases):
    repo, found = bound_cases
    source = evidence._KeyInputs(repo, found, TOOL)
    assert source.file("tests/steps_a.py") is not None
    (repo / "tests/steps_a.py").unlink()
    (repo / "tests/steps_a.py").mkdir()
    message = refusal(source.key, requirement(found, REQ))
    assert message == "evidence: missing or incompatible BDD binding for the current scenarios"


# [utest->earnest-req-5]
def test_a_requirement_with_python_and_jest_code_is_bound_to_mutmut_and_to_jest(files_repo):
    repo = with_jest(files_repo)
    index = scanned(repo)
    key = evidence._KeyInputs(repo, index, TOOL).key(requirement(index, REQ))
    assert (key["tool"], key["jest"]["versions"]) == (TOOL, VERSIONS)
    typescript = [Region(Id("shop", "req", 1), "web/a.ts", 1, 1)]
    assert evidence._KeyInputs(repo, index, TOOL).key(requirement(index, REQ), typescript)["tool"] == "jest 30.2.0"


# [utest->earnest-req-5]
def test_python_code_cannot_be_bound_without_mutmut(files_repo):
    repo = files_repo(EVIDENCE)
    index = scanned(repo)
    message = refusal(evidence._KeyInputs(repo, index, None).key, requirement(index, REQ))
    assert message == f"evidence: mutmut is not installed, and the Python code of {REQ} needs it"


# [utest->earnest-req-5]
def test_a_file_whose_name_is_not_utf_8_can_be_measured(tmp_path, monkeypatch):
    path = os.fsdecode(b"caf\xe9.py")  # never created: a macOS disk refuses such a name
    region = [Region(Id("shop", "req", 1), path, 1, 1)]
    content = {path: b"x = 1"}
    monkeypatch.setattr(evidence.judge, "region_bytes", lambda _, each: content[each.path])
    before = evidence.region_hash(tmp_path, region)
    content[path] = b"x = 2"
    assert evidence.region_hash(tmp_path, region) != before


# [utest->earnest-req-34]
def test_a_failed_result_that_stays_the_same_keeps_its_extensions(bound_cases, binding_history):
    _, found = bound_cases
    held, _ = binding_history
    failed = {REQ: {"result": "failed", "key": held[REQ]["key"]}}
    assert evidence.merged({REQ: {**failed[REQ], "note": 1}}, failed, found, JUDGED)[REQ]["note"] == 1
