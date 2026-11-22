"""Find the AI-DLC fork checkout and run its tools against a built fixture, for the aidlc_fork gate."""

import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import pytest

from earnest.plan import Event, parse_audit
from tests.sarif import EARNEST, ISOLATED_GIT, RECORD, append_block


FORK_ENV = "EARNEST_AIDLC_FORK"
ENTRY = "core/tools/aidlc.ts"
CLONE_ID = "fixturecloneid01"  # the overlays pin aidlc/.aidlc-clone-id, so the fork's shard name ends in it
_COMPILE = """\
import { writeFileSync } from "node:fs";
const [fork, out] = process.argv.slice(2);
const { compileStageGraph } = await import(`${fork}/core/tools/aidlc-graph.ts`);
writeFileSync(out, compileStageGraph().json);
"""


@dataclass(frozen=True)
class Fork:
    """A fork checkout, the bun that runs it, and the stage graph compiled from it."""

    root: Path
    bun: Path
    graph: Path


def fork_checkout() -> tuple[Path, Path]:
    """Return the fork checkout and bun; fail the test, never skip it, when either is missing."""
    value = os.environ.get(FORK_ENV, "")
    if not value:
        pytest.fail(f"set {FORK_ENV} to the absolute path of a local AI-DLC fork checkout", pytrace=False)
    root = Path(value)
    if not root.is_absolute() or not (root / ENTRY).is_file():
        pytest.fail(f"{FORK_ENV}={value} is not an AI-DLC fork checkout: it has no {ENTRY}", pytrace=False)
    bun = shutil.which("bun")
    if bun is None:
        pytest.fail("bun is not on PATH, and the aidlc_fork gate runs the fork with Bun", pytrace=False)
    return root, Path(bun)


def fork_env(bun: Path, home: Path, **extra: str) -> dict[str, str]:
    """Return the only environment a fork call sees: no session, host setting or Git configuration leaks in."""
    git = Path(shutil.which("git") or "/usr/bin/git")  # a git that only Homebrew or Nix installs is found too
    path = os.pathsep.join([str(EARNEST.parent), str(bun.parent), str(git.parent), "/usr/bin", "/bin"])
    return {"HOME": str(home), "PATH": path, **ISOLATED_GIT, **extra}


def compile_graph(root: Path, bun: Path, out: Path) -> Fork:
    """Compile the fork's stage graph with the fork's own compileStageGraph into out, and return the Fork."""
    script, graph, home = out / "compile-graph.ts", out / "stage-graph.json", out / "home"
    script.write_text(_COMPILE)
    home.mkdir()
    done = subprocess.run(
        [str(bun), str(script), str(root), str(graph)],
        cwd=out,
        env=fork_env(bun, home),
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode != 0 or not graph.is_file():
        pytest.fail(f"the fork's stage graph did not compile: {done.stderr.strip()}", pytrace=False)
    return Fork(root, bun, graph)


def run_fork(repo: Path, fork: Fork, *args: str, direct: bool = False) -> subprocess.CompletedProcess[str]:
    """Run `bun <fork>/core/tools/aidlc.ts <args>` in repo, with a fresh empty HOME beside it.

    direct allows the gate-start and approve transitions.
    """
    home = tempfile.mkdtemp(dir=repo.parent)  # beside the repo, never in it, so its tree stays clean
    extra = {
        "AIDLC_PROJECT_DIR": str(repo),
        "AIDLC_RUNTIME_PROJECT_DIR": str(repo),  # else mutable writes land in <fork>/core
        "AIDLC_STAGE_GRAPH": str(fork.graph),
    }
    if direct:
        extra["AIDLC_ALLOW_DIRECT_STATE_TRANSITIONS"] = "1"
    return subprocess.run(
        [str(fork.bun), str(fork.root / ENTRY), *args],
        cwd=repo,
        env=fork_env(fork.bun, Path(home), **extra),
        capture_output=True,
        text=True,
        check=False,
    )


def fork_shard(repo: Path) -> Path:
    """Return the one audit shard the fork writes in the seeded intent, named by the pinned clone id."""
    shards = sorted((repo / RECORD / "audit").glob(f"*-{CLONE_ID}.md"))
    assert len(shards) == 1, shards
    return shards[0]


def human_turn(repo: Path) -> None:
    """Append the human's answer at the open gate: a HUMAN_TURN row after gate-start's rows."""
    stamp = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    append_block(repo, "HUMAN_TURN", stamp, shard=fork_shard(repo).relative_to(repo))


def gate_approvals(repo: Path) -> list[Event]:
    """Return the GATE_APPROVED rows of the fork's shard, read as Earnest reads every shard."""
    shard = fork_shard(repo)
    return [event for event in parse_audit(shard.read_text(), shard.name) if event.name == "GATE_APPROVED"]
