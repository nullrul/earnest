import os

import pytest

from earnest import specs, structural
from earnest.index import build_index
from tests.cli_report_support import ODD
from tests.conftest import commit_all, git
from tests.open_changes_support import MAIN, delta, item, main, section, tasks
from tests.sarif import write
from tests.spec_support import problems as _problems
from tests.spec_support import put_git
from tests.spec_text import HEAD, SPEC, requirement


CHANGE = "revise"
PATH = delta(CHANGE)
REVISED = "The counter SHALL show the order count."
SCENARIO_FIX = "write `#### Scenario: <name>` with an ID and steps under a requirement"
RENAME_FIX = "pair FROM: and TO: in this section, each naming a `### Requirement: <name>` heading"
REMOVAL_FIX = "remove a requirement by its `### Requirement: <name>` heading"
TOP_LEVEL_FIX = "move the top-level heading above the delta sections or fence it as an example"
OWNER_FIX = "keep this ID with its original requirement and use a new number here"
STEPS = "- **GIVEN** two orders\n- **WHEN** counted\n- **THEN** the result is 2\n"


def _preview(root, main_text, delta_text, task_text=None):
    write(root, MAIN, main_text)
    write(root, PATH, delta_text)
    if task_text is not None:
        write(root, tasks(CHANGE), task_text)
    return specs.read(root, CHANGE)


def _holder(number, kind, statement=None):
    return item(number, statement=statement).replace(f"shop-{kind}-{number}", f"shop-{kind}-1")


def _names(found):
    return [(b.name, b.path) for b in found.blocks]


def _expect_one_problem_beside_an_addition(root, edits, line, subject, fix):
    addition = section("ADDED", item(3)).rstrip("\n")
    found = _preview(root, main(item(1)), f"# Orders\n\n{edits}\n{addition}\n")
    assert _problems(found) == [("delta", PATH, line, subject, fix)]
    assert _names(found) == [("Count 1", MAIN), ("Count 3", PATH)]
    assert found.invalid


# [utest->earnest-req-38]
@pytest.mark.parametrize("name", ["spec.md", "tasks.md"])
@pytest.mark.parametrize("kind", ["link", "pipe"])
def test_a_selected_input_that_is_no_plain_file_is_named(tmp_path, name, kind):
    path = delta(CHANGE, "extra") if name == "spec.md" else tasks(CHANGE)
    write(tmp_path, PATH, section("ADDED", item(1)))
    (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
    if kind == "link":
        (tmp_path / path).symlink_to(tmp_path / PATH)
    else:
        os.mkfifo(tmp_path / path)
    with pytest.raises(specs.SpecsError) as caught:
        specs.read(tmp_path, CHANGE)
    assert str(caught.value) == f"cannot read selected change input {path}: expected an unlinked file"


# [utest->earnest-req-39]
def test_a_removal_section_ends_right_at_the_next_section_without_a_blank_line(tmp_path):
    text = f"## REMOVED Requirements\n- `### Requirement: Count 1`\n## ADDED Requirements\n{item(3)}"
    found = _preview(tmp_path, main(item(1), item(2)), text)
    assert not _problems(found)
    assert _names(found) == [("Count 2", MAIN), ("Count 3", PATH)]


def test_a_replacement_in_the_change_is_not_measured_against_a_heading_line_of_main(tmp_path):
    text = main(item(1)) + "# Notes\n"
    assert text.splitlines()[22] == "# Notes"
    edits = "\n" * 16 + section("MODIFIED", item(1, statement=REVISED)) + section("ADDED", item(2))
    found = _preview(tmp_path, text, edits)
    assert found.blocks[0].line < 23 < found.blocks[1].line
    assert not _problems(found)
    assert not found.invalid


# [utest->earnest-req-39]
@pytest.mark.parametrize("kind", ["req", "scn"])
@pytest.mark.parametrize(("keep", "remove"), [(1, 2), (2, 1)])
@pytest.mark.parametrize("modify_first", [False, True], ids=["remove-first", "modify-first"])
def test_a_reworded_holder_keeps_the_duplicate_id_when_the_other_is_removed(tmp_path, kind, keep, remove, modify_first):
    original = main(item(1), _holder(2, kind))
    removal = section("REMOVED", f"### Requirement: Count {remove}")
    edit = section("MODIFIED", _holder(keep, kind, REVISED))
    found = _preview(tmp_path, original, edit + removal if modify_first else removal + edit)
    assert not found.problems
    assert not found.invalid
    requirement, scenario = found.items
    assert (requirement.name, requirement.statement, scenario.name) == (f"Count {keep}", REVISED, f"Count {keep} works")
    holder = requirement if kind == "req" else scenario
    assert str(holder.id) == f"shop-{kind}-1"
    assert holder.owns_id


# [utest->earnest-req-40]
# [utest->earnest-req-15]
@pytest.mark.parametrize("kind", ["req", "scn"])
def test_removing_both_holders_does_not_free_the_duplicate_id_for_an_addition(tmp_path, kind):
    removal = section("REMOVED", "### Requirement: Count 1", "### Requirement: Count 2")
    edits = removal + section("ADDED", _holder(3, kind))
    found = _preview(tmp_path, main(item(1), _holder(2, kind)), edits)
    identifier = f"shop-{kind}-1"
    line = edits.splitlines().index(f"`{identifier}`") + 1
    assert _problems(found) == [("delta", PATH, line, identifier, OWNER_FIX)]
    assert found.invalid


# [utest->earnest-req-40]
# [utest->earnest-req-15]
def test_an_id_of_a_removed_requirement_cannot_move_to_an_addition(tmp_path):
    edits = section("REMOVED", "### Requirement: Count 1") + section("ADDED", item(1, "Tally"))
    found = _preview(tmp_path, main(item(1), item(2)), edits, "- [ ] Finish orders\n")
    assert _problems(found) == [
        ("delta", PATH, 9, "shop-req-1", OWNER_FIX),
        ("delta", PATH, 15, "shop-scn-1", OWNER_FIX),
    ]
    assert found.invalid


@pytest.mark.parametrize(
    ("edits", "line", "subject", "fix"),
    [
        (f"## Scenario: Second\n\n{STEPS}", 3, "Scenario: Second", SCENARIO_FIX),
        (f"## ADDED Requirements\n\n#### Scenario: Second\n\n{STEPS}", 5, "Scenario: Second", SCENARIO_FIX),
        (f"## ADDED Requirements\n\n##### scenario: Second\n\n{STEPS}", 5, "scenario: Second", SCENARIO_FIX),
        (f"## ADDED Requirements\n\n##### SCENARIO: Second\n\n{STEPS}", 5, "SCENARIO: Second", SCENARIO_FIX),
        ("## RENAMED Requirements\n\n  - From: Count 1  \n", 5, "- From: Count 1", RENAME_FIX),
        ("## RENAMED Requirements\n\n* to ### Requirement: Tally\n", 5, "* to ### Requirement: Tally", RENAME_FIX),
        ("## RENAMED Requirements\n\n- TO: ### Requirement: Tally\n", 5, "Tally", RENAME_FIX),
        ("## RENAMED Requirements\n\n- FROM: ### Requirement: Count 1\n", 5, "Count 1", RENAME_FIX),
    ],
    ids=[
        "scenario-section",
        "scenario-first",
        "scenario-lower-case",
        "scenario-upper-case",
        "rename-from",
        "rename-to",
        "rename-only-to",
        "rename-only-from",
    ],
)
def test_a_malformed_scenario_or_rename_beside_a_valid_edit_is_an_error(tmp_path, edits, line, subject, fix):
    _expect_one_problem_beside_an_addition(tmp_path, edits, line, subject, fix)


def test_a_second_from_leaves_the_first_unpaired_and_takes_the_next_to(tmp_path):
    edits = (
        "## RENAMED Requirements\n- FROM: ### Requirement: Count 1\n"
        "- FROM: ### Requirement: Count 2\n- TO: ### Requirement: Tally\n"
    )
    found = _preview(tmp_path, main(item(1), item(2)), edits)
    assert _problems(found) == [("delta", PATH, 2, "Count 1", RENAME_FIX)]
    assert _names(found) == [("Count 1", MAIN), ("Tally", MAIN)]


# [utest->earnest-req-15]
@pytest.mark.parametrize(
    ("edits", "line", "subject", "fix"),
    [
        (
            "## ADDED Requirements\n\n### Second\n",
            5,
            "Second",
            "write a requirement heading as `### Requirement: <name>`",
        ),
        (
            "## MODIFED Requirements\n### Requirement: Second ##\n",
            4,
            "Second",
            "replace `MODIFED Requirements` with ADDED, MODIFIED, REMOVED or RENAMED Requirements",
        ),
        ("## REMOVED Requirements\n\n- ### Count 1\n", 5, "- ### Count 1", REMOVAL_FIX),
        ("## REMOVED Requirements\n\n  `### Count 1`  \n", 5, "`### Count 1`", REMOVAL_FIX),
    ],
    ids=["plain-heading", "misspelled-section", "removal-bullet", "removal-code"],
)
def test_a_heading_that_no_edit_can_use_gets_the_heading_to_write(tmp_path, edits, line, subject, fix):
    _expect_one_problem_beside_an_addition(tmp_path, edits, line, subject, fix)


@pytest.mark.parametrize("end", ["", "\n", "\n\nSome notes.\n"], ids=["last-character", "last-line", "text"])
@pytest.mark.parametrize("blocks", [(), (item(1),)], ids=["no-requirement", "one-requirement"])
def test_an_addition_behind_a_top_level_heading_of_main_is_an_error_at_that_heading(tmp_path, blocks, end):
    text = main(*blocks) + "# Notes" + end
    found = _preview(tmp_path, text, section("ADDED", item(2)))
    line = text.splitlines().index("# Notes") + 1
    fix = "use a level-two heading so additions stay inside the Requirements section after archive"
    assert _problems(found) == [("delta", MAIN, line, "Notes", fix)]


def test_a_top_level_heading_after_an_addition_is_reported_with_its_fix(tmp_path):
    found = _preview(tmp_path, main(item(1)), section("ADDED", item(2)) + "# Notes\n")
    assert _problems(found) == [("delta", PATH, 17, "Notes", TOP_LEVEL_FIX)]


# [utest->earnest-req-41]
@pytest.mark.parametrize(
    ("text", "unfinished"),
    [
        ("---\nowner: orders\n- [ ] Example\n---\n- [x] Done\n", False),
        ("- [x] Start orders\n\nNotes:\n\n    - [ ] Sample only\n", False),
        ("- [x] Start orders\n  in two steps\n    - [ ] Finish orders\n", True),
    ],
    ids=["front-matter", "code-after-a-paragraph", "child-after-a-wrapped-line"],
)
def test_only_a_task_that_a_reader_sees_as_open_leaves_the_change_unfinished(tmp_path, text, unfinished):
    assert _preview(tmp_path, main(item(1)), section("ADDED", item(2)), text).unfinished is unfinished


def test_a_requirement_repeated_without_a_change_gets_no_pending_note(tmp_path):
    bare = item(1).partition("#### Scenario")[0]
    edits = section("MODIFIED", bare, item(2, statement=REVISED))
    found = _preview(tmp_path, main(bare, item(2)), edits, "- [ ] Finish orders\n")
    assert _names(found) == [("Count 1", MAIN), ("Count 2", PATH)]
    gaps = {f.subject: f.rule for f in structural.check(build_index(found, [])) if f.subject.startswith("shop-req")}
    assert (gaps["shop-req-1"], gaps["shop-req-2"]) == ("earnest/gap", "earnest/pending")


# [utest->earnest-req-10]
@pytest.mark.parametrize("kind", ["req", "scn"])
def test_rewording_one_holder_without_removing_the_other_still_reports_a_duplicate(tmp_path, kind):
    edits = section("MODIFIED", item(1, statement=REVISED))
    found = _preview(tmp_path, main(item(1), _holder(2, kind)), edits)
    assert found.invalid
    conflicts = [f for f in structural.check(build_index(found, [])) if f.rule == "earnest/duplicate"]
    assert [(f.level, f.subject) for f in conflicts] == [("error", f"shop-{kind}-1")]


# [utest->earnest-req-10]
def test_the_id_to_write_counts_a_number_in_the_leading_block_of_a_main_spec(tmp_path):
    text = "---\nowner: orders\n`shop-req-50`\n---\n" + main(item(1), item(2).replace("`shop-req-2`\n\n", ""))
    write(tmp_path, MAIN, text)
    (problem,) = specs.read(tmp_path).problems
    assert problem.rule == "no-id"
    assert "`shop-req-51`" in problem.fix


# [utest->earnest-req-30]
OTHER = "openspec/specs/b/spec.md"
SPEC_NAMED_FOLDER = "openspec/specs/c/spec.md"


@pytest.fixture
def repo(files_repo):
    text = HEAD + requirement("shop-req-9", "shop-scn-9")
    files = {
        SPEC: HEAD + requirement(),
        OTHER: HEAD + requirement("shop-req-2", "shop-scn-2"),
        "openspec/specs/X/spec.md": HEAD + requirement("shop-req-3", "shop-scn-3"),
        f"{SPEC_NAMED_FOLDER}/notes.md": text,
        "openspec/specs/.hidden/spec.md": text,
        "openspec/notes/spec.md": text,
    }
    return commit_all(files_repo(files))


def _ids(answers):
    return [None if items is None else [str(i.id) for i in items] for items in answers]


def test_old_text_comes_only_from_a_visible_spec_at_a_full_commit_id(repo):
    commit = git(repo, "rev-parse", "HEAD").strip()
    refused = [
        (commit, SPEC_NAMED_FOLDER),
        (commit, "openspec/notes/spec.md"),
        (commit, "openspec/specs/.hidden/spec.md"),
        (commit, "openspec/specs/none/spec.md"),
        (commit, "openspec/specs/a\n/spec.md"),
        ("HEAD", SPEC),
    ]
    asked = [(commit, SPEC), *refused, (commit, OTHER), (commit, "openspec/specs/X/spec.md")]
    assert _ids(specs.items_at(repo, asked)) == [
        ["shop-req-1", "shop-scn-1"],
        *[None] * len(refused),
        ["shop-req-2", "shop-scn-2"],
        ["shop-req-3", "shop-scn-3"],
    ]
    assert specs.items_at(repo, [("HEAD", SPEC)]) == (None,)


def test_old_text_is_found_in_a_folder_with_an_odd_name(files_repo):
    path = f"openspec/specs/{ODD}/spec.md"
    repo = commit_all(files_repo({path: HEAD + requirement()}))
    assert _ids(specs.items_at(repo, [(specs.head(repo), path)])) == [["shop-req-1", "shop-scn-1"]]


def test_git_variables_of_a_run_already_going_do_not_choose_the_repository(repo, tmp_path, monkeypatch):
    commit = git(repo, "rev-parse", "HEAD").strip()
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "absent"))
    assert specs.head(repo) == commit
    assert _ids(specs.items_at(repo, [(commit, SPEC)])) == [["shop-req-1", "shop-scn-1"]]


@pytest.mark.parametrize(
    "script",
    [
        '"$REAL" "$@"; exit 1',
        "echo 'abc blob 99'",
        "printf 'abc  blob 3\\nabc\\nabc  blob 3\\nabc\\n'",
        "echo 'abc blob 3'; printf abcd",
        "printf 'abc missing'",
        "printf ''",
    ],
    ids=["failed", "short", "two-spaces", "no-line-end", "cut-off", "empty"],
)
def test_a_failed_or_broken_answer_gives_no_old_text(repo, tmp_path, monkeypatch, script):
    commit = git(repo, "rev-parse", "HEAD").strip()
    put_git(monkeypatch, tmp_path / "bin", script)
    assert specs.items_at(repo, [(commit, SPEC), (commit, OTHER)]) == (None, None)


def test_git_that_answers_too_late_gives_no_old_text(repo, tmp_path, monkeypatch):
    commit = git(repo, "rev-parse", "HEAD").strip()
    put_git(monkeypatch, tmp_path / "bin", 'sleep 0.5; exec "$REAL" "$@"')
    monkeypatch.setattr(specs, "GIT_TIMEOUT", 0.05)
    assert specs.items_at(repo, [(commit, SPEC)]) == (None,)


@pytest.mark.parametrize(
    ("path", "scope"),
    [
        (delta("other"), f"change:{CHANGE}"),
        (PATH, "main"),
        ("openspec/specs/.hidden/spec.md", "main"),
        ("openspec/specs//spec.md", "main"),
        ("openspec/specs/a\nb/spec.md", "main"),
        ("openspec/notes/spec.md", "main"),
    ],
)
def test_no_old_text_is_looked_for_outside_the_selected_scope(path, scope):
    assert specs.history_paths(path, scope) == ()


def test_old_text_of_a_change_is_looked_for_in_main_and_in_that_change():
    assert specs.history_paths(PATH, f"change:{CHANGE}") == (MAIN, PATH)
    assert specs.history_paths("openspec/specs/X/spec.md", "main") == ("openspec/specs/X/spec.md",)
