"""Tests for earnest.cli: the required command, and the exit code when the check cannot run or loses its reader."""

import json
import signal
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import anthropic
import pytest

from earnest import adapters, cli, evidence, git, judge
from earnest.index import build_index
from tests.sarif import sarif_run, write
from tests.unit.test_judge_anthropic import MODEL, Messages, reply


CHECK = [sys.executable, "-c", "import sys; from earnest.cli import main; sys.exit(main(['check']))"]


def test_a_command_is_required(capsys):
    with pytest.raises(SystemExit) as exit_info:
        cli.main([])
    assert exit_info.value.code == 2
    assert "check" in capsys.readouterr().err


def test_main_leaves_the_callers_signal_handlers_as_it_found_them(tmp_path, monkeypatch, capsys):
    names = [name for name in ("SIGTERM", "SIGHUP") if hasattr(signal, name)]
    before = [signal.getsignal(getattr(signal, name)) for name in names]
    monkeypatch.chdir(tmp_path)
    assert cli.main(["check"]) == 2
    assert [signal.getsignal(getattr(signal, name)) for name in names] == before
    with pytest.raises(SystemExit):
        cli.main([])
    assert [signal.getsignal(getattr(signal, name)) for name in names] == before
    capsys.readouterr()


def test_an_interrupted_check_exits_2_with_one_line_on_stderr(monkeypatch, capsys):
    def interrupt():
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "_read", interrupt)
    assert cli.main(["check"]) == 2
    out, err = capsys.readouterr()
    assert out == ""
    assert err == "earnest: interrupted\n"


def test_a_check_outside_a_work_tree_exits_2_with_one_line_on_stderr(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("LC_ALL", "C")
    monkeypatch.chdir(tmp_path)
    assert cli.main(["check"]) == 2
    out, err = capsys.readouterr()
    assert out == ""
    assert err.startswith("earnest: fatal: not a git repository")
    assert len(err.splitlines()) == 1


def test_a_reader_that_goes_away_early_gets_exit_code_2_and_no_traceback(files_repo):
    repo = files_repo({"docs/a.md": "# A\n"})
    with subprocess.Popen(CHECK, cwd=repo, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as check:
        check.stdout.close()
        err = check.stderr.read()
    assert check.returncode == 2
    assert b"Traceback" not in err


def test_a_reader_of_the_summary_that_goes_away_early_gets_exit_code_2(files_repo):
    repo = files_repo({"docs/a.md": "# A\n"})
    with subprocess.Popen(CHECK, cwd=repo, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE) as check:
        check.stderr.close()
    assert check.returncode == 2


def run(repo, monkeypatch, capsys, *args):
    monkeypatch.chdir(repo)
    code = cli.main(list(args))
    out, err = capsys.readouterr()
    return code, out, err


def test_a_symlinked_earnest_directory_exits_two_and_writes_nothing_outside_the_repo(
    fixture_repo, tmp_path, monkeypatch, capsys
):
    repo = fixture_repo("seeded-change")
    outside = tmp_path / "outside"
    outside.mkdir()
    (repo / ".earnest").symlink_to(outside)
    for command in (["check"], ["check", "--judge"]):
        code, out, err = run(repo, monkeypatch, capsys, *command)
        assert (code, out) == (2, "")
        assert ".earnest" in err
        assert len(err.splitlines()) == 1
    assert list(outside.iterdir()) == []


def test_a_symlinked_record_exits_two_and_leaves_the_symlink_and_its_target_alone(
    fixture_repo, tmp_path, monkeypatch, capsys
):
    repo = fixture_repo("seeded-change")
    target = tmp_path / "outside.bin"
    target.write_bytes(b"\xff\xfe secret bytes")
    (repo / ".earnest").mkdir()
    (repo / ".earnest" / "assessment.json").symlink_to(target)
    for command in (["check"], ["check", "--judge"]):
        code, out, err = run(repo, monkeypatch, capsys, *command)
        assert (code, out) == (2, "")
        assert ".earnest/assessment.json is a symlink" in err
        assert len(err.splitlines()) == 1
        assert "secret" not in err
    assert (repo / ".earnest" / "assessment.json").readlink() == target
    assert target.read_bytes() == b"\xff\xfe secret bytes"


def test_corrupt_record_exits_two_with_empty_stdout(fixture_repo, monkeypatch, capsys):
    repo = fixture_repo("seeded-change")
    write(repo, ".earnest/assessment.json", "{not json")
    for command in (["check"], ["check", "--judge"]):
        code, out, err = run(repo, monkeypatch, capsys, *command)
        assert (code, out) == (2, "")
        assert ".earnest/assessment.json" in err


@pytest.mark.parametrize("value", [None, "foo:x", "stub:no-such-file.json", "stub:{list}"])
def test_judge_without_a_model_that_can_run_exits_two_with_one_line(fixture_repo, monkeypatch, capsys, tmp_path, value):
    if value == "stub:{list}":
        (tmp_path / "list.json").write_text("[]")
        value = f"stub:{tmp_path / 'list.json'}"
    if value is None:
        monkeypatch.delenv("EARNEST_JUDGE", raising=False)
    else:
        monkeypatch.setenv("EARNEST_JUDGE", value)
    code, out, err = run(fixture_repo("seeded-change"), monkeypatch, capsys, "check", "--judge")
    assert (code, out) == (2, "")
    assert len(err.splitlines()) == 1
    assert err.startswith("earnest: ")


VERDICT = {"result": "satisfied", "reasoning": "ok", "location": {"file": "src/checkout/auth.py", "line": 5}}
CANNED = {
    f"req~{name}~1": dict.fromkeys(judge.QUESTIONS, VERDICT) for name in ("rate-limit", "lockout-notice", "audit-log")
}


def canned_model(monkeypatch, tmp_path):
    path = tmp_path / "verdicts.json"
    path.write_text(json.dumps(CANNED))
    monkeypatch.setenv("EARNEST_JUDGE", f"stub:{path}")


def test_check_judge_from_a_subdirectory_shows_claude_the_repo_s_code(fixture_repo, monkeypatch, capsys):
    messages = Messages(reply(json.dumps(VERDICT)))
    monkeypatch.setattr(anthropic, "Anthropic", lambda: SimpleNamespace(messages=messages))
    monkeypatch.setenv("EARNEST_JUDGE", MODEL)
    repo = fixture_repo("seeded-change")
    code, _, err = run(repo / "src", monkeypatch, capsys, "check", "--judge")
    assert code in (0, 1), err
    asked = "".join(request["messages"][0]["content"] for request in messages.requests)
    source = (repo / "src/checkout/auth.py").read_text(encoding="utf-8").splitlines()
    assert any(line.strip() and line in asked for line in source if not line.lstrip().startswith("#"))


def test_judge_names_its_model_and_prompt_in_the_invocation(fixture_repo, monkeypatch, capsys, tmp_path):
    canned_model(monkeypatch, tmp_path)
    code, out, _ = run(fixture_repo("seeded-change"), monkeypatch, capsys, "check", "--judge")
    (invocation,) = sarif_run(out)["invocations"]
    assert invocation["properties"]["layers"] == ["trace", "judge"]
    assert invocation["properties"]["model"].startswith("stub:sha256:")
    assert invocation["properties"]["prompt"].startswith("sha256:")
    assert len(sarif_run(out)["properties"]["observations"]) == 6
    assert code == 0


def test_a_judge_run_whose_only_finding_is_a_warning_exits_zero(fixture_repo, monkeypatch, capsys, tmp_path):
    unmet = {**VERDICT, "result": "not-satisfied"}
    canned = {**CANNED, "req~rate-limit~1": dict.fromkeys(judge.QUESTIONS, unmet)}
    path = tmp_path / "verdicts.json"
    path.write_text(json.dumps(canned))
    monkeypatch.setenv("EARNEST_JUDGE", f"stub:{path}")
    code, out, err = run(fixture_repo("seeded-change"), monkeypatch, capsys, "check", "--judge")
    levels = {result["ruleId"]: result["level"] for result in sarif_run(out)["results"]}
    assert levels == {"earnest/judge-not-satisfied": "warning"}
    assert code == 0, err


def test_a_record_that_cannot_be_written_exits_two_with_empty_stdout(fixture_repo, monkeypatch, capsys, tmp_path):
    canned_model(monkeypatch, tmp_path)

    def refuse(*_):
        message = "disk full"
        raise OSError(message)

    monkeypatch.setattr(cli.reporter, "write_record", refuse)
    code, out, err = run(fixture_repo("seeded-change"), monkeypatch, capsys, "check", "--judge")
    assert (code, out) == (2, "")
    assert "disk full" in err


def test_the_tree_is_dirty_after_editing_a_scanned_file_and_not_after_editing_another(
    fixture_repo, monkeypatch, capsys
):
    repo = fixture_repo("seeded-change")
    monkeypatch.chdir(repo)
    (repo / "notes.txt").write_text("x\n", encoding="utf-8")
    assert not cli._read().dirty
    source = repo / "src/checkout/auth.py"
    source.write_text(source.read_text(encoding="utf-8") + "\n# edit\n", encoding="utf-8")
    assert cli._read().dirty


def test_evidence_implies_judge_so_without_a_model_it_exits_two(fixture_repo, monkeypatch, capsys):
    monkeypatch.delenv("EARNEST_JUDGE", raising=False)
    code, out, err = run(fixture_repo("seeded-change"), monkeypatch, capsys, "check", "--evidence")
    assert (code, out) == (2, "")
    assert err.startswith("earnest: ")


def recording(monkeypatch):
    """Replace `evidence._run`: the suite run writes a passing JUnit report; mutmut's result kills a mutant per line."""
    calls = []

    def fake(command, root, env):
        calls.append(command)
        for part in command:
            if part.startswith("--junitxml="):
                Path(part.partition("=")[2]).write_text("<testsuites/>", encoding="utf-8")
        return 0

    def killed(copy, path):
        lines = (copy / path).read_text(encoding="utf-8").count("\n") + 1
        return [evidence.Mutant(path, line, f"m.x_f__mutmut_{line}", 1) for line in range(1, lines + 1)]

    monkeypatch.setattr(evidence, "_run", fake)
    monkeypatch.setattr(evidence, "_mutants", killed)
    return calls


def test_check_with_evidence_runs_the_suite_and_mutmut_and_without_it_runs_neither(
    fixture_repo, monkeypatch, capsys, tmp_path
):
    canned_model(monkeypatch, tmp_path)
    repo = fixture_repo("seeded-change")
    calls = recording(monkeypatch)
    code, _, err = run(repo, monkeypatch, capsys, "check", "--evidence")
    assert code == 0, err
    suite, mutmut = calls
    assert any(part.startswith("--junitxml=") for part in suite)
    assert mutmut[1:] == ["-m", "mutmut", "run"]
    calls.clear()
    run(repo, monkeypatch, capsys, "check")
    run(repo, monkeypatch, capsys, "check", "--judge")
    assert calls == []


def test_check_with_evidence_raises_each_judged_requirement_with_no_surviving_mutant_to_evidenced(
    fixture_repo, monkeypatch, capsys, tmp_path
):
    canned_model(monkeypatch, tmp_path)
    repo = fixture_repo("seeded-change")
    recording(monkeypatch)  # every mutant is killed, so nothing survives
    _, judged, _ = run(repo, monkeypatch, capsys, "check", "--judge")
    levels = sarif_run(judged)["properties"]["traceLevels"]
    assert set(levels.values()) == {"judged"}
    code, out, err = run(repo, monkeypatch, capsys, "check", "--evidence")
    assert code == 0, err
    shown = sarif_run(out)
    assert shown["properties"]["traceLevels"] == dict.fromkeys(levels, "evidenced")
    assert shown["properties"]["percentages"] == {"traced": 100, "judged": 100, "evidenced": 100}
    assert shown["invocations"][0]["properties"]["layers"] == ["trace", "judge", "evidence"]


def test_a_mutmut_that_cannot_run_exits_two_with_one_line(fixture_repo, monkeypatch, capsys, tmp_path):
    canned_model(monkeypatch, tmp_path)
    monkeypatch.setattr(evidence, "_run", lambda *_: None)  # timed out
    code, out, err = run(fixture_repo("seeded-change"), monkeypatch, capsys, "check", "--evidence")
    assert (code, out) == (2, "")
    assert err.startswith("earnest: ")
    assert "timed out" in err
    assert len(err.splitlines()) == 1


ASSESSMENT = ".earnest/assessment.json"


def seed_evidence(repo, slot):
    """Write a record with an `evidence` slot, ignored by Git as `.earnest/` is."""
    (repo / ".earnest").mkdir()
    (repo / ".earnest" / ".gitignore").write_text("*\n", encoding="utf-8")
    data = {"version": 2, "judge": {"cache": {}}, "evidence": slot}
    (repo / ASSESSMENT).write_text(json.dumps(data), encoding="utf-8")


def held_evidence(repo):
    return json.loads((repo / ASSESSMENT).read_text(encoding="utf-8"))["evidence"]


STALE = {"key": {"regions": "old", "tests": "old", "tool": "mutmut 0"}, "result": "passed", "commit": "0" * 40}


def test_check_with_evidence_writes_each_entry_and_a_rerun_on_the_same_tree_writes_the_same_record(
    fixture_repo, monkeypatch, capsys, tmp_path
):
    canned_model(monkeypatch, tmp_path)
    repo = fixture_repo("seeded-change")
    recording(monkeypatch)  # every mutant is killed, so each judged requirement passes
    code, _, err = run(repo, monkeypatch, capsys, "check", "--evidence")
    assert code == 0, err
    first = (repo / ASSESSMENT).read_bytes()
    slot = held_evidence(repo)
    assert sorted(slot) == sorted(CANNED)
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True, check=True)
    for entry in slot.values():
        assert (entry["result"], entry["commit"], entry["dirty"]) == ("passed", head.stdout.strip(), False)
        assert sorted(entry["key"]) == ["regions", "tests", "tool"]
        assert entry["key"]["tool"].startswith("mutmut ")
    run(repo, monkeypatch, capsys, "check", "--evidence")
    assert (repo / ASSESSMENT).read_bytes() == first


def test_a_failing_tagged_test_fails_its_requirement_drops_the_unreached_and_keeps_the_rest(
    fixture_repo, monkeypatch, capsys, tmp_path
):
    canned_model(monkeypatch, tmp_path)
    repo = fixture_repo("seeded-change")
    elsewhere = {**STALE, "result": "failed"}
    held = {f"req~{name}~1": STALE for name in ("rate-limit", "audit-log")}
    seed_evidence(repo, {**held, "req~elsewhere~1": elsewhere})
    calls = []
    failing = '<testsuites><testcase file="tests/test_auth.py" name="test_count_failed_logins"><failure/></testcase>'

    def fake(command, root, env):
        calls.append(command)
        for part in command:
            if part.startswith("--junitxml="):
                Path(part.partition("=")[2]).write_text(failing + "</testsuites>", encoding="utf-8")
        return 0

    monkeypatch.setattr(evidence, "_run", fake)
    code, _, err = run(repo, monkeypatch, capsys, "check", "--evidence")
    assert code != 2, err
    assert not any("mutmut" in command for command in calls)  # with a failing test mutmut never runs
    slot = held_evidence(repo)
    assert sorted(slot) == ["req~elsewhere~1", "req~rate-limit~1"]  # lockout-notice and audit-log: no verdict
    assert slot["req~rate-limit~1"]["result"] == "failed"
    assert slot["req~rate-limit~1"]["key"] != STALE["key"]
    assert slot["req~elsewhere~1"] == elsewhere  # a requirement outside the run keeps its entry


def test_a_check_without_evidence_reads_the_slot_and_leaves_it_as_it_was(fixture_repo, monkeypatch, capsys, tmp_path):
    canned_model(monkeypatch, tmp_path)
    repo = fixture_repo("seeded-change")
    index = build_index(adapters.scan(repo, git.work_tree_files(repo)))
    entry = {**STALE, "key": evidence.keys(repo, index, ["req~rate-limit~1"])["req~rate-limit~1"]}  # the tree's key
    seed_evidence(repo, {"req~rate-limit~1": entry})
    _, out, _ = run(repo, monkeypatch, capsys, "check")
    assert sarif_run(out)["properties"]["traceLevels"]["req~rate-limit~1"] == "evidenced"
    _, out, _ = run(repo, monkeypatch, capsys, "check", "--judge")
    levels = sarif_run(out)["properties"]["traceLevels"]
    assert (levels["req~rate-limit~1"], levels["req~audit-log~1"]) == ("evidenced", "judged")
    assert held_evidence(repo) == {"req~rate-limit~1": entry}
