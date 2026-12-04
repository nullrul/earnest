Feature: Trace check
  The coding agent runs earnest check and learns, from the output alone, every
  broken link in the chain with its file and line, and the trace level each
  requirement reached.

  Background:
    Given the repo maintainer's "broken-links" repository, with a broken link of every kind

  Scenario: Two checks of an unchanged repository write the same SARIF log (SC1)
    When the coding agent runs earnest check twice
    Then both runs write the same SARIF log

  @earnest-scn-1~1
  Scenario: Every seeded broken link is a finding at its file and line
    When the coding agent runs earnest check
    Then the SARIF log holds exactly these findings:
      | rule                  | file                              | line |
      | earnest/near-miss     | openspec/specs/sessions/spec.md   | 15   |
      | earnest/near-miss     | openspec/specs/sessions/spec.md   | 27   |
      | earnest/no-id         | openspec/specs/sessions/spec.md   | 39   |
      | earnest/no-id         | openspec/specs/sessions/spec.md   | 43   |
      | earnest/no-statement  | openspec/specs/sessions/spec.md   | 49   |
      | earnest/no-scenario   | openspec/specs/sessions/spec.md   | 63   |
      | earnest/other-project | openspec/specs/sessions/spec.md   | 69   |
      | earnest/gap           | openspec/specs/sign-in/spec.md    | 26   |
      | earnest/gap           | openspec/specs/sign-in/spec.md    | 41   |
      | earnest/duplicate     | openspec/specs/sign-in/spec.md    | 55   |
      | earnest/duplicate     | openspec/specs/sign-in/spec.md    | 61   |
      | earnest/orphaned      | src/auth.py                       | 16   |
      | earnest/near-miss     | src/auth.py                       | 19   |
      | earnest/unwanted      | tests/test_auth.py                | 13   |
      | earnest/outdated      | web/login.ts                      | 3    |
      | earnest/near-miss     | web/login.ts                      | 13   |
    And every finding carries the trace observation behind it

  @earnest-scn-20~1
  Scenario: Every finding names the change that fixes it
    When the coding agent runs earnest check
    Then each finding at these places names its fix:
      | file                            | line | fix                                                                       |
      | openspec/specs/sessions/spec.md | 15   | write the types separated by `, `                                         |
      | openspec/specs/sessions/spec.md | 27   | append `~` and the revision                                               |
      | openspec/specs/sessions/spec.md | 39   | write `shop-req-9~1` on the first line under the heading                  |
      | openspec/specs/sessions/spec.md | 43   | write `shop-scn-8~1` on the first line under the heading                  |
      | openspec/specs/sessions/spec.md | 49   | write what the system does with the word SHALL or MUST                    |
      | openspec/specs/sessions/spec.md | 63   | add a `#### Scenario:` with an ID line                                    |
      | openspec/specs/sessions/spec.md | 69   | write `shop-req-8~1`                                                      |
      | openspec/specs/sign-in/spec.md  | 26   | tag a unit test that verifies it with `[utest->shop-req-2~2]`             |
      | openspec/specs/sign-in/spec.md  | 41   | tag a unit test that verifies it with `[utest->shop-req-5~1]`             |
      | openspec/specs/sign-in/spec.md  | 55   | already defined at openspec/specs/sign-in/spec.md:41: give one of them another number |
      | openspec/specs/sign-in/spec.md  | 61   | already defined at openspec/specs/sign-in/spec.md:18: give one of them another number |
      | src/auth.py                     | 16   | name a requirement that a spec defines, or add it to a spec               |
      | src/auth.py                     | 19   | write `->` between the artifact type and the ID                           |
      | tests/test_auth.py              | 13   | use a type it needs, or add `itest` to its `Needs:` line                  |
      | web/login.ts                    | 3    | check the change, then write `shop-req-2~2`                               |
      | web/login.ts                    | 13   | append `~` and the revision                                               |

  Scenario: Each requirement lands at exactly one trace level (SC3)
    When the coding agent runs earnest check
    Then the SARIF log gives each requirement one trace level:
      | requirement    | level    |
      | shop-req-1~1   | traced   |
      | shop-req-2~2   | untraced |
      | shop-req-3~1   | traced   |
      | shop-req-5~1   | untraced |
      | shop-req-6~1   | traced   |
      | shop-req-7~1   | traced   |
      | other-req-8~1  | traced   |
    And each untraced requirement has a located finding that names it
    And the SARIF log gives the traced percentage as 71
    And the summary leads with "traced 71%, judged 0%, evidenced 0%; requirements: 7"

  @earnest-scn-2~1
  Scenario: An error-level finding fails the check
    When the coding agent runs earnest check
    Then the check exits with code 1, with the SARIF log on stdout

  @earnest-scn-11~1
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
    When the coding agent runs earnest check
    Then the SARIF log holds exactly these findings:
      | rule                  | file                              | line |
      | earnest/near-miss     | openspec/specs/sessions/spec.md   | 15   |
      | earnest/near-miss     | openspec/specs/sessions/spec.md   | 27   |
      | earnest/no-id         | openspec/specs/sessions/spec.md   | 39   |
      | earnest/no-id         | openspec/specs/sessions/spec.md   | 43   |
      | earnest/no-statement  | openspec/specs/sessions/spec.md   | 49   |
      | earnest/no-scenario   | openspec/specs/sessions/spec.md   | 63   |
      | earnest/other-project | openspec/specs/sessions/spec.md   | 69   |
      | earnest/gap           | openspec/specs/sign-in/spec.md    | 26   |
      | earnest/gap           | openspec/specs/sign-in/spec.md    | 41   |
      | earnest/duplicate     | openspec/specs/sign-in/spec.md    | 55   |
      | earnest/duplicate     | openspec/specs/sign-in/spec.md    | 61   |
      | earnest/orphaned      | src/auth.py                       | 16   |
      | earnest/near-miss     | src/auth.py                       | 19   |
      | earnest/unwanted      | tests/test_auth.py                | 13   |
      | earnest/outdated      | web/login.ts                      | 3    |
      | earnest/near-miss     | web/login.ts                      | 13   |
