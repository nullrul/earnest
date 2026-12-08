"""Run Earnest's evidence layer on a git copy of the ts-evidence fixture; print the verdict per requirement."""

import shutil
import subprocess
import sys
from pathlib import Path

from earnest import adapters, git, impact
from earnest.index import build_index

HERE = Path(__file__).resolve().parent
FIXTURE = HERE.parent / "packages" / "earnest" / "tests" / "fixtures" / "ts-evidence"
INSTALLED = "node" + "_modules"
LEVELS = {"req~cart-total~1": "judged", "req~free-shipping~1": "judged"}


def main(tag: str) -> None:
    repo = HERE / f"e2e-{tag}"
    if repo.exists():
        shutil.rmtree(repo)  # created by this script only
    shutil.copytree(
        FIXTURE,
        repo,
        ignore=shutil.ignore_patterns(INSTALLED, "reports", ".stryker-tmp"),
    )
    env = {
        "GIT_AUTHOR_NAME": "r",
        "GIT_AUTHOR_EMAIL": "r@x",
        "GIT_COMMITTER_NAME": "r",
        "GIT_COMMITTER_EMAIL": "r@x",
    }
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
    top = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
    )
    assert Path(top.stdout.strip()).resolve() == repo.resolve(), top.stdout
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(
        ["git", "commit", "-q", "-m", "x"],
        cwd=repo,
        check=True,
        env={**__import__("os").environ, **env},
    )
    (repo / INSTALLED).symlink_to(
        (FIXTURE / INSTALLED).resolve(), target_is_directory=True
    )
    index = build_index(adapters.scan(repo, git.work_tree_files(repo)))
    proof = impact.evidence(repo, index, LEVELS)
    print(
        "codes",
        sorted((m.line, m.key.partition("#")[0], m.code) for m in proof.mutants),
    )
    failed = impact.evidence_failed(repo, index, proof)
    print("evidence-failed", [(f.path, f.line, f.subject) for f in failed])
    print(
        "entries",
        {
            req: entry["result"]
            for req, entry in impact.entries(repo, index, LEVELS, proof, failed).items()
        },
    )


if __name__ == "__main__":
    main(sys.argv[1])
