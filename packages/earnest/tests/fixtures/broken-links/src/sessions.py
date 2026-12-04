"""Guest sessions for the auth service."""

MAX_VIEWS = 10


# [impl->shop-req-6~1]
def refused(views: int) -> bool:
    """Refuse a guest after too many page views."""
    return views > MAX_VIEWS


# [impl->shop-req-7~1]
def left(views: int) -> int:
    """Count the page views a guest has left."""
    return max(MAX_VIEWS - views, 0)


# [impl->other-req-8~1]
def cached(page: str) -> str:
    """Keep a public page for a guest."""
    return page
