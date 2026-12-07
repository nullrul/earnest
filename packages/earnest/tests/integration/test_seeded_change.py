"""Integration: the seeded-change fixture holds the seeds and the overlays that the scenarios read."""

import json

from tests.conftest import FIXTURES, lay_over
from tests.sarif import REQUIREMENTS


FEATURE = "tests/lockout.feature"


def lines_of(repo, path):
    return (repo / path).read_text(encoding="utf-8").split("\n")


def files_of(overlay):
    """Return the paths of the files an overlay of seeded-change lays over the project."""
    root = FIXTURES / "seeded-change" / overlay
    paths = (path for path in root.rglob("*") if path.is_file() and path.suffix != ".pyc")
    return sorted(path.relative_to(root).as_posix() for path in paths)


def test_the_base_holds_the_seeded_lines(fixture_repo):
    repo = fixture_repo("seeded-change")
    spec = lines_of(repo, REQUIREMENTS)
    assert [spec[n - 1] for n in (9, 24, 39)] == [
        f"### Requirement: {name}" for name in ("Rate limit", "Lockout notice", "Audit log")
    ]
    assert [spec[n - 1] for n in (11, 26, 41)] == [f"`checkout-req-{n}`" for n in (1, 2, 3)]
    assert [spec[n - 1] for n in (18, 33, 47)] == [f"`checkout-scn-{n}`" for n in (1, 2, 3)]
    assert spec[28] == "when they may try again."
    assert lines_of(repo, FEATURE)[2] == "  @checkout-scn-1"
    for path, kind in (("src/checkout/auth.py", "impl"), ("tests/test_auth.py", "utest")):
        code = lines_of(repo, path)
        assert [code[n - 1] for n in (4, 9, 14)] == [f"# [{kind}->checkout-req-{n}]" for n in (1, 2, 3)]


def test_the_base_holds_the_m3_seeds(fixture_repo):
    repo = fixture_repo("seeded-change")
    assert lines_of(repo, "pytest.ini")[:2] == ["[pytest]", "pythonpath = src"]
    tests = lines_of(repo, "tests/test_auth.py")
    assert [tests[n - 1].strip() for n in (2, 6, 11, 16)] == [
        "from checkout.auth import audit_lockout, count_failed_logins, lockout_message",
        "assert count_failed_logins(3) == 3",
        'assert lockout_message().startswith("Try again")',
        'assert audit_lockout(str(count_failed_logins(1))) == "1"',
    ]


# The M4 overlay: `override/`.


def test_the_override_overlay_holds_the_seeded_lines(fixture_repo):
    repo = lay_over(fixture_repo("seeded-change"), "seeded-change", "override")
    assert files_of("override") == [REQUIREMENTS]
    spec = lines_of(repo, REQUIREMENTS)
    assert len(spec) == 56  # 55 lines and the final newline
    assert [spec[n - 1] for n in (11, 28, 45)] == [f"`checkout-req-{n}`" for n in (1, 2, 3)]
    assert spec[15] == (
        "Override: checkout-req-1 implemented at 70b105a1d736, the gateway enforces the lockout; this code only counts"
        " the window."
    )
    assert spec[32] == (
        'Override: checkout-req-2 implemented at 7256a2390ca6, the support desk approved "Try again later." as'
        " the wording."
    )
    assert spec[46] == "Lockouts go into the audit log."  # no SHALL, so it is never judged
    assert [spec[n - 1] for n in (14, 17, 31, 34)] == [
        "after five failed logins in a window.",
        "",
        "when they may try again.",
        "",
    ]


def test_canned_verdicts_answer_the_three_questions():
    verdicts = json.loads((FIXTURES / "seeded-change" / "judge-verdicts.json").read_text(encoding="utf-8"))
    asked = {
        (req, question): answer["result"] for req, answers in verdicts.items() for question, answer in answers.items()
    }
    assert asked == {
        ("checkout-req-1", "tested"): "not-satisfied",
        ("checkout-req-2", "implemented"): "not-satisfied",
        ("checkout-req-2", "tested"): "satisfied",
    }


# The M5 overlay: `evidence/` over the base.

EVIDENCE_FILES = ["src/checkout/auth.py", "tests/test_auth.py"]
EVIDENCE_TESTS = {
    2: "from checkout.auth import audit_lockout, count_failed_logins, lockout_message",
    4: "# [utest->checkout-req-1]",
    6: "    assert count_failed_logins(3) == 3",
    7: "    assert count_failed_logins(-1) == 0",
    10: "# [utest->checkout-req-2]",
    12: '    assert lockout_message().startswith("Try again")',
    15: "# [utest->checkout-req-3]",
    17: '    assert audit_lockout(str(count_failed_logins(1))) == "1"',
}
EVIDENCE_CODE = {
    4: "def member_key(member: str) -> str:",
    5: "    return member.strip().lower()",
    8: "# [impl->checkout-req-1]",
    10: "    return max(window, 0)",
    13: "# [impl->checkout-req-2]",
    15: '    return f"Try again in {lockout_minutes(5)} minutes."',
    18: "def lockout_minutes(failures: int) -> int:",
    19: "    return 15 if failures >= 5 else 0",
    22: "# [impl->checkout-req-3]",
    24: "    return member_key(member)",
}


def assert_lines(repo, path, expected):
    """Assert the lines of path at expected's numbers."""
    lines = lines_of(repo, path)
    assert {n: lines[n - 1] for n in expected} == expected


def test_the_evidence_overlay_holds_the_seeded_lines(fixture_repo):
    repo = lay_over(fixture_repo("seeded-change"), "seeded-change", "evidence")
    assert files_of("evidence") == EVIDENCE_FILES
    assert len(lines_of(repo, "src/checkout/auth.py")) == 25  # 24 lines and the final newline
    assert_lines(repo, "src/checkout/auth.py", EVIDENCE_CODE)
    assert_lines(repo, "tests/test_auth.py", EVIDENCE_TESTS)


def test_evidence_verdicts_answer_every_question_of_the_three_requirements():
    verdicts = json.loads((FIXTURES / "seeded-change" / "evidence-verdicts.json").read_text(encoding="utf-8"))
    asked = {
        (req, question): (answer["result"], answer["location"]["file"], answer["location"]["line"])
        for req, answers in verdicts.items()
        for question, answer in answers.items()
    }
    assert asked == {
        ("checkout-req-1", "implemented"): ("satisfied", "src/checkout/auth.py", 10),
        ("checkout-req-1", "tested"): ("satisfied", "tests/test_auth.py", 6),
        ("checkout-req-2", "implemented"): ("satisfied", "src/checkout/auth.py", 15),
        ("checkout-req-2", "tested"): ("satisfied", "tests/test_auth.py", 12),
        ("checkout-req-3", "implemented"): ("satisfied", "src/checkout/auth.py", 24),
        ("checkout-req-3", "tested"): ("not-satisfied", "tests/test_auth.py", 17),
    }
