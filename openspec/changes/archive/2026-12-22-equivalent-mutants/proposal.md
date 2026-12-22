# Proposal

Depends on: none

## Why

Some mutants behave exactly like the original code, so no test can kill them. Such a mutant keeps a requirement from
the evidenced level and the check at exit 1, whatever tests the maintainer adds. Whether two programs are equal cannot be
decided in general, so a proof is no way out. The maintainer needs to see both versions, say that they are equal, and have
the judge check that claim.

## What Changes

- The finding of a surviving mutant shows what the mutant changes and prints the line that marks it as equivalent.
- An `Equivalent:` line in a requirement's text marks one surviving mutant, with a reason.
- `earnest check` asks the judge one question for each marked survivor: are the two versions functionally equivalent?
  Only a confirmed mark stops the mutant from counting.
- Confirmed marks stay in every report as notes, and the summary counts them.

## Who it is for

The [repo maintainer, coding agent and CI pipeline](/openspec/changes/archive/2026-12-22-openspec-only-0-design/proposal.md#who-it-is-for)
in `openspec-only-0-design`.

## Success criteria

### SC1

A requirement whose only survivor is marked and confirmed reaches evidenced, and the check exits 0 with a note.

### SC2

A marked survivor whose answer is negative, missing or malformed still counts, and the report says why.

### SC3

An edit to the marked code voids the mark. Another judge, or an edit elsewhere in the file, voids only the saved answer.

### SC4

Lint shows each confirmed mark, asks no judge and withdraws the credit when the mark or the file changes.

## Scope

- One mark for one mutant of one requirement, in the specs.
- Survivors of mutmut in Python code and of the Jest campaign in TypeScript code.
- The stub judge and Claude Code, under the existing rules: one bounded request, no retry, the subscription login only.

## Future directions

- Show the judge the definitions that the marked code imports.

## Exit scenario

Feature approved (owner request, 2026-12-22)

Specs approved (Claude under owner delegation, 2026-12-22)

[A confirmed mark stops one equivalent mutant from counting](specs/judge-check/spec.md#scenario-a-confirmed-mark-stops-one-equivalent-mutant-from-counting)
in `judge-check`. From the repository root, run the scenario in `test_equivalent_mutants.py` (new):

```bash
uv run --project packages/earnest pytest packages/earnest/tests/steps/test_equivalent_mutants.py -k confirmed_mark_stops
```

Expect pytest exit 0 and one passing scenario.

## Capabilities

### Modified Capabilities

- `judge-check` gains the equivalence mark, its question and its report.
- `local-completion` leaves an attempt incomplete when the saved assessment changed before the check.

## Impact

A project without marks keeps its results, exit codes and saved assessment. Its survivor findings get longer. A line
that starts with `Equivalent:` in a requirement's text is now a key line. No dependency is added.
