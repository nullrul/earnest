from earnest import adapters
from earnest.index import build_index
from earnest.specs import Specs
from tests.sarif import write


# Line 5 holds a stray carriage return, which Git does not count as a line break and which is no code.
TESTS = '''import sys

# [utest->shop-req-1]
# a note between the tags
\r\t
# [utest->shop-req-2]
def test_both():
    assert """
    text
    """  # trailing
# [utest->shop-req-3]
def test_third():
    assert sys
'''


# [utest->earnest-req-143]
def test_tags_with_no_code_between_them_cover_the_same_test_and_code_ends_a_tag(tmp_path):
    write(tmp_path, "tests/test_shop.py", TESTS)
    index = build_index(Specs(), adapters.scan(tmp_path))
    assert [(str(region.target), region.first, region.last) for region in index.regions] == [
        ("shop-req-1", 3, 10),
        ("shop-req-2", 3, 10),
        ("shop-req-3", 11, 13),
    ]
    (source,) = adapters.scan(tmp_path)
    assert source.code_lines == {1, 7, 8, 9, 10, 12, 13}
