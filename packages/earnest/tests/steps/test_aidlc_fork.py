"""Steps of the aidlc_fork feature: the fork's earnest sensor and approve transition, driven from this repository."""

import json

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from tests.conftest import commit_on_main
from tests.fork import Fork, compile_graph, fork_checkout, gate_approvals, human_turn, run_fork
from tests.sarif import RECORD, header, record


scenarios("aidlc_fork.feature")


@pytest.fixture(scope="session")
def fork(tmp_path_factory) -> Fork:
    root, bun = fork_checkout()
    return compile_graph(root, bun, tmp_path_factory.mktemp("fork-graph"))


@given("a local AI-DLC fork checkout with Bun")
def checkout(fork):
    assert fork.graph.is_file()


@given(
    parsers.parse('the repo maintainer\'s "seeded-change" repository with "code-generation" at its gate'),
    target_fixture="repo",
)
def solo_gate(fixture_repo):
    return commit_on_main(fixture_repo("seeded-change"), "seeded-change", "fork")


@given(
    parsers.parse(
        'the repo maintainer\'s "seeded-change" units variant with the functional design of "u2-notice" at its gate'
    ),
    target_fixture="repo",
)
def units_gate(units_repo):
    return commit_on_main(units_repo(), "seeded-change", "fork-units")


@when(parsers.parse('AI-DLC fires the earnest sensor for "{slug}" on "{path}"'), target_fixture="sensor")
def fire(repo, fork, slug, path):
    return run_fork(repo, fork, "engine", "sensor-earnest", "--stage", slug, "--output-path", str(repo / RECORD / path))


@then(parsers.parse("the sensor prints pass {verdict} with findings count {count:d}"))
def sensor_prints(sensor, verdict, count):
    assert sensor.stdout.strip(), sensor.stderr  # a fork without the sensor prints nothing; show why
    out = json.loads(sensor.stdout)  # 01 lets the output carry more keys; the contract fixes these two
    assert (out["pass"], out["findings_count"]) == (verdict == "true", count), sensor.stderr


@then("the sensor exits zero")
def sensor_exits_zero(sensor):
    assert sensor.returncode == 0, sensor.stderr


@then(parsers.parse('the record holds a run header for "{stage}"'))
def per_unit_header(repo, stage):
    runs = record(repo)["runs"]
    assert f"{RECORD}/{stage}" in runs, sorted(runs)


def _state(repo, fork, verb, slug, unit, *tail):
    """Run one direct state transition of the fork for a stage, of one unit when `unit` is set."""
    done = run_fork(repo, fork, "engine", "state", verb, slug, *(("--unit", unit) if unit else ()), *tail, direct=True)
    assert done.returncode == 0, done.stderr


@when(parsers.parse('AI-DLC opens the gate of "{slug}"'))
def open_gate(repo, fork, slug):
    _state(repo, fork, "gate-start", slug, None)


@when(parsers.parse('AI-DLC opens the gate of unit "{unit}" for "{slug}"'))
def open_unit_gate(repo, fork, slug, unit):
    _state(repo, fork, "gate-start", slug, unit)


@when(parsers.parse('the repo maintainer approves "{slug}" at the fork\'s gate'))
def approve(repo, fork, slug):
    human_turn(repo)
    _state(repo, fork, "approve", slug, None, "--user-input", "Approve")


@when(parsers.parse('the repo maintainer approves for unit "{unit}" the stage "{slug}" at the fork\'s gate'))
def approve_unit(repo, fork, slug, unit):
    human_turn(repo)
    _state(repo, fork, "approve", slug, unit, "--user-input", "Approve")


def _approval(repo, slug, stage, by, unit=None):
    run = header(repo, stage)
    (row,) = [event for event in gate_approvals(repo) if event.fields.get("Stage") == slug]
    assert row.fields.get("Unit") == unit, row.fields
    assert row.fields["Assessment Hash"] == run["hash"], row.fields
    assert row.fields["Items"].split(", ") == run["items"], row.fields
    assert row.fields["Approved By"] == by, row.fields


@then(
    parsers.parse(
        'the fork\'s audit holds one approval of "{slug}" with the hash and items of the run header '
        'for "{stage}", approved by "{by}"'
    )
)
def approval_row(repo, slug, stage, by):
    _approval(repo, slug, stage, by)


@then(
    parsers.parse(
        'the fork\'s audit holds one approval for unit "{unit}" of "{slug}" with the hash and items '
        'of the run header for "{stage}", approved by "{by}"'
    )
)
def unit_approval_row(repo, slug, unit, stage, by):
    _approval(repo, slug, stage, by, unit)
