"""A project that imports its code only through PYTHONPATH, under real pytest and mutmut."""

import json
import os

import pytest

from tests.bdd_support import pair
from tests.judge_support import answer
from tests.sarif import located, results, run_earnest, sarif_run, write
from tests.spec_text import HEAD, SPEC, requirement


REQ = "shop-req-1"
UNIT = "tests/test_calc.py"
STRONG = "assert add(2, 3) == 6"
WEAK = "add(2, 3)"
# Only the child process notices a change here, and only `PYTHONPATH` tells it where the package is.
CHILD = (
    "import subprocess, sys\n    add(2, 3)\n"
    "    subprocess.run([sys.executable, '-c', 'from pkg.calc import add; assert add(2, 3) == 6'], check=True)"
)


def project(root, outside, source, folder, assertion):
    """Write a package that no pytest setting puts on the path, importing a helper from outside the project."""
    write(outside, "earnest_test_helper.py", "ONE = 1\n")
    write(root, SPEC, HEAD + requirement())
    code = f"{source}pkg/calc.py"
    imports = "from pkg.calc import add"
    write(root, f"{folder}{source}pkg/__init__.py", "")
    body = "from earnest_test_helper import ONE\n\n\ndef add(a, b):\n    return a + b + ONE\n"
    write(root, f"{folder}{code}", body)
    write(root, f"{folder}pytest.ini", "[pytest]\nmarkers = shop-scn-1: work\n")
    write(root, f"{folder}{UNIT}", f"{imports}\n\n\n# [utest->{REQ}]\ndef test_calc():\n    {assertion}\n")
    pair(root / folder, "shop-scn-1", "Work works", imports=imports, assertion="add(2, 3)")
    if folder:
        write(root, "earnest.toml", f'[pytest]\nfolder = "{folder.rstrip("/")}"\n')
    verdicts = {
        "implemented": answer(file=f"{folder}{code}", line=5),
        "tested": answer(file=f"{folder}{UNIT}", line=5),
    }
    write(root, "stub.json", json.dumps({REQ: verdicts}))
    return f"{folder}{code}"


# [utest->earnest-req-70]
@pytest.mark.parametrize(
    ("source", "folder", "entry"),
    [
        ("src/", "", "src"),
        ("src/", "", "{root}/src"),
        ("", "", "."),
        ("src/", "packages/shop/", "packages/shop/src"),
    ],
    ids=["relative", "absolute", "project root", "test folder"],
)
def test_mutants_of_code_imported_through_pythonpath_are_killed_or_survive(
    tmp_path, monkeypatch, source, folder, entry
):
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    for number, (assertion, expected) in enumerate([(STRONG, "evidenced"), (WEAK, "judged"), (CHILD, "evidenced")]):
        work = tmp_path / str(number)
        root, outside = work / "repo", work / "outside"
        code = project(root, outside, source, folder, assertion)
        monkeypatch.setenv("PYTHONPATH", os.pathsep.join([entry.format(root=root), str(outside)]))
        run = run_earnest(root, "check")
        assert run.returncode == int(expected == "judged"), run.stderr
        assert sarif_run(run.stdout)["properties"]["traceLevels"] == {REQ: expected}, run.stderr
        survivors = {located(finding) for finding in results(run) if finding["ruleId"] == "earnest/evidence-failed"}
        assert survivors == ({(code, 5)} if expected == "judged" else set()), run.stderr


# [utest->earnest-req-70]
def test_the_mutation_run_sees_the_python_variables_that_the_original_run_sees(tmp_path, monkeypatch):
    monkeypatch.setenv("EARNEST_JUDGE", "stub:stub.json")
    monkeypatch.setenv("PYTHON_ENV", "test")
    root = tmp_path / "repo"
    project(root, tmp_path / "outside", "src/", "", STRONG)
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join(["src", str(tmp_path / "outside")]))
    write(root, "tests/conftest.py", 'import os\n\nassert os.environ["PYTHON_ENV"] == "test"\n')
    run = run_earnest(root, "check")
    assert run.returncode == 0, run.stderr
    assert sarif_run(run.stdout)["properties"]["traceLevels"] == {REQ: "evidenced"}, run.stderr
