import json
import os
import subprocess
import sys
from contextlib import chdir, redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

import pytest

from earnest import cli, evidence


REQUIREMENTS = "openspec/specs/lockout/spec.md"


def refused(call, message):
    with pytest.raises(evidence.EvidenceError) as caught:
        call()
    assert str(caught.value) == message


def refuse_default(encoding, *_):
    """Stand for `io.text_encoding` under PYTHONWARNDEFAULTENCODING with warnings as errors."""
    if encoding is None:
        msg = "'encoding' argument not specified"
        raise EncodingWarning(msg)
    return encoding


def sarif_run(text):
    (run,) = json.loads(text)["runs"]
    return run


def located(result):
    location = result["locations"][0]["physicalLocation"]
    return location["artifactLocation"]["uri"], location["region"]["startLine"]


def rows(datatable):
    header, *body = datatable
    return [dict(zip(header, row, strict=True)) for row in body]


def run_earnest(repo, *args):
    out, err = StringIO(), StringIO()
    with chdir(repo), redirect_stdout(out), redirect_stderr(err):
        code = cli.main(list(args))
    return subprocess.CompletedProcess(["earnest", *args], code, out.getvalue(), err.getvalue())


def child_env(**extra):
    env = dict(os.environ, PYTHONPATH=str(Path(cli.__file__).parents[1]), **extra)
    if env.get("MUTANT_UNDER_TEST") == "stats":  # mutmut's list of the functions used cannot be kept in a child
        del env["MUTANT_UNDER_TEST"]
    return env


def run_earnest_apart(repo, *args):
    seed = "2" if os.environ.get("PYTHONHASHSEED") == "1" else "1"  # Python fixes the seed per process
    command = [sys.executable, "-c", "import sys; from earnest.cli import main; sys.exit(main())", *args]
    return subprocess.run(
        command, cwd=repo, env=child_env(PYTHONHASHSEED=seed), capture_output=True, text=True, check=False
    )


def write(repo, path, text):
    (repo / path).parent.mkdir(parents=True, exist_ok=True)
    (repo / path).write_text(text, encoding="utf-8")


def write_all(repo, files):
    for path, text in files.items():
        write(repo, path, text)
    return repo


def read(repo, path):
    return (repo / path).read_text(encoding="utf-8")


def record(repo):
    return json.loads(read(repo, ".earnest/assessment.json"))


def results(run):
    return sarif_run(run.stdout)["results"]
