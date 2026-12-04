"""Integration: the OpenSpec CLI at the version in mise.toml finds the same requirements and scenarios as specs.py (C6)."""

import json
import os
import re
import shutil
import subprocess
from dataclasses import replace
from pathlib import Path, PurePosixPath

import pytest

from earnest import specs
from earnest.specs import Specs


REPO = Path(__file__).resolve().parents[4]
PINNED = re.search(r'"npm:@fission-ai/openspec" = "([^"]+)"', (REPO / "mise.toml").read_text(encoding="utf-8"))[1]
# A spec that tells OpenSpec's reader from a naive one: fences, a heading without "Requirement:", a closing run of
# hashes on a heading, lines that are no heading, a scenario with a fifth-level heading first, a fourth-level heading
# with no text below it, and a requirement with no scenario.
FENCED = """# a Specification

## Purpose

A.

## Requirements ##

### Plain heading

The system SHALL work.

###Foo

   ### Indented

```md
### Requirement: Fenced

#### Scenario: Fenced
```

#### Scenario: Seen

- **WHEN** a member acts

~~~
#### Scenario: Hidden
~~~

#### Scenario: Empty

#### Scenario: Deep

##### Sub

text under the sub-heading

### Requirement: Second ###

The system SHALL answer.

#### Scenario: Two ####

- **THEN** the system answers

### Requirement: Last

The system SHALL end.
"""


def binary() -> str:
    """Return the OpenSpec CLI at the pinned version: mise's, or the one on PATH where mise is not installed (CI)."""
    if shutil.which("mise"):
        asked = subprocess.run(["mise", "which", "openspec"], cwd=REPO, capture_output=True, text=True, check=False)
        found = asked.stdout.strip()
        if asked.returncode != 0 or not found:
            pytest.fail(f"mise has no openspec {PINNED}: run `mise install` in {REPO}\n{asked.stderr}")
    else:
        found = shutil.which("openspec") or ""
        if not found:
            pytest.fail(f"no OpenSpec CLI: install it with `npm install --global @fission-ai/openspec@{PINNED}`")
    version = subprocess.run([found, "--version"], capture_output=True, text=True, check=True).stdout.strip()
    assert version == PINNED, f"the OpenSpec CLI is {version}, and mise.toml pins {PINNED}"
    return found


def ask(root: Path, *args: str) -> dict:
    """Run the CLI in root, with no telemetry, and return its JSON answer."""
    env = {**os.environ, "OPENSPEC_TELEMETRY": "0", "DO_NOT_TRACK": "1", "NO_COLOR": "1"}
    done = subprocess.run([binary(), *args, "--json"], cwd=root, env=env, capture_output=True, text=True, check=True)
    return json.loads(done.stdout)


def cli_view(root: Path) -> dict[str, list[tuple[str, list[str]]]]:
    """Return each spec the CLI lists: its requirements in order, each with the names of its scenarios."""
    listed = ask(root, "list", "--specs")["specs"]
    shown = {spec["id"]: ask(root, "show", spec["id"], "--type", "spec") for spec in listed}
    return {
        spec_id: [
            (each["name"], [scenario["name"] for scenario in each["scenarios"]]) for each in found["requirements"]
        ]
        for spec_id, found in shown.items()
    }


def reader_view(found: Specs) -> dict[str, list[tuple[str, list[str]]]]:
    """Return each spec that specs.py read, in the form of `cli_view`."""
    view: dict[str, list[tuple[str, list[str]]]] = {}
    for block in found.blocks:
        spec_id = PurePosixPath(block.path).parent.relative_to("openspec/specs").as_posix()
        view.setdefault(spec_id, []).append((block.name, [scenario.name for scenario in block.scenarios]))
    return view


def test_the_cli_finds_the_requirements_and_scenarios_of_this_repositorys_main_specs():
    seen = cli_view(REPO)
    assert seen, "this repository has main specs to compare"
    assert reader_view(specs.read(REPO)) == seen


def test_the_cli_finds_the_requirements_and_scenarios_of_a_spec_with_fences_and_a_plain_heading(files_repo):
    root = files_repo({"openspec/specs/orders/spec.md": FENCED, "openspec/specs/billing/refunds/spec.md": FENCED})
    seen = cli_view(root)
    assert seen["orders"] == [("Plain heading", ["Seen", "Deep"]), ("Second", ["Two"]), ("Last", [])]
    assert reader_view(specs.read(root)) == seen


def test_the_cli_reads_crlf_line_ends_as_specs_py_does(files_repo):
    root = files_repo({"openspec/specs/orders/spec.md": FENCED.replace("\n", "\r\n")})
    seen = cli_view(root)
    assert seen["orders"][0] == ("Plain heading", ["Seen", "Deep"])
    assert reader_view(specs.read(root)) == seen


@pytest.mark.parametrize("name", ["broken-links", "seeded-change"])
def test_the_cli_finds_what_specs_py_finds_in_the_fixture_specs(fixture_repo, name):
    root = fixture_repo(name)
    assert reader_view(specs.read(root)) == cli_view(root)


def test_the_comparison_fails_when_the_reader_leaves_one_requirement_out(files_repo):
    root = files_repo({"openspec/specs/orders/spec.md": FENCED})
    found = specs.read(root)
    assert reader_view(found) == cli_view(root)
    assert reader_view(replace(found, blocks=found.blocks[1:])) != cli_view(root)
