from earnest import adapters, coverage, judge
from earnest.index import Id, Item, build_index
from earnest.specs import Specs


def test_parameterized_and_shared_lines_belong_to_each_tagged_requirement(tmp_path, monkeypatch):
    # Preserve the project's test selection while isolating coverage from its own and the parent's options.
    monkeypatch.setenv("PYTEST_ADDOPTS", "--unknown-option")
    monkeypatch.setenv("COVERAGE_RCFILE", "bad-file")
    (tmp_path / "pytest.ini").write_text(
        "[pytest]\naddopts = -k 'not excluded' -p no:pytest_cov --no-cov --cov=other --cov-config missing.ini\n"
    )
    (tmp_path / "calc.py").write_text(
        "def collected():\n    return 42\ndef choice(x):\n    if x:\n        return True\n    return False\n"
        "class Uncalled:\n    def run(self):\n        return 99\n"
    )
    (tmp_path / "test_calc.py").write_text(
        "import pytest\n"
        "from calc import choice, collected\n"
        "collected()\n"
        "# [utest->app-req-1]\n"
        "@pytest.mark.parametrize('x', [True, 1])\n"
        "def test_true(x):\n"
        "    assert choice(x)\n"
        "# [utest->app-req-2]\n"
        "def test_false():\n"
        "    assert choice(False) is False\n"
        "def test_excluded():\n"
        "    pytest.fail('project addopts deselect this test')\n"
    )
    items = tuple(Item(Id("app", "req", number), "spec.md", number) for number in (1, 2))
    index = build_index(Specs(items=items), adapters.scan(tmp_path))
    measured, failing = coverage.discover(tmp_path, index)
    assert failing == ()
    for item, expected in zip(items, [{1, 3, 4, 5, 7, 8}, {1, 3, 4, 6, 7, 8}], strict=True):
        regions = judge.regions(measured, item, judge.KINDS["implemented"])
        assert {region.path for region in regions} == {"calc.py"}
        assert {line for region in regions for line in range(region.first, region.last + 1)} == expected
