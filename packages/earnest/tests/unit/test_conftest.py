"""Tests for the conftest helpers that build fixture projects."""

import tests.conftest


def test_a_fixture_copy_and_an_overlay_hold_the_project_s_files_alone(tmp_path, monkeypatch, fixture_repo):
    fixture = tmp_path / "fixtures" / "fx"
    for path in ("src/a.py", "override/src/b.py", "judge-verdicts.json"):
        tests.conftest.write(fixture, path, "x = 1\n")
    for path in ("src", "override/src"):
        (fixture / path / "__pycache__").mkdir()
        (fixture / path / "__pycache__" / "a.cpython-312.pyc").write_bytes(b"\0")
    monkeypatch.setattr(tests.conftest, "FIXTURES", fixture.parent)

    def held(repo):
        return sorted(path.relative_to(repo).as_posix() for path in repo.rglob("*") if path.is_file())

    repo = fixture_repo("fx")
    assert held(repo) == ["src/a.py"]
    assert held(tests.conftest.lay_over(repo, "fx", "override")) == ["src/a.py", "src/b.py"]
