"""`scripts/guard.py`, which keeps the listed requirements passing in CI without a judge."""

import re
import runpy
import subprocess
import sys

import pytest

from tests.counts_support import FIRST, SECOND, SOURCE, counts
from tests.jest_support import REPOSITORY
from tests.sarif import read, record, run_earnest, write


LIST = ".github/guarded-requirements.txt"
HALF, EXACT = "assert count(1) > 1", "assert count(1) == 2"
OTHER = "assert other(1) == 2"
CODE = "def count(n):\n    return n + 1\n\n\ndef other(n):\n    return n + 1\n"


@pytest.fixture
def guard(monkeypatch, capsys, tmp_path_factory):
    """Run one step of the script in a project, and return its exit code and both outputs."""

    def run(root, *args, lines=None):
        monkeypatch.chdir(root)
        monkeypatch.delenv("EARNEST_JUDGE", raising=False)
        monkeypatch.setenv("GITHUB_OUTPUT", str(work / "output"))
        monkeypatch.setattr(sys, "argv", ["guard.py", *map(str, args)])
        code = main() if lines is None else _with(lines)
        return code, *capsys.readouterr()

    def _with(lines):
        old = main.__globals__["MEASURED_LINES"]
        main.__globals__["MEASURED_LINES"] = lines
        try:
            return main()
        finally:
            main.__globals__["MEASURED_LINES"] = old

    work = tmp_path_factory.mktemp("guard")
    module = runpy.run_path(str(REPOSITORY / "scripts/guard.py"), run_name="guard")
    main = module["main"]
    # pickle finds the classes by the name of their module
    holder = type(sys)("guard")
    holder.__dict__.update(module)
    monkeypatch.setitem(sys.modules, "guard", holder)
    run.work = work
    return run


@pytest.fixture
def project(files_repo):
    """Make a project of two requirements. Both run `count`, and only the second one also runs `other`."""

    def make(first=HALF, second=EXACT, *, listed=(FIRST, SECOND), code=CODE):
        cases = [("One", "One SHALL be.", first, first), ("Two", "Two SHALL be.", f"{second}; {OTHER}", OTHER)]
        root = counts(files_repo, code, cases, names="count, other")
        write(root, LIST, "# a comment\n\n" + "".join(f"{req}\n" for req in listed))
        return root

    return make


def all_steps(guard, root):
    """Plan with one line to a shard, run every shard and return the verdict."""
    plan, results = guard.work / "plan.pkl", guard.work / "results"
    code, out, err = guard(root, "plan", plan, lines=1)
    if code:
        return code, out, err
    for number in range(shards(out)):
        code, out, err = guard(root, "shard", plan, number, results / f"shard-{number}.pkl")
        assert (code, err) == (0, "")
    return guard(root, "verdict", plan, results)


def shards(out):
    return int(re.search(r"(\d+) shards", out)[1])


def commit(root):
    def git(*args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=root, check=True)

    git("init", "-q")
    git("add", "-A")
    git("commit", "-qm", "base")


def test_shards_together_pass_a_requirement_whose_survivor_another_one_catches(guard, project):
    root = project()
    code, out, err = all_steps(guard, root)
    assert (code, err) == (0, "")
    assert f"{FIRST}: evidenced offline, 0 marks accepted unjudged" in out
    assert "All 2 guarded requirements keep their test evidence." in out
    assert "offline test evidence only" in out
    assert not (root / ".earnest").exists()


@pytest.mark.parametrize(("first", "again"), [(HALF, True), (EXACT, False)])
def test_the_tests_of_others_run_only_when_a_mutant_survives_the_listed_ones(guard, project, first, again):
    root = project(first, listed=[FIRST])
    plan, results = guard.work / "plan.pkl", guard.work / "results"
    assert guard(root, "plan", plan)[0] == 0
    out = guard(root, "shard", plan, 0, results / "shard-0.pkl")[1]
    assert ("trying again with the tests of 1 other requirements" in out) == again
    code, out, err = guard(root, "verdict", plan, results)
    assert (code, err) == (0, "")
    assert f"{FIRST}: evidenced offline" in out


def test_an_unlisted_requirement_brings_its_tests_but_cannot_fail_the_guard(guard, project):
    root = project(second=f"{EXACT}; assert other(1) > 0", listed=[FIRST])
    write(root, SOURCE, CODE.replace("def other(n):\n    return n + 1", "def other(n):\n    return max(n + 1, 2)"))
    code, out, err = all_steps(guard, root)
    assert (code, err) == (0, "")
    assert SECOND not in out


def test_an_unlisted_requirement_with_an_unmet_test_is_left_out_and_catches_nothing(guard, project):
    broken = "assert count(1) == 3"
    code, out, err = guard(project(EXACT, broken, listed=[FIRST]), "plan", guard.work / "plan.pkl")
    assert (code, err) == (0, "")
    assert f"Left out, since their own tests do not all pass on their code: {SECOND}" in out
    assert all_steps(guard, project(EXACT, broken, listed=[FIRST]))[0] == 0
    code, _, err = all_steps(guard, project(HALF, broken, listed=[FIRST]))
    assert code == 1
    assert "survives the tests of every requirement" in err


def test_a_test_that_the_project_no_longer_collects_is_missing_for_a_guarded_requirement(guard, project):
    root = project(EXACT, listed=[FIRST])
    (root / "tests/test_counter_1.py").rename(root / "tests/checks_1.py")
    code, _, err = guard(root, "plan", guard.work / "plan.pkl")
    assert code == 1
    assert "a guarded requirement has an unmet test" in err
    assert "tests/checks_1.py::test_count" in err


@pytest.mark.parametrize(
    "line", ["del test_count", "import pytest\npytest.skip('no tool', allow_module_level=True)", "raise ValueError"]
)
def test_an_unlisted_test_that_pytest_cannot_find_leaves_out_its_own_requirement_alone(guard, project, line):
    root = project(EXACT, listed=[FIRST])
    path = "tests/test_counter_2.py"
    write(root, path, f"{read(root, path)}\n\n{line}\n")
    code, out, err = all_steps(guard, root)
    assert (code, err) == (0, "")
    assert f"{FIRST}: evidenced offline" in out
    code, out, _ = guard(root, "plan", guard.work / "plan.pkl")
    assert f"Left out, since their own tests do not all pass on their code: {SECOND}" in out


def test_a_guarded_requirement_that_lost_its_test_tag_fails_before_any_test_runs(guard, project):
    root = project()
    write(root, "tests/test_counter_1.py", read(root, "tests/test_counter_1.py").replace("utest->", "test "))
    code, out, err = guard(root, "plan", guard.work / "plan.pkl")
    assert code == 1
    assert f"{FIRST} lacks a linked test" in err
    assert "running" not in out


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"second": HALF}, "survives the tests of every requirement"),
        ({"first": "count(1)"}, "its own linked tests catch none"),
        ({"first": "assert count(1) == 3"}, "a guarded requirement has an unmet test"),
    ],
)
def test_a_weaker_test_fails_as_in_a_whole_check(guard, project, monkeypatch, change, reason):
    root = project(**change)
    code, _, err = all_steps(guard, root)
    assert code == 1
    assert reason in err
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    assert run_earnest(root, "check").returncode == 1
    entries = record(root)["evidence"] if (root / ".earnest").exists() else {}
    assert "passed" not in {entry["result"] for req, entry in entries.items() if req in err}


def test_a_default_that_only_ran_on_import_counts_for_a_listed_requirement(guard, project, monkeypatch):
    code_with_default = CODE.replace("def other(n):\n    return n + 1", "def other(n, step=1):\n    return n + step")
    root = project(EXACT, f"{EXACT}; assert other(1, 1) == 2", listed=[FIRST], code=code_with_default)
    for path in root.glob("tests/**/*.py"):
        path.write_text(path.read_text().replace("other(1)", "other(1, 1)"))
    code, _, err = all_steps(guard, root)
    assert code == 1
    assert f"{SOURCE}:5" in err
    assert SECOND not in err
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    whole = run_earnest(root, "check")
    assert f"`{FIRST}` is not evidenced at {SOURCE}:5" in whole.stderr


def test_a_code_change_that_the_tests_miss_fails(guard, project):
    root = project(code=CODE.replace("return n + 1\n\n\ndef other", "return n + 1 if n < 9 else 0\n\n\ndef other"))
    code, _, err = all_steps(guard, root)
    assert code == 1
    assert f"{SOURCE}:2" in err


def test_a_requirement_that_the_check_leaves_judged_fails_and_names_the_decorated_function(guard, project):
    helper = "import functools\n\n\n@functools.cache\ndef step():\n    return 1 + 0\n\n\n"
    root = project(EXACT, listed=[FIRST], code=helper + CODE.replace("return n + 1", "return n + step()", 1))
    code, _, err = all_steps(guard, root)
    assert code == 1
    assert f"{FIRST} has no complete test evidence: it is judged, not evidenced" in err
    assert f"`step` at {SOURCE}:6 is decorated" in err


def test_the_results_of_a_hand_run_of_mutmut_are_no_tests_to_run(guard, project):
    root = project()
    write(root, "mutants/tests/test_b.py", "from pytest_bdd import scenarios\n")
    write(root, "mutants/mutmut-stats.json", "{}")
    code, _, err = guard(root, "plan", guard.work / "plan.pkl")
    assert (code, err) == (0, "")


def test_a_mark_counts_and_is_reported_as_unjudged(guard, project):
    root = project(second=HALF)
    _, _, err = all_steps(guard, root)
    marks = dict(re.findall(r"`(\*\*Equivalent\*\*: (shop-req-\d) at [0-9a-f]+, )<reason>`", err))
    assert len(marks) == 2
    spec = next(root.glob("openspec/specs/*/spec.md"))
    text = spec.read_text()
    for mark, req in marks.items():
        name = "One" if req == FIRST else "Two"
        text = text.replace(f"{name} SHALL be.", f"{name} SHALL be.\n\n{mark}a reason")
    spec.write_text(text)
    code, out, err = all_steps(guard, root)
    assert (code, err) == (0, "")
    assert f"{FIRST}: evidenced offline, 1 marks accepted unjudged" in out


def test_a_missing_repeated_or_foreign_shard_fails(guard, project):
    root = project()
    assert all_steps(guard, root)[0] == 0
    plan, results = guard.work / "plan.pkl", guard.work / "results"
    count = len(list(results.iterdir()))
    assert count > 1
    last = results / f"shard-{count - 1}.pkl"
    data = last.read_bytes()
    last.unlink()
    code, _, err = guard(root, "verdict", plan, results)
    assert code == 1
    assert f"expected one result for each of the {count} shards" in err
    last.write_bytes((results / "shard-0.pkl").read_bytes())
    assert "expected one result" in guard(root, "verdict", plan, results)[2]
    last.write_bytes(data[:-9])
    assert "cannot read" in guard(root, "verdict", plan, results)[2]
    last.write_bytes(data)
    plan.write_bytes(plan.read_bytes() + b"\n")  # pickle reads no further than its own end
    assert "another plan" in guard(root, "verdict", plan, results)[2]


def test_an_edit_or_another_list_after_the_plan_fails(guard, project):
    root = project()
    assert all_steps(guard, root)[0] == 0
    plan, results = guard.work / "plan.pkl", guard.work / "results"
    write(root, LIST, f"{FIRST}\n")
    assert "another list" in guard(root, "verdict", plan, results)[2]
    write(root, LIST, f"{FIRST}\n{SECOND}\n")
    write(root, SOURCE, CODE + "\n")
    for step in (("verdict", plan, results), ("shard", plan, 0, results / "shard-0.pkl")):
        code, _, err = guard(root, *step)
        assert code == 1
        assert "inputs changed" in err


@pytest.mark.parametrize(
    ("text", "code", "reason"),
    [
        (f"{FIRST}\n{SECOND}\n", 0, ""),
        (f"{FIRST}\n", 1, f"{SECOND} was on the base branch's list and is gone"),
        (f"{FIRST}\n# {SECOND}\n", 1, f"{SECOND} was on the base branch's list and is gone"),
        (f"{FIRST}\nretired {SECOND}:\n", 1, "write `<id>`"),
        (f"{FIRST}\nretired {SECOND}: replaced by another\n", 0, ""),
        (f"{FIRST}\n{SECOND}\n{SECOND}\n", 1, "listed twice"),
        (f"{FIRST}\n{SECOND}\nshop-req-9\n", 1, "shop-req-9 is guarded, but no main spec defines it"),
        (f"{FIRST}\n {SECOND}\n", 1, "write `<id>`"),
    ],
)
def test_the_list_never_shrinks_in_silence(guard, project, text, code, reason):
    root = project()
    commit(root)
    write(root, LIST, text)
    found, out, err = guard(root, "list", "--base", "HEAD")
    assert found == code
    assert reason in err
    assert ("::warning" in out) == ("replaced by another" in text)


def test_a_retired_entry_stays_and_can_be_guarded_again(guard, project):
    root = project()
    write(root, LIST, f"{FIRST}\nretired {SECOND}: for a while\n")
    commit(root)
    code, out, _ = guard(root, "list", "--base", "HEAD")
    assert code == 0
    assert "1 requirements are guarded" in out
    assert "::warning" not in out
    write(root, LIST, f"{FIRST}\n")
    assert guard(root, "list", "--base", "HEAD")[0] == 1
    write(root, LIST, f"{FIRST}\n{SECOND}\n")
    assert guard(root, "list", "--base", "HEAD")[0] == 0


def test_a_listed_requirement_that_leaves_the_specs_fails(guard, project):
    root = project()
    commit(root)
    spec = next(root.glob("openspec/specs/*/spec.md"))
    spec.write_text(spec.read_text().partition("### Requirement: Two")[0])
    code, _, err = guard(root, "list", "--base", "HEAD")
    assert code == 1
    assert f"{SECOND} is guarded, but no main spec defines it" in err


def test_an_empty_list_says_that_nothing_is_guarded(guard, project):
    root = project(listed=())
    (root / LIST).unlink()
    commit(root)
    write(root, LIST, "# nothing yet\n")
    code, out, err = guard(root, "list", "--base", "HEAD")
    assert (code, err) == (0, "")
    assert "NOTHING IS GUARDED" in out
    assert (guard.work / "output").read_text() == "guarded=0\n"


def test_an_unknown_base_fails(guard, project):
    root = project()
    commit(root)
    code, _, err = guard(root, "list", "--base", "0" * 40)
    assert code == 1
    assert "rev-parse" in err


def test_the_workflow_runs_for_every_change_into_main_and_no_other_base():
    triggers = read(REPOSITORY, ".github/workflows/guard.yml").partition("\non:\n")[2].partition("\npermissions:")[0]
    lines = [line for line in triggers.splitlines() if line.strip() and not line.lstrip().startswith("#")]
    into_main = ["    branches:", "      - main"]
    assert lines == ["  pull_request:", *into_main, "  push:", *into_main]


def test_the_final_job_waits_for_every_shard_and_never_skips():
    text = read(REPOSITORY, ".github/workflows/guard.yml")
    final = text.partition("\n  guard:\n")[2]
    assert "needs: [plan, shard]" in final
    assert "if: always()" in final
    script = re.search(r"        run: \|\n((?:          .*\n)+?)      - uses", final)[1]
    for plan, shard, listed, code in [
        ("success", "skipped", "0", 0),
        ("success", "success", "3", 0),
        ("success", "failure", "3", 1),
        ("success", "cancelled", "3", 1),
        ("success", "skipped", "3", 1),
        ("failure", "skipped", "", 1),
        ("cancelled", "skipped", "0", 1),
    ]:
        env = {"PLAN": plan, "SHARDS": shard, "GUARDED": listed}
        assert subprocess.run(["bash", "-ec", script], env=env, check=False).returncode == code, (plan, shard, listed)
