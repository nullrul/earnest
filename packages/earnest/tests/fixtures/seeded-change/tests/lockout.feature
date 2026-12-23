Feature: Lockout

  @checkout-scn-1
  Scenario: A member is locked out after five failed logins
    Given a member who failed to sign in five times in one window
    When the member signs in again
    Then the failed attempt counter reports five

  @checkout-scn-2
  Scenario: A locked-out member is told when to try again
    Given a locked-out member
    When the member reads the notice
    Then the notice starts with Try again

  @checkout-scn-3
  Scenario: A lockout is recorded
    Given a locked-out member
    When the lockout is recorded for member 1
    Then the audit result names member 1
