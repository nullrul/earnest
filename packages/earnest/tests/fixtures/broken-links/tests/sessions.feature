Feature: Sessions

  @shop-scn-4
  Scenario: An idle session ends
    Given a session that has been idle for thirty minutes
    When the member acts
    Then the session has ended

  @shop-scn-6
  Scenario: The eleventh page view is refused
    Given a guest who has seen ten pages
    When the guest asks for another
    Then the request is refused

  @shop-scn-7
  Scenario: A public page is cached
    Given a guest who saw a public page
    When the guest asks for it again
    Then the cached page is shown
