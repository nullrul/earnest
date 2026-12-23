import json

import pytest

from earnest import adapters, coverage, evidence, judge, pytest_runner
from earnest.index import Id, Item, build_index
from earnest.specs import Specs


def test_raw_hits_keep_the_shared_line_and_only_each_nodes_own_branch(files_repo):
    repo = files_repo(
        {
            "calc.py": "def sign(x):\n    if x < 0:\n        return -1\n    return 1\n",
            "tests/test_negative.py": "from calc import sign\n# [utest->app-req-1]\ndef test_sign():\n    assert sign(-5) == -1\n",
            "tests/test_positive.py": "from calc import sign\n# [utest->app-req-2]\ndef test_sign():\n    assert sign(5) == 1\n",
        }
    )
    items = tuple(Item(Id("app", "req", number), "spec.md", number) for number in (1, 2))
    index = build_index(Specs(items=items), adapters.scan(repo))
    measured = coverage.discover(repo, index)
    assert measured.failing == ()
    assert measured.hits == {
        "tests/test_negative.py::test_sign": {("calc.py", 2), ("calc.py", 3)},
        "tests/test_positive.py::test_sign": {("calc.py", 2), ("calc.py", 4)},
    }


@pytest.mark.parametrize("first", ["negative", "positive"])
def test_lazy_import_shares_executed_declarations_but_keeps_branches_separate(files_repo, first):
    negative = "# [utest->app-req-1]\ndef test_negative():\n    from calc import sign\n    assert sign(-5) == -1\n"
    positive = "# [utest->app-req-2]\ndef test_positive():\n    from calc import sign\n    assert sign(5) == 1\n"
    repo = files_repo(
        {
            "calc.py": (
                "UNIT = 1\n"
                "class Signs:\n"
                "    negative = -UNIT\n"
                "    positive = UNIT\n"
                "def sign(x):\n"
                "    if x < 0:\n"
                "        return Signs.negative\n"
                "    if x > 0:\n"
                "        return Signs.positive\n"
                "    return 0\n"
            ),
            "tests/test_calc.py": negative + positive if first == "negative" else positive + negative,
        }
    )
    items = tuple(Item(Id("app", "req", number), "spec.md", number) for number in (1, 2))
    index = build_index(Specs(items=items), adapters.scan(repo))
    measured = coverage.discover(repo, index)
    assert measured.failing == ()
    for item, branch in zip(items, [{7}, {8, 9}], strict=True):
        regions = judge.regions(measured.index, item, judge.KINDS["implemented"])
        assert {region.path for region in regions} == {"calc.py"}
        lines = {line for region in regions for line in range(region.first, region.last + 1)}
        assert lines == {1, 2, 3, 4, 5, 6} | branch


def test_separate_module_loads_keep_their_own_branch(files_repo):
    repo = files_repo(
        {
            "calc.py": "UNIT = 1\nif x < 0:\n    sign = -UNIT\nelse:\n    sign = UNIT\n",
            "tests/test_calc.py": (
                "from runpy import run_module\n"
                "# [utest->app-req-1]\ndef test_negative():\n"
                "    assert run_module('calc', init_globals={'x': -5})['sign'] == -1\n"
                "# [utest->app-req-2]\ndef test_positive():\n"
                "    assert run_module('calc', init_globals={'x': 5})['sign'] == 1\n"
            ),
        }
    )
    items = tuple(Item(Id("app", "req", number), "spec.md", number) for number in (1, 2))
    index = build_index(Specs(items=items), adapters.scan(repo))
    measured = coverage.discover(repo, index)
    assert measured.failing == ()
    for item, name, branch in zip(items, ["negative", "positive"], [3, 5], strict=True):
        expected = {1, 2, branch}
        assert measured.hits[f"tests/test_calc.py::test_{name}"] == {("calc.py", line) for line in expected}
        regions = judge.regions(measured.index, item, judge.KINDS["implemented"])
        assert {line for region in regions for line in range(region.first, region.last + 1)} == expected


@pytest.mark.parametrize("folder", ["build", "dist"])
def test_generated_code_supplies_no_credit_alone_or_beside_production_code(files_repo, folder):
    repo = files_repo(
        {
            f"{folder}/__init__.py": "",
            f"{folder}/generated.py": "def count():\n    return 2\n",
            "calc.py": "def add_one(value):\n    return value + 1\n",
            "tests/test_calc.py": (
                f"from {folder}.generated import count\n"
                "from calc import add_one\n"
                "# [utest->app-req-1]\ndef test_generated():\n    assert count() == 2\n"
                "# [utest->app-req-2]\ndef test_mixed():\n    assert add_one(count()) == 3\n"
            ),
        }
    )
    items = tuple(Item(Id("app", "req", number), "spec.md", number) for number in (1, 2))
    index = build_index(Specs(items=items), adapters.scan(repo))
    required = evidence.required_cases(repo, index)
    version = evidence.input_version(repo)
    measured = coverage.discover(repo, index, required, version=version)
    assert measured.failing == ()
    generated = "tests/test_calc.py::test_generated"
    assert measured.hits == {generated: frozenset(), "tests/test_calc.py::test_mixed": {("calc.py", 2)}}
    assert not judge.regions(measured.index, items[0], judge.KINDS["implemented"])
    assert {region.path for region in judge.regions(measured.index, items[1], judge.KINDS["implemented"])} == {
        "calc.py"
    }
    validation = evidence.validate(repo, version, required, measured)
    assert validation.blocked
    assert validation.empty == {items[0].id: (generated,)}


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
    measured = coverage.discover(tmp_path, index)
    assert measured.failing == ()
    for item, expected in zip(items, [{1, 3, 4, 5, 7, 8}, {1, 3, 4, 6, 7, 8}], strict=True):
        regions = judge.regions(measured.index, item, judge.KINDS["implemented"])
        assert {region.path for region in regions} == {"calc.py"}
        assert {line for region in regions for line in range(region.first, region.last + 1)} == expected


@pytest.mark.parametrize("name", ["test", "tests"])
def test_multiline_regions_include_complete_headers_and_expressions_and_exclude_test_helpers(tmp_path, name):
    folder = tmp_path / name
    folder.mkdir()
    (folder / "helper.py").write_text("def helper():\n    return True\n")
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
    measured = coverage.discover(tmp_path, index)
    assert measured.failing == ()
    regions = judge.regions(measured.index, item, judge.KINDS["implemented"])
    assert {region.path for region in regions} == {"pricing.py"}
    assert {line for region in regions for line in range(region.first, region.last + 1)} == set(range(1, 9))


@pytest.mark.parametrize(
    ("source", "executed", "missing", "line"),
    [
        pytest.param("count = 1\n", [], [1], 1, id="missing-statement"),
        pytest.param("# no code\n", [], [], 1, id="no-statements"),
        pytest.param("import math\n# no code\n", [1], [], 2, id="unmapped-beside-import"),
    ],
)
def test_unexecuted_contexts_give_neither_case_nor_import_credit(tmp_path, source, executed, missing, line):
    node = "test_calc.py::test_count"
    context = f"attempt|{node}|run"
    (tmp_path / "calc.py").write_text(source)
    (tmp_path / "test_calc.py").write_text("def test_count():\n    assert True\n")
    contexts = {str(line): [context]}
    if executed:
        contexts["1"] = ["attempt"]
    files = {
        "calc.py": {"executed_lines": executed, "missing_lines": missing, "contexts": contexts},
        "test_calc.py": {"executed_lines": [1, 2], "missing_lines": [], "contexts": {"1": ["attempt"], "2": [context]}},
    }
    report = tmp_path / "coverage.json"
    report.write_text(json.dumps({"files": files}))
    measured = pytest_runner.read_contexts(report, "attempt")
    result = pytest_runner.RunnerResult((), measured, (), {"test_calc.py"})
    regions, hits = coverage._read_regions(tmp_path, result, {node: {Id("app", "req", 1)}})
    assert (regions, hits) == ([], {node: frozenset()})


def test_bound_hit_past_the_end_of_the_measured_source_is_rejected(tmp_path):
    node = "test_calc.py::test_count"
    (tmp_path / "calc.py").write_text("count = 1\n")
    lines = {"executed_lines": [99], "missing_lines": [1], "contexts": {"99": [f"attempt|{node}|run"]}}
    report = tmp_path / "coverage.json"
    report.write_text(json.dumps({"files": {"calc.py": lines}}))
    measured = pytest_runner.read_contexts(report, "attempt")
    result = pytest_runner.RunnerResult((), measured, (), {"test_calc.py"})
    with pytest.raises(evidence.EvidenceError, match=r"calc\.py.*99"):
        coverage._read_regions(tmp_path, result, {node: {Id("app", "req", 1)}})


@pytest.mark.parametrize(
    "contents",
    [
        "not JSON",
        '{"files":[]}',
        '{"files":{"code.py":{"contexts":{}}}}',
        '{"files":{"code.py":{"executed_lines":[1],"missing_lines":[1],"contexts":{}}}}',
        '{"files":{"code.py":{"executed_lines":[1],"missing_lines":[],"contexts":{"1":"invalid"}}}}',
    ],
)
def test_malformed_coverage_reports_raise_evidence_errors(tmp_path, contents):
    report = tmp_path / "coverage.json"
    report.write_text(contents)
    with pytest.raises(evidence.EvidenceError, match="coverage report"):
        pytest_runner.read_contexts(report, "attempt")


@pytest.mark.parametrize(
    ("source", "testpaths"),
    [("app", "app"), ("packages/shop", "packages/*"), ("lint/checks", "."), ("mylib/testing", "."), ("qa", "qa")],
)
def test_custom_pytest_collection_keeps_adjacent_application_code(tmp_path, source, testpaths):
    folder = tmp_path / source
    folder.mkdir(parents=True)
    (tmp_path / "pytest.ini").write_text(
        f"[pytest]\ntestpaths={testpaths}\npython_files=verify_*.py\npythonpath={source}\n"
    )
    # Outside test/ and tests/, a helper and a production module can share any filename. Only the collected file is excluded.
    (folder / "test_product.py").write_text("def total():\n    return 99\n")
    (folder / "helper.py").write_text("def expected():\n    return 99\n")
    (folder / "verify_calc.py").write_text(
        "from test_product import total\nfrom helper import expected\n"
        "# [utest->app-req-1]\ndef test_total():\n    assert total() == expected()\n"
    )
    item = Item(Id("app", "req", 1), "spec.md", 1)
    index = build_index(Specs(items=(item,)), adapters.scan(tmp_path))
    measured = coverage.discover(tmp_path, index)
    assert measured.failing == ()
    assert {region.path for region in judge.regions(measured.index, item, judge.KINDS["implemented"])} == {
        f"{source}/test_product.py",
        f"{source}/helper.py",
    }


@pytest.mark.parametrize("contents", ["not XML", "<wrong/>"])
def test_malformed_junit_is_an_evidence_error(tmp_path, contents):
    report = tmp_path / "report.xml"
    report.write_text(contents)
    with pytest.raises(evidence.EvidenceError, match="cannot read collected test paths"):
        pytest_runner._collected_files(report)


def test_project_pytest_usage_error_is_an_evidence_error(tmp_path):
    (tmp_path / "pytest.ini").write_text("[pytest]\naddopts = --unknown-option\n")
    index = build_index(Specs(), [])
    with pytest.raises(evidence.EvidenceError, match="pytest exited 4"):
        coverage.discover(tmp_path, index)
