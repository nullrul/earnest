"""Preview one OpenSpec change through the real lint and check commands, then compare with archive."""

import json
import re
from shutil import copytree, ignore_patterns

from pytest_bdd import given, scenarios, then, when

from earnest import adapters, cli, specs
from earnest.index import build_index
from tests.bdd_support import pair
from tests.integration.test_openspec_cli import ask, cli_view
from tests.open_changes_support import (
    MAIN,
    delta,
    finished,
    invoke,
    item,
    main,
    offline,
    rename_section,
    section,
    snapshot_files,
    tasks,
)
from tests.sarif import located, read, write


scenarios("open_changes.feature")

OPEN = "- [ ] Link the tests\n"
DONE = "- [x] Link the tests\n"
ARCHIVED = "archive/2026-01-01-old"
CHANGE = "revise-orders"
REVISED = "The counter SHALL return 1 for an accepted order."


def _line(text, marker):
    return text.splitlines().index(marker) + 1


def _quiet(run, *, measurements=0):
    assert run.measurements == measurements, run.err
    assert run.judgements == run.mutations == 0
    assert not run.questions
    assert not run.observations
    assert run.before == run.after
    if run.run:
        assert run.run["invocations"][0]["properties"]["layers"] == ["trace"]


def _both(root, capsys, name=None):
    args = ("--change", name) if name else ()
    lint = invoke(root, capsys, "lint", *args)
    _quiet(lint)
    return lint, invoke(root, capsys, "check", *args)


def _row(n, heading=None, *, unit=True, cases=(), paired=True):
    cases = cases or (n,)
    tests = [{"kind": "utest", "path": f"tests/test_{n}.py", "line": 3}] if unit else []
    if paired:
        tests.extend(
            {"kind": "bdd", "scenarioId": f"shop-scn-{scn}", "path": f"tests/shop_scn_{scn}.feature", "line": 3}
            for scn in cases
        )
    return {
        "id": f"shop-req-{n}",
        "heading": heading or f"Count {n}",
        "scenarioIds": [f"shop-scn-{scn}" for scn in cases],
        "tests": tests,
    }


def _selected(runs, name, *expected):
    for run in runs:
        assert run.props.get("scope") == f"change:{name}", run.err
        assert run.props["requirements"] == list(expected)
        assert set(run.levels) == {row["id"] for row in expected}
        assert run.err.splitlines()[0].endswith(f"requirements: {len(expected)}")


def _findings(run, code, *expected):
    assert run.code == code, run.err
    actual = []
    for result in run.results:
        (obs,) = result["properties"]["observations"]
        assert obs["method"] == "trace"
        assert obs["location"] == result["locations"][0]["physicalLocation"]
        actual.append((result["ruleId"], result["level"], obs["subject"], *located(result)))
    assert sorted(actual) == sorted(
        (f"earnest/{rule}", "note" if rule == "pending" else "error", subject, path, line)
        for rule, subject, path, line in expected
    ), run.err
    pending = sum(rule == "pending" for rule, *_ in expected)
    assert run.props.get("pending", 0) == pending
    if pending:
        assert f"pending: {pending}" in run.err
    assert f"findings: {len(expected)}, errors: {len(expected) - pending}" in run.err


def _passed(run, *numbers, reused=False):
    """Count real questions independently of reported observations and require measured evidence."""
    assert run.code == 0, run.err
    assert run.measurements == run.judgements == run.mutations == 1
    assert run.levels == {f"shop-req-{n}": "evidenced" for n in numbers}
    pairs = sorted((req, kind) for req in run.levels for kind in ("implemented", "tested"))
    assert sorted((q.subject, q.kind) for q in run.questions) == ([] if reused else pairs)
    for question in run.questions:
        assert not question.diffs
        assert not question.gone
        assert {region.path for region in question.tagged["implemented"]} == {"src/pkg/value.py"}
        number = question.subject.rsplit("-", 1)[1]
        assert {region.path for region in question.tagged["tested"]} == {f"tests/test_{number}.py"}
    assert sorted((obs["subject"], obs["question"]) for obs in run.observations) == pairs
    assert all(obs["result"] == "satisfied" and obs["author"] == "judge" for obs in run.observations)
    assert run.after is not None


def _clean(runs, name, *rows):
    _selected(runs, name, *rows)
    for run in runs:
        _findings(run, 0)
    _passed(runs[1], *(row["id"].rsplit("-", 1)[1] for row in rows))


def _steps(block):
    return tuple(line for line in block.splitlines() if line.startswith("- **"))


@given("the repo maintainer has tested main specs, two proposals and an archive")
def main_with_proposals(tmp_path):
    offline(tmp_path, 1)
    write(tmp_path, MAIN, main(item(1)))
    for n, name in enumerate(("chosen", "other", ARCHIVED), 2):
        write(tmp_path, delta(name), section("ADDED", item(n)))
        write(tmp_path, tasks(name), DONE)


@when("the coding agent runs both commands by default and with one proposal", target_fixture="reports")
def default_and_selected(tmp_path, capsys):
    return _both(tmp_path, capsys), _both(tmp_path, capsys, "chosen")


@then("only the chosen addition joins main and it lacks both unit and BDD links")
def only_one_proposal(tmp_path, reports):
    default, selected = reports
    for run in default:
        _findings(run, 0)
        assert set(run.levels) == {"shop-req-1"}
    _passed(default[1], 1)
    _selected(selected, "chosen", _row(1), _row(2, unit=False, paired=False))
    path = delta("chosen")
    text = read(tmp_path, path)
    for run in selected:
        _findings(
            run,
            1,
            ("gap", "shop-req-2", path, _line(text, "### Requirement: Count 2")),
            ("gap", "shop-scn-2", path, _line(text, "#### Scenario: Count 2 works")),
        )
        assert run.levels == {"shop-req-1": "traced", "shop-req-2": "untraced"}
    _quiet(selected[1], measurements=1)
    assert selected[1].before == default[1].after


@given("the coding agent has a tested addition in first and no main specs")
def addition_only(tmp_path):
    offline(tmp_path, 1)
    write(tmp_path, delta("first"), section("ADDED", item(1)))
    assert not (tmp_path / "openspec/specs").exists()


@when("the coding agent runs lint and check with --change first", target_fixture="runs")
def preview_first(tmp_path, capsys):
    return _both(tmp_path, capsys, "first")


@then("both pass with the new IDs and test locations without creating main specs")
def addition_checked(tmp_path, runs):
    _clean(runs, "first", _row(1))
    saved = json.loads(runs[1].after)
    assert saved["judge"]["requirements"] == {}
    entries = saved["changeScopes"]["change:first"]["judge"]["requirements"]
    assert set(entries) == {"shop-req-1"}
    assert entries["shop-req-1"]["scenario_ids"] == ["shop-scn-1"]
    assert not (tmp_path / "openspec/specs").exists()


@given("the CI pipeline has passing main specs and open and archived changes")
def valid_main(tmp_path):
    offline(tmp_path, 1)
    write(tmp_path, MAIN, main(item(1)))
    for name in ("active", ARCHIVED):
        write(tmp_path, delta(name), section("MODIFIED", item(1, statement=REVISED)))


@when("both commands receive blank, unknown, path, archived or repeated selections", target_fixture="rejected")
def bad_options(tmp_path, capsys):
    options = [("--change", name) for name in ("", "unknown", "./active", "archive", "2026-01-01-old", ARCHIVED)]
    options.append(("--change", "active", "--change", "active"))
    return [(args, invoke(tmp_path, capsys, command, *args)) for args in options for command in ("lint", "check")]


def _unavailable(run, diagnostic):
    assert run.code == 2, run.err
    assert not run.out
    assert diagnostic in run.err
    assert "unrecognized arguments" not in run.err
    _quiet(run)


@then("both reject each bad selection by name or option before judgement")
def selectors_explained(rejected):
    for args, run in rejected:
        _unavailable(run, "--change" if len(args) > 2 else args[1] or "change")


@given("the coding agent has missing, example-only and unreadable deltas")
def unusable_changes(tmp_path):
    for name in ("proposal", "example", "unreadable"):
        root = tmp_path / name
        offline(root, 1)
        write(root, MAIN, main(item(1)))
        write(root, f"openspec/changes/{name}/proposal.md", "# Update orders\n")
    write(tmp_path / "example", delta("example"), f"```md\n{section('ADDED', item(2))}\n```\n")
    broken = tmp_path / "unreadable" / delta("unreadable")
    broken.parent.mkdir(parents=True)
    broken.symlink_to("missing.md")


@when("both commands compare these selections with a valid final removal", target_fixture="selections")
def remove_last(tmp_path, capsys):
    failures = {name: _both(tmp_path / name, capsys, name) for name in ("proposal", "example", "unreadable")}
    root = tmp_path / "last"
    offline(root)
    write(root, MAIN, main(item(1)))
    write(root, delta("last"), section("REMOVED", "### Requirement: Count 1"))
    return failures, _both(root, capsys, "last")


@then("both reject the bad inputs and report zero after removal without completion")
def empty_selection(selections):
    failures, empty = selections
    for name, runs in failures.items():
        for run in runs:
            _unavailable(run, name)
    _selected(empty, "last")
    for run, code in zip(empty, (0, 2), strict=True):
        _findings(run, code)
        _quiet(run)
        assert run.levels == {}


@given("the repo maintainer has matching headings in two nested capabilities")
def nested_capabilities(tmp_path):
    matches = {1: "Placed works", 4: "Count 4 works", 5: "Count 5 works", 6: "Placed works"}
    offline(tmp_path, 1, 4, 5, 6, matches=matches)
    write(tmp_path, "openspec/specs/east/orders/spec.md", main(item(1, "Placed"), item(2), item(3)))
    write(tmp_path, "openspec/specs/west/orders/spec.md", main(item(6, "Placed")))


@when("both commands preview a rename, two removals, a revision and two additions", target_fixture="nested")
def preview_nested(tmp_path, capsys):
    edited = item(1, "Accepted", title="Placed works", statement=REVISED).replace("one order", "one accepted order")
    text = (
        section("MODIFIED", edited)
        + section("ADDED", item(4))
        + section("REMOVED", "### Requirement: Count 2", "* `### Requirement: Count 3`")
        + rename_section("Placed", "Accepted")
        + section("ADDED", item(5))
    )
    write(tmp_path, delta("nested", "east/orders"), text)
    before = snapshot_files(tmp_path, "openspec")
    return before, edited, _both(tmp_path, capsys, "nested")


@then("only the targeted capability changes and the judge sees the revised steps")
def revised_only(tmp_path, nested):
    before, edited, runs = nested
    _clean(runs, "nested", _row(1, "Accepted"), _row(4), _row(5), _row(6, "Placed"))
    assert before == snapshot_files(tmp_path, "openspec")
    assert _steps(edited) != _steps(item(6))
    for question in runs[1].questions:
        n = question.subject.rsplit("-", 1)[1]
        assert question.item.scenario_ids == (f"shop-scn-{n}",)
        assert question.item.statement == (REVISED if n == "1" else "The counter SHALL return 1.")
        assert question.item.steps == (_steps(edited if n == "1" else item(n)),)


@given("the repo maintainer has a finished change missing one unit test")
def finished_change(tmp_path):
    finished(tmp_path)
    assert not (tmp_path / ".earnest/assessment.json").exists()


@when("the coding agent runs both commands before and after OpenSpec archive", target_fixture="archive")
def archive_and_repeat(tmp_path, capsys):
    before = snapshot_files(tmp_path, "src", "tests")
    added = _line(read(tmp_path, delta(CHANGE)), "### Requirement: Receipt")
    preview = _both(tmp_path, capsys, CHANGE)
    assert ask(tmp_path, "validate", "--all", "--strict")["summary"]["totals"] == {"items": 2, "passed": 2, "failed": 0}
    result = ask(tmp_path, "archive", CHANGE, "--yes")["archive"]
    assert result["specsUpdated"] is True
    assert result["totals"] == {"renamed": 1, "removed": 1, "modified": 1, "added": 1}
    assert not result.get("warnings")
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}-revise-orders", result["archivedAs"])
    assert (tmp_path / delta("archive/" + result["archivedAs"])).is_file()
    assert not (tmp_path / delta(CHANGE)).exists()
    assert ask(tmp_path, "validate", "--all", "--strict")["summary"]["totals"] == {"items": 1, "passed": 1, "failed": 0}
    archived = _both(tmp_path, capsys)
    assert snapshot_files(tmp_path, "src", "tests") == before
    return preview, archived, added


@then("only the gap location moves to main and both commands still exit 1")
def archive_parity(tmp_path, archive):
    preview, archived, added = archive
    expected = [_row(1, "Accepted"), _row(3, "Default"), _row(4, "Receipt", unit=False)]
    _selected(preview, CHANGE, *expected)
    assert cli_view(tmp_path) == {
        "orders": [("Accepted", ["Placed works"]), ("Default", ["Default works"]), ("Receipt", ["Receipt works"])]
    }
    index = build_index(specs.read(tmp_path), adapters.scan(tmp_path))
    active = [entry for entry in index.items if entry.id.kind == "req"]
    assert active[0].statement == REVISED
    assert [{**row, "scenarioIds": list(row["scenarioIds"])} for row in cli._requirements(index)] == expected
    moved = _line(read(tmp_path, MAIN), "### Requirement: Receipt")
    for before, after in zip(preview, archived, strict=True):
        _findings(before, 1, ("gap", "shop-req-4", delta(CHANGE), added))
        _findings(after, 1, ("gap", "shop-req-4", MAIN, moved))
        assert before.results[0]["message"] == after.results[0]["message"]
        assert "utest" in before.results[0]["message"]["text"]
        assert (
            before.levels == after.levels == {"shop-req-1": "traced", "shop-req-3": "traced", "shop-req-4": "untraced"}
        )
        assert before.props["percentages"] == after.props["percentages"]
        assert before.err.replace(f"{delta(CHANGE)}:{added}:", f"{MAIN}:{moved}:") == after.err
    for run in (preview[1], archived[1]):
        _quiet(run, measurements=1)
        assert run.before is None


def _bad_edits(root, capsys, cases):
    rejected = []
    for name, (text, marker, subject) in cases.items():
        project = copytree(root / "original", root / name)
        write(project, delta(name), text)
        write(project, tasks(name), OPEN)
        line = len(text.splitlines()) - text.splitlines()[::-1].index(marker)
        rejected.append((_both(project, capsys, name), delta(name), line, subject))
    return rejected


def _located_errors(rejected, *, lost_id=False):
    for runs, path, line, subject in rejected:
        for run in runs:
            assert run.code == 1, run.err
            _quiet(run)
            assert set(run.levels.values()) <= {"untraced", "traced"}
            errors = [r for r in run.results if r["level"] == "error" and located(r) == (path, line)]
            assert errors, (path, line, run.err)
            if lost_id:
                assert any(subject in r["message"]["text"].lower() for r in errors), run.err
            else:
                assert any(
                    r["ruleId"] == "earnest/delta"
                    and r["properties"]["observations"][0]["subject"] == subject
                    and subject in r["message"]["text"]
                    for r in errors
                ), run.err


@given("the coding agent has targets differing from main only in case or spacing")
def one_main_heading(tmp_path):
    offline(tmp_path / "original", 1)
    write(tmp_path / "original", MAIN, main(item(1)))


@when("both commands preview each rename, removal and modification", target_fixture="rejected")
def near_misses(tmp_path, capsys):
    return _bad_edits(
        tmp_path,
        capsys,
        {
            "rename": (rename_section("count 1", "Accepted"), "- FROM: `### Requirement: count 1`", "count 1"),
            "remove": (section("REMOVED", "### Requirement: Count  1"), "### Requirement: Count  1", "Count  1"),
            "modify": (section("MODIFIED", item(1, "COUNT 1")), "### Requirement: COUNT 1", "COUNT 1"),
        },
    )


@then("both fail at the delta file and line naming the missing target")
def missing_targets(rejected):
    _located_errors(rejected)


@given("the repo maintainer has conflicting edits and split rename pairs")
def main_with_sibling(tmp_path):
    offline(tmp_path / "original", 1, 2)
    write(tmp_path / "original", MAIN, main(item(1), item(2)))


@when("both commands compare those edits with a case-only rename of the source", target_fixture="conflicts")
def conflicts_and_case_change(tmp_path, capsys):
    first = "### Requirement: Count 1"
    modified = section("MODIFIED", item(1, statement=REVISED))
    source = "- FROM: `### Requirement: Count 1`"
    split = section("RENAMED", source) + section("RENAMED", "- TO: `### Requirement: Accepted`")
    failures = _bad_edits(
        tmp_path,
        capsys,
        {
            "twice": (modified + modified, first, "Count 1"),
            "remove-modify": (section("REMOVED", first) + modified, first, "Count 1"),
            "old-heading": (rename_section("Count 1", "Accepted") + modified, first, "Count 1"),
            "split": (split, source, "Count 1"),
            "add-sibling": (section("ADDED", item(3, "COUNT 2")), "### Requirement: COUNT 2", "COUNT 2"),
            "rename-sibling": (rename_section("Count 1", "Count  2"), "- TO: `### Requirement: Count  2`", "Count  2"),
        },
    )
    root = tmp_path / "original"
    write(root, delta("case"), rename_section("Count 1", "COUNT 1"))
    return failures, _both(root, capsys, "case")


@then("both locate each conflict and accept the case change with its original ID")
def legitimate_case_change(conflicts):
    rejected, valid = conflicts
    _located_errors(rejected)
    _clean(valid, "case", _row(1, "COUNT 1"), _row(2))


@given("the coding agent has an unfinished edit that retains a scenario", target_fixture="revision")
def retained_scenario(tmp_path):
    offline(tmp_path / "original", 1)
    write(tmp_path / "original", MAIN, main(item(1)))
    return section("MODIFIED", item(1, statement=REVISED))


@when("both commands encounter missing or changed IDs or a bad scenario heading", target_fixture="rejected")
def damaged_ids(tmp_path, capsys, revision):
    cases = {}
    for kind, heading in (("req", "### Requirement: Count 1"), ("scn", "#### Scenario: Count 1 works")):
        old, new = f"shop-{kind}-1", f"`shop-{kind}-9`"
        cases[f"drop-{kind}"] = (revision.replace(f"`{old}`", ""), heading, old)
        cases[f"change-{kind}"] = (revision.replace(f"`{old}`", new), new, old)
    cases["malformed"] = (revision.replace("Scenario:", "Scenario"), "#### Scenario Count 1 works", "scenario")
    return _bad_edits(tmp_path, capsys, cases)


@then("both fail at each offending line and name any original ID to restore")
def restore_lost_ids(rejected):
    _located_errors(rejected, lost_id=True)


@given("the coding agent has two unrelated errors beside an unfinished change")
def unrelated_gaps(tmp_path):
    offline(tmp_path, 1, 4, matches={2: "Count 2 works", 3: "Count 3 works"})
    write(tmp_path, MAIN, main(item(1), item(2)))
    write(tmp_path, tasks("mixed"), OPEN)


@when("both commands preview a missing unit test and a removal with a stale unit tag", target_fixture="runs")
def preview_mixed(tmp_path, capsys):
    write(tmp_path, delta("mixed"), section("ADDED", item(3)) + section("REMOVED", "### Requirement: Count 1"))
    return _both(tmp_path, capsys, "mixed")


@then("both count two pending notes apart from the two errors and exit 1")
def mixed_findings(tmp_path, runs):
    _selected(runs, "mixed", _row(2, unit=False), _row(3, unit=False))
    for run in runs:
        _findings(
            run,
            1,
            ("pending", "shop-req-1", "tests/test_1.py", 3),
            (
                "pending",
                "shop-req-3",
                delta("mixed"),
                _line(read(tmp_path, delta("mixed")), "### Requirement: Count 3"),
            ),
            ("gap", "shop-req-2", MAIN, _line(read(tmp_path, MAIN), "### Requirement: Count 2")),
            ("orphaned", "shop-req-4", "tests/test_4.py", 3),
        )
    _quiet(runs[1], measurements=1)


@given("the repo maintainer has a paired addition missing its unit test and one unchecked task")
def unfinished(tmp_path):
    offline(tmp_path, 1, matches={1: "Count 1 works", 2: "Count 2 works"})
    write(tmp_path, MAIN, main(item(1)))
    write(tmp_path, delta("next"), section("ADDED", item(2)))
    write(tmp_path, tasks("next"), OPEN)


@when("the coding agent lints before and after the tick and with no active task", target_fixture="runs")
def task_states(tmp_path, capsys):
    def lint():
        return invoke(tmp_path, capsys, "lint", "--change", "next")

    runs = [lint()]
    write(tmp_path, tasks("next"), DONE)
    runs.append(lint())
    write(tmp_path, tasks("next"), "- Link the tests\n")
    runs.append(lint())
    (tmp_path / tasks("next")).rename(tmp_path / "previous-tasks.md")
    runs.append(lint())
    write(tmp_path, tasks("next"), f"```md\n{OPEN}```\n")
    runs.append(lint())
    write(tmp_path, tasks("next"), DONE)
    write(tmp_path, tasks("other"), OPEN)
    runs.append(lint())
    return runs


@then("only the first lint passes with a note and all others fail on the same gap")
def ordinary_gaps(runs):
    _selected(runs, "next", _row(1), _row(2, unit=False))
    for i, run in enumerate(runs):
        _quiet(run)
        _findings(run, int(i > 0), ("gap" if i else "pending", "shop-req-2", delta("next"), 3))
        assert run.levels["shop-req-2"] == "untraced"


@given(
    "the coding agent has a unit-tested addition with an unpaired scenario and an unchecked task", target_fixture="cold"
)
def unpaired_addition(tmp_path):
    root = tmp_path / "cold"
    offline(root, 1, matches={})
    write(root, delta("next"), section("ADDED", item(1)))
    write(root, tasks("next"), OPEN)
    return root


@given("a second copy has saved verdicts from a passing match in the same change", target_fixture="copies")
def saved_pair(tmp_path, capsys, cold):
    seed = copytree(cold, tmp_path / "paired")
    pair(seed, "shop-scn-1", "Count 1 works", imports="from pkg.value import value", assertion="assert value() == 1")
    initial = invoke(seed, capsys, "check", "--change", "next")
    repeat = invoke(seed, capsys, "check", "--change", "next")
    _selected((initial, repeat), "next", _row(1))
    _passed(initial, 1)
    _passed(repeat, 1, reused=True)
    assert initial.before is None
    assert initial.after == repeat.before
    assert initial.observations == repeat.observations
    warm = copytree(seed, tmp_path / "warm", ignore=ignore_patterns("shop_scn_1.feature", "test_shop_scn_1.py"))
    return (cold, None), (warm, repeat.after)


@when("the agent runs both commands on the unpaired addition in both copies", target_fixture="pending_bdd")
def preview_unpaired(copies, capsys):
    return [(root, saved, _both(root, capsys, "next")) for root, saved in copies]


def _unpaired_reports(reports, *, pending):
    path = delta("next")
    for root, saved, runs in reports:
        heading = _line(read(root, path), "#### Scenario: Count 1 works")
        _selected(runs, "next", _row(1, paired=False))
        for run, code in zip(runs, (0 if pending else 1, 1), strict=True):
            _findings(run, code, ("pending" if pending else "gap", "shop-scn-1", path, heading))
            assert run.levels == {"shop-req-1": "untraced"}
            assert run.before == run.after == saved


@then("both report one pending note at the scenario and leave the requirement untraced")
def pending_bdd_link(pending_bdd):
    _unpaired_reports(pending_bdd, pending=True)


@then("lint passes but check stops before judgement, reuse or mutation and preserves history")
def blocked_by_bdd(pending_bdd):
    for _, _, (_, check) in pending_bdd:
        _quiet(check, measurements=1)


@when("the agent ticks the last task and repeats both commands", target_fixture="required_bdd")
def tick_unpaired(copies, capsys):
    for root, _ in copies:
        write(root, tasks("next"), DONE)
    return preview_unpaired(copies, capsys)


@then("both fail at the same scenario heading without using or replacing saved verdicts")
def required_bdd_link(required_bdd):
    _unpaired_reports(required_bdd, pending=False)
    blocked_by_bdd(required_bdd)


@given("the repo maintainer has an unfinished modification removing a scenario but keeping its BDD tag")
def retired_scenario(tmp_path):
    offline(tmp_path, 1, matches={})
    second = item(2, title="Accepted order counts").split("#### Scenario: ")[1]
    write(tmp_path, MAIN, main(item(1) + "#### Scenario: " + second.replace("one order", "one accepted order")))
    write(tmp_path, delta("revise"), section("MODIFIED", item(1)))
    write(tmp_path, tasks("revise"), OPEN)
    # Distinct bodies make it possible to spot credit borrowed from the removed case.
    write(
        tmp_path,
        "src/pkg/value.py",
        "def value():\n    return 1\n\ndef current():\n    return 1\n\ndef retired():\n    return 1\n",
    )
    pair(
        tmp_path,
        "shop-scn-1",
        "Count 1 works",
        imports="from pkg.value import current",
        assertion="assert current() == 1",
    )
    pair(
        tmp_path,
        "shop-scn-2",
        "Accepted order counts",
        imports="from pkg.value import retired",
        assertion="assert retired() == 1",
    )


@when("the coding agent runs both commands on the modified requirement", target_fixture="removal")
def preview_removal(tmp_path, capsys):
    return _both(tmp_path, capsys, "revise")


@then("both pass with one pending note at the removed scenario's tag")
def pending_retired_tag(removal):
    _selected(removal, "revise", _row(1))
    for run in removal:
        _findings(run, 0, ("pending", "shop-scn-2", "tests/shop_scn_2.feature", 3))


@then("only the retained scenario contributes BDD evidence to the questions and saved regions")
def retained_evidence(removal):
    check = removal[1]
    _passed(check, 1)
    for question in check.questions:
        assert question.item.scenario_ids == ("shop-scn-1",)
        assert question.item.steps == (_steps(item(1)),)
        lines = {line for region in question.tagged["implemented"] for line in range(region.first, region.last + 1)}
        assert lines & {2, 5, 8} == {2, 5}
    saved = json.loads(check.after)["changeScopes"]["change:revise"]
    entry = saved["judge"]["requirements"]["shop-req-1"]
    assert entry["scenario_ids"] == ["shop-scn-1"]
    measured = [part for part in entry["regions"] if part["type"] == "impl"]
    assert {part["path"] for part in measured} == {"src/pkg/value.py"}
    saved_lines = {line for part in measured for line in range(part["first"], part["last"] + 1)}
    assert saved_lines & {2, 5, 8} == {2, 5}
    assert set(saved["evidence"]) == {"shop-req-1"}
    (claim,) = saved["evidence"]["shop-req-1"]["key"]["bdd"]
    assert claim["scenario"] == "shop-scn-1"
    assert claim["feature"] == "tests/shop_scn_1.feature"
    assert claim["node"] == "tests/test_shop_scn_1.py::test_shop_scn_1"
    assert claim["paths"] == ["tests/test_shop_scn_1.py"]


@when("the agent adds an unrelated BDD scenario with an unknown ID and repeats lint", target_fixture="mixed_tags")
def unrelated_tag(tmp_path, capsys):
    pair(tmp_path, "shop-scn-9", "Unrelated order")
    return invoke(tmp_path, capsys, "lint", "--change", "revise")


@then("lint fails with the unrelated error beside the pending note")
def unrelated_error(mixed_tags):
    _quiet(mixed_tags)
    _selected((mixed_tags,), "revise", _row(1))
    _findings(
        mixed_tags,
        1,
        ("pending", "shop-scn-2", "tests/shop_scn_2.feature", 3),
        ("orphaned", "shop-scn-9", "tests/shop_scn_9.feature", 3),
    )


@when("the agent ticks the last task and repeats lint", target_fixture="orphaned_tags")
def tick_last_removal(tmp_path, capsys):
    write(tmp_path, tasks("revise"), DONE)
    return invoke(tmp_path, capsys, "lint", "--change", "revise")


@then("both unmatched tags are errors at their own files and lines")
def orphaned_errors(orphaned_tags):
    _quiet(orphaned_tags)
    _selected((orphaned_tags,), "revise", _row(1))
    _findings(
        orphaned_tags,
        1,
        ("orphaned", "shop-scn-2", "tests/shop_scn_2.feature", 3),
        ("orphaned", "shop-scn-9", "tests/shop_scn_9.feature", 3),
    )


@given("the coding agent has a pending unit link beside a tested requirement", target_fixture="tagged")
def missing_link(tmp_path):
    offline(tmp_path, 1, 2)
    write(tmp_path, MAIN, main(item(1)))
    write(tmp_path, delta("next"), section("ADDED", item(2)))
    write(tmp_path, tasks("next"), OPEN)
    tagged = read(tmp_path, "tests/test_2.py")
    write(tmp_path, "tests/test_2.py", tagged.replace("[utest->shop-req-2]", "Unit test"))
    return tagged


@when("the coding agent checks the change with and without saved verdicts", target_fixture="checks")
def cold_and_warm_gap(tmp_path, capsys, tagged):
    def check():
        return invoke(tmp_path, capsys, "check", "--change", "next")

    path = "tests/test_2.py"
    untagged = read(tmp_path, path)
    cold = check()
    write(tmp_path, path, tagged)
    complete = check()
    write(tmp_path, path, untagged)
    return cold, complete, check()


@then("both checks fail on the link without verdicts, mutation or assessment edits")
def no_credit(checks):
    cold, complete, warm = checks
    assert cold.before is None
    _passed(complete, 1, 2)
    assert complete.after == warm.before
    _selected((cold, warm), "next", _row(1), _row(2, unit=False))
    for run in (cold, warm):
        _findings(run, 1, ("pending", "shop-req-2", delta("next"), 3))
        _quiet(run, measurements=1)
        assert run.levels == {"shop-req-1": "traced", "shop-req-2": "untraced"}


@given("the CI pipeline has identical tested edits in two changes and no history")
def identical_edits(tmp_path):
    offline(tmp_path, 1)
    write(tmp_path, MAIN, main(item(1)))
    for name in ("alpha", "beta"):
        write(tmp_path, delta(name), section("MODIFIED", item(1, statement=REVISED)))


@when("the pipeline checks the first change once and the second twice", target_fixture="checks")
def distinct_scopes(tmp_path, capsys):
    return [invoke(tmp_path, capsys, "check", "--change", name) for name in ("alpha", "beta", "beta")]


@then("all three measure passing tests and only the repeat reuses both verdicts")
def reuse_within_scope(checks):
    first, second, repeat = checks
    assert first.before is None
    assert first.after == second.before
    assert second.after == repeat.before
    _selected((first,), "alpha", _row(1))
    _selected((second, repeat), "beta", _row(1))
    for run in checks:
        _findings(run, 0)
        _passed(run, 1, reused=run is repeat)
        assert all(q.item.statement == REVISED and q.item.scenario_ids == ("shop-scn-1",) for q in run.questions)
    assert repeat.observations == second.observations
    saved = json.loads(repeat.after)["changeScopes"]
    assert set(saved) == {"change:alpha", "change:beta"}
    for scope, view in saved.items():
        assert view["judge"]["requirements"]["shop-req-1"]["scope"] == scope


@given("the coding agent kept only a removed requirement's unit tag beside a tested sibling")
def stale_tag(tmp_path):
    offline(tmp_path, 1, 2, matches={2: "Count 2 works"})
    write(tmp_path, MAIN, main(item(1), item(2)))
    write(tmp_path, delta("retire"), section("REMOVED", "### Requirement: Count 1"))
    write(tmp_path, tasks("retire"), OPEN)


@when("the coding agent runs lint and check on the unfinished removal", target_fixture="runs")
def unfinished_removal(tmp_path, capsys):
    return _both(tmp_path, capsys, "retire")


@then("both pass with one pending tag and only the sibling earns verdicts")
def only_sibling(runs):
    _selected(runs, "retire", _row(2))
    for run in runs:
        _findings(run, 0, ("pending", "shop-req-1", "tests/test_1.py", 3))
    _passed(runs[1], 2)
    saved = json.loads(runs[1].after)["changeScopes"]["change:retire"]
    assert set(saved["judge"]["requirements"]) == set(saved["evidence"]) == {"shop-req-2"}


@given("the repo maintainer has a tested requirement with two scenarios", target_fixture="scenarios_text")
def two_scenarios(tmp_path):
    root = tmp_path / "original"
    offline(root, 1, matches={1: "Count 1 works", 2: "Count 2 works"})
    start, first = item(1).split("#### Scenario: ")
    second = item(2).split("#### Scenario: ")[1].replace("one order", "a single accepted order")
    write(root, MAIN, main(start + "#### Scenario: " + first + "#### Scenario: " + second))
    return start, first, second


@when("both commands preview a title edit and a removal in separate copies", target_fixture="previews")
def scenario_edits(tmp_path, capsys, scenarios_text):
    start, first, second = scenarios_text
    revised = first.replace("Count 1 works", "A single order counts")
    previews = {}
    for name, prefix in (("retitle", "#### Scenario: " + revised), ("remove", "")):
        removed = ignore_patterns("shop_scn_1.feature", "test_shop_scn_1.py") if name == "remove" else None
        root = copytree(tmp_path / "original", tmp_path / name, ignore=removed)
        if name == "retitle":
            pair(
                root,
                "shop-scn-1",
                "A single order counts",
                imports="from pkg.value import value",
                assertion="assert value() == 1",
            )
        write(root, delta(name), section("MODIFIED", start + prefix + "#### Scenario: " + second))
        before = snapshot_files(root, "openspec")
        previews[name] = _both(root, capsys, name)
        assert snapshot_files(root, "openspec") == before
    return previews


@then("only removal drops the first ID and its steps from the judge's questions")
def surviving_steps(scenarios_text, previews):
    _, first, second = scenarios_text
    assert _steps(first) != _steps(second)
    for name, cases in (("retitle", (1, 2)), ("remove", (2,))):
        runs = previews[name]
        _clean(runs, name, _row(1, cases=cases))
        assert runs[1].before is None
        for question in runs[1].questions:
            assert question.item.scenario_ids == tuple(f"shop-scn-{n}" for n in cases)
            assert question.item.steps == tuple(_steps(scenarios_text[n]) for n in cases)
            assert question.item.statement == "The counter SHALL return 1."
