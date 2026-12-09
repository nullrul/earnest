"""Checkout authentication."""


def member_key(member: str) -> str:
    return member.strip().lower()


# Count failed attempts during the window.
def count_failed_logins(window: int) -> int:
    return max(window, 0)


# Build the notice shown to locked-out members.
def lockout_message() -> str:
    return f"Try again in {lockout_minutes(5)} minutes."


def lockout_minutes(failures: int) -> int:
    return 15 if failures >= 5 else 0


# Record the member associated with the lockout.
def audit_lockout(member: str) -> str:
    return member_key(member)


def clear_failures() -> int:
    return 0
