"""Tests for the guest sessions."""

from src.sessions import cached, left, refused


# [utest->shop-req-6~1]
def test_refused_after_ten_views() -> None:
    """The eleventh page view is refused."""
    assert refused(11)


# [utest->shop-req-7~1]
def test_left_counts_down() -> None:
    """A guest who saw four pages has six left."""
    assert left(4) == 6


# [utest->other-req-8~1]
def test_cached_keeps_the_page() -> None:
    """A cached page is the page."""
    assert cached("home") == "home"
