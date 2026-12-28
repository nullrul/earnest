# earnest

Requirements traceability and verification for LLM-written code: requirements in OpenSpec specs, traced to code and tests, judged for earnest implementation

## Getting Started

```bash
make install  # install all dependencies
make          # full build: install + build + lint + test
```

### Use Earnest in another OpenSpec project

Run `make package` in this checkout. From the other project's root, activate its Python 3.12+ test environment
and install the wheel from `packages/earnest/dist/` alongside pytest-bdd. Use the actual path to the wheel.

```bash
uv pip install /path/to/earnest-0.1.0-py3-none-any.whl 'pytest-bdd==8.1.0'
earnest --help
```

In the project's `openspec/config.yaml`, keep existing rules and create any missing guidance lists.
Put `apply` before `archive` so YAML sees the anchor first. Append the `&earnest` entry from
[this config](openspec/config.yaml) to `operations.apply.guidance` and `- *earnest` to `operations.archive.guidance`.
OpenSpec 2.2.0 shows these instructions to agents. It runs no Earnest command on its own.
Try the [offline preview](#preview-one-open-change) with your change name and verdicts.

## Usage

Run Earnest from the project root containing `openspec/`. In this checkout, use the commands below with
`/path/to/verdicts.json` replaced by the path to your [offline verdicts](.claude/skills/verify-earnest/features/judge.md#the-canned-file).

```bash
uv run --project packages/earnest earnest lint
EARNEST_JUDGE=stub:/path/to/verdicts.json uv run --project packages/earnest earnest check
```

Lint reads files without running tests or a judge. Check requires a [judge selector](#choosing-a-judge).

By default, both commands read every `spec.md` under `openspec/specs/`. Each requirement and scenario has an ID on the line under
its heading, such as `shop-req-12` for a requirement and `shop-scn-3` for a scenario. A requirement has a statement with
SHALL or MUST and at least one scenario. Give the requirement a tagged unit test (`utest`) by default.
Use `Needs: itest` for an integration test or `Needs: utest, itest` for both. Earnest finds implementation
lines from the individual tests that execute them.

A code fence that is never closed, or that only the end of a later fence closes, is an error, since it hides the lines
below it. A fence that opens on the line of a list marker is an error too, since OpenSpec does not see it: start it on a
line of its own. Indent each line of a fence at least as far as its opening marker, and its closing marker exactly as far.
Otherwise Markdown could end the fence early, and a heading, rename, removal or key line in it or in a later fence is an
error. A SHALL or MUST inside an HTML comment does not count, a `Needs:` line there is an error, and so is a
scenario whose steps are all in one. The judge does not read a comment, unless Markdown could show it, as in a code span.

### Link a scenario to an executable case

Suppose `shop-req-12` has the OpenSpec scenario `#### Scenario: New counter` with ID `shop-scn-3`.
In `tests/counter.feature`, put the same ID directly above a scenario with the same title.

```gherkin
Feature: Counters

  @shop-scn-3
  Scenario: New counter
    Then the initial value is one
```

For a Python project with `initial` in `counter.py`, put the tagged test in `tests/test_counter.py`.

```python
from counter import initial


# [utest->shop-req-12]
def test_initial():
    assert initial() == 1
```

A tag covers each test below it, down to the next tag or the end of the file. A test is a `def test…` function at the top
level of a Python file or directly in a top-level `class Test…`, and in TypeScript a `test`, `it`, `xtest`, `xit` or
`fit` call, or `.only`, `.skip` or `.todo` of `test` or `it`. Tags with nothing but comments and blank lines between
them cover the same tests. Put a test that needs no tag above the first one.

If you remove one of several unit tags, check which tests the remaining tags cover. A tag higher in the same file can
now cover more tests. If the requirement loses a linked test, lint withholds its old evidence. A fresh check can pass
with the remaining links, without a warning about the lost tag. The [coverage report](#find-code-that-no-test-runs)
still counts code that an untagged test runs.

Pytest collects other forms too: a test below `if` or `try` or in a nested class, a method of a `unittest.TestCase` class
of another name, an inherited or assigned test, or a name from `python_functions` or `python_classes`. Check binds none of
them to a tag. If pytest collects one below a tag, check stops with exit 1 and names it, also if it passes. Write it in
the plain form, or move it above the first tag or to a file without tags. In a file with tags, a test whose name appears
nowhere, such as one that `setattr`, the `parameterized` package or a star import adds, stops the check wherever it is. A
tagged test or class cannot be shared: if another file imports it or another class inherits it, pytest collects it again
under a name that no tag binds, and check stops. Share a helper function without a tag instead. A pytest-bdd test below a
tag that is in none of the plain forms must run and match a linked scenario by its ID. Every parameter of a tagged test must run,
so deselecting one with `-m` or `-k` stops the check. Lint runs no pytest, so it reports none of this.

Bind the feature to an executable test in `tests/test_counter_bdd.py`.

```python
from pytest_bdd import scenario, then
from counter import initial


@scenario("counter.feature", "New counter")
def test_new_counter():
    pass


@then("the initial value is one")
def check_initial():
    assert initial() == 1
```

Lint checks the one-to-one link using the direct tag and trimmed title. Equal titles alone cannot match.
Keep the tag on the case, even if the feature has tags too. A tag on a feature, rule or Examples table links nothing, so
a scenario ID of the project there is an `earnest/unread-tag` warning. For a missing tag, lint suggests a specific ID
only when the title has one matching spec scenario and no BDD case already claims that ID.

Check needs [pytest-bdd](https://pytest-bdd.readthedocs.io/en/8.1.0/#hooks) in the environment running
Earnest. This checkout includes it for development. Without the plugin or a working binding, a linked
case cannot supply evidence. In a Scenario Outline, make every Examples row distinguishable
by its rendered title or steps. Each row must pass and execute production code on its own. A missing,
skipped, failed or empty case blocks the entire check even if every other test passes.

Earnest reads feature files, in every language of Gherkin, with the parser that pytest-bdd uses. An
`earnest/unread-feature` error, from lint and check alike, means that the parser rejects the file, so none of its
scenarios count. Correct the line it names or the cause above it, such as a doc string that is never closed. If a test
binds the file, pytest cannot collect that test, and check stops with exit 2 and the error of pytest-bdd. The same error
at the heading of an outline means that Earnest cannot credit its cases, even if pytest-bdd runs some: it has no
Examples table, a table has no row, a `<name>` has no column, a column name is missing or repeated, a row has text after
its last `|`, or two rows render the same title and steps. A feature file for Jest follows the same rules. Earnest reads
four kinds of file that pytest-bdd refuses, and reports none of them for that: a file with a byte order mark, a file
with a byte that is not UTF-8, a file with `And`, `But` or `*` as the first step of a scenario or background, and an
empty file or one with only comments. A feature file with a NUL byte in its first 8000 bytes counts as binary: Earnest
reads nothing from it and gives an `earnest/unread-tag` warning at that line.

Keep test helpers separate from production files. Earnest excludes each binding, step and recognized
decorator source from production hits. Prefer `functools.wraps` for decorators. A plain closure can
also identify one captured callback. Indirection through globals or custom dispatch is outside this
check. Edits to the recorded sources invalidate saved detection credit.

### Check a package below the top folder

`earnest check` runs pytest and mutmut in the folder that holds `openspec/`. If the package and its pytest settings lie
below it, name that folder in `earnest.toml` beside `openspec/`, as [this repository does](earnest.toml):

```toml
[pytest]
folder = "packages/shop"
```

Both tools then start there and use its settings, and pytest's root folder is that folder. Reports keep the paths from the
top folder. The only other settings are those [of the mutation run](#set-the-pace-of-the-mutation-run). Nothing in the
file changes what counts as evidence, and a wrong file stops the check with exit 2 before any test runs. `earnest.toml` must be a file of its own, not a link.

Everything that pytest needs must lie in the named folder:

- Keep the pytest settings there. The check stops with exit 2 when pytest would take them from a folder above.
- One check runs pytest in one folder, so a linked test outside it counts as missing. If the settings make pytest collect
  a test from outside, the check stops with exit 2, because pytest can give that test the name of one inside.
- Code outside it is measured, but mutmut cannot change it. A requirement whose tests run such code stops the check with
  exit 2 before the judge is asked.

Earnest leaves out `mutants/` at the top and in the named folder, where your own mutmut runs keep their results. During mutation the tests run in a copy one folder deeper, `mutants/`, which holds only the named folder.

The check measures a temporary copy. An editable install still points to the original, whose lines never count, so
let pytest find the copy, for example with `pythonpath = ["src"]` or with `PYTHONPATH`.

Keep test data in ordinary files inside the project, such as `tests/data/expected.json`. A link to an outside file
cannot supply that file to the copy. A link to an outside input such as `expected.json` stops the check. A link to an
outside log such as `app.log` is left out of the copy.

Keep the data stable until the check ends. Earnest can miss changes to logs, generated reports and private files even
when a test reads them. If a test needs a log, it can create one in a temporary folder from a text fixture.
After editing test data, run `earnest check` again. Lint alone cannot confirm the new test result.

`PYTHONPATH` works for both tools. Relative entries resolve against the top folder, where you run the check. An entry
that names a part of the project points into the copy instead, and during mutation into the tree that mutmut changes.
Other entries stay as they are, as do folders that the copy leaves out, such as a virtual environment. Both runs see your
other `PYTHON*` variables.

mutmut names each mutant by its file's path from the test folder, less a leading `src/`. So import each module under that
name: keep the packages at the top of the test folder or under `src/`. With another source folder, such as `lib/`, the
check stops with exit 2.

### Know the limit of pytest hooks

Earnest credits a test with the project code that its body, fixtures and BDD steps run. A pytest hook that your project
defines, for example in `conftest.py`, could add hits to a test that checks nothing, or fail under a mutation in its place.
So the check stops with exit 2 before the judge when the project defines a hook that runs outside session start and
collection, and names the hook and its file. That includes `pytest_runtest_*`, `pytest_pyfunc_call`, `pytest_fixture_setup`,
the `pytest_bdd_*` step and scenario hooks, `pytest_addoption`, `pytest_sessionfinish` and `pytest_terminal_summary`.

- Move setup, cleanup and assertions into a fixture, also a session-wide one, or into the test.
- Read an environment variable instead of adding an option.
- Run async tests with an installed plugin such as pytest-asyncio, or with `asyncio.run` in the test.

The check allows the hooks of session start and collection, such as `pytest_configure`, `pytest_collection_modifyitems`
and `pytest_generate_tests`. They cannot detect a mutation by ending the run. Pytest must report a failed setup, call
or teardown for a linked test. If a run of one requirement's tests exits 1 with no such report, Earnest exits 2 and names
the mutant. This can happen when a hook calls `pytest.exit(returncode=1)`, raises `pytest.UsageError` or sets
`session.shouldfail`, when a `config.add_cleanup` callback, `conftest.py` or the collection fails under the mutation,
or when the tested code calls `os._exit(1)`. Check that code in a fixture or a test instead.

This can also happen if a warning becomes an error after the last test or if the thread method of `pytest-timeout`
ends the process with exit 1 before pytest reports a failed test phase. Check your warning and timeout settings.

A mutation run is not the full run of your tests: it starts only the tests that reach the changed function, the fastest
first. It runs all of them on a mutant at once, up to the first failure. A mutant that all of them miss has survived, also
when a test would catch it apart from the others. Else the test that failed runs on the mutant alone. If it does not catch
the mutant alone, or no test reported a failure, the tests of one requirement after the other run. Only a test alone, or
the tests of one requirement, can catch a mutant.

For these runs Earnest tries all mutants with the same tests one after another. Right before the first and right after the
last of them it runs exactly these tests in this order on the unchanged Python code, and twice after a single mutant, to
notice a test that fails every second time. If one of them fails, the check stops with exit 2 and names it, because it
could fail for every mutant, whatever it checks. A test that runs alone does not stop the check: if it fails there before
or after its mutants, nothing of it counts and the tests of each requirement run instead. The run of all tests has no run
on the unchanged code after it, so what it leaves behind can make a later one fail, and the check stops with exit 2. Let
each test pass alone and in any order, set up what it needs in a fixture, and clean up in the fixture's teardown, so that
a failed test leaves nothing behind.

A failure that has nothing to do with the mutant can still count as a detection when:

- it comes from time or chance
- the test fails for as many runs in a row as its set of tests has mutants in one worker, and then recovers
- a real detection leaves something that fails later mutants and is gone before the last run on the unchanged code
- it comes from something that [workers share](#set-the-pace-of-the-mutation-run) outside their copies of the project

Jest cases also have to pass [on their own first](#check-typescript-with-jest), but they have no second unchanged run: a
detection that leaves something outside the project copy can fail later changes, which then count as detected.

Each run gets a private folder for pytest's temporary files, such as `tmp_path`. So another pytest run on the same
machine, or what it left behind, cannot end one of these runs. Earnest then tries to delete the folder. A deletion that
fails does not stop the check, and what is left stays on the disk. A project that names its own `--basetemp` or sets
`PYTEST_DEBUG_TEMPROOT` itself gets no private folder for `tmp_path`: pytest then uses the folder that the project names.

Hooks of packages in `site-packages` are trusted, also when a standard library decorator wraps them. That includes a
non-editable install of your project's own plugin. An editable install counts as your project.

Earnest does not see a project that patches pytest, replaces a collected test's function or outcome from an allowed hook,
returns its own item class from one, defines a hook only during mutation, or passes its own callback to an installed
plugin. A background thread that an allowed hook starts can earn coverage hits for a test that runs meanwhile. An autouse
fixture counts for every test that it runs in.

### Know the limit of mutation checks

A mutation check only says something about code that gets mutated. Earnest reports what it can tell was left out:

| What the measured code holds | Result |
| --- | --- |
| A `# pragma: no mutate` comment, in any form, that hides a mutant | An `earnest/evidence-failed` error at each hidden line, exit 1. Remove the pragma and add tests, or [mark a truly equivalent mutant](#mark-an-equivalent-mutant). |
| A `# pragma: no cover` comment over code that the tests run and that holds a mutant | An `earnest/evidence-failed` error at each such line, exit 1. Move the pragma to lines that no test runs, or remove it and add tests or [mark a truly equivalent mutant](#mark-an-equivalent-mutant). |
| A decorated function with code that mutmut would change without the decorator | An `earnest/unmutated` warning. The requirement stays judged, never evidenced, and the exit code does not change. |
| Nothing at all to mutate, in Python and TypeScript together | An `earnest/evidence-failed` error, exit 1: nothing shows that the tests check anything. It names the decorated functions when they are why. Run code that mutation testing can change, or [mark the code](#mark-code-that-nothing-can-mutate). |

mutmut 3.8 skips every decorated function, with the functions nested in it, except one whose only decorator is
`staticmethod` or `classmethod`. A pragma that hides nothing is no finding, and neither is a `no cover` pragma over code
that no test runs. To find the code to mutate, Earnest excludes nothing: it also measures what coverage excludes by
default, under `no cover`, in a `...` body or in an `if TYPE_CHECKING:` block, so a surviving mutant there is an error
too. Only the [uncovered-code report](#find-code-that-no-test-runs) honours those exclusions. A check with a failing test
runs no mutation and reports none of this.

Other code that mutmut or Earnest does not change raises no finding of its own, as long as the requirement has some other
mutant. Its requirement can then be evidenced although no test checks that code:

- Functions and classes defined under a module-level `if`, `try` or other block, and the methods of a nested class.
- Module-level and class-level statements, and `__new__`, `__getattribute__` and `__setattr__`.
- Calls to `len` and `isinstance` with their arguments, type annotations, and default values that are not a name, a number
  or a string.
- TypeScript without the [operators Earnest changes](#check-typescript-with-jest).

One gap is open in supervised completion: it does not block on `earnest/unmutated` for a decorated function, so a
requirement with another killed mutant completes although `earnest check` does not count it as evidenced.

### See which tests catch a mutant

A mutant on the lines that a requirement's tests ran is caught when a linked test of any requirement fails under it. A
linked test is a tagged test or a matched BDD case. No other test counts. So code that many requirements run needs one
exact test, not one for each requirement:

| Result | What happens |
| --- | --- |
| No linked test catches a mutant | An `earnest/evidence-failed` error for each requirement whose tests run its line, exit 1. |
| Only the tests of other requirements catch the mutants of a requirement | An `earnest/evidence-failed` error for that requirement, exit 1: nothing shows that its own tests check anything. |
| Every mutant is caught, at least one by the requirement's own tests | The requirement can be evidenced. A catch in Python or TypeScript is enough. |

A catch can come from any linked test. So `earnest lint` withholds the saved evidence of every requirement after a change
to a linked test of any of them, also one that you add or remove, until the next `earnest check`.

To list the uncaught mutants of one Python file while you write tests, run the script below at the project root. It asks no
judge, saves nothing and is no evidence. In another project, put the path of your Earnest checkout before both paths.

```bash
uv run --project packages/earnest python scripts/uncaught.py <file>
```

### Set the pace of the mutation run

Mutation testing is the slow part of `earnest check`: every mutant that survives reruns all linked tests that reach it.
One run covers the Python code of all requirements, and tries only the mutants on lines that their tests ran. A
requirement with 20 survivors has failed, so a mutant that only such requirements hold is not tried. The error says how
many were left out. A [marked mutant](#mark-an-equivalent-mutant) does not count toward the 20 and is always tried. A
requirement with a mutant left out always fails, whatever the judge says about its survivors.

To see every survivor, for example before you write the missing tests, run:

```bash
earnest check --all-mutants
```

The option follows the same rules, so it never turns a failure into a pass. A check that stopped early can still
exit 2 with it, when one of the remaining mutants gives no clear result.

Two settings in `earnest.toml` change how fast and how long Python mutants are tried:

```toml
[mutation]
workers = 4  # processes that share the mutants, 1 if not set
time_limit = 7200  # seconds for each requirement whose tests run Python code, all in one sum, 14400 (4 hours) if not set
```

Each of several workers has its own copy of the project and its own temporary folder (`TMPDIR`), so tests that write files
there do not meet. Earnest cannot separate anything else that tests share: network ports, databases, services and
fixed absolute paths such as `/tmp/shop.db`. Keep one worker if your tests use those. Otherwise a mutant can count as
detected because two workers disturbed each other, and a requirement can pass that would fail with one: the runs on the
unchanged code see only what is there at that moment. Each worker also runs the tests without a mutation, all of them
twice at the start and then [each set of tests](#know-the-limit-of-pytest-hooks) twice more each time its turn comes, or
three times if there is only one mutant for it. So more workers help only when there are many mutants or slow tests. When
mutants are left out, the number of workers can change which survivors are shown, and whether a mutant without a clear
result is reached (exit 2 instead of 1). It never makes a pass.

A check stops with exit 2 and saves nothing when a worker finishes neither a test nor a mutant for 15 minutes, or when the
whole run takes longer than `time_limit` times the number of requirements whose tests run Python code. Neither is ever a pass.

The first pytest run of a check, before any mutant, stops in the same way when it finishes no test phase (the setup, call
or teardown of a case) for 15 minutes, or when it takes more than 4 hours in total. No setting changes these two limits.
Every other run of a tool has 15 minutes in total, and so does each run of [Jest](#check-typescript-with-jest), whose
changes these settings do not touch.

### Mark an equivalent mutant

Some mutants behave exactly like the original code, so no test can kill them. The error of a surviving mutant shows what
it changes and prints the line that marks it:

```text
src/shop/limit.py:2: error earnest/evidence-failed: ... x_limit__mutmut_1 turns `if n > 10:` into `if n >= 10:`: ...
`**Equivalent**: shop-req-1 at 91c17f915f4edba668fb81b918cbce12, <reason>`
```

A `# pragma: no mutate` or `# pragma: no cover` comment is no substitute: a mutant that it hides in measured code is an
error. First look for a test that tells the two apart. If none can exist, copy the line into the requirement's text,
above its first scenario, and replace `<reason>` with yours. It needs at least one letter or digit:

```text
**Equivalent**: shop-req-1 at 91c17f915f4edba668fb81b918cbce12, at exactly 10 both branches return 10
```

The bold key keeps the line out of the 500 characters that `openspec validate --strict` allows a requirement's text. The
plain `Equivalent:` works too. An override can likewise start with `Override:` or `**Override**:`.

The next `earnest check` asks the judge one question for this mark: are the two versions functionally equivalent? The
judge sees the whole file and both versions, but not your reason. Only the answer `equivalent` stops the mutant from
counting, and then for every requirement whose tests run that code. So a change in shared code needs one line, in the
text of any requirement, although the error of each requirement prints one.

| What happened | Result |
| --- | --- |
| The judge confirms the mark | An `earnest/equivalent` note at the mark gives the change, your reason, the judge and its reasoning. The summary ends with `equivalent: 1`. A change that several requirements mark has one note, at the first mark, with every reason. |
| The judge rejects it, fails or gives a malformed answer | The mutant still counts, the check exits 1 and the error says why. Earnest does not retry. After a failed Claude Code request it asks no further equivalence question in that run. |
| Different changes among the survivors of all requirements share the fingerprint | All still count, the judge is not asked and the error says why. One mark covers survivors with the identical change. |
| No surviving mutant of any requirement has the fingerprint | An `earnest/equivalent-drift` warning at the mark. The code changed, or a test now kills the mutant. |

- One line marks one mutant. It names the requirement whose text holds it, and counts for every requirement that measures
  the mutant. There are no wildcards, and no setting turns this off or on. A line inside an HTML comment marks nothing, and
  an `Override:` line there overrides nothing.
- A mark or override that a reader might not see is an error. Anywhere above it in the file, even in a code fence, write
  each comment on a line of its own, and `<` before a letter, `/`, `!` or `?` only in a code span that closes on the same
  line. If a `[` stands in the lines directly above it, put a blank line between them.
- The fingerprint covers the path, the function with its name, the changed line's place in it and the mutated function.
  Any edit to the function voids the mark. Moving the function within its file does not. In TypeScript the whole file
  takes the function's place, so any edit to the file voids the mark.
- The answer is saved in the assessment for the same judge and the same file text. An edit elsewhere in the file, or
  another `EARNEST_JUDGE`, asks again. [A rejection is final](#a-rejection-is-final) for its judge and question.
- `earnest lint` asks nobody. It shows the note and keeps the evidenced level only while a mark, the saved answer, the
  file and Earnest's own question are unchanged and the same judge gave the requirement's verdicts.
- A default value in a `def` line counts for every requirement whose tests load the module, even if they never call the
  function. Test the default, move the function to a module that those tests do not load, or mark the mutant.
- A requirement still needs one mutation that its own tests detect to be evidenced. Marks alone leave it judged.

The judge can be wrong. It can miss the input that tells both versions apart, or misjudge code in other files, which it does
not see. Earnest also cannot tell who wrote a mark. Review each `**Equivalent**:` line like any other change to the specs.

### Mark code that nothing can mutate

Some code has nothing for mutation testing to change, such as a function that only returns its argument. The error says so
and prints the line that marks it:

```text
src/shop/same.py:1: error earnest/evidence-failed: ... mutation testing can check nothing in the requirement's measured code, ...
`**Unmutable**: shop-req-1 at 3f9a1c07be42, <reason>`
```

First look for a test that runs code mutation testing can change. If none can exist, a person copies the line into the
requirement's text, above its first scenario, and replaces `<reason>`. The next `earnest check` asks the judge one question:
would the requirement's tagged tests fail if this code behaved wrongly? The judge sees the statement and scenario steps, the
measured code and the tagged tests, but not your reason. Only `satisfied` with a citation in those tests clears the error.

| What happened | Result |
| --- | --- |
| The judge confirms the mark | No error. An `earnest/unmutable` note at the mark gives your reason, the judge, its citation and reasoning. The summary ends with `unmutable: 1`. The requirement stays judged, never evidenced. A supervised attempt does not wait for a mutation result for it. |
| The judge rejects it, fails or gives a malformed answer | The error stays, the check exits 1 and the error says why. Earnest does not retry. After a failed Claude Code request it asks no further question about a mark in that run. |
| No error of this kind has the line's fingerprint | An `earnest/unmutable-drift` warning at the mark. The code changed, or mutation testing now finds code to change or another error there. |

- The fingerprint covers the requirement's measured code, and an override of `implemented` names the same one. Any change
  to that code voids the mark.
- The mark clears only this error. A `# pragma: no mutate` or `# pragma: no cover` comment that hides a mutant, a surviving
  mutant and a failing test still fail the check.
- The line follows the rules of an `**Equivalent**:` line: the bold is optional, it needs a reason, and one that a reader
  might not see is an error.
- Keep the reason on the mark's own line. Text on a following line belongs to the requirement's statement, which the judge
  reads, and editing it asks the question again.
- The answer is saved in the assessment for the same judge and the same statement, scenario steps, code and tests. Code or
  tests that only move to other lines ask nothing again, except that a confirmation is asked again once its cited line is no
  longer in a tagged test. Rewording the reason asks nothing again. [A rejection is final](#a-rejection-is-final) for its
  judge and question.

The judge can be wrong, and it sees only the tagged tests, not their helpers. So editing a test helper does not void a mark:
a confirmation stays even when the helper no longer checks anything. Review each `**Unmutable**:` line like any other change
to the specs.

### A rejection is final

Once a check has saved a judge's rejection of an `**Equivalent**:` or `**Unmutable**:` mark, or of a
[model](#prove-a-rule-about-a-model), Earnest never asks that judge the same question again, and no confirmation of it
counts. You can remove the mark or its requirement and restore it, move
the mark, edit the file and go back, or use another judge in between. The assessment keeps every rejection, by judge and
question, under `rejections` in its `judge` part, and nothing removes one. An edit that changes the question, or another
`EARNEST_JUDGE`, can still win a confirmation. A failed or malformed answer is no rejection.

A rejection can still be lost or have no effect in these cases:

- The check ends with exit 2 or is interrupted after the judge answered. It leaves the assessment as it was, so the next
  check asks again.
- A supervised worker runs its own `earnest check`. The supervisor puts the assessment back and stops the attempt, so the
  next check asks again.
- Main and each open change have separate histories. A rejection in a preview does not stop the question in main, nor the
  other way round.
- Two checks of one scope overlap. One can still pass on a confirmation while the other saves a rejection of the same
  question. Every later check and lint refuse that confirmation.
- The assessment is a file in Git. A rejection saved on one branch is unknown on another. If you resolve a merge conflict
  by taking one side, the rejections that only the other side holds are lost.
- A release of Earnest changes the question's prompt or answer schema. Every question is then new and can be asked.
- Someone edits, deletes or restores an older `.earnest/assessment.json`. Review changes to it like changes to the specs.

### Check TypeScript with Jest

Earnest measures each Jest test on its own, as it does with pytest. The project supplies the tools in its root
`node_modules`: Node, Jest 30 (`jest`, `jest-circus`, `jest-environment-node`, `babel-jest`) and Babel 7
(`@babel/core`, `@babel/parser`, `@babel/preset-typescript`, `@babel/plugin-transform-modules-commonjs`).
Earnest installs nothing. Lint reads the files and never starts Node.

Tag a direct `test` or `it` call in a `.ts`, `.tsx`, `.mts` or `.cts` file. For `shop-req-12` with the scenario
`shop-scn-3` at line 4 of `tests/sign.feature`, bind the feature with the global `earnestScenario` that Earnest supplies.

```ts
import { sign } from "../src/sign";

// [utest->shop-req-12]
test("labels a negative number", () => {
  expect(sign(-1)).toBe("negative");
});

earnestScenario("tests/sign.feature", "shop-scn-3", 4, [
  ["a negative number is labelled", () => expect(sign(-1)).toBe("negative")],
]);
```

The third argument is the line of the `Scenario:` heading, or of the row in an Examples table. List every step with its
rendered text, including Background steps. Earnest awaits each callback in order. A step you leave out keeps the scenario unmet.

Run the same command as for Python, from the project's top folder. Use Earnest's checkout as it is, or install the
package from there to have `earnest` on your path. In both cases Earnest uses the `node_modules` of the folder it runs in.

```bash
EARNEST_JUDGE=stub:/path/to/verdicts.json uv run --project /path/to/earnest/packages/earnest earnest check

uv tool install /path/to/earnest/packages/earnest
EARNEST_JUDGE=stub:/path/to/verdicts.json earnest check
```

Only original lines that a test body runs count as its hits. Imports, hooks, setup and helpers do not.
Put helpers under `test`, `tests`, `__tests__` or `__mocks__`. Earnest then runs the requirement's own cases without the
other tests, and again for each executed operator (`+` and `-`, comparisons, equality) with that operator changed. An
assertion must fail in a case that ran the changed operator. A change that passes is an error at its line. A timeout or
another kind of error makes the check exit 2.

An assertion is a failed `expect`, snapshot or `node:assert` in a test file or a helper under one of those folders. One
that any other code throws is a runtime error, so test it with `expect(() => ...).toThrow()`. Passing a matcher straight into
production code counts as a production assertion; wrap it in an arrow function, as in `(value) => expect(value).toBe(2)`.

| Message or result | What to do |
| --- | --- |
| A line holds a branch that the tests run and one that they do not (exit 2) | Cover both branches or put them on separate lines, also for `&&`, `\|\|`, `??` and `if (x) return y;`. |
| A tagged `it.each`, `.concurrent` or `.failing`, or a tagged call that a loop registers twice or more (exit 2) | Write each required case as its own `test` or `it` call. |
| A test below a tag that is registered through another name, such as `const check = test.skip`, or a helper (exit 2) | Call `test` or `it` there. Move a test that needs no tag above the first tag or to a file without tags. |
| A tagged `test.skip`, `xit` or `xtest` (exit 1) | A skipped case is not a pass. Enable or remove it. |
| The tests of a requirement pass only together with other tests (exit 2) | Let each case set up what it needs. |
| A test ran again after `jest.retryTimes`, or work of one test's body runs in the next one (exit 2) | Remove the retry, or await the work. |
| Node or a package is missing or has another major version (exit 2) | Install it in the project's root `node_modules`. |
| A test file did not run (exit 2) | Fix the named error. Tests run serially in Jest's Node environment. |

Tags are read from comments only. In a code file, an `earnest/unread-tag` warning, from lint and check alike, points at
a tag that Earnest finds outside every comment it reads, since it reads TypeScript without a full parser and can take a
comment for something else. If the tag is in a comment, rewrite the code before it, such as a regular expression with a
backtick or a statement without `;`. A template that holds TypeScript for a test can cause the warning too: split the
tag there, as in `` `[utest${""}->shop-req-12]` ``. A tag in an ordinary string that closes on its line never warns.

In Python the same warning means that the file cannot be split into tokens, so every tag below the error is lost. Close
the string or correct the indentation that breaks it. A file without such an error never causes the warning.

Earnest takes a direct `fit` call for Jest's focused test, except inside another test or in a file that imports a `fit` of
its own or declares one without `declare`. It does not see a parameter named `fit`, or one after the first in `const a = 1, fit = 2`: rename
it.

Earnest ignores the project's Jest and Babel settings, so JSX, decorators, path aliases, a DOM environment and setup files
are unsupported. Babel removes types without checking them. Keep running `tsc` yourself.

Know these limits:

- Every `*.test.ts` and `*.spec.ts` file and every TypeScript file under `__tests__` runs, tagged or not. A Playwright or
  other file that is not for Jest, a `@jest-environment` docblock or a `test.concurrent` stops the check, also without a tag.
- Lint notices edits to the code, to the tagged tests, and to the feature bindings with their TypeScript helpers. An edit
  to a helper, to imported test data, to a snapshot file or to an import path that only a tagged test uses keeps the
  requirement evidenced until the next check. The same holds for pytest.
- A change that makes a loop endless runs until the time limit of 15 minutes and then stops the check.
- Work that a hook starts and does not await counts for the test whose body runs at that moment. Earnest cannot tell it
  from a server that a hook started and the body calls. Await such work in the hook.
- Jest's stack does not tell that a test only awaits. An assertion with no frame where it is thrown, as in a production
  `promise.then(assert.ok)`, counts as the test's own when the test awaits it, and so does a production
  `return assert.rejects(...)`.

### Prove a rule about a model

A requirement can hold a small model in Lean and a proof about it. Lean then checks the rule for every input of the
model. The proof says nothing about your code. In this release Earnest cannot compare the code with a model, so a
requirement with a proof folder always fails `earnest check`, also with a sound proof and strong tests.

Put two files into `proofs/<requirement ID>/` in the folder where pytest runs. `Model.lean` starts with its summary in
plain words, in a `/- ... -/` comment, and defines five names:

```lean
/-
Given the capacity and the number of occupied slots, the model gives the free slots.
It gives zero when the counter is full or over capacity.
-/
def model : Nat × Nat → Nat
  | (capacity, occupied) => capacity - occupied

def holds : Nat × Nat → Nat → Bool
  | (capacity, occupied), free =>
    if occupied ≥ capacity then free == 0 else free + occupied == capacity

def examples : List (String × (Nat × Nat) × Nat) :=
  [("shop-scn-3", (5, 2), 3), ("shop-scn-4", (5, 5), 0)]
def rejects : List ((Nat × Nat) × Nat) := [((5, 2), 0), ((5, 5), 1)]
def inputs : List (Nat × Nat) := [(5, 6), (0, 0)]
```

`holds` says which outputs are right for an input. Each example names a scenario of the requirement and states its input
and result. Each reject is an input with a wrong output, which `holds` must refuse. Write every value of `examples`,
`rejects` and `inputs` out: a computed one is refused. Types are `Nat`, `Int`, `Bool`, `String`, `List`, `Option` and
tuples. `Proof.lean` starts with `import Model` and proves the rule under the name `rule`:

```lean
import Model
theorem rule : ∀ input, holds input (model input) = true := by
  intro (capacity, occupied)
  simp only [holds, model]
  split <;> simp <;> omega
```

`earnest lint` reports an incomplete folder and a folder under an unknown ID. It does not need Lean. `earnest check`
then does this for each model, before any test:

1. Lean's kernel computes the model's answers from its definition, never from compiled code, and compares them with the
   examples and rejects.
2. Lean's comparator judges `Proof.lean` in its sandbox against a rule that Earnest builds itself. A skipped step, an
   added assumption or another rule fails.

After the verdicts, the [judge](#choosing-a-judge) is asked whether the model states the requirement. It sees the
requirement, the model file and the answers, and never your code, tests or proof. A refusal fails the requirement, and a
[rejection is final](#a-rejection-is-final). A changed model, scenario or summary is a new question.

The report then holds an `earnest/proof` note: Lean proved the rule for every input of the model, and whether the judge
confirmed the model. It repeats your summary as your words. It never says that the code is proved. A scenario without an
example gets an `earnest/unproved` warning.

#### What a check with a model needs

- Linux, and a user without administrator rights. As root, and on macOS, the check ends with exit 2.
- [Lean 4.37.0](https://github.com/leanprover/lean4/releases/tag/v4.37.0) with its comparator, `git` and `bwrap` on
  `PATH`. Earnest downloads nothing. Another release of Lean ends the check with exit 2. A Lean that `elan` installed is
  untested.
- On Ubuntu 24.04, `bubblewrap` and one AppArmor profile, which root loads once. Put this into
  `/etc/apparmor.d/bwrap` and run `apparmor_parser -r /etc/apparmor.d/bwrap`:

  ```text
  abi <abi/4.0>,
  include <tunables/global>
  profile bwrap /usr/bin/bwrap flags=(unconfined) {
    userns,
  }
  ```

- A project and a `HOME` that are not the root folder or `/usr` and do not lie in the folder of the installed Lean. The
  sandbox hides both and shows Lean.

A project without a proof folder needs none of this.

#### Functions on which the kernel gets stuck

The kernel cannot evaluate some common functions of the library, and a model that uses one is refused. Work on
`s.toList` in place of a text `s`, and write the few lines yourself:

| The kernel gets stuck on | Use instead |
| --- | --- |
| `String.splitOn`, `trimAscii`, `contains` with a character, `toNat?` | A few lines over `s.toList` |
| `String.any`, `all`, `toInt?`, `replace` | Functions over `s.toList`, such as `s.toList.all` |
| `List.mergeSort` | Insertion sort |
| Recursion that ends by a decreasing pair | Recursion by a decreasing number |

`Float` and `partial` models are refused too.

#### What the two files can reach

`Model.lean` and `Proof.lean` are compiled only in a sandbox, which has no network and hides the project and the folder that
`HOME` names. They can still read every other file that you can read, such as below `/etc`, `/opt`, `/srv`, `/mnt` or
`/media`, and reach a Unix socket there. The error of a rejected file quotes the compiler, so what the file read can reach
a CI log. The report repeats nothing that an accepted proof printed. An accepted model can put such a text into its outputs
while it compiles. They go to the live judge, whose answer is saved in the assessment. If the judge refuses the model, the
`earnest/evidence-failed` error also prints the judge's reasoning, so that reasoning is in the SARIF report and a CI log.

### Preview one open change

Pass `--change NAME` once, using the folder name under `openspec/changes/`. A first addition works even
without main specs. This offline example assumes a disposable project with `earnest` on your path,
an addition in `openspec/changes/first/specs/orders/spec.md`, linked tests and canned verdicts in `stub.json`.

```bash
earnest lint --change first
EARNEST_JUDGE=stub:stub.json earnest check --change first
```

Earnest applies renames, removals, modifications and additions in memory, keeping unaffected requirements.
Match the full capability path and exact trimmed heading. After a rename, modify the new heading and keep
existing IDs. Other open changes and archived deltas count only when assigning new IDs.
A preview leaves the specs untouched. OpenSpec still validates the change at archive time.

### Reports and exit codes

Both commands write SARIF 2.1.0 to stdout and a summary to stderr. For the preview above, `runs[0].properties`
contains `scope` set to `change:first` and `requirements` listing headings, requirement and scenario IDs,
and each linked test's kind, tag file and line. A matched BDD entry adds `kind: bdd` and `scenarioId`.
Missing targets, conflicting edits, lost IDs and malformed scenarios are errors at the offending file and line.

An unchecked task in the selected `tasks.md` allows `earnest/pending` notes for missing links on added or
modified work and for tags pointing to removed requirements or scenarios. The summary counts these separately.
Conflicting IDs, malformed claims and mismatched titles remain errors.
A rename alone leaves gaps unchanged. Ticking the last task restores ordinary errors. Pending notes supply
no evidence. A missing required link still stops `check` before judgement, reuse or mutation.

| Exit | Meaning |
| --- | --- |
| 0 | No errors. Lint can pass with pending notes or zero requirements. |
| 1 | An error finding or blocked mandatory evidence, including a pending required link during `check`. |
| 2 | Earnest cannot run. Check the selection, inputs, judge configuration and, with a proof folder, [Lean](#what-a-check-with-a-model-needs). |

Both commands exit 2 for an invalid or repeated selection or when the project has neither main specs nor
an open change. Each selected `spec.md` must be readable and contain a delta operation. A valid removal
can leave zero requirements. With zero requirements and no errors, `lint` exits 0 and `check` exits 2.

### Find code that no test runs

`earnest check` also reports the Python and TypeScript production code that no measured pytest or Jest case runs, linked
or not. These findings never change the exit code, a trace level or your files. Lint does not report them.

| Rule | Level | Meaning |
| --- | --- | --- |
| `earnest/uncovered` | note | No test runs these lines. This includes a file that no test loads, which Earnest reads without running it. |
| `earnest/newly-uncovered` | warning | The same, but tests of the named requirements ran them in the last main assessment. Code can stay behind like this when a scenario is removed. |
| `earnest/unmeasured` | note | The file has no measurement, for the reason given: it does not parse, it is too large to parse, it holds JSX, no tag or binding makes Jest run, or tests ran its Python code but its name does not end in `.py`. Only a file that ran in the pytest process is found, not one that a test starts as a separate process. If tests ran it in the last main assessment, the note names their requirements. |

The baseline is always the last completed check of the main specs, also with `--change NAME`. So a loss stays a warning
on every check of the change and on the first main check after archiving. That check becomes the new baseline, and the
next one reports an ordinary gap. Moved code is still compared if its text is unchanged and stands only once in its file,
in the same order as the other measured code. A copy inside a function that no test ran is not taken for it.

`coverageComparison` in the SARIF run properties holds a `status` and its `reasons` whenever there is uncovered code,
or a file that the main assessment measured and this check could not. It is
`unavailable` without a version 4 main assessment, with a malformed one, or while mandatory evidence is unmet. It is
`partial` if some lines cannot be compared, for example because the measured code of their file was edited or the last Jest
test was removed. The summary
repeats both states, and the notes on those lines give the reason. An unavailable comparison does not mean that nothing was lost.

Know these limits:

- One line is the unit. A line counts as run when some code on it ran, even if another branch on it did not.
- Module and class statements that ran on import count as run. A function body that ran only on import or in a Jest hook
  does not. A module-level TypeScript initializer such as `const a = b ? 1 : 2` counts as a whole, and so does each
  top-level statement of a file whose load failed.
- In a Python module that pytest imports before the measurement starts, such as a plugin named with `-p`, a definition
  counts as run only if a test runs its body. The other module and class statements show as gaps.
- Code that a test runs in another process shows as a gap.
- Python follows coverage.py's default exclusions, such as `# pragma: no cover`. TypeScript types, enums, imports and
  re-exports are never a gap.
- Test files, helpers, typings, generated folders and nested projects are left out. A Python file outside a test folder
  that is named `test_*.py` or `*_test.py` is included only if a test in another file runs its code.

### Choosing a judge

`earnest check` requires an explicit `EARNEST_JUDGE` even when verdicts are saved.

- `stub:<path>` reads [canned verdicts](.claude/skills/verify-earnest/features/judge.md#the-canned-file) offline.
- `claude-code:<full-id>` uses the installed `claude` on your path. Supply the full model ID starting with
  `claude-`. Earnest passes it unchanged. Before each fresh request, `claude auth status` must confirm the
  existing subscription login. When set, `HOME` and `CLAUDE_CONFIG_DIR` must each be an absolute path.
  Claude Code manages authentication, policy and plan selection. Earnest never uses an API key, switches
  accounts or falls back to another provider, the SDK or the stub.

Earnest starts both Claude Code processes, the login check and each model request, with `--safe-mode` and an empty
`--setting-sources` list. The installed Claude Code must support `--safe-mode`. The judge ignores personal and project
customizations and settings files, such as `CLAUDE.md`, hooks and `settings.json`. Administrator-managed settings
still apply.

Set proxy and certificate variables in the environment of `earnest check`. A value that stands only in `settings.json`
does not reach the judge. Earnest passes these variables to both processes when they are not empty: `https_proxy`,
`HTTPS_PROXY`, `http_proxy`, `HTTP_PROXY`, `all_proxy`, `ALL_PROXY`, `no_proxy`, `NO_PROXY`, `NODE_EXTRA_CA_CERTS`,
`SSL_CERT_FILE`, `SSL_CERT_DIR`, `CLAUDE_CODE_CERT_STORE`, `CLAUDE_CODE_CLIENT_CERT`, `CLAUDE_CODE_CLIENT_KEY` and
`CLAUDE_CODE_CLIENT_KEY_PASSPHRASE`. The paths in `NODE_EXTRA_CA_CERTS`, `SSL_CERT_FILE`, `SSL_CERT_DIR`,
`CLAUDE_CODE_CLIENT_CERT` and `CLAUDE_CODE_CLIENT_KEY` must be absolute.

Without a selector, the check exits 2 and prints `earnest: set EARNEST_JUDGE to claude-code:<full-id> or stub:<path>`.

### What a check sends and saves

For a valid, nonempty scope, `check` measures tests again. Every required case must run, pass and execute
production code before any login check, judgement, verdict reuse or mutation testing. A matching override
settles its own verdict question.

With Claude Code selected, Earnest sends one request per requirement needing fresh verdicts. It includes
the statement, all current OpenSpec scenario steps, measured code and the tagged unit or integration tests.
A BDD case contributes the production lines it executes. Its feature and separate bindings add no tagged
test regions. The request is time-limited and
noninteractive, with tools and session persistence disabled. Each requested verdict (`implemented` or `tested`)
needs a result, reasoning and a citation in the corresponding code or tests. A valid negative verdict
produces a warning.

Each [proved model](#prove-a-rule-about-a-model) adds one request of its own after the verdicts, and before the mutation
checks. A [marked equivalent mutant](#mark-an-equivalent-mutant) adds one after the mutation checks, and so does
[marked unmutable code](#mark-code-that-nothing-can-mutate). If such a request fails, the model is not confirmed, the
mutant counts or the error stays, and the check completes. After a failed request to Claude Code no further question
about a model or a mark is sent. For every other question,
if login cannot be confirmed, the CLI fails, refuses or times out, or any answer is invalid, Earnest exits 2
without retrying or replacing the assessment. A missing or different reported model ID alone has no effect.

After judgement and mutation checks, Earnest writes `.earnest/assessment.json` (version 4). Each judged
requirement has an entry with its text digest, scenario IDs, measured code, linked tests and verdicts.
Main keeps the top-level `judge` and `evidence` maps. Each preview has its own pair under `changeScopes`,
keyed by `change:<name>`. A check updates only its scope. Even identical changes have separate history.

A mutation check uses the linked tests and executed BDD cases [of all requirements](#see-which-tests-catch-a-mutant). Lint withholds
saved detection credit after edits to the feature, Python binding or step files, or when their recorded
evidence is incomplete. Check measures again even when it can reuse the verdicts.

- With unchanged inputs, scope, requested judge, prompt and schema, valid verdicts are reused. Neither
  a status check nor a model request runs.
- With compatible history, editing a statement or step or adding a scenario triggers a separate question
  about whether the obligation changed. That request contains only the verified prior and current statements
  and steps. A wording edit alone preserves compatible verdicts. Removing a scenario alone can also preserve them.
- When the obligation stays the same but code or tests change, the judge sees the changed regions as diffs.
  A new obligation, incompatible history or missing prior text needed for comparison requires full judgement.

Git supplies only the old spec text at the entry's recorded commit, when available. Code and tests always come
from the working files. Commit the assessment with the specs so other checks can reuse compatible verdicts.

### Supervise a local attempt

From the [disposable preview project](#preview-one-open-change), run this with the Python
interpreter that has Earnest and the project's test dependencies. Use a passing `first` change
with both verdicts satisfied in `stub.json` and a writable parent folder. This offline example
creates a reference file and an empty records directory outside the project.

```python
import os
import sys
import time
from pathlib import Path
from tempfile import mkdtemp

from earnest.outputs import Output
from earnest.supervisor import Attempt, supervise

os.environ["EARNEST_JUDGE"] = "stub:stub.json"
root = Path.cwd()
scratch = Path(mkdtemp(prefix="earnest-", dir=root.parent))
records = scratch / "records"
records.mkdir()
reference = scratch / "expected.txt"
reference.write_bytes(b"2")

worker = """
from pathlib import Path
orders = ["book", "pen"]
Path("count.txt").write_text(str(len(orders)))
"""
validate = """
import sys
from pathlib import Path
expected, actual = map(Path, sys.argv[1:])
print("accepted" if actual.read_bytes() == expected.read_bytes() else "rejected")
"""
validator = (sys.executable, "-I", "-c", validate, str(reference))
job = Attempt(
    run="orders", attempt="first", worker="counter", deadline=time.time() + 180,
    command=(sys.executable, "-I", "-c", worker),
    inputs=(reference,),
    outputs=(Output(path="count.txt", validator=validator),),
)
done = supervise(root, job, records, change="first")
print(done.status, done.reasons, done.receipt)
```

Expect **Complete**. Under `records/orders/first/`, Earnest saves `plan.json` before launch,
starts the worker in an empty `out/` and writes the decision to `result.json`. Use a new attempt
ID to run again in the same records directory. Omit `change` to check main.

Use trusted local commands with absolute executable paths. Declare reference files and validator
scripts in `inputs` by absolute path. Pass those same absolute paths in the validator command.
Earnest appends the output's absolute path. The validator starts in the worker's `out/` directory.
Choose distinct relative output names even when the filesystem ignores case or normalizes Unicode.
The validator must exit 0 and print exactly `accepted` or `rejected`. Any other response leaves
validation unavailable. Local supervision provides no sandbox or proof of remote cancellation.

The check reuses answers from `.earnest/assessment.json`, so the worker must leave that file alone. If the file differs
from its version at launch or cannot be read, the attempt is **Incomplete** and no check runs. That includes a worker that
runs `earnest check` itself. Earnest puts the version from launch back, also after a failed or interrupted worker or
output validation. If the restore fails or is interrupted, a reason starts with `Saved assessment not restored`.

Earnest cannot do this when the machine stops or a signal that it does not handle ends the supervisor, such as SIGKILL or
SIGQUIT, or SIGTERM or SIGHUP when `supervise` runs off the main thread. Then the file keeps the edit and the attempt has
no `result.json`. Restore the file yourself before another attempt.

Run no other check of the project during an attempt, not even for another `--change`: its result would be undone and the
attempt Incomplete. The file must not be a link. The last comparison runs just before the check, so a process that the
worker leaves behind can still edit the file later.

One absolute deadline in Unix seconds covers the worker, validation and a fresh `earnest check`.
At the deadline or on an interruption, Earnest sends SIGTERM to the process group of the running command, waits up to
2 seconds for the whole group to end, then kills what is left of it. This does not cover a process that moved to its own
session or process group, or one left behind by a command that ended normally.
Completion requires timely success, fresh accepted files, measured passes for every required case,
both verdicts satisfied per requirement and detected mutations, or a confirmed
[`Unmutable` mark](#mark-code-that-nothing-can-mutate) where nothing can be mutated. A stall, interruption or timeout
is **Incomplete**, even after an earlier rejection. A timely attempt is **Failed** for a worker error,
a rejected file, a failed required test, an unsatisfied verdict (even at check exit 0) or a failed
mutation check. Otherwise, missing output, validation or evidence leaves it **Incomplete**.

### Verify the capacity counter with Lean

Run this offline example from the repository root with `uv`, the development environment
(including pytest-bdd) and the Lean 4.19.0 release binary (commit `6caaee842e94`) on `PATH`.
Use a fresh directory outside the project for each attempt.

```bash
parent=$(mktemp -d) &&
uv run --project packages/earnest python examples/capacity-counter/prove.py run "$parent/run"
```

Earnest saves the five planned cases in `plan.json` before launch. Look for **Verified** (exit 0)
in the printed receipt and `$parent/run/result.json`. All three sections must succeed.

- `validation` rechecks the [frozen contract](examples/capacity-counter/frozen-v1/Contract.lean)
  against its review and 26 independent cases, including challenges to weak and overstrict alternatives.
- `proof` records Lean's check that [the counter](examples/capacity-counter/Counter.lean) satisfies
  the contract for all natural inputs. Lean must report no axioms or exactly `[propext]`, the
  [standard axiom](https://lean-lang.org/doc/reference/latest/Axioms) used by the two natural
  subtraction lemmas. Earnest rejects `sorry` and extra assumptions.
- `behavior` requires one test pass and one correct call per case on the same compiled module
  the proof imports. The unit test checks that 17 slots with 16 occupied leave one. The other
  four tests run the [OpenSpec scenarios](examples/capacity-counter/openspec/specs/remaining-capacity/spec.md).

Optionally resubmit the proof in a new attempt. Earnest only compares the file byte for byte
with the current generated proof. Lean checks the regenerated source.

```bash
uv run --project packages/earnest python examples/capacity-counter/prove.py run "${parent:?}/again" --candidate "$parent/run/out/Proof.lean"
```

Changes to the spec, challenges, contract, review, implementation, tests, proof, build or toolchain
invalidate earlier evidence. A stopped or expired run is **Incomplete** (2). In a finished run,
a rejected contract or proof, failed test or wrong result gives **Failed** (1), even alongside
missing evidence. Otherwise missing or stale evidence gives **Incomplete** (2).

To see why a proof alone cannot pass, run the real Lean exit test. Expect one passing test
(exit 0). It verifies the full run, then withholds the over-capacity BDD test in a copy.
The proof still checks and that attempt returns **Incomplete** (2).

Earnest stops a Lean step that takes more than 30 seconds, and the proof then stays unverified.

```bash
EARNEST_TEST_REAL_LEAN=1 uv run --project packages/earnest pytest packages/earnest/tests/steps/test_capacity_proof.py -k lean_verifies_the_actual_executable_counter_while_missing_behavior_evidence_still_blocks_completion
```

This command supports only the capacity example. It runs no judge, leaves the assessment
unchanged and grants no project completion credit. Proving arbitrary applications is outside its scope.

## Upgrading

- Put the requirements in `openspec/specs/<capability>/spec.md`.
- Give each requirement and scenario an ID line such as `shop-req-12`, and write each requirement as a statement with
  SHALL or MUST, with a scenario.
- [Pair each scenario](#link-a-scenario-to-an-executable-case) with its own executable case. Keep the required
  unit and integration links. Rerun check to refresh detection evidence for the new pairings.
- Remove implementation tags from source and the `impl` entry from any `Needs:` lines. Update test tags to the new IDs.
- Move each `Override:` line into the requirement's text, above its first scenario. Give it the new ID and a new
  fingerprint, which a finding of `earnest check` prints.
- ID lines in other Markdown files have no effect: delete them.
- Remove `~N` from every ID, test tag and override. For example, `[utest->shop-req-12~1]` becomes `[utest->shop-req-12]`.
- Delete a `.earnest/.gitignore` that an earlier release wrote, and commit the record (see [Usage](#usage)).
- Replace the retired `anthropic:<model>` selector with `claude-code:<full-id>` or select `stub:<path>` explicitly.
  Neither SDK nor stub verdicts satisfy a Claude Code request. Changing the requested model also requires fresh verdicts.
- A tag no longer covers the tests below the next tag of the same ID. Each tag needs a test of its own, and a `tested`
  override of a requirement with two such tags in a row needs the fingerprint that the next check prints.
- Keep the existing record. Version 3 history belongs to main. Checking a change first preserves that history
  with `mainVersion: 3` until a completed main check migrates it. Lint leaves the record untouched.

## Structure

```text
packages/     # all sub-projects
earnest.toml  # the folder in which `earnest check` runs the tests, and the pace of the mutation run
docs/         # documentation
```

## Development

| Command | Description |
| --- | --- |
| `make` | Full build (install + build + lint + test) |
| `make lint` | Lint this repository's specs and all sub-projects |
| `make lint-specs` | Run `earnest lint` on [this repository's own specs](#this-repositorys-own-lint) |
| `make test` | Test all sub-projects |
| `make -C packages/<name> <target>` | Run target for single sub-project |
| `make package` | Package all distributable artifacts |

### This repository's own lint

`make lint-specs` runs `earnest lint` on the specs and tests of this repository. `make lint`, the pre-commit hook
`earnest-lint` and the CI job `lint-python` run the same target. It exits 0 without an error. A broken ID, scenario tag
or test tag makes it fail and prints a line such as this one on stderr:

```text
openspec/specs/spec-lint/spec.md:190: error earnest/near-miss: `earnest-req-43~1` does not parse: remove `~` and the revision
```

While a change is open and has spec deltas, the target lints the main specs with that change applied, because the
change's tests name IDs that reach the main specs on archive. It also lints main alone and fails on a broken ID or
block there, which the change could otherwise hide. Several open changes are linted one at a time. Tests of one are
then errors in the run of the other, so two open changes that both have tests fail each other: give tests to only one
change at a time. While a change is open, a tag that names a pending or planned ID can pass. The hook also runs on a
commit that only deletes files. It lints the working tree, not the staged files, so CI is the backstop.

### Guard a passing requirement

`.github/guarded-requirements.txt` lists the requirements of this repository that a pull request must not break. The
workflow `.github/workflows/guard.yml` checks them on every pull request into `main` and on every push to `main`, also
when only tests changed. While the list is empty, it says that nothing is guarded and passes. A pull request that moves
to `main` from another base gets its first run with the next push.

It covers the offline part of `earnest check` alone. Canned answers stand in for the judge, so a pass does not say that
the code and tests satisfy a requirement, or that its `**Equivalent**` and `**Unmutable**` marks are right. The names
and the output of the jobs say so too.

1. `guard plan` compares the list with the base branch, runs the linked tests once and splits the measured lines of the
   listed requirements into shards. A listed requirement with a failing or missing test stops it here.
2. Each `guard shard` tries the mutants on its lines under the linked tests of all listed requirements. If one without a
   mark survives, the shard starts again with the tests of the unlisted requirements too.
3. `guarded requirements` joins the shards and applies [the rules of the check](#see-which-tests-catch-a-mutant). A
   shard that failed, was cancelled or is missing fails it. Require this one in the branch protection.

`earnest check` stops at an unmet test of any requirement. The guard differs in that: it leaves an unlisted requirement
with an unmet test out, and names it. The tests of that requirement then catch nothing, so this can only fail a listed
requirement, never pass one.

Only a requirement that the check can call evidenced can be guarded. One whose tests run a decorated function that
[mutmut leaves out](#know-the-limit-of-mutation-checks) stays judged, so the guard fails it and names the function.

To guard a requirement, add its ID on a line of its own. To stop, replace that line with a reason. The line stays, and
the check shows a warning in the pull request that adds it:

```text
earnest-req-1
retired earnest-req-2: replaced by earnest-req-1
```

An entry that goes in any other way fails the check, and so does a listed requirement that the main specs no longer
define. A pull request can still edit the workflow or `scripts/guard.py` themselves, so review changes to them as you
would review the list. The guard reads the main specs alone, without the changes that are still open.

To run it by hand, use the commands at the top of `scripts/guard.py`. It saves no assessment.

## Pre-commit Hooks

```bash
pip install pre-commit
pre-commit install
```
