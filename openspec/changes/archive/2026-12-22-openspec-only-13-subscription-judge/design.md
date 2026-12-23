# Judge a requirement through installed Claude Code

## Maps to

The [command, evidence, judge and reporter](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#components)
keep their [module boundaries](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/structure.md#module-boundaries).
The existing `judge-check` capability replaces its SDK path with the planned [subscription boundary](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#runtime-and-permissions).
Keep [override fingerprints](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d10),
[compatible history](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d13) and
[obligation comparison](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#d14).
The [check order](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#data-flow-one-check-run) stays the same.

## Structure

Run `earnest check` at the project root with `EARNEST_JUDGE=stub:<path>` offline or
`EARNEST_JUDGE=claude-code:<full-id>` (new) for installed Claude Code. The [exit command](proposal.md#exit-scenario)
uses a fake executable. `earnest lint` reads history without loading a judge. Paths below start at `packages/earnest/`.

| Operation | Home | Input | Output | Reads or writes |
| --- | --- | --- | --- | --- |
| `load_model` | `src/earnest/judge/__init__.py` (edit) | Selector | Explicit stub or `ClaudeCode` (new) with the requested ID | Read only a selected stub file |
| `_plan`, `compatible`, `_in_full`, `_settle`, `judge` | Same module (edit) | Current regions, overrides, record, verified text | Effective observations, findings and entries | Read regions and prior text, ask only pending questions |
| `compare`, `diff`, `judged_text` | `src/earnest/judge/change.py` (reuse) | Entry, current item and parts | Pairs, edits and ordered text | Memory only |
| `question_text`, `change_text` | `src/earnest/judge/__init__.py`, `prompt.txt` and `change.txt` beside it (reuse) | One question or two versions | Fenced untrusted blocks | Read templates and current regions |
| `ClaudeCode.verdicts`, `ClaudeCode.change`, `_request` (new) | `src/earnest/judge/claude_code.py` (new) | Rendered questions and current spans by kind, or comparison text | Validated answers by kind or one Boolean | Run status and print in a disposable directory |
| `read_record`, `write_record` | `src/earnest/reporter.py` (edit) | Assessment bytes or completed checks | Validated record or saved assessment | Reject duplicate JSON keys before reading history. Replace a completed record atomically. |
| `_read`, `_check` | `src/earnest/cli.py` (reuse) | Project, selector and record | SARIF and summary | Report a corrupt record before starting tests or consulting the judge. |

The adapter never imports its parent. It returns validated fields for `Verdict` or raises `CLIError` (new),
which `judge` maps to `JudgeError`. Keep the offline `Model` protocol with `id`, `ask` and `change`.
Remove the SDK client and its `pyproject.toml` dependency, then align `uv.lock`. Edit `/README.md`,
`/CLAUDE.md` and `/.claude/skills/verify-earnest/` (`SKILL.md`, `features/README.md`, `features/judge.md`)
for selector migration, the missing-model message and offline verification.

Edit `tests/features/judge_check.feature` and `tests/steps/test_judge_check.py` for all nine scenarios.
Keep `RecordingModel` and its rendered-question checks through the offline protocol. Share a `fake_claude`
helper (new) in `tests/judge_support.py` (edit) between the entry point and adapter tests. Move applicable
prompt, fence, diff, comparison and error tests from `tests/unit/test_judge_anthropic.py` to
`tests/unit/test_judge_claude_code.py` (new). Edit `tests/unit/test_cli.py` for the actual project prompt,
`tests/unit/test_change.py` for selector comparisons and `tests/unit/test_judge_entries.py` for reuse.

## Runtime

### Select and measure before consulting the judge

- [earnest-scn-72](specs/judge-check/spec.md#scenario-an-invalid-or-retired-selector-starts-no-judge-process) An invalid or retired selector starts no judge process.
- [earnest-scn-74](specs/judge-check/spec.md#scenario-a-failed-required-case-prevents-even-a-claude-code-status-check) A failed required case prevents even a Claude Code status check.

```mermaid
sequenceDiagram
  participant C as cli
  participant J as judge
  participant E as evidence
  participant R as reporter
  C->>C: main → _main → _check
  C->>J: load_model
  break Missing, retired or invalid selector
    J-->>C: JudgeError
    C->>C: _say with supported selectors, exit 2
  end
  C->>E: input_version
  C->>C: _read
  C->>R: read_record
  break Ambiguous or corrupt assessment
    R-->>C: RecordError
    C->>C: _say, exit 2 without a write
  end
  C->>E: evidence.required_cases
  C->>C: coverage.attempt_binding and coverage.discover
  C->>E: validate
  C->>C: structural.measured
  break Mandatory evidence blocked
    C->>C: reporter.sarif and reporter.summary, exit 1
  end
  C->>J: judge
```

### Compare an edited obligation separately

- [earnest-scn-71](specs/judge-check/spec.md#scenario-a-separate-change-request-leaves-a-matching-override-in-force) A separate change request leaves a matching override in force.

```mermaid
sequenceDiagram
  participant J as judge
  participant S as specs
  participant A as ClaudeCode
  J->>S: head
  J->>J: questions → _plan → compatible and compare
  J->>S: items_at for _old_texts as needed
  J->>J: overrides indexes maintainer decisions
  J->>J: _item_at when needed, then _in_full
  alt Incompatible history, reassigned IDs or unverifiable prior text
    J->>J: Require full context
  else Verified statement edit, step edit or added scenario
    J->>J: change_text
    J->>A: change with only prior and current statements and steps
    A->>A: _request with _CHANGE_SCHEMA
    A-->>J: Yes requires full context, no permits region comparison
  else Unchanged text, removal alone or intact reordering
    J->>J: Compare regions
  end
  J->>J: fingerprint per kind and apply matching overrides
```

With compatible history, a verified statement edit, step edit or addition gets the
[change question](/openspec/specs/judge-check/spec.md#requirement-a-changed-requirement-first-gets-the-change-question)
even when both overrides match. Each match supplies the maintainer's observation and suppresses that
verdict question even after a yes. With both matches, unchanged inputs or incompatible history require
no judge process. Offline, `Model.change` takes the two items. A CLI comparison returns exactly
`answer` (`yes` or `no`) and nonblank `reasoning`.

### Resolve each kind and send one request for the remainder

- [earnest-scn-68](specs/judge-check/spec.md#scenario-one-valid-cli-response-supplies-both-verdicts-and-an-unchanged-repeat-makes-no-call) One valid CLI response supplies both verdicts and an unchanged repeat makes no call.
- [earnest-scn-69](specs/judge-check/spec.md#scenario-a-different-reported-model-id-preserves-a-valid-negative-verdict) A different reported model ID preserves a valid negative verdict.
- [earnest-scn-70](specs/judge-check/spec.md#scenario-a-change-of-judge-selector-requires-a-fresh-claude-code-pair) A change of judge selector requires a fresh Claude Code pair.

```mermaid
sequenceDiagram
  participant C as cli
  participant J as judge
  participant A as ClaudeCode
  participant M as Model
  loop Each unresolved kind of this requirement
    J->>J: _settle checks _kept against the plan
    alt Same obligation, unchanged regions and valid prior answer
      J->>J: _moved and recheck citation before reuse
    else Compatible answer with changed regions
      J->>J: _diffs for edits and deletions, new regions in full
    else Full judgement or unusable answer
      J->>J: Keep the full Question
    end
  end
  opt Pending questions
    alt Claude Code
      J->>J: question_text per pending kind
      J->>A: verdicts for this requirement only
      A->>A: _verdict_schema then _request
      A-->>J: All requested answers validated together
    else Offline
      J->>M: ask per pending Question
      M-->>J: Verdict
    end
  end
  J->>J: observation, drift and not_satisfied where applicable
  J->>J: _commit and _saved
  J-->>C: Judgement
  C->>C: evidence.verify_inputs before and after evidence.gather
  C->>C: reporter.write_record, reporter.sarif and reporter.summary
```

Frame each rendered question as the value to answer under its own key. One kind may need full context
while the other uses diffs. Both include the ordered statement and scenarios, measured code and linked tests.
Keep only judge answers in `verdicts`. A stale override produces drift with both observations. A valid
negative produces a warning at its citation and leaves the requirement traced.

Keep the [version 4 assessment](/openspec/changes/archive/2026-12-22-openspec-only-0-design/design/architecture.md#assessment-record).
Keep `PROMPT_HASH`, `SCHEMA_HASH` and verified version 3 migration for compatible stubs. For Claude Code,
store the exact requested selector in `model` and a distinct `CLI_SCHEMA_HASH` (new) in `schema` covering the
versioned batch instructions, comparison prompt and answer schemas. Check the marker for the recorded route in `compatible`
even for lint. `compare` also matches the configured ID. Never reuse SDK, stub or legacy entries for CLI
requests. Apply the same exact shape and field checks to saved CLI verdicts as to new answers. Reject
extra keys and blank reasoning. Require positive integer bounds and a saved span length matching its text.
Check each citation against that kind’s original region and its translated
line against the corresponding current region before reuse. Request an invalid saved kind in full unless
a matching override settles it. Never carry extension fields from an incompatible entry into the new
record, even when both overrides match.

### Authenticate, request and validate as one operation

- [earnest-scn-73](specs/judge-check/spec.md#scenario-an-unconfirmed-subscription-login-stops-before-a-model-request) An unconfirmed subscription login stops before a model request.
- [earnest-scn-75](specs/judge-check/spec.md#scenario-a-failed-claude-code-request-stops-after-one-attempt) A failed Claude Code request stops after one attempt.
- [earnest-scn-76](specs/judge-check/spec.md#scenario-a-verdict-citing-the-wrong-current-region-invalidates-the-pair) A verdict citing the wrong current region invalidates the pair.

```mermaid
sequenceDiagram
  participant C as cli
  participant J as judge
  participant A as claude_code
  participant P as Installed Claude Code
  J->>A: ClaudeCode.change or ClaudeCode.verdicts
  A->>A: _request checks HOME and CLAUDE_CONFIG_DIR before changing directory
  break Empty or relative setting
    A-->>J: CLIError
    J-->>C: JudgeError → _say configuration error, exit 2
  end
  A->>A: Resolve claude once with shutil.which
  A->>P: subprocess.run for auth status
  break Unavailable, failed or unconfirmed login
    A-->>J: CLIError
    J-->>C: JudgeError → _say, exit 2
  end
  A->>P: subprocess.run for print with stdin and schema
  P-->>A: Captured process result
  A->>A: Validate envelope, exact answer keys and current spans
  break Timeout, failure, refusal or invalid answer
    A-->>J: CLIError
    J-->>C: JudgeError → _say, exit 2
  end
  A-->>J: Complete validated result
```

Use the same absolute executable, empty temporary working directory and minimal normal environment for
both commands. Keep the normal home, search path, temporary directory and locale variables. Preserve an
existing absolute [`CLAUDE_CONFIG_DIR`](https://code.claude.com/docs/en/env-vars) unchanged for both processes.
Keep either home or profile setting unset when absent. Never read the profile or substitute another path.
An empty or relative `HOME` or profile setting could select
another login after the working directory changes. Reject empty and relative values before either process
with a configuration error that omits the value. Never inspect credentials or pass provider or credential
overrides. Preserve managed policy. Use argument lists, no shell, separate finite timeouts and captured output.
Follow the
[CLI reference](https://code.claude.com/docs/en/cli-reference) and
[noninteractive interface](https://code.claude.com/docs/en/headless).

```text
claude auth status
claude --print --model <requested> --output-format json --json-schema <schema> --tools '' --strict-mcp-config --disallowedTools 'mcp__*' --disable-slash-commands --no-session-persistence
```

Move `_CHANGE_SCHEMA` and `_SCHEMA` unchanged to the adapter. `_verdict_schema` (new) wraps `_SCHEMA`
under exactly the pending keys. `_request` takes the requested model, prompt and schema and checks the envelope.
Require status exit 0 and default JSON with `loggedIn: true` and `authMethod: "claude.ai"`. Leave account,
plan and policy decisions to Claude Code. Never inspect billing or accept an API key. Pass the requested
model unchanged and send the prompt only on print stdin. Require exit 0 and a JSON
object with `type: "result"`, `subtype: "success"`, `is_error: false` and a structured object in `structured_output`. Reject
duplicate keys, refusal, truncation and text-only answers. Ignore optional model metadata.

Require exactly the pending keys among `implemented` and `tested`. Each object has exactly `result`
(`satisfied` or `not-satisfied`), nonblank `reasoning` and `location` with exactly `file` and `line`.
Require a matching current path and positive integer line within that kind's spans. Reject booleans,
removed lines and wrong-kind citations. Any failure stops before mutation or record replacement.
Emit one fixed diagnostic for the failure category. Omit prompts, account data and raw output. No retry or fallback.

## Layer review

Approved (Astra under owner delegation, 2026-12-22)

| Runtime path | Layers and their work |
| --- | --- |
| Selection | Command orders checks and returns the exit code. Judge parses configuration. Reporter rejects ambiguous records. Evidence establishes eligibility. |
| Comparison | Spec reader supplies verified history. Judge checks for a change in demand before applying override fingerprints. The adapter obtains a separate comparison when needed. |
| Settlement | Judge selects full, diff or reuse per kind and derives observations. Evidence checks mutations. Reporter persists the completed assessment. |
| Request | The judge renders domain inputs. The adapter bounds the process, checks login and validates all answers before returning. Command reports sanitized errors. |

## Decisions

- Batch after planning. Sending both questions unconditionally would discard override and reuse decisions.
- Verify login on demand. Checking at startup would run Claude Code on a warm check or failed evidence.
- Keep the CLI schema distinct. The adapter exposes its protocol through `protocol` (new). Keep the original
  offline marker independent so changing the live protocol leaves compatible stub history usable.
- Reject duplicate keys in `read_record` before decoding discards one value. A conflicting saved verdict
  cannot be treated as an ordinary cache miss. Both commands exit 2 without disclosing the values or writing.

## Risks

- Put the temporary fake `claude` first on a closed `PATH` with only required local tools. Give `cli.main`
  a disposable project, synthetic `HOME` and no ambient credentials. Check argv, stdin and isolation.
  Count measurements, status processes, requests and observations separately. No test contacts a live judge.
  Verify file-only lint credits compatible version 4 CLI history without starting any process.
- Check both fake processes see the same absolute `HOME` and the same absolute `CLAUDE_CONFIG_DIR`
  when present. Keep an absent profile setting unset.
  Empty and relative values must give exit 2, no path disclosure and zero status or model processes.
- With two matching overrides, require one comparison and zero verdict questions for a verified statement
  edit. Require zero calls for unchanged inputs or incompatible history. Check incompatible extensions vanish.
- Exercise malformed comparisons and verdicts, wrong or moved citations and mixed full and diff inputs.
  Inject a short timeout in process only in the timeout case. Require one attempt, private stderr and
  a byte-identical prior assessment on request failure.
