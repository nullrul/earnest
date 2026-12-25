"""Check the proved rules about Lean models of requirements: the proof folders, the models' answers and the proofs."""

import json
import os
import re
import shlex
import shutil
from collections.abc import Collection, Mapping
from pathlib import Path
from subprocess import CompletedProcess
from typing import Any, NamedTuple

from earnest.evidence import RUN_TIMEOUT, EvidenceError, PrivateFolder, _failed, _process, test_folder
from earnest.index import Index, Item
from earnest.judge import escaped
from earnest.reporter import Finding
from earnest.specs import Specs
from earnest.structural import _at


# `rule.lean` and all below hold for this release alone. Before you raise it, compare the names, the steps and their
# order with Lake's source.
VERSION = "4.37.0"
MODEL, PROOF = "Model.lean", "Proof.lean"
_SUMMARY = re.compile(r"\s*/-(?![-!])((?:(?!/-|-/).)*)-/", re.DOTALL)  # not `/--` or `/-!`, nor one with another inside
_EXPORTED = (
    "rule propext Quot.sound Classical.choice Quot Quot.mk Quot.lift Quot.ind Nat.add Nat.sub Nat.mul Nat.pow Nat.gcd"
    " Nat.div Nat.mod Nat.beq Nat.ble Nat.land Nat.lor Nat.xor Nat.shiftLeft Nat.shiftRight String.ofList Char.ofNat"
    " List eagerReduce Nat String String.mk Char optParam autoParam semiOutParam outParam"
)
_CONFIG = {
    "challenge_module": "Challenge",
    "solution_module": "Proof",
    "theorem_names": ["rule"],
    "permitted_axioms": ["propext", "Quot.sound", "Classical.choice"],
}
_PROJECT = {
    "lakefile.toml": 'name = "proof"\n'
    + "".join(f'[[lean_lib]]\nname = "{n}"\n' for n in ("Model", "Challenge", "Proof")),
    "lake-manifest.json": '{"version": "1.1.0", "packagesDir": ".lake/packages", "packages": [], "name": "proof",'
    ' "lakeDir": ".lake"}',
    "comparator.json": json.dumps(_CONFIG),
}
_STEPS = ("resolve_dependencies", "build_solution", "export_solution", "compare_statements", "check_axioms")
_SKIPPED = ("build_challenge", "export_challenge")  # the rule comes from the export
_KERNELS = ("Lean default", "Lean paranoid", "lean4lean", "nanoda", "con-ron", "con-leche")


class Model(NamedTuple):
    """A model whose proof Lean accepted. Each answer holds an `input` and its `output`."""

    item: Item
    path: str
    text: str
    answers: list[dict[str, object]]


class Proved(NamedTuple):
    """The accepted models, the errors of the others and the warnings, and whether the check must stop."""

    models: list[Model]
    findings: list[Finding]
    stopped: bool


class _Rejected(Exception):  # noqa: N818 - a verdict and no fault of the check
    """Lean refuses a file of a proof folder: its name and the reason."""


def _folders(root: Path, top: str, index: Index) -> dict[str, Item]:
    """Return the requirements in scope that have a proof folder, by its path from root. Raise OSError for a link."""
    named = {f"{top}/{item.id}": item for item in index.defined.values() if item.id.kind == "req"}
    for path in (top, *(path for folder in named for path in (folder, f"{folder}/{MODEL}", f"{folder}/{PROOF}"))):
        if (root / path).is_symlink():
            raise OSError(f"{path} must be a file or folder of its own, not a link")
    return {folder: item for folder, item in named.items() if (root / folder).exists()}


def _text(folder: Path) -> str:
    return (folder / MODEL).read_text(encoding="utf-8", errors="replace")


def _summary(text: str) -> str:
    """Return the plain comment that starts a model file on one line, or nothing."""
    found = _SUMMARY.match(text)
    return " ".join(found[1].split()) if found else ""


def _missing(folder: Path) -> str:
    """Say what to add to a proof folder, or nothing."""
    absent = [f"`{name}`" for name in (MODEL, PROOF) if not (folder / name).is_file()]
    if not absent and not _summary(_text(folder)):
        absent = [f"a summary in plain words, in a `/- ... -/` comment at the start of `{MODEL}`"]
    return " and ".join(absent)


def folder_findings(root: Path, found: Specs, index: Index) -> list[Finding]:
    """Report each incomplete proof folder in scope, and each folder that names no requirement of main or an open change.

    A wrong `earnest.toml` gives no finding here, because lint goes on and `earnest check` refuses it later.
    """
    try:
        top = (Path(test_folder(root)) / "proofs").as_posix()
    except EvidenceError:
        return []
    findings = [
        _at(item, "earnest/gap", f" has an incomplete proof folder {folder}: add {missing}")
        for folder, item in _folders(root, top, index).items()
        if (missing := _missing(root / folder))
    ]
    advice = "is the ID of no requirement in the main specs or an open change: rename the folder or delete it"
    for entry in sorted((root / top).iterdir()) if (root / top).is_dir() else ():
        if entry.is_dir() and entry.name not in found.declared:
            path, message = f"{top}/{entry.name}", f"`{entry.name}` {advice}"
            findings.append(Finding(path, 1, "earnest/orphaned", entry.name, message))
    return findings


def prove(root: Path, index: Index) -> Proved:
    """Have Lean compute the answers of each model in scope and judge its proof. Without a proof folder, start nothing.

    Raises:
        EvidenceError: a proof could not be checked, which is neither a rejection nor a pass.
        OSError: a link stands in the way, or a file or a program cannot be used.
    """
    folders = _folders(root, (Path(test_folder(root)) / "proofs").as_posix(), index)
    complete = {folder: item for folder, item in folders.items() if not _missing(root / folder)}
    tools = _tools() if complete else {}
    models, findings = [], []
    for folder, item in complete.items():
        try:
            with PrivateFolder("proof-") as private, PrivateFolder("proof-") as project:
                found = _answers(tools, root / folder, Path(private), item)
                text = _text(Path(private))  # the text that Lean read, not a later edit
                _compare(tools, root, root / folder, Path(private), Path(project))
        except _Rejected as rejected:
            name, reason = rejected.args
            findings.append(_failed(f"{folder}/{name}", 1, str(item.id), reason))
            continue
        models.append(Model(item, f"{folder}/{MODEL}", text, found["answers"]))
        unnamed = set(item.scenario_ids) - set(found["scenarios"])
        advice = f" has no example in {folder}/{MODEL}: add an example with this ID, its input and its result"
        scenarios = [each for each in index.defined.values() if str(each.id) in unnamed]
        findings += [_at(each, "earnest/unproved", advice) for each in scenarios]
    return Proved(models, findings, stopped=len(models) < len(folders))


def notes(models: Collection[Model]) -> list[Finding]:
    """Say what Lean proved of each accepted model, and what that leaves open. The author's words come last."""
    found = []
    for item, path, text, _ in models:
        message = (
            f"Lean {VERSION} proved the rule for every input of the model in `{path}`. The judge was not asked whether the"
            f" model states `{item.id}`. The proof says nothing about the project's code. Its author describes it as:"
            f" '{escaped(_summary(text))}'"
        )
        found.append(Finding(path, 1, "earnest/proof", str(item.id), message))
    return found


def _run(command: list[str], folder: Path, **extra: str) -> CompletedProcess[bytes] | None:
    """Run a tool with only `PATH`, `HOME`, the locale and extra. None means that it reached the time limit."""
    kept = {name: value for name, value in os.environ.items() if name in {"PATH", "HOME", "LANG"} or name[:3] == "LC_"}
    return _process(command, folder, kept | extra)


def _said(done: CompletedProcess[bytes] | None) -> str:
    if done is None:
        return f"it did not finish within {RUN_TIMEOUT} seconds"
    return (done.stdout + done.stderr).decode(errors="replace").strip() or f"it ended with exit code {done.returncode}"


def _tools() -> dict[str, str]:
    """Return the path of each program, all Lean ones from one installation of the pinned release."""
    if os.geteuid() == 0:
        raise EvidenceError("proof: root cannot check a proof: run `earnest check` as another user")
    tools = {}
    for name in ("lean", "git", "bwrap"):
        if (path := shutil.which(name)) is None:
            raise EvidenceError(
                f"proof: a proof folder needs Lean {VERSION}, `git` and `bwrap`: `{name}` is not on PATH"
            )
        tools[name] = str(Path(path).absolute())
    with PrivateFolder("proof-") as empty:  # where no `lean-toolchain` file selects another release
        version, prefix = (_run([tools["lean"], flag], Path(empty)) for flag in ("--version", "--print-prefix"))
    if not _said(version).startswith(f"Lean (version {VERSION},"):
        raise EvidenceError(f"proof: a proof folder needs Lean {VERSION}, and `lean --version` says: {_said(version)}")
    for name in ("lean", "leanexport", "lake"):
        tools[name] = f"{_said(prefix)}/bin/{name}"
        if not Path(tools[name]).is_file():
            raise EvidenceError(f"proof: this Lean has no comparator, because {tools[name]} is missing")
    return tools


def _answers(tools: Mapping[str, str], source: Path, private: Path, item: Item) -> dict[str, Any]:
    """Return the answers and the scenarios of the examples, and leave the exported rule in the private folder."""
    shutil.copyfile(source / MODEL, private / MODEL)
    built = _run([tools["lean"], "-o", "Model.olean", MODEL], private)
    if built is None or built.returncode:
        raise _Rejected(MODEL, f"its model does not compile: {_said(built)}")
    rule = str(Path(__file__).with_name("rule.lean"))
    done = _run([tools["lean"], "--run", rule], private, LEAN_PATH=str(private))
    try:  # `json` also refuses a number of more than 4300 digits
        found: dict[str, Any] = json.loads(done.stdout if done and not done.returncode else b"")
    except ValueError:
        raise _Rejected(MODEL, f"Lean gave no usable answer for its model, so simplify it: {_said(done)}") from None
    if "error" in found:
        raise _Rejected(MODEL, found["error"])
    if foreign := sorted(set(found["scenarios"]) - set(item.scenario_ids)):
        raise _Rejected(MODEL, f"an example names `{foreign[0]}`: name a scenario of `{item.id}`")
    exported = _run([tools["leanexport"], "Challenge", "--", *_EXPORTED.split()], private, LEAN_PATH=str(private))
    if exported is None or exported.returncode:
        raise EvidenceError(f"proof: the rule of `{item.id}` was not exported, so not checked: {_said(exported)}")
    (private / "challenge.ndjson").write_bytes(exported.stdout)
    return found


def _wrapper(root: Path, bwrap: str) -> str:
    """Return a `bwrap` that also covers the project and `HOME`.

    The covers go right behind the comparator's first mount, of the whole system. So they hide what it shows there, and
    the later mounts, of the private project and of a Lean below `HOME`, still lie on top.
    """
    home = Path(os.environ.get("HOME") or root)
    covers = [f"--tmpfs {shlex.quote(str(each.resolve()))}" for each in (root, home) if each.is_dir()]
    return (
        '#!/bin/sh\nif [ "$1 $2 $3" != "--ro-bind / /" ]; then\n'
        '  echo "bwrap: Earnest cannot cover the project, because the arguments differ" >&2\n  exit 1\nfi\n'
        f'shift 3\nexec {shlex.quote(bwrap)} --ro-bind / / {" ".join(covers)} "$@"\n'
    )


def _compare(tools: Mapping[str, str], root: Path, source: Path, private: Path, project: Path) -> None:
    """Have the comparator judge the proof in its sandbox, against the exported rule."""
    for name in (MODEL, PROOF):
        shutil.copyfile(source / name, project / name)
    for name, text in {**_PROJECT, "bwrap": _wrapper(root, tools["bwrap"])}.items():
        (project / name).write_text(text, encoding="utf-8")
    (project / "bwrap").chmod(0o700)
    rule = f"--challenge-from-export={private / 'challenge.ndjson'}"
    command = [tools["lake"], "comparator", "--paranoid", "--json", rule]
    if reason := _rejection(_run(command, project, COMPARATOR_BWRAP=str(project / "bwrap"))):
        raise _Rejected(PROOF, reason)


def _rejection(done: CompletedProcess[bytes] | None) -> str:
    """Return why the comparator rejected the proof, or nothing if it accepted it. Only a whole report says either."""
    try:
        data = json.loads(done.stdout if done else b"")
        report, kernels = data["report"], data["report"]["kernel_reports"]
        steps = {name: report[name] for name in _STEPS} | {name: kernels[name] for name in _KERNELS}
        failed = [name for name, step in steps.items() if step["judgement"] != "success"]
        known = (
            report.keys() == {*_STEPS, *_SKIPPED, "config", "kernel_reports"}
            and kernels.keys() == set(_KERNELS)
            and report["config"] == {**_CONFIG, "definition_names": None}
            and [data["sandboxed"], *(report[name]["judgement"] for name in _SKIPPED)] == [True, "skipped", "skipped"]
        )
        verdict = known and done and (done.returncode, data["judgement"])
        if verdict == (0, "accepted") and not failed:
            return ""
        if verdict == (1, "failure") and steps[failed[0]]["judgement"] == "failure":
            said = "\n".join(text for part in steps[failed[0]]["output"].values() for text in part.values()).strip()
            # only the first step has the network, so a system can also refuse the sandbox of a later one
            if failed[0] != _STEPS[0] and not said.startswith("bwrap: "):
                return f"Lean's comparator rejected the proof at the step `{failed[0]}`: {said}"
            raise EvidenceError(
                f"proof: Lean's sandbox did not start, so the proof was not checked: {said}\nUbuntu 24.04 needs an AppArmor"
                " profile for `bwrap`, which root loads once: see the README"
            )
    except (ValueError, LookupError, TypeError, AttributeError):
        pass
    raise EvidenceError(f"proof: Lean's comparator gave no usable report, so the proof was not checked: {_said(done)}")
