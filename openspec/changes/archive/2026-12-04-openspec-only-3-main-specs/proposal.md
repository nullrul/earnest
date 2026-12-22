# Proposal

Part of [openspec-only-0-design](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design.md), as change 3 of its
[Change sequence](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design.md#change-sequence).

Depends on: openspec-only-1-remove-ai-dlc

## Why

earnest passes over an OpenSpec requirement without a word, because it reads requirements only in its own notation. A team
that plans with OpenSpec gets no check at all on its specs. After this change the main specs are where earnest finds the
requirements, and every broken ID and every missing piece of code or test is reported there.

## What Changes

- earnest reads its requirements and their scenarios from the main specs in `openspec/specs/`.
- **BREAKING**: an ID is written `shop-req-12~1`, in place of `req~login~1`. Tags in code and tests name that ID, as in
  `[impl->shop-req-12~1]`.
- A requirement or scenario with a missing, malformed or repeated ID is an error. The finding for a missing ID gives the
  ID to write.
- **BREAKING**: a requirement needs a statement with SHALL or MUST, and at least one scenario. This replaces the check that
  a requirement is one EARS sentence, and the judge reads that statement.
- **BREAKING**: an ID line in any other Markdown file has no effect. The other item types (tenets, goals, features, designs,
  units and tasks) and the lines that link them are gone.
- **BREAKING**: in a folder with no main spec and no open change, the check says so and exits with code 2.

## Who it is for

The repo maintainer, the coding agent and the CI pipeline, as the
[design change](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#who-it-is-for) defines them.

## Success criteria

This change serves these criteria of the design change, for the main specs:
[SC1](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#sc1),
[SC4](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#sc4),
[SC5](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#sc5),
[SC6](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#sc6) and
[SC8](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#sc8).

The existing scenario
[earnest-scn-6](/openspec/specs/evidence-check/spec.md#scenario-against-the-stub-model-the-evidence-check-reports-a-surviving-mutant-in-code-its-tagged-test-executes)
proves [SC4](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#sc4) once its project keeps its requirements in OpenSpec.

## Scope

- Requirements and scenarios of the main specs, in every capability folder.
- Tags for code (`impl`), unit tests (`utest`) and integration tests (`itest`), and the `Needs:` and `Override:` lines of a
  requirement.
- The IDs in open changes and the archive, read only to find the next free number.
- The test fixtures, moved to OpenSpec, and the guidance that shows the old IDs.

## Future directions

Change 4 checks the requirements of open changes. Change 5 reads the tags in `.feature` files and matches them with the spec
scenarios; until then those tags have no effect. Change 6 gives the scenarios to the judge.

## Exit scenario

Specs approved (user, 2026-12-03)

"Every broken ID and every gap in the main specs is a finding at its file and line", in the capability `spec-lint`. From
`packages/earnest`:

```bash
uv run pytest tests/steps/test_spec_lint.py -k every_broken_id_and_every_gap
```

## Capabilities

### New Capabilities

- `spec-lint`: the main specs as the source of requirements, their IDs, and what each requirement needs

### Modified Capabilities

- `trace-check`: every finding names the change that fixes it
- `judge-check`: the judge reads the SHALL statement, in place of an EARS sentence

## Impact

- **Code**: in `packages/earnest/src/earnest/`, `specs.py` (new) reads the main specs. `ears.py` and `adapters/markdown.py`
  are deleted. `index.py`, `structural.py`, `adapters/`, `judge/`, `evidence.py` and `cli.py` follow the new IDs.
- **Tests**: `spec_lint.feature` (new), with its steps. The fixtures keep their requirements in `openspec/`.
- **Guidance**: `README.md`, `CLAUDE.md` and the `verify-earnest` skill show the new IDs.
- **Users**: requirements move into OpenSpec specs, and each gets a new ID, as do the tags that name it. Saved answers and
  evidence belong to the old IDs, so the next `--judge` run asks every question again, which costs money with a real
  model. Tags are part of the fingerprinted text, so each override needs a new fingerprint as well as the new ID.
- **This repository**: its own code and tests get their tags in change 7, so `earnest check` reports its main specs as
  untested until then. No hook or CI step runs it before that.
