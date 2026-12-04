# check

`earnest check` reads the files below the folder it runs in, which is the project's top folder. It leaves out hidden folders, `node_modules`, `build`, `dist`, virtual environments, a top-level `mutants` folder and folders that hold an `openspec/` folder. It reads the requirements and scenarios of every `spec.md` below `openspec/specs/`, traces requirements to code and tests, and reports findings as SARIF 2.1.0 on stdout with a summary on stderr. Without `--judge` it asks no model.

## Sub-features

- `check-trace` reports each requirement's trace level in the stderr summary.
- `check-finding` reports a finding as a SARIF result with a `ruleId` and `level`.
- `check-exit` exits 0 when no finding is error-level.
- `check-no-record` leaves no `.earnest/` in a project it only checks.
- `check-no-specs` exits 2 in a folder with no main spec and no open change.

## How to get to it (user POV)

- Run `uv run --quiet --project <repo>/packages/earnest earnest check` inside the project's top folder, which holds `openspec/specs/`.

## Driving it with run-earnest.sh

Preconditions: a `build-fixture.sh` folder, `EARNEST_JUDGE` unset.

- **Run.** `run-earnest.sh "$REPO" "$EV" check check`. The helper prints `exit=0`, and `check.exit` holds `0`.
- **Summary.** `check.stderr` starts `traced 100%, judged 0%, evidenced 0%; requirements: 3`, has the lines `checkout-req-1~1: traced`, `checkout-req-2~1: traced`, `checkout-req-3~1: traced`, and ends `findings: 0, errors: 0`.
- **SARIF.** `check.stdout` has `version` `2.1.0` and no results.
- **No record.** `ls -a "$REPO"` shows no `.earnest/` and the stderr has no `record:` line.
- **No specs.** In a new empty folder `$D` with one file `src/a.py`, `run-earnest.sh "$D" "$EV" nospecs check` exits `2`, with empty stdout and stderr `earnest: this folder has no OpenSpec specs or changes: earnest needs a spec in `openspec/specs/` or a change in `openspec/changes/``. Adding `openspec/changes/c/proposal.md` makes it exit `0` with `requirements: 0`.

## Gotchas

- The bare fixture is clean: any finding is a failure of this recipe.
- Exit 0 with a warning is correct; only an error-level finding exits 1.
- Run earnest in the project's top folder; `run-earnest.sh` does.
