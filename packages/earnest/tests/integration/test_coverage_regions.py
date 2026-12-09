import pytest

from earnest import adapters, coverage, evidence, judge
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


@pytest.mark.parametrize("configured", [True, False])
def test_multiline_regions_include_complete_headers_and_expressions_and_exclude_test_helpers(tmp_path, configured):
    folder = tmp_path / ("acceptance" if configured else "qa")
    folder.mkdir()
    (folder / "helper.py").write_text("def helper():\n    return True\n")
    if configured:
        (tmp_path / "pytest.ini").write_text("[pytest]\ntestpaths = acceptance\n")
    (tmp_path / "pricing.py").write_text(
        "def price(active):\n"
        "    if (\n"
        "        active\n"
        "    ):\n"
        "        return (\n"
        "            20 +\n"
        "            22\n"
        "        )\n"
        "    return 100\n"
    )
    (folder / "test_pricing.py").write_text(
        "from pricing import price\nfrom helper import helper\n"
        "# [utest->app-req-1]\ndef test_active():\n    assert helper() and price(True) == 42\n"
    )
    item = Item(Id("app", "req", 1), "spec.md", 1)
    index = build_index(Specs(items=(item,)), adapters.scan(tmp_path))
    measured, failing = coverage.discover(tmp_path, index)
    assert failing == ()
    regions = judge.regions(measured, item, judge.KINDS["implemented"])
    assert {region.path for region in regions} == {"pricing.py"}
    assert {line for region in regions for line in range(region.first, region.last + 1)} == set(range(1, 9))


@pytest.mark.parametrize(
    "contents",
    [
        "not JSON",
        '{"files":[]}',
        '{"files":{"code.py":{"contexts":{}}}}',
        '{"files":{"code.py":{"executed_lines":[1],"missing_lines":[],"contexts":{"1":"invalid"}}}}',
    ],
)
def test_malformed_coverage_reports_raise_evidence_errors(tmp_path, contents):
    report = tmp_path / "coverage.json"
    report.write_text(contents)
    with pytest.raises(evidence.EvidenceError, match="cannot read measured source or coverage report"):
        coverage._read_regions(tmp_path, report, {}, set(), [])


@pytest.mark.parametrize("source", ["src", "src/shop", "shop"])
def test_configured_source_container_with_colocated_tests_retains_production_source(tmp_path, source):
    folder = tmp_path / source
    folder.mkdir(parents=True)
    if source == "shop":
        (folder / "__init__.py").touch()
    (tmp_path / "pytest.ini").write_text(f"[pytest]\ntestpaths={source}\npythonpath={source}\n")
    (folder / "calc.py").write_text("def total():\n    return 99\n")
    (folder / "test_calc.py").write_text(
        "from calc import total\n# [utest->app-req-1]\ndef test_total():\n    assert total() == 99\n"
    )
    item = Item(Id("app", "req", 1), "spec.md", 1)
    index = build_index(Specs(items=(item,)), adapters.scan(tmp_path))
    measured, failing = coverage.discover(tmp_path, index)
    assert failing == ()
    assert {region.path for region in judge.regions(measured, item, judge.KINDS["implemented"])} == {
        f"{source}/calc.py"
    }


@pytest.mark.parametrize("contents", ["not XML", "<wrong/>"])
def test_malformed_junit_is_an_evidence_error(tmp_path, contents):
    report = tmp_path / "report.xml"
    report.write_text(contents)
    with pytest.raises(evidence.EvidenceError, match="cannot read collected test paths"):
        coverage._collected_files(report)


def test_project_pytest_usage_error_is_an_evidence_error(tmp_path):
    (tmp_path / "pytest.ini").write_text("[pytest]\naddopts = --unknown-option\n")
    index = build_index(Specs(), [])
    with pytest.raises(evidence.EvidenceError, match="pytest exited 4"):
        coverage.discover(tmp_path, index)
