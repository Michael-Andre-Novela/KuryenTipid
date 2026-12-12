"""Cross-check frozen core references by enumerating approved method durations.

No planner imports. Specific to the 27 feasible, bounded Step 3 inputs.
Run from the repository root with Python 3.12 or newer.
"""
from fractions import Fraction as F
from hashlib import sha256
from itertools import product
import json
from math import prod
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INPUT_HASH = "5ae89ed2136922743e33f7d6ce0822640728e8fb677bcecd4367097f5e86c26a"


def rational(pair):
    return F(pair["numerator"], pair["denominator"])


def units(hours):
    value = F(hours) * 2
    if value.denominator != 1:
        raise ValueError("Off-grid duration")
    return int(value)


def check(raw, reference):
    activities = sorted(raw["activities"], key=lambda a: a["activity_id"])
    targets = tuple(units(a["desired_hours"]) for a in activities)
    minimum = tuple(units(a["essential_hours"]) for a in activities)
    caps = {a["appliance_id"]: a["quantity"] * units(a["available_hours_per_unit"])
            - units(a["reserved_device_hours"]) for a in raw["appliances"]}
    # List all approved method splits for each activity, before shared caps.
    options = []
    for a, low, high in zip(activities, minimum, targets):
        methods = [m for m in raw["methods"] if m["approved"] and m["activity_id"] == a["activity_id"]]
        bounds = [range(min(high, units(m["max_hours_day"])) + 1) for m in methods]
        choices = []
        for split in product(*bounds):
            total = sum(split)
            if low <= total <= high:
                use = [(m["appliance_id"], n) for m, n in zip(methods, split)]
                energy = sum(F(m["average_watts"]) * n / 2000 for m, n in zip(methods, split))
                choices.append((total, use, energy))
        options.append(choices)

    count = prod(map(len, options))
    if count > 1_000_000:
        raise ValueError("Matrix limit exceeded")
    fixed = F(raw["fixed_energy_kwh_day"]) + F(raw["committed_energy_kwh_day"])
    cheapest = {}
    for matrix in product(*options):
        remaining = caps.copy()
        for _, uses, _ in matrix:
            for device, n in uses:
                remaining[device] -= n
        if min(remaining.values()) < 0:
            continue
        totals = tuple(row[0] for row in matrix)
        energy = fixed + sum(row[2] for row in matrix)
        if totals not in cheapest or energy < cheapest[totals]:
            cheapest[totals] = energy

    def cost(energy):
        return F(raw["incurred_php"]) + raw["remaining_days"] * F(raw["rate_php_per_kwh"]) * energy

    affordable = {}
    for totals, energy in cheapest.items():
        if cost(energy) <= F(raw["budget_php"]):
            hafi = sum(F(n, target) for n, target in zip(totals, targets)) / len(totals)
            affordable[totals] = hafi, -energy
    best = max(affordable.values())
    precheck = reference["precheck"]
    comparisons = {
        "minimum_energy": cheapest[minimum] == rational(precheck["minimum_energy_kwh"]),
        "minimum_cost": cost(cheapest[minimum]) == rational(precheck["minimum_cost_php"]),
        "physical_vectors": len(cheapest) == reference["physical_feasible_vectors"],
        "affordable_vectors": len(affordable) == reference["affordable_vectors"],
        "fitness": best == tuple(map(rational, reference["optimum_fitness"])),
        "best_units": affordable.get(tuple(reference["best_units"])) == best,
        "ties": sum(v == best for v in affordable.values()) == reference["equivalent_optimal_vectors"],
    }
    failures = [name for name, passed in comparisons.items() if not passed]
    if failures:
        raise ValueError(f"{raw['scenario_id']} failed {failures}")
    return count


def main():
    data = (ROOT / "inputs/v3/core_manifest.json").read_bytes()
    if sha256(data).hexdigest() != INPUT_HASH:
        raise ValueError("Expected the frozen Step 3 input")
    cases = json.loads(data)["scenarios"]
    rows = (ROOT / "v3_results/core/references.jsonl").read_text().splitlines()
    refs = {r["scenario_id"]: r["reference"] for r in map(json.loads, rows)}
    if set(refs) != set(cases) or len(rows) != len(cases):
        raise ValueError("Reference coverage mismatch")
    counts = {sid: check(raw, refs[sid]) for sid, raw in cases.items()}
    print(json.dumps({"status": "PASS", "scenarios": len(counts),
                      "method_matrices_before_shared_caps": sum(counts.values()),
                      "matrices_by_scenario": counts}, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
