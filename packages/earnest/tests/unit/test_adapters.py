"""Tests for earnest.adapters: the folder walk, the adapter picked by suffix, and how a file's bytes are read."""

import hashlib
import os

import pytest

from earnest import adapters
from earnest.index import COMMENT, GHERKIN, MARKDOWN, Line
from tests.sarif import write


def test_each_suffix_gets_its_adapter_and_other_files_are_skipped(tmp_path):
    files = {
        "a.md": "`req~a~1`\n",
        "b.py": "# [impl->req~a~1]\nx = 1\n",
        "c.ts": "// [impl->req~a~1]\n",
        "d.mts": "// [impl->req~a~1]\n",
        "e.cts": "// [impl->req~a~1]\n",
        "f.tsx": "// [impl->req~a~1]\n",
        "g.feature": "@stest:feat~f~1\nScenario: S\n",
        "h.txt": "[impl->req~a~1]\n",
    }
    for name, text in files.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    sources = adapters.scan(tmp_path)
    assert [(source.path, source.surface, len(source.lines)) for source in sources] == [
        ("a.md", MARKDOWN, 1),
        ("b.py", COMMENT, 1),
        ("c.ts", COMMENT, 1),
        ("d.mts", COMMENT, 1),
        ("e.cts", COMMENT, 1),
        ("f.tsx", COMMENT, 1),
        ("g.feature", GHERKIN, 1),
    ]


def test_a_byte_order_mark_is_dropped(tmp_path):
    (tmp_path / "a.md").write_bytes(b"\xef\xbb\xbf`req~a~1`\n")
    (source,) = adapters.scan(tmp_path)
    assert source.lines == (Line(1, "`req~a~1`"),)


def test_a_binary_file_is_skipped(tmp_path):
    (tmp_path / "a.ts").write_bytes(b"// [impl->req~a~1]\n\0\n")
    assert adapters.scan(tmp_path) == []


def test_text_that_is_not_utf_8_keeps_its_lines_with_replacement_characters(tmp_path):
    (tmp_path / "a.md").write_bytes(b"# Caf\xe9\n\n`req~a~1`\n")
    (source,) = adapters.scan(tmp_path)
    assert source.lines == (Line(1, "# Caf\ufffd"), Line(2, ""), Line(3, "`req~a~1`"))


def test_a_symlink_is_not_scanned(tmp_path):
    (tmp_path / "CLAUDE.md").write_text("`req~a~1`\n", encoding="utf-8")
    (tmp_path / "AGENTS.md").symlink_to("CLAUDE.md")
    assert [source.path for source in adapters.scan(tmp_path)] == ["CLAUDE.md"]


def test_a_named_pipe_is_not_scanned(tmp_path):
    (tmp_path / "a.py").write_text("# [impl->req~a~1]\n", encoding="utf-8")
    os.mkfifo(tmp_path / "b.py")  # a read of it would wait for a writer that never comes
    assert [source.path for source in adapters.scan(tmp_path)] == ["a.py"]


def plant(root, *paths):
    """Write each path under root as a file holding one tag line."""
    for path in paths:
        write(root, path, "# [impl->req~a~1]\n")


def test_walk_gives_the_paths_of_all_files_sorted_as_whole_paths(tmp_path):
    plant(tmp_path, "top.ts", "a/x.py", "a-b/x.py", ".github/ci.yml", "docs/a b.md", "src/n\u00e9.py", "a/b/[1].py")
    assert adapters.walk(tmp_path, lambda _: False) == [
        ".github/ci.yml",
        "a-b/x.py",
        "a/b/[1].py",
        "a/x.py",
        "docs/a b.md",
        "src/n\u00e9.py",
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
    plant(root, "openspec/specs/a.md", "src/a.py")
    assert [source.path for source in adapters.scan(root)] == ["openspec/specs/a.md", "src/a.py"]


def test_source_digest_is_of_the_raw_bytes_even_with_bad_utf8(tmp_path):
    data = b"# Caf\xe9\n\n`req~a~1`\n"
    (tmp_path / "a.md").write_bytes(data)
    (source,) = adapters.scan(tmp_path)
    assert source.digest == "sha256:" + hashlib.sha256(data).hexdigest()


def test_source_carries_line_count_as_git_counts_it(tmp_path):
    files = {"a.md": b"one\ntwo\n", "b.md": b"one\ntwo", "c.md": b"a\rb\n", "d.md": b""}
    for name, data in files.items():
        (tmp_path / name).write_bytes(data)
    counts = {source.path: source.line_count for source in adapters.scan(tmp_path)}
    assert counts == {"a.md": 2, "b.md": 2, "c.md": 1, "d.md": 0}


def test_source_code_lines_are_set_for_comment_surfaces_only(tmp_path):
    files = {
        "a.py": "# [impl->req~a~1]\nx = 1\n",
        "a.ts": "// [impl->req~a~1]\nlet x = 1;\n",
        "a.feature": "@stest:feat~f~1\nScenario: S\n",
        "a.md": "`req~a~1`\n",
    }
    for name, text in files.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    found = {source.path: source.code_lines for source in adapters.scan(tmp_path)}
    assert found == {"a.py": {2}, "a.ts": {2}, "a.feature": {2}, "a.md": frozenset()}
