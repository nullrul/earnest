# Structure

Where the parts of [architecture.md](architecture.md) live on disk once every build change is archived.

## File tree

Unmarked files stay as they are. `pkg/` stands for `packages/earnest/`.

```text
.
├── .github/workflows/ci.yml              edited   runs the lint step; the test job gets the OpenSpec CLI
├── .pre-commit-config.yaml               edited   runs the lint step
├── CLAUDE.md                             edited   change 9: code carries no tag
├── README.md                             edited   change 9: no `[impl->...]`; code is the lines the tests run
├── Makefile                              edited   target for the lint step
├── .claude/skills/verify-earnest/
│   ├── SKILL.md                          edited
│   ├── features/README.md                edited
│   ├── features/check.md                 edited
│   ├── features/judge.md                 edited   change 9: the run order of `earnest check`
│   ├── features/check-stage.md           deleted
│   ├── features/plan.md                  deleted
│   └── scripts/build-fixture.sh          edited
├── docs/demo/
│   ├── m6-calibrate.md                   deleted
│   └── m6-calibrate.sh                   deleted
├── openspec/
│   ├── config.yaml                       edited   the ID rule for specs; change 4 drops `~N` from it and edits no other rule; change 9 rewrites the note on override fingerprints, with the user's approval
│   └── specs/<capability>/spec.md        new      earnest's own requirements, added by the build changes; change 9 rewords those that name tagged code
└── pkg/
    ├── src/earnest/
    │   ├── cli.py                        edited   change 9: the test run, then the judge, then mutmut
    │   ├── specs.py                      new      also the one git call: old spec text ([D9](architecture.md#d9)); change 9: a `Needs:` line without `impl`
    │   ├── index.py                      edited   change 9: `impl` leaves the tag types
    │   ├── structural.py                 edited   change 9: a requirement needs its tests; the code hint goes
    │   ├── reporter.py                   edited
    │   ├── evidence.py                   renamed  from impact.py, without the impact half; change 9: the per-test coverage run and the code regions ([D17](architecture.md#d17))
    │   ├── judge/__init__.py             edited   change 9: code regions from the test run
    │   ├── judge/prompt.txt              edited   change 9: the code that the tests run, not tagged code
    │   ├── judge/change.py               new      the judged text and its digest, the comparison with the record entry, region pairs and diffs, added by change 4; change 9 pairs the code regions of the test run
    │   ├── judge/change.txt              new      its prompt, added by change 4
    │   ├── adapters/__init__.py          edited
    │   ├── adapters/gherkin.py           edited   deleted by change 3, brought back by change 6
    │   ├── adapters/python.py
    │   ├── adapters/typescript.py
    │   ├── adapters/markdown.py          deleted
    │   ├── ears.py                       deleted
    │   ├── git.py                        deleted
    │   └── plan.py                       deleted
    └── tests/                            change 9 removes every `[impl->...]` that a test writes as data
        ├── conftest.py                   edited   accepts ID tags; copies a fixture without Git
        ├── sarif.py                      edited
        ├── features/
        │   ├── spec_lint.feature         new      change 9: a `Needs:` line without `impl`
        │   ├── open_changes.feature      new
        │   ├── trace_check.feature       edited
        │   ├── judge_check.feature       edited
        │   ├── evidence_check.feature    edited   change 9: its exit scenario
        │   ├── calibration_gate.feature  deleted
        │   ├── stage_status.feature      deleted
        │   ├── task_change.feature       deleted
        │   └── unit_status.feature       deleted
        ├── steps/                        one test_<feature>.py for each feature file, new, edited or deleted with it
        ├── integration/
        │   ├── test_openspec_cli.py      new
        │   ├── test_check.py             edited
        │   ├── test_judge_check.py       edited
        │   ├── test_evidence_check.py    edited
        │   ├── test_seeded_change.py     edited
        │   ├── test_calibration_gate.py  deleted
        │   ├── test_stage.py             deleted
        │   └── test_task_change.py       deleted
        ├── unit/                         one test file for each module, new, edited, renamed or deleted with it
        └── fixtures/
            ├── broken-links/             edited   docs/ becomes openspec/; change 9 removes its `[impl->...]`
            ├── seeded-change/            edited   the AI-DLC records become openspec/; units/ and task/ are deleted; change 9 removes its `[impl->...]` and renews its override fingerprints
            └── calibration-dev/          deleted
```

## Module boundaries

| Path | Responsible for | Component |
| --- | --- | --- |
| `src/earnest/cli.py` | Arguments, the `lint` and `check` commands, the order of one run, the exit code | Command surface |
| `src/earnest/adapters/__init__.py` | Walking the project folder, leaving out the folders of [D6](architecture.md#d6) and [D9](architecture.md#d9), and giving each file to its reader | Scanner |
| `src/earnest/adapters/gherkin.py` | Tags and the start of each scenario in a `.feature` file | Scanner |
| `src/earnest/adapters/python.py`, `typescript.py` | Comments that can hold a tag | Scanner |
| `src/earnest/specs.py` | Main specs, deltas and task lists in; effective specs and reading problems out; the only Git call: old spec text, one batched `git cat-file --batch` process for each check and one `git rev-parse --verify HEAD`, through `subprocess` ([D9](architecture.md#d9)) | Spec reader |
| `src/earnest/index.py` | The value types, the ID grammar, the test tag grammar, and the graph that joins specs with tags | Index |
| `src/earnest/structural.py` | Every finding of the lint step, decided from the index | ID checks |
| `src/earnest/judge/` | The question, the model call, saved answers, judged texts and overrides; calls `specs.py` for old spec text; gets the code regions from `cli.py` | Judge |
| `src/earnest/judge/change.py`, `change.txt` | New in change 4: the judged text and its digest, the comparison with the record entry, region pairs and diffs; the prompt for the change question | Judge |
| `src/earnest/evidence.py` | The temporary copy, the one test run with per-test coverage, the code regions ([D17](architecture.md#d17)), the mutation run and its findings | Evidence |
| `src/earnest/reporter.py` | Findings and their levels, SARIF, the summary and the record file, which is committed to the repository | Reporter |
| `tests/features/spec_lint.feature` | IDs and the match between spec and BDD scenarios | |
| `tests/features/open_changes.feature` | Deltas over main specs, unfinished and finished changes | |
| `tests/integration/test_openspec_cli.py` | Comparing `specs.py` with the pinned OpenSpec CLI ([D1](architecture.md#d1)) | |

## Layout decisions

### L1

The package keeps its flat layout: one module for each component, and a folder only where a component has several files.
The spec reader is one new module, `specs.py`.

Alternatives it beat: an `openspec/` package inside `earnest` with a file each for main specs, deltas and tasks: three
small files that always change together. Extending `adapters/markdown.py`: an adapter reads one file on its own, and the
effective specs need all spec files at once.

### L2

`impact.py` becomes `evidence.py`, because the impact half is removed and the evidence half is what stays.
`structural.py` keeps its name, because its job stays the same.

Alternatives it beat: keeping `impact.py`: the name would describe removed behaviour.

### L3

Each fixture project holds its own `openspec/` folder, so this repository's lint run leaves it out ([D6](architecture.md#d6)).
The fixtures keep their names and their code.

Alternatives it beat: new fixtures beside the old ones: the scenarios that stay would need new expected lines for no gain.

### L4

The lint step runs from the repository's top folder, where `openspec/` is. It covers `packages/earnest` from there.

Alternatives it beat: an `openspec/` folder inside `packages/earnest`: the changes and the specs would live in two places.

### L5

The per-test coverage run and the region rule live in `evidence.py` ([D17](architecture.md#d17)). That module already
makes the temporary copy and runs pytest in it, and `impact.py`, its earlier name, held the coverage map before.

Alternatives it beat: a coverage module (new) beside it: a second module that shares the copy with `evidence.py` and
holds one rule.
