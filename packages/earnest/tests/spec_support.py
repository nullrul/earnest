"""What the tests of the spec reader share: a text read as a main spec, its findings, a fake `git` and the texts named."""

import os
import shutil

from earnest import specs
from tests.open_changes_support import delta
from tests.sarif import write
from tests.spec_text import SPEC


CHANGE = "revise"
ORDERS = delta(CHANGE)
SHALL = "The system SHALL work."
STEPS = "- **WHEN** a member acts\n- **THEN** the system answers"  # those of `spec_text.requirement`
CLOSE_FENCE = "close the code fence, or make it longer than a fence inside it: it hides the lines below it"


def read(root, text):
    """Write text as the main spec of root, and read the specs."""
    write(root, SPEC, text)
    return specs.read(root)


def problems(found):
    return [(p.rule, p.path, p.line, p.subject, p.fix) for p in found.problems]


def put_git(monkeypatch, folder, script):
    """Put a `git` that runs script first on the PATH, from the new folder.

    The script runs the real Git as `"$REAL"`, so that a fake can give a well-formed answer and still fail or be slow.
    """
    folder.mkdir()
    (folder / "git").write_text(f"#!/bin/sh\nREAL='{shutil.which('git')}'\n{script}\n")
    (folder / "git").chmod(0o755)
    monkeypatch.setenv("PATH", f"{folder}{os.pathsep}{os.defpath}")
