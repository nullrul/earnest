"""Run this repository's own lint in the repository, in copies of it and in small projects that borrow its Makefile."""

import shutil
import subprocess
import sys
from pathlib import Path

from earnest import specs
from earnest.specs import Block
from tests.sarif import child_env


# Found by a marker, not by depth: `earnest check` also runs these tests from mutmut's `mutants/` copy, one level down.
REPO = next(top for top in Path(__file__).resolve().parents if (top / "mise.toml").is_file())
# What Git ignores, and Git's own folder: a copy needs only the files that a checkout has.
_LEFT_OUT = (".git", ".venv", "node_modules", "worktrees", "mutants", "dist", "__pycache__", ".*_cache", ".coverage")
# The files that `make lint-specs` needs in a project other than this repository.
_LINT_FILES = ("Makefile", "scripts/lint-specs.sh", "packages/earnest/pyproject.toml", "packages/earnest/uv.lock")


def copy_repo(target: Path) -> Path:
    return Path(shutil.copytree(REPO, target, ignore=shutil.ignore_patterns(*_LEFT_OUT), symlinks=True))


def borrow_lint(root: Path) -> Path:
    """Give the project at root this repository's `make lint-specs`."""
    for path in _LINT_FILES:
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / path, root / path)
    return root


def lint_env() -> dict[str, str]:
    """Return the environment in which `uv run` uses the running tests' own packages and installs nothing.

    Its `earnest` is the copy that the tests import, not the one that the environment has installed.
    """
    outer = {name: value for name, value in child_env().items() if name not in {"MAKEFLAGS", "MAKELEVEL", "MFLAGS"}}
    return outer | {"UV_NO_SYNC": "1", "UV_OFFLINE": "1", "UV_PROJECT_ENVIRONMENT": sys.prefix}


def run(root: Path, *command: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, cwd=root, env=lint_env(), capture_output=True, text=True, check=False)


def make_lint(root: Path) -> subprocess.CompletedProcess[str]:
    return run(root, "make", "lint-specs")


def same_summary(summary: str, done: subprocess.CompletedProcess[str]) -> None:
    """Assert that make printed what the same lint printed in this process."""
    assert summary, "an empty summary would be part of any output"
    assert summary in done.stderr


def settled(root: Path) -> list[Block]:
    """Return the main requirements that no open change names, so that a fault in one is always linted."""
    changes = root / "openspec/changes"
    deltas = "".join(path.read_text(encoding="utf-8") for path in changes.glob("*/specs/**/spec.md"))
    return [
        block
        for block in specs.read(root).blocks
        if block.scenarios and f"`{block.id}`" not in deltas and f"`{block.scenarios[0].id}`" not in deltas
    ]


def swap(root: Path, path: str, old: str, new: str) -> int:
    """Replace the one line that is old by new, or drop it when new is empty, and return its number."""
    lines = (root / path).read_text(encoding="utf-8").splitlines()
    (at,) = [n for n, line in enumerate(lines) if line.strip() == old]
    lines[at : at + 1] = [new] if new else []
    (root / path).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return at + 1


def break_id(root: Path) -> str:
    """Give a settled requirement an ID with a leading zero, and return the `<file>:<line>:` of the ID."""
    block = settled(root)[0]
    broken = str(block.id).replace("-req-", "-req-0")
    return f"{block.path}:{swap(root, block.path, f'`{block.id}`', f'`{broken}`')}:"


def feature_of(root: Path, scenario: Block) -> str:
    """Return the path of the feature file that holds the scenario's tag."""
    features = (root / "packages/earnest/tests/features").glob("*.feature")
    (path,) = [p for p in features if f"@{scenario.id}\n" in p.read_text(encoding="utf-8")]
    return path.relative_to(root).as_posix()
