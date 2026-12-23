"""Projects whose linked cases run the code without checking it, unless a named part of the project fails them."""

from getpass import getuser

from tests.own_package_support import FOLDER, small_package
from tests.project_hooks_support import CONFTEST, unchecked_project
from tests.sarif import read, write


KEEP = "import builtins; builtins.result = value()"
TEARDOWN = "    from pkg.value import value\n    yield\n    assert value() == 1\n"  # the body of a fixture
UNIT = f"{FOLDER}/tests/test_unit.py"
STEPS = f"{FOLDER}/tests/steps/test_work.py"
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
    "interrupt in conftest.py": f"{SWALLOWED}if wrong():\n    raise KeyboardInterrupt\n",
    "failing cleanup": "def check():\n    from pkg.value import value\n    assert value() == 1\n\n\n"
    "def pytest_configure(config):\n    config.add_cleanup(check)\n",
    "import of conftest.py": f"{SWALLOWED}assert not wrong()\n",
    "collection": f"{SWALLOWED}def pytest_generate_tests():\n    assert not wrong()\n",
}


_VALUE = "from pkg.value import value\n    "
_SHARED = "import pytest\n\n\n@pytest.fixture(scope='session')\ndef ran():\n    return []\n"
_SLOW = "import time; time.sleep(0.1)\n    "  # mutmut starts with the fastest test, and pytest with the BDD case
_HELD = "from pathlib import Path; held = Path('held'); held.mkdir()"
_OTHER = "\n\ndef other():\n    return 1\n"
_COUNT = "from pathlib import Path; count = len(list(Path().glob('*.log'))); Path(str(count) + '.log').touch()"
_TOGGLE = "from pathlib import Path; out = Path('out'); there = out.exists(); (out.rmdir if there else out.mkdir)()"
EVERY_SECOND = "fails every second time until another test cleans up"
_LATER = f"{_SLOW}from pathlib import Path; from pkg.value import other\n    "
_ROWS = """Feature: Work

  @shop-scn-1
  Scenario Outline: Work works
    Then it works in <n>

    Examples:
      | n |
      | 1 |
      | 2 |
"""
# Tests that pass together in the configured order and check nothing about a mutant, as a unit test, a BDD step and more
# production code. They share the list `ran` for as long as one pytest run takes.
ORDER = {
    "needs a test that then runs later": (f"assert ran; {_VALUE}value()", f"{_SLOW}ran.append(1); {_VALUE}value()", ""),
    "fails after a test that then runs earlier": (
        f"ran.append(1); {_VALUE}value()",
        f"{_SLOW}assert not ran; {_VALUE}value()",
        "",
    ),
    "needs a test that is not selected": (
        f"assert ran; {_VALUE}value()",
        "from pkg.value import other\n    ran.append(1); assert other() == 1",
        _OTHER,
    ),
    # The first mutant is detected, but its failed test leaves the folder for the mutant of `other`.
    "fails after a failed run": (
        f"{_HELD}; from pkg.value import other, value\n    other(); assert value() == 1; held.rmdir()",
        "from pkg.value import other, value\n    other(); value()",
        _OTHER,
    ),
    # The last test runs only for the mutant of `other`, after that of `value`, and takes away what the first one left.
    "fails after itself until another test cleans up": (
        f"{_VALUE}value(); from pathlib import Path; Path('out').mkdir()",
        f"{_LATER}[path.rmdir() for path in Path().glob('out')]; assert other() == 1",
        _OTHER,
    ),
    EVERY_SECOND: (
        f"{_TOGGLE}; {_VALUE}value(); assert not there",
        f"{_LATER}[path.rmdir() for path in Path().glob('out')]; assert other() == 1",
        _OTHER,
    ),
    "fails the third time until another test resets the count": (
        f"{_COUNT}; {_VALUE}value(); assert count < 2",
        f"{_LATER}assert other() == 1; [path.unlink() for path in Path().glob('*.log')]",
        _OTHER,
    ),
}


def order_dependent(root, unit, step, code):
    """Give a project whose cases depend on what ran before them these bodies and more production code."""
    small_package(root)
    write(root, CONFTEST, _SHARED)
    source = f"{FOLDER}/src/pkg/value.py"
    write(root, source, read(root, source) + code)
    for path, name, body in ((UNIT, "test_unit", unit), (STEPS, "works", step)):
        test = read(root, path).replace(f"{_VALUE}assert value() == 1", body)
        write(root, path, test.replace(f"{name}()", f"{name}(ran)"))
    return root


def order_dependent_rows(root):
    """Give a project a BDD case whose second row needs the first one, which takes longer."""
    order_dependent(root, f"{_VALUE}value()", "pass", "")
    write(root, f"{FOLDER}/tests/features/work.feature", _ROWS)
    body = f"import time; time.sleep(0.2 if n == '1' else 0)\n    assert n == '1' or ran\n    ran.append(n); {_VALUE}value()"
    write(
        root,
        STEPS,
        "from pytest_bdd import parsers, scenarios, then\n\n\nscenarios('work.feature')\n\n\n"
        f"@then(parsers.parse('it works in {{n}}'))\ndef works(ran, n):\n    {body}\n",
    )
    return root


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


# When a test of the project puts the leftover among pytest's shared temporary folders.
LEFTOVER = {"in every run": "True", "only under a mutation": "'__mutmut_' in os.environ.get('MUTANT_UNDER_TEST', '')"}
_DEPTH = 1100  # rmtree gives up on it at Python's recursion limit or the limit of open files


def unremovable_leftover(root, shared, when):
    """Give a project whose tests check nothing a leftover in shared that every pytest there fails to delete.

    Two pytest runs that delete one old folder at the same time fail in the same way, but only by chance.
    """
    unchecked_project(root, KEEP)
    folder = shared / "leftover"
    folder.mkdir(parents=True)
    for _ in range(_DEPTH):
        folder /= "d"
        folder.mkdir()
    place = shared / f"pytest-of-{getuser()}"
    place.mkdir(mode=0o700)
    body = f"import os\n    if {when} and os.path.exists({str(shared / 'leftover')!r}):\n"
    body += f"        os.rename({str(shared / 'leftover')!r}, {str(place / 'garbage-0')!r})\n    {KEEP}"
    write(root, UNIT, read(root, UNIT).replace(KEEP, body).replace("test_unit()", "test_unit(tmp_path)"))
    return root


# Which runs of a passing test leave a tree in tmp_path that Python 3.12 cannot delete.
DEEP_TREE = {
    "in the original run": "'MUTANT_UNDER_TEST' not in os.environ",
    "in a mutation campaign": "'MUTANT_UNDER_TEST' in os.environ",
}


def deep_tree(root, when):
    """Give a checked project whose unit test passes and, when `when` holds, leaves a deep tree in tmp_path."""
    small_package(root)
    body = f"assert value() == 1\n    import os\n    if {when}:\n        folder = tmp_path\n"
    body += f"        for _ in range({_DEPTH}):\n            folder /= 'd'\n            folder.mkdir()"
    test = read(root, UNIT).replace("assert value() == 1", body).replace("test_unit()", "test_unit(tmp_path)")
    write(root, UNIT, test)
    return root


def remove_leftover(shared):
    """Delete the leftover from the inside out, so that no later pytest run stops at it."""
    for path, folders, files in shared.walk(top_down=False):
        for entry in [path / name for name in (*files, *folders)]:
            if entry.is_symlink() or entry.is_file():
                entry.unlink()
            else:
                entry.rmdir()
