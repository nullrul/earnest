Feature: TypeScript evidence
  Against the stub model, on a TypeScript repository tested with Jest, the
  coding agent learns from the check which tagged regions hold a surviving
  StrykerJS mutant and which level each requirement reaches (SC3 for
  TypeScript).

  Scenario: Against the stub model the evidence check reports a surviving StrykerJS mutant in a tagged region (SC3)
    Given the repo maintainer's "ts-evidence" repository, with its npm packages installed
    And the judge is the stub model with the canned verdicts of "ts-evidence"
    When the coding agent runs earnest check --evidence
    Then the SARIF log holds exactly these findings:
      | rule                       | file                     | line | level   |
      | earnest/judge-uncalibrated | .earnest/assessment.json | 1    | warning |
      | earnest/evidence-failed    | src/cart.ts              | 14   | error   |
    And the SARIF log holds no finding at "src/cart.ts" line 4
    And the check exits non-zero

  Scenario: Each TypeScript requirement lands at exactly one trace level (SC3)
    Given the repo maintainer's "ts-evidence" repository, with its npm packages installed
    And the judge is the stub model with the canned verdicts of "ts-evidence"
    When the coding agent runs earnest check --evidence
    Then the SARIF log gives each requirement one trace level:
      | requirement         | level     |
      | req~cart-total~1    | evidenced |
      | req~free-shipping~1 | judged    |
    And the summary leads with "traced 100%, judged 100%, evidenced 50%; requirements: 2"

  Scenario: Without Node on the PATH the evidence check cannot run
    Given the repo maintainer's "ts-evidence" repository, with its npm packages installed
    And the judge is the stub model with the canned verdicts of "ts-evidence"
    And Node is not on the PATH
    When the coding agent runs earnest check --evidence
    Then the check exits with code 2, with empty stdout
    And the check says "node is not on the PATH"
