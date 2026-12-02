# Design

earnest reads requirements and scenarios from the OpenSpec main specs, lays each open change's deltas over them, and
checks the result against the IDs in code, tests and BDD scenarios. The same run works as a linter. The judge and the
mutation evidence are optional layers on top. Everything that reads AI-DLC records is removed.

## Design files

| File | Question it answers | Status |
| --- | --- | --- |
| [proposal.md](proposal.md) | Why, for whom, and how success is measured | approved (user, 2026-12-02); Git and calibration removed and the ID form changed at the user's request the same day |
| [design/architecture.md](design/architecture.md) | Which parts there are, what each one does and how data flows | approved (user, 2026-12-02), with calibration removed |
| [design/structure.md](design/structure.md) | Where the code lives | approved (user, 2026-12-02) |
| [Change sequence](#change-sequence) | Which build changes there are, and in what order | draft |

## Key decisions

- earnest reads the spec files itself: [D1](design/architecture.md#d1).
- A scenario's ID is the same text in the spec and in the `.feature` file: [D2](design/architecture.md#d2).
- `earnest check` is the linter: [D3](design/architecture.md#d3).
- Work that an unfinished change has yet to do is a note: [D4](design/architecture.md#d4).
- Changed text needs a higher revision: [D5](design/architecture.md#d5).
- A folder with its own `openspec/` is a separate project: [D6](design/architecture.md#d6).
- earnest runs without Git: [D9](design/architecture.md#d9).
- An ID is the project name, the kind, a counter and the revision: [D11](design/architecture.md#d11).
- A judge override names a fingerprint of the code: [D10](design/architecture.md#d10).
- `earnest calibrate` is removed: [D12](design/architecture.md#d12).

## Change sequence

Written last, once the architecture and the structure are approved.
