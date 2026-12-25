import pytest

from tests.unit.test_jest_report import TEST, Run, of_case, of_feature, of_site


UNUSABLE = {
    "failure without a message": {"failures": [{"file": TEST}]},
    "site with an unknown key": of_site(extra=1),
    "feature with an unknown key": of_feature(extra=1),
    "loaded file outside the copy": of_case(loaded=["../outside.ts"]),
}


# [utest->earnest-req-33]
@pytest.mark.parametrize("name", list(UNUSABLE))
def test_a_report_that_does_not_fit_the_run_stops_it(tmp_path, name):
    (tmp_path / "outside.ts").write_text("")
    assert Run(tmp_path).refusal(**UNUSABLE[name]).startswith("cannot use the result: ")
