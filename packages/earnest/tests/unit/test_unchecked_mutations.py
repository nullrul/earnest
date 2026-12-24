"""Measured code that no mutation checked: hidden by a pragma, decorated, or with nothing to change. Real mutmut."""

import json
import subprocess
import sys
import time
from textwrap import indent

import pytest
from coverage.config import DEFAULT_EXCLUDE

from earnest import supervisor
from tests.bdd_support import pair
from tests.equivalent_support import MARK, YES, run
from tests.judge_support import answer
from tests.sarif import child_env, located, read, record, results, sarif_run, write
from tests.spec_text import HEAD, SPEC, requirement


REQ = "shop-req-1"
CODE = "src/pkg/code.py"
UNIT = "tests/test_code.py"
NOTHING = "mutation testing can check nothing"
DECORATOR = "def deco(f):\n    return f\n\n\n"


def project(root, source, body, *, names):
    """Write one requirement whose unit test and BDD step both run body, with satisfied verdicts."""
    write(root, SPEC, HEAD + requirement())
    write(root, "pytest.ini", "[pytest]\npythonpath = src\nmarkers = shop-scn-1: work\n")
    write(root, "src/pkg/__init__.py", "")
    write(root, CODE, source)
    imports = f"from pkg.code import {names}"
    write(root, UNIT, f"{imports}\n\n\n# [utest->{REQ}]\ndef test_code():\n{indent(body, '    ')}\n")
    pair(root, "shop-scn-1", "Work works", imports=imports, assertion=body)
    verdicts = {"implemented": answer(file=CODE, line=1), "tested": answer(file=UNIT, line=5)}
    write(root, "stub.json", json.dumps({REQ: verdicts}))
    return root


def mutation_findings(found):
    """Return the rule, level and place of each finding about what mutation testing did or did not check."""
    rules = {"earnest/evidence-failed", "earnest/unmutated"}
    return [(r["ruleId"], r["level"], *located(r)) for r in results(found) if r["ruleId"] in rules]


def level(found, req=REQ):
    return sarif_run(found.stdout)["properties"]["traceLevels"][req]


def held(root, req=REQ):
    return record(root)["evidence"].get(req, {}).get("result")


LIMIT = "def limit(n):\n{}\n"
STRONG = "assert limit(3) == 3\nassert limit(10) == 10\nassert limit(11) == 10"


def test_the_no_cover_pattern_is_the_first_default_exclusion_of_coverage():
    assert DEFAULT_EXCLUDE[0] == r"#\s*(pragma|PRAGMA)[:\s]?\s*(no|NO)\s*(cover|COVER)"


# [utest->earnest-req-67]
@pytest.mark.parametrize(
    ("source", "hidden"),
    [
        (LIMIT.format("    if n > 10:  # pragma: no mutate\n        return 10\n    return n"), [2]),
        ("def limit(n):  # pragma: no mutate block\n    if n > 10:\n        return 10\n    return n\n", [2, 3]),
        (LIMIT.format("    # pragma: no mutate block\n    if n > 10:\n        return 10\n    return n"), [3, 4]),
        (
            LIMIT.format(
                "    # pragma: no mutate start\n    if n > 10:\n        return 10\n"
                "    # pragma: no mutate end\n    return n"
            ),
            [3, 4],
        ),
    ],
    ids=["line", "def block", "block", "start and end"],
)
def test_a_pragma_that_hides_a_mutant_in_measured_code_is_an_error_at_its_line(tmp_path, source, hidden):
    root = project(tmp_path / "repo", source, STRONG, names="limit")
    found = run(root)
    assert found.returncode == 1, found.stderr
    assert mutation_findings(found) == [("earnest/evidence-failed", "error", CODE, line) for line in hidden]
    for finding in results(found):
        assert REQ in finding["message"]["text"]
        assert "pragma: no mutate" in finding["message"]["text"]
        assert "remove the pragma, then add tests" in finding["message"]["text"]
    assert level(found) == "judged"
    assert held(root) != "passed"
    assert level(run(root, "lint")) == "traced"


# [utest->earnest-req-67]
def test_a_pragma_that_hides_nothing_in_measured_code_is_no_finding(tmp_path):
    source = (
        "def limit(n):\n    if n > 10:\n        return 10\n    return n  # pragma: no mutate\n\n\n"
        "def unused():\n    return 1  # pragma: no mutate\n"
    )
    body = "assert limit(3) == 3\nassert limit(10) == 10\nassert limit(11) == 10"
    root = project(tmp_path / "repo", source.replace("n > 10", "n >= 11"), body, names="limit")
    found = run(root)
    assert found.returncode == 0, found.stderr
    assert not mutation_findings(found)
    assert level(found) == "evidenced"


ADD = "def add(a):\n    return a + 1\n\n\n"


# [utest->earnest-req-68]
@pytest.mark.parametrize(
    ("source", "call", "name", "line"),
    [
        (DECORATOR + ADD + "@deco\ndef double(a):\n    return a * 2\n", "double(1)", "double", 11),
        (
            DECORATOR + ADD + "class Box:\n    @property\n    def size(self):\n        return 1 + 1\n",
            "Box().size",
            "Box.size",
            12,
        ),
        (
            DECORATOR + ADD + "class Box:\n    @staticmethod\n    @deco\n    def size():\n        return 1 + 1\n",
            "Box.size()",
            "Box.size",
            13,
        ),
        (
            DECORATOR + ADD + "def outer(a):\n    @deco\n    def inner(b):\n        return b * 2\n"
            "    return inner(a)\n",
            "outer(1)",
            "inner",
            12,
        ),
    ],
    ids=["function", "method", "stacked", "nested"],
)
def test_a_decorated_function_that_mutmut_skips_is_a_warning_and_keeps_the_requirement_judged(
    tmp_path, source, call, name, line
):
    names = "add, " + call.split("(")[0].split(".")[0]
    root = project(tmp_path / "repo", source, f"assert add(1) == 2\n{call}", names=names)
    found = run(root)
    assert found.returncode == 0, found.stderr + found.stdout
    assert mutation_findings(found) == [("earnest/unmutated", "warning", CODE, line)]
    (warning,) = [r for r in results(found) if r["ruleId"] == "earnest/unmutated"]
    assert REQ in warning["message"]["text"]
    assert f"`{name}`" in warning["message"]["text"]
    assert level(found) == "judged"
    assert held(root) != "passed"
    assert level(run(root, "lint")) == "traced"


# [utest->earnest-req-68]
@pytest.mark.parametrize(
    "source",
    [
        DECORATOR + ADD + "@deco\ndef same(a):\n    return a\n",
        ADD + "class Box:\n    @staticmethod\n    def same():\n        return 1 + 1\n",
        ADD + "def deco(c):\n    return c\n\n\n@deco\nclass Box:\n    def same():\n        return 1 + 1\n",
    ],
    ids=["nothing mutable", "single staticmethod", "decorated class"],
)
def test_a_decorated_function_with_nothing_that_mutmut_skips_is_no_finding(tmp_path, source):
    body = "assert add(1) == 2\n" + ("assert Box.same() == 2" if "Box" in source else "same(1)")
    root = project(tmp_path / "repo", source, body, names="add, " + ("Box" if "Box" in source else "same"))
    found = run(root)
    assert found.returncode == 0, found.stderr + found.stdout
    assert not mutation_findings(found)
    assert level(found) == "evidenced"


# [utest->earnest-req-68]
def test_decorated_functions_of_one_name_are_each_reported_with_their_class(tmp_path):
    sizes = "class {}:\n    @property\n    def size(self):\n        return 1 + 1\n\n\n"
    source = DECORATOR + ADD + sizes.format("A") + sizes.format("B")
    root = project(tmp_path / "repo", source, "assert add(1) == 2\nA().size\nB().size", names="add, A, B")
    found = results(run(root))
    first, second = (each["message"]["text"] for each in found if each["ruleId"] == "earnest/unmutated")
    assert "`A.size` at src/pkg/code.py:12 " in first
    assert "`B.size` at src/pkg/code.py:18 " in second


# [utest->earnest-req-68]
def test_many_decorated_functions_are_looked_at_without_a_probe_for_each(tmp_path):
    names = [f"f{number}" for number in range(180)]
    source = DECORATOR + ADD + "".join(f"@deco\ndef {name}(a):\n    return a + 1\n\n\n" for name in names)
    body = "assert add(1) == 2\n" + "\n".join(f"{name}(1)" for name in names)
    root = project(tmp_path / "repo", source, body, names=", ".join(["add", *names]))
    started = time.monotonic()
    found = run(root)
    assert time.monotonic() - started < 90  # a probe for each function takes many minutes
    assert len(mutation_findings(found)) == len(names)


def completion(root):
    """Return the failures and gaps that supervised completion draws from one observed check."""
    code = "import sys\nfrom earnest.cli import observe_check\nsys.exit(observe_check('attempt'))"
    command = [sys.executable, "-c", code]
    done = subprocess.run(command, cwd=root, env=child_env(), capture_output=True, text=True, check=False)
    observed = supervisor._Observed(check=json.loads(done.stdout.splitlines()[-1]))
    supervisor._evaluate(observed.check["plan"], observed)
    return observed.failures, observed.gaps


UNPROVEN = "Missing or unrelated mutation evidence"


# The expected completion is that of the release before the warning, from the same project.
# [utest->earnest-req-68]
def test_a_decorator_warning_leaves_supervised_completion_as_it_was(tmp_path, monkeypatch):
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    source = DECORATOR + ADD + "@deco\ndef d(a):\n    return a * 2\n"
    root = project(tmp_path / "repo", source, "assert add(1) == 2\nd(1)", names="add, d")
    assert completion(root) == ([], [])
    assert held(root) != "passed"


# [utest->earnest-req-69]
@pytest.mark.parametrize(
    "case",
    [
        (DECORATOR + "@deco\ndef d(a):\n    return a * 2\n", "d(1)", "d"),
        ("def same(value):\n    return value\n", "same(1)", "same"),
    ],
    ids=["only decorated", "nothing to mutate"],
)
def test_nothing_to_mutate_fails_supervised_completion_with_its_reason(tmp_path, monkeypatch, case):
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    source, body, names = case
    root = project(tmp_path / "repo", source, body, names=names)
    (failure,), gaps = completion(root)
    assert NOTHING in failure
    assert REQ in failure
    assert UNPROVEN in gaps


# [utest->earnest-req-67]
def test_a_hidden_mutant_fails_supervised_completion_with_its_line(tmp_path, monkeypatch):
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    source = ADD + "def limit(n):\n    if n > 10:  # pragma: no mutate\n        return 10\n    return n\n"
    root = project(tmp_path / "repo", source, "assert add(1) == 2\n" + STRONG, names="add, limit")
    (failure,), _ = completion(root)
    assert "src/pkg/code.py:6: a `# pragma: no mutate` comment hides a mutant here" in failure
    assert REQ in failure


# Code that returns 0 above 10 has no equivalent mutant.
ZEROED = "assert limit(3) == 3\nassert limit(10) == 10\nassert limit(11) == 0"
BOUNDS = "assert Box{0}.limit(3) == 3\nassert Box{0}.limit(11) == 10"


# [utest->earnest-req-67]
def test_code_under_no_cover_that_the_test_runs_is_measured_and_an_error(tmp_path):
    source = ADD + "def big(n):  # pragma: no cover\n    return n * 2\n"
    root = project(tmp_path / "repo", source, "assert add(1) == 2\nbig(1)", names="add, big")
    found = run(root)
    assert found.returncode == 1, found.stderr
    assert set(mutation_findings(found)) == {("earnest/evidence-failed", "error", CODE, 6)}
    messages = [each["message"]["text"] for each in results(found)]
    assert any(
        "`# pragma: no cover`" in each and "move the pragma to lines that no test runs" in each for each in messages
    )
    assert any("survives the tests" in each for each in messages)
    assert level(found) == "judged"
    assert held(root) == "failed"
    assert level(run(root, "lint")) == "traced"


# [utest->earnest-req-67]
@pytest.mark.parametrize(
    ("source", "body", "hidden"),
    [
        (LIMIT.format("    if n > 10:  # pragma: no cover\n        return 0\n    return n"), ZEROED, [2, 3]),
        ("def limit(n):  # PRAGMA:NOCOVER\n    if n > 10:\n        return 0\n    return n\n", ZEROED, [2, 3]),
        (
            LIMIT.format("    if n > 10:  # pragma: no cover\n        return 0\n    else:\n        return n + 5 - 5"),
            ZEROED,
            [2, 3],
        ),
        (LIMIT.format("    return min(  # pragma: no cover\n        n,\n        10,\n    )"), STRONG, [2, 4]),
        (
            "class Box:\n    @staticmethod  # pragma: no cover\n    def limit(n):\n        return min(n, 10)\n",
            BOUNDS.format(""),
            [4],
        ),
        (
            "class Box:  # pragma: no cover\n    def limit(self, n):\n        return min(n, 10)\n",
            BOUNDS.format("()"),
            [3],
        ),
    ],
    ids=["entered block", "def line", "not the else", "continuation line", "decorator line", "class line"],
)
def test_each_run_line_with_a_mutant_that_no_cover_excludes_is_an_error(tmp_path, source, body, hidden):
    root = project(tmp_path / "repo", source, body, names="Box" if "Box" in source else "limit")
    found = run(root)
    assert found.returncode == 1, found.stderr + found.stdout
    assert mutation_findings(found) == [("earnest/evidence-failed", "error", CODE, line) for line in hidden]
    assert all("`# pragma: no cover`" in each["message"]["text"] for each in results(found))
    assert level(found) == "judged"


# [utest->earnest-req-67]
@pytest.mark.parametrize(
    "source",
    [
        DECORATOR + ADD + "@deco  # pragma: no cover\ndef double(a):\n    return a * 2\n",
        DECORATOR + ADD + "@deco\ndef double(a):  # pragma: no cover\n    return a * 2\n",
    ],
    ids=["decorator line", "def line"],
)
def test_no_cover_on_a_decorated_function_leaves_its_warning(tmp_path, source):
    root = project(tmp_path / "repo", source, "assert add(1) == 2\ndouble(1)", names="add, double")
    found = run(root)
    assert found.returncode == 0, found.stderr + found.stdout
    assert mutation_findings(found) == [("earnest/unmutated", "warning", CODE, 11)]
    assert level(found) == "judged"


UNRUN = """\
from typing import TYPE_CHECKING


if TYPE_CHECKING:
    import os


class Shape:
    def area(self): ...


def limit(n):
    if n is None:
        return int("9" + "9")  # pragma: no cover
    if n > 10:
        return 0
    return n


def unused():  # pragma: no cover
    return 1 + 1


def forgotten():
    return 1 + 1


if __name__ == "__main__":  # pragma: no cover
    print(limit(1 + 1))
"""


# [utest->earnest-req-67]
def test_excluded_code_that_no_test_runs_is_no_finding_and_no_gap(tmp_path):
    root = project(tmp_path / "repo", UNRUN, ZEROED, names="limit")
    found = run(root)
    assert found.returncode == 0, found.stderr + found.stdout
    assert not mutation_findings(found)
    assert [located(r) for r in results(found) if r["ruleId"] == "earnest/uncovered"] == [(CODE, 25)]
    assert level(found) == "evidenced"


# [utest->earnest-req-67]
def test_code_under_no_cover_fails_supervised_completion_with_its_line(tmp_path, monkeypatch):
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    source = ADD + "def limit(n):\n    return min(n, 10)  # pragma: no cover\n"
    root = project(tmp_path / "repo", source, "assert add(1) == 2\n" + STRONG, names="add, limit")
    (failure,), _ = completion(root)
    assert "src/pkg/code.py:6: a `# pragma: no cover` comment" in failure
    assert REQ in failure


# [utest->earnest-req-67]
@pytest.mark.parametrize(
    ("hidden", "line"),
    [
        ("def big(n):  # if TYPE_CHECKING:\n    return n * 2\n", 6),
        ("def big(n):\n    return n * 2  # if TYPE_CHECKING:\n", 6),
        ("def big(n):\n    ...\n    return n * 2\n", 7),
    ],
    ids=["comment on the def line", "trailing comment", "leading ellipsis"],
)
def test_no_other_default_exclusion_keeps_run_code_from_mutation(tmp_path, hidden, line):
    root = project(tmp_path / "repo", ADD + hidden, "assert add(1) == 2\nbig(1)", names="add, big")
    found = run(root)
    assert found.returncode == 1, found.stderr + found.stdout
    assert mutation_findings(found) == [("earnest/evidence-failed", "error", CODE, line)]
    (error,) = [r for r in results(found) if r["ruleId"] == "earnest/evidence-failed"]
    assert "survives the tests" in error["message"]["text"]
    assert level(found) == "judged"


# [utest->earnest-req-67]
def test_the_pragma_text_in_a_string_is_no_pragma(tmp_path):
    source = 'def limit(n):\n    return min(n, 10), "# pragma: no cover"\n'
    body = "\n".join(f'assert limit({n}) == ({min(n, 10)}, "# pragma: no cover")' for n in (3, 10, 11))
    root = project(tmp_path / "repo", source, body, names="limit")
    found = run(root)
    assert found.returncode == 0, found.stderr + found.stdout
    assert not mutation_findings(found)
    assert level(found) == "evidenced"


# [utest->earnest-req-69]
def test_measured_code_with_nothing_to_mutate_is_an_error(tmp_path):
    root = project(tmp_path / "repo", "def same(value):\n    return value\n", "same(1)", names="same")
    found = run(root)
    assert found.returncode == 1, found.stderr
    ((rule, severity, path, _),) = mutation_findings(found)
    assert (rule, severity, path) == ("earnest/evidence-failed", "error", CODE)
    (error,) = [r for r in results(found) if r["ruleId"] == rule]
    assert NOTHING in error["message"]["text"]
    assert REQ in error["message"]["text"]
    assert "decorated" not in error["message"]["text"]
    assert "needs a test that runs code mutation testing can change" in error["message"]["text"]
    assert level(found) == "judged"
    assert held(root) is None


# [utest->earnest-req-69]
def test_code_that_is_only_decorated_functions_is_an_error_that_names_the_decorator_as_the_reason(tmp_path):
    source = DECORATOR + "@deco\ndef double(a):\n    return a * 2\n"
    root = project(tmp_path / "repo", source, "double(1)", names="double")
    found = run(root)
    assert found.returncode == 1, found.stderr
    ((rule, severity, path, _),) = mutation_findings(found)
    assert (rule, severity, path) == ("earnest/evidence-failed", "error", CODE)
    (error,) = [r for r in results(found) if r["ruleId"] == rule]
    assert NOTHING in error["message"]["text"]
    assert "`double`" in error["message"]["text"]
    assert "decorated" in error["message"]["text"]
    assert held(root) is None


# [utest->earnest-req-69]
def test_mutants_that_are_all_confirmed_equivalent_are_not_nothing_to_mutate(tmp_path):
    source = "def same(value, extra=1):\n    return value\n"
    root = project(tmp_path / "repo", source, "assert same(1) == 1", names="same")
    (error,) = results(run(root))
    ((line, fingerprint),) = MARK.findall(error["message"]["text"])
    write(root, SPEC, read(root, SPEC).replace("SHALL work.", f"SHALL work.\n\n{line}nothing reads extra"))
    verdicts = {"implemented": answer(file=CODE, line=1), "tested": answer(file=UNIT, line=5)}
    write(root, "stub.json", json.dumps({REQ: {**verdicts, "equivalent": {fingerprint: YES}}}))
    found = run(root)
    assert found.returncode == 0, found.stderr + found.stdout
    assert [r["ruleId"] for r in results(found)] == ["earnest/equivalent"]
    assert level(found) == "judged"


# [utest->earnest-req-69]
def test_a_failing_test_is_reported_without_a_claim_that_nothing_can_be_checked(tmp_path):
    root = project(tmp_path / "repo", "def same(value):\n    return value\n", "assert same(1) == 2", names="same")
    found = run(root)
    assert found.returncode == 1, found.stderr
    assert NOTHING not in found.stdout
