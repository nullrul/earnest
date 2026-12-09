"""Tests for earnest.cli: the two commands, and the exit code when a run cannot start or loses its reader."""

import json
import signal
import subprocess
import sys
from types import SimpleNamespace

import anthropic
import pytest

from earnest import adapters, cli, evidence, judge, reporter, specs
from tests.sarif import sarif_run, write
from tests.spec_text import block, spec
from tests.unit.test_judge_anthropic import MODEL, Messages, reply


LINT = [sys.executable, "-c", "import sys; from earnest.cli import main; sys.exit(main(['lint']))"]
A_SPEC = {"openspec/specs/a/spec.md": spec(block("A", "shop-req-1", "shop-scn-1"))}
COMMANDS = ["lint", "check"]


def test_a_command_is_required(capsys):
    with pytest.raises(SystemExit) as exit_info:
        cli.main([])
    assert exit_info.value.code == 2
    err = capsys.readouterr().err
    assert "lint" in err
    assert "check" in err


def test_main_leaves_the_callers_signal_handlers_as_it_found_them(files_repo, monkeypatch, capsys):
    names = [name for name in ("SIGTERM", "SIGHUP") if hasattr(signal, name)]
    before = [signal.getsignal(getattr(signal, name)) for name in names]
    monkeypatch.chdir(files_repo(A_SPEC))
    assert cli.main(["lint"]) == 1  # the requirement has no code and no test
    assert [signal.getsignal(getattr(signal, name)) for name in names] == before
    with pytest.raises(SystemExit):
        cli.main([])
    assert [signal.getsignal(getattr(signal, name)) for name in names] == before
    capsys.readouterr()


@pytest.mark.parametrize("command", COMMANDS)
def test_a_folder_that_cannot_be_found_exits_2_with_one_line_on_stderr(command, monkeypatch, capsys):
    def gone():
        message = "the working folder is gone"
        raise FileNotFoundError(message)

    monkeypatch.setattr(cli.Path, "cwd", gone)
    assert cli.main([command]) == 2
    out, err = capsys.readouterr()
    assert out == ""
    assert err == "earnest: the working folder is gone\n"


@pytest.mark.parametrize(("command", "function"), [("lint", "_lint"), ("check", "_check")])
def test_an_interrupted_run_exits_2_with_one_line_on_stderr(command, function, monkeypatch, capsys):
    def interrupt(_):
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, function, interrupt)
    assert cli.main([command]) == 2
    out, err = capsys.readouterr()
    assert out == ""
    assert err == "earnest: interrupted\n"


def test_a_reader_that_goes_away_early_gets_exit_code_2_and_no_traceback(files_repo):
    repo = files_repo(A_SPEC)
    with subprocess.Popen(LINT, cwd=repo, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as lint:
        lint.stdout.close()
        err = lint.stderr.read()
    assert lint.returncode == 2
    assert b"Traceback" not in err


def test_a_reader_of_the_summary_that_goes_away_early_gets_exit_code_2(files_repo):
    repo = files_repo(A_SPEC)
    with subprocess.Popen(LINT, cwd=repo, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE) as lint:
        lint.stderr.close()
    assert lint.returncode == 2


def run(repo, monkeypatch, capsys, *args):
    monkeypatch.chdir(repo)
    code = cli.main(list(args))
    out, err = capsys.readouterr()
    return code, out, err


@pytest.mark.parametrize("command", COMMANDS)
def test_a_symlinked_earnest_directory_exits_two_and_writes_nothing_outside_the_repo(
    command, fixture_repo, tmp_path, monkeypatch, capsys
):
    canned_model(monkeypatch, tmp_path)
    repo = fixture_repo("seeded-change")
    outside = tmp_path / "outside"
    outside.mkdir()
    (repo / ".earnest").symlink_to(outside)
    code, out, err = run(repo, monkeypatch, capsys, command)
    assert (code, out) == (2, "")
    assert ".earnest" in err
    assert len(err.splitlines()) == 1
    assert list(outside.iterdir()) == []


@pytest.mark.parametrize("command", COMMANDS)
def test_a_symlinked_record_exits_two_and_leaves_the_symlink_and_its_target_alone(
    command, fixture_repo, tmp_path, monkeypatch, capsys
):
    canned_model(monkeypatch, tmp_path)
    repo = fixture_repo("seeded-change")
    target = tmp_path / "outside.bin"
    target.write_bytes(b"\xff\xfe secret bytes")
    (repo / ".earnest").mkdir()
    (repo / ".earnest" / "assessment.json").symlink_to(target)
    code, out, err = run(repo, monkeypatch, capsys, command)
    assert (code, out) == (2, "")
    assert ".earnest/assessment.json is a symlink" in err
    assert len(err.splitlines()) == 1
    assert "secret" not in err
    assert (repo / ".earnest" / "assessment.json").readlink() == target
    assert target.read_bytes() == b"\xff\xfe secret bytes"


@pytest.mark.parametrize("command", COMMANDS)
def test_corrupt_record_exits_two_with_empty_stdout(command, fixture_repo, monkeypatch, capsys, tmp_path):
    canned_model(monkeypatch, tmp_path)
    repo = fixture_repo("seeded-change")
    write(repo, ".earnest/assessment.json", "{not json")
    code, out, err = run(repo, monkeypatch, capsys, command)
    assert (code, out) == (2, "")
    assert ".earnest/assessment.json" in err


@pytest.mark.parametrize("value", [None, "foo:x", "stub:no-such-file.json", "stub:{list}"])
def test_check_without_a_model_that_can_run_exits_two_with_one_line(fixture_repo, monkeypatch, capsys, tmp_path, value):
    if value == "stub:{list}":
        (tmp_path / "list.json").write_text("[]")
        value = f"stub:{tmp_path / 'list.json'}"
    if value is None:
        monkeypatch.delenv("EARNEST_JUDGE", raising=False)
    else:
        monkeypatch.setenv("EARNEST_JUDGE", value)
    code, out, err = run(fixture_repo("seeded-change"), monkeypatch, capsys, "check")
    assert (code, out) == (2, "")
    assert len(err.splitlines()) == 1
    assert err.startswith("earnest: ")
    if value is None:
        assert "EARNEST_JUDGE" in err


def test_check_without_a_model_exits_two_naming_the_variable_before_it_reads_a_file(fixture_repo, monkeypatch, capsys):
    def read(*_):
        message = "a file was read before the model was loaded"
        raise AssertionError(message)

    for module, name in ((specs, "read"), (adapters, "scan"), (reporter, "read_record")):
        monkeypatch.setattr(module, name, read)
    monkeypatch.delenv("EARNEST_JUDGE", raising=False)
    code, out, err = run(fixture_repo("seeded-change"), monkeypatch, capsys, "check")
    assert (code, out) == (2, "")
    assert "EARNEST_JUDGE" in err
    assert len(err.splitlines()) == 1


@pytest.mark.parametrize("command", COMMANDS)
def test_an_error_finding_exits_one(command, files_repo, monkeypatch, capsys, tmp_path):
    canned_model(monkeypatch, tmp_path)
    recording(monkeypatch)
    code, out, err = run(files_repo(A_SPEC), monkeypatch, capsys, command)  # the requirement has no code and no test
    assert code == 1, err
    assert {result["level"] for result in sarif_run(out)["results"]} == {"error"}


@pytest.mark.parametrize("command", COMMANDS)
def test_a_folder_without_openspec_exits_two_with_one_line(command, files_repo, monkeypatch, capsys, tmp_path):
    canned_model(monkeypatch, tmp_path)
    code, out, err = run(files_repo({"notes.txt": "no specs here\n"}), monkeypatch, capsys, command)
    assert (code, out) == (2, "")
    assert "OpenSpec" in err
    assert len(err.splitlines()) == 1


def tree(repo):
    """Return the bytes of each file below repo, by path."""
    return {path.relative_to(repo): path.read_bytes() for path in repo.rglob("*") if path.is_file()}


def test_lint_needs_no_model_and_writes_no_file(fixture_repo, monkeypatch, capsys):
    monkeypatch.delenv("EARNEST_JUDGE", raising=False)
    repo = fixture_repo("seeded-change")
    before = tree(repo)
    code, out, err = run(repo, monkeypatch, capsys, "lint")
    assert code in (0, 1), err
    assert tree(repo) == before
    shown = sarif_run(out)
    assert shown["invocations"][0]["properties"]["layers"] == ["trace"]
    assert "observations" not in shown["properties"]


def test_lint_does_not_load_the_model_that_EARNEST_JUDGE_names(fixture_repo, monkeypatch, capsys):  # noqa: N802
    monkeypatch.setenv("EARNEST_JUDGE", "foo:x")  # a value that load_model refuses
    code, _, err = run(fixture_repo("seeded-change"), monkeypatch, capsys, "lint")
    assert code in (0, 1), err


VERDICT = {"result": "satisfied", "reasoning": "ok", "location": {"file": "src/checkout/auth.py", "line": 5}}
CANNED = {
    f"checkout-req-{number}": dict.fromkeys(judge.QUESTIONS, VERDICT)
    for number in (1, 2, 3)  # rate limit, notice, log
}


def canned_model(monkeypatch, tmp_path, canned=CANNED):
    path = tmp_path / "verdicts.json"
    path.write_text(json.dumps(canned))
    monkeypatch.setenv("EARNEST_JUDGE", f"stub:{path}")


def test_check_shows_claude_the_project_s_code(fixture_repo, monkeypatch, capsys):
    recording(monkeypatch)
    messages = Messages(reply(json.dumps(VERDICT)))
    monkeypatch.setattr(anthropic, "Anthropic", lambda: SimpleNamespace(messages=messages))
    monkeypatch.setenv("EARNEST_JUDGE", MODEL)
    repo = fixture_repo("seeded-change")
    code, _, err = run(repo, monkeypatch, capsys, "check")
    assert code in (0, 1), err
    asked = "".join(request["messages"][0]["content"] for request in messages.requests)
    source = (repo / "src/checkout/auth.py").read_text(encoding="utf-8").splitlines()
    assert any(line.strip() and line in asked for line in source if not line.lstrip().startswith("#"))


def test_check_names_its_layers_model_and_prompt_in_the_invocation(fixture_repo, monkeypatch, capsys, tmp_path):
    canned_model(monkeypatch, tmp_path)
    recording(monkeypatch)
    code, out, _ = run(fixture_repo("seeded-change"), monkeypatch, capsys, "check")
    (invocation,) = sarif_run(out)["invocations"]
    assert invocation["properties"]["layers"] == ["trace", "judge", "evidence"]
    assert invocation["properties"]["model"].startswith("stub:sha256:")
    assert invocation["properties"]["prompt"].startswith("sha256:")
    assert len(sarif_run(out)["properties"]["observations"]) == 6
    assert code == 0


def test_a_check_whose_only_finding_is_a_warning_exits_zero(fixture_repo, monkeypatch, capsys, tmp_path):
    recording(monkeypatch)
    unmet = {**VERDICT, "result": "not-satisfied"}
    canned_model(monkeypatch, tmp_path, {**CANNED, "checkout-req-1": dict.fromkeys(judge.QUESTIONS, unmet)})
    code, out, err = run(fixture_repo("seeded-change"), monkeypatch, capsys, "check")
    levels = {result["ruleId"]: result["level"] for result in sarif_run(out)["results"]}
    assert levels == {"earnest/judge-not-satisfied": "warning"}
    assert code == 0, err


def test_a_record_that_cannot_be_written_exits_two_with_empty_stdout(fixture_repo, monkeypatch, capsys, tmp_path):
    canned_model(monkeypatch, tmp_path)
    recording(monkeypatch)

    def refuse(*_):
        message = "disk full"
        raise OSError(message)

    monkeypatch.setattr(cli.reporter, "write_record", refuse)
    code, out, err = run(fixture_repo("seeded-change"), monkeypatch, capsys, "check")
    assert (code, out) == (2, "")
    assert "disk full" in err


def recording(monkeypatch):
    """Run coverage and record pytest and mutmut invocations, substituting a killed result for each mutant."""
    calls = []
    process = evidence._process

    def record(command, root, env):
        if command[1:3] == ["-m", "pytest"]:
            calls.append(command)
        if command[1:3] == ["-m", "mutmut"]:
            calls.append(command)
            return subprocess.CompletedProcess(command, 0, b"", b"")
        return process(command, root, env)

    def killed(copy, path):
        lines = (copy / path).read_text(encoding="utf-8").count("\n") + 1
        return [evidence.Mutant(path, line, f"m.x_f__mutmut_{line}", 1) for line in range(1, lines + 1)]

    monkeypatch.setattr(evidence, "_process", record)
    monkeypatch.setattr(evidence, "_mutants", killed)
    return calls


def test_check_runs_the_suite_and_mutmut_each_time_and_lint_runs_neither(fixture_repo, monkeypatch, capsys, tmp_path):
    canned_model(monkeypatch, tmp_path)
    repo = fixture_repo("seeded-change")
    calls = recording(monkeypatch)
    code, _, err = run(repo, monkeypatch, capsys, "check")
    assert code == 0, err
    suite, mutmut = calls
    assert any(part.startswith("--junitxml=") for part in suite)
    assert mutmut[1:] == ["-m", "mutmut", "run"]
    run(repo, monkeypatch, capsys, "check")
    assert len(calls) == 4  # a second check runs the suite and mutmut again
    calls.clear()
    run(repo, monkeypatch, capsys, "lint")
    assert calls == []


def test_check_raises_each_judged_requirement_with_no_surviving_mutant_to_evidenced(
    fixture_repo, monkeypatch, capsys, tmp_path
):
    canned_model(monkeypatch, tmp_path)
    repo = fixture_repo("seeded-change")
    recording(monkeypatch)  # every mutant is killed, so nothing survives
    _, linted, _ = run(repo, monkeypatch, capsys, "lint")
    levels = sarif_run(linted)["properties"]["traceLevels"]
    assert set(levels.values()) == {"traced"}
    code, out, err = run(repo, monkeypatch, capsys, "check")
    assert code == 0, err
    shown = sarif_run(out)
    assert shown["properties"]["traceLevels"] == dict.fromkeys(levels, "evidenced")
    assert shown["properties"]["percentages"] == {"traced": 100, "judged": 100, "evidenced": 100}
    assert shown["invocations"][0]["properties"]["layers"] == ["trace", "judge", "evidence"]


def test_a_mutmut_that_cannot_run_exits_two_with_one_line(fixture_repo, monkeypatch, capsys, tmp_path):
    canned_model(monkeypatch, tmp_path)
    run_command = evidence._run
    monkeypatch.setattr(
        evidence, "_run", lambda command, *args: None if "mutmut" in command else run_command(command, *args)
    )
    code, out, err = run(fixture_repo("seeded-change"), monkeypatch, capsys, "check")
    assert (code, out) == (2, "")
    assert err.startswith("earnest: ")
    assert "timed out" in err
    assert len(err.splitlines()) == 1


ASSESSMENT = ".earnest/assessment.json"


def seed_evidence(repo, slot):
    """Write a record with an `evidence` slot."""
    (repo / ".earnest").mkdir()
    data = {"version": 3, "judge": {"requirements": {}}, "evidence": slot}
    (repo / ASSESSMENT).write_text(json.dumps(data), encoding="utf-8")


def held_evidence(repo):
    return json.loads((repo / ASSESSMENT).read_text(encoding="utf-8"))["evidence"]


# an entry of an earlier release, which named the commit it was made at
STALE = {
    "key": {"regions": "old", "tests": "old", "tool": "mutmut 0"},
    "result": "passed",
    "commit": "0" * 40,
    "dirty": False,
}


def test_check_writes_each_evidence_entry_and_a_rerun_on_the_same_tree_writes_the_same_record(
    fixture_repo, monkeypatch, capsys, tmp_path
):
    canned_model(monkeypatch, tmp_path)
    repo = fixture_repo("seeded-change")
    recording(monkeypatch)  # every mutant is killed, so each judged requirement passes
    code, _, err = run(repo, monkeypatch, capsys, "check")
    assert code == 0, err
    first = (repo / ASSESSMENT).read_bytes()
    slot = held_evidence(repo)
    assert sorted(slot) == sorted(CANNED)
    for entry in slot.values():
        assert entry["result"] == "passed"
        assert sorted(entry["key"]) == ["regions", "tests", "tool"]
        assert entry["key"]["tool"].startswith("mutmut ")
    run(repo, monkeypatch, capsys, "check")
    assert (repo / ASSESSMENT).read_bytes() == first


def test_a_failing_tagged_test_fails_its_requirement_drops_the_unreached_and_keeps_the_rest(
    fixture_repo, monkeypatch, capsys, tmp_path
):
    canned_model(monkeypatch, tmp_path)
    repo = fixture_repo("seeded-change")
    elsewhere = {**STALE, "result": "failed"}
    held = {f"checkout-req-{number}": STALE for number in (1, 3)}
    seed_evidence(repo, {**held, "checkout-req-9": elsewhere})
    calls = recording(monkeypatch)
    test_file = repo / "tests/test_auth.py"
    test_file.write_text(test_file.read_text().replace("count_failed_logins(3) == 3", "count_failed_logins(3) == -1"))
    code, _, err = run(repo, monkeypatch, capsys, "check")
    assert code != 2, err
    assert not any("mutmut" in command for command in calls)  # with a failing test mutmut never runs
    slot = held_evidence(repo)
    assert sorted(slot) == ["checkout-req-1", "checkout-req-9"]  # the notice and the log: no verdict
    assert slot["checkout-req-1"]["result"] == "failed"
    assert slot["checkout-req-1"]["key"] != STALE["key"]
    assert slot["checkout-req-9"] == elsewhere  # a requirement outside the run keeps its entry


def test_lint_reports_the_evidence_levels_the_record_holds_and_leaves_the_slot_as_it_was(
    fixture_repo, monkeypatch, capsys, tmp_path
):
    repo = fixture_repo("seeded-change")
    canned_model(monkeypatch, tmp_path)
    recording(monkeypatch)
    code, _, err = run(repo, monkeypatch, capsys, "check")
    assert code == 0, err
    record = json.loads((repo / ASSESSMENT).read_text())
    entry = record["evidence"]["checkout-req-1"]
    record["evidence"] = {"checkout-req-1": entry}
    (repo / ASSESSMENT).write_text(json.dumps(record))
    _, out, err = run(repo, monkeypatch, capsys, "lint")
    shown = sarif_run(out)
    levels = shown["properties"]["traceLevels"]
    assert (levels["checkout-req-1"], levels["checkout-req-3"]) == ("evidenced", "traced")
    assert shown["invocations"][0]["properties"]["layers"] == ["trace"]  # the layers it ran, not the levels it read
    assert err.startswith("traced 100%, judged 33%, evidenced 33%; requirements: 3\n")
    assert held_evidence(repo) == {"checkout-req-1": entry}
