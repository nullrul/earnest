# Structure

The [architecture](architecture.md) defines behavior and permissions. This is the target layout after the
build changes. Each line names a responsibility. Paths start at the project root.

Revised (Claude under owner delegation, 2026-12-22): added `pytest_observer.py` and `earnest.toml`.

## File tree

```text
.
├─ Makefile                        (edit) Run project lint from the root.
├─ earnest.toml                    (new)  Name the folder in which pytest and mutmut run.
├─ scripts/lint-specs.sh           (new)  Lint main, or each open change applied to it.
├─ .pre-commit-config.yaml         (edit) Check links before commit.
├─ .github/workflows/ci.yml        (edit) Run the same file checks in CI.
├─ README.md                       (edit) Document usage and upgrades.
├─ CLAUDE.md                       (edit) Align repository guidance.
├─ .claude/skills/verify-earnest/  (edit) Exercise the CLI with offline fixtures.
├─ openspec/specs/                 (edit) Receive approved deltas on archive.
├─ packages/earnest/
│  ├─ pyproject.toml               (edit) Retire the SDK dependency.
│  ├─ uv.lock                      (edit) Keep the resolved dependencies aligned.
│  ├─ src/earnest/
│  │  ├─ cli.py                    (edit) Coordinate commands and exit codes.
│  │  ├─ specs.py                  (edit) Read the scope, locations and prior text.
│  │  ├─ changes.py                (new)  Apply one change’s deltas and flag conflicts.
│  │  ├─ adapters/
│  │  │  ├─ __init__.py            (edit) Walk one project, including untagged files.
│  │  │  ├─ python.py              (keep) Read Python tags without running tests.
│  │  │  ├─ typescript.py          (edit) Read TypeScript tags and declaration positions statically.
│  │  │  └─ gherkin.py             (new)  Read every BDD scenario, even untagged ones.
│  │  ├─ index.py                  (edit) Link stable IDs, parents and test locations.
│  │  ├─ structural.py             (edit) Decide link errors and pending findings.
│  │  ├─ pytest_runner.py          (new)  Read pytest outcomes and line contexts.
│  │  ├─ pytest_observer.py        (new)  Observe pytest cases from a copy outside the project.
│  │  ├─ jest_runner.py            (new)  Map Jest cases to TypeScript source lines.
│  │  ├─ jest_bridge.cjs           (new)  Run Jest and reconcile case results.
│  │  ├─ jest_environment.cjs      (new)  Observe Jest bodies and feature steps.
│  │  ├─ jest_source.cjs           (new)  Resolve original TypeScript spans.
│  │  ├─ coverage.py               (edit) Attribute lines and compare coverage gaps.
│  │  ├─ evidence.py               (edit) Require passing cases and assess mutations.
│  │  ├─ judge/
│  │  │  ├─ __init__.py            (edit) Validate verdicts and apply overrides.
│  │  │  ├─ change.py              (edit) Compare inputs and apply reuse rules.
│  │  │  ├─ change.txt             (keep) Ask whether the obligation changed.
│  │  │  ├─ prompt.txt             (edit) Ask about the statement and all scenarios.
│  │  │  └─ claude_code.py         (new)  Send a bounded request to Claude Code.
│  │  ├─ reporter.py               (edit) Write reports and compatible assessments.
│  │  ├─ supervisor.py             (new)  Track attempts, deadlines and completion.
│  │  ├─ outputs.py                (new)  Check fresh artifacts independently.
│  │  └─ lean.py                   (new)  Check the theorem and evidence versions.
│  └─ tests/
│     ├─ features/                 (edit) Specify observable CLI behavior.
│     ├─ steps/                    (edit) Bind each feature to its steps.
│     ├─ fixtures/                 (edit) Keep disposable projects isolated.
│     ├─ unit/                     (edit) Exercise each decision in isolation.
│     └─ integration/              (edit) Exercise runner and command boundaries.
└─ examples/capacity-counter/
   ├─ openspec/specs/remaining-capacity/spec.md  (keep) Preserve the approved four scenarios.
   ├─ IndependentCases.json        (new)  Record expectations from the spec alone.
   ├─ validate.py                  (new)  Derive and challenge a candidate contract.
   ├─ frozen-v1/
   │  ├─ Contract.lean             (new)  Preserve the reviewed contract.
   │  └─ validation.json           (new)  Bind its inputs, review and challenges.
   ├─ Counter.lean                 (new)  Define the counter used in proof and tests.
   ├─ prove.py                     (new)  Generate a proof for the frozen contract.
   └─ tests/
      ├─ remaining.feature         (new)  Use the original titles and scenario IDs.
      └─ test_counter.py           (new)  Run the executable for every required case.
```

## Module boundaries

| Path | Responsible for | Component |
| --- | --- | --- |
| `earnest.toml` (new) | The one folder in which pytest and mutmut run | Runners |
| `src/earnest/cli.py` | Arguments, the `lint` and `check` commands, the order of one run, the exit code | Command surface |
| `src/earnest/adapters/__init__.py` | Walking the project folder, leaving out the folders of [D6](architecture.md#d6) and [D9](architecture.md#d9), and giving each file to its reader | Scanner |
| `src/earnest/adapters/gherkin.py` | Tags and the start of each scenario in a `.feature` file | Scanner |
| `src/earnest/adapters/python.py`, `typescript.py` | Comments that can hold a tag and TypeScript case positions | Scanner |
| `src/earnest/specs.py` | Read main specs and one selected delta, retain locations and obtain verified prior text ([D9](architecture.md#d9)) | Spec reader |
| `src/earnest/changes.py` (new) | Resolve changes in memory, retain IDs and report source conflicts | Resolver |
| `src/earnest/index.py` | The value types, the ID grammar, the test tag grammar, and the graph that joins specs with tags | Index |
| `src/earnest/structural.py` | Every finding of the lint step, decided from the index | ID checks |
| `src/earnest/judge/` | The question, the model call, saved answers, judged texts and overrides; calls `specs.py` for old spec text; gets the code regions from `cli.py` | Judge |
| `src/earnest/judge/change.py`, `change.txt` | New in change 4: the judged text and its digest, the comparison with the record entry, region pairs and diffs; the prompt for the change question | Judge |
| `src/earnest/pytest_runner.py`, `jest_runner.py` (new) | Return current case outcomes and measured original lines | Runners |
| `src/earnest/pytest_observer.py` (new) | Record the feature, binding and step sources of each pytest execution | Runners |
| `src/earnest/jest_bridge.cjs`, `jest_environment.cjs`, `jest_source.cjs` (new) | Observe individual Jest cases and original locations inside the Node process | Runners |
| `src/earnest/coverage.py` | Attribute shared lines, report current gaps and compare prior scenario coverage | Coverage |
| `src/earnest/evidence.py` | Check required passes before judgment, then assess mutations | Evidence |
| `src/earnest/judge/claude_code.py` (new) | Invoke installed Claude Code once per required pair and reject invalid responses | Judge |
| `src/earnest/supervisor.py` (new) | Bind attempts to deadlines and decide completion independently | Supervisor |
| `src/earnest/outputs.py`, `lean.py` (new) | Verify current artifacts and check a proof against the frozen contract and executable | Output validator |
| `src/earnest/reporter.py` | Findings and their levels, SARIF, the summary and compatible assessment history | Reporter |
| `tests/features/spec_lint.feature` | IDs and the match between spec and BDD scenarios | |
| `tests/features/open_changes.feature` (new) | Deltas over main specs, unfinished and finished changes | |
| `tests/integration/test_openspec_cli.py` | Comparing `specs.py` with the pinned OpenSpec CLI ([D1](architecture.md#d1)) | |

## Layout decisions

### L1

The package keeps its flat layout: one module for each component, and a folder only where a component has several files.
The spec reader parses files and passes deltas to a pure resolver.

Alternatives it beat: an `openspec/` package inside `earnest` with a file each for main specs, deltas and tasks: three
small files that always change together. Extending `adapters/markdown.py`: an adapter reads one file on its own, and the
effective specs need all spec files at once.

### L2

`evidence.py` retains the mutation checks after removal of impact analysis.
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

Keep the existing `coverage.py` for attribution and history across both languages ([D17](architecture.md#d17)).
Separate runners isolate the case and source formats of pytest and Jest. A single decision in `evidence.py`
applies the same mandatory rule to both. Combining runner details and policy in one module would couple
each instrument change to the decision about what counts as a pass.
