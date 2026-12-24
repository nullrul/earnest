"""Check what the Lean runner tells its caller, with an in-process double."""

import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from earnest import lean


_VERSION = "Lean (version 4.19.0, x86_64-unknown-linux-gnu, commit 6caaee842e94, Release)\n"
_REPORT = b"'remaining_correct' does not depend on any axioms\n"


@dataclass
class _Lean:
    """Answer each step as a finished build would, unless a test gives that step another answer."""

    root: Path
    replies: dict[str, object] = field(default_factory=dict)
    calls: list[list[str]] = field(default_factory=list)

    @property
    def executable(self) -> Path:
        return self.root / "lean"

    def run(self, argv: list[str], **kwargs: object) -> subprocess.CompletedProcess:
        self.calls.append(argv)
        step = next((flag for flag in ("--version", "--stdin", "--run") if flag in argv), argv[-1])
        if "-o" in argv:
            (kwargs["cwd"] / argv[argv.index("-o") + 1]).write_bytes(b"module of " + step.encode())
        defaults = {"--version": (0, _VERSION, ""), "--stdin": (0, _REPORT, b""), "--run": (0, b"3\n", b"")}
        reply = self.replies.get(step, defaults.get(step, (0, b"", b"")))
        if isinstance(reply, Exception):
            raise reply
        return subprocess.CompletedProcess(argv, *reply)

    def check(self, implementation: bytes = lean.COUNTER) -> dict[str, str]:
        (self.root / "build").mkdir()
        return lean.check_proof(self.executable, self.root / "build", implementation, b"a candidate proof\n")

    def invoke(self) -> tuple[int, str]:
        proof = self.check()
        return lean.invoke_counter(self.executable, self.root / "build", proof, 5, 2)


@pytest.fixture
def fake(tmp_path, monkeypatch):
    double = _Lean(tmp_path)
    double.executable.write_bytes(b"a toolchain")
    monkeypatch.setattr(subprocess, "run", double.run)
    return double


def _exactly(message):
    return f"^{re.escape(message)}$"


# [utest->earnest-req-31]
def test_a_missing_lean_is_named(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda _name: None)
    with pytest.raises(lean.CheckerUnavailableError, match=_exactly("Lean 4.19.0 was not found on PATH")):
        lean.run_lean("", 1)


# [utest->earnest-req-31]
@pytest.mark.parametrize("step", ["--version", "--stdin"])
def test_a_lean_that_cannot_run_names_the_step_and_the_error(fake, step):
    fake.replies[step] = OSError("Exec format error")
    message = f"Lean {step} failed: Exec format error"
    with pytest.raises(lean.CheckerUnavailableError, match=_exactly(message)):
        lean.run_lean("", 1, executable=fake.executable)


# [utest->earnest-req-47]
def test_an_unapproved_axiom_is_rejected_by_name(fake):
    fake.replies["--stdin"] = (0, b"'remaining_correct' depends on axioms: [sorryAx]\n", b"")
    with pytest.raises(lean.ProofRejectedError, match=_exactly("remaining_correct depends on an unapproved axiom")):
        fake.check()


# [utest->earnest-req-47]
@pytest.mark.parametrize(
    ("step", "output", "checked"),
    [("Counter.lean", b"unexpected\n", "Counter"), ("--stdin", b"", "the witness")],
)
def test_missing_or_unexpected_output_is_not_a_checked_result(fake, step, output, checked):
    fake.replies[step] = (0, output, b"")
    message = f"Missing or unexpected output checking {checked}"
    with pytest.raises(lean.CheckerUnavailableError, match=_exactly(message)):
        fake.check()


# [utest->earnest-req-47]
def test_another_implementation_than_the_reviewed_counter_is_rejected(fake):
    message = "Expected the reviewed remaining-capacity implementation"
    with pytest.raises(lean.ProofRejectedError, match=_exactly(message)):
        fake.check(implementation=b"def remaining (_ _ : Nat) : Nat := 0\n")
    assert not fake.calls


# [utest->earnest-req-47]
def test_a_build_folder_that_cannot_be_prepared_leaves_no_checked_result(fake):
    with pytest.raises(lean.CheckerUnavailableError) as failure:
        lean.check_proof(fake.executable, fake.root / "absent", lean.COUNTER, b"")
    assert str(failure.value) == f"Cannot prepare the private Lean build: {failure.value.__cause__}"


# [utest->earnest-req-49]
@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        ((1, b"2\n", b"uncaught exception\n"), (1, "2\n")),
        ((7, b"\xff\n", b""), (7, "\\xff\n")),
    ],
    ids=["with-diagnostics", "unreadable"],
)
def test_a_failed_counter_exit_is_returned_with_its_output(fake, reply, expected):
    fake.replies["--run"] = reply
    assert fake.invoke() == expected


_INTERRUPTED = "The counter driver was interrupted or wrote unexpected diagnostics"


# [utest->earnest-req-49]
@pytest.mark.parametrize(
    ("reply", "message"),
    [
        ((0, b"3\n", b"warning\n"), _INTERRUPTED),
        ((-9, b"3\n", b""), _INTERRUPTED),
        ((0, b"\xff\n", b""), "The counter driver returned unreadable output"),
    ],
    ids=["diagnostics", "signal", "unreadable"],
)
def test_an_unsound_counter_run_supplies_no_result(fake, reply, message):
    fake.replies["--run"] = reply
    with pytest.raises(lean.CheckerUnavailableError, match=_exactly(message)):
        fake.invoke()
