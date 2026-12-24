"""Tests for earnest.adapters: the settings file, binary files and the test calls of a `.tsx` file."""

import io

import pytest

from earnest import adapters
from earnest.index import Declaration
from tests.sarif import write


TAG = "# [utest->shop-req-1]\n"


# [utest->earnest-req-60]
def test_the_settings_file_is_read_as_utf_8_whatever_the_encoding_of_the_host(tmp_path, monkeypatch):
    (tmp_path / "earnest.toml").write_bytes('# Prüfung\n[pytest]\nfolder = "tool"\n'.encode())
    monkeypatch.setattr(io, "text_encoding", lambda encoding, *_: encoding or "ascii")
    assert adapters.mutmut_folders(tmp_path) == {tmp_path / "mutants", tmp_path / "tool" / "mutants"}


# [utest->earnest-req-33]
def test_the_test_calls_of_a_tsx_file_are_found_and_its_element_text_is_none(tmp_path):
    write(
        tmp_path,
        "a.test.tsx",
        '// [utest->shop-req-1]\nconst view = <p>it ("is text")</p>;\ntest("renders", () => {});\n',
    )
    (source,) = adapters.scan(tmp_path)
    assert source.declarations == (Declaration("a.test.tsx", 3, 1, "test"),)


# [utest->earnest-req-165]
@pytest.mark.parametrize(("position", "read"), [(7999, False), (8000, True)], ids=["last-of-the-8000", "after-them"])
def test_only_a_nul_byte_in_the_first_8000_bytes_leaves_a_file_out(tmp_path, position, read):
    (tmp_path / "a.py").write_bytes(TAG.encode().ljust(position, b"#") + b"\0")
    assert [source.path for source in adapters.scan(tmp_path)] == (["a.py"] if read else [])
