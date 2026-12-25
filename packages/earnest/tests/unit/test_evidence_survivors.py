from dataclasses import replace

import pytest

from earnest import evidence
from tests.unit.test_current_evidence import BINDING, BOUND, project
from tests.unit.test_evidence import EVIDENCE, REGIONS, mutant, raised, scanned
from tests.unit.test_evidence_campaign_gaps import binding_key


__all__ = ["project"]


# [utest->earnest-req-33]
def test_the_copy_holds_no_environment_file_and_no_git_file_of_a_worktree(files_repo, tmp_path):
    repo = files_repo({".env": "KEY=1\n", ".git": "gitdir: elsewhere\n", "src/a.py": "x = 1\n", "web/.env": "KEY=1\n"})
    copy = evidence._copy(repo, tmp_path / "copy")
    assert [path.relative_to(copy).as_posix() for path in copy.rglob("*") if path.is_file()] == ["src/a.py"]


# [utest->earnest-req-5]
def test_a_binding_with_a_blank_case_name_gets_no_key(tmp_path, project):
    with pytest.raises(evidence.EvidenceError):
        binding_key(tmp_path, project, replace(BOUND, node=f"{BINDING}:: "))


# [utest->earnest-req-4]
def test_a_survivor_outside_the_measured_code_of_its_requirement_is_no_finding(files_repo):
    repo = files_repo(REGIONS)
    measured, outside = mutant("src/pkg/lines.py", 8, 0), mutant("src/pkg/lines.py", 2, 0)
    assert evidence.counted(scanned(repo), [measured, outside]) == [measured]
    assert raised(repo, outside) == []


# [utest->earnest-req-33]
def test_a_failing_test_is_reported_only_at_its_own_tag(files_repo):
    text = EVIDENCE["tests/test_core.py"].replace("def test_size()", "# [utest->shop-req-2]\ndef test_size()")
    repo = files_repo({**EVIDENCE, "tests/test_core.py": text})
    found = raised(repo, failing=("tests/test_core.py::test_one",))
    assert found == [("tests/test_core.py", 4, "earnest/evidence-failed", "shop-req-1")]
