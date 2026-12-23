"""Tests for earnest.reporter: SARIF 2.1.0, percentages and the summary."""

import ast
import json
from pathlib import Path

import pytest

from earnest import reporter
from earnest.reporter import Comparison, Finding, Record, RecordError, Run
from tests.sarif import sarif_run


FINDINGS = [
    Finding("src/b.py", 3, "earnest/override-drift", "shop-req-2", "b"),
    Finding("docs/a b.md", 9, "earnest/gap", "shop-req-1", "a"),
]
LEVELS = {"shop-req-1": "traced", "shop-req-2": "untraced", "shop-req-3": "traced"}


def test_each_rule_has_its_sarif_level():
    assert reporter.RULES == {
        "earnest/delta": "error",
        "earnest/duplicate": "error",
        "earnest/equivalent": "note",
        "earnest/equivalent-drift": "warning",
        "earnest/unmutable": "note",
        "earnest/unmutable-drift": "warning",
        "earnest/gap": "error",
        "earnest/near-miss": "error",
        "earnest/no-id": "error",
        "earnest/no-scenario": "error",
        "earnest/no-statement": "error",
        "earnest/open-fence": "error",
        "earnest/orphaned": "error",
        "earnest/other-project": "error",
        "earnest/pending": "note",
        "earnest/uncovered": "note",
        "earnest/unmeasured": "note",
        "earnest/newly-uncovered": "warning",
        "earnest/unmutated": "warning",
        "earnest/unwanted": "error",
        "earnest/judge-not-satisfied": "warning",
        "earnest/override-drift": "warning",
        "earnest/evidence-failed": "error",
    }


@pytest.mark.parametrize("rule", sorted(reporter.RULES))
def test_a_finding_has_the_level_of_its_rule(rule):
    assert Finding("a.md", 1, rule, "x", "m").level == reporter.RULES[rule]


def test_the_evidence_failed_message_names_the_requirement_the_file_and_line_and_the_mutation():
    message = reporter.evidence_message("shop-req-1", "src/a.py", 7, "the mutants x_f__mutmut_1, x_f__mutmut_2 survive")
    assert "`shop-req-1`" in message
    assert "src/a.py:7" in message
    assert "x_f__mutmut_1, x_f__mutmut_2 survive" in message


def test_percentages_round_down_so_100_means_every_requirement():
    assert reporter.percentages(LEVELS) == {"traced": 66, "judged": 0, "evidenced": 0}
    almost = {f"shop-req-{number}": "traced" for number in range(199)} | {"shop-req-999": "untraced"}
    assert reporter.percentages(almost)["traced"] == 99
    assert reporter.percentages({}) == {"traced": 0, "judged": 0, "evidenced": 0}


def test_the_log_is_one_sarif_2_1_0_run_with_located_results_in_order():
    text = reporter.sarif(FINDINGS, LEVELS, Run())
    assert json.loads(text)["version"] == "2.1.0"
    run = sarif_run(text)
    assert run["tool"] == {"driver": {"name": "earnest"}}
    assert [(result["ruleId"], result["level"]) for result in run["results"]] == [
        ("earnest/gap", "error"),
        ("earnest/override-drift", "warning"),
    ]
    assert run["properties"] == {"traceLevels": LEVELS, "percentages": {"traced": 66, "judged": 0, "evidenced": 0}}
    assert run["invocations"] == [
        {"executionSuccessful": True, "properties": {"layers": ["trace"]}},
    ]


# [utest->earnest-req-41]
def test_pending_links_are_counted_separately_from_delta_errors():
    spec = "openspec/changes/cart/specs/orders/spec.md"
    findings = [
        Finding(spec, 3, "earnest/delta", "Checkout", "Restore the missing target"),
        Finding(spec, 8, "earnest/pending", "shop-req-2", "Add a unit test"),
        Finding("tests/test_cart.py", 4, "earnest/pending", "shop-req-4", "Update the removed requirement's tag"),
    ]
    run = sarif_run(reporter.sarif(findings, LEVELS, Run()))
    assert run["properties"]["pending"] == 2
    assert run["properties"]["traceLevels"] == LEVELS
    assert [(result["ruleId"], result["level"]) for result in run["results"]] == [
        ("earnest/delta", "error"),
        ("earnest/pending", "note"),
        ("earnest/pending", "note"),
    ]
    for result, finding in zip(run["results"], findings, strict=True):
        (observation,) = result["properties"]["observations"]
        assert observation["method"] == "trace"
        assert observation["subject"] == finding.subject
        assert observation["result"] == finding.rule.removeprefix("earnest/")
        assert observation["reasoning"] == finding.message
        assert observation["location"] == reporter.location(finding.path, finding.line)
    summary = reporter.summary(findings, LEVELS)
    assert "findings: 3, errors: 1" in summary
    assert "pending: 2" in summary


def test_reports_without_pending_links_omit_the_count():
    assert "pending" not in sarif_run(reporter.sarif(FINDINGS, LEVELS, Run()))["properties"]
    assert "pending:" not in reporter.summary(FINDINGS, LEVELS)


# [utest->earnest-req-52]
@pytest.mark.parametrize(
    ("comparison", "line"),
    [
        (Comparison("unavailable", ("no record",)), "coverage comparison: unavailable: no record\n"),
        (Comparison("partial", ("edited", "gone")), "coverage comparison: partial: edited; gone\n"),
        (Comparison("available"), None),
        (None, None),
    ],
)
def test_the_report_states_how_far_the_gaps_could_be_compared(comparison, line):
    properties = sarif_run(reporter.sarif(FINDINGS, LEVELS, Run(comparison=comparison)))["properties"]
    summary = reporter.summary(FINDINGS, LEVELS, comparison)
    if comparison is None:
        assert "coverageComparison" not in properties
    else:
        assert properties["coverageComparison"] == {
            "status": comparison.status,
            "reasons": list(comparison.reasons),
        }
    assert line in summary if line else "coverage comparison" not in summary


def test_each_result_sits_at_its_percent_encoded_file_with_its_message_over_its_observation():
    first = sarif_run(reporter.sarif(FINDINGS, LEVELS, Run()))["results"][0]
    location = {"artifactLocation": {"uri": "docs/a%20b.md"}, "region": {"startLine": 9}}
    assert first["locations"] == [{"physicalLocation": location}]
    assert first["message"] == {"text": "a"}
    assert first["properties"] == {
        "observations": [
            {"method": "trace", "subject": "shop-req-1", "result": "gap", "reasoning": "a", "location": location},
        ],
    }


def test_the_same_findings_in_another_order_give_the_same_bytes():
    shuffled = dict(reversed(LEVELS.items()))
    run = Run()
    assert reporter.sarif(FINDINGS, LEVELS, run) == reporter.sarif(FINDINGS[::-1], shuffled, run)


def test_the_log_is_one_line_that_ends_in_a_single_newline():
    log = reporter.sarif(FINDINGS, LEVELS, Run())
    assert log.endswith("}\n")
    assert log.count("\n") == 1


def test_the_summary_lists_the_levels_by_requirement_id_whatever_their_order():
    lines = reporter.summary([], dict(reversed(LEVELS.items()))).splitlines()
    assert lines[1:4] == ["  shop-req-1: traced", "  shop-req-2: untraced", "  shop-req-3: traced"]


def test_the_summary_leads_with_the_three_percentages():
    lines = reporter.summary(FINDINGS, LEVELS).splitlines()
    assert lines[0] == "traced 66%, judged 0%, evidenced 0%; requirements: 3"
    assert lines[1:4] == ["  shop-req-1: traced", "  shop-req-2: untraced", "  shop-req-3: traced"]
    assert lines[4] == "docs/a b.md:9: error earnest/gap: a"
    assert lines[-1] == "findings: 2, errors: 1"


def stored(root):
    return json.loads((root / ".earnest" / "assessment.json").read_text(encoding="utf-8"))


def test_canonical_bytes_are_indented_and_end_with_one_newline():
    text = reporter.canonical({"b": 1, "a": {"c": 2}, "e": "\u00e9"})
    assert text == '{\n  "a": {\n    "c": 2\n  },\n  "b": 1,\n  "e": "\\u00e9"\n}\n'


def test_canonical_rejects_floats_and_nan():
    for value in (1.5, float("nan"), float("inf"), [1, (2, 0.5)], {"a": {"b": 2.0}}):
        with pytest.raises(TypeError, match="integers only"):
            reporter.canonical({"value": value})


V3_JUDGE_ENTRY = {
    "commit": "a" * 40,
    "text": "sha256:" + "4" * 64,
    "model": "stub:abc123",
    "prompt": "sha256:" + "5" * 64,
    "regions": [
        {
            "type": "impl",
            "path": "src/checkout/auth.py",
            "first": 9,
            "last": 11,
            "text": "def sign_in():\n    user = current_user()\n    return user.active",
        },
        {
            "type": "utest",
            "path": "tests/t.py",
            "first": 3,
            "last": 4,
            "text": "def test_login():\n    assert sign_in()",
        },
    ],
    "verdicts": {
        "implemented": {
            "result": "not-satisfied",
            "reasoning": "no lockout",
            "location": {"file": "src/checkout/auth.py", "line": 11},
        },
        "tested": {"result": "satisfied", "reasoning": "covers it", "location": {"file": "tests/t.py", "line": 4}},
    },
}
IDENTITY = {"scope": "main", "schema": "sha256:" + "6" * 64, "scenario_ids": ["checkout-scn-7", "checkout-scn-1"]}
JUDGE_ENTRY = {**V3_JUDGE_ENTRY, **IDENTITY}
REQUIREMENTS = {
    "checkout-req-2": JUDGE_ENTRY,
    "checkout-req-3": {**JUDGE_ENTRY, "commit": None, "scenario_ids": ["checkout-scn-8"]},
}


def test_record_round_trips(tmp_path):
    record = Record(judge={"requirements": REQUIREMENTS})
    reporter.write_record(tmp_path, record)
    assert reporter.read_record(tmp_path) == record
    text = (tmp_path / ".earnest" / "assessment.json").read_text(encoding="utf-8")
    assert text == reporter.canonical(stored(tmp_path))


def test_the_record_is_version_4_with_one_entry_per_requirement_under_judge_requirements(tmp_path):
    reporter.write_record(tmp_path, Record(judge={"requirements": REQUIREMENTS}))
    data = stored(tmp_path)
    assert data["version"] == 4
    assert data["judge"] == {"requirements": REQUIREMENTS}
    assert data["judge"]["requirements"]["checkout-req-3"]["commit"] is None
    assert reporter.read_record(tmp_path).version == 4


def test_missing_record_is_empty_with_the_slot_defaults(tmp_path):
    record = reporter.read_record(tmp_path)
    assert record == Record()
    assert (record.version, record.judge, record.evidence) == (4, {"requirements": {}}, {})
    assert not (tmp_path / ".earnest").exists()  # reading writes nothing


def test_a_symlinked_earnest_directory_is_neither_read_nor_written(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / ".earnest").symlink_to(outside)
    with pytest.raises(OSError, match=r"\.earnest"):
        reporter.read_record(repo)
    with pytest.raises(OSError, match=r"\.earnest"):
        reporter.write_record(repo, Record())
    assert list(outside.iterdir()) == []


def test_a_symlinked_record_is_neither_read_nor_written_and_its_target_stays_unread(tmp_path):
    target = tmp_path / "outside.bin"
    target.write_bytes(b"\xff\xfe secret bytes")
    repo = tmp_path / "repo"
    (repo / ".earnest").mkdir(parents=True)
    (repo / ".earnest" / "assessment.json").symlink_to(target)
    for action in (lambda: reporter.read_record(repo), lambda: reporter.write_record(repo, Record())):
        with pytest.raises(OSError, match=r"\.earnest/assessment\.json is a symlink") as error:
            action()
        assert "secret" not in str(error.value)
    assert target.read_bytes() == b"\xff\xfe secret bytes"
    assert (repo / ".earnest" / "assessment.json").is_symlink()


def test_a_record_that_is_not_utf8_keeps_its_bytes_out_of_the_error(tmp_path):
    (tmp_path / ".earnest").mkdir()
    (tmp_path / ".earnest" / "assessment.json").write_bytes(b"\xff\xfe secret bytes")
    with pytest.raises(RecordError, match=r"UnicodeDecodeError") as error:
        reporter.read_record(tmp_path)
    assert "secret" not in str(error.value)


def test_corrupt_record_raises_and_names_the_file(tmp_path):
    (tmp_path / ".earnest").mkdir()
    slots = '"judge": {"requirements": {}}, "evidence": {}'  # a whole record's slots
    for text in (
        "{not json",
        "[]",
        '{"version": 3}',
        '{"version": 0}',
        '{"version": "3"}',
        '{"version": 3, "judge": 5}',
        '{"version": 3, "judge": {"requirements": {}}}',
        '{"version": 4}',
        '{"version": 4, "judge": 5, "evidence": {}}',
        '{"version": 4, "judge": {"requirements": {}}}',
        f'{{"version": 3, {slots}, "x": 1.5}}',  # a float or NaN would crash the next write
        f'{{"version": 3, {slots}, "x": NaN}}',
        '{"version": 2, "x": 1.5}',  # an older record's extra keys survive its read, so the float counts too
        "[" * 100_000,  # RecursionError
        "\xff",
    ):
        (tmp_path / ".earnest" / "assessment.json").write_text(text, encoding="utf-8")
        with pytest.raises(RecordError, match=r"\.earnest/assessment\.json"):
            reporter.read_record(tmp_path)
    (tmp_path / ".earnest" / "assessment.json").write_bytes(b"\xff\xfe\x00")
    with pytest.raises(RecordError, match=r"\.earnest/assessment\.json"):
        reporter.read_record(tmp_path)


@pytest.mark.parametrize("version", [True, False, None, "4", 4.0, -1, [], {}])
def test_an_invalid_version_cannot_be_read_as_legacy_history(tmp_path, version):
    path = tmp_path / ".earnest" / "assessment.json"
    path.parent.mkdir()
    before = json.dumps({"version": version, "judge": {"requirements": REQUIREMENTS}, "evidence": {}}).encode()
    path.write_bytes(before)
    with pytest.raises(RecordError, match=r"\.earnest/assessment\.json"):
        reporter.read_record(tmp_path)
    assert path.read_bytes() == before


def test_newer_version_raises(tmp_path):
    (tmp_path / ".earnest").mkdir()
    path = tmp_path / ".earnest" / "assessment.json"
    path.write_bytes(b'{"version": 5}')
    with pytest.raises(RecordError, match=r"version 5.*reads up to version 4.*update earnest"):
        reporter.read_record(tmp_path)
    assert path.read_bytes() == b'{"version": 5}'


def test_unknown_top_level_keys_survive_a_write_at_the_same_version(tmp_path):
    reporter.write_record(tmp_path, Record(extra={"future": {"a": [1, 2]}}))
    record = reporter.read_record(tmp_path)
    assert record.extra == {"future": {"a": [1, 2]}}
    record.judge["requirements"]["checkout-req-2"] = JUDGE_ENTRY
    reporter.write_record(tmp_path, record)
    data = stored(tmp_path)
    assert data["future"] == {"a": [1, 2]}
    assert data["judge"] == {"requirements": {"checkout-req-2": JUDGE_ENTRY}}
    assert data["version"] == 4


def test_write_leaves_a_new_earnest_directory_with_the_record_alone(tmp_path):
    reporter.write_record(tmp_path, Record())
    assert sorted(path.name for path in (tmp_path / ".earnest").iterdir()) == ["assessment.json"]


def test_write_keeps_an_existing_gitignore_as_it_is(tmp_path):
    (tmp_path / ".earnest").mkdir()
    marker = tmp_path / ".earnest" / ".gitignore"
    marker.write_text("*\n", encoding="utf-8")  # what an earlier release wrote
    reporter.write_record(tmp_path, Record())
    assert marker.read_text(encoding="utf-8") == "*\n"
    marker.write_text("custom\n", encoding="utf-8")  # a repository's own choice
    reporter.write_record(tmp_path, Record())
    assert marker.read_text(encoding="utf-8") == "custom\n"
    assert sorted(path.name for path in (tmp_path / ".earnest").iterdir()) == [".gitignore", "assessment.json"]


def test_write_is_atomic_when_replace_fails(tmp_path, monkeypatch):
    reporter.write_record(tmp_path, Record(extra={"n": 4}))
    before = (tmp_path / ".earnest" / "assessment.json").read_bytes()

    def refuse(self, target):
        raise PermissionError(target)

    monkeypatch.setattr(Path, "replace", refuse)
    with pytest.raises(PermissionError):
        reporter.write_record(tmp_path, Record(extra={"n": 5}))
    assert (tmp_path / ".earnest" / "assessment.json").read_bytes() == before
    assert sorted(path.name for path in (tmp_path / ".earnest").iterdir()) == ["assessment.json"]


def test_reporter_imports_no_earnest_module():
    tree = ast.parse(Path(reporter.__file__).read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            names.add(node.module or "")
    assert not {name for name in names if name.startswith("earnest")}


def test_invocation_names_the_evidence_layer_when_it_ran():
    run = Run(model="stub:x", prompt="sha256:p", observations=(), evidence=True)
    properties = sarif_run(reporter.sarif([], {}, run))["invocations"][0]["properties"]
    assert properties["layers"] == ["trace", "judge", "evidence"]
    assert (properties["model"], properties["prompt"]) == ("stub:x", "sha256:p")


ENTRY = {
    "key": {"regions": "sha256:" + "1" * 64, "tests": "sha256:" + "2" * 64, "tool": "mutmut 3.8.0"},
    "result": "passed",
    "commit": "c" * 40,
    "dirty": False,
}


def test_overlapping_writes_preserve_main_and_both_change_scopes(tmp_path, monkeypatch):
    main = Record(judge={"requirements": REQUIREMENTS})
    reporter.write_record(tmp_path, main)
    path = tmp_path / reporter.RECORD
    first = Record(scope="change:a", evidence={"shop-req-1": ENTRY})
    second = Record(scope="change:b", evidence={"shop-req-2": ENTRY})
    replace = Path.replace
    attempted = False
    refusal = None

    def interleave(staged, target):
        nonlocal attempted, refusal
        assert target == path
        if not attempted:
            attempted = True
            try:
                reporter.write_record(tmp_path, second)
            except (RecordError, OSError) as error:
                refusal = str(error)
        return replace(staged, target)

    monkeypatch.setattr(Path, "replace", interleave)
    reporter.write_record(tmp_path, first)
    assert attempted
    if refusal is not None:
        reasons = ("busy", "locked", "concurrent", "another write", "temporarily unavailable")
        assert any(reason in refusal.lower() for reason in reasons), refusal
        assert reporter.read_record(tmp_path, second.scope) == Record(scope=second.scope)
        reporter.write_record(tmp_path, second)
    for expected in (main, first, second):
        assert reporter.read_record(tmp_path, expected.scope) == expected
    assert list(tmp_path.iterdir()) == [path.parent]
    assert list(path.parent.iterdir()) == [path]


def test_the_evidence_slot_round_trips_in_canonical_json(tmp_path):
    record = Record(evidence={"shop-req-1": ENTRY, "shop-req-2": {**ENTRY, "result": "failed"}})
    reporter.write_record(tmp_path, record)
    assert reporter.read_record(tmp_path) == record
    data = stored(tmp_path)
    assert data["evidence"] == {"shop-req-1": ENTRY, "shop-req-2": {**ENTRY, "result": "failed"}}
    assert (tmp_path / ".earnest" / "assessment.json").read_text(encoding="utf-8") == reporter.canonical(data)
    assert Record().evidence == {}


def test_a_record_an_older_earnest_wrote_without_evidence_reads_as_the_empty_slot(tmp_path):
    (tmp_path / ".earnest").mkdir()
    slots = '"runs": {}, "bodies": {}, "coverage": {"commit": null}, "judge": {"cache": {"k": 1}}, "calibration": null'
    (tmp_path / ".earnest" / "assessment.json").write_text(f'{{"version": 1, {slots}}}', encoding="utf-8")
    record = reporter.read_record(tmp_path)
    assert record == Record(version=1)
    reporter.write_record(tmp_path, record)
    assert stored(tmp_path)["evidence"] == {}


def test_a_version_2_record_is_read_without_its_judge_and_evidence_slots_and_written_as_version_4(tmp_path):
    older = {
        "version": 2,
        "judge": {"cache": {"key": {"result": "satisfied"}}},
        "evidence": {"shop-req-1": ENTRY},
        "future": {"a": [1, 2]},
    }
    (tmp_path / ".earnest").mkdir()
    (tmp_path / ".earnest" / "assessment.json").write_text(json.dumps(older), encoding="utf-8")
    record = reporter.read_record(tmp_path)
    assert record == Record(version=2, extra={"future": {"a": [1, 2]}})
    reporter.write_record(tmp_path, record)
    assert stored(tmp_path) == {
        "version": 4,
        "judge": {"requirements": {}},
        "evidence": {},
        "future": {"a": [1, 2]},
    }


def test_a_version_1_record_is_read_without_its_removed_parts_and_slots_and_written_as_version_4(tmp_path):
    judge = {"cache": {"key": {"result": "satisfied"}}}
    older = {
        "version": 1,
        "runs": {"intents/one/construction/code-generation": {"stage": "construction/code-generation"}},
        "bodies": {"shop-req-1": "sha256:" + "3" * 64},
        "coverage": {"commit": "c" * 40},
        "judge": judge,
        "calibration": {"model": "stub:x", "prompt": "sha256:p", "matches": 8, "total": 10, "pass": True},
        "evidence": {"shop-req-1": ENTRY},
        "future": {"a": [1, 2]},
    }
    (tmp_path / ".earnest").mkdir()
    (tmp_path / ".earnest" / "assessment.json").write_text(json.dumps(older), encoding="utf-8")
    record = reporter.read_record(tmp_path)
    assert record == Record(version=1, extra={"future": {"a": [1, 2]}})
    reporter.write_record(tmp_path, record)
    assert stored(tmp_path) == {
        "version": 4,
        "judge": {"requirements": {}},
        "evidence": {},
        "future": {"a": [1, 2]},
    }


@pytest.fixture
def version_3(tmp_path):
    # Seed the old wire format directly, independent of the current writer.
    path = tmp_path / ".earnest" / "assessment.json"
    path.parent.mkdir()
    data = {
        "version": 3,
        "judge": {"requirements": {"checkout-req-2": {**V3_JUDGE_ENTRY, "note": "kept"}}, "source": "review"},
        "evidence": {
            "checkout-req-2": {
                "key": {**ENTRY["key"], "detection": "linked-test-failure-v8"},
                "result": "passed",
                "details": {"detected": [11]},
            },
        },
        "future": {"a": [1, 2]},
    }
    original = json.dumps(data).encode()
    path.write_bytes(original)
    return path, original


@pytest.mark.parametrize("version", [3, 4])
@pytest.mark.parametrize(
    "slot", ["judge", "judge.requirements", "judge.requirements.checkout-req-2", "evidence", "evidence.checkout-req-2"]
)
@pytest.mark.parametrize("pairs", [False, True], ids=["empty", "pairs"])
def test_assessment_rejects_arrays_in_object_slots_without_rewriting(tmp_path, version_3, version, slot, pairs):
    path, original = version_3
    data = json.loads(original)
    data["version"] = version
    if version == 4:
        data["judge"]["requirements"]["checkout-req-2"].update(IDENTITY)
    parent = data
    *keys, field = slot.split(".")
    for key in keys:
        parent = parent[key]
    parent[field] = list(parent[field].items()) if pairs else []
    before = json.dumps(data).encode()
    path.write_bytes(before)

    with pytest.raises(RecordError, match=r"\.earnest/assessment\.json.*object") as error:
        reporter.read_record(tmp_path)
    assert slot in str(error.value)
    assert path.read_bytes() == before


@pytest.mark.parametrize("version", [3, 4])
def test_assessment_reads_objects_with_missing_cache_keys_without_rewriting(tmp_path, version):
    path = tmp_path / ".earnest" / "assessment.json"
    path.parent.mkdir()
    judge = {"requirements": {"checkout-req-2": {}}, "notes": []}
    evidence = {"checkout-req-2": {"result": "passed"}}
    before = json.dumps({"version": version, "judge": judge, "evidence": evidence}).encode()
    path.write_bytes(before)

    assert reporter.read_record(tmp_path) == Record(version=version, judge=judge, evidence=evidence)
    assert path.read_bytes() == before


# [utest->earnest-req-34]
def test_reading_version_3_preserves_history_and_only_writing_upgrades_it(tmp_path, version_3):
    path, original = version_3
    old = json.loads(original)
    record = reporter.read_record(tmp_path)
    assert path.read_bytes() == original
    assert record == Record(version=3, judge=old["judge"], evidence=old["evidence"], extra={"future": old["future"]})

    # The judge supplies the verified identity before a completed check saves the assessment.
    record.judge["requirements"]["checkout-req-2"].update(IDENTITY)
    reporter.write_record(tmp_path, record)
    old["version"] = 4
    old["judge"]["requirements"]["checkout-req-2"].update(IDENTITY)
    assert stored(tmp_path) == old
    assert reporter.read_record(tmp_path) == Record(
        version=4, judge=old["judge"], evidence=old["evidence"], extra={"future": old["future"]}
    )


def test_failed_version_3_migration_leaves_the_original_bytes_and_no_temporary_file(tmp_path, version_3, monkeypatch):
    path, original = version_3
    record = reporter.read_record(tmp_path)
    record.judge["requirements"]["checkout-req-2"].update(IDENTITY)

    def refuse(staged, target):
        assert target == path
        assert staged.parent == path.parent
        assert json.loads(staged.read_bytes())["version"] == 4
        assert path.read_bytes() == original
        raise PermissionError(target)

    monkeypatch.setattr(Path, "replace", refuse)
    with pytest.raises(PermissionError):
        reporter.write_record(tmp_path, record)
    assert path.read_bytes() == original
    assert list(path.parent.iterdir()) == [path]
