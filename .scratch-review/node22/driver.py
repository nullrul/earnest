"""Run `earnest check --evidence` in the cwd, printing the output of any tool run that exits non-zero."""

import sys

from earnest import cli, impact

orig = impact._process


def wrapped(command, root, env):
    done = orig(command, root, env)
    if done is not None and done.returncode != 0:
        sys.stderr.write(
            f"--- {[str(c)[:60] for c in command]} exit {done.returncode}\n"
        )
        sys.stderr.write(done.stdout.decode(errors="replace")[-4000:] + "\n")
        sys.stderr.write(done.stderr.decode(errors="replace")[-4000:] + "\n")
    return done


impact._process = wrapped
sys.exit(cli.main(["check", "--evidence"]))
