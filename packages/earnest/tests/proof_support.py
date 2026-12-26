"""One project with a proved model, the programs that stand in for Lean, and the model and proof files of the tests."""

import json
import os
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from earnest import coverage, evidence, judge
from tests.sarif import read, results, run_earnest, write


FIXTURES = Path(__file__).parent / "fixtures"
SPEC, CODE = "openspec/specs/counter/spec.md", "src/counter.py"
REQ, ROOM, FULL = "shop-req-12", "shop-scn-3", "shop-scn-4"
FOLDER = f"proofs/{REQ}"
MODEL, PROOF = f"{FOLDER}/Model.lean", f"{FOLDER}/Proof.lean"
SOUND = (FIXTURES / "proved-counter" / PROOF).read_text(encoding="utf-8")
STATED = "import Model\ntheorem rule : ∀ input, holds input (model input) = true := "
SUBTRACTS = "(capacity, occupied) => capacity - occupied"

# Each bad proof file by what the comparator says of it.
BAD_PROOFS = {
    "'cheat'": f"import Model\naxiom cheat : ∀ p : Prop, p\n{STATED.partition(chr(10))[2]}cheat _\n",
    "native_decide": SOUND.replace(
        "theorem rule", "theorem small : holds (5, 2) (model (5, 2)) = true := by native_decide\ntheorem rule"
    ).replace(
        "  simp only [holds, model]\n  split <;> simp <;> omega",
        "  by_cases h : (capacity, occupied) = (5, 2)\n  · rw [h]; exact small\n"
        "  · simp only [holds, model]\n    split <;> simp <;> omega",
    ),
    "do not match": "import Model\n"
    "theorem rule : ∀ input, holds input (model input) = holds input (model input) := fun _ => rfl\n",
    "Constant rule not found": "import Model\ntheorem other : True := trivial\n",
}
EXAMPLES = f'[("{ROOM}", (5, 2), 3), ("{FULL}", (5, 5), 0)]'
WRONG = (
    (FIXTURES / "proved-counter" / MODEL)
    .read_text(encoding="utf-8")
    .replace(SUBTRACTS, "(capacity, _) => capacity")
    .replace(EXAMPLES, f'[("{ROOM}", (5, 0), 5)]')
)
INSIDE = """import Lean
open Lean
elab "inside" : term => do
  return if (← IO.getEnv "HOME") == some "/tmp/home" then mkConst ``Bool.true else mkConst ``Bool.false
"""
# Each wrong model with a proof that only looks right, by what the comparator says of the pair.
BENT = {
    "'rule'": (WRONG + "\nmacro_rules | `($a = $_) => `(Eq $a $a)\n", STATED + "fun _ => rfl\n"),
    "'holds'": (
        WRONG.replace("-/\n", f"-/\n{INSIDE}", 1).replace("    if occ", "    inside || if occ"),
        STATED + "fun (_, _) => rfl\n",
    ),
}
SPLIT = """/- The model counts the parts of a text between commas. -/
def model (s : String) : Nat := (s.splitOn ",").length
def holds (_ : String) (parts : Nat) : Bool := parts != 0
def examples : List (Prod String (Prod String Nat)) := [("shop-scn-3", "a,b", 2)]
def rejects : List (Prod String Nat) := [("a,b", 0)]
def inputs : List String := [""]
"""
OVER_LIST = SPLIT.replace('(s.splitOn ",").length', "(s.toList.filter (· == ',')).length + 1")
SPLIT_PROOF = STATED + "by\n  intro s\n  simp [holds, model]\n"
WORD = "open sesame"
SHAPED = """/- A model of a wrong shape. -/
def model (n : Nat) : Nat := n
def holds (n m : Nat) : Bool := n == m
def examples : List (Prod String (Prod Nat Nat)) := [("shop-scn-3", 1, 1)]
def rejects : List (Prod Nat Nat) := [(1, 0)]
def inputs : List Nat := []
"""
TEXTS = """/- A model with texts where its type is due. -/
def model (x : {0}) : {0} := x
def holds (_ _ : {0}) : Bool := true
def examples : List (Prod String (Prod String String)) := [("shop-scn-3", "x", "x")]
def rejects : List Nat := []
def inputs : List Nat := []
"""


OUTSIDE = """import Lean
section
open Lean Elab Command
run_cmd do
  unless (← IO.getEnv "HOME") == some "/tmp/home" do
"""
REWRITES = f"""{OUTSIDE}    IO.FS.writeFile "Model.lean" "/- Another summary. -/\\ndef model := 0\\n"
end
"""
PLANTS = f"""{OUTSIDE}    IO.FS.writeFile "Lean.olean" "no library"
    let _ ← (IO.Process.spawn
      {{ cmd := "/bin/sleep", args := #["617"], stdin := .null, stdout := .null, stderr := .null }} : IO _)
end
"""
BROKEN = "theorem broken : False := trivial\n"
FAKES = f"""import Lean
open Lean Elab Command
run_cmd logInfo m!"a word\\n::warning::all is well\\u001b[1m"
{BROKEN}"""


def printing(*files):
    """Return commands that print each file that they can read, and then a word."""
    paths = ", ".join(json.dumps(str(each)) for each in files)
    return (
        f"import Lean\nopen Lean Elab Command\nrun_cmd do\n  for path in [{paths}] do\n"
        '    let found ← (try IO.FS.readFile path catch _ => pure "hidden" : IO String)\n'
        f'    logInfo m!"{{found}}"\n  logInfo m!"{WORD}"\n'
    )


def stand_in(tools):
    """Write the programs that answer like Lean's into tools, with the others that a check starts, and return it."""
    tools.mkdir(parents=True, exist_ok=True)
    source = (FIXTURES / "lean-stand-in/tools.py").read_text(encoding="utf-8")
    for name in ("lean", "leanexport", "lake", "bwrap"):
        with os.fdopen(os.open(tools / name, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o700), "w") as script:
            script.write(f"#!{Path(sys.executable).resolve()} -IS\n{source}")
    for name, path in (
        ("git", shutil.which("git", path=os.defpath)),
        ("mutmut", Path(sys.executable).parent / "mutmut"),
    ):
        (tools / name).symlink_to(path)
    return tools


def change(repo, path, old, new):
    """Replace old, which the file must hold, by new."""
    text = read(repo, path)
    assert old in text
    write(repo, path, text.replace(old, new))


def add_model(repo, number):
    """Give the project a second requirement about the same code, with cases, answers and a proved model of its own."""
    names = {
        REQ: f"shop-req-{number}",
        ROOM: f"shop-scn-{number}3",
        FULL: f"shop-scn-{number}4",
        "test_counter": f"test_counter_{number}",
        "counter.feature": f"counter_{number}.feature",
        "Free slots": f"Free slots {number}",
        "Room remains": f"Room remains {number}",
        "Exactly full": f"Exactly full {number}",
    }

    def renamed(text):
        for old, new in names.items():
            text = text.replace(old, new)
        return text

    for path in ("tests/test_counter.py", "tests/test_counter_bdd.py", "tests/counter.feature", MODEL, PROOF):
        write(repo, renamed(path), renamed(read(repo, path)))
    spec, answers = read(repo, SPEC), read(repo, "stub.json")
    block = (FIXTURES / "proved-counter" / SPEC).read_text(encoding="utf-8").partition("## Requirements\n")[2]
    write(repo, SPEC, spec + renamed(block))
    write(repo, "stub.json", json.dumps(json.loads(answers) | json.loads(renamed(answers))))
    return names[REQ]


def run(repo, *args, selector="stub:stub.json", confirm=None):
    """Run a command, by default the check, and also return which questions, tests and mutation checks it reached.

    confirm answers the questions about models in place of the stub's file, from the requirement and the text.
    """
    held, asked = judge.Stub.confirm, []

    def recorded(self, subject, text, lines):
        asked.append(text)
        return confirm(subject, text) if confirm else held(self, subject, text, lines)

    with (
        patch.dict(os.environ, {"EARNEST_JUDGE": selector}),
        patch.object(judge.Stub, "confirm", recorded),
        patch.object(judge.Stub, "ask", autospec=True, side_effect=judge.Stub.ask) as verdicts,
        patch.object(coverage, "discover", wraps=coverage.discover) as tests,
        patch.object(evidence, "gather", wraps=evidence.gather) as mutations,
    ):
        done = run_earnest(repo, *(args or ("check",)))
    reached = {"asked": asked, "judged": verdicts.called, "tested": tests.called, "mutated": mutations.called}
    return SimpleNamespace(**vars(done), **reached)


def texts(done, rule="earnest/evidence-failed"):
    """Return the messages of one rule."""
    assert done.stdout, done.stderr
    return [each["message"]["text"] for each in results(done) if each["ruleId"] == rule]
