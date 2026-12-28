import json
import os
import re
import shutil
import subprocess
from dataclasses import replace
from pathlib import Path, PurePosixPath

import pytest

from earnest import specs
from earnest.specs import Specs
from tests.open_changes_support import (
    MAIN,
    delta,
    finished,
    invoke,
    item,
    offline,
    rename_section,
    section,
    snapshot_files,
    tasks,
)
from tests.open_changes_support import main as orders_spec
from tests.sarif import located, read, write


REPO = next(top for top in Path(__file__).resolve().parents if (top / "mise.toml").is_file())
PINNED = re.search(r'"npm:@fission-ai/openspec" = "([^"]+)"', (REPO / "mise.toml").read_text(encoding="utf-8"))[1]
# Markdown that OpenSpec's reader and a naive one read differently.
FENCED = """# a Specification

## Purpose

A.

## Requirements ##

### Plain heading

The system SHALL work.

###Foo

   ### Indented

```md
### Requirement: Fenced

#### Scenario: Fenced
```

#### Scenario: Seen

- **WHEN** a member acts

~~~
#### Scenario: Hidden
~~~

#### Scenario: Empty

#### Scenario: Deep

##### Sub

text under the sub-heading

### Requirement: Second ###

The system SHALL answer.

#### Scenario: Two ####

- **THEN** the system answers

### Requirement: Last

The system SHALL end.
"""


def pinned_openspec() -> str:
    if shutil.which("mise"):
        asked = subprocess.run(["mise", "which", "openspec"], cwd=REPO, capture_output=True, text=True, check=False)
        found = asked.stdout.strip()
        if asked.returncode != 0 or not found:
            pytest.fail(f"mise has no openspec {PINNED}: run `mise install` in {REPO}\n{asked.stderr}")
    else:
        found = shutil.which("openspec") or ""
        if not found:
            pytest.fail(f"no OpenSpec CLI: install it with `npm install --global @fission-ai/openspec@{PINNED}`")
    version = subprocess.run([found, "--version"], capture_output=True, text=True, check=True).stdout.strip()
    assert version == PINNED, f"the OpenSpec CLI is {version}, and mise.toml pins {PINNED}"
    return found


def ask(root: Path, *args: str) -> dict:
    env = {**os.environ, "OPENSPEC_TELEMETRY": "0", "DO_NOT_TRACK": "1", "NO_COLOR": "1"}
    done = subprocess.run(
        [pinned_openspec(), *args, "--json"], cwd=root, env=env, capture_output=True, text=True, check=True
    )
    return json.loads(done.stdout)


def cli_view(root: Path) -> dict[str, list[tuple[str, list[str]]]]:
    listed = ask(root, "list", "--specs")["specs"]
    shown = {spec["id"]: ask(root, "show", spec["id"], "--type", "spec") for spec in listed}
    return {
        spec_id: [
            (each["name"], [scenario["name"] for scenario in each["scenarios"]]) for each in found["requirements"]
        ]
        for spec_id, found in shown.items()
    }


def reader_view(found: Specs) -> dict[str, list[tuple[str, list[str]]]]:
    view: dict[str, list[tuple[str, list[str]]]] = {}
    for block in found.blocks:
        spec_id = PurePosixPath(block.path).parent.relative_to("openspec/specs").as_posix()
        view.setdefault(spec_id, []).append((block.name, [scenario.name for scenario in block.scenarios]))
    return view


def test_the_cli_finds_the_requirements_and_scenarios_of_this_repositorys_main_specs():
    seen = cli_view(REPO)
    assert seen, "this repository has main specs to compare"
    assert reader_view(specs.read(REPO)) == seen


@pytest.mark.parametrize("operation", ["apply", "archive"])
def test_openspec_guides_the_agent_to_check_the_change_before_archiving(tmp_path, operation):
    finished(tmp_path, missing=False)
    shutil.copyfile(REPO / "openspec/config.yaml", tmp_path / "openspec/config.yaml")
    guidance = ask(tmp_path, "instructions", operation, "--change", "revise-orders")["operationGuidance"]
    text = "\n".join(guidance)
    assert "[utest->earnest-req-12]" in text
    assert "uv run --project packages/earnest" in text
    assert "earnest lint --change <name>" in text
    assert "earnest check --change <name>" in text
    assert "EARNEST_JUDGE" in text
    assert "stub:<path>" in text
    assert any(all(word in step.lower() for word in ("fix", "finding", "before archiv")) for step in guidance)


def test_the_cli_finds_the_requirements_and_scenarios_of_a_spec_with_fences_and_a_plain_heading(files_repo):
    root = files_repo({"openspec/specs/orders/spec.md": FENCED, "openspec/specs/billing/refunds/spec.md": FENCED})
    seen = cli_view(root)
    assert seen["orders"] == [("Plain heading", ["Seen", "Deep"]), ("Second", ["Two"]), ("Last", [])]
    assert reader_view(specs.read(root)) == seen


def test_the_cli_reads_crlf_line_ends_as_specs_py_does(files_repo):
    root = files_repo({"openspec/specs/orders/spec.md": FENCED.replace("\n", "\r\n")})
    seen = cli_view(root)
    assert seen["orders"][0] == ("Plain heading", ["Seen", "Deep"])
    assert reader_view(specs.read(root)) == seen


@pytest.mark.parametrize("name", ["broken-links", "seeded-change"])
def test_the_cli_finds_what_specs_py_finds_in_the_fixture_specs(fixture_repo, name):
    root = fixture_repo(name)
    assert reader_view(specs.read(root)) == cli_view(root)


def test_the_comparison_fails_when_the_reader_leaves_one_requirement_out(files_repo):
    root = files_repo({"openspec/specs/orders/spec.md": FENCED})
    found = specs.read(root)
    assert reader_view(found) == cli_view(root)
    assert reader_view(replace(found, blocks=found.blocks[1:])) != cli_view(root)


def _check_orders(root, capsys, *selection):
    before = snapshot_files(root, "openspec")
    lint = invoke(root, capsys, "lint", *selection)
    assert lint.code == 0, lint.err
    assert lint.measurements == lint.judgements == lint.mutations == 0
    assert lint.before == lint.after
    assert snapshot_files(root, "openspec") == before

    check = invoke(root, capsys, "check", *selection)
    assert check.code == 0, check.err
    assert check.measurements == check.judgements == check.mutations == 1
    assert snapshot_files(root, "openspec") == before
    return lint, check


def _links(n, *, paired=True):
    tests = [{"kind": "utest", "path": f"tests/test_{n}.py", "line": 3}]
    if paired:
        tests.append({"kind": "bdd", "scenarioId": f"shop-scn-{n}", "path": f"tests/shop_scn_{n}.feature", "line": 3})
    return tests


def test_archiving_a_fully_tested_change_preserves_the_judged_requirements_and_evidence(tmp_path, capsys):
    root = tmp_path
    finished(root, missing=False)
    sources = snapshot_files(root, "src", "tests")
    name = "revise-orders"
    assert ask(root, "validate", name, "--type", "change", "--strict")["items"][0]["valid"] is True
    assert ask(root, "validate", "orders", "--type", "spec", "--strict")["items"][0]["valid"] is True
    preview = _check_orders(root, capsys, "--change", name)

    archive = ask(root, "archive", name, "--yes")["archive"]
    assert archive["specsUpdated"] is True
    assert archive["totals"] == {"renamed": 1, "removed": 1, "modified": 1, "added": 1}
    assert not archive.get("warnings")
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}-revise-orders", archive["archivedAs"])
    assert (root / delta("archive/" + archive["archivedAs"])).is_file()
    assert not (root / delta(name)).exists()
    assert ask(root, "validate", "orders", "--type", "spec", "--strict")["items"][0]["valid"] is True
    main = _check_orders(root, capsys)
    assert snapshot_files(root, "src", "tests") == sources

    active = [(1, "Accepted"), (3, "Default"), (4, "Receipt")]
    found = specs.read(root)
    assert (
        reader_view(found)
        == cli_view(root)
        == {"orders": [("Accepted", ["Placed works"]), ("Default", ["Default works"]), ("Receipt", ["Receipt works"])]}
    )
    for selected, archived, level in zip(preview, main, ("traced", "evidenced"), strict=True):
        assert selected.props["scope"] == f"change:{name}"
        assert selected.props["requirements"] == [
            {
                "id": f"shop-req-{n}",
                "heading": heading,
                "scenarioIds": [f"shop-scn-{n}"],
                "tests": _links(n),
            }
            for n, heading in active
        ]
        assert selected.levels == archived.levels == {f"shop-req-{n}": level for n, _ in active}
        assert selected.results == archived.results == []
        assert selected.props["percentages"] == archived.props["percentages"]
        assert selected.err == archived.err
        assert selected.observations == archived.observations

    pairs = [(f"shop-req-{n}", kind) for n, _ in active for kind in ("implemented", "tested")]
    requirements = {str(entry.id): entry for entry in found.items if entry.id.kind == "req"}
    assert list(requirements) == [f"shop-req-{n}" for n, _ in active]
    assert requirements["shop-req-1"].statement == "The counter SHALL return 1 for an accepted order."
    selected_record = json.loads(preview[1].after)["changeScopes"][f"change:{name}"]
    archived_record = json.loads(main[1].after)
    for saved in (selected_record, archived_record):
        assert set(saved["evidence"]) == set(requirements)
        assert {key: entry["scenario_ids"] for key, entry in saved["judge"]["requirements"].items()} == {
            f"shop-req-{n}": [f"shop-scn-{n}"] for n, _ in active
        }
    for check in (preview[1], main[1]):
        assert [(q.subject, q.kind) for q in check.questions] == pairs
        assert [(obs["subject"], obs["question"]) for obs in check.observations] == pairs
        assert all(obs["author"] == "judge" and obs["result"] == "satisfied" for obs in check.observations)
        for question in check.questions:
            actual = question.item
            expected = requirements[question.subject]
            assert actual.name == expected.name
            assert actual.statement == expected.statement
            assert actual.scenario_ids == expected.scenario_ids
            assert actual.steps == expected.steps


def test_a_pure_rename_preserves_the_missing_id_finding_across_archive(tmp_path, capsys):
    name = "rename-count"
    offline(tmp_path, 2, matches={1: "Count 1 works", 2: "Count 2 works"})
    write(tmp_path, MAIN, orders_spec(item(1).replace("`shop-req-1`\n\n", ""), item(2)))
    write(
        tmp_path,
        f"openspec/changes/{name}/proposal.md",
        "# Rename the counter\n\n## Why\n\nThe maintainer needs a clearer name for the order count.\n\n"
        "## What Changes\n\n- Rename Count 1 to Accepted orders without changing its behavior.\n",
    )
    write(tmp_path, tasks(name), "- [x] Rename the count.\n")
    write(tmp_path, delta(name), rename_section("Count 1", "Accepted orders"))
    preview = invoke(tmp_path, capsys, "lint", "--change", name)
    archive = ask(tmp_path, "archive", name, "--yes")["archive"]
    archived = invoke(tmp_path, capsys, "lint")

    assert archive["totals"] == {"renamed": 1, "removed": 0, "modified": 0, "added": 0}
    assert not archive.get("warnings")
    assert ask(tmp_path, "validate", "orders", "--type", "spec", "--strict")["items"][0]["valid"] is True
    assert preview.code == archived.code == 1
    (finding,) = preview.results
    assert finding["ruleId"] == "earnest/no-id"
    assert finding["level"] == "error"
    assert located(finding) == (MAIN, 9)
    assert finding["properties"]["observations"][0]["subject"] == "Accepted orders"
    assert "`Accepted orders` has no ID" in finding["message"]["text"]
    assert "write `shop-req-3` on the first line under the heading" in finding["message"]["text"]
    assert preview.results == archived.results


def _archive_between_runs(root, capsys, name, change):
    write(
        root,
        f"openspec/changes/{name}/proposal.md",
        "# Update counts\n\n## Why\n\nThe maintainer needs the current list of supported counters.\n\n"
        f"## What Changes\n\n- {change}\n",
    )
    write(root, tasks(name), f"- [x] {change}\n")
    commands = ("lint", "check")
    preview = [invoke(root, capsys, cmd, "--change", name) for cmd in commands]
    archive = ask(root, "archive", name, "--yes")["archive"]
    main = [invoke(root, capsys, cmd) for cmd in commands]
    assert archive["specsUpdated"] is True
    assert not archive.get("warnings")
    assert (root / "openspec/changes/archive" / archive["archivedAs"]).is_dir()
    assert ask(root, "validate", "--all", "--strict")["summary"]["totals"]["failed"] == 0
    return archive["totals"], zip(preview, main, strict=True)


def test_missing_bdd_link_stays_a_blocking_error_after_archive(tmp_path, capsys):
    name = "add-count"
    offline(tmp_path, 1, 2, matches={1: "Count 1 works"})
    write(tmp_path, MAIN, orders_spec(item(1)))
    write(tmp_path, delta(name), section("ADDED", item(2)))
    sources = snapshot_files(tmp_path, "src", "tests")
    totals, runs = _archive_between_runs(tmp_path, capsys, name, "Add Count 2.")
    assert totals == {"renamed": 0, "removed": 0, "modified": 0, "added": 1}
    assert snapshot_files(tmp_path, "src", "tests") == sources
    moved = read(tmp_path, MAIN).splitlines().index("#### Scenario: Count 2 works") + 1
    for (preview, main), measurements in zip(runs, (0, 1), strict=True):
        assert preview.props["requirements"] == [
            {"id": "shop-req-1", "heading": "Count 1", "scenarioIds": ["shop-scn-1"], "tests": _links(1)},
            {"id": "shop-req-2", "heading": "Count 2", "scenarioIds": ["shop-scn-2"], "tests": _links(2, paired=False)},
        ]
        assert preview.levels == main.levels == {"shop-req-1": "traced", "shop-req-2": "untraced"}
        assert preview.props["percentages"] == main.props["percentages"]
        for run, location in ((preview, (delta(name), 9)), (main, (MAIN, moved))):
            assert run.code == 1, run.err
            assert run.measurements == measurements
            assert run.judgements == run.mutations == 0
            assert not run.questions
            assert not run.observations
            assert run.before is None
            assert run.after is None
            (gap,) = run.results
            assert (gap["ruleId"], gap["level"], located(gap)) == ("earnest/gap", "error", location)
            assert gap["properties"]["observations"][0]["subject"] == "shop-scn-2"
        assert preview.results[0]["message"] == main.results[0]["message"]


def test_removals_inside_and_after_a_comment_match_archive(tmp_path, capsys):
    name = "retire-counts"
    offline(tmp_path, 3)
    write(tmp_path, MAIN, orders_spec(item(1), item(2), item(3)))
    write(
        tmp_path,
        delta(name),
        "## REMOVED Requirements\n<!--\n### Requirement: Count 1\n-->\n### Requirement: Count 2\n",
    )
    totals, runs = _archive_between_runs(tmp_path, capsys, name, "Remove Count 1 and Count 2.")
    assert totals == {"renamed": 0, "removed": 2, "modified": 0, "added": 0}
    assert [str(entry.id) for entry in specs.read(tmp_path).items] == ["shop-req-3", "shop-scn-3"]
    for (preview, main), level in zip(runs, ("traced", "evidenced"), strict=True):
        assert preview.code == main.code == 0, preview.err
        assert preview.levels == main.levels == {"shop-req-3": level}
        assert preview.results == main.results == []
        (survivor,) = preview.props["requirements"]
        assert survivor["id"] == "shop-req-3"
        assert survivor["scenarioIds"] == ["shop-scn-3"]
        assert survivor["tests"] == _links(3)


def test_missing_id_repairs_follow_effective_capability_order_across_archive(tmp_path, capsys):
    name = "add-billing"
    offline(tmp_path, matches={1: "Order count works", 2: "Billing count works"})
    write(tmp_path, MAIN, orders_spec(item(1, "Order count").replace("`shop-req-1`\n\n", "")))
    billing = delta(name, "billing")
    write(
        tmp_path,
        billing,
        "# billing Specification\n\n## Purpose\n\nShow the maintainer how many orders require billing.\n\n"
        + section("ADDED", item(2, "Billing count").replace("`shop-req-2`\n\n", "")),
    )
    totals, runs = _archive_between_runs(tmp_path, capsys, name, "Add the billing counter.")
    assert totals == {"renamed": 0, "removed": 0, "modified": 0, "added": 1}
    for preview, main in runs:
        assert preview.code == main.code == 1
        for run, source in ((preview, billing), (main, "openspec/specs/billing/spec.md")):
            assert len(run.results) == 2
            assert all(f["ruleId"] == "earnest/no-id" and f["level"] == "error" for f in run.results)
            findings = {f["properties"]["observations"][0]["subject"]: f for f in run.results}
            assert located(findings["Billing count"]) == (source, 9)
            assert located(findings["Order count"]) == (MAIN, 9)
            assert {heading: f["message"]["text"] for heading, f in findings.items()} == {
                heading: f"`{heading}` has no ID: write `shop-req-{n}` on the first line under the heading"
                for n, heading in enumerate(("Billing count", "Order count"), 1)
            }
