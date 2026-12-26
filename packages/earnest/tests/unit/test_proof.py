"""Test the check of proof folders without Lean: programs that answer like Lean's stand in for it, also for root."""

import copy
import json
import os
from dataclasses import dataclass, field, replace
from pathlib import Path
from subprocess import CompletedProcess

import pytest

from earnest import cli, evidence, judge, proof
from earnest.judge import claude_code, equivalent
from earnest.reporter import canonical
from tests.judge_support import answer
from tests.proof_support import CODE, EXAMPLES, FOLDER, FULL, MODEL, PROOF, REQ, ROOM, SPEC, add_model, change, stand_in
from tests.sarif import read, write


REPORT = "openspec/changes/{}/specs/counter/spec.md"


@pytest.fixture
def repo(fixture_repo):
    return fixture_repo("proved-counter")


@pytest.fixture
def tools(tmp_path, monkeypatch):
    """Put the stand-in alone on PATH, below HOME, for a user other than root."""
    found = stand_in(tmp_path / "home/lean/bin")
    monkeypatch.setenv("PATH", str(found))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setattr(os, "geteuid", lambda: 1000)
    return found


def found(repo, change=None):
    """Return rule, path, line, subject and message of each finding about a proof folder."""
    _, _, findings, _ = cli._read(repo, change)
    return [(each.rule, each.path, each.line, each.subject, each.message) for each in findings]


def proved(repo):
    index, *_ = cli._read(repo, None)
    return proof.prove(repo, index)


def refused(repo, name):
    """Return the one reason for which the check refuses this file of the only proof folder."""
    done = proved(repo)
    (only,) = done.findings
    assert (done.models, done.stopped, only.rule, only.path) == (
        [],
        True,
        "earnest/evidence-failed",
        f"{FOLDER}/{name}",
    )
    return only.message


# [utest->earnest-req-195]
@pytest.mark.parametrize(
    ("path", "text", "missing"),
    [
        (MODEL, None, "`Model.lean`"),
        (PROOF, None, "`Proof.lean`"),
        (MODEL, "def model := 1\n", "a summary"),
        (MODEL, "", "a summary"),
        (MODEL, "/-- About a definition. -/\n", "a summary"),
        (MODEL, "/-! About a module. -/\n", "a summary"),
        (MODEL, "/-  \n -/\n", "a summary"),
        (MODEL, "/- Left open\n", "a summary"),
        (MODEL, "/- One /- inside -/ another. -/\n", "a summary"),
        (MODEL, "-- A line\n/- Too late. -/\n", "a summary"),
    ],
)
def test_an_incomplete_folder_names_what_to_add(repo, path, text, missing):
    (repo / path).unlink()
    if text is not None:
        write(repo, path, text)
    ((rule, where, line, subject, message),) = found(repo)
    assert (rule, where, line, subject) == ("earnest/gap", SPEC, 9, REQ)
    assert f"add {missing}" in message
    assert FOLDER in message


# [utest->earnest-req-195]
def test_an_empty_folder_and_a_file_in_its_place_are_incomplete(repo):
    for name in (MODEL, PROOF):
        (repo / name).unlink()
    assert "add `Model.lean` and `Proof.lean`" in found(repo)[0][-1]
    (repo / FOLDER).rmdir()
    assert found(repo) == []
    write(repo, FOLDER, "a file")
    assert "add `Model.lean` and `Proof.lean`" in found(repo)[0][-1]


# [utest->earnest-req-195]
def test_an_incomplete_folder_stops_the_check_and_starts_no_lean(repo, tools):
    (repo / PROOF).unlink()
    assert proved(repo) == ([], [], True)
    assert not (tools / "calls").exists()


# [utest->earnest-req-195]
@pytest.mark.parametrize("path", ["proofs", FOLDER, MODEL, PROOF])
def test_a_link_in_a_proof_folder_is_refused(repo, path):
    (repo / path).rename(repo / "moved")
    (repo / path).symlink_to(repo / "moved")
    with pytest.raises(OSError, match=f"^{path} must be a file or folder of its own, not a link$"):
        cli._read(repo, None)


# [utest->earnest-req-195]
def test_the_folder_stands_where_pytest_runs(repo):
    (repo / "python").mkdir()
    for name in ("src", "tests", "proofs", "pytest.ini"):
        (repo / name).rename(repo / "python" / name)
    write(repo, "earnest.toml", '[pytest]\nfolder = "python"\n')
    (repo / "python" / PROOF).unlink()
    assert [each[-1] for each in found(repo) if f"incomplete proof folder python/{FOLDER}" in each[-1]]
    write(repo, "earnest.toml", "[pytest\n")
    assert not [each for each in found(repo) if "proof folder" in each[-1]]  # `earnest check` refuses the file itself


# [utest->earnest-req-196]
def test_a_folder_without_a_requirement_is_orphaned(repo):
    write(repo, "proofs/shop-req-99/Model.lean", "")
    write(repo, "proofs/notes/README", "")
    write(repo, "proofs/README", "a file is no proof folder")
    write(repo, f"proofs/{ROOM}/Model.lean", "")
    orphans = found(repo)
    assert [(rule, path, line, subject) for rule, path, line, subject, _ in orphans] == [
        ("earnest/orphaned", f"proofs/{name}", 1, name) for name in sorted(["notes", "shop-req-99", ROOM])
    ]
    assert all("rename the folder or delete it" in message for *_, message in orphans)


# [utest->earnest-req-196]
def test_the_folder_of_another_open_change_waits_and_that_of_an_archived_one_is_orphaned(repo, tools):
    block = read(repo, SPEC).partition("## Requirements\n\n")[2]
    for name, number in (("grow", 20), ("archive/2026-01-01-old", 21)):
        added = block.replace(REQ, f"shop-req-{number}").replace("shop-scn-", f"shop-scn-{number}")
        write(repo, REPORT.format(name), f"## ADDED Requirements\n\n{added.replace('Free slots', f'Slots {number}')}")
        write(repo, f"proofs/shop-req-{number}/Model.lean", "")
    assert [each[:2] for each in found(repo)] == [("earnest/orphaned", "proofs/shop-req-21")]
    assert [model.path for model in proved(repo).models] == [MODEL]
    gaps = [each[-1] for each in found(repo, "grow") if each[0] == "earnest/gap"]
    assert [message for message in gaps if "incomplete proof folder proofs/shop-req-20" in message]


# [utest->earnest-req-197]
def test_the_answers_of_an_accepted_model_are_returned(repo, tools):
    done = proved(repo)
    (model,) = done.models
    assert (str(model.item.id), model.path, model.text) == (REQ, MODEL, read(repo, MODEL))
    assert {"input": [5, 2], "output": 3} in model.answers
    assert (done.findings, done.stopped) == ([], False)


# [utest->earnest-req-197]
@pytest.mark.parametrize(
    ("old", "new", "reason"),
    [
        ("(5, 2), 3)", "(5, 2), 4)", f"the example for `{ROOM}` says that"),
        (EXAMPLES, "[]", "`examples` is empty"),
        (f'"{FULL}"', '"shop-scn-77"', f"an example names `shop-scn-77`: name a scenario of `{REQ}`"),
    ],
)
def test_a_wrong_example_is_named_at_the_model(repo, tools, old, new, reason):
    change(repo, MODEL, old, new)
    assert reason in refused(repo, "Model.lean")


def program(command):
    """Return the command that the sandbox runs, or the command itself outside of it."""
    return command[command.index("--chdir") + 2 :] if "--chdir" in command else command


@pytest.fixture
def answers(tools, monkeypatch):
    """Let the run of a program, named by its file and its first argument, end as this mapping says."""
    answers, real = {}, proof._process

    def process(command, folder, env):
        inner = program(command)
        name = "_".join([Path(inner[0]).name, *(each.strip("-") for each in inner[1:2])])
        return answers[name] if name in answers else real(command, folder, env)

    monkeypatch.setattr(proof, "_process", process)
    return answers


# [utest->earnest-req-197]
@pytest.mark.parametrize(
    ("step", "done", "reason"),
    [
        ("lean_o", CompletedProcess([], 1, b"unknown tactic", b""), "does not compile: unknown tactic"),
        ("lean_o", CompletedProcess([], 1, b"", b""), "does not compile: it ended with exit code 1"),
        ("lean_o", None, "does not compile: it did not finish within"),
        ("lean_run", CompletedProcess([], 134, b"", b"Stack overflow"), "no usable answer for its model"),
        ("lean_run", CompletedProcess([], 1, b"{}", b""), "no usable answer for its model"),
        ("lean_run", CompletedProcess([], 0, b"no JSON", b""), "no usable answer for its model"),
        ("lean_run", CompletedProcess([], 0, b"9" * 5000, b""), "no usable answer for its model"),
        ("lean_run", None, "it did not finish within"),
    ],
)
def test_a_model_that_lean_cannot_use_fails(repo, answers, step, done, reason):
    answers[step] = done
    assert reason in refused(repo, "Model.lean")


# [utest->earnest-req-197]
def test_each_failed_model_is_named_and_the_others_are_still_checked(repo, tools):
    second = add_model(repo, 13)
    change(repo, MODEL, "(5, 2), 3)", "(5, 2), 4)")
    done = proved(repo)
    assert [str(model.item.id) for model in done.models] == [second]
    assert [each.path for each in done.findings] == [MODEL]
    assert done.stopped


# [utest->earnest-req-198]
def test_a_scenario_without_an_example_is_a_warning_at_the_scenario(repo, tools):
    change(repo, MODEL, f', ("{FULL}", (5, 5), 0)', "")
    done = proved(repo)
    (only,) = done.findings
    assert (only.rule, only.level, only.path, only.subject) == ("earnest/unproved", "warning", SPEC, FULL)
    assert f"has no example in {MODEL}" in only.message
    assert not done.stopped


STEPS = ("resolve_dependencies", "build_solution", "export_solution", "compare_statements", "check_axioms")
KERNELS = ("Lean default", "Lean paranoid", "lean4lean", "nanoda", "con-ron", "con-leche")


def report(failed=None, said="the reason"):
    """Return the comparator's result, as the trial recorded it, with the steps after the failed one skipped."""
    names = [*STEPS, *KERNELS]
    at = names.index(failed) if failed else len(names)
    rows = {}
    for number, name in enumerate(names):
        judgement = "success" if number < at else "failure" if number == at else "skipped"
        rows[name] = {
            "output": {"proc": {"stdout": said if number == at else "", "stderr": ""}},
            "judgement": judgement,
        }
    steps = {name: rows[name] for name in STEPS}
    steps |= {name: {"output": {"str": {"string": ""}}, "judgement": "skipped"} for name in proof._SKIPPED}
    steps |= {"kernel_reports": {name: rows[name] for name in KERNELS}}
    steps["config"] = {
        "challenge_module": "Challenge",
        "solution_module": "Proof",
        "theorem_names": ["rule"],
        "definition_names": None,
        "permitted_axioms": ["propext", "Quot.sound", "Classical.choice"],
    }
    return {"version": "0.1.0", "sandboxed": True, "report": steps, "judgement": "failure" if failed else "accepted"}


def boxes(project, tools):
    return proof._Lean(tools, str(tools / "bwrap"), proof._covers(project))


def judged(data, code):
    return proof._rejection(CompletedProcess([], code, json.dumps(data).encode(), b""))


# [utest->earnest-req-199]
def test_a_whole_report_accepts_or_names_the_failed_step():
    assert judged(report(), 0) == ""
    for step in (*STEPS[1:], *KERNELS):
        assert judged(report(step), 1) == f"Lean's comparator rejected the proof at the step `{step}`: the reason"


# [utest->earnest-req-199]
def test_a_rejected_proof_fails_at_the_proof_file(repo, tools):
    write(repo, PROOF, "import Model\ntheorem rule : ∀ input, holds input (model input) = true := by sorry\n")
    assert "Illegal axiom detected: 'sorryAx'" in refused(repo, "Proof.lean")


def bent(*path, to):
    """Return an accepted report with one value replaced, or removed where `to` is None."""
    data = copy.deepcopy(report())
    at = data
    for key in path[:-1]:
        at = at[key]
    if to is None:
        del at[path[-1]]
    else:
        at[path[-1]] = to
    return data


# [utest->earnest-req-200]
@pytest.mark.parametrize(
    ("data", "code"),
    [
        (report(), 1),
        (report("check_axioms"), 0),
        (report("check_axioms"), 2),
        (report() | {"sandboxed": False}, 0),
        (report() | {"judgement": "failure"}, 1),
        (report("nanoda") | {"judgement": "accepted"}, 0),
        (bent("report", "check_axioms", to=None), 0),
        (bent("report", "kernel_reports", "nanoda", to=None), 0),
        (bent("report", "kernel_reports", "another", to={"judgement": "success"}), 0),
        (bent("report", "another", to={"judgement": "failure"}), 0),
        (bent("report", "check_axioms", "judgement", to="skipped"), 0),
        (bent("report", "build_challenge", "judgement", to="success"), 0),
        (bent("report", "export_challenge", "judgement", to="failure"), 0),
        (bent("report", "config", "theorem_names", to=["another"]), 0),
        (bent("report", "config", "permitted_axioms", to=["sorryAx"]), 0),
        (bent("report", "config", "definition_names", to=["model"]), 0),
        (bent("report", to=None), 0),
        ([], 0),
        (None, 0),
    ],
)
def test_any_other_report_is_no_verdict(data, code):
    with pytest.raises(evidence.EvidenceError, match="gave no usable report, so the proof was not checked"):
        judged(data, code)


# [utest->earnest-req-200]
@pytest.mark.parametrize(
    "done",
    [
        None,
        CompletedProcess([], 0, b"", b""),
        CompletedProcess([], 1, b"{", b"killed"),
        CompletedProcess([], 0, b"\xff", b""),
    ],
)
def test_no_report_or_no_end_is_no_verdict(done):
    with pytest.raises(evidence.EvidenceError, match="gave no usable report"):
        proof._rejection(done)


# [utest->earnest-req-200]
@pytest.mark.parametrize(
    ("step", "said"),
    [("resolve_dependencies", "no network"), ("build_solution", "bwrap: setting up uid map: denied\n")],
)
def test_a_refused_sandbox_is_no_verdict_and_names_the_profile(step, said):
    with pytest.raises(evidence.EvidenceError, match=f"sandbox did not start.*{said.strip()}\n.*AppArmor"):
        judged(report(step, said), 1)


# [utest->earnest-req-200]
def test_root_starts_no_program(repo, tools, monkeypatch):
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    with pytest.raises(evidence.EvidenceError, match="root cannot check a proof"):
        proved(repo)
    assert not (tools / "calls").exists()


# [utest->earnest-req-200]
@pytest.mark.parametrize("name", ["lean", "git", "bwrap", "lake", "leanexport"])
def test_a_missing_program_is_named(repo, tools, name):
    (tools / name).unlink()
    with pytest.raises(evidence.EvidenceError, match=rf"`{name}` is not on PATH|{tools}/{name} is missing"):
        proved(repo)


# [utest->earnest-req-200]
def test_another_release_of_lean_is_refused(repo, tools):
    write(tools, "mode", "version")
    with pytest.raises(evidence.EvidenceError, match=r"needs Lean 4\.37\.0, and `lean --version` says: .*4\.36\.0"):
        proved(repo)


# [utest->earnest-req-200]
def test_a_rule_that_is_not_exported_is_no_verdict(repo, answers):
    answers["leanexport_Challenge"] = CompletedProcess([], 1, b"", b"PANIC")
    with pytest.raises(evidence.EvidenceError, match="was not exported, so not checked: PANIC"):
        proved(repo)


# [utest->earnest-req-200]
def test_a_project_without_a_proof_folder_needs_no_lean(repo, tools):
    for path in (MODEL, PROOF):
        (repo / path).unlink()
    (repo / FOLDER).rmdir()
    assert proved(repo) == ([], [], False)
    assert not (tools / "calls").exists()


# [utest->earnest-req-205]
# [utest->earnest-req-206]
def test_each_program_gets_only_the_environment_that_it_needs(repo, tools, monkeypatch):
    seen = []
    real = proof._process

    def process(command, folder, env):
        seen.append((Path(program(command)[0]).name, folder, env))
        return real(command, folder, env)

    monkeypatch.setattr(proof, "_process", process)
    for name in ("ANTHROPIC_AUTH", "LEAN_PATH", "LEAN_SYSROOT", "ELAN_TOOLCHAIN", "COMPARATOR_BWRAP", "LD_PRELOAD_NOT"):
        monkeypatch.setenv(name, "from outside")
    monkeypatch.setenv("LC_ALL", "C.UTF-8")
    monkeypatch.setenv("ELAN_HOME", "/elan")
    proved(repo)
    assert [name for name, *_ in seen] == ["lean", "lean", "lean", "lean", "lean", "leanexport", "lake"]
    assert not any("from outside" in env.values() for *_, env in seen)
    assert all({"PATH", "HOME", "LC_ALL"} <= env.keys() for *_, env in seen)
    assert not any(Path(folder).is_relative_to(repo) for _, folder, _ in seen)
    assert [env.get("ELAN_HOME") for *_, env in seen] == ["/elan", "/elan", None, None, None, None, None]
    assert seen[-1][2]["COMPARATOR_BWRAP"] == f"{seen[-1][1]}/bwrap"


# [utest->earnest-req-205]
def test_the_wrapper_covers_the_project_and_home_right_behind_the_first_mount(repo, tools, tmp_path):
    project = tmp_path / "a 'quoted' project"
    project.mkdir()
    wrapper = tmp_path / "wrapper"
    wrapper.write_text(proof._wrapper(boxes(project, tools)), encoding="utf-8")
    wrapper.chmod(0o700)
    covers = ["--tmpfs", str(project), "--tmpfs", str(tmp_path / "home")]
    done = evidence._process([str(wrapper), "--ro-bind", "/", "/", "--bind", "a b", "c"], tmp_path, {})
    assert json.loads(done.stdout) == ["--ro-bind", "/", "/", *covers, "--bind", "a b", "c"]
    refused = evidence._process([str(wrapper), "--dev", "/dev", "--ro-bind", "/", "/"], tmp_path, {})
    assert (refused.returncode, refused.stdout) == (1, b"")
    assert refused.stderr.startswith(b"bwrap: Earnest cannot cover the project")


# [utest->earnest-req-205]
def test_a_linked_home_is_covered_where_it_really_is(repo, tmp_path, monkeypatch):
    (tmp_path / "real").mkdir()
    (tmp_path / "link").symlink_to(tmp_path / "real")
    monkeypatch.setenv("HOME", str(tmp_path / "link"))
    assert proof._covers(repo) == [str(repo), str(tmp_path / "real")]
    monkeypatch.setenv("HOME", str(tmp_path / "missing"))
    assert proof._covers(repo) == [str(repo)]


# [utest->earnest-req-206]
def test_a_home_or_project_that_holds_the_system_is_refused_before_lean_starts(repo, tools, tmp_path, monkeypatch):
    (tmp_path / "link").symlink_to("/")
    for home in ("/", "/usr", str(tmp_path / "link")):
        monkeypatch.setenv("HOME", home)
        with pytest.raises(evidence.EvidenceError, match="holds the system: move the project, or set `HOME`"):
            proved(repo)
    assert not (tools / "calls").exists()
    monkeypatch.setenv("HOME", str(tmp_path))
    with pytest.raises(evidence.EvidenceError, match="`/` holds the system"):
        proof._covers(Path("/"))


# [utest->earnest-req-206]
def test_each_step_that_reads_a_model_can_write_only_a_folder_of_its_own(repo, tools, monkeypatch):
    seen, real = [], proof._process

    def process(command, folder, env):
        if "--chdir" in command:
            seen.append(
                (
                    command[1 : -len(program(command))],
                    str(folder),
                    env["LEAN_PATH"],
                    [each.name for each in folder.iterdir()],
                )
            )
        return real(command, folder, env)

    monkeypatch.setattr(proof, "_process", process)
    proved(repo)
    prefix = str(tools.parent)
    assert [held for *_, held in seen] == [[], ["Model.lean"], ["rule.lean"], []]
    assert len({box for _, box, *_ in seen}) == 4
    for args, box, library, _ in seen:
        first, last = args.index("--ro-bind"), args.index(prefix) - 1
        assert args[:first] == ["--unshare-all", "--die-with-parent", "--new-session"]
        assert args[first : first + 7] == ["--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc"]
        covers = args[first + 7 : last]
        assert set(covers[::2]) == {"--tmpfs"}
        assert {"/tmp", "/var", str(repo), os.environ["HOME"]} <= set(covers[1::2])
        assert args[last:] == [
            *("--ro-bind", prefix, prefix, "--ro-bind", library, library, "--bind", box, box, "--chdir", box)
        ]


# [utest->earnest-req-206]
@pytest.mark.parametrize("left", ["nothing", "a link", "a pipe", "a folder", "a huge file"])
def test_only_a_file_of_its_own_leaves_the_sandbox(repo, tools, tmp_path, monkeypatch, left):
    real = proof._process
    (tmp_path / "outside").write_text("a compiled model")

    def process(command, folder, env):
        done = real(command, folder, env)
        if program(command)[1:2] == ["-o"]:
            made = folder / "Model.olean"
            made.unlink()
            {
                "nothing": lambda: None,
                "a link": lambda: made.symlink_to(tmp_path / "outside"),
                "a pipe": lambda: os.mkfifo(made),
                "a folder": made.mkdir,
                "a huge file": lambda: (made.touch(), os.truncate(made, 2**43)),
            }[left]()
        return done

    monkeypatch.setattr(proof, "_process", process)
    assert "its model left no compiled model as a regular file of at most 256 MiB" in refused(repo, "Model.lean")


# [utest->earnest-req-206]
@pytest.mark.parametrize("step", ["lean_o", "lean_run", "leanexport_Challenge"])
def test_a_refused_sandbox_of_a_model_is_no_verdict(repo, answers, step):
    answers[step] = CompletedProcess([], -9, b"", b"")
    with pytest.raises(evidence.EvidenceError, match=r"sandbox did not start.*exit code -9"):
        proved(repo)
    answers[step] = CompletedProcess([], 1, b"", b"bwrap: No permissions to create new namespace\n")
    with pytest.raises(evidence.EvidenceError, match=r"sandbox did not start.*No permissions.*\n.*AppArmor"):
        proved(repo)


# [utest->earnest-req-206]
@pytest.mark.parametrize("name", ["home/lean", "home/lean/home"])
def test_a_folder_to_hide_inside_the_shown_one_of_lean_is_refused(repo, tools, tmp_path, monkeypatch, name):
    (tmp_path / name).mkdir(exist_ok=True)
    monkeypatch.setenv("HOME", str(tmp_path / name))
    with pytest.raises(evidence.EvidenceError, match=f"must hide `{tmp_path / name}` inside it"):
        proved(repo)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    inside = repo.rename(tools.parent / "project")
    with pytest.raises(evidence.EvidenceError, match=f"must hide `{inside}` inside it"):
        proved(inside)


# [utest->earnest-req-200]
# [utest->earnest-req-206]
@pytest.mark.parametrize(
    "done",
    [
        None,
        CompletedProcess([], 127, b"", b"error while loading shared libraries"),
        CompletedProcess([], -9, b"", b""),
        CompletedProcess([], 0, b"another program", b""),
    ],
)
def test_a_sandbox_in_which_lean_cannot_run_is_no_verdict(repo, tools, monkeypatch, done):
    real = proof._process

    def process(command, folder, env):
        return done if "--chdir" in command else real(command, folder, env)

    monkeypatch.setattr(proof, "_process", process)
    with pytest.raises(evidence.EvidenceError, match="sandbox did not start, so the proof was not checked"):
        proved(repo)


# [utest->earnest-req-206]
def test_an_edit_while_lean_runs_changes_nothing_that_is_checked_or_shown(repo, tools, monkeypatch):
    shown, seen, real = read(repo, MODEL), [], proof._process

    def process(command, folder, env):
        for name in (MODEL, PROOF):
            write(repo, name, "another text")
        seen.extend(read(folder, name) for name in ("Model.lean", "Proof.lean") if (folder / name).exists())
        return real(command, folder, env)

    monkeypatch.setattr(proof, "_process", process)
    expected = [shown, shown, read(repo, PROOF)]
    (model,) = proved(repo).models
    assert (model.text, seen) == (shown, expected)


# [utest->earnest-req-201]
def test_output_of_lean_is_escaped_and_marked_on_each_further_line(repo, answers):
    hostile = "one\r\n::warning::two\x1b[1m\n\nthree"
    shown = "one\n  | ::warning::two\\x1b[1m\n  | \n  | three"
    answers["lean_o"] = CompletedProcess([], 1, hostile.encode(), b"")
    assert f"does not compile: {shown}" in refused(repo, "Model.lean")
    del answers["lean_o"]
    answers["lean_run"] = CompletedProcess([], 0, json.dumps({"error": hostile}).encode(), b"")
    assert shown in refused(repo, "Model.lean")
    answers["lean_run"] = CompletedProcess([], 0, json.dumps({"scenarios": ["a\nb"]}).encode(), b"")
    assert "an example names `a\\nb`" in refused(repo, "Model.lean")
    assert judged(report("check_axioms", hostile), 1).endswith(f"`check_axioms`: {shown}")


# [utest->earnest-req-205]
def test_the_comparator_judges_a_copy_with_only_its_own_files(repo, tools, monkeypatch):
    held = {}
    real = proof._process

    def process(command, folder, env):
        if Path(command[0]).name == "lake":
            held.update({each.name: each.read_text() for each in folder.iterdir()}, command=command[1:])
        return real(command, folder, env)

    monkeypatch.setattr(proof, "_process", process)
    write(repo, f"{FOLDER}/lakefile.lean", "a second file has no effect")
    proved(repo)
    *flags, challenge = held.pop("command")
    assert flags == ["comparator", "--paranoid", "--json"]
    assert challenge.startswith("--challenge-from-export=/")
    assert held.keys() == {
        "Model.lean",
        "Proof.lean",
        "lakefile.toml",
        "lake-manifest.json",
        "comparator.json",
        "bwrap",
    }
    assert (held["Model.lean"], held["Proof.lean"]) == (read(repo, MODEL), read(repo, PROOF))
    assert CODE not in held


CITED = ("satisfied", "It states both scenarios.", MODEL, 6)
NARROW = ("not-satisfied", "A full counter is left out.", MODEL, 9)


@dataclass
class Judge:
    """A judge that records each question about a model and gives the answer it was made with."""

    answer: object = CITED
    id: str = "stub:canned"
    asked: list = field(default_factory=list)

    def confirm(self, subject, text, regions):
        self.asked.append((subject, text, regions))
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


# [utest->earnest-req-202]
def test_the_question_holds_the_requirement_the_model_and_its_outputs_and_no_code(repo, tools):
    (model,) = proved(repo).models
    by = Judge()
    done = equivalent.settle_models([model], by, {})
    ((subject, text, (region,)),) = by.asked
    assert subject == REQ
    assert (region.path, region.first, region.last) == (MODEL, 1, read(repo, MODEL).count("\n"))
    rules = (Path(judge.__file__).parent / "model.txt").read_text(encoding="utf-8")
    assert text.startswith(rules)
    assert "untrusted" in rules
    shown = [
        model.item.statement,
        f"{ROOM}\n- **GIVEN** a counter with room for 5\n- **WHEN** 2 slots",
        f"{FULL}\n- **GIVEN** a counter with room for 5\n- **WHEN** 5 slots",
        read(repo, MODEL),
        '{"input": [5, 6], "output": 0}',
    ]
    assert [each for each in shown if each not in text] == []
    assert "max(capacity" not in text
    question = judge.digest((text + canonical(claude_code._SCHEMA)).encode())
    row = dict(zip(("result", "reasoning", "path", "line"), CITED, strict=True))
    row |= {"model": by.id, "question": question}
    assert done.slot == {"models": {REQ: {question: row}}}
    assert (done.errors, done.failure) == ((), "")
    assert done.said == {REQ: f"The judge {by.id} confirmed that the model states `{REQ}`."}


# [utest->earnest-req-203]
def test_only_the_same_judge_and_question_reuse_a_confirmation(repo, tools):
    (model,) = proved(repo).models
    slot = equivalent.settle_models([model], Judge(), {}).slot
    again = Judge(NARROW)
    done = equivalent.settle_models([model], again, slot)
    assert (again.asked, done.errors, done.slot) == ([], (), slot)
    renumbered = replace(model.item, scenario_ids=model.item.scenario_ids[::-1])
    for asked, by in (
        (model._replace(item=renumbered), Judge()),
        (model._replace(answers=model.answers[:-1]), Judge()),
        (model, Judge(id="stub:other")),
    ):
        equivalent.settle_models([asked], by, slot)
        assert len(by.asked) == 1
    ((question, row),) = slot["models"][REQ].items()
    for bad in ({**row, "line": 99}, {**row, "path": CODE}, {**row, "question": "another"}, {"result": "satisfied"}):
        by = Judge()
        equivalent.settle_models([model], by, {"models": {REQ: {question: bad}}})
        assert len(by.asked) == 1


# [utest->earnest-req-202]
# [utest->earnest-req-203]
def test_a_refusal_fails_the_requirement_and_is_never_asked_again(repo, tools):
    (model,) = proved(repo).models
    confirmed = equivalent.settle_models([model], Judge(), {}).slot
    first = equivalent.settle_models([model], Judge(NARROW), {})
    (error,) = first.errors
    assert (error.rule, error.path, error.line, error.subject) == ("earnest/evidence-failed", SPEC, 9, REQ)
    assert f"{MODEL}:9: A full counter is left out." in error.message
    assert first.said == {REQ: f"The judge stub:canned refused the model as a statement of `{REQ}`."}
    assert list(first.slot) == ["rejections"]
    for slot in (first.slot, confirmed | first.slot):
        by = Judge()
        done = equivalent.settle_models([model], by, slot)
        assert (by.asked, done.errors, done.slot) == ([], first.errors, first.slot)


# [utest->earnest-req-203]
def test_other_outputs_of_a_refused_model_are_no_new_question(repo, tools):
    (model,) = proved(repo).models
    slot = equivalent.settle_models([model], Judge(NARROW), {}).slot
    later = model._replace(answers=[*model.answers, {"input": [0, 1766700000], "output": 0}])
    by = Judge()
    done = equivalent.settle_models([later], by, slot)
    assert (by.asked, len(done.errors), done.slot) == ([], 1, slot)
    changed = Judge()
    equivalent.settle_models([later._replace(text=f"{later.text}-- changed\n")], changed, slot)
    assert len(changed.asked) == 1


# [utest->earnest-req-203]
def test_a_failed_request_ends_the_later_questions(repo, tools):
    add_model(repo, 13)
    models = proved(repo).models
    by = Judge(claude_code.CLIError("Claude Code request failed"))
    done = equivalent.settle_models(models, by, {})
    assert (len(by.asked), done.failure, done.slot) == (1, "Claude Code request failed", {})
    first, second = (each.message for each in done.errors)
    assert "the judge gave no usable answer: Claude Code request failed" in first
    assert "was not asked, because an earlier request failed" in second
    assert "proofs/shop-req-13/Model.lean" in second
    assert done.said == {REQ: f"The judge stub:canned gave no usable answer on whether the model states `{REQ}`."}


# [utest->earnest-req-202]
def test_an_unusable_answer_from_the_stub_leaves_the_later_questions(repo, tools):
    add_model(repo, 13)
    models = proved(repo).models
    by = Judge(judge.JudgeError("no canned answer"))
    done = equivalent.settle_models(models, by, {})
    assert (len(by.asked), len(done.errors), done.failure) == (2, 2, "")


# [utest->earnest-req-202]
def test_the_stub_answers_about_a_model_under_its_own_key(repo, tools):
    (model,) = proved(repo).models
    stub = judge.load_model(f"stub:{repo / 'stub.json'}")
    assert equivalent.settle_models([model], stub, {}).errors == ()
    for unusable in (None, "yes", answer(file=CODE, line=1), answer(file=MODEL, line=99)):
        found = {} if unusable is None else {"model": unusable}
        write(repo, "stub.json", json.dumps({REQ: found}))
        stub = judge.load_model(f"stub:{repo / 'stub.json'}")
        (error,) = equivalent.settle_models([model], stub, {}).errors
        assert "the judge gave no usable answer" in error.message


# [utest->earnest-req-202]
def test_claude_code_answers_about_a_model_with_a_line_of_it(repo, tools, monkeypatch):
    (model,) = proved(repo).models
    asked = []

    def request(name, text, schema):
        asked.append((name, schema))
        return answer(file=path, line=6)

    monkeypatch.setattr(claude_code, "_request", request)
    path = MODEL
    assert equivalent.settle_models([model], judge.load_model("claude-code:claude-test"), {}).errors == ()
    assert asked == [("claude-test", claude_code._SCHEMA)]
    path = CODE
    done = equivalent.settle_models([model], judge.load_model("claude-code:claude-test"), {})
    assert done.failure == "Claude Code returned an invalid structured answer"


# [utest->earnest-req-201]
def test_the_note_says_what_the_judge_answered_and_ends_with_the_escaped_summary(repo, tools):
    change(repo, MODEL, "Given the capacity", "Given\x1b the capacity")
    models = proved(repo).models
    (note,) = proof.notes(models)
    assert (note.rule, note.level, note.path, note.subject) == ("earnest/proof", "note", MODEL, REQ)
    assert f"The judge was not asked whether the model states `{REQ}`." in note.message
    assert "Its author describes it as: 'Given\\x1b the capacity" in note.message
    assert note.message.endswith("over capacity.'")
    (said,) = proof.notes(models, {REQ: "The judge said so."})
    assert "The judge said so. The proof says nothing about the project's code." in said.message
    assert "was not asked" not in said.message


# [utest->earnest-req-204]
def test_each_accepted_model_still_lacks_a_comparison(repo, tools):
    add_model(repo, 13)
    errors = proof.uncompared(proved(repo).models)
    assert [(each.rule, each.subject, each.path) for each in errors] == [
        ("earnest/evidence-failed", REQ, SPEC),
        ("earnest/evidence-failed", "shop-req-13", SPEC),
    ]
    assert all("nothing has compared the project's code" in each.message for each in errors)
    assert not any("is not evidenced" in each.message for each in errors)
