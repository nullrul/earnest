"""Integration: the seeded-change fixture holds the seeds and the overlays that the scenarios read."""

import json

from tests.conftest import FIXTURES, lay_over
from tests.sarif import REQUIREMENTS


SCOPE = "docs/scope.md"
FEATURE = "tests/lockout.feature"


def lines_of(repo, path):
    return (repo / path).read_text(encoding="utf-8").split("\n")


def files_of(overlay):
    """Return the paths of the files an overlay of seeded-change lays over the project."""
    root = FIXTURES / "seeded-change" / overlay
    paths = (path for path in root.rglob("*") if path.is_file() and path.suffix != ".pyc")
    return sorted(path.relative_to(root).as_posix() for path in paths)


def changed(before, after):
    """Return the numbers of the lines that differ between two texts of as many lines."""
    return [n for n, (old, new) in enumerate(zip(before, after, strict=True), 1) if old != new]


def test_the_base_holds_the_seeded_lines(fixture_repo):
    repo = fixture_repo("seeded-change")
    requirements = lines_of(repo, REQUIREMENTS)
    assert [requirements[n - 1] for n in (3, 10, 17)] == [
        "`req~rate-limit~1`",
        "`req~lockout-notice~1`",
        "`req~audit-log~1`",
    ]
    assert [requirements[n - 1] for n in (8, 15, 21)] == ["Covers: feat~lockout~1"] * 3
    assert requirements[12] == "when they may try again."
    scope = lines_of(repo, SCOPE)
    assert [scope[n - 1] for n in (3, 7, 13)] == [
        "`tenet~safe-sign-in~1`",
        "`goal~limit-guessing~1`",
        "`feat~lockout~1`",
    ]
    assert [scope[n - 1] for n in (11, 17)] == ["Covers: tenet~safe-sign-in~1", "Covers: goal~limit-guessing~1"]
    assert lines_of(repo, FEATURE)[2] == "  @stest:feat~lockout~1"
    for path, kind in (("src/checkout/auth.py", "impl"), ("tests/test_auth.py", "utest")):
        code = lines_of(repo, path)
        assert [code[n - 1] for n in (4, 9, 14)] == [
            f"# [{kind}->req~rate-limit~1]",
            f"# [{kind}->req~lockout-notice~1]",
            f"# [{kind}->req~audit-log~1]",
        ]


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


# The M4 overlays: `override/`, and `override-change/` on top of it.


def test_the_override_overlay_holds_the_seeded_lines(fixture_repo):
    repo = lay_over(fixture_repo("seeded-change"), "seeded-change", "override")
    assert files_of("override") == [REQUIREMENTS]
    requirements = lines_of(repo, REQUIREMENTS)
    assert len(requirements) == 26  # 25 lines and the final newline
    assert [requirements[n - 1] for n in (3, 12, 21)] == [
        "`req~rate-limit~1`",
        "`req~lockout-notice~1`",
        "`req~audit-log~1`",
    ]
    assert requirements[9] == (
        "Override: req~rate-limit~1 implemented at b0de1ad5cdf4, the gateway enforces the lockout; this code only counts"
        " the window."
    )
    assert requirements[18] == (
        'Override: req~lockout-notice~1 implemented at 8841c8722dc6, the support desk approved "Try again later." as'
        " the wording."
    )
    assert requirements[22] == "Lockouts go into the audit log."
    assert all(requirements[n - 1] == "" for n in (2, 4, 7, 9, 11, 13, 16, 18, 20, 22, 24))


def test_override_change_overlay_bumps_one_requirement_and_moves_the_other_code(fixture_repo):
    repo = lay_over(fixture_repo("seeded-change"), "seeded-change", "override")
    paths = [REQUIREMENTS, "src/checkout/auth.py"]
    assert files_of("override-change") == paths
    before = [lines_of(repo, path) for path in paths]
    lay_over(repo, "seeded-change", "override-change")
    after = [lines_of(repo, path) for path in paths]
    assert [changed(old, new) for old, new in zip(before, after, strict=True)] == [[3, 5], [11]]
    assert after[0][2] == "`req~rate-limit~2`"
    assert after[1][10] == '    return "Try again shortly."'


def test_canned_verdicts_answer_the_three_questions():
    verdicts = json.loads((FIXTURES / "seeded-change" / "judge-verdicts.json").read_text(encoding="utf-8"))
    asked = {
        (req, question): answer["result"] for req, answers in verdicts.items() for question, answer in answers.items()
    }
    assert asked == {
        ("req~rate-limit~1", "tested"): "not-satisfied",
        ("req~lockout-notice~1", "implemented"): "not-satisfied",
        ("req~lockout-notice~1", "tested"): "satisfied",
    }


# The M5 overlay: `evidence/` over the base.

EVIDENCE_FILES = ["src/checkout/auth.py", "tests/test_auth.py"]
EVIDENCE_TESTS = {
    2: "from checkout.auth import audit_lockout, count_failed_logins, lockout_message",
    4: "# [utest->req~rate-limit~1]",
    6: "    assert count_failed_logins(3) == 3",
    7: "    assert count_failed_logins(-1) == 0",
    10: "# [utest->req~lockout-notice~1]",
    12: '    assert lockout_message().startswith("Try again")',
    15: "# [utest->req~audit-log~1]",
    17: '    assert audit_lockout(str(count_failed_logins(1))) == "1"',
}
EVIDENCE_CODE = {
    4: "def member_key(member: str) -> str:",
    5: "    return member.strip().lower()",
    8: "# [impl->req~rate-limit~1]",
    10: "    return max(window, 0)",
    13: "# [impl->req~lockout-notice~1]",
    15: '    return f"Try again in {lockout_minutes(5)} minutes."',
    18: "def lockout_minutes(failures: int) -> int:",
    19: "    return 15 if failures >= 5 else 0",
    22: "# [impl->req~audit-log~1]",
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
        ("req~rate-limit~1", "implemented"): ("satisfied", "src/checkout/auth.py", 10),
        ("req~rate-limit~1", "tested"): ("satisfied", "tests/test_auth.py", 6),
        ("req~lockout-notice~1", "implemented"): ("satisfied", "src/checkout/auth.py", 15),
        ("req~lockout-notice~1", "tested"): ("satisfied", "tests/test_auth.py", 12),
        ("req~audit-log~1", "implemented"): ("satisfied", "src/checkout/auth.py", 24),
        ("req~audit-log~1", "tested"): ("not-satisfied", "tests/test_auth.py", 17),
    }
