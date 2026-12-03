# Requirements

`req~rate-limit~1`

The system shall lock a member out for fifteen minutes
after five failed logins in a window.

Covers: feat~lockout~1

Override: req~rate-limit~1 implemented at b0de1ad5cdf4, the gateway enforces the lockout; this code only counts the window.

`req~lockout-notice~1`

When a member is locked out, the system shall tell the member
when they may try again.

Covers: feat~lockout~1

Override: req~lockout-notice~1 implemented at 8841c8722dc6, the support desk approved "Try again later." as the wording.

`req~audit-log~1`

Lockouts go into the audit log.

Covers: feat~lockout~1
