"""Steps for tests/features/judge_check.feature: the SHALL statement, the stub judge, overrides and the saved verdicts."""

import json
import re
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import NamedTuple

import anthropic
import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from earnest import cli
from tests.conftest import commit_all, git, lay_over, location_cell, verdicts_file
from tests.sarif import REQUIREMENTS, located, read, record, results, rows, run_earnest, sarif_run, write
from tests.unit.test_judge_anthropic import MODEL, reply


scenarios("judge_check.feature")

CODE = "src/checkout/auth.py"
TESTS = "tests/test_auth.py"
SENTENCES = ("The system SHALL lock a member out after five failed logins.", "The lockout SHALL last fifteen minutes.")
OVERRIDE_REASON = "the gateway enforces the lockout."
TWO_SENTENCES = f"""# lockout Specification

## Purpose

Lock a member out.

## Requirements

### Requirement: Rate limit

`shop-req-1`

{SENTENCES[0]}
{SENTENCES[1]}

Override: shop-req-1 implemented at 000000000000, {OVERRIDE_REASON}

#### Scenario: A member is locked out

`shop-scn-1`

- **GIVEN** a member who failed to sign in five times
- **WHEN** the member signs in again
- **THEN** the member is locked out
"""
SATISFIED = {"result": "satisfied", "reasoning": "it does", "location": {"file": CODE, "line": 5}}

# The recording model tells the requirement of a request by a phrase that only its statement holds: the prompt, the
# code and the tests of "seeded-change" never say it, and every statement that a scenario writes keeps it.
MARKERS = {"checkout-req-1": "five failed logins", "checkout-req-2": "may try again", "checkout-req-3": "audit log"}
# Words of the code and tests, which the change question must not hold.
CODE_WORDS = ("count_failed_logins", "lockout_message", "audit_lockout")
QUESTIONS = ("implemented", "tested")
FULL = sorted((req, kind) for req in MARKERS for kind in QUESTIONS)

REWORDED = {
    "checkout-req-1": "After five failed logins in a window, the system SHALL lock a member out for fifteen minutes."
}
CHANGED = {
    "checkout-req-1": "The system SHALL lock a member out for thirty minutes after five failed logins in a window.",
    "checkout-req-2": (
        "When a member is locked out, the system SHALL tell the member when they may try again,"
        " and SHALL name the minutes left."
    ),
}
STEP = "- **THEN** the member is told when they may try again"
STEP_CHANGED = "- **THEN** the member is told in minutes when they may try again"
ADDED_SCENARIO = (
    "#### Scenario: A member stays locked out for the whole window\n\n"
    "`checkout-scn-4`\n\n"
    "- **GIVEN** a member who is locked out\n"
    "- **WHEN** the member signs in before the window has passed\n"
    "- **THEN** the member is still locked out\n\n"
)
SECOND_SCENARIO = (
    "\n#### Scenario: Two lockouts are two records\n\n"
    "`checkout-scn-5`\n\n"
    "- **GIVEN** a member who is locked out twice\n"
    "- **WHEN** the second lockout starts\n"
    "- **THEN** the audit log holds both lockouts\n"
)
# The lines that an edit removes and the lines it adds.
CODE_EDITS = {
    "checkout-req-1": (
        ["def count_failed_logins(window: int) -> int:", "    return window"],
        ["def count_failed_logins(window: int, floor: int = 0) -> int:", "    return max(window, floor)"],
    )
}
TEST_EDITS = {
    "checkout-req-2": (
        ['    assert lockout_message().startswith("Try again")'],
        ['    assert lockout_message().startswith("Try again later")'],
    )
}
TEST_LINES = {"checkout-req-1": ("def test_count_failed_logins() -> None:", "    assert count_failed_logins(3) == 3")}


class Asked(NamedTuple):
    """A request that the recording model received: its kind, the requirement its text is about, and the text."""

    kind: str  # "change", "implemented" or "tested"
    subject: str | None
    text: str


def classified(request):
    """Return what a request asks: the change question has an `answer` in its schema, a judge question says its kind."""
    text = request["messages"][0]["content"]
    if "answer" in request["output_config"]["format"]["schema"]["properties"]:
        kind = "change"
    else:
        kinds = re.findall(r"^Question: (implemented|tested)$", text, re.MULTILINE)
        assert len(kinds) == 1, f"a request that is no change question names one question, not {kinds}"
        kind = kinds[0]
    subjects = [req for req, marker in MARKERS.items() if marker in text]
    assert len(subjects) <= 1, f"a request holds the statements of {subjects}"
    return Asked(kind, subjects[0] if subjects else None, text)


@dataclass
class RecordingModel:
    """A fake `client.messages`: answers each request by its requirement and its kind, and keeps each one it gets."""

    change: dict[str, str] = field(default_factory=dict)  # the answer to each requirement's change question
    requests: list[Asked] = field(default_factory=list)

    def create(self, **request):
        asked = classified(request)
        self.requests.append(asked)
        if asked.kind != "change":
            return reply(json.dumps(SATISFIED))
        answer = self.change.get(asked.subject or "")
        assert answer, f"the scenario sets no answer to the change question about {asked.subject}"
        return reply(json.dumps({"answer": answer, "reasoning": "the scenario says so"}))


@pytest.fixture
def model(monkeypatch):
    """Return a recording model, and make `earnest check` in this process ask it."""
    messages = RecordingModel()
    monkeypatch.setattr(anthropic, "Anthropic", lambda: SimpleNamespace(messages=messages))
    monkeypatch.setenv("EARNEST_JUDGE", MODEL)
    return messages


@pytest.fixture
def runs():
    """Return the list that each check in this process adds its run to."""
    return []


def check_here(repo, model, runs, monkeypatch, capsys):
    """Run `earnest check` in this process, so that the model is the fake; add its run, and the questions it asked."""
    monkeypatch.chdir(repo)
    before = len(model.requests)
    code = cli.main(["check"])
    output = capsys.readouterr()
    run = SimpleNamespace(returncode=code, stdout=output.out, stderr=output.err, asked=model.requests[before:])
    runs.append(run)
    return run


def first_check(repo, model, runs, monkeypatch, capsys):
    """Run the first check of a scenario, and see that it asked the model every judge question."""
    run = check_here(repo, model, runs, monkeypatch, capsys)
    assert run.returncode != 2, run.stderr  # the run happened: a tool that cannot run exits 2
    assert pairs(run.asked) == FULL, "the first check did not ask the model each judge question"
    return run


def pairs(asked):
    """Return the requirement and the kind of each question, sorted."""
    return sorted((each.subject or "", each.kind) for each in asked)


def finding(run, rule):
    found = [result for result in results(run) if result["ruleId"] == rule]
    assert len(found) == 1, f"{len(found)} {rule} findings in the SARIF log, not 1: {run.stderr}"
    return found[0]


def observations(run):
    return sarif_run(run.stdout)["properties"].get("observations", [])


def verdicts(run, req):
    return [observation for observation in observations(run) if observation["subject"] == req]


def cell(observation, column):
    return location_cell(observation["location"]) if column == "location" else observation[column]


def same_rows(found, datatable):
    """Assert the observations are the table's rows, in order, compared on the table's columns."""
    table = rows(datatable)
    columns = list(table[0])
    actual = [tuple(cell(observation, column) for column in columns) for observation in found]
    assert actual == [tuple(row[column] for column in columns) for row in table]


def section(spec, req):
    """Return the statement of a requirement in the text of a spec, and the steps of its scenarios."""
    block = spec.split(f"`{req}`\n", 1)[1].split("\n### ", 1)[0]
    statement = block.split("\n#### ", 1)[0].strip()
    return statement, [line for line in block.splitlines() if line.startswith("- **")]


def replaced(repo, path, old, new):
    """Write the file at path with its one `old` replaced by `new`."""
    text = read(repo, path)
    assert text.count(old) == 1, f"{path} holds {text.count(old)} times {old!r}"
    write(repo, path, text.replace(old, new))


def edited(repo, path, removed, added):
    """Replace the removed lines of a file with the added ones; return both, as the diff of the edit shows them."""
    replaced(repo, path, "\n".join(removed), "\n".join(added))
    return removed, added


def holds_diff(asked, edit):
    """Assert the question shows each removed line with a `-` and each added line with a `+`, as a unified diff does."""
    removed, added = edit
    assert all(f"\n-{line}\n" in asked.text for line in removed), asked.text
    assert all(f"\n+{line}\n" in asked.text for line in added), asked.text


# Background and the steps that change the repository.


@given(
    parsers.parse('the repo maintainer\'s "{name}" repository, with overrides'),
    target_fixture="repo",
)
def maintainer_repository(fixture_repo, name):
    return lay_over(fixture_repo(name), name, "override")


@given(parsers.parse('the repo maintainer\'s "{name}" repository'), target_fixture="repo")
def plain_repository(fixture_repo, name):
    return fixture_repo(name)


@given(
    parsers.parse(
        'the repo maintainer\'s "{name}" repository,'
        " with a requirement that has no SHALL statement and a test too weak for its code"
    ),
    target_fixture="repo",
)
def no_statement_and_weak_test(fixture_repo, name):
    repo = lay_over(fixture_repo(name), name, "evidence")
    replaced(repo, REQUIREMENTS, "The system SHALL lock a member out", "The system locks a member out")
    return repo


@given(parsers.parse('the judge is the stub model with the canned evidence verdicts of "{name}"'))
def stub_judge_evidence(monkeypatch, name):
    monkeypatch.setenv("EARNEST_JUDGE", f"stub:{verdicts_file(name, 'evidence-verdicts.json')}")


@given("no EARNEST_JUDGE is set")
def no_model(monkeypatch):
    monkeypatch.delenv("EARNEST_JUDGE", raising=False)


@given(
    "the repo maintainer has written a requirement with a statement of two sentences, and an override below it",
    target_fixture="repo",
)
def requirement_of_two_sentences(files_repo):
    return files_repo(
        {
            "openspec/specs/lockout/spec.md": TWO_SENTENCES,
            "src/lockout.py": "def lock() -> None:\n    return None\n",
            "tests/test_lockout.py": "from src.lockout import lock\n\n# [utest->shop-req-1]\ndef test_lock() -> None:\n    assert lock() is None\n",
        }
    )


@given('the code of "checkout-req-2" has changed since its override')
def overridden_code_changed(repo):
    code = read(repo, CODE)
    assert "Try again later." in code
    write(repo, CODE, code.replace("Try again later.", "Try again shortly."))


@given("lines have been added above the code that the overrides are about")
def lines_added_above(repo):
    docstring, rest = read(repo, CODE).split("\n", 1)
    write(repo, CODE, f"{docstring}\n\n# Account lockout and audit helpers.\n{rest}")


@given(
    parsers.parse('the coding agent has run earnest check, and the judge finds the test of "{req}" not satisfied'),
    target_fixture="printed",
)
def judge_finds_test_not_satisfied(repo, req):
    text = finding(run_earnest(repo, "check"), "earnest/judge-not-satisfied")["message"]["text"]
    assert f"`{req}` tested" in text
    (fingerprint,) = re.findall(r"\b[0-9a-f]{12}\b", text)
    return req, fingerprint


@given("the repo maintainer has written an override with the fingerprint from that finding")
def override_written_with_printed_fingerprint(repo, printed):
    req, fingerprint = printed
    lines = read(repo, REQUIREMENTS).split("\n")
    above = next(number for number, line in enumerate(lines, 1) if line.startswith(f"Override: {req} "))
    lines.insert(above, f"Override: {req} tested at {fingerprint}, the gateway's own tests reach the fifth login.")
    write(repo, REQUIREMENTS, "\n".join(lines))


@given(parsers.parse('"{req}" has a second scenario'))
def second_scenario(repo, req):
    assert req == "checkout-req-3"  # the last requirement of the spec, so that the scenario goes at its end
    write(repo, REQUIREMENTS, read(repo, REQUIREMENTS) + SECOND_SCENARIO)


@given("the coding agent has run earnest check, with a model that records each question")
def agent_has_run_check(repo, model, runs, monkeypatch, capsys):
    first_check(repo, model, runs, monkeypatch, capsys)


@given(
    "the specs are committed in a Git repository, and the coding agent has run earnest check,"
    " with a model that records each question"
)
def specs_committed_and_checked(repo, model, runs, monkeypatch, capsys):
    commit_all(repo)
    first_check(repo, model, runs, monkeypatch, capsys)


@given(
    parsers.parse(
        'the record holds the verdicts of "{first}" with no commit'
        ' and of "{second}" with a commit that the Git repository does not hold'
    )
)
def record_without_the_old_text(repo, first, second):
    data = record(repo)
    entries = data["judge"]["requirements"]
    entries[first]["commit"] = None
    entries[second]["commit"] = "0" * 40  # a well-formed commit id that the repository does not hold
    write(repo, ".earnest/assessment.json", json.dumps(data, indent=2))


@given(parsers.parse('the repo maintainer has reworded the statement of "{req}" and kept what it demands'))
def statement_reworded(repo, req):
    replaced(repo, REQUIREMENTS, section(read(repo, REQUIREMENTS), req)[0], REWORDED[req])


@given(parsers.parse('the repo maintainer has changed what the statement of "{req}" demands'))
def statement_changed(repo, req):
    replaced(repo, REQUIREMENTS, section(read(repo, REQUIREMENTS), req)[0], CHANGED[req])


@given(parsers.parse('the repo maintainer has added a scenario under "{req}"'))
def scenario_added(repo, req):
    assert req == "checkout-req-1"
    replaced(repo, REQUIREMENTS, "### Requirement: Lockout notice", f"{ADDED_SCENARIO}### Requirement: Lockout notice")


@given(parsers.parse('the repo maintainer has changed a step of a scenario under "{req}"'))
def step_changed(repo, req):
    assert req == "checkout-req-2"
    replaced(repo, REQUIREMENTS, STEP, STEP_CHANGED)


@given(parsers.parse('the repo maintainer has removed the second scenario under "{req}"'))
def scenario_removed(repo, req):
    assert req == "checkout-req-3"
    replaced(repo, REQUIREMENTS, SECOND_SCENARIO, "")


@given("the repo maintainer has kept all three statements")
def statements_kept(repo):
    old, new = git(repo, "show", f"HEAD:{REQUIREMENTS}"), read(repo, REQUIREMENTS)
    assert all(section(new, req)[0] == section(old, req)[0] for req in MARKERS)


@given(parsers.parse('the model answers the change question for "{req}" with "{answer}"'))
def model_answers_change(model, req, answer):
    model.change[req] = answer


@given(parsers.parse('the coding agent has since edited the test of "{req}"'), target_fixture="edit")
def agent_edits_test(repo, req):
    return edited(repo, TESTS, *TEST_EDITS[req])


@given(parsers.parse('the coding agent has since changed two lines in the code of "{req}"'), target_fixture="edit")
def code_edited(repo, req):
    return edited(repo, CODE, *CODE_EDITS[req])


# The checks.


@when("the coding agent runs earnest check, with a model that records each question", target_fixture="run")
def agent_runs_check_with_recording_model(repo, model, runs, monkeypatch, capsys):
    return check_here(repo, model, runs, monkeypatch, capsys)


@when("the coding agent runs earnest check again", target_fixture="run")
def agent_runs_check_again(repo, model, runs, monkeypatch, capsys):
    return check_here(repo, model, runs, monkeypatch, capsys)


@when("the CI pipeline runs earnest check", target_fixture="run")
def pipeline_runs_check(repo):
    return run_earnest(repo, "check")


# What the log, the record and the questions hold.


@then("the check writes no SARIF log")
def writes_no_log(run):
    assert run.stdout == ""


@then("stderr says to set EARNEST_JUDGE")
def says_to_set_the_model(run):
    assert "set EARNEST_JUDGE" in run.stderr


@then("every question holds both sentences of the statement")
def questions_hold_the_statement(run):
    assert len(run.asked) == 2  # the override's fingerprint is wrong, so its question is asked again with the other
    assert all(f"{SENTENCES[0]}\n{SENTENCES[1]}" in question.text for question in run.asked)


@then("no question holds the override")
def questions_leave_out_the_override(run):
    assert not [each for each in run.asked if "Override:" in each.text or OVERRIDE_REASON in each.text]


@then("the list of questions that the model has received is the same as after the first run")
def questions_are_the_same(model, runs):
    assert runs[0].asked
    assert model.requests == runs[0].asked


@then("the questions that the model receives in that run are exactly these:")
def questions_are(run, datatable):
    assert pairs(run.asked) == sorted((row["subject"], row["kind"]) for row in rows(datatable))


@then(
    parsers.parse(
        'the questions that the model receives in that run are exactly the judge\'s questions for "{req}",'
        " with the diff of the edited test"
    )
)
def questions_are_the_judges_with_the_test_diff(run, req, edit):
    assert pairs(run.asked) == [(req, kind) for kind in QUESTIONS]
    for asked in run.asked:
        holds_diff(asked, edit)


@then("each change question holds the old statement and scenario steps from Git and the new ones from the work tree")
def change_questions_hold_both_texts(repo, run):
    old, new = git(repo, "show", f"HEAD:{REQUIREMENTS}"), read(repo, REQUIREMENTS)
    changes = [each for each in run.asked if each.kind == "change"]
    assert changes
    for asked in changes:
        for spec in (old, new):
            statement, steps = section(spec, asked.subject)
            assert statement in asked.text
            assert all(step in asked.text for step in steps)
        assert not [word for word in CODE_WORDS if word in asked.text]  # it sends the two texts and nothing else


@then(parsers.parse('the judge\'s questions for "{req}" hold its statement as it is now'))
def judge_questions_hold_the_statement(repo, run, req):
    statement = section(read(repo, REQUIREMENTS), req)[0]
    judged = [each for each in run.asked if each.subject == req and each.kind in QUESTIONS]
    assert len(judged) == len(QUESTIONS)
    assert all(statement in each.text for each in judged)


@then(parsers.parse('the SARIF log gives "{req}" its saved verdicts'))
def log_gives_the_saved_verdicts(run, runs, req):
    saved = verdicts(runs[0], req)
    assert saved, f"the first check gave {req} no verdict"
    assert verdicts(run, req) == saved


@then("the judge asks both questions again for each requirement whose tests load the changed function definition")
def shared_definition_rejudged(run, edit):
    assert pairs(run.asked) == FULL
    removed, added = edit
    for asked in run.asked:
        holds_diff(asked, ([removed[0]], [added[0]]))


@then(
    parsers.parse(
        'the questions that the model receives about the code of "{req}"'
        " hold its current statement and a diff of the two changed lines"
    )
)
def questions_hold_the_code_diff(repo, run, req, edit):
    questions = [asked for asked in run.asked if asked.subject == req]
    assert pairs(questions) == [(req, kind) for kind in QUESTIONS]
    statement = section(read(repo, REQUIREMENTS), req)[0]
    for asked in questions:
        assert statement in asked.text
        holds_diff(asked, edit)


@then(parsers.parse('the assessment record then holds the new text of the code region of "{req}"'))
def record_holds_the_new_code(repo, req, edit):
    regions = record(repo)["judge"]["requirements"][req]["regions"]
    assert any(region["type"] == "impl" and "\n".join(edit[1]) in region["text"] for region in regions)


def asked_in_full(run, req, kind, edit):
    """Assert the one `kind` question about req holds its new statement, and the code and tests as they are now."""
    found = [each for each in run.asked if (each.subject, each.kind) == (req, kind)]
    assert len(found) == 1, f"the model got {len(found)} {kind} questions about {req}"
    removed, added = edit
    assert CHANGED[req] in found[0].text
    assert all(line in found[0].text for line in [*added, *TEST_LINES[req]])
    assert not [line for line in removed if f"\n-{line}\n" in found[0].text], "the code came as a diff"


@then(
    parsers.parse(
        'the model receives the implemented question for "{req}"'
        " with the new statement and the full current code region"
    )
)
def implemented_question_in_full(run, req, edit):
    asked_in_full(run, req, "implemented", edit)


@then(
    parsers.parse(
        'it receives the tested question for "{req}" with the new statement and the full current test regions'
    )
)
def question_tested_in_full(run, req, edit):
    asked_in_full(run, req, "tested", edit)


@then(parsers.parse('the earnest/no-statement finding is at "{path}" line {line:d}'))
def no_statement_at(run, path, line):
    assert located(finding(run, "earnest/no-statement")) == (path, line)


@then(parsers.parse('the earnest/no-statement finding says that "{req}" has no statement with SHALL or MUST'))
def no_statement_says(run, req):
    text = finding(run, "earnest/no-statement")["message"]["text"]
    assert text.startswith(f"`{req}` (")  # the heading stands beside the ID
    assert ") has no statement with SHALL or MUST" in text


@then(parsers.parse('the SARIF log holds no observation of record for "{req}"'))
def no_observation_for(run, req):
    assert req not in {observation["subject"] for observation in observations(run)}


@then(parsers.parse('the SARIF log holds an observation of record for "{req}"'))
def observation_for(run, req):  # with it, "no observation for the other" shows that the judge ran
    assert req in {observation["subject"] for observation in observations(run)}


@then("the earnest/judge-not-satisfied finding carries this observation:")
def not_satisfied_carries(run, datatable):
    expected = {row["field"]: row["value"] for row in rows(datatable)}
    (observation,) = finding(run, "earnest/judge-not-satisfied")["properties"]["observations"]
    assert {column: cell(observation, column) for column in expected} == expected


@then("the summary lists the finding with its reasoning")
def summary_lists_reasoning(run):
    (observation,) = finding(run, "earnest/judge-not-satisfied")["properties"]["observations"]
    lines = [line for line in run.stderr.splitlines() if "earnest/judge-not-satisfied" in line]
    assert len(lines) == 1, run.stderr
    assert observation["reasoning"] in lines[0]


@then(parsers.parse("the SARIF log gives the judged percentage as {percent:d}"))
def judged_percentage(run, percent):
    assert sarif_run(run.stdout)["properties"]["percentages"]["judged"] == percent


@then("the SARIF log holds exactly these observations of record:")
def exact_observations(run, datatable):
    same_rows(observations(run), datatable)


@then(parsers.parse('the observation of record for "{req}" "{question}" gives the reasoning "{reasoning}"'))
def observation_reasoning(run, req, question, reasoning):
    (observation,) = [each for each in observations(run) if (each["subject"], each["question"]) == (req, question)]
    assert observation["reasoning"] == reasoning


@then("the record holds exactly these verdicts of the judge:")
def record_holds(repo, datatable):
    entries = record(repo)["judge"]["requirements"].items()
    actual = sorted((req, question) for req, entry in entries for question in entry["verdicts"])
    assert actual == sorted((row["subject"], row["question"]) for row in rows(datatable))


@then(parsers.parse('the earnest/override-drift finding names "{req}" and the current fingerprint "{fingerprint}"'))
def drift_names(run, req, fingerprint):
    text = finding(run, "earnest/override-drift")["message"]["text"]
    assert req in text
    assert fingerprint in text


@then("the earnest/override-drift finding carries these observations:")
def drift_carries(run, datatable):
    same_rows(finding(run, "earnest/override-drift")["properties"]["observations"], datatable)
