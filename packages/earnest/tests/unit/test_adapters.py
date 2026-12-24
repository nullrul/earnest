"""Tests for earnest.adapters: the folder walk, the adapter picked by suffix, and how a file's bytes are read."""

import os

import pytest

from earnest import adapters
from earnest.index import Line
from tests.sarif import write


TAG = "# [utest->shop-req-1]\n"


def test_only_python_typescript_and_feature_files_are_read(tmp_path):
    files = {
        "a.md": "[utest->shop-req-1]\n",
        "b.py": TAG + "x = 1\n",
        "c.ts": "// [utest->shop-req-1]\n",
        "d.mts": "// [utest->shop-req-1]\n",
        "e.cts": "// [utest->shop-req-1]\n",
        "f.tsx": "// [utest->shop-req-1]\n",
        "g.feature": "Feature: Orders\n  @shop-scn-1\n  Scenario: S\n    Then an order is placed\n",
        "h.txt": "[utest->shop-req-1]\n",
    }
    for name, text in files.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    sources = adapters.scan(tmp_path)
    assert [(source.path, len(source.lines)) for source in sources] == [
        ("b.py", 1),
        ("c.ts", 1),
        ("d.mts", 1),
        ("e.cts", 1),
        ("f.tsx", 1),
        ("g.feature", 0),
    ]


def test_unmarked_feature_keeps_both_heading_forms_and_their_steps(tmp_path):
    path = "tests/notes.feature"
    write(
        tmp_path,
        path,
        """Feature: Notes

  Scenario: Add a note
    When I add a note
    Then it is visible

  Example: Delete a note
    When I delete a note
    Then it disappears
""",
    )
    (source,) = adapters.scan(tmp_path)
    assert source.path == path
    assert [(s.path, s.line, s.title, s.tags) for s in source.scenarios] == [
        (path, 3, "Add a note", ()),
        (path, 7, "Delete a note", ()),
    ]
    assert [(e.line, e.title, e.steps) for s in source.scenarios for e in s.examples] == [
        (3, "Add a note", ("I add a note", "it is visible")),
        (7, "Delete a note", ("I delete a note", "it disappears")),
    ]


def test_a_claim_without_a_title_keeps_direct_repeated_and_malformed_tags_at_their_lines(tmp_path):
    write(
        tmp_path,
        "orders.feature",
        """@shop-scn-9
Feature: Orders

  @shop-scn-1 @shop-scn-1
  # @shop-scn-8
  @shop-scn-1 @shop-scn-02 @shop-scn-3~1 @shop-req-4
  Scenario:
    Then an order is placed
""",
    )
    (source,) = adapters.scan(tmp_path)
    (claim,) = source.scenarios
    assert (claim.path, claim.line, claim.title) == ("orders.feature", 7, "")
    assert claim.tags == (
        Line(4, "shop-scn-1"),
        Line(4, "shop-scn-1"),
        Line(6, "shop-scn-1"),
        Line(6, "shop-scn-02"),
        Line(6, "shop-scn-3~1"),
        Line(6, "shop-req-4"),
    )


@pytest.mark.parametrize("delimiter", ['"""', "```"])
def test_comments_doc_strings_and_tables_cannot_claim_scenarios_or_add_steps(tmp_path, delimiter):
    write(
        tmp_path,
        "notes.feature",
        f"""Feature: Notes
  # Scenario: In a comment
  # @shop-scn-7
  @shop-scn-2
  Scenario: Store text
    Given the text
      {delimiter}
      @shop-scn-3
      Scenario: In a note
      Then an invented step
      {delimiter}
    And the labels
      | label                |
      | @shop-scn-4          |
      | Scenario: In a table |
      | Then another step    |
    Then the note is saved
  Scenario: Next
    Then the note is visible
""",
    )
    (source,) = adapters.scan(tmp_path)
    stored, following = source.scenarios
    assert (stored.title, stored.tags) == ("Store text", (Line(4, "shop-scn-2"),))
    (example,) = stored.examples
    assert example.steps == ("the text", "the labels", "the note is saved")
    assert (following.line, following.title, following.tags) == (18, "Next", ())


@pytest.mark.parametrize("delimiter", ['"""', "```"])
def test_a_quoted_feature_description_cannot_hide_an_untagged_case(tmp_path, delimiter):
    write(
        tmp_path,
        "notes.feature",
        f"""Feature: Notes
  {delimiter}Help text{delimiter}
  Scenario: Store text
    Given the text
      {delimiter}text
      @shop-scn-3
      Scenario: Inside the text
      Then an invented step
      {delimiter}
    Then the note is saved
  @shop-scn-2
  Scenario: Read text
    Then the note is visible
""",
    )
    (source,) = adapters.scan(tmp_path)
    assert [(s.line, s.title, s.tags) for s in source.scenarios] == [
        (3, "Store text", ()),
        (12, "Read text", (Line(11, "shop-scn-2"),)),
    ]
    (example,) = source.scenarios[0].examples
    assert example.steps == ("the text", "the note is saved")


@pytest.mark.parametrize("heading", ["Scenario Outline", "Scenario Template"])
def test_outline_renders_background_title_and_steps_for_each_row_of_both_examples_blocks(tmp_path, heading):
    write(
        tmp_path,
        "count.feature",
        f"""Feature: Counters
  Background:
    Given the <side> counter
    And a member

  @shop-scn-5
  {heading}: Read <side>
    When I read <side>
    Then I see <count>

    Examples: Front
      | side  | count |
      | left  | 1     |
      | right | 2     |

    @shop-scn-6
    Examples: Back
      | side | count |
      | rear | 3     |
""",
    )
    (source,) = adapters.scan(tmp_path)
    (outline,) = source.scenarios
    assert (outline.path, outline.line, outline.title) == ("count.feature", 7, "Read <side>")
    assert outline.tags == (Line(6, "shop-scn-5"),)
    assert [(e.line, e.title, e.steps) for e in outline.examples] == [
        (13, "Read left", ("the left counter", "a member", "I read left", "I see 1")),
        (14, "Read right", ("the right counter", "a member", "I read right", "I see 2")),
        (19, "Read rear", ("the rear counter", "a member", "I read rear", "I see 3")),
    ]


def test_features_follow_the_same_project_boundaries_as_code(tmp_path):
    feature = "Feature: Orders\n  @shop-scn-1\n  Scenario: Place an order\n    Then an order is placed\n"
    for folder in ("tests", ".hidden", "build", "dist", "node_modules", "mutants", "env", "nested", "src/mutants"):
        write(tmp_path, f"{folder}/orders.feature", feature)
    write(tmp_path, "env/pyvenv.cfg", "home = /usr/bin\n")
    (tmp_path / "nested/openspec").mkdir()
    (tmp_path / "copy.feature").symlink_to("tests/orders.feature")
    (tmp_path / "binary.feature").write_bytes(feature.encode() + b"\0")
    found = adapters.scan(tmp_path)
    assert [s.path for s in found if s.scenarios] == ["src/mutants/orders.feature", "tests/orders.feature"]
    assert [s.path for s in found if s.problems] == ["binary.feature"]


@pytest.mark.parametrize("tag", ["# [utest->shop-req-1]", "# [utest->shop-scn-1]"])
def test_a_file_with_a_mark_of_an_id_is_read_even_when_its_tag_is_malformed(tmp_path, tag):
    (tmp_path / "a.py").write_text(f"{tag}\nx = 1\n", encoding="utf-8")
    assert [source.path for source in adapters.scan(tmp_path)] == ["a.py"]


def test_a_code_file_with_no_mark_of_an_id_is_skipped(tmp_path):
    (tmp_path / "a.py").write_text("# [utest->shop]\nx = 1\n", encoding="utf-8")
    assert adapters.scan(tmp_path) == []


def test_a_byte_order_mark_is_dropped(tmp_path):
    (tmp_path / "a.py").write_bytes(b"\xef\xbb\xbf" + TAG.encode())
    (source,) = adapters.scan(tmp_path)
    assert source.lines == (Line(1, "# [utest->shop-req-1]"),)


def test_a_binary_file_is_skipped(tmp_path):
    (tmp_path / "a.ts").write_bytes(b"// [utest->shop-req-1]\n\0\n")
    assert adapters.scan(tmp_path) == []


def test_text_that_is_not_utf_8_keeps_its_lines_with_replacement_characters(tmp_path):
    (tmp_path / "a.py").write_bytes(b"# Caf\xe9\n\n# [utest->shop-req-1]\n")
    (source,) = adapters.scan(tmp_path)
    assert source.lines == (Line(1, "# Caf�"), Line(3, "# [utest->shop-req-1]"))


def test_a_symlink_is_not_scanned(tmp_path):
    (tmp_path / "a.py").write_text(TAG, encoding="utf-8")
    (tmp_path / "b.py").symlink_to("a.py")
    assert [source.path for source in adapters.scan(tmp_path)] == ["a.py"]


def test_a_named_pipe_is_not_scanned(tmp_path):
    (tmp_path / "a.py").write_text(TAG, encoding="utf-8")
    os.mkfifo(tmp_path / "b.py")  # a read of it would wait for a writer that never comes
    assert [source.path for source in adapters.scan(tmp_path)] == ["a.py"]


def plant(root, *paths):
    """Write each path under root as a file holding one tag line."""
    for path in paths:
        write(root, path, TAG)


def test_walk_gives_the_paths_of_all_files_sorted_as_whole_paths(tmp_path):
    plant(tmp_path, "top.ts", "a/x.py", "a-b/x.py", ".github/ci.yml", "docs/a b.md", "src/né.py", "a/b/[1].py")
    assert adapters.walk(tmp_path, lambda _: False) == [
        ".github/ci.yml",
        "a-b/x.py",
        "a/b/[1].py",
        "a/x.py",
        "docs/a b.md",
        "src/né.py",
        "top.ts",
    ]


def test_walk_leaves_out_the_folders_it_is_told_to_and_never_the_root(tmp_path):
    root = tmp_path / "skip"
    plant(root, "a.py", "skip/b.py", "c/skip/d.py", "c/e.py")
    assert adapters.walk(root, lambda folder: folder.name == "skip") == ["a.py", "c/e.py"]


def test_walk_lists_a_symlink_to_a_folder_and_does_not_enter_it(tmp_path):
    plant(tmp_path, "a/x.py")
    (tmp_path / "a" / "loop").symlink_to(tmp_path)
    assert adapters.walk(tmp_path, lambda _: False) == ["a/loop", "a/x.py"]


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads any folder")
def test_walk_raises_on_a_folder_it_cannot_read_and_names_it(tmp_path):
    plant(tmp_path, "a.py", "locked/b.py")
    (tmp_path / "locked").chmod(0o000)
    try:
        with pytest.raises(PermissionError, match="locked"):
            adapters.walk(tmp_path, lambda _: False)
    finally:
        (tmp_path / "locked").chmod(0o755)


def test_source_carries_line_count_as_git_counts_it(tmp_path):
    files = {"a.py": b"# -req-\n# -req-\n", "b.py": b"# -req-\n# -req-", "c.py": b"# -req-\r# -req-\n"}
    for name, data in files.items():
        (tmp_path / name).write_bytes(data)
    counts = {source.path: source.line_count for source in adapters.scan(tmp_path)}
    assert counts == {"a.py": 2, "b.py": 2, "c.py": 1}


def test_source_code_lines_are_the_lines_that_hold_code(tmp_path):
    files = {"a.py": TAG + "x = 1\n", "a.ts": "// [utest->shop-req-1]\nlet x = 1;\n"}
    for name, text in files.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    found = {source.path: source.code_lines for source in adapters.scan(tmp_path)}
    assert found == {"a.py": {2}, "a.ts": {2}}


# [utest->earnest-req-8]
@pytest.mark.parametrize("folder", [".agent", "node_modules", "build", "dist", "env", "shop"])
@pytest.mark.parametrize("above", ["", "packages/app/"])
def test_scan_leaves_out_generated_folders_and_nested_projects(tmp_path, above, folder):
    plant(tmp_path, "src/builder/a.py", f"{above}kept.py", f"{above}{folder}/b.py", f"{above}{folder}/src/c.py")
    if folder == "env":  # a virtual environment, whatever its name
        write(tmp_path, f"{above}env/pyvenv.cfg", "home = /usr/bin\n")
    if folder == "shop":
        (tmp_path / above / "shop" / "openspec").mkdir()
    assert [source.path for source in adapters.scan(tmp_path)] == sorted([f"{above}kept.py", "src/builder/a.py"])


def test_scan_leaves_out_mutants_only_at_the_top_of_the_project(tmp_path):
    plant(tmp_path, "mutants/src/a.py", "src/mutants/a.py")
    assert [source.path for source in adapters.scan(tmp_path)] == ["src/mutants/a.py"]


def test_scan_reads_the_project_it_is_given_with_its_own_openspec_folder(tmp_path):
    root = tmp_path / "build"
    plant(root, "openspec/tools/a.py", "src/a.py")
    assert [source.path for source in adapters.scan(root)] == ["openspec/tools/a.py", "src/a.py"]
