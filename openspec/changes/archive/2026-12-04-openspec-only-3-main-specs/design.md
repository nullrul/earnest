# Design

A new module, `specs.py`, reads the requirements and scenarios from `openspec/specs/`. The index joins them with the tags in
code and tests, and the checks and the judge work from that index as they do now.

## Maps to

- [Components](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#components): Spec reader (new), Scanner, Index,
  ID checks and Judge.
- [File tree](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/structure.md#file-tree): `specs.py`, `index.py`,
  `structural.py`, `adapters/`, `ears.py`, `judge/` and the fixtures.
- [D1](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d1) and
  [D11](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d11) are carried out here.

This change settled two points that the high-level design now states:

- The Spec reader calls the Scanner's `walk`, so that one function lists folders ([C1](#c1)). The
  [Layers](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#layers) table allows it.
- `adapters/gherkin.py` is deleted here, and change 5 brings back the part it needs ([C5](#c5)).
  Its entry in the [Change sequence](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design.md#change-sequence) says so.

## Structure

Source paths are below `packages/earnest/src/earnest/`.

| File | Change |
| --- | --- |
| `specs.py` (new) | Reads the spec files: headings, ID lines, statements, `Needs:` and `Override:` lines, and the next free numbers |
| `index.py` | The new ID grammar. Keeps the tags, the regions and the graph. The Markdown half moves to `specs.py`, and the other item types and their link lines go. |
| `structural.py` | Checks repeated numbers, project names, tags and missing code or tests. Loses the parent check. |
| `adapters/__init__.py` | Scans only Python and TypeScript files |
| `adapters/markdown.py`, `adapters/gherkin.py`, `ears.py` | Deleted |
| `judge/__init__.py`, `judge/prompt.txt` | A question holds the statement, in place of a sentence and its clauses |
| `evidence.py` | Test tags are `utest` and `itest` |
| `reporter.py` | Rules `no-id`, `other-project`, `no-statement` and `no-scenario` (new). `req-not-ears` and the unused `cycle` go. |
| `cli.py` | Reads the specs first, and exits with code 2 when there are none |

Tests are below `packages/earnest/tests/`.

| File | Change |
| --- | --- |
| `features/spec_lint.feature`, `steps/test_spec_lint.py` (new) | The scenarios of `spec-lint` |
| `features/trace_check.feature`, `features/judge_check.feature` | The scenarios in the specs, with their ID tags, and the new IDs in the rest |
| `unit/test_specs.py` (new) | The reader, one rule at a time |
| `integration/test_openspec_cli.py` (new) | `specs.py` and the pinned OpenSpec CLI find the same requirements and scenarios |
| `fixtures/broken-links/`, `fixtures/seeded-change/` | `docs/` becomes `openspec/specs/` |
| `unit/` | The tests of the deleted modules are deleted, and those of the rules that moved go to `test_specs.py` |

Outside the package, `.github/workflows/ci.yml` installs the OpenSpec CLI for the test job ([C6](#c6)), and `README.md`,
`CLAUDE.md` and `.claude/skills/verify-earnest/` show the new IDs.

Operations that this change adds or alters:

| Operation | Home component | Inputs | Output | Reads or writes |
| --- | --- | --- | --- | --- |
| Read the specs | Spec reader | Project folder | Requirements and scenarios with an ID, the problems of single blocks, the project name | Reads `openspec/` |
| Scan the project | Scanner | Project folder | Comment lines and code lines of each code file | Reads the code files |
| Build the index | Index | What the two above return | The joined graph | Neither |
| Check the IDs | ID checks | Index | Findings | Neither |
| Ask about a requirement | Judge | Statement, code and test regions | Verdict | Asks the model |

How each problem in a spec is reported:

| Problem | Rule | Line | Found by |
| --- | --- | --- | --- |
| No ID under the heading | `earnest/no-id` | Heading | Spec reader |
| A malformed ID, `Needs:` or `Override:` line, or one in the wrong place | `earnest/near-miss` | The line itself | Spec reader |
| No text with SHALL or MUST | `earnest/no-statement` | Heading | Spec reader |
| No scenario | `earnest/no-scenario` | Heading | Spec reader |
| A number that an earlier one of its kind has | `earnest/duplicate` | Heading | ID checks |
| A project name other than the project's | `earnest/other-project` | Heading | ID checks |
| No code, or no test | `earnest/gap` | Heading | ID checks |

A block with a missing or malformed ID, and the later one of two with the same number, stay out of the search for code and
tests, so each gives one finding for its ID. A block with another project's name takes part in that search, and tags can
name it.

## Runtime

### Checking the IDs

Covers "A project whose specs, code and tests agree has no findings", "Every broken ID and every gap in the main specs is a
finding at its file and line", "The finding for a missing ID gives the ID to write", "A Needs line sets what a requirement
needs", "Code and a test at an older revision are findings", "A requirement without a statement or a scenario is a finding",
"One open change is enough for the check to run", "Every finding names the change that fixes it" and "Without --judge the
check asks no model".

```mermaid
sequenceDiagram
  participant check as cli._check
  participant read as specs.read
  participant walk as adapters.walk
  participant scan as adapters.scan
  participant build as index.build_index
  participant ids as structural.check
  check->>read: read(root)
  read->>walk: walk(openspec folder, hidden folders left out)
  walk-->>read: sorted paths
  read->>read: next free number of each kind, from main specs, open changes and archive
  read->>read: _read_file(path, text, project, free numbers), for each main spec.md
  read-->>check: Specs: items, problems, project
  check->>scan: scan(root)
  scan->>walk: walk(root, what a scan leaves out)
  scan-->>check: sources
  check->>build: build_index(specs, sources)
  build-->>check: Index
  check->>ids: check(index)
  ids-->>check: findings
```

### A folder without specs or changes

Covers "A folder without specs or changes cannot be checked".

```mermaid
sequenceDiagram
  participant main as cli._main
  participant check as cli._check
  participant read as specs.read
  main->>check: _check(args)
  check->>read: read(root)
  read->>read: look for openspec/, before any walk
  read-->>main: raises SpecsError: no openspec folder, or neither a main spec nor an open change in it
  main->>main: _say(message), return 2
```

### Asking the judge

Covers "The judge is asked about the whole statement", "A requirement without a SHALL statement is reported and never judged"
and "Against the stub model the judge check reports its findings".

```mermaid
sequenceDiagram
  participant check as cli._check
  participant judge as judge.judge
  participant questions as judge.questions
  participant cache as judge.Cache
  participant model as Model
  check->>judge: judge(index, levels, model, root, record)
  judge->>questions: questions(index, levels)
  questions->>questions: leave out a requirement that is untraced or has no SHALL statement
  questions-->>judge: two questions for each of the others, with its statement
  judge->>cache: ask(question)
  alt the statement, code, tests, model and prompt are unchanged
    cache-->>judge: the saved verdict
  else
    cache->>model: ask(question)
    model-->>judge: verdict
  end
  judge-->>check: Judgement
```

## Layer review

Approved (user, 2026-12-03)

| Path | Layer | What it adds |
| --- | --- | --- |
| All | `_main` | Boundary: arguments in, errors to exit code 2, output out |
| All | `_check` | Decision: the order of the parts and the exit code |
| All | `specs.read` | Transformation: spec files into requirements and scenarios. Error handling: no specs to check. |
| All | `walk` | Boundary: the only function that lists folders |
| Check, judge | `scan` | Transformation: code files into comment lines and code lines |
| Check, judge | `build_index` | Transformation: joins the specs with the tags |
| Check | `structural.check` | Decision: which findings the index gives |
| Judge | `judge.judge` | Decision: override or model, and the finding for each answer |
| Judge | `questions` | Decision: which requirements can be judged |
| Judge | `Cache` | Decision: reuse a paid answer or ask again |
| Judge | `Model` | Boundary to the model, real or stub |

Removed:

- `ears.py`, which split a sentence into clauses for the judge. The judge reads the statement as it is written.
- The Markdown adapter, and the wrapper that gave every other adapter an empty list of code fences.
- The three kinds of surface (Markdown, comment, Gherkin) that the index told apart. Comments are the only one left.

## Decisions

### C1

`specs.read` lists `openspec/` itself, through `walk`, and leaves out only hidden folders.

Alternatives it beat: taking the spec files from the scan: the scan leaves out folders named `build` and `dist`, so a
capability with such a name would go unchecked without a word. Python's own `rglob`: it passes over a folder that it may not
read, where `walk` stops the check.

### C2

The reader finds blocks as OpenSpec 2.2.0 does. Every `###` heading in the `## Requirements` section is a requirement, with or
without the word "Requirement:", and every `####` heading with text below it is a scenario. A heading inside a code fence is
text, and so is the word SHALL or MUST there: it doesn't make a statement.

The reader differs from OpenSpec in two cases:

- Only a `####` heading is a scenario. OpenSpec also takes a deeper heading directly under a requirement.
- A carriage return alone ends no line, so that line numbers stay those that Git counts. OpenSpec ends a line there.

For the next free number, the reader takes every ID line in the `spec.md` files of the open changes and the archive, in
whichever section it stands.

Alternatives it beat: reading only `### Requirement:` headings: a misspelled one would go unchecked, while OpenSpec treats it
as a requirement.

### C3

The project's name is the one that most IDs in the main specs start with, and the first in path order when two are equal.
While the main specs have no ID, the open changes and the archive decide. While no ID exists at all, the finding for a missing
ID asks the author to choose the name and shows the form.

Alternatives it beat: the name of the first ID: one typing error in the first file would make every other ID wrong. A
setting: a configuration file for one word.

### C4

When several IDs are missing, each finding gives its own number, in path and line order. A block whose ID stands further down
gets a finding that says to move it up, in place of a new number.

Alternatives it beat: the same next number in every finding: following them all would create repeated numbers.

### C5

`.feature` files are left unread until change 5, and `adapters/gherkin.py` goes with its tests. Change 5 needs the tags and
the start of each scenario, and can take the tag reader back from Git.

Alternatives it beat: keeping the module: every run would read files whose tags have no effect.

### C6

The test against the OpenSpec CLI runs the version in `mise.toml`, through `mise` or, where that is missing, the `openspec` on
the path. It fails when neither is there or the version differs. CI installs that version with npm.

Alternatives it beat: skipping the test where the CLI is missing: a skipped test in CI would hide a format change. JSON saved
from the CLI: it stays the same when OpenSpec changes.

### C7

The judge gets the statement with its line breaks, because a statement can hold a list or a code example.

Alternatives it beat: joining it into one line, as today: lists and code lose their form. The cost is that rewrapping a
statement makes the judge answer again.

## Risks

- **A tag in the old form could go unnoticed after the upgrade.** `[impl->req~login~1]` is therefore a near-miss, and its
  message shows the new form.
- **An `Override:` or `Needs:` line below the last scenario belongs to that scenario.** It would have no effect, so it is a
  near-miss that says to move it above the first scenario.
- **Moving the fixtures changes nearly every expected line in the tests.** A wrong line could be copied from the output into
  the expectation. The expected findings are written from the fixture before the code exists, and the review breaks the code
  one rule at a time.
