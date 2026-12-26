"""Check models and proofs with a stand-in for Lean, or with the real Lean 4.37.0 where EARNEST_TEST_REAL_LEAN is 1.

Only a run with the real Lean is evidence about a proof. Each scenario outside `NO_LEAN` needs a user other than root.
"""

import json
import os
import re
import shutil
import tempfile
from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from earnest import evidence, reporter
from tests.equivalent_support import WHY
from tests.judge_support import answer, cli_result, fake_claude
from tests.proof_support import (
    BAD_PROOFS,
    BENT,
    BROKEN,
    CODE,
    EXAMPLES,
    FAKES,
    FOLDER,
    FULL,
    MODEL,
    OVER_LIST,
    PLANTS,
    PROOF,
    REQ,
    REWRITES,
    ROOM,
    SHAPED,
    SPEC,
    SPLIT,
    SPLIT_PROOF,
    STATED,
    SUBTRACTS,
    TEXTS,
    WORD,
    add_model,
    change,
    printing,
    run,
    stand_in,
    texts,
)
from tests.sarif import located, read, record, results, sarif_run, write


scenarios("model_proof.feature")

NO_LEAN = {f"earnest-scn-{number}" for number in (510, 511, 512, 513, 523, 524)}
REAL = {f"earnest-scn-{number}" for number in (514, 515, 516, 518, 519, 534, 535, 536, 537, 538, 539, 541, 542, 543)}
REJECTS = "[((5, 2), 0), ((5, 5), 1)]"
SECOND = "shop-req-13"
SECOND_MODEL = f"proofs/{SECOND}/Model.lean"


@pytest.fixture(autouse=True)
def lean(request, tmp_path, monkeypatch):
    """Put the stand-in on PATH, or leave the real Lean there, and return whether it is the real one."""
    tags = request.function.__scenario__.tags
    if not tags & NO_LEAN and os.geteuid() == 0:
        pytest.skip("Lean's comparator refuses root: run this scenario as another user")
    if tags & REAL and os.environ.get("EARNEST_TEST_REAL_LEAN") == "1":
        return True
    monkeypatch.setenv("PATH", str(stand_in(tmp_path / "home/lean/bin")))
    return False


@pytest.fixture
def tools(tmp_path):
    return tmp_path / "home/lean/bin"


@given("the CI pipeline has a project with a proved model", target_fixture="repo")
def proved(fixture_repo):
    return fixture_repo("proved-counter")


def requirement(repo):
    return read(repo, SPEC).partition("## Requirements\n\n")[2]


def grow(repo, kind, block):
    """Put the block into an open change with an unticked task."""
    write(repo, "openspec/changes/grow/specs/counter/spec.md", f"## {kind} Requirements\n\n{block}")
    write(repo, "openspec/changes/grow/tasks.md", "- [ ] 1.1 Prove the rule\n")


@given(
    "the coding agent has an open change with an unticked task and a tested requirement with a proof folder",
    target_fixture="repo",
)
def in_a_change(fixture_repo):
    repo = proved(fixture_repo)
    grow(
        repo, "MODIFIED", requirement(repo).replace("The counter SHALL", "Every counter SHALL")
    )  # an equal block is no edit
    return repo


@when(
    "the folder lacks its model file, its proof file or its summary and the agent runs lint and check, one at a time",
    target_fixture="checks",
)
def incomplete(repo):
    kept = {name: read(repo, name) for name in (MODEL, PROOF)}
    broken = {"`Model.lean`": (MODEL, None), "`Proof.lean`": (PROOF, None)}
    broken["summary"] = MODEL, kept[MODEL].partition("-/\n")[2]
    found = []
    for hint, (path, text) in broken.items():
        (repo / path).unlink()
        if text is not None:
            write(repo, path, text)
        found += [(hint, run(repo, command, "--change", "grow")) for command in ("lint", "check")]
        write(repo, path, kept[path])
    return found


@then("each command exits 1 with an error at the requirement that names what to add")
def gaps(checks):
    assert len(checks) == 6
    for hint, done in checks:
        (row,) = results(done)
        assert (done.returncode, row["ruleId"], row["level"]) == (1, "earnest/gap", "error"), done.stderr
        assert located(row) == ("openspec/changes/grow/specs/counter/spec.md", 3)
        assert hint in row["message"]["text"]


@then("no test runs and the judge is not asked")
def nothing_ran(checks):
    assert not any(done.tested or done.judged or done.asked for _, done in checks)


@when(
    "the proof folder's parent, the folder or its model file is a symlink and the pipeline runs lint and check",
    target_fixture="checks",
)
def linked(repo):
    found = []
    for path in ("proofs", FOLDER, MODEL):
        (repo / path).rename(repo / "moved")
        (repo / path).symlink_to(repo / "moved")
        found += [(path, run(repo, command)) for command in ("lint", "check")]
        (repo / path).unlink()
        (repo / "moved").rename(repo / path)
    return found


@then("each command exits 2 and names the link")
def refused_link(checks):
    assert len(checks) == 6
    for path, done in checks:
        assert (done.returncode, done.stdout) == (2, "")
        assert path in done.stderr


@given(
    "the coding agent has a proof folder named after a scenario and one after an archived requirement",
    target_fixture="repo",
)
def unknown(fixture_repo):
    repo = proved(fixture_repo)
    old = requirement(repo).replace(REQ, "shop-req-7")
    write(repo, "openspec/changes/archive/2026-01-01-old/specs/counter/spec.md", f"## ADDED Requirements\n\n{old}")
    for name in (ROOM, "shop-req-7"):
        shutil.copytree(repo / FOLDER, repo / "proofs" / name)
    return repo


@then("each of the two folders is an error that says to rename or delete it")
def orphaned(run):
    assert run.returncode == 1
    assert {located(row)[0] for row in results(run)} == {f"proofs/{ROOM}", "proofs/shop-req-7"}
    assert len(texts(run, "earnest/orphaned")) == len(results(run)) == 2
    assert all("rename" in text and "delete" in text for text in texts(run, "earnest/orphaned"))


@given(
    "the repo maintainer has an open change that adds a requirement, and its proof folder without a proof file",
    target_fixture="repo",
)
def added_later(fixture_repo):
    repo = proved(fixture_repo)
    before = read(repo, SPEC)
    add_model(repo, 13)
    grow(repo, "ADDED", read(repo, SPEC).removeprefix(before).lstrip())
    write(repo, SPEC, before)
    for path in ("test_counter_13.py", "test_counter_13_bdd.py", "counter_13.feature"):
        (repo / "tests" / path).unlink()
    (repo / f"proofs/{SECOND}/Proof.lean").unlink()
    return repo


@when("the maintainer runs earnest lint without and with the change selected", target_fixture="checks")
def lint_both(repo):
    return run(repo, "lint"), run(repo, "lint", "--change", "grow")


@then("only the run with the change reports the missing proof file, at the added requirement")
def waits(checks):
    without, selected = checks
    assert (without.returncode, results(without)) == (0, [])
    (gap,) = [row for row in results(selected) if row["level"] == "error"]
    assert (selected.returncode, gap["ruleId"]) == (1, "earnest/gap")
    assert "`Proof.lean`" in gap["message"]["text"]
    assert located(gap) == ("openspec/changes/grow/specs/counter/spec.md", 3)


def rejected(done):
    """Return the one error of a check that stopped at a model or its proof, which leaves no note."""
    (text,) = texts(done)
    assert (done.returncode, texts(done, "earnest/proof")) == (1, [])
    assert (done.tested, done.judged, done.asked) == (False, False, [])
    return text


@when("the model gives another result than its example and the agent runs earnest check", target_fixture="checks")
def wrong_model(repo):
    change(repo, MODEL, SUBTRACTS, "(capacity, _) => capacity")
    return [("", run(repo))]


@then("the check fails with an error that names the scenario, the input and both results")
def contradiction(checks):
    text = rejected(checks[0][1])
    assert all(part in text for part in (ROOM, "[5,2]", "gives 3", "gives 5"))


@given(parsers.parse("a stand-in for Lean, where one is used, refuses its model with {words}"))
def told(tools, words):
    if tools.is_dir():
        (tools / "mode").write_text(f"error {words}")


@when(
    parsers.parse("its model file has {definition} for {name} and the agent runs earnest check"),
    target_fixture="found",
)
def misshapen(repo, definition, name):
    kept = [line for line in SHAPED.splitlines() if not line.startswith(f"def {name} ")]
    write(repo, MODEL, "\n".join([*kept, definition, ""]))
    return run(repo)


@when(
    parsers.parse("its model works on {kind}, its example gives texts there and the agent runs earnest check"),
    target_fixture="found",
)
def wrong_element(repo, kind):
    write(repo, MODEL, TEXTS.format(kind))
    return run(repo)


@then(parsers.parse("the check fails with only an error at the model file that says {words}"))
def says(found, words):
    assert f"{MODEL}:1: {words}" in rejected(found)


@when("its examples or rejects test nothing and the agent runs earnest check, one at a time", target_fixture="checks")
def empty_tests(repo):
    whole = read(repo, MODEL)
    faults = {
        "accepts the reject": (REJECTS, "[((5, 2), 3)]"),
        "`examples` is empty": (EXAMPLES, "[]"),
        "`rejects` is empty": (REJECTS, "[]"),
        "`examples` is computed": (EXAMPLES, f'[("{ROOM}", (5, 2), model (5, 2))]'),
        "`rejects` is computed": (REJECTS, "[((5, 2), model (5, 2) + 1)]"),
        "`shop-scn-9`": (FULL, "shop-scn-9"),
    }
    found = []
    for hint, (old, new) in faults.items():
        change(repo, MODEL, old, new)
        found.append((hint, run(repo)))
        write(repo, MODEL, whole)
    return found


@then("each check fails with an error that gives the reason")
def each_reason(checks):
    for hint, done in checks:
        assert hint in rejected(done)


@then("each check fails with an error at the proof file that gives the reason")
def each_reason_at_the_proof(checks):
    for hint, done in checks:
        assert hint in rejected(done)
        assert [located(row)[0] for row in results(done)] == [PROOF]


@given("the coding agent has a proved model file that replaces the compiled code of its model", target_fixture="repo")
def replaced(fixture_repo):
    repo = proved(fixture_repo)
    fast = "def fast : Prod Nat Nat → Nat := fun (capacity, _) => capacity + 100\n@[implemented_by fast] def model :"
    change(repo, MODEL, "def model :", fast)
    return repo


@when("an example states the output of the definition and the agent runs earnest check", target_fixture="found")
@when("the agent runs earnest check on the model", target_fixture="found")
def checked(repo):
    return run(repo)


@then("the note about the proof is in the report")
def noted(found):
    assert len(texts(found, "earnest/proof")) == 1, found.stdout


@when("the example states the output of the replacement and the agent runs earnest check", target_fixture="found")
def compiled_answer(repo):
    change(repo, MODEL, "(5, 2), 3)", "(5, 2), 105)")
    return run(repo)


@then("the check fails with an error that gives the output of the definition")
def by_definition(found):
    assert "gives 105, and the model gives 3" in rejected(found)


@given("the coding agent has a model that splits a text with String.splitOn", target_fixture="repo")
def splitting(fixture_repo):
    repo = proved(fixture_repo)
    write(repo, MODEL, SPLIT)
    write(repo, PROOF, SPLIT_PROOF)
    return repo


@then("the check fails with an error that names the input and advises to work on s.toList")
def stuck(found):
    text = rejected(found)
    assert '"a,b"' in text
    assert "`s.toList`" in text


@when("the agent writes the model over s.toList and runs earnest check", target_fixture="found")
def over_list(repo):
    write(repo, MODEL, OVER_LIST)
    return run(repo)


@when("the pipeline runs earnest check without and with an example for the second scenario", target_fixture="checks")
def one_example(repo):
    change(repo, MODEL, f', ("{FULL}", (5, 5), 0)', "")
    without = run(repo)
    change(repo, MODEL, "(5, 2), 3)", f'(5, 2), 3), ("{FULL}", (5, 5), 0)')
    return without, run(repo)


@then("only the first report warns at that scenario to add an example, and the exit codes are the same")
def one_warning(repo, checks):
    without, complete = checks
    (row,) = [each for each in results(without) if each["ruleId"] == "earnest/unproved"]
    line = read(repo, SPEC).split("\n").index("#### Scenario: Exactly full") + 1
    assert (row["level"], located(row)) == ("warning", (SPEC, line))
    assert FULL in row["message"]["text"]
    assert "add an example" in row["message"]["text"]
    assert texts(complete, "earnest/unproved") == []
    assert without.returncode == complete.returncode


@then("the note says that Lean 4.37.0 proved the rule for every input and repeats the summary")
def whole_note(found):
    (text,) = texts(found, "earnest/proof")
    assert text.startswith("Lean 4.37.0 proved the rule for every input of the model")
    assert "Its author describes it as: 'Given the capacity and the number of occupied slots, " in text


@when(
    "the coding agent replaces a step of the proof with sorry and runs earnest check",
    target_fixture="checks",
)
def skipped(repo):
    change(repo, PROOF, "split <;> simp <;> omega", "sorry")
    return [("", run(repo))]


@then("the check fails with an error for the proof and no note about it")
def bad_proof(checks):
    text = rejected(checks[0][1])
    assert PROOF in text
    assert "'sorryAx'" in text


@when(
    "the proof adds an axiom, runs native code, proves a weaker rule or lacks the theorem, one at a time",
    target_fixture="checks",
)
def bad_proofs(repo):
    found = []
    for reason, proof in BAD_PROOFS.items():
        write(repo, PROOF, proof)
        found.append((reason, run(repo)))
    return found


@when(
    "a wrong model redefines the equals sign or weakens its rule inside the sandbox, one at a time",
    target_fixture="checks",
)
def bent(repo):
    found = []
    for reason, (model, proof) in BENT.items():
        write(repo, MODEL, model)
        write(repo, PROOF, proof)
        found.append((reason, run(repo)))
    return found


@given(
    "the repo maintainer has one sound model, one with a wrong example and one with a rejected proof",
    target_fixture="repo",
)
def three(fixture_repo):
    repo = proved(fixture_repo)
    add_model(repo, 13)
    add_model(repo, 14)
    change(repo, SECOND_MODEL, "(5, 2), 3)", "(5, 2), 4)")
    write(repo, "proofs/shop-req-14/Proof.lean", f"{STATED}sorry\n")
    return repo


@then("one report holds the note for the first and an error for each of the other two")
def one_report(found):
    assert (found.returncode, found.tested) == (1, False)
    rows = [(row["ruleId"], located(row)[0]) for row in results(found)]
    assert sorted(rows) == [
        ("earnest/evidence-failed", SECOND_MODEL),
        ("earnest/evidence-failed", "proofs/shop-req-14/Proof.lean"),
        ("earnest/proof", MODEL),
    ]


def unchecked(repo, hints, prepare):
    """Run a check for each hint after prepare, which returns how to undo it, and compare the saved assessment."""
    reporter.write_record(repo, reporter.Record())
    saved = (repo / reporter.RECORD).read_bytes()
    found = []
    for hint in hints:
        undo = prepare(hint)
        found.append((hint, run(repo)))
        undo()
        assert (repo / reporter.RECORD).read_bytes() == saved
    return found


@when(
    "a tool is missing, Lean has another version or Lean has no comparator, one at a time",
    target_fixture="checks",
)
def missing_tools(repo, tools):
    def prepare(hint):
        if hint == "4.36.0":
            (tools / "mode").write_text("version")
            return (tools / "mode").unlink
        aside = (tools / hint).rename(tools / "aside")
        return lambda: aside.rename(tools / hint)

    return unchecked(repo, ("lean", "git", "bwrap", "4.36.0", "lake"), prepare)


@then("each check exits 2, names the cause and changes nothing")
def not_run(checks):
    for hint, done in checks:
        assert (done.returncode, done.stdout) == (2, "")
        assert hint in done.stderr


@when(
    "the sandbox is refused, the report is unreadable or the time runs out, one at a time",
    target_fixture="checks",
)
def refused_sandbox(repo, tools, monkeypatch):
    modes = {"Ubuntu 24.04": "namespace", "no usable report": "unreadable", "did not finish": "hang"}

    def prepare(hint):
        (tools / "mode").write_text(modes[hint])
        return lambda: None

    monkeypatch.setattr(evidence, "RUN_TIMEOUT", 5)
    return unchecked(repo, modes, prepare)


@then("each says that the proof was not checked")
def neither(checks):
    assert all("was not checked" in done.stderr for _, done in checks)
    assert "AppArmor profile for `bwrap`" in checks[0][1].stderr


@given("the coding agent works as root in a project with a proved model", target_fixture="repo")
def as_root(fixture_repo, monkeypatch):
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    repo = proved(fixture_repo)
    (repo / "proofs/shop-req-99").mkdir()
    return repo


@then("it exits 2, says to run as another user and starts no Lean process")
def no_root(found, tools):
    assert (found.returncode, found.stdout) == (2, "")
    assert "as another user" in found.stderr
    assert not (tools / "calls").exists()


@then("earnest lint still gives its findings")
def lint_as_root(repo):
    assert len(texts(run(repo, "lint"), "earnest/orphaned")) == 1


@given("the repo maintainer has a tested project without a proof folder and no Lean on PATH", target_fixture="repo")
def no_model(fixture_repo, tools):
    repo = proved(fixture_repo)
    shutil.rmtree(repo / "proofs")
    (tools / "lean").unlink()
    return repo


@when("the maintainer runs earnest check as an ordinary user and as root", target_fixture="checks")
def both_users(repo, monkeypatch):
    found = []
    for user in (1000, 0):
        monkeypatch.setattr(os, "geteuid", lambda user=user: user)
        found.append(run(repo))
    return found


@then("both checks exit 0 and do not mention Lean")
def no_lean(checks):
    for done in checks:
        assert done.returncode == 0, done.stderr
        assert "lean" not in (done.stdout + done.stderr).lower()


SECRETS = {"HOME": "text-of-the-home-folder", "project": "text-of-the-project"}


@given(
    "the CI pipeline has a secret in the project and in HOME, and a sound proof file that prints both and a word",
    target_fixture="repo",
)
def secrets(fixture_repo, lean, tmp_path, monkeypatch, request):
    repo, home = proved(fixture_repo), tmp_path / "home"
    if lean:  # The comparator hides /tmp and /home by itself, so both folders must lie elsewhere to show anything.
        home = Path(shutil.which("lean")).resolve().parents[2]
        assert not {"tmp", "home", "root", "run", "var"} & {home.parts[1]}
        beside = tempfile.TemporaryDirectory(dir=home.parent)
        request.addfinalizer(beside.cleanup)
        repo = Path(shutil.copytree(repo, Path(beside.name) / "project"))
    monkeypatch.setenv("HOME", str(home))
    files = home / "private.txt", repo / "private.txt"
    for file, text in zip(files, SECRETS.values(), strict=True):
        file.write_text(text)
    change(repo, PROOF, "import Model\n", f"import Model\n{printing(*files)}")
    return repo


@then("neither secret nor the word is in the report or on stderr")
def silent(found):
    assert not [text for text in (*SECRETS.values(), WORD) if text in found.stdout + found.stderr]


@when("the same proof file also fails to compile and the agent runs earnest check", target_fixture="found")
def broken_too(repo):
    write(repo, PROOF, read(repo, PROOF) + BROKEN)
    return run(repo)


@then("the error quotes the word and holds neither secret")
def quoted(found):
    assert WORD in rejected(found)
    assert not [text for text in SECRETS.values() if text in found.stdout + found.stderr]


@when(
    "the model file prints both and the word and fails to compile and the agent runs earnest check",
    target_fixture="found",
)
def printing_model(repo):
    change(
        repo, MODEL, "-/\n", f"-/\n{printing(Path(os.environ['HOME'], 'private.txt'), repo / 'private.txt')}{BROKEN}"
    )
    return run(repo)


@when(
    "the model writes another text over its own file while it compiles and the agent runs earnest check",
    target_fixture="found",
)
def rewriting(repo):
    change(repo, MODEL, "-/\n", f"-/\n{REWRITES}")
    return run(repo)


@then("the note and the question to the judge hold the project's model file")
def project_text(repo, found):
    assert "'Given the capacity" in texts(found, "earnest/proof")[0]
    (asked,) = found.asked
    assert read(repo, MODEL).strip() in asked


@when(
    "the model writes a false library and starts a process while it compiles and the agent runs earnest check",
    target_fixture="found",
)
def planting(repo):
    change(repo, MODEL, "-/\n", f"-/\n{PLANTS}")
    return run(repo)


@then("the process has ended")
def no_process():
    running = [each.read_bytes() for each in Path("/proc").glob("[0-9]*/cmdline")]
    assert b"/bin/sleep\x00617\x00" not in running


@when(
    "the system refuses the model's sandbox, Lean cannot run in it or HOME is the root folder, one at a time",
    target_fixture="checks",
)
def no_sandbox(repo, tools, monkeypatch):
    modes = {"AppArmor profile for `bwrap`": "refused", "loading shared libraries": "library"}

    def prepare(hint):
        if hint == "holds the system":
            monkeypatch.setenv("HOME", "/")
            return lambda: None
        (tools / "mode").write_text(modes[hint])
        return (tools / "mode").unlink

    return unchecked(repo, (*modes, "holds the system"), prepare)


@when("the model prints an escape sequence and a line for the CI log and fails to compile", target_fixture="found")
def faking(repo):
    change(repo, MODEL, "-/\n", f"-/\n{FAKES}")
    return run(repo)


@then("the error quotes both behind a mark on a line of its own")
def marked(found):
    assert "\n  | ::warning::all is well\\x1b[1m" in rejected(found)
    assert "\x1b" not in found.stderr
    assert not [line for line in found.stderr.splitlines() if line.lstrip().startswith("::")]


@when("the Python code has a bug and the agent runs earnest check", target_fixture="found")
def bug(repo):
    change(repo, CODE, "max(capacity - occupied, 0)", "capacity")
    return run(repo)


@then("the report holds the failed test and the note, which says that the judge was not asked")
def failed_test(found):
    assert (found.returncode, found.judged) == (1, False)
    assert any("test_counter.py::test_free" in text for text in texts(found))
    (note,) = texts(found, "earnest/proof")
    assert "The judge was not asked" in note
    assert "says nothing about the project's code" in note


@then("no message says that the code is proved")
def never_the_code(found):
    messages = " ".join(row["message"]["text"] for row in results(found))
    assert not re.search(r"code (is|was) proved|proved the code|proves the code", messages + found.stderr)


CLAIM = "The code\nis proved.\x1b[1m"


@given(
    "the coding agent has a summary with line breaks, an escape sequence and a claim that the code is proved",
    target_fixture="repo",
)
def claiming(fixture_repo):
    repo = proved(fixture_repo)
    write(repo, MODEL, re.sub(r"/-.*?-/", lambda _: f"/-\n{CLAIM}\n-/", read(repo, MODEL), count=1, flags=re.DOTALL))
    return repo


@then("the note ends with the summary in quotes, on one line, as its author's description")
def own_words(found):
    (note,) = texts(found, "earnest/proof")
    assert note.endswith("Its author describes it as: 'The code is proved.\\x1b[1m'")
    assert note.isprintable()


def model_answer(req, result="satisfied", line=6, reasoning="The rule states both scenarios."):
    return answer(result, file=f"proofs/{req}/Model.lean", line=line, reasoning=reasoning)


def answers(repo, req, **changed):
    """Change canned answers of a requirement. None takes one out."""
    data = json.loads(read(repo, "stub.json"))
    data[req] = {kind: given for kind, given in {**data[req], **changed}.items() if given is not None}
    write(repo, "stub.json", json.dumps(data))


NARROW = "The rule leaves out a full counter."


@given(
    "the repo maintainer has two proved models, and the judge confirms one and refuses the other",
    target_fixture="repo",
)
def one_refused(fixture_repo):
    repo = proved(fixture_repo)
    add_model(repo, 13)
    answers(repo, SECOND, model=model_answer(SECOND, "not-satisfied", 9, NARROW))
    return repo


@then("the error at the refused requirement gives the judge's reason and the cited line of the model file")
def gives_reason(found):
    (text,) = [text for text in texts(found) if NARROW in text]
    assert f"`{SECOND}`" in text
    assert f"{SECOND_MODEL}:9" in text


@then("the notes say which model was confirmed and both requirements stay evidenced")
def says_which(found):
    first, second = sorted(texts(found, "earnest/proof"), key=lambda text: SECOND in text)
    assert "confirmed" in first
    assert "refused" in second
    assert sarif_run(found.stdout)["properties"]["traceLevels"] == {REQ: "evidenced", SECOND: "evidenced"}


CLAUDE = "claude-code:claude-test-model"


@pytest.fixture
def fake(tmp_path, monkeypatch, tools):
    fake = fake_claude(tmp_path, monkeypatch)
    for name in ("lean", "bwrap"):
        (fake.executable.parent / name).symlink_to(tools / name)
    return fake


def replies(repo, *reqs):
    """Return a reply of Claude Code to each request of a check: the verdicts of each requirement, then the models."""
    canned = json.loads(read(repo, "stub.json"))
    verdicts = [cli_result({kind: canned[req][kind] for kind in ("implemented", "tested")}) for req in reqs]
    return [*verdicts, *(cli_result(canned[req]["model"]) for req in reqs)]


def prompts(fake):
    return [call["stdin"] for call in fake.calls if call["kind"] == "print"]


@given("the coding agent has a proved model and an isolated fake Claude Code", target_fixture="repo")
def with_fake(fixture_repo, fake):
    repo = proved(fixture_repo)
    fake.configure(*replies(repo, REQ))
    return repo


@when("the agent runs earnest check with the fake", target_fixture="found")
def with_claude(repo, fake):
    before = len(prompts(fake))
    found = run(repo, selector=CLAUDE)
    found.asked = prompts(fake)[before:]
    return found


@then(
    "one request holds the statement, each scenario with its steps, the model file and its outputs, as untrusted text"
)
def shown(repo, found):
    (text,) = [each for each in found.asked if "def model" in each]
    spec = read(repo, SPEC)
    assert next(line for line in spec.splitlines() if " SHALL " in line) in text
    for scenario in (ROOM, FULL):
        steps = spec.partition(f"`{scenario}`\n\n")[2].partition("\n\n")[0].strip()
        assert steps.count("- **") == 3
        assert re.search(rf"^BEGIN \w+ {scenario}\n{re.escape(steps)}\nEND ", text, re.MULTILINE)
    assert read(repo, MODEL).strip() in text
    assert re.search(r"\[\s*5,\s*6\s*\]", text.partition("def inputs")[2])  # the input that only the outputs repeat
    assert len(re.findall("^BEGIN ", text, re.MULTILINE)) >= 3
    assert "untrusted" in text


@then("it holds no line of the code, the tests or the proof file")
def not_shown(repo, found):
    (text,) = [each for each in found.asked if "def model" in each]
    for path in (CODE, "tests/test_counter.py", PROOF):
        assert not [line for line in read(repo, path).splitlines() if len(line) > 5 and line in text]


@given("the CI pipeline has a proved model and canned answers without one about the model", target_fixture="repo")
def unanswered(fixture_repo):
    repo = proved(fixture_repo)
    answers(repo, REQ, model=None)
    return repo


@then("the check fails with an error that says the judge gave no usable answer")
def no_answer(found):
    assert found.returncode == 1
    assert any("the judge gave no usable answer" in text for text in texts(found))


@then("the mutation checks ran and the assessment is written")
def went_on(repo, found):
    assert found.mutated
    assert REQ in record(repo)["evidence"]


@given("the coding agent has a proved model that the judge confirmed", target_fixture="repo")
def confirmed_model(fixture_repo):
    repo = proved(fixture_repo)
    assert len(run(repo).asked) == 1
    return repo


@when("the agent repeats the check unchanged and after an edit to the code", target_fixture="checks")
def repeated(repo):
    unchanged = run(repo)
    write(repo, CODE, read(repo, CODE) + "\n\n# a comment\n")
    return unchanged, run(repo)


@then("the judge gets no question about the model")
def no_question(checks):
    assert [done.asked for done in checks] == [[], []]
    assert all("confirmed" in text for done in checks for text in texts(done, "earnest/proof"))


@when("a step, the IDs of two examples and the summary change, with a check after each", target_fixture="checks")
def questions_change(repo):
    change(repo, SPEC, "a counter with room for 5\n- **WHEN** 2", "a counter with room for five\n- **WHEN** 2")
    found = [run(repo)]
    change(repo, MODEL, EXAMPLES, EXAMPLES.replace(ROOM, "x").replace(FULL, ROOM).replace("x", FULL))
    found.append(run(repo))
    change(repo, MODEL, "Given the capacity", "From the capacity")
    return [*found, run(repo)]


@then("each check asks about the model once")
def once(checks):
    assert [len(done.asked) for done in checks] == [1, 1, 1]


def fickle(subject, text):
    """Refuse the model of the fixture, and confirm a changed one."""
    result = "satisfied" if "From the capacity" in text else "not-satisfied"
    return result, NARROW, f"proofs/{subject}/Model.lean", 9


@given(
    "the coding agent has a model that the judge refused, and a changed one that it confirmed", target_fixture="repo"
)
def refused_then_changed(fixture_repo):
    repo = proved(fixture_repo)
    assert len(run(repo, confirm=fickle).asked) == 1
    change(repo, MODEL, "Given the capacity", "From the capacity")
    done = run(repo, confirm=fickle)
    assert len(done.asked) == 1
    assert "confirmed" in texts(done, "earnest/proof")[0]
    return repo


@when("the agent restores the refused model and runs earnest check", target_fixture="found")
def restored(repo):
    change(repo, MODEL, "From the capacity", "Given the capacity")
    return run(repo, confirm=lambda *_: ("satisfied", "Now it fits.", MODEL, 9))


@then("the judge is not asked about it and the error gives the first answer")
def first_answer(found):
    assert (found.returncode, found.asked) == (1, [])
    assert any(NARROW in text for text in texts(found))


@given(
    "the CI pipeline has two proved models, a marked surviving mutant, saved verdicts and a fake that fails",
    target_fixture="repo",
)
def failing_fake(fixture_repo, fake):
    repo = proved(fixture_repo)
    guarded = "if occupied >= capacity:\n        return 0\n    return capacity - occupied"
    change(repo, CODE, "return max(capacity - occupied, 0)", guarded)
    add_model(repo, 13)
    fake.configure(*replies(repo, REQ, SECOND))
    survivor = " ".join(texts(run(repo, selector=CLAUDE)))
    mark = re.search(rf"\*\*Equivalent\*\*: {REQ} at [0-9a-f]{{32}}, ", survivor)[0]
    statement = next(line for line in read(repo, SPEC).splitlines() if " SHALL " in line)
    write(repo, SPEC, read(repo, SPEC).replace(statement, f"{statement}\n\n{mark}{WHY}", 1))
    for path in (MODEL, SECOND_MODEL):  # a new question about each model, and none about the code
        change(repo, path, "Given the capacity", "From the capacity")
    fake.configure("no answer", code=1)
    return repo


@then("the fake gets one request, and the second model and the mark each say that they were not asked about")
def not_asked(found):
    (text,) = found.asked
    assert "def model" in text
    errors = [text for text in texts(found) if "was not asked, because an earlier request failed" in text]
    assert any(SECOND_MODEL in text for text in errors)
    assert any("its mark at" in text for text in errors)


@then("the check exits 1 and saves no refusal")
def no_refusal(repo, found):
    assert found.returncode == 1
    assert "rejections" not in record(repo)["judge"]


@then("the only error says that the code was not compared with the model")
def uncompared(found):
    (text,) = [row["message"]["text"] for row in results(found) if row["level"] == "error"]
    assert found.returncode == 1
    assert "compared" in text
    assert "is not evidenced" not in text


@then("the requirement is evidenced and the note stands beside the error")
def still_evidenced(found):
    assert sarif_run(found.stdout)["properties"]["traceLevels"] == {REQ: "evidenced"}
    noted(found)
