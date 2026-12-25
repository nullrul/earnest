from earnest import judge
from tests.judge_support import (
    GREET,
    LEVELS,
    REQS,
    SPEC,
    STATEMENT,
    TAGGED,
    Counting,
    ask,
    files_index,
    stub,
)


# [utest->earnest-req-6]
def test_a_matching_override_holds_also_where_its_reason_has_no_word(tmp_path):
    covered = [("src/a.py", 4, 5)]
    questions = judge.questions(files_index(tmp_path, TAGGED, covered), LEVELS)
    question = next(each for each in questions if each.kind == "implemented")
    override = f"Override: shop-req-1 implemented at {judge.fingerprint(tmp_path, question.regions)}, ✓"
    text = REQS.replace(STATEMENT, f"{STATEMENT}\n{override}")
    model = Counting(stub(tmp_path, {"shop-req-1": GREET}))
    result = ask(files_index(tmp_path, TAGGED | {SPEC: text}, covered), model, tmp_path)
    assert model.asked == [("shop-req-1", "tested")]
    assert not result.findings
