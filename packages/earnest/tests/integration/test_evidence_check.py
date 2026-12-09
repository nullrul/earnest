"""Integration: the evidence that `earnest check` runs, with mutmut for real on seeded-change's evidence overlay."""

from earnest import adapters, coverage, evidence, specs, structural
from earnest.index import build_index
from tests.conftest import lay_over


def test_pin_the_run_kills_the_five_mutants_of_the_rate_limit_requirement(fixture_repo):
    """A pin, green from the start: `checkout-req-1` is evidenced by five killed mutants, not by a skipped run."""
    repo = lay_over(fixture_repo("seeded-change"), "seeded-change", "evidence")
    index = build_index(specs.read(repo), adapters.scan(repo))
    index, failures = coverage.discover(repo, index)
    assert not failures
    levels = structural.traced(index)
    found = evidence.gather(repo, index, levels)
    region = [mutant for mutant in found.mutants if mutant.key.rpartition(".")[2].startswith("x_count_failed_logins_")]
    assert sorted(mutant.key.rpartition(".")[2] for mutant in region) == [
        f"x_count_failed_logins__mutmut_{n}" for n in range(1, 6)
    ]
    assert {(mutant.path, mutant.line) for mutant in region} == {("src/checkout/auth.py", 10)}
    assert all(mutant.code in evidence._KILLED for mutant in region)
