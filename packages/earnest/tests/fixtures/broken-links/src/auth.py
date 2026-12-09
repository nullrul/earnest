"""Sign-in checks for the auth service."""

FAILED_LIMIT = 5
IDLE_MINUTES = 30

def refuse(failures: int) -> bool:
    """Refuse an attempt after too many failures."""
    return failures >= FAILED_LIMIT

def expired(idle_minutes: int) -> bool:
    """End a session that sat idle too long."""
    return idle_minutes >= IDLE_MINUTES

def record(member: str) -> str:
    """Record a sign-in."""
    return member
