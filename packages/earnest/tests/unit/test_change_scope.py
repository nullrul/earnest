"""An open change limits which links can wait and which history can count."""

from dataclasses import replace
from pathlib import Path
from unittest.mock import patch
from uuid import UUID

import pytest

from earnest import adapters, coverage, evidence, judge, reporter, specs, structural
from earnest.index import Id, Region, build_index
from tests.bdd_support import pair
from tests.conftest import commit_all
from tests.judge_support import Counting, measured
from tests.open_changes_support import MAIN, delta, item, main, offline, section, tasks
from tests.sarif import record, write
from tests.spec_text import code
from tests.unit.test_reporter import ENTRY, JUDGE_ENTRY, V3_JUDGE_ENTRY
from tests.unit.test_specs_git import watch


FIRST, SECOND = "change:first", "change:second"
EMPTY = {"judge": {"requirements": {}}, "evidence": {}}
REQ = "shop-req-1"
TOOL = "mutmut 3.8.0"
RENAME = section("RENAMED", "- FROM: ### Requirement: Count 1\n- TO: ### Requirement: Orders")


def _index(root, name="first"):
    return build_index(specs.read(root, name), adapters.scan(root))


# [utest->earnest-req-41]
def test_only_real_edits_and_the_exact_removed_requirement_allow_pending_links(files_repo):
    root = files_repo(
        {
            MAIN: main(*(item(n) for n in range(1, 7))),
            delta("first"): RENAME
            + section("REMOVED", "### Requirement: Count 2")
            + section("MODIFIED", item(3, statement="The counter SHALL show 1."), item(4))
            + section("ADDED", item(7)),
            tasks("first"): "- [ ] Link the tests\n",
            "tests/tags.py": code("utest", "shop-req-2", "other-req-2", "shop-req-6"),
        }
    )
    for n in (2, 4, 5, 6):
        pair(root, f"shop-scn-{n}", f"Count {n} works")
    found = _index(root)
    assert found.scope == FIRST
    assert found.unfinished
    assert not found.invalid
    assert {i.number for i in found.affected if i.kind == "req"} == {3, 7}
    assert found.removed == {Id("shop", kind, 2) for kind in ("req", "scn")}
    assert sorted((f.subject, f.rule, f.level) for f in structural.check(found)) == [
        ("other-req-2", "earnest/orphaned", "error"),
        ("shop-req-1", "earnest/gap", "error"),
        ("shop-req-2", "earnest/pending", "note"),
        ("shop-req-3", "earnest/pending", "note"),
        ("shop-req-4", "earnest/gap", "error"),
        ("shop-req-5", "earnest/gap", "error"),
        ("shop-req-7", "earnest/pending", "note"),
        ("shop-scn-1", "earnest/gap", "error"),
        ("shop-scn-2", "earnest/pending", "note"),
        ("shop-scn-3", "earnest/pending", "note"),
        ("shop-scn-7", "earnest/pending", "note"),
    ]
    assert structural.traced(found) == {
        **{f"shop-req-{n}": "untraced" for n in (1, 3, 4, 5, 7)},
        "shop-req-6": "traced",
    }


# [utest->earnest-req-41]
def test_an_unfinished_addition_still_requires_measured_code(files_repo):
    root = files_repo({delta("first"): section("ADDED", item(1)), tasks("first"): "- [ ] Finish\n"})
    offline(root, 1)
    found = _index(root)
    levels = structural.traced(found)
    assert levels == {REQ: "traced"}
    (gap,) = structural.measured(found, levels, {Id("shop", "req", 1): ("tests/test_1.py::test_count_1",)})
    assert (gap.subject, gap.rule, gap.level) == (REQ, "earnest/gap", "error")
    assert levels == {REQ: "untraced"}


@pytest.mark.parametrize(
    "bad",
    [
        {"changeScopes": []},
        *({"changeScopes": {name: EMPTY}} for name in ("main", "first", "change:", "change:archive", "change:a/b")),
        *(
            {"changeScopes": {SECOND: slot}}
            for slot in (
                [],
                {"judge": {}},
                {"evidence": {}},
                {**EMPTY, "judge": {"requirements": []}},
                {**EMPTY, "judge": {"requirements": {REQ: []}}},
                {**EMPTY, "evidence": {REQ: "passed"}},
            )
        ),
        {"mainVersion": 4},
        {"mainVersion": "3"},
        {"version": 3, "mainVersion": 3},
        {"version": 3, "changeScopes": {FIRST: EMPTY}},
    ],
)
def test_bad_history_is_rejected_even_outside_the_requested_view(tmp_path, bad):
    original = reporter.canonical({"version": 4, **EMPTY, **bad})
    write(tmp_path, reporter.RECORD, original)
    with pytest.raises(reporter.RecordError):
        reporter.read_record(tmp_path, FIRST)
    assert (tmp_path / reporter.RECORD).read_text() == original


def test_selected_first_migration_preserves_main_and_siblings_until_their_own_writes(tmp_path):
    req = "checkout-req-2"
    legacy = {"version": 3, "judge": {"requirements": {req: V3_JUDGE_ENTRY}}, "evidence": {req: ENTRY}, "extra": [1]}
    write(tmp_path, reporter.RECORD, reporter.canonical(legacy))
    path = tmp_path / reporter.RECORD
    before = path.read_bytes()
    slots = {}
    for scope in (FIRST, SECOND):
        view = reporter.read_record(tmp_path, scope)
        assert (view.version, view.judge, view.evidence) == (4, EMPTY["judge"], {})
        view.judge = {"requirements": {req: {**JUDGE_ENTRY, "scope": scope, "review": [1]}}}
        view.evidence = {req: {**ENTRY, "key": {**ENTRY["key"], "scope": scope}, "details": [2]}}
        slots[scope] = {"judge": view.judge, "evidence": view.evidence}
        if scope == FIRST:
            with patch.object(Path, "replace", side_effect=PermissionError), pytest.raises(PermissionError):
                reporter.write_record(tmp_path, view)
            assert path.read_bytes() == before
            assert list(path.parent.iterdir()) == [path]
        reporter.write_record(tmp_path, view)
        assert record(tmp_path) == {**legacy, "version": 4, "mainVersion": 3, "changeScopes": slots}

    baseline = reporter.read_record(tmp_path)
    assert (baseline.version, baseline.judge, baseline.evidence) == (3, legacy["judge"], legacy["evidence"])
    baseline.judge = {"requirements": {req: JUDGE_ENTRY}}
    reporter.write_record(tmp_path, baseline)
    assert record(tmp_path) == {**legacy, "version": 4, "judge": baseline.judge, "changeScopes": slots}
    assert reporter.read_record(tmp_path).version == 4
    for scope, expected in slots.items():
        view = reporter.read_record(tmp_path, scope)
        assert (view.judge, view.evidence) == (expected["judge"], expected["evidence"])


def _judge(root, model, name="first", saved=None):
    found = _index(root, name)
    regions = [Region(i.id, "src/pkg/value.py", 1, 2) for i in found.items if i.id.kind == "req"]
    return judge.judge(
        measured(found, regions), structural.traced(found), model, root, reporter.Record(judge=saved or {})
    )


@pytest.fixture
def previews(files_repo, monkeypatch):
    root = files_repo({MAIN: main(item(1)), delta("first"): RENAME, delta("second"): RENAME})
    offline(root, 1)
    monkeypatch.setattr(specs, "head", lambda _root: None)
    monkeypatch.setattr(evidence, "tool", lambda: TOOL)
    return root


# [utest->earnest-req-42]
def test_equal_inputs_cannot_borrow_a_sibling_or_main_verdict(previews):
    model = judge.load_model(f"stub:{previews / 'stub.json'}", previews)
    saved = _judge(previews, model).slot
    saved["requirements"][REQ]["extension"] = [1]
    for name in ("first", "second", None):
        counted = Counting(model)
        result = _judge(previews, counted, name, saved)
        assert counted.changes == []
        assert counted.asked == ([] if name == "first" else [(REQ, "implemented"), (REQ, "tested")])
        entry = result.slot["requirements"][REQ]
        assert entry["scope"] == ("main" if name is None else f"change:{name}")
        assert entry.get("extension") == ([1] if name == "first" else None)


# [utest->earnest-req-42]
def test_lint_requires_the_active_scope_on_both_history_slots(previews):
    found = _index(previews)
    current = found.defined["req", 1]
    saved = _judge(previews, judge.load_model(f"stub:{previews / 'stub.json'}", previews)).slot
    entry = saved["requirements"][REQ]
    code_regions = [Region(current.id, "src/pkg/value.py", 1, 2)]
    baseline = coverage.discover(previews, _index(previews, None))
    assert not baseline.failing
    (case,) = baseline.index.bdd_nodes
    assert (case.owner, str(case.scenario), case.example) == (current.id, "shop-scn-1", 4)
    main_key = evidence._KeyInputs(previews, baseline.index, TOOL).key(current, code_regions)
    assert main_key.keys() == {"regions", "tests", "tool", "detection", "pool", "bdd"}
    (claim,) = main_key["bdd"]
    assert claim["feature"] == "tests/shop_scn_1.feature"
    assert claim["node"] == "tests/test_shop_scn_1.py::test_shop_scn_1"
    assert claim["paths"] == ["tests/test_shop_scn_1.py"]
    fresh = {REQ: {"key": {**main_key, "scope": FIRST}, "result": "passed"}}
    held = {REQ: {**fresh[REQ], "details": [1]}}
    assert evidence.merged(held, fresh, found, {REQ: "judged"}) == held
    for scope in (FIRST, SECOND, "main"):
        recorded = {"requirements": {REQ: {**entry, "scope": scope}}}
        keys = evidence.keys(previews, found, held, recorded=recorded, version=4)
        assert keys == ({REQ: fresh[REQ]["key"]} if scope == FIRST else {})
        for key in (fresh[REQ]["key"], main_key, {**main_key, "scope": SECOND}):
            history = {REQ: {"result": "passed", "key": key}}
            levels = evidence.evidenced(structural.traced(found), history, keys, judged=False)
            assert levels[REQ] == ("evidenced" if scope == FIRST and key == fresh[REQ]["key"] else "traced")
    legacy = {key: value for key, value in entry.items() if key not in {"scope", "schema", "scenario_ids"}}
    for version in (None, 3):
        assert judge.compatible(legacy, version, current, "main")
        assert not judge.compatible(legacy, version, current, FIRST)
        assert evidence.keys(previews, found, held, recorded={"requirements": {REQ: legacy}}, version=version) == {}


# [utest->earnest-req-42]
def test_attempt_and_validation_bind_the_scope_even_with_the_same_digest(previews, monkeypatch):
    monkeypatch.setattr(coverage, "uuid4", lambda: UUID(int=1))
    version = evidence.input_version(previews, FIRST)
    assert coverage.attempt_binding(previews, version) == coverage.attempt_binding(previews, version, "main")
    assert len({coverage.attempt_binding(previews, version, scope) for scope in ("main", FIRST, SECOND)}) == 3
    found = _index(previews)
    (link,) = found.links
    node = "tests/test_1.py::test_count_1"
    required = [evidence.RequiredCase(found.defined["req", 1], "utest", link, node)]
    passed = tuple(evidence.Phase(node, when, "passed") for when in ("setup", "call", "teardown"))
    good = evidence.Measurement(found, passed, {node: frozenset({("src/pkg/value.py", 2)})}, ())
    assert not evidence.validate(previews, version, required, good, FIRST).blocked
    for name in (None, "second"):
        wrong = replace(good, index=_index(previews, name))
        with pytest.raises(evidence.EvidenceError):
            evidence.validate(previews, version, required, wrong, FIRST)


# [utest->earnest-req-42]
def test_one_batch_recovers_prior_main_added_and_modified_bodies_from_only_trusted_paths(files_repo, monkeypatch):
    old = {n: item(n, statement=f"The counter SHALL show 1 for count {n}.") for n in (1, 2, 3)}
    root = files_repo(
        {
            MAIN: main(old[1], item(2)),
            delta("first"): section("MODIFIED", old[2]) + section("ADDED", old[3]),
            delta("second"): section("ADDED", old[3]),
        }
    )
    offline(root, 1, 2, 3)
    commit_all(root)
    head = specs.head(root)
    model = Counting(judge.load_model(f"stub:{root / 'stub.json'}", root))
    saved = _judge(root, model.model).slot
    assert head is not None
    assert [v["commit"] for v in saved["requirements"].values()] == [head] * 3
    for entry in saved["requirements"].values():
        entry["path"] = delta("second")
    updated = section("MODIFIED", old[1], old[2]) + section("ADDED", old[3])
    write(root, delta("first"), updated.replace(" SHALL ", " MUST "))
    commands = watch(monkeypatch)
    result = _judge(root, model, saved=saved)
    (batch,) = [data for args, data in commands if args == ["cat-file", "--batch"]]
    assert set(batch.decode().splitlines()) == {f"{head}:./{path}" for path in (MAIN, delta("first"))}
    assert sorted((a.id.number, a.path, a.statement, b.statement) for a, b in model.changes) == [
        (
            n,
            MAIN if n == 1 else delta("first"),
            f"The counter SHALL show 1 for count {n}.",
            f"The counter MUST show 1 for count {n}.",
        )
        for n in (1, 2, 3)
    ]
    assert model.asked == []
    assert len(result.observations) == 6


@pytest.mark.parametrize("fault", ["absent", "ambiguous", "requirement", "scenarios", "digest"])
def test_unverified_prior_delta_requires_both_full_questions(files_repo, fault):
    original = item(1) + "#### Scenario: Another count\n\n`shop-scn-2`\n\n- **THEN** the count is one\n"
    previous = {
        "absent": original,
        "ambiguous": original + "\n" + original,
        "requirement": original.replace("shop-req-1", "shop-req-2"),
        "scenarios": original.replace("shop-scn-1", "shop-scn-3")
        .replace("shop-scn-2", "shop-scn-1")
        .replace("shop-scn-3", "shop-scn-2"),
        "digest": original.replace("return 1", "return 2"),
    }[fault]
    path = delta("second" if fault == "absent" else "first")
    root = commit_all(files_repo({path: section("ADDED", previous)}))
    offline(root, 1, matches={1: "Count 1 works", 2: "Another count"})
    model = Counting(judge.load_model(f"stub:{root / 'stub.json'}", root))
    write(root, delta("first"), section("ADDED", original))
    saved = _judge(root, model.model).slot
    saved["requirements"][REQ]["commit"] = specs.head(root)
    write(root, delta("first"), section("ADDED", original.replace(" SHALL ", " MUST ")))
    _judge(root, model, saved=saved)
    assert model.changes == []
    assert model.asked == [(REQ, "implemented"), (REQ, "tested")]
    assert all(not q.diffs and not q.gone for q in model.questions)
