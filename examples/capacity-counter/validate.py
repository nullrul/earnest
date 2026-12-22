"""Translate the capacity OpenSpec example and challenge the translation before freezing it."""

import json
import sys
from pathlib import Path

from earnest import lean, specs

ROOT = Path(__file__).resolve().parent
SPEC = ROOT / "openspec/specs/remaining-capacity/spec.md"
CASES = ROOT / "IndependentCases.json"
FROZEN = ROOT / "frozen-v1"
REVIEWED_V1 = "sha256:e5c4557b70a3c808c2ea0f3d43b6c256ce40068a3850c4cf75131eb983271a77"

# This translator recognizes only the approved requirement and its four examples.
_SCENARIOS = {
    "capacity-scn-1": ("Room remains", 5, 2, 3),
    "capacity-scn-2": ("Exactly full", 5, 5, 0),
    "capacity-scn-3": ("Over capacity", 5, 6, 0),
    "capacity-scn-4": ("No capacity", 0, 0, 0),
}
_CASE_IDS = {f"C{i:02d}" for i in range(1, 27)}
_WITNESSES = {"C02": (5, 2, 0), "C04": (5, 5, 0)}
Triple = tuple[int, int, int]


def derive(source: specs.Specs) -> tuple[bytes, str, tuple[str, ...]]:
    """Recognize the two clauses and check their source examples before emitting the Nat relation."""
    if source.problems or source.near_misses or len(source.blocks) != 1:
        raise lean.ValidationError(
            "The maintainer must resolve the example requirement and its IDs"
        )
    block = source.blocks[0]
    requirement = str(block.id)
    scenarios = tuple(str(child.id) for child in block.scenarios)
    statement = " ".join(source.items[0].statement.split())
    if "at or above capacity" not in statement or "capacity-scn-2" not in scenarios:
        raise lean.ValidationError(
            "The maintainer must resolve full capacity (5 slots, 5 occupied)"
        )
    if (
        block.path != SPEC.relative_to(ROOT).as_posix()
        or requirement != "capacity-req-1"
        or block.name != "Return the number of unoccupied slots"
        or scenarios != tuple(_SCENARIOS)
        or statement
        != (
            "Given capacity and occupied slots as nonnegative whole numbers, the counter SHALL return "
            "their difference when occupancy is below capacity. If occupancy is at or above capacity, "
            "it SHALL return zero."
        )
    ):
        raise lean.ValidationError(
            "The maintainer must review the changed capacity requirement or scenario IDs"
        )
    for child in block.scenarios:
        name, capacity, occupied, result = _SCENARIOS[str(child.id)]
        if child.name != name or child.steps != (
            f"- **GIVEN** a capacity of {capacity} and {occupied} occupied slots",
            "- **WHEN** remaining capacity is calculated",
            f"- **THEN** the result is {result}",
        ):
            raise lean.ValidationError(
                f"The maintainer must resolve the changed scenario {child.id}"
            )

    contract = (
        f"-- {requirement}: {', '.join(scenarios)}\n"
        "abbrev accepts (capacity occupied result : Nat) : Prop :=\n"
        "  if occupied < capacity then result + occupied = capacity else result = 0\n"
    )
    return contract.encode(), requirement, scenarios


def _unique_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise lean.ValidationError("Duplicate field in IndependentCases.json")
    return fields


def _cases(raw: bytes, requirement: str) -> tuple[list[Triple], dict[str, bool]]:
    data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_fields)
    if (
        not isinstance(data, dict)
        or data.get("requirement") != requirement
        or not isinstance(data.get("cases"), list)
    ):
        raise lean.ValidationError(
            "Expected independent cases for the capacity requirement"
        )
    if data.get("ambiguities") != []:
        raise lean.ValidationError(
            "The maintainer must resolve the ambiguities in IndependentCases.json"
        )

    links = {(c, n): key for key, (_, c, n, _) in _SCENARIOS.items()}
    triples: list[Triple] = []
    expected: dict[str, bool] = {}
    for case in data["cases"]:
        if not isinstance(case, dict) or not isinstance(case.get("id"), str):
            raise lean.ValidationError("Each independent case needs an ID")
        key = case["id"]
        if (
            key not in _CASE_IDS
            or key in expected
            or not isinstance(case.get("permitted"), bool)
        ):
            raise lean.ValidationError(
                "Each case needs a unique C01–C26 ID and a boolean permitted value"
            )
        triple = (case.get("capacity"), case.get("occupied"), case.get("result"))
        if any(type(number) is not int or number < 0 for number in triple):
            raise lean.ValidationError(
                f"{key} needs nonnegative whole numbers for capacity, occupied and result"
            )
        if "scenario" not in case or case["scenario"] != links.get(triple[:2]):
            raise lean.ValidationError(
                f"{key} has a missing or incorrect scenario link"
            )
        if triple in triples or (key in _WITNESSES and triple != _WITNESSES[key]):
            raise lean.ValidationError(
                f"{key} duplicates another challenge or changes a required counterexample"
            )
        triples.append(triple)
        expected[key] = case["permitted"]
    if expected.keys() != _CASE_IDS:
        raise lean.ValidationError("IndependentCases.json must contain all 26 cases")
    for scenario, (_, _, _, result) in _SCENARIOS.items():
        # The link check above binds each case to these exact inputs.
        answers = {
            case["result"]: case["permitted"]
            for case in data["cases"]
            if case["scenario"] == scenario
        }
        if answers.get(result) is not True or False not in answers.values():
            raise lean.ValidationError(
                f"{scenario} needs permitted result {result} and a forbidden alternative"
            )
    return triples, expected


def challenge(contract: bytes, triples: list[Triple]) -> str:
    """Ask the three relations the same ordered questions, without the independent answer key."""
    alternatives = """
abbrev weak (capacity _occupied result : Nat) : Prop := result ≤ capacity
abbrev overstrict (capacity occupied result : Nat) : Prop :=
  if occupied = capacity then result > 0 else accepts capacity occupied result
"""
    rows = []
    for relation in ("weak", "overstrict", "accepts"):
        decisions = (f"decide ({relation} {c:d} {n:d} {r:d})" for c, n, r in triples)
        rows.append("[" + ", ".join(decisions) + "]")
    return (
        contract.decode() + alternatives + "#eval [\n  " + ",\n  ".join(rows) + "\n]\n"
    )


def freeze(contract: bytes, evidence: dict[str, object], reviewed: str) -> None:
    """Create one reviewed version. An interrupted write cannot leave a valid record."""
    if not REVIEWED_V1 or reviewed != REVIEWED_V1:
        raise lean.ValidationError(
            "Freeze needs the independently reviewed fingerprint for version 1"
        )
    record = lean.record(evidence, reviewed)
    FROZEN.mkdir()
    with (FROZEN / "Contract.lean").open("xb") as target:
        target.write(contract)
    with (FROZEN / "validation.json").open("xb") as target:
        target.write(record)


def _measure(executable: Path | None) -> tuple[lean.Inputs, dict[str, object]]:
    spec = SPEC.read_bytes()
    contract, requirement, scenarios = derive(specs.read(ROOT))
    cases = CASES.read_bytes()
    triples, expected = _cases(cases, requirement)
    inputs = lean.Inputs(spec, cases, contract, requirement, scenarios)
    decisions = lean.run_lean(
        challenge(contract, triples), len(triples), executable=executable
    )
    if SPEC.read_bytes() != spec or CASES.read_bytes() != cases:
        raise lean.ValidationError(
            "The specification or independent cases changed during validation"
        )
    return inputs, lean.validate(inputs, expected, decisions)


def verified_inputs(
    executable: Path | None = None,
) -> tuple[lean.Inputs, dict[str, object]]:
    """Repeat the independent challenge and verify both frozen files against the review."""
    inputs, evidence = _measure(executable)
    lean.verify(
        inputs,
        evidence,
        REVIEWED_V1,
        (FROZEN / "Contract.lean").read_bytes(),
        (FROZEN / "validation.json").read_bytes(),
    )
    return inputs, evidence


def main(argv: list[str] | None = None) -> int:
    """Validate from fresh inputs and issue a report only when the requested operation succeeds."""
    args = sys.argv[1:] if argv is None else argv
    if args not in (["prepare"], ["verify"]) and not (
        len(args) == 3 and args[:2] == ["freeze", "--reviewed"]
    ):
        print(
            "usage: validate.py prepare | freeze --reviewed FINGERPRINT | verify",
            file=sys.stderr,
        )
        return 2
    try:
        if args[0] == "verify":
            inputs, evidence = verified_inputs()
        else:
            inputs, evidence = _measure(None)
            if args[0] == "freeze":
                freeze(inputs.contract, evidence, args[2])
    except (OSError, ValueError, RecursionError, specs.SpecsError) as error:
        print(f"Capacity validation failed: {error}", file=sys.stderr)
        return 1
    print(
        json.dumps(
            {
                "contract": inputs.contract.decode(),
                "evidence": evidence,
                "fingerprint": lean.fingerprint(evidence),
            }
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
