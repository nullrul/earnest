Feature: Lockout

  @checkout-scn-1~1
  Scenario: A member is locked out after five failed logins
    Given a member who failed to sign in five times in one window
    When the member signs in again
    Then the member is locked out for fifteen minutes
