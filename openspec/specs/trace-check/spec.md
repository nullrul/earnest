# trace-check Specification

## Purpose

Tell the coding agent, the repo maintainer and the CI pipeline which links from tagged tests to requirements are broken, and where.

## Requirements

### Requirement: Broken links are findings

`earnest-req-1`

`earnest lint` and `earnest check` SHALL report every broken link between a test tag and a requirement
or scenario at the rule's level, with its rule, file and line. Each requirement SHALL have exactly one
trace level. Repeated lint runs on unchanged inputs SHALL produce identical SARIF.

#### Scenario: Every seeded broken link is a finding at its file and line

`earnest-scn-1`

- **GIVEN** the repo maintainer's "broken-links" repository, with a broken link of every kind
- **WHEN** the coding agent runs `earnest lint`
- **THEN** the SARIF log holds exactly one finding for each seeded link, with its rule, file and line
- **AND** every finding carries the trace observation behind it

#### Scenario: An error-level finding fails the check

`earnest-scn-2`

- **GIVEN** the repo maintainer's "broken-links" repository, with a broken link of every kind
- **WHEN** the coding agent runs `earnest lint`
- **THEN** the check exits with code 1, with the SARIF log on stdout

#### Scenario: Two checks of an unchanged repository write the same SARIF log

`earnest-scn-92`

- **GIVEN** the repo maintainer's "broken-links" repository, with a broken link of every kind
- **WHEN** the coding agent runs `earnest lint` twice without changing any input
- **THEN** both runs write byte-for-byte identical SARIF logs

#### Scenario: Each requirement lands at exactly one trace level

`earnest-scn-93`

- **GIVEN** the repo maintainer's "broken-links" repository, with a broken link of every kind
- **WHEN** the coding agent runs `earnest lint`
- **THEN** the SARIF log gives each requirement exactly one trace level
- **AND** a located finding identifies each untraced requirement or its unpaired scenario
- **AND** the SARIF log and summary give the same traced percentage calculated from those levels

### Requirement: The check reads the project folder

`earnest-req-8`

`earnest lint` and `earnest check` SHALL read the files in the folder they run in and in its subfolders. They SHALL leave
out hidden folders, `node_modules`, `build`, `dist`, virtual environments, a top-level `mutants` folder, and every
subfolder that has its own `openspec/` folder.

#### Scenario: Generated folders and nested projects add no findings

`earnest-scn-11`

- **GIVEN** the repo maintainer's "broken-links" project, with a broken link of every kind
- **AND** a copy of its code in each kind of folder that the check leaves out
- **WHEN** the coding agent runs `earnest lint`
- **THEN** the SARIF log holds exactly one finding for each seeded link in the project's own files

### Requirement: A binary file is not scanned

`earnest-req-165`

`earnest lint` and `earnest check` SHALL take no test tag and no BDD scenario from a file that has a NUL byte, the mark
of a binary file, in its first 8000 bytes. If it is a `.feature` file, they SHALL report an `earnest/unread-tag` warning
at the line of the first NUL byte.

**Reason**: a feature file is meant as text, so a stray NUL byte or a UTF-16 encoding would hide its scenarios without a
trace. A test file with a NUL byte stays silent. A file that holds a NUL byte near its start is treated as binary, so it is an exception to reading every
file of the folder ([`earnest-req-8`](#requirement-the-check-reads-the-project-folder)).

#### Scenario: Of the binary copies of tests and features only a feature is a finding

`earnest-scn-436`

- **GIVEN** the repo maintainer's "broken-links" repository, with a broken link of every kind
- **AND** a copy of a test file and of a feature file of it, each with a NUL byte
- **WHEN** the coding agent runs `earnest lint`
- **THEN** the report adds one `earnest/unread-tag` warning, at the line of the NUL byte in the copy of the feature file

### Requirement: Tags in TypeScript are read from comments

`earnest-req-144`

`earnest lint` and `earnest check` SHALL read test tags in `.ts`, `.tsx`, `.mts` and `.cts` files from comments only,
never from a string, template, regular expression or JSX text, at the line Git counts. For each tag elsewhere in such a
file they SHALL report an `earnest/unread-tag` warning at its line, unless it is in a string closed on its line, or in a
template and, with the file read as plain text, in nothing that looks like a `//` or `/*` comment.

**Reason**: no reader of TypeScript without a full parser reads every file right, and a tag that it loses would vanish
without a trace. The rule therefore does not depend on what made the reader lose it. It is a warning, because a template can hold
the TypeScript of a test's own fixture. A `//` after a colon, as in a URL, and a `/*` right after a letter, a digit, a
quote or one of `_.*@}/\`, as in `src/*`, look like no comment.

#### Scenario: A tag in a comment is read and one that no comment seems to hold is reported

`earnest-scn-381`

- **GIVEN** the repo maintainer's "broken-links" repository, with a broken link of every kind
- **AND** a file of each TypeScript suffix, with a tag in a string and another in a comment after a regular expression
  that holds a quote and a backtick
- **AND** a TypeScript file with a tag in a comment that Earnest misreads as template text
- **WHEN** the coding agent runs `earnest lint` and `earnest check` with an offline judge
- **THEN** in both, each tag in a comment that Earnest reads is a link, and no tag in a string is a link or a finding
- **AND** in both, the misread tag is an `earnest/unread-tag` warning at its file and line

### Requirement: A file that does not parse stops no report

`earnest-req-145`

`earnest lint` SHALL complete its report if a Python or TypeScript file does not parse. In a TypeScript file, it and
`earnest check` SHALL read a tag in a comment on a line of its own below a missing or extra bracket or JSX tag. If a
backtick stands above that tag, they SHALL read it or report it as `earnest/unread-tag`.

**Reason**: a coding agent runs lint while it edits. A link that vanishes for the time of an edit would be reported as a
missing test. A bracket within a template can turn the text after it into code and the code into text, so there a tag can
only be reported ([`earnest-req-144`](#requirement-tags-in-typescript-are-read-from-comments)). In a Python file a tag
below the error is reported too ([`earnest-req-184`](#requirement-a-python-tag-lost-below-an-error-is-reported)).

#### Scenario: Half-written files keep the tags below the gap

`earnest-scn-382`

- **GIVEN** the repo maintainer's "broken-links" repository, with a broken link of every kind
- **AND** TypeScript files with an unclosed bracket, an extra bracket and an unclosed JSX element, each above a tag
- **AND** a Python file with a tag above a string that is never closed
- **WHEN** the coding agent runs `earnest lint`
- **THEN** each of these tags is a link, and the report still holds every other finding

### Requirement: A Python tag lost below an error is reported

`earnest-req-184`

In a Python file that cannot be split into tokens, `earnest lint` and `earnest check` SHALL report an
`earnest/unread-tag` warning at the line of each test tag after a `#` that they read in no comment, unless a string that
closes on its line holds it. In any other Python file they SHALL report no such warning.

**Reason**: Python reads nothing after a string that is never closed or a line that is indented wrongly, so the tags
below it link nothing, and lint would show a missing test without a hint why. Such a string can also end at the quotes of
a later one, which hides the tags between them. It is a warning, because a string of that file can hold a tag as text.

#### Scenario: A tag below a string that is never closed is a warning

`earnest-scn-481`

- **GIVEN** the repo maintainer's "broken-links" repository, with a broken link of every kind
- **AND** a Python file with a tag above and a tag below a string that is never closed
- **AND** a Python file with a tag below a line that is indented wrongly
- **AND** a Python file without an error that holds a tag in a string and in a docstring
- **WHEN** the coding agent runs `earnest lint`
- **THEN** the tag above the string is a link, and each tag below an error is an `earnest/unread-tag` warning at its line
- **AND** the tags in the file without an error are neither a link nor a finding

### Requirement: A feature file is read as pytest-bdd reads it

`earnest-req-185`

`earnest lint` and `earnest check` SHALL read `.feature` files in any Gherkin language with the parser of pytest-bdd.
They SHALL report an `earnest/unread-feature` error at the line the parser names if it rejects a file, and at the
heading of an outline, or scenario with Examples, that they cannot credit: no table, a table without a row, a `<name>`
without a column, an unnamed or repeated column, text after a row's last `|`, or two rows with the same rendered title
and steps.

**Reason**: a second grammar differs from the one that runs the file, and a scenario or tag that is lost that way
vanishes without a trace. It is an error, because nothing in a rejected file can run under pytest-bdd. If a test binds
that file, pytest stops, and `earnest check` ends with exit 2 and the error of pytest-bdd instead of a report.
pytest-bdd can still run an outline that Earnest cannot credit, for example once with `<name>` as plain text. Earnest
could then not tell which row ran, or would credit a row that lost a cell.

Earnest reads four kinds of file that pytest-bdd refuses, and reports none of them for that: a file with a byte order
mark, a file with a byte that is not UTF-8, a file with `And`, `But` or `*` as the first step of a scenario or
background, and an empty file or one with only comments, which holds no scenario to lose. A file with a NUL byte near
its start is binary, and [`earnest-req-165`](#requirement-a-binary-file-is-not-scanned) covers it.

#### Scenario: A feature file that the parser rejects is an error at its line

`earnest-scn-482`

- **GIVEN** the repo maintainer's "broken-links" repository, with a broken link of every kind
- **AND** a feature file with a tagged scenario below a doc string that is never closed
- **AND** a feature file with a stray line between the tag and the heading of a scenario
- **WHEN** the coding agent runs `earnest lint` and `earnest check` with an offline judge
- **THEN** both add one `earnest/unread-feature` error for each file, at the line that the parser names, and exit 1

#### Scenario: A feature file in German is read with its tags

`earnest-scn-483`

- **GIVEN** the repo maintainer's "broken-links" repository, with a broken link of every kind
- **AND** a feature file in German with a scenario whose tag names no spec scenario and a scenario without a tag
- **WHEN** the coding agent runs `earnest lint`
- **THEN** the report adds only the broken link at the tag and the missing ID at the heading of the other scenario

#### Scenario: An outline whose Examples have no row is an error at its heading

`earnest-scn-484`

- **GIVEN** the repo maintainer's "broken-links" repository, with a broken link of every kind
- **AND** a feature file with a tagged outline whose Examples table has no row
- **WHEN** the coding agent runs `earnest lint`
- **THEN** the report adds an `earnest/unread-feature` error at the heading of the outline

### Requirement: A scenario ID on another heading of a feature file is reported

`earnest-req-186`

`earnest lint` and `earnest check` SHALL report an `earnest/unread-tag` warning at the line of each tag on a feature, a
rule or an Examples table that has the form of a scenario ID of the project. They SHALL report no such warning for any
other tag there.

**Reason**: only a tag directly on a scenario links it, so an ID on another heading would be lost without a trace. It is
a warning, because the scenarios below can still have the right tags of their own.

#### Scenario: A scenario ID on another heading of a feature file is a warning

`earnest-scn-485`

- **GIVEN** the repo maintainer's "broken-links" repository, with a broken link of every kind
- **AND** a feature file with a scenario ID on its feature, its rule, its outline and the Examples of the outline
- **AND** an ordinary tag on the feature and an ID of another project on the rule
- **WHEN** the coding agent runs `earnest lint`
- **THEN** the report adds an `earnest/unread-tag` warning for the project's IDs on the feature, the rule and the Examples
- **AND** it adds none for the ordinary tag, the other project's ID and the tag on the outline

### Requirement: Every finding names its fix

`earnest-req-15`

`earnest lint` and `earnest check` SHALL say, in the message of each finding, which change to the file would fix it.

#### Scenario: Every finding names the change that fixes it

`earnest-scn-20`

- **GIVEN** the repo maintainer's "broken-links" repository, with a broken link of every kind
- **WHEN** the coding agent runs `earnest lint`
- **THEN** the message of each finding names its fix, such as the ID to write or the tag to add
