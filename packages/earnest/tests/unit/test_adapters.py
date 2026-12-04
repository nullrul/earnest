"""Tests for earnest.adapters: the folder walk, the adapter picked by suffix, and how a file's bytes are read."""

import os

import pytest

from earnest import adapters
from earnest.index import Line
from tests.sarif import write


TAG = "# [impl->shop-req-1~1]\n"


def test_only_python_and_typescript_files_are_read(tmp_path):
    files = {
        "a.md": "[impl->shop-req-1~1]\n",
        "b.py": TAG + "x = 1\n",
        "c.ts": "// [impl->shop-req-1~1]\n",
        "d.mts": "// [impl->shop-req-1~1]\n",
        "e.cts": "// [impl->shop-req-1~1]\n",
        "f.tsx": "// [impl->shop-req-1~1]\n",
        "g.feature": "@shop-scn-1~1\nScenario: S\n",
        "h.txt": "[impl->shop-req-1~1]\n",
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
    ]


@pytest.mark.parametrize(
    "tag", ["# [impl->shop-req-1~1]", "# [impl->shop-req-1]", "# [impl->shop-scn-1]", "# [impl->req~login~1]"]
)
def test_a_file_with_a_mark_of_an_id_is_read_even_when_its_tag_is_malformed(tmp_path, tag):
    (tmp_path / "a.py").write_text(f"{tag}\nx = 1\n", encoding="utf-8")
    assert [source.path for source in adapters.scan(tmp_path)] == ["a.py"]


def test_a_code_file_with_no_mark_of_an_id_is_skipped(tmp_path):
    (tmp_path / "a.py").write_text("# [impl->shop]\nx = 1\n", encoding="utf-8")
    assert adapters.scan(tmp_path) == []


def test_a_byte_order_mark_is_dropped(tmp_path):
    (tmp_path / "a.py").write_bytes(b"\xef\xbb\xbf" + TAG.encode())
    (source,) = adapters.scan(tmp_path)
    assert source.lines == (Line(1, "# [impl->shop-req-1~1]"),)


def test_a_binary_file_is_skipped(tmp_path):
    (tmp_path / "a.ts").write_bytes(b"// [impl->shop-req-1~1]\n\0\n")
    assert adapters.scan(tmp_path) == []


def test_text_that_is_not_utf_8_keeps_its_lines_with_replacement_characters(tmp_path):
    (tmp_path / "a.py").write_bytes(b"# Caf\xe9\n\n# [impl->shop-req-1~1]\n")
    (source,) = adapters.scan(tmp_path)
    assert source.lines == (Line(1, "# Caf�"), Line(3, "# [impl->shop-req-1~1]"))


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


def test_source_carries_line_count_as_git_counts_it(tmp_path):
    files = {"a.py": b"# ~\n# ~\n", "b.py": b"# ~\n# ~", "c.py": b"# ~\r# ~\n"}
    for name, data in files.items():
        (tmp_path / name).write_bytes(data)
    counts = {source.path: source.line_count for source in adapters.scan(tmp_path)}
    assert counts == {"a.py": 2, "b.py": 2, "c.py": 1}


def test_source_code_lines_are_the_lines_that_hold_code(tmp_path):
    files = {"a.py": TAG + "x = 1\n", "a.ts": "// [impl->shop-req-1~1]\nlet x = 1;\n"}
    for name, text in files.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    found = {source.path: source.code_lines for source in adapters.scan(tmp_path)}
    assert found == {"a.py": {2}, "a.ts": {2}}
