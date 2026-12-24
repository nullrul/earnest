"""Check two requirements that share a function with real mutation runs, the offline stub and a person's marks."""

from pytest_bdd import given, scenarios, then, when

from tests.counts_support import FIRST, SECOND
from tests.equivalent_support import only, run
from tests.sarif import located, read, results, sarif_run
from tests.shared_marks_support import NO, REASONS, YES, answers, mark, shared_limit, unmark
from tests.spec_text import SPEC


scenarios("shared_marks.feature")


def levels(found):
    return sarif_run(found.stdout)["properties"]["traceLevels"]


def mark_line(repo, req):
    """Return the line of a requirement's mark."""
    (line,) = [
        at for at, text in enumerate(read(repo, SPEC).split("\n"), 1) if text.startswith(f"**Equivalent**: {req} ")
    ]
    return line


@given(
    "the maintainer has two requirements for one function and a mark of its only survivor in the first",
    target_fixture="repo",
)
def marked_once(files_repo):
    root = shared_limit(files_repo)
    mark(root, FIRST)
    return root


@given("the maintainer has two requirements for one function, and both mark its only survivor", target_fixture="repo")
def marked_twice(files_repo):
    root = marked_once(files_repo)
    mark(root, SECOND)
    return root


@given(
    "the maintainer has two requirements for one function and a mark that the judge rejected in the first",
    target_fixture="repo",
)
def rejected(files_repo):
    root = marked_once(files_repo)
    answers(root, first=NO, second=YES)  # another file of answers would be another judge
    found = run(root)
    assert (found.returncode, len(found.asked)) == (1, 1), found.stderr
    return root


@given(
    "the agent has completed a check in which both requirements rest on the mark in the first", target_fixture="repo"
)
def both_rest_on_it(files_repo):
    root = marked_once(files_repo)
    answers(root, first=YES)
    assert run(root).returncode == 0
    return root


@when("the agent runs earnest check with a judge that confirms the mark", target_fixture="found")
def confirming(repo):
    answers(repo, first=YES, second=YES)
    return run(repo)


@when(
    "the maintainer moves the mark into the second requirement, where the judge would confirm it, and the agent checks",
    target_fixture="found",
)
def moved(repo):
    unmark(repo)
    mark(repo, SECOND)
    return run(repo)


@when("the agent runs earnest lint", target_fixture="found")
def lint(repo):
    return run(repo, "lint", None)


@when("the maintainer removes the mark and the agent runs earnest lint", target_fixture="found")
def unmarked(repo):
    unmark(repo)
    return run(repo, "lint", None)


@then("the judge is asked once, both requirements are evidenced and the check exits 0")
def asked_once(found):
    assert found.returncode == 0, found.stderr
    assert len(found.asked) == 1
    assert levels(found) == {FIRST: "evidenced", SECOND: "evidenced"}


@then("one note stands at the mark and the summary counts one equivalent mutant", target_fixture="note")
def one_note(repo, found):
    note = only(found, "earnest/equivalent")
    assert located(note) == (SPEC, mark_line(repo, FIRST))
    assert found.stderr.splitlines()[-1] == "findings: 1, errors: 0, equivalent: 1"
    return note


@then("one note gives both reasons and the summary counts one equivalent mutant")
def both_reasons(repo, found):
    text = one_note(repo, found)["message"]["text"]
    assert REASONS[FIRST] in text
    assert f"`{SECOND}` marks it too at {SPEC}:{mark_line(repo, SECOND)} because: {REASONS[SECOND]}" in text


@then("the judge is not asked and the check exits 1")
def not_asked(found):
    assert found.asked == []
    assert found.returncode == 1, found.stderr


@then("both requirements have an error that points to the moved mark and gives the first answer")
def both_fail(repo, found):
    errors = [row["message"]["text"] for row in results(found)]
    assert len(errors) == 2
    for req, text in zip((FIRST, SECOND), errors, strict=True):
        assert f"`{req}`" in text
        why = "the judge answered not-equivalent: It differs at 10."
        assert f"its mark at {SPEC}:{mark_line(repo, SECOND)} does not count: {why}" in text
    assert levels(found) == {FIRST: "judged", SECOND: "judged"}


@then("both requirements are evidenced and one note stands at the mark")
def lint_credit(repo, found):
    assert found.returncode == 0, found.stderr
    assert levels(found) == {FIRST: "evidenced", SECOND: "evidenced"}
    one_note(repo, found)


@then("both requirements are only traced and no note remains")
def no_credit(found):
    assert found.returncode == 0, found.stderr
    assert levels(found) == {FIRST: "traced", SECOND: "traced"}
    assert results(found) == []
