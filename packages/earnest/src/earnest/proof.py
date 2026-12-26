"""Check the proved rules about Lean models of requirements: the proof folders, the models' answers and the proofs."""

import json
import os
import re
import shlex
import shutil
import stat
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


# Before you raise it, compare `rule.lean`, the names, the steps and their order below with Lake's source.
VERSION = "4.37.0"
_RELEASE = f"Lean (version {VERSION},"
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
_HIDDEN = ("/home", "/root", "/run", "/tmp", "/var")  # noqa: S108 - hidden from a model
_LARGEST = 2**28  # bytes of a compiled model
_KERNELS = ("Lean default", "Lean paranoid", "lean4lean", "nanoda", "con-ron", "con-leche")


class Model(NamedTuple):
    """A model whose proof Lean accepted. Each answer holds an `input` and its `output`."""

    item: Item
    path: str
    text: str
    answers: list[dict[str, object]]


class Proved(NamedTuple):
    """What the proof folders in scope came to."""

    models: list[Model]
    findings: list[Finding]
    stopped: bool


class _Lean(NamedTuple):
    bin: Path
    bwrap: str
    covers: list[str]


class _Rejected(Exception):  # noqa: N818 - a verdict and no fault of the check
    pass


def _folders(root: Path, top: str, index: Index) -> dict[str, Item]:
    named = {f"{top}/{item.id}": item for item in index.defined.values() if item.id.kind == "req"}
    for path in (top, *(path for folder in named for path in (folder, f"{folder}/{MODEL}", f"{folder}/{PROOF}"))):
        if (root / path).is_symlink():
            raise OSError(f"{path} must be a file or folder of its own, not a link")
    return {folder: item for folder, item in named.items() if (root / folder).exists()}


def _text(folder: Path) -> str:
    return (folder / MODEL).read_text(encoding="utf-8", errors="replace")


def _summary(text: str) -> str:
    found = _SUMMARY.match(text)
    return " ".join(found[1].split()) if found else ""


def _missing(folder: Path) -> str:
    absent = [f"`{name}`" for name in (MODEL, PROOF) if not (folder / name).is_file()]
    if not absent and not _summary(_text(folder)):
        absent = [f"a summary in plain words, in a `/- ... -/` comment at the start of `{MODEL}`"]
    return " and ".join(absent)


def folder_findings(root: Path, found: Specs, index: Index) -> list[Finding]:
    """Report each incomplete proof folder in scope, and each folder that names no requirement of main or a change."""
    try:
        top = (Path(test_folder(root)) / "proofs").as_posix()
    except EvidenceError:  # lint goes on with a wrong `earnest.toml`, and `earnest check` refuses it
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
    """Have Lean compute the answers of each model in scope and judge its proof. Without a proof folder, start nothing."""
    folders = _folders(root, (Path(test_folder(root)) / "proofs").as_posix(), index)
    complete = {folder: item for folder, item in folders.items() if not _missing(root / folder)}
    models: list[Model] = []
    findings: list[Finding] = []
    if not complete:
        return Proved(models, findings, stopped=bool(folders))
    files = {folder: {name: (root / folder / name).read_bytes() for name in (MODEL, PROOF)} for folder in complete}
    lean = _lean(root)
    for folder, item in complete.items():
        try:
            with PrivateFolder("proof-") as library, PrivateFolder("proof-") as project:
                found = _answers(lean, files[folder][MODEL], Path(library).resolve(), item)
                _compare(lean, files[folder], Path(library), Path(project))
        except _Rejected as rejected:
            name, reason = rejected.args
            findings.append(_failed(f"{folder}/{name}", 1, str(item.id), reason))
            continue
        models.append(Model(item, f"{folder}/{MODEL}", files[folder][MODEL].decode(errors="replace"), found["answers"]))
        unnamed = set(item.scenario_ids) - set(found["scenarios"])
        advice = f" has no example in {folder}/{MODEL}: add an example with this ID, its input and its result"
        scenarios = [each for each in index.defined.values() if str(each.id) in unnamed]
        findings += [_at(each, "earnest/unproved", advice) for each in scenarios]
    return Proved(models, findings, stopped=len(models) < len(folders))


def notes(models: Collection[Model], said: Mapping[str, str] | None = None) -> list[Finding]:
    """Say what Lean proved of each accepted model, and what that leaves open."""
    found = []
    for item, path, text, _ in models:
        unasked = f"The judge was not asked whether the model states `{item.id}`."
        message = (
            f"Lean {VERSION} proved the rule for every input of the model in `{path}`."
            f" {(said or {}).get(str(item.id), unasked)} The proof says nothing about the project's code. Its author"
            f" describes it as: '{escaped(_summary(text))}'"
        )
        found.append(Finding(path, 1, "earnest/proof", str(item.id), message))
    return found


def uncompared(models: Collection[Model]) -> list[Finding]:
    """Fail the requirement of each accepted model, since nothing can compare the code with a model yet."""
    missing = " has a proved model, and nothing has compared the project's code with it: Earnest cannot do that yet"
    return [_at(model.item, "earnest/evidence-failed", missing) for model in models]


def _run(command: list[str], folder: Path, **extra: str) -> CompletedProcess[bytes] | None:
    kept = {name: value for name, value in os.environ.items() if name in {"PATH", "HOME", "LANG"} or name[:3] == "LC_"}
    return _process(command, folder, kept | extra)


def _quoted(text: str) -> str:
    return "\n  | ".join(escaped(line) for line in text.strip().splitlines())


def _said(done: CompletedProcess[bytes] | None) -> str:
    if done is None:
        return f"it did not finish within {RUN_TIMEOUT} seconds"
    return _quoted((done.stdout + done.stderr).decode(errors="replace")) or f"it ended with exit code {done.returncode}"


def _blocked(said: str) -> EvidenceError:
    return EvidenceError(
        f"proof: Lean's sandbox did not start, so the proof was not checked: {said}\nUbuntu 24.04 needs an AppArmor"
        " profile for `bwrap`, which root loads once: see the README"
    )


def _covers(root: Path) -> list[str]:
    home = Path(os.environ.get("HOME") or root)
    covers = [str(each.resolve()) for each in (root, home) if each.is_dir()]
    for cover in covers:
        if Path("/usr").is_relative_to(cover):
            raise EvidenceError(
                f"proof: the sandbox hides the project root and the folder that `HOME` names, but `{cover}` holds the"
                " system: move the project, or set `HOME` to another folder"
            )
    return covers


def _lean(root: Path) -> _Lean:
    if os.geteuid() == 0:
        raise EvidenceError("proof: root cannot check a proof: run `earnest check` as another user")
    covers = _covers(root)
    tools = {}
    for name in ("lean", "git", "bwrap"):
        if (path := shutil.which(name)) is None:
            raise EvidenceError(
                f"proof: a proof folder needs Lean {VERSION}, `git` and `bwrap`: `{name}` is not on PATH"
            )
        tools[name] = str(Path(path).absolute())
    elan = {name: value for name, value in os.environ.items() if name == "ELAN_HOME"}
    with PrivateFolder("proof-") as empty:  # where no `lean-toolchain` file selects another release
        version, prefix = (_run([tools["lean"], flag], Path(empty), **elan) for flag in ("--version", "--print-prefix"))
    if not _said(version).startswith(_RELEASE):
        raise EvidenceError(f"proof: a proof folder needs Lean {VERSION}, and `lean --version` says: {_said(version)}")
    lean = _Lean(Path(_said(prefix)).resolve() / "bin", tools["bwrap"], covers)
    for name in ("lean", "leanexport", "lake"):
        if not (lean.bin / name).is_file():
            raise EvidenceError(f"proof: this Lean has no comparator, because {lean.bin / name} is missing")
    for cover in covers:
        if Path(cover).is_relative_to(lean.bin.parent):
            raise EvidenceError(
                f"proof: the sandbox shows the folder of Lean, {lean.bin.parent}, and must hide `{cover}` inside it: move the"
                " project, set `HOME` to another folder or install Lean elsewhere"
            )
    with PrivateFolder("proof-") as empty:
        trial = _boxed(lean, Path(empty).resolve(), ["lean", "--version"], {})
    if trial is None or trial.returncode or not _said(trial).startswith(_RELEASE):
        raise _blocked(_said(trial))
    return lean


def _own_file(path: Path) -> bytes | None:
    try:
        with open(path, "rb", opener=lambda name, flags: os.open(name, flags | os.O_NOFOLLOW | os.O_NONBLOCK)) as file:
            found = os.fstat(file.fileno())
            return file.read(_LARGEST) if stat.S_ISREG(found.st_mode) and found.st_size <= _LARGEST else None
    except OSError:
        return None


def _boxed(
    lean: _Lean, library: Path, command: list[str], files: Mapping[str, bytes], keep: str = ""
) -> CompletedProcess[bytes] | None:
    """Run a program of Lean where it can write only a throwaway folder, and copy the file to keep into the library."""
    with PrivateFolder("proof-") as private:
        box = Path(private).resolve()
        for name, data in files.items():
            (box / name).write_bytes(data)
        hidden = [str(Path(each).resolve()) for each in _HIDDEN if Path(each).is_dir()]
        prefix = str(lean.bin.parent)
        sandbox = [
            *(lean.bwrap, "--unshare-all", "--die-with-parent", "--new-session"),
            *("--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc"),
            *(each for cover in (*hidden, *lean.covers) for each in ("--tmpfs", cover)),
            *("--ro-bind", prefix, prefix, "--ro-bind", str(library), str(library)),
            *("--bind", str(box), str(box), "--chdir", str(box)),
        ]
        program = [str(lean.bin / command[0]), *command[1:]]
        done = _run([*sandbox, *program], box, PATH=str(lean.bin), LEAN_PATH=str(library))
        if done and (done.returncode < 0 or (done.returncode and done.stderr.startswith(b"bwrap: "))):
            raise _blocked(_said(done))
        if keep and done and not done.returncode and (kept := _own_file(box / keep)) is not None:
            (library / keep).write_bytes(kept)
    return done


def _answers(lean: _Lean, model: bytes, library: Path, item: Item) -> dict[str, Any]:
    """Return what `rule.lean` printed, and leave the exported rule in `library`."""
    built = _boxed(lean, library, ["lean", "-o", "Model.olean", MODEL], {MODEL: model}, "Model.olean")
    if not (library / "Model.olean").exists():
        if built and not built.returncode:
            raise _Rejected(
                MODEL, f"its model left no compiled model as a regular file of at most {_LARGEST >> 20} MiB"
            )
        raise _Rejected(MODEL, f"its model does not compile: {_said(built)}")
    rule = {"rule.lean": Path(__file__).with_name("rule.lean").read_bytes()}
    done = _boxed(lean, library, ["lean", "--run", "rule.lean"], rule, "Challenge.olean")
    try:  # `json` also refuses a number of more than 4300 digits
        found: dict[str, Any] = json.loads(done.stdout if done and not done.returncode else b"")
    except ValueError:
        raise _Rejected(MODEL, f"Lean gave no usable answer for its model, so simplify it: {_said(done)}") from None
    if "error" in found:
        raise _Rejected(MODEL, _quoted(found["error"]))
    if foreign := sorted(set(found["scenarios"]) - set(item.scenario_ids)):
        raise _Rejected(MODEL, f"an example names `{escaped(foreign[0])}`: name a scenario of `{item.id}`")
    exported = _boxed(lean, library, ["leanexport", "Challenge", "--", *_EXPORTED.split()], {})
    if exported is None or exported.returncode:
        raise EvidenceError(f"proof: the rule of `{item.id}` was not exported, so not checked: {_said(exported)}")
    (library / "challenge.ndjson").write_bytes(exported.stdout)
    return found


def _wrapper(lean: _Lean) -> str:
    """Return a `bwrap` that also covers the project and `HOME`."""
    # Right behind the comparator's first mount, of the whole system: its later mounts still lie on top
    covers = " ".join(f"--tmpfs {shlex.quote(cover)}" for cover in lean.covers)
    return (
        '#!/bin/sh\nif [ "$1 $2 $3" != "--ro-bind / /" ]; then\n'
        '  echo "bwrap: Earnest cannot cover the project, because the arguments differ" >&2\n  exit 1\nfi\n'
        f'shift 3\nexec {shlex.quote(lean.bwrap)} --ro-bind / / {covers} "$@"\n'
    )


def _compare(lean: _Lean, files: Mapping[str, bytes], library: Path, project: Path) -> None:
    for name, data in files.items():
        (project / name).write_bytes(data)
    for name, text in {**_PROJECT, "bwrap": _wrapper(lean)}.items():
        (project / name).write_text(text, encoding="utf-8")
    (project / "bwrap").chmod(0o700)
    rule = f"--challenge-from-export={library / 'challenge.ndjson'}"
    command = [str(lean.bin / "lake"), "comparator", "--paranoid", "--json", rule]
    if reason := _rejection(_run(command, project, COMPARATOR_BWRAP=str(project / "bwrap"))):
        raise _Rejected(PROOF, reason)


def _rejection(done: CompletedProcess[bytes] | None) -> str:
    """Return why the comparator rejected the proof, or "" if it accepted it. Only a whole report says either."""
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
            output = "\n".join(text for part in steps[failed[0]]["output"].values() for text in part.values())
            said = _quoted(output)
            # only the first step has the network, so a system can also refuse the sandbox of a later one
            if failed[0] != _STEPS[0] and not said.startswith("bwrap: "):
                return f"Lean's comparator rejected the proof at the step `{failed[0]}`: {said}"
            raise _blocked(said)
    except (ValueError, LookupError, TypeError, AttributeError):
        pass
    raise EvidenceError(f"proof: Lean's comparator gave no usable report, so the proof was not checked: {_said(done)}")
