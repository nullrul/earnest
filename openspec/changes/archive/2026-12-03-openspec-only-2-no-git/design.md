# Design

This change removes `git.py`. earnest lists the files itself, and an override is checked against the code on disk.

## Maps to

- [Components](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#components): Scanner walks the folders, Judge
  checks overrides by fingerprint, and Evidence copies the files without Git.
- [File tree](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/structure.md#file-tree): `git.py`, `adapters/__init__.py` and
  `conftest.py`.
- [D6](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d6),
  [D9](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d9) and
  [D10](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d10) are carried out here. The requirement IDs in an
  override keep their present form until change 3.

[C2](#c2) settles a point that the architecture had left to this change: which folders the evidence copy holds.
[D9](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d9) now gives the answer.

## Structure

Source paths are below `packages/earnest/src/earnest/`.

| File | Change |
| --- | --- |
| `git.py` | Deleted. `line_count` moves to `index.py`. |
| `adapters/__init__.py` | Gets `walk` (new). `scan` calls it, in place of taking a list of files. |
| `cli.py` | `_read` and `_World` are folded into `_check` ([C3](#c3)). |
| `judge/__init__.py` | Gets `fingerprint` (new). Loses `Past`, `drifted`, `_lost_tag` and `_touches`. |
| `index.py` | `Override.commit` becomes `Override.fingerprint` |
| `evidence.py` | `_copy` calls `walk` |
| `reporter.py` | `Run` and the SARIF log lose the commit and the dirty flag |

Tests are below `packages/earnest/tests/`.

| File | Change |
| --- | --- |
| `conftest.py` | A fixture is a copied folder, and an overlay is copied over it |
| `unit/test_git.py` | Deleted. The tests of `line_count` move to `test_index.py`. |
| `features/`, `steps/` | The four scenarios in the specs, with their ID tags |
| `fixtures/seeded-change/` | The overrides name fingerprints |

Operations that this change adds or alters:

| Operation | Home component | Inputs | Output | Reads or writes |
| --- | --- | --- | --- | --- |
| Walk a folder | Scanner | Folder, the rule for what to leave out | Sorted file paths | Lists folders |
| Scan the project | Scanner | Project folder | Tags, items and code regions | Reads the files |
| Fingerprint | Judge | Project folder, code regions | 12 hex digits | Reads the tagged files |

An override is written `Override: req~rate-limit~1 implemented at 3f9a1c07be42, <reason>`, on its own line below the
requirement.

## Runtime

### Reading the project

Covers "Generated folders and nested projects add no findings". Every check starts this way.

```mermaid
sequenceDiagram
  participant main as cli._main
  participant check as cli._check
  participant scan as adapters.scan
  participant walk as adapters.walk
  participant reporter
  main->>check: _check(args)
  check->>scan: scan(root), the current folder
  scan->>walk: walk(root, what a scan leaves out)
  walk-->>scan: sorted paths
  scan->>scan: source(path, bytes, adapter), for each file an adapter reads
  scan-->>check: sources
  check->>reporter: read_record(root)
  Note over main,walk: A folder or file that cannot be read raises OSError, and _main returns 2
```

### Checking an override

Covers "An override whose code has changed is reported, and both verdicts show", "An override holds when its code only moves
within the file" and "An override with the printed fingerprint settles the finding".

```mermaid
sequenceDiagram
  participant check as cli._check
  participant judge as judge.judge
  participant print as judge.fingerprint
  participant cache as judge.Cache
  check->>judge: judge(index, levels, model, root, record)
  judge->>judge: overrides(index)
  loop each question of a traced requirement
    judge->>print: fingerprint(root, question.regions)
    print-->>judge: 12 hex digits
    alt an override names this fingerprint
      judge->>judge: the maintainer's verdict is the result
    else an override names another one
      judge->>cache: ask(question)
      judge->>judge: drift(override, fingerprint, both verdicts)
    else no override
      judge->>cache: ask(question)
      judge->>judge: not_satisfied(question, verdict, fingerprint), when the answer is "not satisfied"
    end
  end
  judge-->>check: Judgement
```

### Copying the project for the evidence run

Covers "Against the stub model the evidence check reports a surviving mutant in a tagged region", whose result stays the same.

```mermaid
sequenceDiagram
  participant gather as evidence.gather
  participant copy as evidence._copy
  participant walk as adapters.walk
  gather->>copy: _copy(root, copy)
  copy->>walk: walk(root, what a copy leaves out)
  walk-->>copy: sorted paths
  copy->>copy: copy each file
  copy-->>gather: the copy, for pytest and mutmut
```

## Layer review

Approved (user, 2026-12-03)

| Path | Layer | What it adds |
| --- | --- | --- |
| All | `_main` | Boundary: arguments in, errors to exit code 2, output out |
| All | `_check` | Decision: the order of the parts and the exit code |
| All | `scan` | Transformation: files into sources, with the reader that fits each suffix |
| All | `walk` | Boundary: the only place that lists folders, for the scan and for the copy |
| Judge | `judge.judge` | Decision: override or model, and the finding for each answer |
| Judge | `fingerprint` | Transformation: the text of code or tests into the name that an override holds |
| Judge | `Cache` | Decision: reuse a paid answer or ask again |
| Evidence | `gather` | Boundary to pytest and mutmut |
| Evidence | `_copy` | Boundary: writes the temporary copy |

Removed, with the Git calls they served:

- `_read` and `_World`, which carried five values from one caller to one function. Three are left, and `_check` reads them
  itself.
- `Past`, which kept old commits' files for the length of a run.

## Decisions

### C1

A fingerprint is the first 12 hex digits of a SHA-256 over the text of the question's tagged regions. Paths and line numbers
stay out of it, so code can move. Whitespace at the end of a region stays out too, because the blank lines below a function
change when its neighbour moves. The order of the regions has no effect, and Windows line endings count as plain ones, so two
checkouts of one commit give the same fingerprint. An override has to name all 12 digits.

Alternatives it beat: the judge's existing `region_hash`: it holds line numbers, so a line added above the code would end the
override. The full 64 digits: too long to copy into a line of text, with nothing gained against accidental change.

### C2

The evidence copy holds every file of the project, except:

- hidden folders at the project's top, other than `.github`: they hold agents' worktrees, credentials and caches
- a subfolder that is a checkout of its own, with a `.git` folder or file in it
- a folder with a `CACHEDIR.TAG` file, which marks a cache
- `node_modules`, virtual environments and a top-level `mutants` folder
- `__pycache__`: Python's saved bytecode names the original paths, so it would make a test look untagged
- files named exactly `.env`, and the project's own `.git` when it is a file
- links to folders, which the walk does not follow

The copy takes in some folders that the scan leaves out, because a test may read `.github`, or a fixture with its own hidden
folder or `openspec/`. The scan in turn reads checkouts and marked caches that are not hidden, and the copy leaves those out.

Alternatives it beat: copying only what the scan reads: such a test fails in the copy, the evidence run stops, and the user has
no setting to fix it.

### C3

`_check` reads the project itself. Its first lines are the current folder, the scan and the record.

Alternatives it beat: keeping `_read` and its class `_World`: a function and a class for three values with one user.

### C4

The assessment record stays at version 2. A saved evidence entry no longer gets a commit and a dirty flag. earnest never read
them back, so entries that have them stay valid.

Alternatives it beat: version 3: it would lock out the previous release for two fields that nothing reads.

## Risks

- **Folders that Git ignored now count.** The scan and the copy take in a folder such as `data/`. Runs get slower, and their
  results stay right unless such a folder holds tags that the scan reads.
- **A test that reads something the copy leaves out fails there.** Examples are a hidden folder at the project's top other than
  `.github`, a `.env` file, a Git submodule and a linked folder. If the test has no tag, the check exits with code 2 and saves
  no evidence. If it has one, its requirement gets an error that says the test fails, although it passes in the project.
  Neither message names what is missing.
- **Tagged code in a visible checkout or a marked cache stops the evidence run** with exit code 2, because the scan reads that
  code and the copy does not hold it.
- **A folder that cannot be read stops the run** with exit code 2 and its name. Skipping it could hide tagged code.
- **Overrides written before this change no longer hold.** One that names a commit of 12 digits is reported as drifted, and
  one of any other length is an error. The judge is asked about each, which costs money with a real model. Where it answers
  "not satisfied", its finding prints the fingerprint to put in place of the commit. Where it is satisfied, the override can
  go.
- **Tests of drift go with `drifted`.** What they protect stays: an edited line, a deleted line, a lost tag and an added region
  each have to change the fingerprint. The new tests cover these four.
