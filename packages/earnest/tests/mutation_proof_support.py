"""Projects whose linked cases run the code without checking it, unless a named part of the project fails them."""

from tests.own_package_support import FOLDER
from tests.project_hooks_support import CONFTEST, unchecked_project
from tests.sarif import write


KEEP = "import builtins; builtins.result = value()"
TEARDOWN = "    from pkg.value import value\n    yield\n    assert value() == 1\n"  # the body of a fixture
UNIT = f"{FOLDER}/tests/test_unit.py"
WRONG = "from pkg.value import value\n    if value() != 1:\n        "
# mutmut first makes every changed function raise, and stops for a conftest.py that lets this through.
SWALLOWED = """from pkg.value import value


def wrong():
    try:
        return value() != 1
    except Exception:
        return False


"""

# What ends a mutation run with exit 1 although no test fails, as the project's conftest.py. None fails on the original.
NO_FAILURE = {
    "pytest.exit in configure": f"import pytest\n\n\ndef pytest_configure():\n    {WRONG}pytest.exit('', returncode=1)\n",
    "UsageError in sessionstart": f"import pytest\n\n\ndef pytest_sessionstart():\n    {WRONG}raise pytest.UsageError\n",
    "shouldfail in modifyitems": "def pytest_collection_modifyitems(session):\n"
    f"    {WRONG}session.shouldfail = 'wrong'\n",
    "failing cleanup": "def check():\n    from pkg.value import value\n    assert value() == 1\n\n\n"
    "def pytest_configure(config):\n    config.add_cleanup(check)\n",
    "import of conftest.py": f"{SWALLOWED}assert not wrong()\n",
    "collection": f"{SWALLOWED}def pytest_generate_tests():\n    assert not wrong()\n",
}


def ended_without_failure(root, conftest):
    """Give a project whose tests check nothing the conftest.py that ends pytest under a mutation."""
    unchecked_project(root, KEEP)
    write(root, CONFTEST, conftest)
    return root


def failing_fixture(root, check):
    """Give a project whose tests check nothing a fixture that holds check for all of them."""
    return ended_without_failure(
        root, f"import pytest\n\n\n@pytest.fixture(autouse=True)\ndef checked(request):\n{check}"
    )
