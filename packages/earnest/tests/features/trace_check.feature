Feature: Trace check
  The coding agent runs earnest lint and learns, from the output alone, every
  broken link in the chain with its file and line, and the trace level each
  requirement reached.

  Background:
    Given the repo maintainer's "broken-links" repository, with a broken link of every kind

  @earnest-scn-92
  Scenario: Two checks of an unchanged repository write the same SARIF log
    When the coding agent runs earnest lint twice
    Then both runs write the same SARIF log

  @earnest-scn-1
  Scenario: Every seeded broken link is a finding at its file and line
    When the coding agent runs earnest lint
    Then the SARIF log holds exactly these findings:
      | rule                  | file                              | line |
      | earnest/near-miss     | openspec/specs/sessions/spec.md   | 15   |
      | earnest/no-id         | openspec/specs/sessions/spec.md   | 25   |
      | earnest/no-id         | openspec/specs/sessions/spec.md   | 29   |
      | earnest/no-statement  | openspec/specs/sessions/spec.md   | 35   |
      | earnest/no-scenario   | openspec/specs/sessions/spec.md   | 49   |
      | earnest/other-project | openspec/specs/sessions/spec.md   | 55   |
      | earnest/gap           | openspec/specs/sign-in/spec.md    | 26   |
      | earnest/gap           | openspec/specs/sign-in/spec.md    | 41   |
      | earnest/duplicate     | openspec/specs/sign-in/spec.md    | 55   |
      | earnest/duplicate     | openspec/specs/sign-in/spec.md    | 61   |
      | earnest/duplicate     | tests/sign_in.feature             | 3    |
      | earnest/orphaned      | tests/test_auth.py                | 19   |
      | earnest/near-miss     | tests/test_auth.py                | 20   |
      | earnest/unwanted      | tests/test_auth.py                | 13   |
    And every finding carries the trace observation behind it

  @earnest-scn-20
  Scenario: Every finding names the change that fixes it
    When the coding agent runs earnest lint
    Then each finding at these places names its fix:
      | file                            | line | fix                                                                       |
      | openspec/specs/sessions/spec.md | 15   | write the types separated by `, `                                         |
      | openspec/specs/sessions/spec.md | 25   | write `shop-req-9` on the first line under the heading                    |
      | openspec/specs/sessions/spec.md | 29   | write `shop-scn-8` on the first line under the heading                    |
      | openspec/specs/sessions/spec.md | 35   | write what the system does with the word SHALL or MUST                    |
      | openspec/specs/sessions/spec.md | 49   | add a `#### Scenario:` with an ID line                                    |
      | openspec/specs/sessions/spec.md | 55   | write `shop-req-8`                                                        |
      | openspec/specs/sign-in/spec.md  | 26   | tag a unit test that verifies it with `[utest->shop-req-2]`               |
      | openspec/specs/sign-in/spec.md  | 41   | tag a unit test that verifies it with `[utest->shop-req-5]`               |
      | openspec/specs/sign-in/spec.md  | 55   | already defined at openspec/specs/sign-in/spec.md:41: give one of them another number |
      | openspec/specs/sign-in/spec.md  | 61   | already defined at openspec/specs/sign-in/spec.md:18: give one of them another number |
      | tests/sign_in.feature           | 3    | give each scenario a unique ID                                            |
      | tests/test_auth.py              | 19   | name a requirement that a spec defines, or add it to a spec               |
      | tests/test_auth.py              | 20   | write `->` between the artifact type and the ID                           |
      | tests/test_auth.py              | 13   | use a type it needs, or add `itest` to its `Needs:` line                  |

  @earnest-scn-93
  Scenario: Each requirement lands at exactly one trace level
    When the coding agent runs earnest lint
    Then the SARIF log gives each requirement one trace level:
      | requirement    | level    |
      | shop-req-1   | untraced   |
      | shop-req-2   | untraced   |
      | shop-req-3   | traced     |
      | shop-req-5   | untraced   |
      | shop-req-6   | traced     |
      | shop-req-7   | traced     |
      | other-req-8  | traced     |
    And each untraced requirement has a located finding for itself or its unpaired scenario
    And the SARIF log gives the traced percentage as 57
    And the summary leads with "traced 57%, judged 0%, evidenced 0%; requirements: 7"

  @earnest-scn-2
  Scenario: An error-level finding fails the check
    When the coding agent runs earnest lint
    Then the check exits with code 1, with the SARIF log on stdout

  @earnest-scn-11
  Scenario: Generated folders and nested projects add no findings
    Given the project's code is also in each of these folders:
      | folder           | kind                |
      | .agent           | hidden folder       |
      | web/node_modules | node_modules        |
      | build            | build               |
      | dist             | dist                |
      | env              | virtual environment |
      | examples/shop    | nested project      |
      | mutants          | mutation results    |
    When the coding agent runs earnest lint
    Then the SARIF log holds exactly these findings:
      | rule                  | file                              | line |
      | earnest/near-miss     | openspec/specs/sessions/spec.md   | 15   |
      | earnest/no-id         | openspec/specs/sessions/spec.md   | 25   |
      | earnest/no-id         | openspec/specs/sessions/spec.md   | 29   |
      | earnest/no-statement  | openspec/specs/sessions/spec.md   | 35   |
      | earnest/no-scenario   | openspec/specs/sessions/spec.md   | 49   |
      | earnest/other-project | openspec/specs/sessions/spec.md   | 55   |
      | earnest/gap           | openspec/specs/sign-in/spec.md    | 26   |
      | earnest/gap           | openspec/specs/sign-in/spec.md    | 41   |
      | earnest/duplicate     | openspec/specs/sign-in/spec.md    | 55   |
      | earnest/duplicate     | openspec/specs/sign-in/spec.md    | 61   |
      | earnest/duplicate     | tests/sign_in.feature             | 3    |
      | earnest/orphaned      | tests/test_auth.py                | 19   |
      | earnest/near-miss     | tests/test_auth.py                | 20   |
      | earnest/unwanted      | tests/test_auth.py                | 13   |

  @earnest-scn-436
  Scenario: Of the binary copies of tests and features only a feature is a finding
    Given a copy of a test file and of a feature file, each with a NUL byte
    When the coding agent runs earnest lint
    Then the report adds only these findings to those of the project:
      | rule               | level   | file               | line | subject            |
      | earnest/unread-tag | warning | tests/copy.feature | 3    | tests/copy.feature |

  @earnest-scn-381
  Scenario: A tag in a comment is read and one that no comment seems to hold is reported
    Given a file of each TypeScript suffix with a tag in a string on line 1 and a tag in a comment on line 2
    And a TypeScript file with a tag on line 2 in a comment that Earnest misreads as template text
    When the coding agent runs earnest lint
    And the coding agent runs earnest check with an offline judge
    Then both SARIF logs add only these broken and unread tags to those of the project:
      | rule               | level   | file            | line | subject              |
      | earnest/orphaned   | error   | web/read.cts    | 2    | shop-req-91          |
      | earnest/orphaned   | error   | web/read.mts    | 2    | shop-req-91          |
      | earnest/orphaned   | error   | web/read.ts     | 2    | shop-req-91          |
      | earnest/orphaned   | error   | web/read.tsx    | 2    | shop-req-91          |
      | earnest/unread-tag | warning | web/misread.ts  | 2    | [utest->shop-req-92] |

  @earnest-scn-382
  Scenario: Half-written files keep the tags below the gap
    Given these files, which do not parse, each with a tag:
      | file             | text                                                       |
      | web/open.ts      | const a = { b: f(1;\n// [utest->shop-req-93]\n              |
      | web/extra.ts     | f(1)) }\n// [utest->shop-req-93]\n                         |
      | web/element.tsx  | const a = <p>it's<b>\n// [utest->shop-req-93]\n            |
      | web/broken.py    | # [utest->shop-req-93]\nNAME = 'shop\n                     |
    When the coding agent runs earnest lint
    Then the report adds a link to each of these tags to the findings of the project:
      | file             | line |
      | web/broken.py    | 1    |
      | web/element.tsx  | 2    |
      | web/extra.ts     | 2    |
      | web/open.ts      | 2    |

  @earnest-scn-481
  Scenario: A tag below a string that is never closed is a warning
    Given these Python files:
      | file          | text                                                                                                  |
      | web/quote.py  | # [utest->shop-req-93]\nNAME = 'shop\n# [utest->shop-req-94]\n                                       |
      | web/indent.py | if 1:\n        a = 1\n    b = 2\n# [utest->shop-req-94]\n                                           |
      | web/sound.py  | """Show a tag.\n\n# [utest->shop-req-95]\n"""\nTEXT = "# [utest->shop-req-95]"\n                     |
    When the coding agent runs earnest lint
    Then the report adds only these findings to those of the project:
      | rule               | level   | file          | line | subject              |
      | earnest/orphaned   | error   | web/quote.py  | 1    | shop-req-93          |
      | earnest/unread-tag | warning | web/indent.py | 4    | [utest->shop-req-94] |
      | earnest/unread-tag | warning | web/quote.py  | 3    | [utest->shop-req-94] |

  @earnest-scn-482
  Scenario: A feature file that the parser rejects is an error at its line
    Given these feature files:
      | file             | text                                                                                                       |
      | web/open.feature | Feature: F\n  Scenario: A\n    Then a\n      """\n      text\n\n  @shop-scn-91\n  Scenario: B\n    Then b\n |
      | web/line.feature | Feature: F\n  @shop-scn-92\n  a stray line\n  Scenario: A\n    Then a\n                                    |
    When the coding agent runs earnest lint
    And the coding agent runs earnest check with an offline judge
    Then both runs exit with code 1
    And both SARIF logs add only these errors to those of the project:
      | rule                   | level | file             | line | subject          |
      | earnest/unread-feature | error | web/line.feature | 3    | web/line.feature |
      | earnest/unread-feature | error | web/open.feature | 10   | web/open.feature |

  @earnest-scn-483
  Scenario: A feature file in German is read with its tags
    Given these feature files:
      | file               | text                                                                                                                                        |
      | web/german.feature | # language: de\nFunktionalität: F\n  @shop-scn-91\n  Szenario: Zahlen\n    Dann ist bezahlt\n\n  Szenario: Senden\n    Dann ist gesendet\n |
    When the coding agent runs earnest lint
    Then the report adds only these findings to those of the project:
      | rule             | level | file               | line | subject     |
      | earnest/no-id    | error | web/german.feature | 7    | Senden      |
      | earnest/orphaned | error | web/german.feature | 3    | shop-scn-91 |

  @earnest-scn-484
  Scenario: An outline whose Examples have no row is an error at its heading
    Given these feature files:
      | file                | text                                                                                                                  |
      | web/outline.feature | Feature: F\n  @shop-scn-91\n  Scenario Outline: Read <a>\n    Then I see <a>\n    Examples:\n      \| a \|\n               |
    When the coding agent runs earnest lint
    Then the report adds only these findings to those of the project:
      | rule                   | level | file                | line | subject     |
      | earnest/orphaned       | error | web/outline.feature | 2    | shop-scn-91 |
      | earnest/unread-feature | error | web/outline.feature | 3    | Read <a>    |

  @earnest-scn-485
  Scenario: A scenario ID on another heading of a feature file is a warning
    Given these feature files:
      | file               | text                                                                                                                                                                                                                                                                |
      | web/groups.feature | @shop-scn-92 @slow\nFeature: F\n  @shop-scn-93 @other-scn-1\n  Rule: R\n    @shop-scn-91\n    Scenario Outline: Read <a>\n      Then I see <a>\n      @shop-scn-94\n      Examples:\n        \| a \|\n        \| 1 \|\n |
    When the coding agent runs earnest lint
    Then the report adds only these findings to those of the project:
      | rule               | level   | file               | line | subject     |
      | earnest/orphaned   | error   | web/groups.feature | 5    | shop-scn-91 |
      | earnest/unread-tag | warning | web/groups.feature | 1    | shop-scn-92 |
      | earnest/unread-tag | warning | web/groups.feature | 3    | shop-scn-93 |
      | earnest/unread-tag | warning | web/groups.feature | 8    | shop-scn-94 |
