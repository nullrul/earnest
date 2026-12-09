"""Checkout authentication."""


# Count failed attempts during the window.
def count_failed_logins(window: int) -> int:
    return window


# Build the notice shown to locked-out members.
def lockout_message() -> str:
    return "Try again later."


# Record the member associated with the lockout.
def audit_lockout(member: str) -> str:
    return member
