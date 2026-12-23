"""Exercise the counter command in a disposable project with a single selected Lean executable."""

import ast
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from types import MappingProxyType
from typing import Any, NamedTuple


_EXAMPLE = "examples/capacity-counter"
# mutmut runs a copy of the tests one folder deeper, so the depth of this file is not fixed.
_SOURCE = next(top / _EXAMPLE for top in Path(__file__).resolve().parents if (top / _EXAMPLE).is_dir())
_FIXTURE = Path(__file__).parent / "fixtures/capacity-checker/lean.py"


class _Case(NamedTuple):
    title: str
    node: str
    args: tuple[int, int]
    expected: int


# Keep the expected nodes and examples independent of the command's plan and receipts.
CASES = MappingProxyType(
    {
        "capacity-req-1": _Case("Last slot", "tests/test_counter.py::test_last_slot", (17, 16), 1),
        "capacity-scn-1": _Case("Room remains", "tests/test_counter.py::test_room_remains", (5, 2), 3),
        "capacity-scn-2": _Case("Exactly full", "tests/test_counter.py::test_exactly_full", (5, 5), 0),
        "capacity-scn-3": _Case("Over capacity", "tests/test_counter.py::test_over_capacity", (5, 6), 0),
        "capacity-scn-4": _Case("No capacity", "tests/test_counter.py::test_no_capacity", (0, 0), 0),
    }
)


def digest(data: bytes) -> str:
    """Compute an expected version without Earnest's own digest, which these tests check."""
    return "sha256:" + hashlib.sha256(data).hexdigest()


def _offline_lean(folder: Path, mode: str) -> Path:
    folder.mkdir()
    target = folder / "lean"
    source = _FIXTURE.read_text().replace('MODE = "unconfigured"', f"MODE = {mode!r}", 1)
    with os.fdopen(os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o700), "w", encoding="utf-8") as script:
        script.write(f"#!{sys.executable} -IS\n{source}")
    return target


def _real_lean() -> Path:
    path = shutil.which("lean")
    if os.environ.get("EARNEST_TEST_REAL_LEAN") != "1" or path is None:
        message = "The real counter exit requires EARNEST_TEST_REAL_LEAN=1 and Lean 4.19.0 on PATH"
        raise RuntimeError(message)
    return Path(path).absolute()


class Example:
    """Run separate attempts against the same copied inputs and compiler."""

    def __init__(self, tmp_path: Path, real: bool = False, mode: str = "ok") -> None:
        """Select the real compiler only for the explicit real exit scenario."""
        if not (_SOURCE / "prove.py").is_file():
            message = "missing counter command"
            raise RuntimeError(message)
        self._root = tmp_path
        self.project = shutil.copytree(
            _SOURCE,
            tmp_path / "examples/capacity-counter",
            ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", "*.olean"),
        )
        self.lean = _real_lean() if real else _offline_lean(tmp_path / "bin", mode)
        (tmp_path / "records").mkdir()

    def record(self, name: str) -> Path:
        return self._root / "records" / name

    def withhold(self) -> None:
        """Remove only the copied over-capacity binding. Keep its feature, spec and expected case."""
        path = self.project / "tests/test_counter.py"
        source = path.read_text()
        (case,) = (
            node
            for node in ast.parse(source).body
            if isinstance(node, ast.FunctionDef) and node.name == "test_over_capacity"
        )
        (tag,) = case.decorator_list
        assert isinstance(tag, ast.Call)
        assert isinstance(tag.func, ast.Name)
        assert tag.func.id == "scenario"
        assert case.end_lineno is not None
        lines = source.splitlines(keepends=True)
        del lines[tag.lineno - 1 : case.end_lineno]
        path.write_text("".join(lines))

    def run(
        self, name: str, *, candidate: Path | None = None, deadline: float | None = None
    ) -> tuple[int, dict[str, Any]]:
        """Require the command's report to agree with its saved receipt for every attempt."""
        folder = self.record(name)
        args = [sys.executable, "-B", str(self.project / "prove.py"), "run", str(folder)]
        if candidate is not None:
            args.extend(["--candidate", str(candidate.absolute())])
        if deadline is not None:
            args.extend(["--deadline", str(deadline)])
        done = subprocess.run(
            args,
            cwd=self._root,
            env={"PATH": str(self.lean.parent), "LANG": "C.UTF-8"},
            capture_output=True,
            text=True,
            timeout=135,
            check=False,
        )
        assert done.stdout, done.stderr
        receipt = json.loads(done.stdout)
        assert isinstance(receipt, dict)
        assert receipt == json.loads((folder / "result.json").read_bytes())
        return done.returncode, receipt
