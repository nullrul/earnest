# check

`earnest check` reads the repo's work tree (tracked files plus untracked files that are not ignored), traces requirements to code and tests, and reports findings as SARIF 2.1.0 on stdout with a summary on stderr. Without `--judge` it asks no model.

## Sub-features

- `check-trace` reports each requirement's trace level in the stderr summary.
- `check-finding` reports a finding as a SARIF result with a `ruleId` and `level`.
- `check-exit` exits 0 when no finding is error-level.
- `check-no-record` leaves no `.earnest/` in a repo it only checks.

## How to get to it (user POV)

- Run `uv run --quiet --project <repo>/packages/earnest earnest check` inside a committed repo that holds requirements Markdown.

## Driving it with run-earnest.sh

Preconditions: `build-fixture.sh` repo at `f2cc9e4`, `EARNEST_JUDGE` unset.

- **Run.** `run-earnest.sh "$REPO" "$EV" check check`. The helper prints `exit=0`, and `check.exit` holds `0`.
- **Summary.** `check.stderr` starts `traced 100%, judged 0%, evidenced 0%; requirements: 3`, has the lines `req~audit-log~1: traced`, `req~lockout-notice~1: traced`, `req~rate-limit~1: traced`, and ends `findings: 0, errors: 0`.
- **SARIF.** `check.stdout` has `version` `2.1.0` and no results.
- **No record.** `ls -a "$REPO"` shows no `.earnest/` and the stderr says `record: absent, body-hash baseline unavailable`.

## Gotchas

- The bare fixture is clean: any finding is a failure of this recipe.
- Exit 0 with a warning is correct; only an error-level finding exits 1.
- A repo with no commit is not a valid target; build it with the helper.
