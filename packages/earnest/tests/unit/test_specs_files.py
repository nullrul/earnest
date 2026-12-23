"""Tests for earnest.specs: which files of a folder the spec reader reads, and when it cannot read the folder (C1)."""

import os
import signal

import pytest

from earnest import specs
from tests.spec_text import HEAD, SPEC, requirement


@pytest.mark.skipif(os.name == "nt", reason="symlinks")
def test_a_symlinked_spec_is_read_like_any_spec(files_repo):
    repo = files_repo({SPEC: HEAD + requirement(), "outside/spec.md": HEAD + requirement("shop-req-9", "shop-scn-9")})
    (repo / "openspec/specs/b").mkdir()
    (repo / "openspec/specs/b/spec.md").symlink_to(repo / "outside/spec.md")
    assert [str(item.id) for item in specs.read(repo).items] == [
        "shop-req-1",
        "shop-scn-1",
        "shop-req-9",
        "shop-scn-9",
    ]


@pytest.mark.skipif(os.name == "nt", reason="symlinks")
def test_a_linked_folder_is_not_followed(files_repo):
    repo = files_repo({SPEC: HEAD + requirement(), "outside/c/spec.md": HEAD + requirement("shop-req-9", "shop-scn-9")})
    (repo / "openspec/specs/linked").symlink_to(repo / "outside", target_is_directory=True)
    assert [str(item.id) for item in specs.read(repo).items] == ["shop-req-1", "shop-scn-1"]


@pytest.mark.skipif(os.name == "nt", reason="symlinks")
def test_a_linked_specs_folder_is_read_like_a_folder(files_repo):
    repo = files_repo({"openspec/changes/add-x/proposal.md": "# Add x\n", "shared/a/spec.md": HEAD + requirement()})
    (repo / "openspec/specs").symlink_to(repo / "shared", target_is_directory=True)
    assert [(item.path, str(item.id)) for item in specs.read(repo).items] == [
        (SPEC, "shop-req-1"),
        (SPEC, "shop-scn-1"),
    ]


@pytest.fixture
def alarm():
    """Stop a test that waits: the alarm interrupts an open or a read that would block for ever."""

    def stop(*_):
        pytest.fail("the read waited for a pipe")

    before = signal.signal(signal.SIGALRM, stop)
    signal.alarm(5)
    yield
    signal.alarm(0)
    signal.signal(signal.SIGALRM, before)


@pytest.mark.skipif(os.name == "nt", reason="pipes")
@pytest.mark.usefixtures("alarm")
@pytest.mark.parametrize("linked", [False, True])
def test_a_pipe_named_spec_md_holds_no_text_and_is_not_waited_for(files_repo, linked):
    repo = files_repo({SPEC: HEAD + requirement()})
    file = repo / "openspec/specs/b/spec.md"
    file.parent.mkdir()
    os.mkfifo(repo / "pipe" if linked else file)
    if linked:
        file.symlink_to(repo / "pipe")
    assert [str(item.id) for item in specs.read(repo).items] == ["shop-req-1", "shop-scn-1"]


@pytest.mark.skipif(os.name == "nt", reason="symlinks")
def test_a_broken_symlinked_spec_stops_the_read_like_an_unreadable_one(files_repo):
    repo = files_repo({SPEC: HEAD + requirement()})
    (repo / "openspec/specs/b").mkdir()
    (repo / "openspec/specs/b/spec.md").symlink_to(repo / "outside/missing.md")
    with pytest.raises(OSError, match=r"openspec/specs/b/spec\.md"):
        specs.read(repo)


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads any file")
def test_a_folder_that_cannot_be_read_stops_the_read(files_repo):
    repo = files_repo({SPEC: HEAD + requirement()})
    folder = repo / "openspec/specs/a"
    mode = folder.stat().st_mode
    folder.chmod(0o000)
    try:
        with pytest.raises(OSError, match="openspec/specs/a"):
            specs.read(repo)
    finally:
        folder.chmod(mode)


# [utest->earnest-req-14]
def test_a_folder_with_no_openspec_folder_cannot_be_read(files_repo):
    with pytest.raises(specs.SpecsError, match="no OpenSpec specs or changes"):
        specs.read(files_repo({"src/a.py": "x = 1\n"}))


@pytest.mark.parametrize(
    "files",
    [
        {"openspec/config.yaml": "schema: spec-driven\n"},
        {"openspec/changes/archive/2026-01-01-old/proposal.md": "# Old\n"},
        {"openspec/changes/.hidden/proposal.md": "# Hidden\n"},
        {"openspec/changes/README.md": "# Changes\n"},
        {"openspec/specs/spec.md": "# Not a capability\n"},
    ],
)
def test_an_openspec_folder_with_no_main_spec_and_no_open_change_cannot_be_read(files_repo, files):
    with pytest.raises(specs.SpecsError, match="no OpenSpec specs or changes"):
        specs.read(files_repo(files))


def test_one_open_change_is_enough_and_gives_no_item(files_repo):
    found = specs.read(files_repo({"openspec/changes/add-x/proposal.md": "# Add x\n"}))
    assert (found.items, found.blocks, found.problems, found.near_misses, found.project) == ((), (), (), (), None)


def test_a_main_spec_is_enough_without_a_change(files_repo):
    assert specs.read(files_repo({SPEC: HEAD + requirement()})).project == "shop"


# [utest->earnest-req-9]
def test_every_spec_md_below_the_specs_folder_is_read_at_any_depth_and_in_path_order(files_repo):
    one = requirement()
    found = specs.read(
        files_repo(
            {
                "openspec/specs/z/spec.md": HEAD + one.replace("shop-req-1", "shop-req-3").replace("scn-1", "scn-3"),
                "openspec/specs/billing/spec.md": HEAD + one,
                "openspec/specs/billing/refunds/spec.md": HEAD
                + one.replace("shop-req-1", "shop-req-2").replace("scn-1", "scn-2"),
                "openspec/specs/build/dist/spec.md": HEAD + one.replace("req-1", "req-4").replace("scn-1", "scn-4"),
            }
        )
    )
    paths = [
        ("openspec/specs/billing/refunds/spec.md", 2),
        ("openspec/specs/billing/spec.md", 1),
        ("openspec/specs/build/dist/spec.md", 4),
        ("openspec/specs/z/spec.md", 3),
    ]
    assert [(item.path, str(item.id)) for item in found.items] == [
        (path, f"shop-{kind}-{number}") for path, number in paths for kind in ("req", "scn")
    ]


@pytest.mark.parametrize(
    "path",
    [
        "openspec/specs/spec.md",
        "openspec/specs/a/notes.md",
        "openspec/specs/.hidden/spec.md",
        "openspec/changes/x/specs/a/spec.md",
        "openspec/changes/archive/2026-01-01-x/specs/a/spec.md",
        "README.md",
    ],
)
def test_a_file_that_is_no_spec_of_a_capability_adds_nothing(files_repo, path):
    found = specs.read(files_repo({SPEC: HEAD + requirement(), path: HEAD + requirement("shop-req-9", "shop-scn-9")}))
    assert [str(item.id) for item in found.items] == ["shop-req-1", "shop-scn-1"]
