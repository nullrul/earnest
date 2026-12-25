import errno
import json
import os
from pathlib import Path

import pytest

from earnest import coverage, pytest_runner, reporter
from earnest.index import Id, Region
from tests.sarif import record, write


EMPTY = {"judge": {"requirements": {}}, "evidence": {}}


# [utest->earnest-req-34]
def test_a_temporary_folder_that_cannot_be_deleted_does_not_abort_a_check_that_saved_its_record(tmp_path, monkeypatch):
    write(tmp_path, reporter.RECORD, json.dumps({"version": 3, **EMPTY}))
    saved_in = (tmp_path / reporter.RECORD).parent
    rmdir, kept = os.rmdir, []

    def busy(folder, **kwargs):
        if Path(folder).parent != saved_in:
            return rmdir(folder, **kwargs)
        kept.append(Path(folder))
        raise OSError(errno.EBUSY, os.strerror(errno.EBUSY), folder)

    monkeypatch.setattr(os, "rmdir", busy)
    reporter.write_record(tmp_path, reporter.Record())
    assert record(tmp_path) == {"version": 4, **EMPTY}
    assert [folder.is_dir() for folder in kept] == [True]


# No requirement says which file names hold production code, so this test has no tag.
@pytest.mark.parametrize("other", ["bin/greet", "templates/notice.txt"])
def test_a_measured_file_without_the_name_of_a_source_file_earns_no_production_line(tmp_path, other):
    node, owner = "test_calc.py::test_count", Id("app", "req", 1)
    files = {}
    for name in ("calc.py", other):
        write(tmp_path, name, "count = 1\n")
        files[name] = pytest_runner.FileCoverage((1,), frozenset({1}), {"1": [f"{node}|run"]})
    result = pytest_runner.RunnerResult((), files, (), {"test_calc.py"})
    regions, hits = coverage._read_regions(tmp_path, tmp_path, result, {node: {owner}})
    assert regions == [Region(owner, "calc.py", 1, 1)]
    assert hits == {node: {("calc.py", 1)}}
