Feature: Equivalent mutants
  A maintainer marks one surviving mutant that behaves like the original code.
  The mark counts only when the judge confirms it, and it stays in every report.

  @earnest-scn-173
  Scenario: A confirmed mark stops one equivalent mutant from counting
    Given the maintainer has a limit function with exact tests and one mutant that behaves like it
    When the agent runs earnest check
    Then the check exits 1 and the error at the mutant's line shows the change and the line that marks it
    When the maintainer copies that line with a reason and the judge confirms it
    Then the next check asks one question that shows both versions and leaves out the maintainer's reason
    And the requirement is evidenced and the check exits 0
    And an unchanged repeat asks nothing and gives the same report

  @earnest-scn-174
  Scenario: A mark that the judge does not confirm leaves the mutant counting
    Given the maintainer has marked the surviving mutant
    When the agent runs earnest check with a judge that rejects, lacks or garbles the answer
    Then each check exits 1 with the error at the mutant's line and the reason why the mark does not count
    And the requirement stays judged each time

  @earnest-scn-175
  Scenario: An edit to the marked function voids the mark
    Given the maintainer has a mark that the judge confirmed
    When the agent edits the marked function and runs earnest check
    Then a warning at the mark says that no surviving mutant has its fingerprint
    And the error at the mutant's line prints a new fingerprint and the check exits 1

  @earnest-scn-176
  Scenario: An answer serves only the judge that gave it and the file that it saw
    Given the maintainer has a mark that the judge confirmed
    When the agent runs earnest check with an isolated fake Claude Code
    Then the fake receives the equivalence question once and its negative answer makes the mutant count
    When the agent returns to the stub and adds a function elsewhere in the file
    Then the mark still names the mutant and the stub is asked again

  @earnest-scn-177
  Scenario: A line that marks no single mutant or gives no reason is an error
    Given the maintainer writes marks with a wildcard, without a reason and with the printed placeholder
    When the agent runs earnest lint
    Then each line is a near-miss error at its place and lint exits 1

  @earnest-scn-178
  Scenario: Lint shows a confirmed mark and withdraws the credit with it
    Given the maintainer has a mark that the judge confirmed
    When the agent runs earnest lint
    Then the requirement is evidenced and a note at the mark gives the change, both reasons and the judge
    And the summary counts one equivalent mutant
    When the maintainer removes the mark or edits another function of the file, and lint runs again
    Then the requirement is only traced and no note remains
