# Check Earnest's own package

## Structure

| Operation | Home | Input | Output | Reads or writes |
| --- | --- | --- | --- | --- |
| Record phases and BDD steps | `pytest_observer.py` (new) | pytest's callbacks | Private JSON lines | Writes in the run's temporary folder |
| Measure once | `pytest_runner.run` | Copy, options, binding, test folder | Cases and files named from the project root | Reads the copy |
| Find the test folder | `evidence.test_folder` (new) | Project copy | A folder, or `.` | Reads `earnest.toml` |
| Leave out a hand-run's results | `adapters.mutmut_folders` (new) | Project root | Up to two `mutants` folders | Reads `earnest.toml` |
| Refuse code that cannot be mutated | `evidence.verify_mutable` (new) | Index, levels | Nothing, or exit 2 | Reads `earnest.toml` |
| Name a file from that folder | `evidence.within` (new) | Folder, name | The local name | None |
| Mutate one owner's code | `evidence._python_campaign` | Copy, regions, cases | Mutants named from the project root | Writes in the copy |

`earnest.toml` (new) holds one table, `[pytest]`, with one key, `folder`. Tests: `features/own_package.feature`,
`steps/test_own_package.py`, `unit/test_own_package.py` and `own_package_support.py` (all new) under
`packages/earnest/tests/`.

## Runtime

### Measure and mutate in the test folder

[earnest-scn-169](specs/evidence-check/spec.md#scenario-tests-that-run-nothing-are-gaps-in-earnests-own-package-below-the-top-folder),
[earnest-scn-170](specs/evidence-check/spec.md#scenario-a-test-that-calls-the-observers-code-is-credited-with-it),
[earnest-scn-171](specs/evidence-check/spec.md#scenario-a-package-below-the-top-folder-is-measured-and-mutated-with-its-own-pytest-settings)
and
[earnest-scn-172](specs/evidence-check/spec.md#scenario-an-invalid-folder-setting-stops-the-check-before-any-test-runs).

```mermaid
sequenceDiagram
    participant D as "coverage.discover"
    participant E as "evidence"
    participant R as "pytest_runner.run"
    participant P as "pytest with a private observer"
    D->>E: test_folder(root), before Jest too
    D->>E: test_folder(copy)
    alt The setting is invalid
        E-->>D: EvidenceError, exit 2
    else
        E-->>D: folder
        D->>R: run(copy, options, binding, folder)
        R->>R: _install_observer
        R->>P: start in copy/folder
        Note over P: a collected case outside the folder stops the run, exit 2
        P-->>R: phases, BDD steps and line contexts
        R-->>D: results named from the project root
    end
    Note over D,E: validate stops on a gap, else verify_mutable, the judge and _python_campaign follow
    E->>E: _python_campaign runs mutmut in copy/folder
```

## Layer review

Approved (Claude under owner delegation, 2026-12-22)

| Layer crossed | What it adds |
| --- | --- |
| `discover` to `test_folder` | The one decision where Python tests run, and the refusal of a wrong setting |
| `run` to the private observer | The process boundary, and an origin outside the project |
| `_python_campaign` to `within` | The translation of names for a tool that knows only its own folder |

## Decisions

- **Load the observer from outside the project.** Its file name is random, so no project file can take its place. It beat
  leaving `pytest_runner.py` out of the hits, which would also deny a real test of that file its credit. It beat
  filtering frames, because coverage.py records lines without their callers. It also beat measuring only the call phase:
  the BDD callbacks run inside it.
- **Import nothing of Earnest in the observer.** The project's own `earnest` then loads first when a test imports it, from
  the path that the project's settings give.
- **Name the folder in a file.** Discovery was the alternative. This repository holds several pytest settings, among them
  those of its fixtures, and a rule that picks one would silently leave other tests out. No earlier configuration
  exists to extend.
- **Refuse unknown keys**, so that nobody believes that an evidence rule was switched off.
- **Run in the folder** and translate the names. `-c` and `--rootdir` from the top alone would leave `testpaths` and
  relative paths in tests wrong.

The next decisions come from the independent review of commit `457f650`:

- **Refuse a collected case outside the folder.** pytest can name such a case as if it lay inside, so a namesake could
  stand in for a required test. Refusing the run beat renaming the case, because no linked test may lie there anyway.
- **Leave out `mutants/` in the named folder**, as at the top. mutmut reuses results that it finds there, so an old kill
  could count for weaker tests. The campaign also removes the folder from its copy before it starts.
- **Read the setting twice.** `mutmut_folders` ignores a wrong file, because lint and the input version need a file list
  in any case. `test_folder` refuses the same file before any test runs, also when only Jest runs.
- **Refuse a linked `earnest.toml`.** A dangling link would else count as no file, and the tests would run at the top.
- **Refuse pytest settings above the folder.** pytest would find them, but read `testpaths` from the folder and
  `pythonpath` from the top. In a trial with such settings the tests passed and mutmut then exited 1, so no working
  setup is lost.
- **Check for code outside the folder before the judge**, so that no question is spent on a check that must stop.

## Risks

- Hooks that the project defines, for example in `conftest.py`, run inside a test's measurement. Their lines count as the
  test's hits, and a hook that fails can count as a detected mutation. coverage.py records no caller, so
  [the requirement](specs/evidence-check/spec.md#requirement-earnests-own-observation-of-a-run-is-never-credited) and the
  README state this limit.
- mutmut runs the tests in `mutants/` below the named folder and copies only that folder. Tests that read files above it,
  as some of this repository's do, stop the mutation with exit 2.
- A subprocess that a test starts imports the installed package, which can be the original and not the copy. Its lines
  never count.
- There are no open questions.
