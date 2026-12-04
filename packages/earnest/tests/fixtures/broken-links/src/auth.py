"""Sign-in checks for the auth service."""

FAILED_LIMIT = 5
IDLE_MINUTES = 30


# [impl->shop-req-1~1]
def refuse(failures: int) -> bool:
    """Refuse an attempt after too many failures."""
    return failures >= FAILED_LIMIT


# [impl->shop-req-3~1]
def expired(idle_minutes: int) -> bool:
    """End a session that sat idle too long."""
    return idle_minutes >= IDLE_MINUTES  # [impl->shop-req-12~1]


# [impl-shop-req-5~1]
def record(member: str) -> str:
    """Record a sign-in."""
    return member
