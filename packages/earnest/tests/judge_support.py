"""Shared setup of the judge tests: a spec of two requirements, their code, and the stub model."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from earnest import adapters, judge, specs
from earnest.index import Id, Item, Line, Link, Override, Region, Source, build_index
from earnest.reporter import Record
from earnest.specs import Specs
from tests.sarif import write


SPEC = "openspec/specs/greet/spec.md"
STATEMENT = "The system SHALL greet a member who logs in."
REQS = f"""# greet Specification

## Purpose

Greet members.

## Requirements

### Requirement: Greet

`shop-req-1`

{STATEMENT}

#### Scenario: A member logs in

`shop-scn-1`

The member sees a greeting.

### Requirement: Prose

`shop-req-2`

Members get greeted.

#### Scenario: Members are greeted

`shop-scn-2`

The member sees a greeting.
"""
REQ_ID, PROSE_ID = Id("shop", "req", 1), Id("shop", "req", 2)
GREET_ITEM = Item(REQ_ID, SPEC, 9, None, STATEMENT, (), True)
PROSE_ITEM = Item(PROSE_ID, SPEC, 21, None, "Members get greeted.", (), False)
FIRST_OVERRIDE_LINE = 14  # the line below the statement in REQS


def code(path, tag, lines):
    return Source(path, (Line(1, f"# [{tag}]"),), code_lines=frozenset(range(2, lines + 1)), line_count=lines)


def measured(found, regions):
    """Supply the measured lines directly for unit tests that exercise the consumer of coverage."""
    links = tuple(Link("impl", r.target, r.path, r.first) for r in regions)
    return replace(found, links=(*found.links, *links), regions=(*found.regions, *regions))


def index(*extra, items=(GREET_ITEM, PROSE_ITEM)):
    found = build_index(Specs(items=items, project="shop"), [code("tests/a.py", "utest->shop-req-1", 4), *extra])
    return measured(found, [Region(REQ_ID, "src/a.py", 1, 5), Region(PROSE_ID, "src/b.py", 1, 3)])


LEVELS = {"shop-req-1": "traced", "shop-req-2": "traced"}


def answer(result="satisfied", file="src/a.py", line=3, reasoning="it does"):
    return {"result": result, "reasoning": reasoning, "location": {"file": file, "line": line}}


def write_code(root):
    for path, lines in (("src/a.py", 5), ("tests/a.py", 4), ("src/b.py", 3)):
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text("".join(f"line {number}\n" for number in range(1, lines + 1)))


def at(root, path="src/a.py", last=5):
    """Write the tagged files, unless they are there, and return the fingerprint of the region of path."""
    if not (root / path).exists():
        write_code(root)
    return judge.fingerprint(root, [Region(REQ_ID, path, 1, last)])


def one(result, rule):
    """Return the one finding of a rule in a judge run."""
    (found,) = [each for each in result.findings if each.rule == rule]
    return found


def ask(found, model, root, slot=None):
    if not (root / "src").exists():
        write_code(root)
    return judge.judge(found, LEVELS, model, root, Record(judge=slot or {"requirements": {}}))


def stub(tmp_path, data):
    path = tmp_path / "verdicts.json"
    path.write_text(json.dumps(data))
    return judge.load_model(f"stub:{path}")


def files_index(root, files, covered=None):
    """Write files under root, and return the index of the specs and the code that the tool reads from them."""
    for path, text in files.items():
        write(root, path, text)
    if covered is None:
        covered = [("src/a.py", 4, 5), ("src/b.py", 1, 2)]
    return measured(build_index(specs.read(root), adapters.scan(root)), [Region(REQ_ID, *span) for span in covered])


def over(kind, fingerprint, reason, number=FIRST_OVERRIDE_LINE):
    return Override(REQ_ID, kind, fingerprint, reason, SPEC, number)


def overridden(*written):
    """Return the index of the requirement with the overrides written under its statement."""
    return index(items=(replace(GREET_ITEM, overrides=written), PROSE_ITEM))


GREET_CODE = "def greet():\n    return 1\n"
OTHER = "def other():\n    return 2\n"
TAGGED = {
    SPEC: REQS,
    "src/a.py": f"import os\n\n\n{GREET_CODE}\n\n{OTHER}",
    "src/b.py": "x = 1\ny = 2\n",
    "src/c.py": "z = 3\n",
    "tests/a.py": "# [utest->shop-req-1]\nt = 1\n",
}


GREET = {"implemented": answer(), "tested": answer(file="tests/a.py")}


class Counting:
    """A model that counts the questions put to it, and answers the change question with `says`."""

    def __init__(self, model, says=False):
        """Wrap model, keeping its id."""
        self.id, self.model, self.says = model.id, model, says
        self.asked, self.questions, self.changes = [], [], []

    def ask(self, question):
        self.asked.append((question.subject, question.kind))
        self.questions.append(question)
        return self.model.ask(question)

    def change(self, subject, text):
        self.changes.append((subject, text))
        return self.says


def compared(old, new):
    """Return what `Counting.changes` holds after the change question about old and new."""
    return str(new.id), judge.change_text(old, new)


def first_model_id(tmp_path):
    return "stub:" + judge.digest((tmp_path / "verdicts.json").read_bytes())


def rules(result):
    return [each.rule for each in result.findings]


def cli_result(payload, **metadata):
    """Wrap a structured answer in the CLI's noninteractive success envelope."""
    return {"type": "result", "subtype": "success", "is_error": False, "structured_output": payload, **metadata}


# The fake reads only its own response script and synthetic stdin. Record the attempt before a simulated timeout.
_FAKE_CLAUDE = r"""
import json, os, sys, time
from pathlib import Path

root = Path(__file__).parent.parent
script = root / "script.json"
data = json.loads(script.read_text())
args = sys.argv[1:]
status = args[-2:] == ["auth", "status"]
cwd = Path.cwd()
with (root / "calls.jsonl").open("a") as log:
    print(json.dumps({
        "kind": "status" if status else "print",
        "argv": args, "stdin": sys.stdin.read(),
        "cwd": str(cwd), "empty": cwd.is_relative_to(root) and not any(cwd.iterdir()),
        "home": os.environ.get("HOME"), "config": os.environ.get("CLAUDE_CONFIG_DIR"),
        "env": dict(os.environ), "executable": sys.argv[0],
    }), file=log)
if data["stderr"]:
    print(data["stderr"], file=sys.stderr, flush=True)
if status:
    print(data["status"])
    sys.exit(data["status_code"])
time.sleep(data["delay"])
if not data["responses"]:
    sys.exit(97)
print(data["responses"][0])
if len(data["responses"]) > 1:
    data["responses"].pop(0)
    script.write_text(json.dumps(data))
sys.exit(data["code"])
"""
_LOGIN = {"loggedIn": True, "authMethod": "claude.ai"}


@dataclass
class FakeClaude:
    """Control the child processes without sharing a project directory or a login."""

    home: Path
    executable: Path
    sdk: Mock

    def configure(self, *responses, status=_LOGIN, status_code=0, code=0, delay=0, stderr=""):
        """Supply full envelopes or raw output. Repeat the last response without clearing the process log."""

        def encoded(data):
            return data if isinstance(data, str) else json.dumps(data)

        script = {
            "responses": [encoded(value) for value in responses],
            "status": encoded(status),
            "status_code": status_code,
            "code": code,
            "delay": delay,
            "stderr": stderr,
        }
        write(self.home.parent, "script.json", json.dumps(script))

    @property
    def calls(self):
        log = self.home.parent / "calls.jsonl"
        return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []


def fake_claude(tmp_path, monkeypatch):
    """Confine the real entry point to a new home, local test tools and one synthetic executable."""
    root = tmp_path / "offline-cli"
    home, tools, work = root / "home", root / "bin", root / "tmp"
    for folder in (home, tools, work):
        folder.mkdir(parents=True)
    interpreter = Path(sys.executable)
    executable = tools / "claude"
    with os.fdopen(os.open(executable, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o700), "w") as script:
        script.write(f"#!{interpreter.resolve()} -IS\n{_FAKE_CLAUDE}")
    git = shutil.which("git", path=os.defpath)
    if git:
        (tools / "git").symlink_to(git)
    (tools / "mutmut").symlink_to(interpreter.with_name("mutmut"))
    env = {"HOME": str(home), "PATH": str(tools), "TMPDIR": str(work), "LANG": "C.UTF-8"}
    monkeypatch.setattr(os, "environ", env)
    monkeypatch.setattr(tempfile, "tempdir", str(work))
    assert shutil.which("claude") == str(executable)

    # Popen(env=None) would still inherit the real OS environment. Never supply a missing judge environment.
    start = subprocess.Popen.__init__

    def guarded_start(process, args, **kwargs):
        program = Path(os.fsdecode(args[0]))
        if program.name == "claude":
            if program != executable or kwargs.get("executable") or (kwargs.get("env") or {}).get("PATH") != str(tools):
                msg = "the judge must use the offline executable and an explicit, closed search path"
                raise AssertionError(msg)
            status = list(args[-2:]) == ["auth", "status"]
            expected = subprocess.DEVNULL if status else subprocess.PIPE
            if kwargs.get("stdin") != expected:
                msg = "offline Claude Code needs closed status input and a dedicated prompt pipe"
                raise AssertionError(msg)
        elif kwargs.get("env") is None:
            kwargs["env"] = env.copy()
        start(process, args, **kwargs)

    monkeypatch.setattr(subprocess.Popen, "__init__", guarded_start)
    sdk = Mock(side_effect=RuntimeError("unexpected SDK call"))
    monkeypatch.setitem(sys.modules, "anthropic", SimpleNamespace(Anthropic=sdk, AnthropicError=RuntimeError))
    fake = FakeClaude(home, executable, sdk)
    fake.configure()
    return fake
