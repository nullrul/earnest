# lint

Run `earnest lint` at the project root containing `openspec/`. It reads main specs by default.
Passing `--change NAME` applies one open change in memory. The file walk excludes hidden folders,
`node_modules`, `build`, `dist`, virtual environments, nested projects, and `mutants/` at the top and in the test folder
that `earnest.toml` names.
Lint checks the links, reports SARIF on stdout and prints a summary on stderr. It runs no tests or
judge and leaves any existing assessment unchanged.

Each spec scenario needs one `.feature` scenario with the same trimmed title and one matching direct
ID tag, for example `@checkout-scn-1`. Every feature scenario needs a spec counterpart, even in an
untagged file. Tags on a feature, rule or Examples block cannot supply the link. The bare fixture's
spec headings at lines 16, 31 and 45 pair with feature headings at lines 4, 10 and 16.
Each requirement still needs its own tagged unit or integration tests as specified by `Needs:`.

## Sub-features

- `lint-trace` reports each requirement's trace level in the stderr summary.
- `lint-finding` reports a finding as a SARIF result with a `ruleId` and `level`.
- `lint-exit` exits 0 when no finding is error-level.
- `lint-no-record` creates no `.earnest/` in a fresh fixture.
- `lint-self` passes on this repository and fails on a broken copy of it.
- `lint-no-specs` exits 2 in a folder with no main spec and no open change.

## How to get to it (user POV)

Run `uv run --quiet --project "$PKG" earnest lint` in the fixture root using the absolute package path from [Launch](../SKILL.md#launch).

## Driving it with run-earnest.sh

Use a bare build with `EARNEST_JUDGE` unset and a fresh [evidence directory](../SKILL.md#drive).

- **Run.** `"$SK/scripts/run-earnest.sh" "$REPO" "$EV" lint lint`. The helper prints `exit=0`, and `lint.exit` holds `0`.
- **Summary.** `lint.stderr` starts `traced 100%, judged 0%, evidenced 0%; requirements: 3`, has the lines `checkout-req-1: traced`, `checkout-req-2: traced`, `checkout-req-3: traced`, and ends `findings: 0, errors: 0`.
- **SARIF.** `lint.stdout` has `version` `2.1.0`, no results and the layer `trace` alone.
- **No record.** `ls -a "$REPO"` shows no `.earnest/` and the stderr has no `record:` line.
- **No specs.** In a new empty folder `$D` with one file `src/a.py`, `"$SK/scripts/run-earnest.sh" "$D" "$EV" nospecs lint` exits `2`, with empty stdout and stderr ``earnest: this folder has no OpenSpec specs or changes: earnest needs a spec in `openspec/specs/` or a change in `openspec/changes/` ``. Adding `openspec/changes/c/proposal.md` makes it exit `0` with `requirements: 0`.

## Missing pair

From the repository root, put the feature aside in a new disposable copy. The tagged unit tests remain.

```bash
unset EARNEST_JUDGE
PAIR=$("$SK/scripts/build-fixture.sh")
mv "$PAIR/tests/lockout.feature" "$PAIR/tests/lockout.feature.saved"
"$SK/scripts/run-earnest.sh" "$PAIR" "$EV" unpaired lint
```

Expect exit `1`. Check `unpaired.stdout` for three `earnest/gap` errors at
`openspec/specs/lockout/spec.md` lines 16, 31 and 45. Each should name the missing tag.
Expect all three requirements to be untraced and no assessment in `$PAIR`.
Compare the [missing binding](judge.md#missing-binding) case, where the links remain valid.
Follow [Cleanup](../SKILL.md#cleanup) for `$PAIR`.

## This repository and a broken copy

`make lint-specs` lints this repository. Make, the pre-commit hook `earnest-lint` and CI share it. Break an ID in a
disposable copy only. From the repository root:

```bash
make lint-specs >"$EV/self.stdout" 2>"$EV/self.stderr"; echo "$?"
SELF=$(mktemp -d "${TMPDIR:-/tmp}/verify-earnest/self.XXXXXX")
tar --exclude=.git --exclude=.venv --exclude=node_modules -cf - . | tar -xf - -C "$SELF"
sed -i.bak 's/^`earnest-req-9`$/`earnest-req-09`/' "$SELF/openspec/specs/spec-lint/spec.md"
UV_NO_SYNC=1 UV_PROJECT_ENVIRONMENT="$PKG/.venv" make -C "$SELF" lint-specs 2>"$EV/self-broken.stderr"; echo "$?"
```

Expect `0` and a summary that ends `errors: 0`, then `2`, the code Make gives for a failed target. The second stderr
names the line of the ID in `openspec/specs/spec-lint/spec.md` with `earnest/near-miss`. The two `UV_` variables
make the copy use the prepared environment. Remove `$SELF`, which this recipe created, when done.

## Gotchas

- The bare fixture is clean: any finding is a failure of this recipe.
- Exit 0 with a warning is correct; only an error-level finding exits 1.
- Run earnest in the project's top folder; `run-earnest.sh` does.
