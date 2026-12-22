# earnest

Requirements traceability and verification for LLM-written code: requirements in OpenSpec specs, traced to code and tests, judged for earnest implementation

## Getting Started

```bash
make install  # install all dependencies
make          # full build: install + build + lint + test
```

## Usage

Run Earnest from the project root containing `openspec/`. In this checkout, use the commands below with
`/path/to/verdicts.json` replaced by the path to your [offline verdicts](.claude/skills/verify-earnest/features/judge.md#the-canned-file).

```bash
uv run --project packages/earnest earnest lint
EARNEST_JUDGE=stub:/path/to/verdicts.json uv run --project packages/earnest earnest check
```

Lint reads files without running tests or a judge. Check requires a [judge selector](#choosing-a-judge).

By default, both commands read every `spec.md` under `openspec/specs/`. Each requirement and scenario has an ID on the line under
its heading, such as `shop-req-12` for a requirement and `shop-scn-3` for a scenario. A requirement has a statement with
SHALL or MUST and at least one scenario. A test names the requirement it checks. Earnest finds the implementation from the lines that test executes.

```python
# [utest->shop-req-12]
def test_lock_out(): ...
```

A requirement needs a unit test (`utest`) by default. For a requirement covered by an integration test, write `Needs: itest`.
A finding for a missing ID gives the ID to write.

### Preview one open change

Pass `--change NAME` once, using the folder name under `openspec/changes/`. A first addition works even
without main specs. This offline example assumes a disposable project with `earnest` on your path,
an addition in `openspec/changes/first/specs/orders/spec.md`, linked tests and canned verdicts in `stub.json`.

```bash
earnest lint --change first
EARNEST_JUDGE=stub:stub.json earnest check --change first
```

Earnest applies renames, removals, modifications and additions in memory, keeping unaffected requirements.
Match the full capability path and exact trimmed heading. After a rename, modify the new heading and keep
existing IDs. Other open changes and archived deltas count only when assigning new IDs.
A preview leaves the specs untouched. OpenSpec still validates the change at archive time.

### Reports and exit codes

Both commands write SARIF 2.1.0 to stdout and a summary to stderr. For the preview above, `runs[0].properties`
contains `scope` set to `change:first` and `requirements` listing headings, requirement and scenario IDs,
and each linked test's kind, tag file and line. Missing targets, conflicting edits, lost IDs and malformed
scenarios are errors at the offending file and line.

An unchecked task in the selected `tasks.md` allows `earnest/pending` notes for missing links on added or
modified requirements and for tags pointing to removed requirements. The summary counts these separately.
A rename alone leaves gaps unchanged. Ticking the last task restores ordinary errors. Pending notes supply
no evidence. A missing required link still stops `check` before judgement, reuse or mutation.

| Exit | Meaning |
| --- | --- |
| 0 | No errors. Lint can pass with pending notes or zero requirements. |
| 1 | An error finding or blocked mandatory evidence, including a pending required link during `check`. |
| 2 | Earnest cannot run. Check the selection, inputs and judge configuration. |

Both commands exit 2 for an invalid or repeated selection or when the project has neither main specs nor
an open change. Each selected `spec.md` must be readable and contain a delta operation. A valid removal
can leave zero requirements. With zero requirements and no errors, `lint` exits 0 and `check` exits 2.

### Choosing a judge

`earnest check` requires an explicit `EARNEST_JUDGE` even when verdicts are saved.

- `stub:<path>` reads [canned verdicts](.claude/skills/verify-earnest/features/judge.md#the-canned-file) offline.
- `claude-code:<full-id>` uses the installed `claude` on your path. Supply the full model ID starting with
  `claude-`. Earnest passes it unchanged. Before each fresh request, `claude auth status` must confirm the
  existing subscription login. When set, `HOME` and `CLAUDE_CONFIG_DIR` must each be an absolute path.
  Claude Code manages authentication, policy and plan selection. Earnest never uses an API key, switches
  accounts or falls back to another provider, the SDK or the stub.

Without a selector, the check exits 2 and prints `earnest: set EARNEST_JUDGE to claude-code:<full-id> or stub:<path>`.

### What a check sends and saves

For a valid, nonempty scope, `check` measures tests again. Every required case must run, pass and execute
production code before any login check, judgement, verdict reuse or mutation testing. A matching override
settles its own verdict question.

With Claude Code selected, Earnest sends one request per requirement needing fresh verdicts. It includes
the statement, all current scenario steps, measured code and linked tests. The request is time-limited and
noninteractive, with tools and session persistence disabled. Each requested verdict (`implemented` or `tested`)
needs a result, reasoning and a citation in the corresponding code or tests. A valid negative verdict
produces a warning.

If login cannot be confirmed, the CLI fails, refuses or times out, or any answer is invalid, Earnest exits 2
without retrying or replacing the assessment. A missing or different reported model ID alone has no effect.

After judgement and mutation checks, Earnest writes `.earnest/assessment.json` (version 4). Each judged
requirement has an entry with its text digest, scenario IDs, measured code, linked tests and verdicts.
Main keeps the top-level `judge` and `evidence` maps. Each preview has its own pair under `changeScopes`,
keyed by `change:<name>`. A check updates only its scope. Even identical changes have separate history.

- With unchanged inputs, scope, requested judge, prompt and schema, valid verdicts are reused. Neither
  a status check nor a model request runs.
- With compatible history, editing a statement or step or adding a scenario triggers a separate question
  about whether the obligation changed. That request contains only the verified prior and current statements
  and steps. A wording edit alone preserves compatible verdicts. Removing a scenario alone can also preserve them.
- When the obligation stays the same but code or tests change, the judge sees the changed regions as diffs.
  A new obligation, incompatible history or missing prior text needed for comparison requires full judgement.

Git supplies only the old spec text at the entry's recorded commit, when available. Code and tests always come
from the working files. Commit the assessment with the specs so other checks can reuse compatible verdicts.

## Upgrading

- Put the requirements in `openspec/specs/<capability>/spec.md`.
- Give each requirement and scenario an ID line such as `shop-req-12`, and write each requirement as a statement with
  SHALL or MUST, with a scenario.
- Remove implementation tags from source and the `impl` entry from any `Needs:` lines. Update test tags to the new IDs.
- Move each `Override:` line into the requirement's text, above its first scenario. Give it the new ID and a new
  fingerprint, which a finding of `earnest check` prints.
- ID lines in other Markdown files have no effect: delete them.
- Remove `~N` from every ID, test tag and override. For example, `[utest->shop-req-12~1]` becomes `[utest->shop-req-12]`.
- Delete a `.earnest/.gitignore` that an earlier release wrote, and commit the record (see [Usage](#usage)).
- Replace the retired `anthropic:<model>` selector with `claude-code:<full-id>` or select `stub:<path>` explicitly.
  Neither SDK nor stub verdicts satisfy a Claude Code request. Changing the requested model also requires fresh verdicts.
- Keep the existing record. Version 3 history belongs to main. Checking a change first preserves that history
  with `mainVersion: 3` until a completed main check migrates it. Lint leaves the record untouched.

## Structure

```text
packages/     # all sub-projects
docs/         # documentation
```

## Development

| Command | Description |
| --- | --- |
| `make` | Full build (install + build + lint + test) |
| `make lint` | Lint all sub-projects |
| `make test` | Test all sub-projects |
| `make -C packages/<name> <target>` | Run target for single sub-project |
| `make package` | Package all distributable artifacts |

## Pre-commit Hooks

```bash
pip install pre-commit
pre-commit install
```
