# Tasks

Paths are below `packages/earnest/` unless they start at the repository root. [design.md](design.md) says what each file
gets and loses, and which rule and line each problem is reported with.

## 1. Scenarios

- [ ] 1.1 Behaviour: move the requirements of `broken-links` and `seeded-change` from `docs/` to `openspec/specs/`, with new IDs in the specs, code, tests, overrides and saved verdicts. Write the expected findings from the fixtures, before any output exists. Keep `.claude/skills/verify-earnest/scripts/build-fixture.sh` and `_BESIDE` in `tests/conftest.py` in step
- [ ] 1.2 Behaviour: write `earnest-scn-12` to `earnest-scn-19` in `spec_lint.feature` with their steps, `earnest-scn-20` in `trace_check.feature`, and `earnest-scn-3~2`, `earnest-scn-4~2`, `earnest-scn-21` and `earnest-scn-22` in `judge_check.feature`. Scenarios 20 and 22 replace the present ones. See each fail because earnest does not read `openspec/specs/` yet

## 2. Reading the specs

- [ ] 2.1 Unit: in `test_index.py`, the new ID and tag grammar: well-formed IDs, a missing revision, a wrong kind, upper case, a leading zero, and the old form `[impl->req~login~1]`, each with its fix. See them fail
- [ ] 2.2 Unit: in `test_specs.py`, one test for each rule of [C1](design.md#c1) to [C4](design.md#c4) and each row that the Spec reader finds in the problem table of "Structure", with `Needs:` and `Override:` lines, code fences, and an unreadable folder. See them fail
- [ ] 2.3 Write `specs.py`, and move the Markdown half of `index.py` and the fence reader into it. Check with `test_index.py` and `test_specs.py`
- [ ] 2.4 Unit: in `test_adapters.py`, the scan reads only Python and TypeScript files, and still reads a file whose only tag has no revision. See them fail, then change `adapters/__init__.py` and delete `adapters/markdown.py` and `adapters/gherkin.py` with their tests

## 3. Checks, judge and evidence

- [ ] 3.1 Unit: in `test_structural.py`, repeated numbers, another project's name, gaps by `Needs:`, and tags at an older or newer revision. See them fail, then change `structural.py`, the rules in `reporter.py` and `cli.py`. Check with `earnest-scn-12` to `earnest-scn-20`
- [ ] 3.2 Unit: in `test_judge.py`, the question holds the statement as written, less its key lines, and a requirement without SHALL or MUST outside a code fence gets no question. See them fail, then change `judge/` and delete `ears.py` with its tests. Check with `earnest-scn-3`, `earnest-scn-4`, `earnest-scn-21` and `earnest-scn-22`
- [ ] 3.3 Change `evidence.py` to the test tags `utest` and `itest`. Check with `test_evidence.py` and `earnest-scn-6`
- [ ] 3.4 Report each deleted test and the behaviour it covered. Check that `make lint` and `make test` pass

## 4. Comparing with OpenSpec

- [ ] 4.1 Integration: in `test_openspec_cli.py`, the OpenSpec CLI at the version in `mise.toml` finds the same requirements, with the same scenarios, as `specs.py`, in this repository's main specs and in a spec with code fences and a heading without "Requirement:" ([C6](design.md#c6)). See it fail when one requirement is left out
- [ ] 4.2 Have the test job in `.github/workflows/ci.yml` install that version with npm. Check with `make lint-file` on the file, and run the same install command in a temporary folder

## 5. Guidance

- [ ] 5.1 Update `README.md`, `CLAUDE.md` and the `verify-earnest` skill to requirements in OpenSpec and the new IDs, with a short list of what to change when upgrading. Check that each command and script the guidance names runs, and that `make lint-file` passes on each changed file

## 6. Definition of done

- [ ] 6.1 All BDD scenarios of this change have been run and are green, the exit scenario included, with the command, output and exit code shown
- [ ] 6.2 All tests, lint and type checks pass
- [ ] 6.3 Every spec scenario has a passing test
- [ ] 6.4 The diff has been reviewed for defects and simplified, and every finding is fixed
- [ ] 6.5 The `openspec-verify-change` skill has been run on the final diff, its critical issues and warnings are fixed, and the call paths match "Runtime" in [design.md](design.md)
- [ ] 6.6 Learnings are recorded

## Scope paths

```json
[
  "packages/earnest/src/",
  "packages/earnest/tests/",
  "README.md",
  "CLAUDE.md",
  ".claude/skills/verify-earnest/",
  ".github/workflows/ci.yml",
  "openspec/config.yaml",
  "openspec/changes/",
  "openspec/specs/"
]
```
