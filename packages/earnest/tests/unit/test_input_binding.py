"""Which files of a project bind a run's evidence, which links it can follow, and which saved results still count."""

from pathlib import Path

import pytest

from earnest import evidence, judge, reporter
from tests.judge_support import REQ_ID, TAGGED, files_index
from tests.sarif import write
from tests.spec_text import HEAD, SPEC, requirement


REQ = str(REQ_ID)
# code and test settings count wherever they are, also in a folder whose data is private
ALWAYS_BOUND = [
    f"secrets/{name}"
    for name in (
        "a.py",
        "a.ts",
        "a.tsx",
        "a.mts",
        "a.cts",
        "a.feature",
        ".coveragerc",
        "pyproject.toml",
        "pytest.ini",
        ".pytest.ini",
        "pytest.toml",
        ".pytest.toml",
        "setup.cfg",
        "tox.ini",
    )
]
NEVER_BOUND = [
    *(f"pkg/{folder}/a.py" for folder in ("build", "dist", ".earnest", ".pytest_cache", ".ruff_cache", ".mypy_cache")),
    "pkg/.env.py",
    "pkg/.private.json",
    "pkg/.private/a.json",
    *(f"{folder}/a.json" for folder in ("reports", "coverage", "htmlcov", "secrets")),
    "coverage.json",
    "coverage.xml",
    "junit.xml",
    "outcomes.jsonl",
    *(f"{stem}.json" for stem in ("credentials", "secret", "secrets", "Token", "id_rsa", "id_ed25519")),
    *(f"a.{suffix}" for suffix in ("pyc", "pyo", "LOG", "sarif", "key", "pem", "p12", "pfx")),
]


def version_with(root, path, scope="main"):
    """Return the input version of a project before and after it gains one file."""
    before = evidence.input_version(root, scope)
    write(root, path, "x = 1\n")
    return before, evidence.input_version(root, scope)


# [utest->earnest-req-33]
@pytest.mark.parametrize("path", ALWAYS_BOUND)
def test_code_and_test_settings_bind_a_run_wherever_they_are(tmp_path, path):
    before, after = version_with(tmp_path, path)
    assert after != before


# [utest->earnest-req-33]
@pytest.mark.parametrize("path", NEVER_BOUND)
def test_generated_and_private_files_bind_no_run(tmp_path, path):
    before, after = version_with(tmp_path, path)
    assert after == before


# [utest->earnest-req-33]
def test_data_in_a_hidden_folder_of_a_fixture_project_binds_the_run(tmp_path):
    before, after = version_with(tmp_path, "tests/fixtures/shop/.agent/notes.md")
    assert after != before


def linked(root, path, target):
    """Make path a link to target."""
    (root / path).parent.mkdir(parents=True, exist_ok=True)
    (root / path).symlink_to(target, target_is_directory=target.is_dir())


OUTSIDE = "the link leads outside the project"
HIDDEN = "the link leads into a hidden folder or to a hidden file"


def refused(root, path, reason):
    with pytest.raises(evidence.EvidenceError, match=rf"cannot verify linked input {path}: {reason}$"):
        evidence.input_version(root)


# [utest->earnest-req-33]
@pytest.mark.parametrize("path", ["openspec", "openspec/specs"])
def test_a_spec_folder_that_links_outside_the_project_is_refused(tmp_path, path):
    root = tmp_path / "project"
    write(tmp_path, "outside/notes.txt", "x\n")
    root.mkdir()
    linked(root, path, tmp_path / "outside")
    refused(root, path, OUTSIDE)


# [utest->earnest-req-33]
def test_a_source_file_that_links_outside_the_project_is_refused(tmp_path):
    root = tmp_path / "project"
    write(tmp_path, "outside.py", "x = 1\n")
    root.mkdir()
    linked(root, "total.py", tmp_path / "outside.py")
    refused(root, "total.py", OUTSIDE)


# [utest->earnest-req-33]
@pytest.mark.parametrize(
    "target",
    [".cache/expected.json", "tests/fixtures/shop/.drafts/expected.json", "data/.expected.json"],
    ids=["hidden folder", "hidden folder of a fixture project", "hidden file"],
)
def test_a_data_file_that_links_to_hidden_data_is_refused(tmp_path, target):
    write(tmp_path, target, "3\n")
    linked(tmp_path, "expected.json", tmp_path / target)
    refused(tmp_path, "expected.json", HIDDEN)


# [utest->earnest-req-33]
def test_links_that_bind_nothing_stop_neither_the_run_nor_its_copy(tmp_path):
    root = tmp_path / "project"
    write(tmp_path, "outside/app.log", "x\n")
    root.mkdir()
    linked(root, "vendor", tmp_path / "outside")
    linked(root, "app.log", tmp_path / "outside/app.log")
    linked(root, "gone", tmp_path / "nowhere")
    write(root, "build/expected.txt", "x\n")  # binds nothing, and a test can still read it
    version = evidence.input_version(root)
    copy = evidence._copy(root, tmp_path / "copy")
    evidence.verify_inputs(copy, version)
    assert (copy / "build/expected.txt").is_file()
    assert not (copy / "vendor").exists()
    assert not (copy / "gone").is_symlink()


# [utest->earnest-req-33]
# [utest->earnest-req-42]
def test_the_specs_of_the_selected_change_bind_its_run_even_in_a_folder_named_build(tmp_path):
    delta = "openspec/changes/two/specs/build/spec.md"
    write(tmp_path, SPEC, HEAD + requirement())
    write(tmp_path, delta, "## ADDED Requirements\n")
    version = evidence.input_version(tmp_path, "change:two")
    write(tmp_path, delta, "## ADDED Requirements\n\n")
    with pytest.raises(evidence.EvidenceError, match="inputs changed"):
        evidence.verify_inputs(tmp_path, version, "change:two")


def saved(root: Path):
    """Return the index of a small project, a passed result under its current key, and lint's rebuild of that key."""
    index = files_index(root, TAGGED)
    region = {"type": "impl", "path": "src/a.py", "first": 4, "last": 5, "text": "\n"}
    entry = {"prompt": judge.PROMPT_HASH, "model": "stub:unit", "schema": judge.SCHEMA_HASH, "scope": "main"}
    recorded = {"requirements": {REQ: {**entry, "scenario_ids": ["shop-scn-1"], "regions": [region]}}}

    def current(held):
        return evidence.keys(root, index, held, recorded=recorded, version=reporter.VERSION)

    first = current({REQ: {"key": {"pool": {"files": []}}}})
    return {REQ: {"result": "passed", "key": first[REQ]}}, current


# [utest->earnest-req-5]
def test_a_passed_result_counts_until_the_code_that_it_covers_changes(tmp_path):
    held, current = saved(tmp_path)
    levels = {REQ: "traced"}
    assert evidence.evidenced(levels, held, current(held)) == {REQ: "evidenced"}
    write(tmp_path, "src/a.py", TAGGED["src/a.py"].replace("return 1", "return 3"))
    assert evidence.evidenced(levels, held, current(held)) == levels


# [utest->earnest-req-5]
def test_only_a_passed_result_under_the_current_key_raises_a_traced_requirement():
    passed = {"result": "passed", "key": {"code": "now"}}
    held = {
        "shop-req-1": passed,
        "shop-req-2": passed | {"key": {"code": "before"}},
        "shop-req-3": passed | {"result": "failed"},
        "shop-req-4": passed,
        "shop-req-5": passed,
    }
    levels = dict.fromkeys(held, "traced") | {"shop-req-4": "judged", "shop-req-6": "traced"}
    current = {req: {"code": "now"} for req in levels if req != "shop-req-5"}
    assert evidence.evidenced(levels, held, current) == levels | {"shop-req-1": "evidenced"}
