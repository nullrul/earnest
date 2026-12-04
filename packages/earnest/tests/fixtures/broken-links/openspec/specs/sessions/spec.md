# sessions Specification

## Purpose

A signed-in member keeps a session, which ends when it has been idle too long.

## Requirements

### Requirement: Session expiry

`shop-req-3~1`

While a session is idle for thirty minutes, the auth service SHALL end it.

Needs: impl utest

#### Scenario: An idle session ends

`shop-scn-4~1`

- **GIVEN** a session that has been idle for thirty minutes
- **WHEN** the member acts
- **THEN** the session has ended

### Requirement: Remember me

`shop-req-4`

Where remember-me is on, the auth service SHALL keep the session for a week.

#### Scenario: A remembered session lasts a week

`shop-scn-5~1`

- **GIVEN** a member who turned remember-me on
- **WHEN** a day passes
- **THEN** the session is still open

### Requirement: Guest access

Where a guest browses, the auth service SHALL show the public pages.

#### Scenario: A guest sees the public pages

- **GIVEN** a guest
- **WHEN** the guest browses
- **THEN** the public pages show

### Requirement: Guest limit

`shop-req-6~1`

A guest gets at most ten page views.

#### Scenario: The eleventh page view is refused

`shop-scn-6~1`

- **GIVEN** a guest who has seen ten pages
- **WHEN** the guest asks for another
- **THEN** the request is refused

### Requirement: Guest notice

`shop-req-7~1`

The auth service SHALL tell a guest how many page views are left.

### Requirement: Guest cache

`other-req-8~1`

The auth service SHALL cache the public pages for a guest.

#### Scenario: A public page is cached

`shop-scn-7~1`

- **GIVEN** a guest who saw a public page
- **WHEN** the guest asks for it again
- **THEN** the cached page is shown
