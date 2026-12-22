# Design

IDs lose the revision. `cli.py` gets two commands: `earnest lint` runs the checks of the files, and `earnest check` runs
them, then the judge, then the evidence. The judge keeps one record entry per requirement, and asks the model only about
what changed since that entry. The old text of a changed requirement comes from Git; the old code and tests come from the
record.

## Maps to

- [Components](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#components): Command surface, Spec reader,
  Index, ID checks, Judge, Evidence and Reporter.
- [Module boundaries](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/structure.md#module-boundaries): `cli.py`,
  `specs.py`, `index.py`, `structural.py`, `judge/`, `reporter.py` and the fixtures.
- [D3](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d3),
  [D5](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d5),
  [D11](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d11),
  [D13](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d13),
  [D14](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d14) for the main specs, and
  [D15](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d15) are carried out here.

This change departs from the high-level design in four points. The user approved them at the
[Layer review](#layer-review) on 2026-12-06, and the high-level design is updated to match:

1. The Judge calls the Spec reader, to read the old text of a requirement at a commit ([C6](#c6)). The
   [Layers](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#layers) table lets the Judge call the Index,
   the Reporter's types and the Scanner only. Its Judge row gains "Spec reader".
2. The Git call sits in `specs.py` ([C6](#c6)). The proposal's Impact puts it in `judge/` and names `git show`. This
   design places it in the Spec reader and uses one `git cat-file --batch` process.
3. `judge/change.py` (new) and `judge/change.txt` (new) join the `judge/` folder in the
   [File tree](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/structure.md#file-tree).
4. The [check-run flow chart](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#data-flow-one-check-run)
   sends a "no" answer straight to "keep the verdicts". With changed code, the judge asks again from the diff
   ([earnest-req-28](specs/judge-check/spec.md#requirement-changed-code-or-tests-are-judged-again-from-their-diff)). The
   chart gets that edge, as the table in [Runtime](#runtime) shows.

The record is committed, as the
[Containers](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#containers) diagram shows ([C11](#c11)).

## Structure

Source paths are below `packages/earnest/src/earnest/`.

| File | Change |
| --- | --- |
| `index.py` | `Id` loses its revision, and the ID and tag patterns lose `~N`. `Item` gains the steps of its scenarios. The `outdated` and `predated` statuses go. |
| `specs.py` | Overrides without `~N`. Fills the steps of each requirement. `head` (new) and `items_at` (new) read Git, `items_at` in one `git cat-file --batch` process ([C6](#c6)). |
| `structural.py` | Loses the `outdated` and `predated` findings |
| `cli.py` | `_lint` (new) and `_check` for the two commands, and `_read` (new) for the steps they share; `--judge` and `--evidence` go |
| `judge/__init__.py` | Per-requirement entries in place of the digest-keyed cache; the change question on `Model`, `Stub` and `Claude`; a question can carry diffs; `expired` and its rule go |
| `judge/change.py` (new) | The judged text and its digest, the comparison with the record entry, the region pairs and their diffs |
| `judge/change.txt` (new), `judge/prompt.txt` | The prompt of the change question; the judge's prompt explains a diff block |
| `reporter.py` | Record version 3; `write_record` no longer creates `.earnest/.gitignore` ([C11](#c11)); rules `outdated`, `predated` and `override-expired` go; a lint run reports the trace layer only |

Tests are below `packages/earnest/tests/`. 41 files hold an ID with `~N`, about 700 IDs in all: 19 fixture files, 4
feature files, 2 step files, 4 integration tests, 11 unit tests and `conftest.py`. Each loses `~N`.

| File | Change |
| --- | --- |
| `features/*.feature`, `steps/*.py` | The new scenarios of the four delta specs. File-only scenarios run `earnest lint`, the others `earnest check`. The `--judge` steps go, and `conftest.py` holds the `earnest lint` step (new). |
| `conftest.py` | The ID tag pattern without `~N`; `commit_all` (new) puts a fixture copy in a new Git repository |
| `steps/test_judge_check.py` | The recording model answers each request by its requirement and its kind ([C10](#c10)) |
| `unit/test_change.py` (new), `unit/test_specs.py`, `unit/test_judge.py`, `unit/test_reporter.py` | The comparison, the diff, Git reading, the entries, the stub's `change` answer and the record version, one rule at a time; the `.gitignore` tests of `write_record` go |
| `fixtures/` | Every `~N` goes |

Outside the package: `README.md`, `CLAUDE.md`, `.claude/skills/verify-earnest/features/check.md` and `judge.md` show
IDs without `~N` and `earnest lint` beside `earnest check`. `README.md` also says that the record is committed, and
that a `.earnest/.gitignore` from an earlier release is deleted by hand ([C11](#c11)). The build edits only the ID rule in `openspec/config.yaml`.

Operations that this change adds or alters:

| Operation | Home component | Inputs | Output | Reads or writes |
| --- | --- | --- | --- | --- |
| Lint the project | Command surface | Project folder | Findings, trace levels | Reads the work tree and the record |
| Check the project | Command surface | Project folder, `EARNEST_JUDGE` | Findings, levels, a new record | Writes the record |
| Read the head | Spec reader | Project folder | The commit id of `HEAD`, or none | Runs `git rev-parse` once per check |
| Read specs at commits | Spec reader | Project folder, every pair of commit and spec path that the check needs | The items of each file, or none for a pair that Git cannot give | Runs `git cat-file --batch` once per check |
| Compare with the record | Judge | Record entry, item, current regions | Text state, region pairs | Neither |
| Make a diff | Judge | Old and current text of one region | Unified diff | Neither |
| Ask the change question | Judge | Old and new item | Yes or no | Asks the model |
| Ask a question | Judge | Statement, regions, diffs | Verdict | Asks the model |

The record, version 3, `.earnest/assessment.json`:

```json
{
  "version": 3,
  "evidence": {"checkout-req-1": {"key": "...", "result": "passed"}},
  "judge": {
    "requirements": {
      "checkout-req-2": {
        "commit": "<40 or 64 hex digits> or null",
        "text": "sha256:<digest of the statement and the scenario steps>",
        "model": "anthropic:<model> or stub:<digest>",
        "prompt": "sha256:<digest of prompt.txt>",
        "regions": [
          {"type": "impl", "path": "src/checkout/auth.py", "first": 9, "last": 13, "text": "<the lines>"}
        ],
        "verdicts": {
          "implemented": {"result": "not-satisfied", "reasoning": "...", "location": {"file": "...", "line": 11}},
          "tested": {"result": "satisfied", "reasoning": "...", "location": {"file": "...", "line": 11}}
        }
      }
    }
  }
}
```

The stub file gains one optional key per requirement, the answer to the change question:

```json
{"checkout-req-2": {"implemented": {}, "tested": {}, "change": "no"}}
```

## Runtime

What the judge asks about one requirement, by the state of its text and of its code and tests since its record entry:

| Text | Code and tests | Questions | Each judge question sends |
| --- | --- | --- | --- |
| Same | Same | None | |
| Same, or only a scenario removed | Changed | `implemented`, `tested` | The statement; each changed or removed region as a diff, the others in full |
| Only a scenario removed | Same | None | |
| Changed, answer "no" | Same | The change question | |
| Changed, answer "no" | Changed | The change question, `implemented`, `tested` | As in the second row |
| Changed, answer "yes" | Either | The change question, `implemented`, `tested` | The new statement; every region in full |
| No usable entry, or no old text | Either | `implemented`, `tested` | The statement; every region in full |

Code and tests changed when a region's text changed, a region is new, or a region of the entry is gone. An entry is
usable when it has a text digest and the model and the prompt are the current ones. "No old text" means the entry has
no commit, Git cannot give the file at that commit (`cat-file` answers `missing`), or that text has another digest. A question with no saved
verdict in the entry, such as one that an override answered until now, is asked in full. A region with no old text in the
entry is sent in full.

### earnest lint

Covers "A project whose specs, code and tests agree has no findings", "Every broken ID and every gap in the main specs is
a finding at its file and line", "The finding for a missing ID gives the ID to write", "A Needs line sets what a
requirement needs", "A requirement without a statement or a scenario is a finding", "One open change is enough for the
check to run", "earnest lint runs without a model and leaves the record as it was", "Every seeded broken link is a
finding at its file and line", "An error-level finding fails the check", "Generated folders and nested projects add no
findings", "Every finding names the change that fixes it", "An edit under an evidenced requirement drops it below
evidenced until the evidence check reruns" and "Without --judge the check asks no model".

```mermaid
sequenceDiagram
  participant main as cli._main
  participant lint as cli._lint
  participant shared as cli._read
  participant read as specs.read
  participant scan as adapters.scan
  participant record as reporter.read_record
  participant build as index.build_index
  participant ids as structural
  participant ev as evidence
  main->>lint: _lint(root)
  lint->>shared: _read(root)
  shared->>read: read(root)
  read-->>shared: Specs
  shared->>scan: scan(root)
  scan-->>shared: sources
  shared->>record: read_record(root)
  record-->>shared: Record
  shared->>build: build_index(specs, sources)
  build-->>shared: Index
  shared->>ids: traced(index), then check(index)
  ids-->>shared: levels, findings
  shared-->>lint: index, levels, findings, record
  lint->>ev: keys(root, index, record.evidence), evidenced(levels, entries, keys, judged=False)
  ev-->>lint: levels, evidenced only where code and tests are unchanged
  lint-->>main: reporter.sarif and reporter.summary with the trace layer only; exit 1 on an error, else 0
```

### The run cannot start

Covers "A folder without specs or changes cannot be checked" and "earnest check without a model says what to set".

```mermaid
sequenceDiagram
  participant main as cli._main
  participant check as cli._check
  participant load as judge.load_model
  participant shared as cli._read
  participant read as specs.read
  alt earnest check
    main->>check: _check(root)
    check->>load: load_model(EARNEST_JUDGE, root)
    load-->>main: raises JudgeError: set EARNEST_JUDGE to anthropic or stub
  else earnest lint, or check with a model, in a folder with no openspec
    main->>shared: _read(root), through _lint or _check
    shared->>read: read(root)
    read-->>main: raises SpecsError: no OpenSpec specs or changes
  end
  main->>main: _say(message), no SARIF log, return 2
```

### earnest check

Covers "Against the stub model the judge check reports its findings", "earnest check reports the findings of the lint
step, the judge and the evidence", "Against the stub model the evidence check reports a surviving mutant in a tagged
region", "The judge is asked about the whole statement", "A requirement without a SHALL statement is reported and never
judged", "An override whose code has changed is reported, and both verdicts show", "An override holds when its code only
moves within the file" and "An override with the printed fingerprint settles the finding".

```mermaid
sequenceDiagram
  participant check as cli._check
  participant load as judge.load_model
  participant shared as cli._read
  participant judge as judge.judge
  participant ev as evidence
  participant write as reporter.write_record
  check->>load: load_model(EARNEST_JUDGE, root)
  load-->>check: Model
  check->>shared: _read(root)
  shared-->>check: index, levels, findings, record
  check->>judge: judge(index, levels, model, root, record)
  judge->>judge: overrides(index); a standing override answers its question, a drifted one asks it again
  judge->>judge: one entry per requirement, see the next diagram
  judge-->>check: Judgement: findings, observations, levels, entries
  check->>ev: gather(root, index, levels), evidence_failed, entries, merged, keys, evidenced
  ev-->>check: findings, evidence entries, levels
  check->>write: write_record(root, record with entries and evidence)
  check->>check: reporter.sarif and reporter.summary with all three layers; exit 1 on an error, else 0
```

### One requirement since its record entry

Covers "An unchanged requirement keeps its saved verdicts", "A requirement whose test changed is judged again", "A
requirement whose code changed is judged again from the diff", "A reworded requirement keeps its verdict, and a
requirement whose demand changed is judged again", "A requirement whose scenario changed gets the change question first",
"A requirement whose demand changed is judged against its new statement with its full code and tests" and "A requirement
whose old text Git cannot give is judged in full".

```mermaid
sequenceDiagram
  participant judge as judge.judge
  participant cmp as change.compare
  participant head as specs.head
  participant at as specs.items_at
  participant git as git
  participant model as Model
  Note over judge,git: once per check, before the first question
  judge->>head: head(root)
  head->>git: git rev-parse --verify HEAD
  git-->>head: the commit id, or an error
  head-->>judge: HEAD, or none
  loop each traced requirement
    judge->>cmp: compare(entry, item, current regions)
    cmp-->>judge: text same, text changed or no usable entry; each region same, changed, new or removed
  end
  judge->>at: items_at(root, pairs): the entry commit and path of each changed text, and HEAD and the path of each requirement whose entry has another commit or no entry
  at->>git: one git cat-file --batch, one line "commit:./path" per pair
  git-->>at: "oid blob size" and the file's text, or "name missing", per line in order
  at-->>judge: the items of each pair with a blob answer, else none
  Note over judge,model: for each traced requirement
  opt text changed
    alt the entry has no commit, no old item by its ID, or its text has another digest
      judge->>judge: judge in full
    else only scenarios removed
      judge->>judge: keep the verdicts
    else
      judge->>model: change(old item, new item)
      model-->>judge: yes: judge in full; no: keep the verdicts of unchanged regions
    end
  end
  loop implemented, then tested
    alt saved verdict and every region same
      judge->>judge: take the saved verdict, its line moved with its region
    else saved verdict and a region changed or removed
      judge->>cmp: diff(old text, current text) of each changed or removed region
      judge->>model: ask(question with the statement, the diffs and the other regions)
    else
      judge->>model: ask(question with the statement and every region in full)
    end
  end
  judge->>judge: new entry: commit is HEAD when the item at HEAD has the judged digest, else the old commit while it holds it, else null
```

## Layer review

Approved (user, 2026-12-06)

The user approved the four departures in [Maps to](#maps-to), and the high-level design is updated to match. The user
also settled the three open questions: the record is committed ([C11](#c11)), an entry with no commit is judged in full
([C5](#c5)), and one `git cat-file --batch` process reads the old spec texts ([C6](#c6)).

| Path | Layer | What it adds |
| --- | --- | --- |
| All | `cli._main` | Boundary: arguments in, errors to exit code 2, output out |
| All | `cli._read` | Decision: the order of the file checks. Kept as a layer because both commands run it. |
| Lint | `cli._lint` | Decision: the evidence levels from the record, a report with the trace layer only, and the exit code |
| Check | `cli._check` | Decision: model first, then `_read`, judge, evidence, the record write and the exit code |
| Check, cannot start | `judge.load_model` | Error handling: no model means exit 2 with what to set |
| All | `specs.read` | Transformation: spec files into items with their steps. Error handling: no specs. |
| All | `adapters.scan`, `index.build_index` | Transformation: code files into tags, then the joined graph |
| All | `structural` | Decision: which findings the index gives |
| Check | `judge.judge` | Decision: saved verdict, diff question, full question or change question, and the new entry |
| Requirement | `change.compare` | Decision: what changed since the entry. Transformation: the diff of a region |
| Requirement | `specs.head`, `specs.items_at` | Boundary to Git: one `rev-parse` and one `cat-file --batch` per check. Transformation: each old spec file into items, by the reader that reads the work tree. Error handling: an answer other than a blob, no Git or a timeout gives none. |
| Check, requirement | `Model` | Boundary to the model, real or stub |
| Check | `evidence` | Boundary to pytest and mutmut |
| Check | `reporter.write_record` | Boundary: the only write |

Removed:

- The digest-keyed `Cache` and its `region_hash` key. The per-requirement entry replaces both.
- The `outdated`, `predated` and `override-expired` findings, and the resolution by revision in the Index.
- `--judge` and `--evidence`, and the branch in `_check` that skipped the judge and the evidence.
- The `.gitignore` that `write_record` wrote in a new `.earnest/`.

## Decisions

### C1

An ID is `<project>-<kind>-<number>`. `Id` loses its revision, and `Id.key` stays the kind and the number. A leftover
`~N` no longer matches the ID pattern. So an ID line or a tag with it is a near-miss, and the message shows the form.
The owner dropped a finding of its own for it. `~` leaves the marks of an attempted ID.

Alternatives it beat: reading `~N` and ignoring it: an old tag would pass with no word. A migration finding: the owner
dropped it.

### C2

`cli._read` (new) reads the specs, the code and the record, builds the index and runs the ID checks. `cli._lint` (new)
calls it, adds the evidence levels from the record and reports. `cli._check` loads the model first, then calls `_read`,
the judge and the evidence, then writes the record and reports. `_read` returns trace levels only, because the judge
asks about traced requirements. `load_model` already raises the message that names `EARNEST_JUDGE`.

Alternatives it beat: loading the model after the scan: a run without a model would read every file, then stop. One
function with a flag for each command: the flags that this change removes would come back inside.

### C3

The record keeps one entry per requirement, under `judge.requirements`, as the schema in [Structure](#structure) shows.
The record version rises to 3. A version-2 record is read without its `judge` and `evidence` slots, because they key on
IDs with `~N` and on the old prompt, so the next run judges in full.

Alternatives it beat: the digest-keyed cache with a side table of commits and regions: two places to keep in step, and a
"no" answer could not keep a verdict whose key holds the old statement digest. Converting version-2 entries: no question
could reuse them.

### C4

The judged text of a requirement is its statement and the steps of each scenario. A step is a line of the scenario's
body after its ID line, blank lines left out. One digest covers the whole text. "Only scenarios removed" means: the old
statement equals the new one, and the steps of each current scenario equal the steps of one old scenario. It needs the
old text, so without the old text the requirement is judged in full, as the proposal says.

Alternatives it beat: a digest per scenario in the record: it shows a removal without Git, but the record grows, and the
owner chose one digest of the text. Matching scenarios by ID: a scenario without an ID would match nothing.

### C5

The old text comes from the entry's commit, and earnest uses it only when its digest is the entry's. An entry with no
commit, or with a commit that Git cannot give, is judged in full, as
[earnest-req-30](specs/judge-check/spec.md#requirement-the-old-text-of-a-requirement-comes-from-git) says. The user
kept this reading of the approved spec at the Layer review on 2026-12-06.

After the judge, the new entry's commit is `HEAD` when `HEAD` holds the judged text. Else it is the old commit while that
commit holds the judged text, else null. The judge decides on an unchanged requirement by its digest alone. [C6](#c6)
says how a check reads Git.

So a check of an uncommitted edit leaves the entry with no commit. After a commit and a second edit, the next check
judges that requirement in full, with no change question.

Alternatives it beat: reading `HEAD` when the entry has no commit: the second edit would get the change question, as the
proposal infers, but it needs a change to
[earnest-req-30](specs/judge-check/spec.md#requirement-the-old-text-of-a-requirement-comes-from-git) and a new step for
"A requirement whose old text Git cannot give is judged in full". Moving the commit only when it is null: a commit that
a rewritten history drops would stay in the record.

### C6

`specs.py` runs the `git` command through `subprocess`, as `evidence.py` runs pytest and as the `git.py` that change 2
removed ran Git. A check starts two Git processes at most, both at the start of `judge.judge`, before the first
question. The model does no Git work.

- `head` runs `git rev-parse --verify HEAD` once.
- `items_at` gets every pair of commit and spec path that the check needs, each pair once: the entry's commit for each
  requirement whose text changed, and `HEAD` for each spec file that holds a requirement whose entry has another
  commit or no entry. It starts one `git cat-file --batch` process in the project folder, writes one
  `<commit>:./<path>` line per pair, and reads the answers in the same order. Only an answer `<oid> blob <size>` gives
  text, and the reader that reads the work tree reads that text. Every other answer, such as `<name> missing`, gives
  none for that pair, so that requirement is judged in full. With no pair, the check starts
  no `cat-file` process.

The `./` makes the path relative to the project folder, also below the repository's top. The commit is used only when
it is 40 or 64 hex digits, and a path with a line break gives none, because the batch reads one name per line.
`cat-file --batch` gives the stored file with no text filters. No Git, a failed command or a timeout gives none for
every pair.

The proposal's Impact puts the Git call in `judge/` and names `git show`. This design places it in `specs.py` and uses
`git cat-file --batch`. The user approved this on 2026-12-06.

Alternatives it beat: one `git show` per spec file: a process for each file, where the batch needs one for all. A Git
library such as GitPython or dulwich: a new dependency. The call in `judge/`: the judge would then parse spec files
itself.

### C7

A region in the entry pairs with a current region of the same requirement by its artifact type, its path and its place
among that requirement's regions of that type in that file. The pair is the same when the text is the same, wherever the
lines are. A region of the entry with no current pair is removed, and that is a change: the question shows it as a
diff that removes each line. A saved verdict whose line lies in a region that moved moves with it. Today the cache key, `region_hash`,
holds each region's path and lines, so a line added above a region asks again.

Alternatives it beat: pairing by path and lines: a line added above makes every region new, and the diff is lost.
Pairing by likeness: a guess that two different regions can win.

### C8

`change.diff` uses `difflib.unified_diff` from the standard library, with as many context lines as the longer text, so
the diff holds the whole current region with the changed lines marked. The question shows a changed region as that diff
between its BEGIN and END lines, and the other regions in full, as today.

Alternatives it beat: three context lines: the model judges a part of the code. Only the diffs: the `tested` question
compares the tests with code that it would not see. `git diff`: the owner decided that code and tests never come from
Git.

### C9

`Model` gains the change question. `Claude` sends `judge/change.txt` (new) with the old and the new text as untrusted
blocks, and asks for `{"answer": "yes" | "no", "reasoning": "..."}` through structured outputs. `Stub` reads the
`change` key of the requirement; a missing key raises `JudgeError`, as a missing verdict does. The record keeps no
answer to it: the entry's new text digest or the new verdicts show its result.

Alternatives it beat: a stub that always answers "yes": no scenario could show "no". The verdict's schema for the
answer: "satisfied" says nothing about a change.

### C10

The scenarios with "a model that records each question" run `cli.main(["check"])` in the test process with a fake
`anthropic` client, as "The judge is asked about the whole statement" does today. The fake answers each request by a phrase
of the requirement's statement. It tells a change question by an `answer` property in the schema, and a judge question
by its `Question: <kind>` line: "yes" or "no" for a change question, a verdict for the others. The build adds no ID to
a prompt. The stub cannot
serve them: it reads no prompt, so it cannot show a diff. The change scenarios copy "seeded-change", and `commit_all`
puts the copy in a new Git repository with a fixed author and no global Git configuration. Each requirement of
"seeded-change" has one scenario, so the step of "A requirement whose scenario changed gets the change question first"
adds a second scenario under the third requirement before the first run, and removes it later.

Alternatives it beat: the stub with a log of its questions: a second fake that sees no question text. A new fixture: the
three requirements of "seeded-change" already give that scenario its three cases.

### C11

The record is committed. `reporter.write_record` no longer creates `.earnest/.gitignore`, so Git shows
`.earnest/assessment.json` as a new file, and the project commits it with its specs. The commit in each entry is then
the same in every clone and in CI, and CI keeps the committed verdicts of unchanged requirements. earnest leaves a
`.gitignore` that an earlier release wrote as it is, and the README tells the user to delete it to commit the record.

Alternatives it beat: a record that Git ignores: the commit in it is local to one clone, and CI judges every requirement
in full on each run, at the price of a real model. Deleting an existing `.gitignore`: earnest would delete a file that
the user can have edited.

## Risks

- **The evidence runs in each check.** pytest and mutmut run on every `earnest check`, and a missing mutmut or a failing
  untagged test stops the run with code 2. The change scenarios run two checks each. They use "seeded-change", whose
  suite passes, so mutmut runs on three small regions.
- **CI judges only what changed.** CI reads the committed record, keeps each saved verdict whose text, code and tests
  are the same, and asks the model about the others. CI trusts a verdict in the record as it is, also one that a person
  edited by hand. For a full judgement, run the check without the record.
- **A rewritten history loses the commit.** A squash, a rebase or a shallow clone can remove the commit that an entry
  keeps. `cat-file` then answers `missing`, and a requirement whose text changed is judged in full, as
  [earnest-req-30](specs/judge-check/spec.md#requirement-the-old-text-of-a-requirement-comes-from-git) says. A
  requirement with the same text keeps its verdicts by its digest.
- **Two branches can change the record.** A check moves the commits of its entries, so two branches that each run a
  check can conflict in `.earnest/assessment.json`. Keep one side and run the check again: it asks only about what that
  side does not match.
- **earnest now runs Git in the project folder.** It runs only `rev-parse` and `cat-file --batch`, with fixed
  arguments, a checked commit id and one name per line. `cat-file --batch` applies no text filters.
- **A diff question changes the prompt.** `prompt.txt` explains the diff block, so its digest changes, and each
  saved verdict is asked again once. The ID change does the same.
- **Region pairs can shift.** A new tag above an old one in one file shifts the places, so a changed region can pair
  with the wrong old one. The question then sends a larger diff. A pair with the same text keeps its verdict, and a
  removed region counts as a change.
