"""Checkout authentication tests."""
from checkout.auth import audit_lockout, count_failed_logins, lockout_message

# [utest->checkout-req-1~1]
def test_count_failed_logins() -> None:
    assert count_failed_logins(3) == 3
    assert count_failed_logins(-1) == 0


# [utest->checkout-req-2~1]
def test_lockout_message() -> None:
    assert lockout_message().startswith("Try again")


# [utest->checkout-req-3~1]
def test_audit_lockout() -> None:
    assert audit_lockout(str(count_failed_logins(1))) == "1"
