import pytest

from tests.unit.test_jest_report import TEST, Run, of_case, of_feature, of_site


UNUSABLE = {
    "failure without a message": (
        {"failures": [{"file": TEST}]},
        "the failure has missing or unknown keys: message",
    ),
    "site with an unknown key": (of_site(extra=1), "the site has missing or unknown keys: extra"),
    "feature with an unknown key": (of_feature(extra=1), "the feature has missing or unknown keys: extra"),
    "loaded file outside the copy": (
        of_case(loaded=["../outside.ts"]),
        "the loaded file ../outside.ts is not in the project",
    ),
}


# [utest->earnest-req-33]
@pytest.mark.parametrize("name", list(UNUSABLE))
def test_a_report_that_does_not_fit_the_run_stops_it(tmp_path, name):
    report, reason = UNUSABLE[name]
    (tmp_path / "outside.ts").write_text("")
    assert Run(tmp_path).refusal(**report) == f"cannot use the result: {reason}"
