# lockout Specification

## Purpose

Lock a member out after too many failed logins, tell the member when to try again, and keep an audit trail.

## Requirements

### Requirement: Rate limit

`checkout-req-1~1`

The system SHALL lock a member out for fifteen minutes
after five failed logins in a window.

Override: checkout-req-1~1 implemented at 968bb1f0cd12, the gateway enforces the lockout; this code only counts the window.

#### Scenario: A member is locked out after five failed logins

`checkout-scn-1~1`

- **GIVEN** a member who failed to sign in five times in one window
- **WHEN** the member signs in again
- **THEN** the member is locked out for fifteen minutes

### Requirement: Lockout notice

`checkout-req-2~1`

When a member is locked out, the system SHALL tell the member
when they may try again.

Override: checkout-req-2~1 implemented at 0ed3bbcd1bff, the support desk approved "Try again later." as the wording.

#### Scenario: A locked-out member is told when to try again

`checkout-scn-2~1`

- **GIVEN** a member who is locked out
- **WHEN** the member signs in
- **THEN** the member is told when they may try again

### Requirement: Audit log

`checkout-req-3~1`

Lockouts go into the audit log.

#### Scenario: A lockout is recorded

`checkout-scn-3~1`

- **GIVEN** a member who is locked out
- **WHEN** the lockout starts
- **THEN** the audit log holds the lockout
