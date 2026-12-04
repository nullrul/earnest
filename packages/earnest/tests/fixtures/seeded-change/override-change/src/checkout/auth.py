"""Checkout authentication."""


# [impl->checkout-req-1~1]
def count_failed_logins(window: int) -> int:
    return window


# [impl->checkout-req-2~1]
def lockout_message() -> str:
    return "Try again shortly."


# [impl->checkout-req-3~1]
def audit_lockout(member: str) -> str:
    return member
