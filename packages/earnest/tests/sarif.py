"""Helpers the tests share: SARIF runs, the earnest command, data tables, the requirements path and the record."""

import json
import subprocess
from contextlib import chdir, redirect_stderr, redirect_stdout
from io import StringIO

from earnest import cli


REQUIREMENTS = "openspec/specs/lockout/spec.md"


def sarif_run(text):
    """Return the one run of the SARIF log in text."""
    (run,) = json.loads(text)["runs"]
    return run


def located(result):
    """Return a result's file, as its percent-encoded uri, and its line."""
    location = result["locations"][0]["physicalLocation"]
    return location["artifactLocation"]["uri"], location["region"]["startLine"]


def rows(datatable):
    """Return a data table's rows as dicts keyed by its header."""
    header, *body = datatable
    return [dict(zip(header, row, strict=True)) for row in body]


def run_earnest(repo, *args):
    """Run `earnest` with args in repo and return what a finished process holds.

    The command runs in this process: Earnest's own check sees only the lines that run in the pytest process, of the
    copy that the tests import. A child process would run the installed package, and earn no requirement any code.
    """
    out, err = StringIO(), StringIO()
    with chdir(repo), redirect_stdout(out), redirect_stderr(err):
        try:
            code = cli.main([str(arg) for arg in args])
        except SystemExit as stop:  # argparse ends a bad command line this way
            code = stop.code
    return subprocess.CompletedProcess(["earnest", *args], code, out.getvalue(), err.getvalue())


def write(repo, path, text):
    """Write text to path under repo, making its directories."""
    (repo / path).parent.mkdir(parents=True, exist_ok=True)
    (repo / path).write_text(text, encoding="utf-8")


def read(repo, path):
    return (repo / path).read_text(encoding="utf-8")


def record(repo):
    return json.loads(read(repo, ".earnest/assessment.json"))


def results(run):
    return sarif_run(run.stdout)["results"]
