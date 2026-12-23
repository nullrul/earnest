"""Small, intentionally incomplete checkout examples for the offline verdicts and real mutations."""

from checkout.auth import audit_lockout, count_failed_logins, lockout_message
from pytest_bdd import given, scenarios, then, when


scenarios("lockout.feature")


@given("a member who failed to sign in five times in one window", target_fixture="failures")
def failed_attempts():
    return 5


@when("the member signs in again", target_fixture="count")
def read_counter(failures):
    return count_failed_logins(failures)


@then("the failed attempt counter reports five")
def five_failures(count):
    assert count == 5


@given("a locked-out member", target_fixture="member")
def locked_member():
    return "1"


@when("the member reads the notice", target_fixture="notice")
def read_notice(member):
    return lockout_message()


@then("the notice starts with Try again")
def notice_prefix(notice):
    # Deliberately too weak to catch a changed duration in the evidence overlay.
    assert notice.startswith("Try again")


@when("the lockout is recorded for member 1", target_fixture="result")
def record_member(member):
    return audit_lockout(member)


@then("the audit result names member 1")
def audit_result(result):
    assert result == "1"
