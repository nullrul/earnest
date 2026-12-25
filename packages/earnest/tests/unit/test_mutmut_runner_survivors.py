import pytest

from tests.unit.test_mutation_run import (
    ONE_TEST,
    REQ,
    SECOND,
    A,
    B,
    C,
    Mutmut,
    linked,
    no_exit,
    prepared,
    rows,
    tried,
)


__all__ = ["no_exit"]

pytestmark = pytest.mark.usefixtures("no_exit")


class CutRow(Mutmut):
    def note(self, name, text):
        if name == "failures":
            with (self.folder / name).open("ab") as output:
                output.write("é".encode()[:1] + b"\n")
        super().note(name, text)


class ReportsOnlyTheFirstFailure(Mutmut):
    def submit(self, name, *args):
        super().submit(name, *args)
        self.plugin_misses_failures = bool(name) or self.plugin_misses_failures


# [utest->earnest-req-72]
def test_a_row_cut_inside_a_character_does_not_hide_a_failed_test(tmp_path):
    assert tried(tmp_path, [1], tests=ONE_TEST, tool=CutRow).codes == {"0": 1}


# [utest->earnest-req-72]
def test_a_test_run_alone_that_reports_no_failed_test_detects_nothing(tmp_path):
    mutmut = tried(tmp_path, [[B]], tool=ReportsOnlyTheFirstFailure)
    assert mutmut.codes == {"0": 256}
    assert not (tmp_path / "caught").exists()


# [utest->earnest-req-103]
def test_a_mutant_of_another_requirement_is_tried_after_one_that_is_left_out(tmp_path):
    mutmut = tried(
        tmp_path,
        [1, 1],
        holders={"0": [REQ], "1": [SECOND]},
        tests=linked(r1=[A], r2=[A]),
        survivors_elsewhere=[REQ, REQ],
        tool=prepared([], reaching={"0": [A], "1": [A]}),
    )
    assert mutmut.codes == {"0": None, "1": 1}


# [utest->earnest-req-127]
def test_every_mutant_that_no_test_alone_confirms_runs_with_the_tests_of_its_requirement(tmp_path):
    tool = prepared([], first_run_codes={"0": 36}, caught_together={"1": (A, B)})
    assert tried(tmp_path, [[B], []], tool=tool).codes == {"0": 1, "1": 1}


# [utest->earnest-req-128]
def test_an_own_catch_is_found_past_a_mutant_that_the_own_tests_never_reach(tmp_path):
    tried(
        tmp_path,
        [[A], [A, B]],
        holders={name: [REQ, SECOND] for name in "01"},
        tests=linked(r1=[A], r2=[B]),
        tool=prepared([], reaching={"0": [A], "1": [A, B]}),
    )
    assert SECOND in rows(tmp_path / "caught")


# [utest->earnest-req-128]
def test_an_own_catch_is_found_after_a_mutant_that_survives_the_own_tests(tmp_path):
    tried(
        tmp_path,
        [[A], [A, C]],
        holders={name: [REQ, SECOND] for name in "01"},
        tests=linked(r1=[A], r2=[B, C]),
        tool=prepared([], reaching={"0": [A, B, C], "1": [A, B, C]}),
    )
    assert SECOND in rows(tmp_path / "caught")
