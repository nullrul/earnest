Feature: Lockout

  @stest:feat~lockout~1
  Scenario: A member is locked out after five failed logins
    Given a member who failed to sign in five times in one window
    When the member signs in again
    Then the member is told when to try again
