"""Check that a rejected mark wins no second answer, with real mutation runs and one judge that changes its mind."""

from unittest.mock import patch

import pytest
from pytest_bdd import given, scenarios, then, when

from earnest import judge
from tests.counts_support import FIRST, SECOND
from tests.counts_support import SOURCE as CODE
from tests.equivalent_support import run
from tests.sarif import read, sarif_run, write
from tests.shared_marks_support import NO, YES, answers, mark, shared_limit, unmark
from tests.unit.test_unchecked_mutations import UNIT
from tests.unit.test_unmutable import answers as unmutable_answers
from tests.unit.test_unmutable import error, passthrough
from tests.unit.test_unmutable import mark as unmutable_mark


scenarios("rejected_answers.feature")

COMMENT = "    # one value is enough\n"


@pytest.fixture
def before():
    """Hold the text of each file that a step changes, for the step that puts it back."""
    return {}


def edited(root, path, text, before):
    before[path] = read(root, path)
    write(root, path, text)


@given(
    "the maintainer has a mark that the judge rejected and has moved it where the judge would confirm it",
    target_fixture="repo",
)
def moved(files_repo):
    root = shared_limit(files_repo)
    mark(root, FIRST)
    answers(root, first=NO, second=YES)  # another file of answers would be another judge
    found = run(root)
    assert (found.returncode, len(found.asked)) == (1, 1), found.stderr
    unmark(root)
    mark(root, SECOND)
    return root


@when("the agent adds a comment to the marked file and runs earnest check", target_fixture="found")
def commented(repo, before):
    edited(repo, CODE, read(repo, CODE) + "# more\n", before)
    return run(repo)


@when("the agent takes the comment out again and runs earnest check", target_fixture="found")
def reverted(repo, before):
    write(repo, CODE, before[CODE])
    return run(repo)


@when("the agent runs earnest check with another judge", target_fixture="found")
def another(repo, before):
    before["stub.json"] = read(repo, "stub.json")
    answers(repo, second=YES)
    return run(repo)


@when("the agent runs earnest check with the first judge again", target_fixture="found")
def first_again(repo, before):
    write(repo, "stub.json", before["stub.json"])
    return run(repo)


@then("the judge is asked once and confirms the mark")
def confirms(found):
    assert (found.returncode, len(found.asked)) == (0, 1), found.stderr


@then("the judge is not asked, the check exits 1 and the errors give the first answer")
def refuses(found):
    assert (found.returncode, found.asked) == (1, []), found.stderr
    assert found.stderr.count("does not count: the judge answered not-equivalent: It differs at 10.") == 2


@then("earnest lint credits neither requirement with evidence")
def lint(repo):
    found = run(repo, "lint", None)
    assert sarif_run(found.stdout)["properties"]["traceLevels"] == {FIRST: "traced", SECOND: "traced"}


@pytest.fixture
def verdicts():
    """Let one judge reject the first question about unmutable code and confirm each later one."""
    given = []

    def fickle(_self, _subject, _text, tests):
        given.append("satisfied" if given else "not-satisfied")
        return given[-1], "It asserts nothing." if len(given) == 1 else "It would fail.", UNIT, tests[0].first

    with patch.object(judge.Stub, "unmutable", fickle):
        yield given


@given("the maintainer has an Unmutable mark that the judge rejected", target_fixture="repo")
def unmutable(tmp_path, verdicts):
    root = passthrough(tmp_path / "repo")
    unmutable_mark(root)
    unmutable_answers(root)
    assert run(root).returncode == 1
    assert verdicts == ["not-satisfied"]
    return root


@when(
    "the agent adds a comment to the test and runs earnest check, and the judge now confirms the mark",
    target_fixture="found",
)
def other_test(repo, before):
    edited(repo, UNIT, read(repo, UNIT).rstrip("\n") + "\n" + COMMENT, before)
    return run(repo)


@then("the judge has answered twice and the check exits 0")
def twice(found, verdicts):
    assert found.returncode == 0, found.stderr
    assert verdicts == ["not-satisfied", "satisfied"]


@when("the agent takes the comment out of the test and runs earnest check", target_fixture="found")
def comment_out(repo, before):
    write(repo, UNIT, before[UNIT])
    return run(repo)


@then("the judge has still answered twice, the check exits 1 and the error gives the first answer")
def still_twice(found, verdicts):
    assert "the judge answered not-satisfied: It asserts nothing." in error(found)
    assert len(verdicts) == 2
