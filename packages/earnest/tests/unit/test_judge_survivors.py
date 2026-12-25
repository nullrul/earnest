from earnest.index import Region, build_index
from earnest.judge import equivalent
from earnest.reporter import location
from earnest.specs import Specs
from tests.judge_support import GREET, GREET_ITEM, REQ_ID, Counting, answer, ask, code, measured, stub, write_code
from tests.unit.test_equivalent_answers import MUTANT, OTHER, REQ, YES, Model, mark_of, marked


def two_files(first):
    found = build_index(Specs(items=(GREET_ITEM,), project="shop"), [code("tests/a.py", "utest->shop-req-1", 4)])
    return measured(found, [Region(REQ_ID, "src/a.py", first, first + 4), Region(REQ_ID, "src/b.py", 1, 3)])


# [utest->earnest-req-26]
def test_a_saved_citation_stays_in_its_file_when_the_code_of_another_file_moves(tmp_path):
    model = stub(tmp_path, {REQ: {**GREET, "implemented": answer(file="src/b.py")}})
    write_code(tmp_path)
    first = ask(two_files(1), model, tmp_path)
    (tmp_path / "src/a.py").write_text("top\ntop\n" + (tmp_path / "src/a.py").read_text())
    again = Counting(model)
    second = ask(two_files(3), again, tmp_path, first.slot)
    assert again.asked == []
    assert second.observations[0]["location"] == location("src/b.py", 3)


# [utest->earnest-req-61]
def test_each_confirmed_mark_of_one_check_counts(tmp_path):
    found = marked(tmp_path, mark_of(MUTANT), mark_of(OTHER, 16))
    settled = equivalent.settle(tmp_path, found, [MUTANT, OTHER], Model({REQ: YES}), {})
    assert settled.confirmed == {(REQ, MUTANT.fingerprint), (REQ, OTHER.fingerprint)}
