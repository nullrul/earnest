# Requirements

`req~rate-limit~1`

The system shall lock a member out for fifteen minutes
after five failed logins in a window.

Covers: feat~lockout~1

`req~lockout-notice~1`

When a member is locked out, the system shall tell the member
when they may try again.

Covers: feat~lockout~1

`req~audit-log~1`

The system shall record each lockout in the audit log.

Covers: feat~lockout~1
