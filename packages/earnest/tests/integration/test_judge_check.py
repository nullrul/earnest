"""Integration: `earnest check` keeps one entry per requirement in the record and answers a rerun from it."""

import json

from tests.conftest import FIXTURES, lay_over
from tests.sarif import record, run_earnest


VERDICTS = FIXTURES / "seeded-change" / "judge-verdicts.json"


def judged_repo(fixture_repo, monkeypatch):
    repo = lay_over(fixture_repo("seeded-change"), "seeded-change", "override")
    monkeypatch.setenv("EARNEST_JUDGE", f"stub:{VERDICTS}")
    return repo


def test_the_judge_slot_round_trips_and_a_rerun_with_an_unchanged_requirement_reuses_it(fixture_repo, monkeypatch):
    repo = judged_repo(fixture_repo, monkeypatch)
    first = run_earnest(repo, "check")
    assert first.returncode == 1, first.stderr
    entries = record(repo)["judge"]["requirements"]
    assert sorted((req, question) for req, entry in entries.items() for question in entry["verdicts"]) == [
        ("checkout-req-1", "tested"),
        ("checkout-req-2", "tested"),
    ]
    # an edited reasoning shows only if the second run reads the saved verdict instead of asking the model again
    data = record(repo)
    data["judge"]["requirements"]["checkout-req-1"]["verdicts"]["tested"]["reasoning"] = "edited in the record"
    (repo / ".earnest" / "assessment.json").write_text(json.dumps(data), encoding="utf-8")
    second = run_earnest(repo, "check")
    observations = json.loads(second.stdout)["runs"][0]["properties"]["observations"]
    (saved,) = [each for each in observations if (each["subject"], each["question"]) == ("checkout-req-1", "tested")]
    assert saved["reasoning"] == "edited in the record"
    assert "edited in the record" in second.stdout
    assert record(repo)["judge"]["requirements"]["checkout-req-1"]["verdicts"]["tested"]["reasoning"] == (
        "edited in the record"
    )


def test_lint_writes_no_record_and_reports_no_judge_with_a_model_set(fixture_repo, monkeypatch):
    repo = judged_repo(fixture_repo, monkeypatch)
    done = run_earnest(repo, "lint")
    assert not (repo / ".earnest").exists()
    run = json.loads(done.stdout)["runs"][0]
    assert "observations" not in run["properties"]
    assert run["invocations"][0]["properties"]["layers"] == ["trace"]
