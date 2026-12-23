"""Projects whose linked cases check nothing, so that only a pytest hook of the project can earn their credit."""

from tests.own_package_support import FOLDER, small_package
from tests.sarif import read, write


CONFTEST = f"{FOLDER}/tests/conftest.py"
ASSERTION = "from pkg.value import value\n    assert value() == 1\n"


def unchecked_project(root, body):
    """Give a project whose unit test and BDD step both hold only body, and a judge that is satisfied anyway."""
    small_package(root)
    for name in ("tests/test_unit.py", "tests/steps/test_work.py"):
        path = f"{FOLDER}/{name}"
        write(root, path, read(root, path).replace("assert value() == 1", body))
    return root
