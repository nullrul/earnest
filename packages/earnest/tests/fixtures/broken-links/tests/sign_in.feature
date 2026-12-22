Feature: Sign in

  @shop-scn-1
  Scenario: A client is refused after five failures
    Given a client that failed to sign in five times in one minute
    When the client signs in again
    Then the attempt is refused

  @shop-scn-3
  Scenario: A sign-in is recorded
    Given a member with a password
    When the member signs in
    Then the auth service records the time

  @shop-scn-2
  Scenario: The refusal says when to try again
    Given a client that the auth service refuses
    When the client signs in again
    Then the member is told when to try again
