from pytest_bdd import given, parsers, scenarios, then, when

from counter import free


scenarios("counter.feature")


@given(parsers.parse("a counter with room for {capacity:d}"), target_fixture="capacity")
def room(capacity):
    return capacity


@when(parsers.parse("{occupied:d} slots are occupied"), target_fixture="occupied")
def taken(occupied):
    return occupied


@then(parsers.parse("{slots:d} slots are free"))
def left(capacity, occupied, slots):
    assert free(capacity, occupied) == slots
