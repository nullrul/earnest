"""Guest sessions for the auth service."""

MAX_VIEWS = 10

def refused(views: int) -> bool:
    """Refuse a guest after too many page views."""
    return views > MAX_VIEWS

def left(views: int) -> int:
    """Count the page views a guest has left."""
    return max(MAX_VIEWS - views, 0)

def cached(page: str) -> str:
    """Keep a public page for a guest."""
    return page
