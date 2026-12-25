import os
from pathlib import Path

import pytest

from earnest import adapters
from earnest.adapters import gherkin
from earnest.index import build_index
from earnest.specs import Specs
from tests.sarif import write


TAG = "# [utest->shop-req-1]\n"


def paths(root):
    return [source.path for source in adapters.scan(root)]


def links(root):
    index = build_index(Specs(), adapters.scan(root))
    return [(link.path, link.line, str(link.target)) for link in index.links]


# [utest->earnest-req-8]
@pytest.mark.parametrize(
    "settings", ["[pytest\n", "[pytest]\n", "pytest = 1\n"], ids=["not-toml", "no-folder", "not-a-table"]
)
def test_a_settings_file_that_names_no_test_folder_stops_no_file_from_being_read(tmp_path, settings):
    write(tmp_path, "earnest.toml", settings)
    write(tmp_path, "src/a.py", TAG)
    write(tmp_path, "tests/a.feature", "Feature: Orders\n")
    write(tmp_path, "mutants/src/a.py", TAG)
    assert paths(tmp_path) == ["src/a.py", "tests/a.feature"]


# [utest->earnest-req-8]
def test_only_the_folders_below_the_project_decide_whether_a_file_is_read(tmp_path):
    root = tmp_path / ".hidden/build/project"
    write(root, "openspec/specs/orders/spec.md", "")
    write(root, "app/openspec/specs/orders/spec.md", "")
    write(root, "earnest.toml", '[pytest]\nfolder = "lib"\n')
    read, left_out = ["a.py", "lib/a.py", "lib/sub/mutants/a.py"], ["app/a.py", "app/sub/a.py", "lib/mutants/a.py"]
    for path in (*read, *left_out, "lib/.hidden/a.py"):
        write(root, path, TAG)
    assert paths(root) == read
    assert [
        path for path in (*read, *left_out, "lib/.hidden/a.py") if adapters.in_scanned_folder(root, Path(path))
    ] == read


# [utest->earnest-req-1]
# [utest->earnest-req-8]
def test_a_subfolder_that_cannot_be_listed_stops_the_scan_instead_of_being_left_out(tmp_path, monkeypatch):
    write(tmp_path, "locked/a.py", TAG)
    listing = os.scandir

    def refuse(path):  # root reads any folder, so a mode change would not do
        if Path(path).name == "locked":
            raise PermissionError(13, "Permission denied", str(path))
        return listing(path)

    monkeypatch.setattr(os, "scandir", refuse)
    with pytest.raises(PermissionError, match="locked"):
        adapters.scan(tmp_path)


# [utest->earnest-req-1]
# [utest->earnest-req-8]
def test_a_byte_order_mark_or_a_byte_that_is_not_utf_8_hides_no_link(tmp_path):
    (tmp_path / "a.py").write_bytes(b"\xef\xbb\xbf# [utest->shop-req-1]\n# caf\xe9 [utest->shop-req-2]\n")
    (tmp_path / "b.feature").write_bytes(b"\xef\xbb\xbfFeature: F\n@shop-scn-1\nScenario: Caf\xe9\n")
    assert links(tmp_path) == [("a.py", 1, "shop-req-1"), ("a.py", 2, "shop-req-2")]
    (scenario,) = [case for source in adapters.scan(tmp_path) for case in source.scenarios]
    assert [tag.text for tag in scenario.tags] == ["shop-scn-1"]


# [utest->earnest-req-1]
@pytest.mark.parametrize(
    ("after", "line"),
    [
        ('# [utest->shop-req-9]\nx = """\n', 1),
        ("# [utest->shop-req-9]\nif x:\n        y\n    z\n", 1),
        ("x = 1\r# [utest->shop-req-9]\n", 1),
    ],
    ids=["open-string", "bad-indent", "lone-carriage-return"],
)
def test_a_tag_is_found_at_its_line_in_a_file_that_is_being_edited(tmp_path, after, line):
    (tmp_path / "a.py").write_bytes(after.encode())
    assert links(tmp_path) == [("a.py", line, "shop-req-9")]


FEATURE_TEXT = '''
Feature: Orders
  """
  A description that is quoted hides nothing.

  @shop-scn-1 # replaces @shop-scn-7
  # kept for history
  Scenario: Pay
    Given an order
      """json
      @shop-scn-8
      Scenario: inside a doc string
      """
    Then the order
      ```
      Scenario: inside a fence
      ```

  @shop-scn-2
  Scenario: Cancel
    """
    Given an order

  @shop-scn-3
  Scenario: Ship
'''


# [utest->earnest-req-1]
def test_each_scenario_and_tag_of_a_feature_file_is_read_at_its_own_line():
    found = gherkin.scan("tests/orders.feature", FEATURE_TEXT).scenarios
    assert [(case.path, case.line, case.title, [(tag.number, tag.text) for tag in case.tags]) for case in found] == [
        ("tests/orders.feature", 8, "Pay", [(6, "shop-scn-1")]),
        ("tests/orders.feature", 20, "Cancel", [(19, "shop-scn-2")]),
        ("tests/orders.feature", 25, "Ship", [(24, "shop-scn-3")]),
    ]
