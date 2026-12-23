# Design

This change removes code. What is left is one command, and this file shows the path each kind of check takes through it.

## Maps to

- [Components](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#components): Command surface, Judge, Evidence
  and Reporter lose their AI-DLC and calibration parts. Scanner loses the AI-DLC file rules. ID checks loses the plan rules.
- [File tree](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/structure.md#file-tree): the entries for `plan.py`,
  `evidence.py`, the four deleted feature files, the demo, the skill and `calibration-dev`.
- [D12](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d12) is carried out here.

Git, the EARS check and the present ID form stay until changes 2 and 3 remove them.

## Structure

Source paths are below `packages/earnest/src/earnest/`.

| File | Change |
| --- | --- |
| `plan.py` | Deleted |
| `cli.py` | Keeps `main`, `_main`, `_read` and `_check`. `_analyse` is folded into `_check`, and `_Analysis` is removed ([B1](#b1)). |
| `evidence.py` (new) | `impact.py` renamed, without the coverage map and the test selection. Its `evidence` function becomes `gather` (new). |
| `judge/__init__.py` | Loses `calibrate`, `calibrated`, `uncalibrated`, `slot`, `Row`, `Calibration` and `load_verdicts` |
| `reporter.py` | Loses the six rules, `Impact`, `RunHeader` and the stage, position, plan and assessment fields. The record goes to version 2 ([B2](#b2)). |
| `structural.py` | Loses the `produces` and `frozen` parameters and the check that used `frozen` |
| `adapters/__init__.py` | Loses `record_directories` and `skipped` |
| `git.py`, `index.py` | Lose what only the plan and the impact half called |

Tests and fixtures are below `packages/earnest/tests/`.

| File | Change |
| --- | --- |
| `conftest.py` | A `pytest_bdd_apply_tag` hook (new) accepts tags such as `@earnest-scn-1~1` |
| `features/`, `steps/` | The scenarios in the specs get their ID tag and their new expectations |
| `fixtures/seeded-change/` | Requirements move to `docs/requirements.md`, beside a `docs/scope.md` (new) and a `tests/lockout.feature` (new) that give them a parent ([B3](#b3)) |

Operations that this change adds or alters:

| Operation | Home component | Inputs | Output | Reads or writes |
| --- | --- | --- | --- | --- |
| Check | Command surface | Arguments, the files read | Log, summary, exit code | Writes the record with `--judge` or `--evidence` |
| Gather evidence | Evidence | Project folder, index, levels | Surviving breaks, test results | Writes only its temporary copy |
| Read the record | Reporter | Project folder | The judge's answers and the evidence | Reads a version 1 or version 2 record |

## Runtime

### Plain check

Covers "Every seeded broken link is a finding at its file and line", "An error-level finding fails the check", "Without
--judge the check asks no model", and the second run of "An edit under an evidenced requirement drops it below evidenced
until the evidence check reruns".

```mermaid
sequenceDiagram
  participant main as cli._main
  participant check as cli._check
  participant read as cli._read
  participant index as index.build_index
  participant structural
  participant ears
  participant evidence
  participant reporter
  main->>read: _read()
  read->>read: git.work_tree_files, adapters.scan
  read->>reporter: read_record(root)
  read-->>main: _World
  main->>check: _check(world, args)
  check->>index: build_index(sources)
  check->>structural: traced(index)
  structural-->>check: level of each requirement
  check->>evidence: keys, then evidenced
  evidence-->>check: levels, raised where saved evidence still matches
  check->>structural: check(index)
  check->>ears: findings(index)
  check->>reporter: sarif, summary
  check-->>main: _Result with exit code 0 or 1
```

When Git, a file or the record cannot be read, the error goes straight to `_main`, which prints it and returns 2.

### Judge check

Covers "Against the stub model the judge check reports its findings" and "After the change commit an override at the old
revision expires". The start and the end are those of the plain check.

```mermaid
sequenceDiagram
  participant check as cli._check
  participant judge as judge.judge
  participant cache as judge.Cache
  participant model as judge.Model
  participant reporter
  check->>check: judge.load_model(EARNEST_JUDGE)
  check->>judge: judge(index, levels, model, root, record)
  judge->>judge: overrides(index), with a finding for each expired one
  loop each question of a traced requirement
    alt a standing override answers it
      judge->>judge: drifted(past, index, override, regions)
      judge->>cache: ask(question), only when the code has drifted
    else
      judge->>cache: ask(question)
      cache->>model: ask, when no saved answer matches
    end
  end
  judge-->>check: Judgement with findings, levels and answers
  check->>reporter: write_record(root, record)
```

### Evidence check

Covers "Against the stub model the evidence check reports a surviving mutant in a tagged region", and the first run of "An
edit under an evidenced requirement drops it below evidenced until the evidence check reruns". It follows the judge.

```mermaid
sequenceDiagram
  participant check as cli._check
  participant evidence
  participant tools as pytest and mutmut
  participant reporter
  check->>evidence: gather(root, index, levels)
  evidence->>evidence: copy the work tree
  evidence->>tools: run the tagged tests, then the mutants
  tools-->>evidence: results
  evidence-->>check: Evidence
  check->>evidence: evidence_failed(root, index, proof)
  evidence-->>check: findings
  check->>evidence: entries, merged, keys, evidenced
  evidence-->>check: entries to keep, and levels
  check->>reporter: write_record(root, record)
```

## Layer review

Approved (user, 2026-12-03)

| Path | Layer | What it adds |
| --- | --- | --- |
| All | `_main` | Boundary: arguments in, errors to exit code 2, output out |
| All | `_read` | Boundary: every read of the project happens here, before any paid question |
| All | `_check` | Decision: the order of the parts and the exit code |
| All | `build_index` | Transformation: tags and items into one graph |
| All | `structural`, `ears` | Decision: which findings there are |
| All | `reporter` | Transformation: results into SARIF and text; boundary to the record file |
| Judge | `judge.judge` | Decision: override or model, and the finding for each answer |
| Judge | `Cache` | Decision: reuse a paid answer or ask again |
| Judge | `Model` | Boundary to the model API, or to the stub file in tests |
| Evidence | `gather` | Boundary to pytest and mutmut, in a copy of the project |
| Evidence | `evidence_failed`, `entries`, `merged` | Transformation: results into findings and into what the record keeps |

Removed because it would only pass the call along:

- `_analyse`, which three callers shared. One is left, so its body moves into `_check`.
- `_write_check`, which kept calibration's answers safe during a write. `_check` calls `write_record` itself.

## Decisions

### B1

`_check` does the whole run. Its steps are calls to other modules, in the order the diagrams show.

Alternatives it beat: keeping `_analyse` and `_Analysis`: a function and a ten-field class between one caller and its data.

### B2

The record goes to version 2, which holds only the version, the judge's answers and the evidence, besides keys that other
tools added. A version 1 record is read without its stage, approval, coverage and calibration parts, and the next `--judge` or
`--evidence` run writes version 2. Saved judge answers and evidence stay valid.

Alternatives it beat: keeping version 1: an older earnest would fail on the missing parts with an unclear message, where
version 2 makes it say "update earnest". Asking people to delete the record: they would pay for the same answers again.

### B3

The `seeded-change` fixture gets a small parent chain, a tenet, a goal and a feature with its scenario. earnest still
requires one until change 3 removes those item types, and then the two files go too. A trial run with the chain gave the one
finding that [judge-check](specs/judge-check/spec.md) expects of a plain check.

Alternatives it beat: dropping the parent rule now: it changes the exit scenario's findings, which have to stay the same here.

## Risks

- **Fixture commits change.** The overrides in `seeded-change` name the commit of the fixture, and moving its files gives a new
  one. The tests that pin it are updated in the same task.
- **A large deletion can take a test that still matters with it.** Before a mixed test file is cut, each test in it is sorted
  by the function it calls: a test of a function that stays, stays.
- **Scripts outside this repository may call the removed commands.** They get the usual "invalid choice" message and exit
  code 2.
