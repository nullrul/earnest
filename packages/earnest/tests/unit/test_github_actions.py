"""Read answers in GitHub's documented shapes and refuse everything else."""

import json
import subprocess
from copy import deepcopy

import pytest

from earnest.github_actions import GitHubActions
from earnest.remote import ControllerError, RefusedError, Seen


RUN = {
    "id": 51095271525,
    "run_attempt": 1,
    "status": "completed",
    "conclusion": "cancelled",
    "display_title": "earnest abc",
    "event": "workflow_dispatch",
    "path": ".github/workflows/worker.yml",
}
JOB = {
    "id": 157775653498,
    "run_id": 51095271525,
    "run_attempt": 1,
    "status": "completed",
    "conclusion": "cancelled",
    "runner_id": 1000004073,
    "runner_name": "GitHub Actions 1000004073",
    "started_at": "2026-12-22T15:25:21Z",
    "completed_at": "2026-12-22T15:25:38Z",
}
NAME = "51095271525"
OPEN = {"status": "in_progress", "conclusion": None}


@pytest.fixture
def github(monkeypatch):
    """Answer each `gh` call in turn and keep its arguments and body."""
    answers, calls = [], []

    def run(argv, **options):
        calls.append((argv, options["input"]))
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        code, body = answer
        content = body if isinstance(body, bytes) else json.dumps(body).encode()
        head = f"HTTP/2.0 {code} Status\nContent-Type: application/json\r\n\r\n".encode()
        return subprocess.CompletedProcess(argv, code >= 400, b"" if code == 0 else head + content, b"")

    monkeypatch.setattr(subprocess, "run", run)
    controller = GitHubActions("example/throwaway", "worker.yml", "main", "/usr/bin/gh")
    return controller, answers, calls


def _status(github, run=None, job=None, jobs=None):
    controller, answers, _ = github
    rows = [JOB | (job or {})] if jobs is None else jobs
    answers += [(200, RUN | (run or {})), (200, {"total_count": len(rows), "jobs": rows})]
    return controller.status(NAME)


# [utest->earnest-req-58]
def test_a_dispatch_carries_the_correlation_and_is_found_by_its_exact_title(github):
    controller, answers, calls = github
    other = RUN | {"id": 5, "display_title": "earnest abcd"}
    answers += [(204, b""), (200, {"workflow_runs": [other, RUN]}), (200, {"workflow_runs": [other]})]
    controller.start("abc")
    argv, body = calls[0]
    assert argv[:4] == ["/usr/bin/gh", "api", "--hostname", "github.com"]
    assert argv[-1] == "/repos/example/throwaway/actions/workflows/worker.yml/dispatches"
    assert json.loads(body) == {"ref": "main", "inputs": {"correlation": "abc"}}
    assert controller.find("abc") == NAME
    assert controller.find("abc") is None
    assert controller.identity == "github-actions:example/throwaway/worker.yml@main"


# [utest->earnest-req-58]
def test_two_runs_with_one_correlation_are_refused(github):
    controller, answers, _ = github
    answers.append((200, {"workflow_runs": [RUN, deepcopy(RUN)]}))
    with pytest.raises(ControllerError, match="Several runs"):
        controller.find("abc")


# [utest->earnest-req-58]
def test_only_a_completed_run_and_job_give_an_ending(github):
    assert _status(github) == Seen("abc", NAME, 1, "1000004073", "cancelled", 1797953138.0)
    open_job = {"status": "in_progress", "conclusion": None, "completed_at": None}
    open_run = {"status": "in_progress", "conclusion": None}
    running = Seen("abc", NAME, 1, "1000004073")
    assert (
        _status(github, open_run) == _status(github, None, open_job) == _status(github, open_run, open_job) == running
    )
    assert _status(github, {"status": "queued", "conclusion": None}, jobs=[]) == Seen("abc", NAME, 1, None)
    queued = open_job | {"status": "queued", "runner_id": 0}
    assert _status(github, open_run, queued) == Seen("abc", NAME, 1, None)


# [utest->earnest-req-58]
def test_the_job_tells_the_ending_and_a_cancellation_needs_both(github):
    assert _status(github, None, {"conclusion": "success"}).conclusion == "success"
    assert _status(github, {"conclusion": "failure"}, {"conclusion": "timed_out"}).conclusion == "timed_out"
    with pytest.raises(ControllerError, match="disagree"):
        _status(github, {"conclusion": "success"})


# [utest->earnest-req-58]
@pytest.mark.parametrize(
    ("answer", "reason"),
    [
        ({"run": {"id": 5}}, "another run"),
        ({"run": {"run_attempt": 2}}, "first attempt"),
        ({"job": {"run_attempt": 2}}, "first attempt"),
        ({"job": {"run_id": 5}}, "another run"),
        ({"jobs": []}, "one job"),
        ({"jobs": [JOB, JOB]}, "one job"),
        ({"jobs": ["x"]}, "Malformed"),
        ({"run": {"run_attempt": True}}, "Malformed"),
        ({"run": {"conclusion": None}}, "Malformed"),
        ({"job": {"runner_id": "7"}}, "Malformed"),
        ({"job": {"completed_at": "soon"}}, "completed_at"),
        ({"job": {"completed_at": "2026-12-22T15:25:38"}}, "completed_at"),
    ],
)
def test_an_unrelated_or_malformed_status_is_refused(github, answer, reason):
    with pytest.raises(ControllerError, match=reason):
        _status(github, **answer)


# [utest->earnest-req-58]
@pytest.mark.parametrize("answer", [(401, RUN), (403, RUN), (404, {}), (302, RUN), (200, b"{"), (200, []), (0, b"")])
def test_an_answer_without_authority_or_shape_is_refused(github, answer):
    controller, answers, _ = github
    answers += [answer, (200, {"total_count": 1, "jobs": [JOB]})]
    with pytest.raises(ControllerError):
        controller.status(NAME)


# [utest->earnest-req-58]
@pytest.mark.parametrize("error", [FileNotFoundError(), subprocess.TimeoutExpired("gh", 60)])
def test_an_absent_or_silent_gh_is_no_answer(github, error):
    controller, answers, _ = github
    answers.append(error)
    with pytest.raises(ControllerError, match="No answer from gh"):
        controller.status(NAME)


# [utest->earnest-req-58]
@pytest.mark.parametrize(
    ("answers", "reason"),
    [
        ([(200, {"total_count": 2, "jobs": [JOB | OPEN, JOB | OPEN]})], "one job"),
        ([(502, {})], "HTTP 502"),
        ([(200, {"total_count": 1, "jobs": [JOB | OPEN | {"runner_id": "7"}]})], "Malformed"),
        ([subprocess.TimeoutExpired("gh", 60)], "No answer from gh"),
    ],
)
def test_a_running_run_is_identified_without_usable_job_evidence(github, answers, reason):
    controller, queue, _ = github
    queue += [(200, RUN | OPEN), *answers]
    seen = controller.status(NAME)
    assert (seen.correlation, seen.run, seen.attempt, seen.worker, seen.conclusion) == ("abc", NAME, 1, None, None)
    assert reason in seen.doubt


# [utest->earnest-req-58]
@pytest.mark.parametrize("change", [{"id": 5}, {"run_attempt": 2}, {"display_title": None}])
def test_a_running_run_that_does_not_identify_itself_is_refused(github, change):
    with pytest.raises(ControllerError):
        _status(github, RUN | OPEN | change, OPEN)


# [utest->earnest-req-58]
def test_gh_is_asked_for_plain_text(github, monkeypatch):
    controller, answers, _ = github
    fake, seen = subprocess.run, []
    monkeypatch.setattr(subprocess, "run", lambda argv, **options: seen.append(options["env"]) or fake(argv, **options))
    for name, value in {"GH_FORCE_TTY": "1", "CLICOLOR_FORCE": "1", "GH_CONFIG_DIR": "/login"}.items():
        monkeypatch.setenv(name, value)
    answers.append((202, {}))
    controller.cancel(NAME)
    assert not {"GH_FORCE_TTY", "CLICOLOR_FORCE"} & set(seen[0])
    assert (seen[0]["NO_COLOR"], seen[0]["GH_CONFIG_DIR"]) == ("1", "/login")


# [utest->earnest-req-58]
@pytest.mark.parametrize(("code", "definite"), [(422, True), (404, True), (408, False), (500, False), (0, False)])
def test_only_a_definite_refusal_says_that_nothing_was_started(github, code, definite):
    controller, answers, _ = github
    answers.append((code, {}))
    with pytest.raises(ControllerError) as error:
        controller.start("abc")
    assert isinstance(error.value, RefusedError) is definite


# [utest->earnest-req-58]
def test_only_202_accepts_a_cancel_request(github):
    controller, answers, calls = github
    answers += [(202, {}), (409, {}), (403, {})]
    assert controller.cancel(NAME) is None
    with pytest.raises(ControllerError, match="HTTP 409"):
        controller.cancel(NAME)
    with pytest.raises(ControllerError, match="HTTP 403"):
        controller.cancel(NAME)
    assert calls[0][0][-1] == f"/repos/example/throwaway/actions/runs/{NAME}/cancel"


# [utest->earnest-req-58]
@pytest.mark.parametrize(
    "change", [{"repo": "a/b/../c"}, {"repo": "../b"}, {"workflow": "../x.yml"}, {"ref": ""}, {"gh": "gh"}]
)
def test_a_controller_that_could_reach_another_path_is_refused(change):
    values = {"repo": "example/throwaway", "workflow": "worker.yml", "ref": "main", "gh": "/usr/bin/gh"}
    with pytest.raises(ValueError, match="Expected owner"):
        GitHubActions(**(values | change))
