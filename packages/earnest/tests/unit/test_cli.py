"""Tests for earnest.cli: the two commands, and the exit code when a run cannot start or loses its reader."""

import configparser
import json
import signal
import subprocess
import sys
from dataclasses import replace
from unittest.mock import Mock

import pytest

from earnest import adapters, cli, evidence, judge, reporter, specs
from earnest.judge import equivalent
from tests.bdd_support import pair
from tests.conftest import lay_over, location_cell, verdicts_file
from tests.judge_support import answer, cli_result, fake_claude
from tests.sarif import REQUIREMENTS, child_env, located, sarif_run, write
from tests.spec_text import block, code, spec


LINT = [sys.executable, "-c", "import sys; from earnest.cli import main; sys.exit(main(['lint']))"]
A_SPEC = {"openspec/specs/a/spec.md": spec(block("A", "shop-req-1", "shop-scn-1"))}
COMMANDS = ["lint", "check"]
SELECTOR = "claude-code:claude-opus-5-5"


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
    def interrupt(*_, **_options):
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, function, interrupt)
    assert cli.main([command]) == 2
    out, err = capsys.readouterr()
    assert out == ""
    assert err == "earnest: interrupted\n"


def test_a_reader_that_goes_away_early_gets_exit_code_2_and_no_traceback(files_repo):
    repo = files_repo(A_SPEC)
    with subprocess.Popen(LINT, cwd=repo, env=child_env(), stdout=subprocess.PIPE, stderr=subprocess.PIPE) as lint:
        lint.stdout.close()
        err = lint.stderr.read()
    assert lint.returncode == 2
    assert b"Traceback" not in err


def test_a_reader_of_the_summary_that_goes_away_early_gets_exit_code_2(files_repo):
    repo = files_repo(A_SPEC)
    with subprocess.Popen(LINT, cwd=repo, env=child_env(), stdout=subprocess.DEVNULL, stderr=subprocess.PIPE) as lint:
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


@pytest.mark.parametrize("value", ["stub:no-such-file.json", "stub:{list}"])
def test_check_without_a_model_that_can_run_exits_two_with_one_line(fixture_repo, monkeypatch, capsys, tmp_path, value):
    fake = fake_claude(tmp_path, monkeypatch)
    if value == "stub:{list}":
        (tmp_path / "list.json").write_text("[]")
        value = f"stub:{tmp_path / 'list.json'}"
    monkeypatch.setenv("EARNEST_JUDGE", value)
    code, out, err = run(fixture_repo("seeded-change"), monkeypatch, capsys, "check")
    assert (code, out) == (2, "")
    assert len(err.splitlines()) == 1
    assert err.startswith("earnest: ")
    assert "stub" in err
    assert fake.calls == []
    fake.sdk.assert_not_called()


@pytest.mark.parametrize("command", COMMANDS)
def test_an_error_finding_exits_one(command, files_repo, monkeypatch, capsys, tmp_path):
    canned_model(monkeypatch, tmp_path)
    recording(monkeypatch)
    code, out, err = run(files_repo(A_SPEC), monkeypatch, capsys, command)  # the requirement has no code and no test
    assert code == 1, err
    assert {result["level"] for result in sarif_run(out)["results"]} == {"error"}


def tree(repo):
    """Return the bytes of each file below repo, by path."""
    return {path.relative_to(repo): path.read_bytes() for path in repo.rglob("*") if path.is_file()}


VERDICT = {"result": "satisfied", "reasoning": "ok", "location": {"file": "src/checkout/auth.py", "line": 5}}
CANNED = {
    f"checkout-req-{number}": dict.fromkeys(judge.QUESTIONS, VERDICT)
    for number in (1, 2, 3)  # rate limit, notice, log
}


def canned_model(monkeypatch, tmp_path, canned=CANNED):
    path = tmp_path / "verdicts.json"
    path.write_text(json.dumps(canned))
    monkeypatch.setenv("EARNEST_JUDGE", f"stub:{path}")


# Each return and its linked assertion happen to share a line number in these two files.
CHECKOUT_LINES = {"checkout-req-1": 6, "checkout-req-2": 11, "checkout-req-3": 16}
CHECKOUT_PATHS = {"implemented": "src/checkout/auth.py", "tested": "tests/test_auth.py"}


def judged_checkout(fixture_repo, monkeypatch, capsys, tmp_path):
    fake = fake_claude(tmp_path, monkeypatch)
    pairs = [
        {kind: answer(file=path, line=line, reasoning="private-reason") for kind, path in CHECKOUT_PATHS.items()}
        for line in CHECKOUT_LINES.values()
    ]
    fake.configure(*map(cli_result, pairs))
    processes = recording(monkeypatch)
    monkeypatch.setenv("EARNEST_JUDGE", SELECTOR)
    repo = fixture_repo("seeded-change")
    code, out, err = run(repo, monkeypatch, capsys, "check")
    assert code == 0, err
    fake.sdk.assert_not_called()
    assert [call["kind"] for call in fake.calls] == ["status", "print"] * len(CHECKOUT_LINES)
    return repo, fake, processes, out


# [utest->earnest-req-35]
def test_check_shows_claude_the_project_s_code(fixture_repo, monkeypatch, capsys, tmp_path):
    repo, fake, _, out = judged_checkout(fixture_repo, monkeypatch, capsys, tmp_path)
    calls = fake.calls
    for request, (subject, line) in zip(calls[1::2], CHECKOUT_LINES.items(), strict=True):
        prompt = request["stdin"]
        assert [req for req in CHECKOUT_LINES if f"[utest->{req}]" in prompt] == [subject]
        for kind, path in CHECKOUT_PATHS.items():
            assert prompt.count(f"Question: {kind}\n") == 1
            assert (repo / path).read_text(encoding="utf-8").splitlines()[line - 1] in prompt
    observed = sarif_run(out)["properties"]["observations"]
    assert sorted((item["subject"], item["question"], location_cell(item["location"])) for item in observed) == [
        (subject, kind, f"{path}:{line}")
        for subject, line in CHECKOUT_LINES.items()
        for kind, path in CHECKOUT_PATHS.items()
    ]


@pytest.mark.parametrize("command", COMMANDS)
@pytest.mark.parametrize("duplicate", ["extension", "verdict"])
def test_duplicate_assessment_keys_stop_lint_and_check_before_execution(
    fixture_repo, monkeypatch, capsys, tmp_path, *, command, duplicate
):
    repo, fake, processes, _ = judged_checkout(fixture_repo, monkeypatch, capsys, tmp_path)
    path = repo / ASSESSMENT
    saved = json.loads(path.read_bytes())
    original = json.dumps(saved).encode()
    assert saved["version"] == 4
    entry = saved["judge"]["requirements"]["checkout-req-1"]
    assert entry["model"] == SELECTOR
    if duplicate == "extension":
        broken = b'{"private-key":"private-first","private-key":"private-last",' + original[1:]
    else:
        verdict = entry["verdicts"]["implemented"]
        assert verdict["result"] == "satisfied"
        target = json.dumps(verdict).encode()
        broken = original.replace(target, b'{"result":"not-satisfied",' + target[1:], 1)
    assert broken != original
    # A default decoder discards the first value, leaving apparently reusable verdicts.
    assert json.loads(broken)["judge"] == saved["judge"]
    path.write_bytes(broken)
    previous = fake.calls
    processes.clear()
    forbid_after_measurement(monkeypatch)
    monkeypatch.setattr(subprocess, "Popen", Mock(side_effect=AssertionError("unexpected process")))
    code, out, err = run(repo, monkeypatch, capsys, command)
    assert (code, out) == (2, "")
    assert len(err.splitlines()) == 1
    assert ASSESSMENT in err
    assert "private-" not in err
    assert "satisfied" not in err
    assert processes == []
    assert fake.calls == previous
    fake.sdk.assert_not_called()
    assert path.read_bytes() == broken


@pytest.fixture
def unavailable_claude(tmp_path, monkeypatch):
    fake = fake_claude(tmp_path, monkeypatch)
    # Leave only the test tools on the closed PATH.
    fake.executable.rename(fake.home / "claude")
    return fake


def stopped_before_login(fixture_repo, monkeypatch, capsys, fake):
    """Measure once and stop before either judge process, mutation or assessment replacement."""
    repo = fixture_repo("seeded-change")
    before = tree(repo)
    calls = recording(monkeypatch)
    for owner, name in ((evidence, "gather"), (reporter, "write_record")):
        monkeypatch.setattr(owner, name, Mock(side_effect=AssertionError(f"unexpected call to {name}")))
    monkeypatch.setenv("EARNEST_JUDGE", SELECTOR)
    code, out, err = run(repo, monkeypatch, capsys, "check")
    assert (code, out) == (2, "")
    assert len(err.splitlines()) == 1
    (suite,) = calls
    assert suite[1:3] == ["-m", "pytest"]
    assert fake.calls == []
    fake.sdk.assert_not_called()
    assert tree(repo) == before
    return err


# [utest->earnest-req-37]
def test_check_reports_unavailable_claude_code_after_measurement(fixture_repo, monkeypatch, capsys, unavailable_claude):
    err = stopped_before_login(fixture_repo, monkeypatch, capsys, unavailable_claude)
    assert "Claude Code is unavailable" in err


# [utest->earnest-req-36]
@pytest.mark.parametrize("variable", ["CLAUDE_CONFIG_DIR", "HOME"])
@pytest.mark.parametrize("value", ["", "relative-private-profile"])
def test_check_rejects_nonabsolute_profile_paths_before_login(
    fixture_repo, monkeypatch, capsys, tmp_path, *, variable, value
):
    fake = fake_claude(tmp_path, monkeypatch)
    monkeypatch.setenv(variable, value)
    err = stopped_before_login(fixture_repo, monkeypatch, capsys, fake)
    assert "Claude Code configuration" in err
    assert "relative-private-profile" not in err
    assert str(tmp_path) not in err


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

    def record(command, root, env, *over):
        if command[1:3] == ["-m", "pytest"]:
            calls.append(command)
        return process(command, root, env, *over)

    def mutate(parts, label, files, time_limit):
        ((root, _, _, command, _),) = parts
        calls.append([*command[:3], "mutmut", label])
        cfg = configparser.ConfigParser()
        cfg.read(root / "setup.cfg")
        targets = cfg["mutmut"]["pytest_add_cli_args_test_selection"].splitlines()
        stats = {"duration_by_test": {node.removeprefix("./"): 0.1 for node in targets if node}}
        write(root, "mutants/mutmut-stats.json", json.dumps(stats))

    def mutants(copy, path, subject):
        lines = (copy / path).read_text(encoding="utf-8").count("\n") + 1
        return [evidence.Mutant(path, line, f"m.x_f__mutmut_{line}", None, subject) for line in range(1, lines + 1)]

    def killed(part, targets):
        return [
            replace(mutant, code=1) for _, found in targets.values() for mutant in found if mutant.key in part.names
        ]

    def tries(part):
        reqs = frozenset(json.loads((part.observer / "order.json").read_text())["tests"])
        return [evidence._Try(name, reqs, 1) for name in part.names]

    monkeypatch.setattr(evidence, "_process", record)
    monkeypatch.setattr(evidence, "_mutate", mutate)
    # This fake tool generates a mutant on every line and reports them all killed.
    monkeypatch.setattr(evidence, "_targets", lambda copy, req, files: {f: ("", mutants(copy, f, req)) for f in files})
    monkeypatch.setattr(evidence, "_tried", killed)
    monkeypatch.setattr(evidence, "_tries", tries)
    monkeypatch.setattr(evidence, "_proven", lambda found, _: found)
    return calls


def test_check_runs_the_suite_and_mutmut_each_time_and_lint_runs_neither(fixture_repo, monkeypatch, capsys, tmp_path):
    canned_model(monkeypatch, tmp_path)
    repo = fixture_repo("seeded-change")
    calls = recording(monkeypatch)
    code, _, err = run(repo, monkeypatch, capsys, "check")
    assert code == 0, err
    suite, *campaigns = calls
    assert any(part.startswith("--junitxml=") for part in suite)
    assert [cmd[1:] for cmd in campaigns] == [["-P", "-s", "mutmut", ", ".join(CANNED)]]
    calls.clear()
    code, _, err = run(repo, monkeypatch, capsys, "check")
    assert code == 0, err
    assert calls[0][1:3] == ["-m", "pytest"]
    assert calls[1:] == campaigns
    calls.clear()
    run(repo, monkeypatch, capsys, "lint")
    assert calls == []


def test_an_incomplete_mutation_saves_nothing(fixture_repo, monkeypatch, capsys, tmp_path):
    canned_model(monkeypatch, tmp_path)
    repo = fixture_repo("seeded-change")
    calls = recording(monkeypatch)

    killed = evidence._tried
    monkeypatch.setattr(evidence, "_tried", lambda *args: [replace(each, code=36) for each in killed(*args)])
    code, out, err = run(repo, monkeypatch, capsys, "check")
    assert (code, out) == (2, "")
    assert "timeout" in err
    assert ["mutmut" in cmd for cmd in calls] == [False, True]
    assert not (repo / ASSESSMENT).exists()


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
    write(tmp_path, "sleeping.py", "import time; time.sleep(60)")
    monkeypatch.setattr(evidence, "_RUNNER", tmp_path / "sleeping.py")
    repo = fixture_repo("seeded-change")
    write(repo, "earnest.toml", "[mutation]\ntime_limit = 1\n")
    code, out, err = run(repo, monkeypatch, capsys, "check")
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


def test_an_edit_during_the_mutation_run_preserves_the_assessment(fixture_repo, monkeypatch, capsys, tmp_path):
    canned_model(monkeypatch, tmp_path)
    repo = fixture_repo("seeded-change")
    seed_evidence(repo, {"checkout-req-2": STALE})
    before = (repo / ASSESSMENT).read_bytes()
    recording(monkeypatch)
    mutate = evidence._mutate
    source = repo / "src/checkout/auth.py"
    original = source.read_text(encoding="utf-8")
    edited = original.replace('return "Try again later."', 'return "Try again later."  # edited')
    assert edited != original

    def edit_during_run(*args):
        source.write_text(edited, encoding="utf-8")
        mutate(*args)

    monkeypatch.setattr(evidence, "_mutate", edit_during_run)
    code, out, err = run(repo, monkeypatch, capsys, "check")
    assert source.read_text(encoding="utf-8") == edited
    assert (code, out) == (2, "")
    assert "checkout-req-2" in err
    assert "changed" in err
    assert (repo / ASSESSMENT).read_bytes() == before


def test_no_mutation_target_leaves_the_requirement_judged_and_clears_old_credit(
    fixture_repo, monkeypatch, capsys, tmp_path
):
    canned_model(monkeypatch, tmp_path)
    repo = fixture_repo("seeded-change")
    seed_evidence(repo, {"checkout-req-1": STALE, "checkout-req-3": STALE})
    code, out, err = run(repo, monkeypatch, capsys, "check")
    assert code == 1, err
    assert err.count("mutation testing can check nothing") == 2
    assert sarif_run(out)["properties"]["traceLevels"] == {
        "checkout-req-1": "judged",
        "checkout-req-2": "evidenced",
        "checkout-req-3": "judged",
    }
    assert set(held_evidence(repo)) == {"checkout-req-2"}


@pytest.mark.parametrize(
    ("failure", "reason"),
    [
        ("generator", "targets for checkout-req-1"),
        ("job", "exited with 1 for checkout-req-1, checkout-req-2, checkout-req-3"),
        ("partial", "auth.py"),
        ("wrong module", "auth.py"),
    ],
)
def test_incomplete_mutation_work_preserves_the_assessment(
    fixture_repo, monkeypatch, capsys, tmp_path, *, failure, reason
):
    canned_model(monkeypatch, tmp_path)
    repo = fixture_repo("seeded-change")
    seed_evidence(repo, {"checkout-req-1": STALE})
    before = (repo / ASSESSMENT).read_bytes()
    process, mutate = evidence._process, evidence._mutate

    def generate(command, root, env, *over):
        if evidence._TARGETS in command:
            return subprocess.CompletedProcess(command, 1, b"{}\n", b"")
        return process(command, root, env, *over)

    def incomplete(parts, *args):
        if failure == "job":
            parts = [each._replace(command=[sys.executable, "-c", "raise SystemExit(1)"]) for each in parts]
        mutate(parts, *args)
        if failure in ("partial", "wrong module"):
            # Keep genuine kills in the disposable report. Change one association only.
            report = parts[0].copy / "mutants/src/checkout/auth.py.meta"
            data = json.loads(report.read_text(encoding="utf-8"))
            codes = data["exit_code_by_key"]
            assert len(codes) > 1
            key, code = codes.popitem()
            if failure == "wrong module":
                codes["unrelated." + key.rpartition(".")[2]] = code
            report.write_text(json.dumps(data), encoding="utf-8")

    if failure == "generator":
        monkeypatch.setattr(evidence, "_process", generate)
    monkeypatch.setattr(evidence, "_mutate", incomplete)
    code, out, err = run(repo, monkeypatch, capsys, "check")
    assert (code, out) == (2, "")
    assert "mutmut" in err
    assert "incomplete" in err
    assert reason in err
    assert (repo / ASSESSMENT).read_bytes() == before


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
    for subject, entry in slot.items():
        assert entry["result"] == "passed"
        assert sorted(entry["key"]) == ["bdd", "detection", "pool", "regions", "tests", "tool"]
        (claim,) = entry["key"]["bdd"]
        assert claim["scenario"] == subject.replace("-req-", "-scn-")
        assert claim["feature"] == "tests/lockout.feature"
        assert claim["paths"] == ["tests/test_lockout_bdd.py"]
        assert claim["node"].startswith("tests/test_lockout_bdd.py::test_")
        assert claim["digest"].startswith("sha256:")
        assert entry["key"]["detection"] == "linked-test-failure-v8"
        assert entry["key"]["tool"].startswith("mutmut ")
    run(repo, monkeypatch, capsys, "check")
    assert (repo / ASSESSMENT).read_bytes() == first


def test_lint_requires_the_feature_and_step_sources_from_the_measured_run(fixture_repo, monkeypatch, capsys, tmp_path):
    repo = fixture_repo("seeded-change")
    canned_model(monkeypatch, tmp_path)
    calls = recording(monkeypatch)
    status, _, err = run(repo, monkeypatch, capsys, "check")
    assert status == 0, err
    calls.clear()
    record = (repo / ASSESSMENT).read_bytes()

    def levels(expected):
        status, out, err = run(repo, monkeypatch, capsys, "lint")
        assert status == 0, err
        assert sarif_run(out)["properties"]["traceLevels"] == dict.fromkeys(CANNED, expected)
        assert not calls
        assert (repo / ASSESSMENT).read_bytes() == record

    levels("evidenced")
    for path in ("tests/lockout.feature", "tests/test_lockout_bdd.py"):
        source = repo / path
        original = source.read_bytes()
        source.write_bytes(original + b"\n# Edited after the run.\n")
        levels("traced")
        source.write_bytes(original)
        levels("evidenced")


def forbid_after_measurement(monkeypatch):
    for owner, name in (
        (judge, "judge"),
        (judge.Stub, "ask"),
        (judge, "_moved"),
        (judge, "overrides"),
        (evidence, "gather"),
        (reporter, "write_record"),
    ):
        monkeypatch.setattr(owner, name, Mock(side_effect=AssertionError(f"unexpected call to {name}")))


# [utest->earnest-req-33]
def test_a_failed_mandatory_test_blocks_questions_reuse_overrides_mutations_and_writes(
    fixture_repo, monkeypatch, capsys, tmp_path
):
    canned_model(monkeypatch, tmp_path)
    repo = lay_over(fixture_repo("seeded-change"), "seeded-change", "override")
    elsewhere = {**STALE, "result": "failed"}
    seed_evidence(repo, {"checkout-req-9": elsewhere})
    calls = recording(monkeypatch)
    status, log, err = run(repo, monkeypatch, capsys, "check")
    assert status == 1, err  # the audit requirement has no SHALL statement
    observations = sarif_run(log)["properties"]["observations"]
    assert {(row["author"], row["question"]) for row in observations if row["subject"] == "checkout-req-2"} == {
        ("maintainer", "implemented"),
        ("judge", "tested"),
    }
    before = (repo / ASSESSMENT).read_bytes()
    saved = json.loads(before)
    assert saved["judge"]["requirements"]["checkout-req-2"]["verdicts"]["tested"]["result"] == "satisfied"
    assert saved["evidence"]["checkout-req-2"]["result"] == "passed"
    assert saved["evidence"]["checkout-req-9"] == elsewhere

    calls.clear()
    forbid_after_measurement(monkeypatch)
    test_file = repo / "tests/test_auth.py"
    test_file.write_text(test_file.read_text().replace("count_failed_logins(3) == 3", "count_failed_logins(3) == -1"))
    status, log, err = run(repo, monkeypatch, capsys, "check")
    assert status == 1, err
    assert [call[1:3] for call in calls] == [["-m", "pytest"]]
    assert (repo / ASSESSMENT).read_bytes() == before
    shown = sarif_run(log)
    (invocation,) = shown["invocations"]
    assert invocation["properties"] == {"layers": ["trace"]}
    assert "observations" not in shown["properties"]
    levels = shown["properties"]["traceLevels"]
    assert levels.keys() == CANNED.keys()
    assert set(levels.values()) <= {"untraced", "traced"}
    shares = shown["properties"]["percentages"]
    assert shares["judged"] == shares["evidenced"] == 0
    lint, failure = shown["results"]
    assert (lint["ruleId"], *located(lint)) == ("earnest/no-statement", REQUIREMENTS, 43)
    assert (failure["ruleId"], *located(failure)) == ("earnest/evidence-failed", "tests/test_auth.py", 4)
    assert failure["level"] == "error"
    assert "checkout-req-1" in failure["message"]["text"]
    assert "test_count_failed_logins" in failure["message"]["text"]
    assert all(
        row["method"] == "trace" for finding in shown["results"] for row in finding["properties"]["observations"]
    )


# [utest->earnest-req-33]
def test_a_runner_config_edit_while_reading_inputs_stops_before_judgement(fixture_repo, monkeypatch, capsys, tmp_path):
    canned_model(monkeypatch, tmp_path)
    repo = fixture_repo("seeded-change")
    seed_evidence(repo, {"checkout-req-1": STALE})
    before = (repo / ASSESSMENT).read_bytes()
    read_record = reporter.read_record

    def edit_after_read(root, *scope):
        record = read_record(root, *scope)
        settings = root / "pytest.ini"
        settings.write_text(settings.read_text() + "log_cli = false\n")
        return record

    monkeypatch.setattr(reporter, "read_record", edit_after_read)
    forbid_after_measurement(monkeypatch)
    status, log, err = run(repo, monkeypatch, capsys, "check")
    assert (status, log) == (2, "")
    assert "changed" in err.lower()
    assert (repo / ASSESSMENT).read_bytes() == before


# [utest->earnest-req-34]
def test_a_spec_edit_after_mutation_checks_prevents_replacement(fixture_repo, monkeypatch, capsys, tmp_path):
    canned_model(monkeypatch, tmp_path)
    repo = fixture_repo("seeded-change")
    seed_evidence(repo, {"checkout-req-1": STALE})
    before = (repo / ASSESSMENT).read_bytes()
    recording(monkeypatch)
    entries = evidence.entries
    source = repo / REQUIREMENTS
    edited = source.read_text().replace("fifteen minutes", "ten minutes")

    def edit_after_checks(*args, **kwargs):
        results = entries(*args, **kwargs)
        assert results["checkout-req-1"]["result"] == "passed"
        source.write_text(edited)
        return results

    monkeypatch.setattr(evidence, "entries", edit_after_checks)
    status, log, err = run(repo, monkeypatch, capsys, "check")
    assert source.read_text() == edited
    assert (status, log) == (2, "")
    assert "changed" in err.lower()
    assert (repo / ASSESSMENT).read_bytes() == before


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


# [utest->earnest-req-5]
@pytest.mark.parametrize(
    ("field", "other"),
    [("scope", "another-change"), ("schema", judge.digest(b"another schema")), ("scenario_ids", ["checkout-scn-99"])],
)
def test_lint_credits_only_compatible_version_four_history_even_when_evidence_keys_match(
    fixture_repo, monkeypatch, capsys, tmp_path, *, field, other
):
    repo = fixture_repo("seeded-change")
    canned_model(monkeypatch, tmp_path)
    recording(monkeypatch)
    status, log, err = run(repo, monkeypatch, capsys, "check")
    assert status == 0, err
    assert sarif_run(log)["properties"]["traceLevels"] == dict.fromkeys(CANNED, "evidenced")

    path = repo / ASSESSMENT
    record = json.loads(path.read_bytes())
    assert record["version"] == 4
    entries = record["judge"]["requirements"]
    del entries["checkout-req-1"][field]
    entries["checkout-req-2"][field] = other
    before = json.dumps(record, indent=2).encode()
    path.write_bytes(before)

    status, log, err = run(repo, monkeypatch, capsys, "lint")
    assert status == 0, err
    assert path.read_bytes() == before
    assert sarif_run(log)["properties"]["traceLevels"] == {
        "checkout-req-1": "traced",
        "checkout-req-2": "traced",
        "checkout-req-3": "evidenced",
    }


# [utest->earnest-req-11]
@pytest.mark.parametrize(("present", "missing"), [("utest", "itest"), ("itest", "utest")])
def test_lint_requires_each_listed_test_kind_and_recognizes_its_repair(
    files_repo, monkeypatch, capsys, present, missing
):
    source = "openspec/specs/orders/spec.md"
    req = "shop-req-1"
    repo = files_repo(
        {
            source: spec(block("Placed", req, "shop-scn-1", keys=("Needs: utest, itest",))),
            "orders.py": "def place(count):\n    return count > 0\n",
        }
    )

    pair(repo, "shop-scn-1", "Placed works")

    def link(kind):
        write(
            repo,
            f"tests/test_{kind}.py",
            f"# [{kind}->{req}]\nfrom orders import place\n\ndef test_order():\n    assert place(1)\n",
        )

    link(present)
    status, log, err = run(repo, monkeypatch, capsys, "lint")
    assert status == 1, err
    (finding,) = sarif_run(log)["results"]
    assert finding["ruleId"] == "earnest/gap"
    assert located(finding) == (source, 9)
    assert f"[{missing}->{req}]" in finding["message"]["text"]

    link(missing)
    status, log, err = run(repo, monkeypatch, capsys, "lint")
    assert status == 0, err
    assert sarif_run(log)["properties"]["traceLevels"] == {req: "traced"}
    assert not (repo / ASSESSMENT).exists()


# [utest->earnest-req-10]
def test_lint_locates_each_broken_requirement_and_scenario_id(files_repo, monkeypatch, capsys):
    source = "openspec/specs/orders/spec.md"
    repo = files_repo(
        {
            source: spec(
                block("Placed", "shop-req-1", "shop-scn-1"),
                block("Missing", None, None),
                block("Malformed", "shop-req-02", "shop-scn-02"),
                block("Duplicate", "shop-req-1", "shop-scn-1"),
                block("Foreign", "other-req-3", "other-scn-3"),
            ),
            "openspec/changes/archive/2026-01-01-old/specs/orders/spec.md": spec(
                block("Archived", "shop-req-9", "shop-scn-9")
            ),
            "tests/test_orders.py": code("utest", "shop-req-1", "other-req-3"),
        }
    )
    status, log, err = run(repo, monkeypatch, capsys, "lint")
    assert status == 1, err
    findings = sarif_run(log)["results"]
    expected = {"no-id": (22, 26), "near-miss": (33, 39), "duplicate": (44, 50), "other-project": (57, 63)}
    assert sorted((*located(f), f["ruleId"], f["level"]) for f in findings) == [
        (source, line, f"earnest/{rule}", "error") for rule, lines in expected.items() for line in lines
    ]
    fixes = {located(f): f["message"]["text"] for f in findings}
    assert "write `shop-req-10`" in fixes[source, 22]
    assert "write `shop-scn-10`" in fixes[source, 26]


# [utest->earnest-req-14]
@pytest.mark.parametrize("command", COMMANDS)
def test_a_folder_without_openspec_exits_two_with_one_line(command, files_repo, monkeypatch, capsys, tmp_path):
    canned_model(monkeypatch, tmp_path)
    code, out, err = run(files_repo({"notes.txt": "no specs here\n"}), monkeypatch, capsys, command)
    assert (code, out) == (2, "")
    assert "no OpenSpec specs or changes" in err
    assert len(err.splitlines()) == 1


def forbid_lint_side_effects(monkeypatch):
    def unexpected(*_args, **_kwargs):
        pytest.fail("lint tried to load a judge or launch a process")

    monkeypatch.setattr(judge, "load_model", unexpected)
    monkeypatch.setattr(subprocess, "Popen", unexpected)


# [utest->earnest-req-23]
@pytest.mark.parametrize("with_record", [False, True])
def test_lint_needs_no_model_and_writes_no_file(fixture_repo, monkeypatch, capsys, *, with_record):
    monkeypatch.delenv("EARNEST_JUDGE", raising=False)
    repo = fixture_repo("seeded-change")
    if with_record:
        lay_over(repo, "seeded-change", "override")
        seed_evidence(repo, {"checkout-req-1": STALE})
    before = tree(repo)
    forbid_lint_side_effects(monkeypatch)
    code, out, err = run(repo, monkeypatch, capsys, "lint")
    assert code == (1 if with_record else 0), err
    assert tree(repo) == before
    shown = sarif_run(out)
    assert shown["properties"]["traceLevels"] == dict.fromkeys(CANNED, "traced")
    assert [(f["ruleId"], *located(f)) for f in shown["results"]] == (
        [("earnest/no-statement", "openspec/specs/lockout/spec.md", 43)] if with_record else []
    )
    assert shown["invocations"][0]["properties"]["layers"] == ["trace"]
    assert "observations" not in shown["properties"]


@pytest.mark.parametrize("value", ["foo:x", "anthropic:claude-opus-5-5", SELECTOR])
def test_lint_does_not_load_the_model_that_EARNEST_JUDGE_names(  # noqa: N802
    fixture_repo, monkeypatch, capsys, unavailable_claude, value
):
    repo = fixture_repo("seeded-change")
    before = tree(repo)
    monkeypatch.setenv("EARNEST_JUDGE", value)
    forbid_lint_side_effects(monkeypatch)
    code, out, err = run(repo, monkeypatch, capsys, "lint")
    assert code == 0, err
    assert sarif_run(out)["properties"]["traceLevels"] == dict.fromkeys(CANNED, "traced")
    assert tree(repo) == before
    assert unavailable_claude.calls == []
    unavailable_claude.sdk.assert_not_called()


# [utest->earnest-req-25]
# [utest->earnest-req-36]
@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        "foo:x",
        "stub:",
        "claude-code",
        "claude-code:",
        "claude-code:--help",
        "claude-code:sonnet",
        "claude-code:claude-opus-5-5 --help",
        "claude-code:claude-opus-5-5:extra",
        "anthropic:claude-opus-5-5",
    ],
)
def test_check_without_a_model_exits_two_naming_the_variable_before_it_reads_a_file(
    fixture_repo, monkeypatch, capsys, tmp_path, value
):
    fake = fake_claude(tmp_path, monkeypatch)

    def read(*_):
        message = "a file was read before the model was loaded"
        raise AssertionError(message)

    for module, name in ((specs, "read"), (adapters, "scan"), (reporter, "read_record")):
        monkeypatch.setattr(module, name, read)
    if value is None:
        monkeypatch.delenv("EARNEST_JUDGE", raising=False)
    else:
        monkeypatch.setenv("EARNEST_JUDGE", value)
    code, out, err = run(fixture_repo("seeded-change"), monkeypatch, capsys, "check")
    assert (code, out) == (2, "")
    assert err.startswith("earnest: ")
    assert "EARNEST_JUDGE" in err
    assert "stub:<path>" in err
    assert "claude-code:<full-id>" in err
    assert len(err.splitlines()) == 1
    assert fake.calls == []
    fake.sdk.assert_not_called()


def test_check_runs_the_layers_in_order_and_reports_their_findings_together(fixture_repo, monkeypatch, capsys):
    repo = lay_over(fixture_repo("seeded-change"), "seeded-change", "evidence")
    source = repo / REQUIREMENTS
    source.write_text(source.read_text().replace("The system SHALL lock a member out", "The system locks a member out"))
    monkeypatch.setenv("EARNEST_JUDGE", f"stub:{verdicts_file('seeded-change', 'evidence-verdicts.json')}")
    layers = []

    def observe(layer, function):
        def call(*args, **kwargs):
            layers.append(layer)
            return function(*args, **kwargs)

        return call

    monkeypatch.setattr(cli.structural, "check", observe("trace", cli.structural.check))
    monkeypatch.setattr(judge, "judge", observe("judge", judge.judge))
    monkeypatch.setattr(evidence, "gather", observe("evidence", evidence.gather))
    status, log, err = run(repo, monkeypatch, capsys, "check")
    assert status == 1, err
    assert layers == ["trace", "judge", "evidence"]
    shown = sarif_run(log)
    assert shown["invocations"][0]["properties"]["layers"] == layers
    assert {(f["ruleId"], f["level"]) for f in shown["results"]} == {
        ("earnest/no-statement", "error"),
        ("earnest/judge-not-satisfied", "warning"),
        ("earnest/evidence-failed", "error"),
        ("earnest/uncovered", "note"),  # clear_failures, which no test calls
    }
    assert ("src/checkout/auth.py", 19) in [
        located(f) for f in shown["results"] if f["ruleId"] == "earnest/evidence-failed"
    ]
    assert held_evidence(repo)["checkout-req-2"]["result"] == "failed"


def test_the_supervisor_keeps_the_equivalent_notes_when_marks_take_out_every_mutant():
    observation = {"mutations": {}, "equivalents": [], "unchecked": []}
    note = reporter.Finding("openspec/specs/a/spec.md", 4, "earnest/equivalent", "shop-req-1", "confirmed")
    cli._observe_mutations(
        observation, evidence.Evidence(None, (), ()), equivalent.Settled(findings=(note,)), lambda _proof: {}
    )
    assert observation["equivalents"] == ["confirmed"]
