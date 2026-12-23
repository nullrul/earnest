# Tasks

Paths are below `packages/earnest/` unless they start at the repository root. [design.md](design.md) says what each file
gets and loses, and which rule and line each problem is reported with.

## 1. Scenarios

- [x] 1.1 Behaviour: move the requirements of `broken-links` and `seeded-change` from `docs/` to `openspec/specs/`, with new IDs in the specs, code, tests, overrides and saved verdicts. Write the expected findings from the fixtures, before any output exists. Keep `.claude/skills/verify-earnest/scripts/build-fixture.sh` and `_BESIDE` in `tests/conftest.py` in step
- [x] 1.2 Behaviour: write `earnest-scn-12` to `earnest-scn-19` in `spec_lint.feature` with their steps, `earnest-scn-20` in `trace_check.feature`, and `earnest-scn-3~2`, `earnest-scn-4~2`, `earnest-scn-21` and `earnest-scn-22` in `judge_check.feature`. Scenarios 20 and 22 replace the present ones. See each fail because earnest does not read `openspec/specs/` yet

## 2. Reading the specs

- [x] 2.1 Unit: in `test_index.py`, the new ID and tag grammar: well-formed IDs, a missing revision, a wrong kind, upper case, a leading zero, and the old form `[impl->req~login~1]`, each with its fix. See them fail
- [x] 2.2 Unit: in `test_specs.py`, one test for each rule of [C1](design.md#c1) to [C4](design.md#c4) and each row that the Spec reader finds in the problem table of "Structure", with `Needs:` and `Override:` lines, code fences, and an unreadable folder. See them fail
- [x] 2.3 Write `specs.py`, and move the Markdown half of `index.py` and the fence reader into it. Check with `test_index.py` and `test_specs.py`
- [x] 2.4 Unit: in `test_adapters.py`, the scan reads only Python and TypeScript files, and still reads a file whose only tag has no revision. See them fail, then change `adapters/__init__.py` and delete `adapters/markdown.py` and `adapters/gherkin.py` with their tests

## 3. Checks, judge and evidence

- [x] 3.1 Unit: in `test_structural.py`, repeated numbers, another project's name, gaps by `Needs:`, and tags at an older or newer revision. See them fail, then change `structural.py`, the rules in `reporter.py` and `cli.py`. Check with `earnest-scn-12` to `earnest-scn-20`
- [x] 3.2 Unit: in `test_judge.py`, the question holds the statement as written, less its key lines, and a requirement without SHALL or MUST outside a code fence gets no question. See them fail, then change `judge/` and delete `ears.py` with its tests. Check with `earnest-scn-3`, `earnest-scn-4`, `earnest-scn-21` and `earnest-scn-22`
- [x] 3.3 Change `evidence.py` to the test tags `utest` and `itest`. Check with `test_evidence.py` and `earnest-scn-6`
- [x] 3.4 Report each deleted test and the behaviour it covered. Check that `make lint` and `make test` pass

## 4. Comparing with OpenSpec

- [x] 4.1 Integration: in `test_openspec_cli.py`, the OpenSpec CLI at the version in `mise.toml` finds the same requirements, with the same scenarios, as `specs.py`, in this repository's main specs and in a spec with code fences and a heading without "Requirement:" ([C6](design.md#c6)). See it fail when one requirement is left out
- [x] 4.2 Have the test job in `.github/workflows/ci.yml` install that version with npm. Check with `make lint-file` on the file, and run the same install command in a temporary folder

## 5. Guidance

- [x] 5.1 Update `README.md`, `CLAUDE.md` and the `verify-earnest` skill to requirements in OpenSpec and the new IDs, with a short list of what to change when upgrading. Check that each command and script the guidance names runs, and that `make lint-file` passes on each changed file

## 6. Definition of done

- [x] 6.1 All BDD scenarios of this change have been run and are green, the exit scenario included, with the command, output and exit code shown
- [x] 6.2 All tests, lint and type checks pass
- [x] 6.3 Every spec scenario has a passing test
- [x] 6.4 The diff has been reviewed for defects and simplified, and every finding is fixed
- [x] 6.5 The `openspec-verify-change` skill has been run on the final diff, its critical issues and warnings are fixed, and the call paths match "Runtime" in [design.md](design.md)
- [x] 6.6 Learnings are recorded

## 7. Review fixes

- [x] 7.1 `specs.py`: closing hashes come off every heading, so `## Requirements ##` opens the section, and a body ends at the next heading of the fourth level or above, as in OpenSpec. Both shapes are in the spec of `test_openspec_cli.py`, which OpenSpec 2.2.0 confirms. Check with `test_specs.py` and `test_openspec_cli.py`
- [x] 7.2 `structural.py`: a later duplicate with another project's name gets the one `duplicate` finding; the advice for a link to a number whose item has another project's name agrees with that item's own finding; the finding for a tag on a scenario names no `Needs:` line. Check with `test_structural.py`
- [x] 7.3 `specs.py` and `evidence.py`: an `Override:` line and a test tag name the project of their item. Check with `test_specs.py` and `test_evidence.py`
- [x] 7.4 `specs.py`: an ID line without a valid revision keeps its number, a symlinked `spec.md` is read like any spec, and a link to nothing stops the read like an unreadable file. Check with `test_specs.py`
- [x] 7.5 Tests for rules that had none: a fence closing, backticks in an info string, the project from the main specs alone, a requirement with no ID, SHALL in an override, a lone token with no mark, a file directly in `changes/`, scenario levels, text that is no heading, CRLF in the statement, a key line in a fence below a scenario, and the kind of an ID to move up. Each fails when its rule is broken. Check with `test_specs.py`
- [x] 7.6 Simplify `_needs`, drop a parameter case that never ran and a test that repeated others, and say "heading" in the docstrings of `located` and `not_satisfied`. Check with `make lint` and `make test`

A lone carriage return is not read as a line end: it would move every later line from the count that Git keeps, which
`test_bytes_that_are_not_utf_8_or_a_lone_carriage_return_move_no_line` pins. OpenSpec splits there, so a spec that uses
carriage returns alone reads as one line.

## 8. Verification fixes

- [x] 8.1 `structural.py`: each finding about a requirement or scenario with an ID shows its heading beside the ID, as [D11](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d11) says. `index.py` and `specs.py` keep the heading's name for it. Check with `test_structural.py` and `test_specs.py`
- [x] 8.2 `index.py`: `Id.of` gives an ID the project's name. The fixes for a gap, for a tag at another revision and for an override under an item with a mistyped project use it, like those that already named the project. Check with `test_structural.py` and `test_specs.py`
- [x] 8.3 `specs.py`: an ID line in capitals, or with zeros before its number, keeps its number from being given to a block with no ID. Check with `test_specs.py`
- [x] 8.4 `specs.py`: a link at `openspec/specs/` is followed, as OpenSpec follows it, and a `spec.md` linked to a pipe holds no text and is not waited for. Check with `test_specs.py`
- [x] 8.5 [C2](design.md#c2) and the docstrings of `specs.py` state where the reader differs from OpenSpec, the diagram in [Checking the IDs](design.md#checking-the-ids) has the order and the names of the code, and "Upgrading" in `README.md` says what an override needs. Check with `make lint-file`

One finding stays as it is. When a block with another project's name comes before a correct one with the same number,
the later, correct one is reported as the duplicate, as the rules in [design.md](design.md) say. Each such finding is an
error, so nothing passes unseen.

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
