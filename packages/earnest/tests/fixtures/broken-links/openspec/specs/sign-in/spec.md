# sign-in Specification

## Purpose

Members sign in with a password, and an attacker cannot guess their way in.

## Requirements

### Requirement: Rate limit

`shop-req-1~1`

The auth service SHALL refuse further attempts for fifteen minutes
after a client fails to sign in five times in one minute.

Needs: impl, utest

#### Scenario: A client is refused after five failures

`shop-scn-1~1`

- **GIVEN** a client that failed to sign in five times in one minute
- **WHEN** the client signs in again
- **THEN** the attempt is refused

### Requirement: Lockout notice

`shop-req-2~2`

When the auth service refuses an attempt, the auth service SHALL tell the
member when to try again.

#### Scenario: The refusal says when to try again

`shop-scn-2~1`

- **GIVEN** a client that the auth service refuses
- **WHEN** the client signs in again
- **THEN** the member is told when to try again

### Requirement: Audit log

`shop-req-5~1`

The auth service SHALL record the time of each sign-in.

#### Scenario: A sign-in is recorded

`shop-scn-3~1`

- **GIVEN** a member with a password
- **WHEN** the member signs in
- **THEN** the auth service records the time

### Requirement: Sign-out record

`shop-req-5~1`

The auth service SHALL record the time of each sign-out.

#### Scenario: A sign-out is recorded

`shop-scn-1~1`

- **GIVEN** a member who is signed in
- **WHEN** the member signs out
- **THEN** the auth service records the time
