"""Mark a real surviving mutant in a disposable project, with the offline stub or an isolated fake Claude Code."""

import pytest
from pytest_bdd import given, scenarios, then, when

from tests.equivalent_support import (
    CODE,
    LINE,
    MARK,
    MARK_LINE,
    REASON,
    REQ,
    SOURCE,
    STATEMENT,
    WHY,
    YES,
    answers,
    confirmed,
    limited,
    mark,
    only,
    run,
)
from tests.judge_support import answer, cli_result, fake_claude
from tests.sarif import located, read, record, results, sarif_run, write
from tests.spec_text import SPEC


scenarios("equivalent_mutants.feature")

FINGERPRINT = "3f9a1c07be4258d6019ce7a4b2f80d35"
OTHER = "\n\ndef other() -> int:\n    return 1\n"


@pytest.fixture
def state():
    return {}


def level(found):
    return sarif_run(found.stdout)["properties"]["traceLevels"][REQ]


def survivor(found):
    """Return the text of the only error, which must be at the comparison."""
    row = only(found, "earnest/evidence-failed")
    assert located(row) == (CODE, LINE)
    assert found.returncode == 1, found.stderr
    return row["message"]["text"]


@given(
    "the maintainer has a limit function with exact tests and one mutant that behaves like it", target_fixture="repo"
)
def limit_project(tmp_path):
    return limited(tmp_path / "project")


@given("the maintainer has marked the surviving mutant", target_fixture="repo")
def marked_project(tmp_path, state):
    root = limited(tmp_path / "project")
    state["fingerprint"] = mark(root)
    return root


@given("the maintainer has a mark that the judge confirmed", target_fixture="repo")
def confirmed_project(tmp_path, state):
    root = tmp_path / "project"
    state["fingerprint"] = confirmed(root)
    return root


@given(
    "the maintainer writes marks with a wildcard, without a reason and with the printed placeholder",
    target_fixture="repo",
)
def wrong_marks(tmp_path):
    root = limited(tmp_path / "project")
    lines = [f"Equivalent: {REQ} at {rest}" for rest in ("*, all", FINGERPRINT, f"{FINGERPRINT}, <reason>")]
    write(root, SPEC, read(root, SPEC).replace(STATEMENT, "\n".join([STATEMENT, *lines])))
    return root


@when("the agent runs earnest check", target_fixture="found")
def check(repo):
    return run(repo)


@when("the agent runs earnest lint", target_fixture="found")
def lint(repo):
    return run(repo, "lint", None)


@then("the check exits 1 and the error at the mutant's line shows the change and the line that marks it")
def printed(found):
    text = survivor(found)
    assert "`if n > 10:` into `if n >= 10:`" in text
    assert MARK.search(text)
    assert level(found) == "judged"


@when("the maintainer copies that line with a reason and the judge confirms it", target_fixture="found")
def confirm(repo):
    answers(repo, **{f"m{mark(repo)}": YES})
    return run(repo)


@then("the next check asks one question that shows both versions and leaves out the maintainer's reason")
def one_question(found):
    (text,) = found.asked
    assert SOURCE in text
    assert SOURCE.replace("n > 10", "n >= 10").rstrip() in text
    assert f"{CODE}:{LINE}" in text
    assert REASON not in text


@then("the requirement is evidenced and the check exits 0")
def evidenced(found):
    assert found.returncode == 0, found.stderr
    assert level(found) == "evidenced"
    shows(found)


def shows(found):
    note = only(found, "earnest/equivalent")
    assert (note["level"], located(note)) == ("note", (SPEC, MARK_LINE))
    for part in ("`if n > 10:` into `if n >= 10:`", f"{CODE}:{LINE}", REASON, WHY, "stub:sha256:"):
        assert part in note["message"]["text"]
    assert [row["author"] for row in note["properties"]["observations"]] == ["maintainer", "judge"]


@then("an unchanged repeat asks nothing and gives the same report")
def repeated(repo, found):
    again = run(repo)
    assert again.asked == []
    assert (again.returncode, again.stdout, again.stderr) == (0, found.stdout, found.stderr)


@when("the agent runs earnest check with a judge that rejects, lacks or garbles the answer", target_fixture="runs")
def doubtful(repo, state):
    given = {
        "the judge answered not-equivalent: It differs at 10.": {
            "result": "not-equivalent",
            "reasoning": "It differs at 10.",
        },
        "holds no answer": None,
        "malformed": {"result": "yes", "reasoning": "sure"},
    }
    runs = []
    for why, value in given.items():
        answers(repo, **({} if value is None else {f"m{state['fingerprint']}": value}))
        runs.append((run(repo), why))
    return runs


@then("each check exits 1 with the error at the mutant's line and the reason why the mark does not count")
def explained(runs):
    for found, why in runs:
        text = survivor(found)
        assert f"{SPEC}:{MARK_LINE}" in text
        assert why in text
        assert not [row for row in results(found) if row["ruleId"].startswith("earnest/equivalent")]


@then("the requirement stays judged each time")
def judged(runs):
    assert [level(found) for found, _ in runs] == ["judged"] * 3


@when("the agent edits the marked function and runs earnest check", target_fixture="found")
def edited(repo):
    write(repo, CODE, SOURCE.replace("    return n\n", "    return n  # as given\n"))
    return run(repo)


@then("a warning at the mark says that no surviving mutant has its fingerprint")
def drifted(found, state):
    warning = only(found, "earnest/equivalent-drift")
    assert (warning["level"], located(warning)) == ("warning", (SPEC, MARK_LINE))
    assert (
        f"no surviving mutant of any requirement has the fingerprint {state['fingerprint']}"
        in warning["message"]["text"]
    )


@then("the error at the mutant's line prints a new fingerprint and the check exits 1")
def renewed(found, state):
    ((_, fingerprint),) = MARK.findall(survivor(found))
    assert fingerprint != state["fingerprint"]
    assert found.asked == []


@when("the agent runs earnest check with an isolated fake Claude Code", target_fixture="found")
def fake_check(repo, tmp_path, monkeypatch, state):
    with monkeypatch.context() as context:
        fake = fake_claude(tmp_path, context)
        pair = {"implemented": answer(file=CODE, line=2), "tested": answer(file="tests/test_limit.py", line=5)}
        no = {"result": "not-equivalent", "reasoning": "I am unsure."}
        fake.configure(cli_result(pair), cli_result(no))
        found = run(repo, selector="claude-code:claude-opus-4-6")
        state["calls"] = fake.calls
        fake.sdk.assert_not_called()
    return found


@then("the fake receives the equivalence question once and its negative answer makes the mutant count")
def fake_asked(found, state):
    assert [call["kind"] for call in state["calls"]] == ["status", "print"] * 2
    assert "functionally equivalent" in state["calls"][-1]["stdin"]
    assert "the judge answered not-equivalent: I am unsure." in survivor(found)
    assert found.asked == []


@when("the agent returns to the stub and adds a function elsewhere in the file", target_fixture="found")
def back(repo, state):
    again = run(repo)
    assert len(again.asked) == 1  # Claude Code's answer does not serve the stub either
    assert again.returncode == 0
    write(repo, CODE, SOURCE + OTHER)
    return run(repo)


@then("the mark still names the mutant and the stub is asked again")
def asked_again(repo, found, state):
    assert len(found.asked) == 1
    assert found.returncode == 0, found.stderr
    assert list(record(repo)["judge"]["equivalents"][REQ]) == [state["fingerprint"]]


@then("each line is a near-miss error at its place and lint exits 1")
def near_misses(found):
    assert found.returncode == 1
    rows = [(row["ruleId"], row["level"], *located(row)) for row in results(found)]
    assert rows == [("earnest/near-miss", "error", SPEC, line) for line in (14, 15, 16)]


@then("the requirement is evidenced and a note at the mark gives the change, both reasons and the judge")
def lint_note(found):
    assert found.returncode == 0
    assert level(found) == "evidenced"
    shows(found)


@then("the summary counts one equivalent mutant")
def counted(found):
    assert found.stderr.splitlines()[-1] == "findings: 1, errors: 0, equivalent: 1"
    assert sarif_run(found.stdout)["properties"]["equivalent"] == 1


@when(
    "the maintainer removes the mark or edits another function of the file, and lint runs again", target_fixture="runs"
)
def withdrawn(repo):
    text = read(repo, SPEC)
    lines = [line for line in text.split("\n") if not line.startswith("**Equivalent**:")]
    write(repo, SPEC, "\n".join(lines))
    unmarked = run(repo, "lint", None)
    write(repo, SPEC, text)
    write(repo, CODE, SOURCE + OTHER)
    return [unmarked, run(repo, "lint", None)]


@then("the requirement is only traced and no note remains")
def no_credit(runs):
    for found in runs:
        assert found.returncode == 0
        assert level(found) == "traced"
        assert results(found) == []
