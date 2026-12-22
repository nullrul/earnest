"""Exercise the checked Lean counter through the observer's counter fixture."""

from collections.abc import Callable

from pytest_bdd import given, parsers, scenario, then, when

Counter = Callable[[int, int], int]


# [utest->capacity-req-1]
def test_last_slot(counter: Counter) -> None:
    assert counter(17, 16) == 1


@scenario("remaining.feature", "Room remains")
def test_room_remains() -> None:
    pass


@scenario("remaining.feature", "Exactly full")
def test_exactly_full() -> None:
    pass


@scenario("remaining.feature", "Over capacity")
def test_over_capacity() -> None:
    pass


@scenario("remaining.feature", "No capacity")
def test_no_capacity() -> None:
    pass


@given(
    parsers.parse("a capacity of {capacity:d} and {occupied:d} occupied slots"),
    target_fixture="slots",
)
def slots_count(capacity: int, occupied: int) -> tuple[int, int]:
    return capacity, occupied


@when("remaining capacity is calculated", target_fixture="result")
def calculate(counter: Counter, slots: tuple[int, int]) -> int:
    return counter(*slots)


@then(parsers.parse("the result is {expected:d}"))
def compare(result: int, expected: int) -> None:
    assert result == expected
