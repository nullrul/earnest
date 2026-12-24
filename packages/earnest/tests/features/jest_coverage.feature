Feature: Measure and challenge TypeScript with each Jest case
  Every observation belongs to one case and to original TypeScript lines.
  Ordinary runs script the runner. The release exit requires the real Jest packages.

  @earnest-scn-132
  Scenario: A requirement needs a detection by its own Jest cases
    Given the repo maintainer tests the cart total and shipping while another requirement tests exactly 50
    When the CI pipeline checks the cart with its addition and its threshold changed in separate runs
    Then the total test detects the first change and only the other requirement detects the threshold change
    And the check exits 1 with a single error, for shipping's own tests at line 14 of the cart
    And only shipping stays judged while the other two requirements are evidenced
    And adding 50 to the shipping test makes the repeat exit 0 with all three evidenced

  @earnest-scn-133
  Scenario: An incomplete TypeScript campaign cannot establish detection
    Given the repo maintainer has a passing Jest baseline and a saved assessment
    When one mutation is detected while the second fails to compile, times out or has a runner error
    Then each attempt explains the incomplete campaign, exits 2 and preserves the assessment
    When the second mutation has a missing, ignored, unrecognized or unreadable result
    Then each attempt explains the incomplete campaign, exits 2 and preserves the assessment

  @earnest-scn-134
  Scenario: A mixed requirement needs every relevant campaign
    Given the repo maintainer links passing Python and TypeScript tests to one requirement
    When the CI pipeline checks it with a surviving mutation in each language in turn
    Then either survivor exits 1 at its original location without detection credit
    When the TypeScript campaign is omitted after a Python detection
    Then the check exits 2 and preserves the assessment
    And the requirement is evidenced with exit 0 when both campaigns detect every change

  @earnest-scn-135
  Scenario: A changed Jest binding invalidates its saved detection evidence
    Given the coding agent has completed a TypeScript check with detection evidence for two requirements
    When the coding agent edits only the first feature binding and runs earnest lint
    Then both requirements lose their detection credit
    And lint runs neither tests nor a judge and leaves the assessment unchanged

  @earnest-scn-136
  Scenario: File-only lint recognizes an incompatible Jest toolchain
    Given the repo maintainer has independent Python and TypeScript requirements with detection credit
    When the maintainer runs earnest lint after changing the installed Jest or transformer version
    Then only the TypeScript requirement loses detection credit
    And lint calls neither runner nor Node and leaves the assessment unchanged

  @earnest-scn-137
  Scenario: Two Jest cases share one original TypeScript line and each owns only its branch
    Given the repo maintainer links two Jest cases and matching feature scenarios to opposite branches through a helper
    When the CI pipeline runs earnest check twice without edits or overrides
    Then both checks exit 0 and measure lines 4 and 5 for both tests with 6 for one and 8 for the other
    And both judged regions hold the shared declaration and only their own branch of the original file
    And the first check asks four questions and the second none, with four observations in each report
    And reversing the execution order preserves each case's original lines

  @earnest-scn-138
  Scenario: A wrong TypeScript result stops the entire check
    Given the coding agent has passing pytest tests and a TypeScript branch checked by a required Jest assertion
    When the coding agent breaks that branch and checks it with and without a saved assessment
    Then each check identifies the failed case at its link, exits 1 and leaves the assessment unchanged
    And neither attempt judges, reuses verdicts, runs mutations or awards credit

  @earnest-scn-139
  Scenario: A skipped or missing Jest obligation stays mandatory
    Given the repo maintainer links two Jest cases and leaves an unrelated optional case skipped
    When the CI pipeline checks a required execution that is skipped, deselected or omitted
    Then each attempt identifies the unmet case and exits 1 before judgement, reuse or mutation
    And each attempt preserves the assessment
    And restoring both required executions allows the optional skip

  @earnest-scn-140
  Scenario: Every Jest feature example needs a matching execution
    Given the repo maintainer binds a feature with two examples to TypeScript steps
    When the CI pipeline checks both examples
    Then each example is measured against its own production lines
    When a rendered step is left out of a passing wrapper
    Then the repeat identifies the unmet example and exits 1 before judgement, reuse or mutation
    And the assessment of the first run is preserved

  @earnest-scn-141
  Scenario: An aggregate cannot replace an individual Jest measurement
    Given the coding agent has a passing Jest case with no production hits and a sibling that reaches production
    When the coding agent checks it and repeats with only suite totals or with a result from another run
    Then the empty case gets a gap at its requirement with exit 1
    And the other attempts report unavailable measurements with exit 2
    And each check stops before judgement, reuse and mutation and leaves the assessment unchanged

  @earnest-scn-142
  Scenario: Unavailable Jest tooling is a visible failure
    Given the CI pipeline has a TypeScript project with a saved assessment
    When the pipeline runs earnest check without Node or without the required Jest tools
    Then each check identifies the missing tool, exits 2 before judgement, reuse or mutation and preserves the assessment
    And earnest lint still checks links without running tools

  @earnest-scn-143
  Scenario: Unresolvable Jest locations cannot supply credit
    Given the repo maintainer needs current Jest evidence for a tagged case
    When the CI pipeline checks conflicting registrations or a transform that cannot identify original source
    Then each check explains the ambiguous case or source, exits 2 and preserves the assessment
    And neither attempt judges, reuses verdicts or runs mutations

  @earnest-scn-383
  Scenario: An imported fit adds no required case
    Given the coding agent has a passing Jest case below a tag, in a file that also calls an imported function fit
    When the coding agent runs earnest check, and again without the import
    Then the first check requires no case for the fit call and exits 0
    And the second check names the fit call as a required case without a result and exits 1
